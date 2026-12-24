import contextlib
import json
import os
import re
import socket
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import compare_digest
from threading import Lock
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from crashsafe.barriers import Barrier, barrier_from_env, no_barrier
from crashsafe.http_support import digest

WORLD = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
ROUTE = re.compile(rf"/work/({WORLD})/(refunds|crm/{WORLD}|mail)")
CONTROL = re.compile(rf"/control/worlds/({WORLD})")
KINDS = {"drop_before", "drop_after", "error_after", "delay", "restart_after"}


@dataclass
class WorldFault:
    kind: str | None = None
    delay_ms: int = 0
    observed: int = 0
    applied: bool = False
    applied_at: float | None = None
    in_flight: int = 0


class Proxy(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        gateway_url: str,
        token: str,
        barrier: Barrier = no_barrier,
    ):
        super().__init__(address, Handler)
        self.upstream = httpx.Client(base_url=gateway_url, timeout=7, trust_env=False)
        self.token_hash = digest(f"Bearer {token}")
        self.barrier = barrier
        self.worlds: dict[UUID, WorldFault] = {}
        self.lock = Lock()

    def server_close(self) -> None:
        super().server_close()
        self.upstream.close()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Proxy

    def log_message(self, _format: str, *_args) -> None:
        pass

    def respond(self, status: int, payload: bytes) -> None:
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        with contextlib.suppress(ConnectionError):
            self.end_headers()
            self.wfile.write(payload)

    def json(self, status: int, data: dict) -> None:
        self.respond(status, json.dumps(data).encode())

    def disconnect(self) -> None:
        self.close_connection = True
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_RDWR)

    def body(self) -> bytes:
        if self.headers.get("Transfer-Encoding"):
            raise ValueError("unsupported_transfer_encoding")
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 <= size <= 8192:
            raise ValueError("body_too_large")
        return self.rfile.read(size)

    def control(self, run_id: UUID) -> None:
        if not compare_digest(
            self.server.token_hash, digest(self.headers.get("Authorization", ""))
        ):
            self.json(401, {"detail": "unauthorized"})
            return
        with self.server.lock:
            world = self.server.worlds.get(run_id)
            if self.command == "GET":
                self.json(
                    200,
                    {
                        "observed": world.observed if world else 0,
                        "applied": bool(world and world.applied),
                        "applied_at": world.applied_at if world else None,
                        "in_flight": world.in_flight if world else 0,
                    },
                )
                return
            if self.command == "DELETE":
                if world and world.in_flight:
                    self.json(409, {"detail": "request_in_flight"})
                else:
                    self.server.worlds.pop(run_id, None)
                    self.json(200, {"cleared": True})
                return
            if self.command == "PUT":
                rule = json.loads(self.body())
                delay = rule.get("delay_ms", 0)
                if (
                    rule.get("kind") not in KINDS
                    or type(delay) is not int
                    or not 0 <= delay <= 30000
                ):
                    raise ValueError("invalid_fault")
                if world and (world.observed or world.kind):
                    self.json(409, {"detail": "point_passed_or_armed"})
                else:
                    self.server.worlds[run_id] = WorldFault(rule["kind"], delay)
                    self.json(200, {"armed": True})
                return
        self.json(405, {"detail": "method_not_allowed"})

    def forward(self, run_id: UUID, route: str, path: str) -> None:
        expected = "PUT" if route.startswith("crm/") else "POST"
        if self.command != expected and (route, self.command) != ("refunds", "GET"):
            self.json(405, {"detail": "method_not_allowed"})
            return
        body = self.body()
        fault = None
        delay = 0
        refund_post = route == "refunds" and self.command == "POST"
        if refund_post:
            with self.server.lock:
                world = self.server.worlds.setdefault(run_id, WorldFault())
                world.in_flight += 1
                world.observed += 1
                if world.observed == 1:
                    fault, delay = world.kind, world.delay_ms
        try:
            self.exchange(run_id, path, body, refund_post, fault, delay)
        finally:
            if refund_post:
                with self.server.lock:
                    world.in_flight -= 1

    def mark_fault(self, run_id: UUID) -> None:
        with self.server.lock:
            self.server.worlds[run_id].applied = True
            self.server.worlds[run_id].applied_at = time.monotonic()

    def exchange(
        self,
        run_id: UUID,
        path: str,
        body: bytes,
        refund_post: bool,
        fault: str | None,
        delay_ms: int,
    ) -> None:
        fence = int(self.headers.get("X-Worker-Fence", "0"))
        if refund_post:
            self.server.barrier("proxy_received", run_id, fence)
        if fault == "drop_before":
            self.mark_fault(run_id)
            self.disconnect()
            return
        if fault == "delay":
            self.mark_fault(run_id)
            time.sleep(delay_ms / 1000)
        allowed = ("Content-Type", "Authorization", "Idempotency-Key")
        headers = {k: self.headers[k] for k in allowed if k in self.headers}
        try:
            response = self.server.upstream.request(
                self.command,
                path,
                content=body,
                headers=headers,
            )
        except httpx.HTTPError:
            self.json(502, {"detail": "gateway_unavailable"})
            return
        if refund_post and response.status_code == 200:
            self.server.barrier("after_gateway_commit", run_id, fence)
            if fault in ("drop_after", "error_after", "restart_after"):
                self.mark_fault(run_id)
                if fault == "error_after":
                    self.json(500, {"detail": "injected_after_commit"})
                else:
                    self.disconnect()
                return
        self.respond(response.status_code, response.content)

    def dispatch(self) -> None:
        self.connection.settimeout(8)
        try:
            parts = urlsplit(self.path)
            if parts.scheme or parts.netloc or parts.fragment:
                raise ValueError("invalid_path")
            if self.path == "/health" and self.command == "GET":
                self.json(200, {"ok": True})
                return
            control = CONTROL.fullmatch(parts.path)
            if control and not parts.query:
                self.control(UUID(control[1]))
                return
            match = ROUTE.fullmatch(parts.path)
            if match:
                self.forward(UUID(match[1]), match[2], self.path)
                return
            self.json(404, {"detail": "route_not_found"})
        except (ValueError, AttributeError):
            self.json(400, {"detail": "invalid_request"})
        except (TimeoutError, ConnectionError):
            self.disconnect()

    do_GET = do_POST = do_PUT = do_DELETE = dispatch


if __name__ == "__main__":
    with Proxy(
        ("0.0.0.0", int(os.getenv("PROXY_PORT", "8020"))),
        os.environ["GATEWAY_URL"],
        os.environ["PROXY_CONTROL_TOKEN"],
        barrier_from_env(),
    ) as proxy:
        proxy.serve_forever()
