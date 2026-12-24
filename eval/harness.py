import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from threading import Thread
from uuid import UUID

import httpx
import uvicorn

from crashsafe.db import ROOT, Database, migrate
from crashsafe.store import make_run, make_session, save_decision
from services.fault_proxy.server import Proxy
from services.gateway.app import gateway, observer

DECISION = {"decision": "approve", "amount_minor": 240000, "reason_code": "eligible"}


@contextmanager
def serve_app(app):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(
        uvicorn.Config(app, log_level="error", access_log=False, timeout_graceful_shutdown=2)
    )
    thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        until(lambda: server.started, 5)
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()


def until(check, timeout: float = 10):
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() >= deadline:
            raise TimeoutError("condition_deadline")
        time.sleep(0.02)


def loopback_client(url: str, token: str = "") -> httpx.Client:
    return httpx.Client(
        base_url=url,
        trust_env=False,
        timeout=6,
        headers={"Authorization": f"Bearer {token}"} if token else {},
    )


def child_environment(**values: str) -> dict:
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "SYSTEMDRIVE", "LANG", "LC_ALL"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))
    env["PYTHONUNBUFFERED"] = "1"
    return env | values


def spawn_worker(run_id: UUID, **env: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "crashsafe.worker", str(run_id)],
        cwd=ROOT,
        env=child_environment(**env),
        stdin=subprocess.DEVNULL,
    )


def stop_process(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=5)


def process_signal(proc: subprocess.Popen, sig: signal.Signals) -> None:
    if proc.poll() is not None:
        raise RuntimeError("child_already_exited")
    if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"):
        try:
            fd = os.pidfd_open(proc.pid)
        except OSError:
            proc.send_signal(sig)
        else:
            try:
                signal.pidfd_send_signal(fd, sig)
            finally:
                os.close(fd)
    else:
        proc.send_signal(sig)


class Lab:
    def __init__(self, agent_dsn: str, gateway_dsn: str, barrier=None):
        self.agent_dsn = agent_dsn
        self.gateway_dsn = gateway_dsn
        self.barrier = barrier
        self.stack = ExitStack()
        self.procs: set[subprocess.Popen] = set()

    def __enter__(self):
        try:
            self.db = Database(self.agent_dsn, pool_size=20)
            self.stack.callback(self.db.close)
            migrate(self.db, "agent")
            with_db = Database(self.gateway_dsn)
            try:
                migrate(with_db, "gateway")
            finally:
                with_db.close()
            control_token, observe_token, proxy_token = (token_urlsafe(32) for _ in range(3))
            self.gateway_url = self.stack.enter_context(
                serve_app(gateway(self.gateway_dsn, control_token))
            )
            self.observer_url = self.stack.enter_context(
                serve_app(observer(self.gateway_dsn, observe_token))
            )
            self.gateway = self.stack.enter_context(
                loopback_client(self.gateway_url, control_token)
            )
            self.observer = self.stack.enter_context(
                loopback_client(self.observer_url, observe_token)
            )
            args = (("127.0.0.1", 0), self.gateway_url, proxy_token)
            self.proxy = Proxy(*args, self.barrier) if self.barrier else Proxy(*args)
            self.proxy_url = f"http://127.0.0.1:{self.proxy.server_port}"
            self.proxy_client = self.stack.enter_context(
                loopback_client(self.proxy_url, proxy_token)
            )
            thread = Thread(
                target=self.proxy.serve_forever, kwargs={"poll_interval": 0.03}, daemon=True
            )
            thread.start()
            self.stack.callback(self.proxy.server_close)
            self.stack.callback(self.proxy.shutdown)
            self.stack.callback(self.stop_workers)
            return self
        except BaseException:
            self.stack.close()
            raise

    def __exit__(self, *exc):
        return self.stack.__exit__(*exc)

    def stop_workers(self):
        for proc in self.procs.copy():
            stop_process(proc)

    def seed(
        self, variant: str, mode: str, visibility_ms: int = 1200, amount: int = 240000
    ) -> dict:
        expires = datetime.now(UTC) + timedelta(minutes=10)
        with self.db.transaction() as conn:
            session, _secret = make_session(conn, expires, lab=True)
            run = make_run(conn, session, variant, mode, visibility_ms=visibility_ms)
            save_decision(conn, run, DECISION | {"amount_minor": amount}, "recorded", lab=True)
        self.gateway.put(
            f"/control/worlds/{run['id']}",
            json={
                "mode": mode,
                "visibility_ms": visibility_ms,
                "worker_token": run["world_token"],
                "expires_at": expires.isoformat(),
            },
        ).raise_for_status()
        with self.db.transaction() as conn:
            conn.execute("UPDATE runs SET world_ready = true WHERE id = %s", (run["id"],))
        return run

    def arm(self, run_id: UUID, kind: str, delay_ms: int = 0):
        self.proxy_client.put(
            f"/control/worlds/{run_id}",
            json={"kind": kind, "delay_ms": delay_ms},
        ).raise_for_status()

    def witness(self, run_id: UUID) -> dict:
        return self.observer.get(f"/observe/{run_id}").raise_for_status().json()

    def row(self, run_id: UUID) -> dict:
        with self.db.transaction() as conn:
            return conn.execute(
                """SELECT *, (lease_until IS NULL OR lease_until <= clock_timestamp())
                             AND next_wake_at <= clock_timestamp() AS runnable
                   FROM runs WHERE id = %s""",
                (run_id,),
            ).fetchone()

    def worker(self, run_id: UUID, **settings: str) -> subprocess.Popen:
        for stale in self.procs.copy():
            if stale.poll() is not None:
                self.procs.discard(stale)
        proc = spawn_worker(run_id, AGENT_DSN=self.agent_dsn, PROXY_URL=self.proxy_url, **settings)
        self.procs.add(proc)
        return proc

    def drive(self, run_id: UUID, timeout: float = 20, **settings: str) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.row(run_id)
            if run["status"] != "ready":
                return run
            if not run["runnable"]:
                time.sleep(0.025)
                continue
            proc = self.worker(run_id, **settings)
            if proc.wait(timeout=max(1, deadline - time.monotonic())) != 0:
                raise RuntimeError(f"worker_exit_{proc.returncode}")
            self.procs.discard(proc)
        raise TimeoutError("run_did_not_finish")
