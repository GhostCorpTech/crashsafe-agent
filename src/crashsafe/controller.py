import json
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import compare_digest, token_urlsafe
from threading import Event, Lock, Thread
from uuid import UUID


@dataclass
class Gate:
    point: str
    fence: int
    arrived: Event = field(default_factory=Event)
    release: Event = field(default_factory=Event)
    pid: int | None = None


class Controller:
    def __init__(self):
        self.gates: dict[UUID, list[Gate]] = {}
        self.lock = Lock()
        self.token = token_urlsafe(32)
        self.url = ""

    def hit(self, point: str, run_id: UUID, fence: int, pid: int | None = None) -> None:
        with self.lock:
            gate = next(
                (g for g in self.gates.get(run_id, ()) if (g.point, g.fence) == (point, fence)),
                None,
            )
        if gate:
            gate.pid = pid
            gate.arrived.set()
            gate.release.wait(35)

    @contextmanager
    def gate(self, run_id: UUID, point: str, fence: int):
        gate = Gate(point, fence)
        with self.lock:
            self.gates.setdefault(run_id, []).append(gate)
        try:
            yield gate
        finally:
            gate.release.set()
            with self.lock:
                self.gates[run_id].remove(gate)
                if not self.gates[run_id]:
                    del self.gates[run_id]

    @contextmanager
    def serve(self):
        controller = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args) -> None:
                pass

            def do_POST(self) -> None:
                auth = self.headers.get("Authorization", "")
                if not compare_digest(auth, f"Bearer {controller.token}"):
                    self.send_error(401)
                    return
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < 1024:
                    self.send_error(400)
                    return
                body = json.loads(self.rfile.read(size))
                controller.hit(body["point"], UUID(body["run_id"]), body["fence"], body["pid"])
                with suppress(ConnectionError):
                    self.send_response(204)
                    self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            self.url = f"http://127.0.0.1:{server.server_port}"
            thread = Thread(
                target=server.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True
            )
            thread.start()
            try:
                yield self
            finally:
                server.shutdown()
                thread.join(timeout=3)
