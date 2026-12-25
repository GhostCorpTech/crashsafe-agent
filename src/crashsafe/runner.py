import logging
import os
import signal
import subprocess
import time
from contextlib import ExitStack
from dataclasses import dataclass, field
from threading import Event
from uuid import UUID

import httpx
import psycopg
from psycopg_pool import PoolTimeout

from crashsafe.children import freeze_process, spawn_worker, stop_process, thaw_process
from crashsafe.controller import Controller
from crashsafe.db import Database
from crashsafe.domain import TERMINAL
from crashsafe.store import event, transition

logger = logging.getLogger("supervisor")


def internal(url: str, token: str) -> httpx.Client:
    return httpx.Client(
        base_url=url,
        headers={"Authorization": f"Bearer {token}"},
        trust_env=False,
        timeout=2,
        follow_redirects=False,
    )


@dataclass
class Slot:
    session_id: UUID
    fence: int
    gates: dict = field(default_factory=dict)
    process: subprocess.Popen | None = None
    stopped: subprocess.Popen | None = None
    resumed: bool = False
    resume_by: float = 0
    struck: tuple[str, int, str] | None = None
    stack: ExitStack = field(default_factory=ExitStack)

    def running(self):
        return self.process is not None and self.process.poll() is None

    def close(self):
        for proc in (self.process, self.stopped):
            if proc and proc.poll() is None:
                stop_process(proc)
        self.stack.close()


class Runner:
    """One local registry of child handles, addressed only through owned run IDs."""

    def __init__(self):
        self.dsn = os.environ["AGENT_DSN"]
        self.db = Database(self.dsn)
        self.gateway = internal(os.environ["GATEWAY_URL"], os.environ["CONTROL_TOKEN"])
        self.proxy = internal(os.environ["PROXY_URL"], os.environ["PROXY_CONTROL_TOKEN"])
        self.slots: dict[UUID, Slot] = {}
        self.controller = Controller()
        self.cap = int(os.getenv("DEMO_MAX_SESSIONS", "6"))
        self.maintenance_at = 0
        self.stop = Event()
        self.env = {
            "AGENT_DSN": self.dsn,
            "PROXY_URL": os.environ["PROXY_URL"],
            "LEASE_MS": os.getenv("LEASE_MS", "3000"),
        }

    def maintain(self):
        with self.db.transaction() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(57660001)")
            conn.execute(
                """UPDATE sessions s SET status='closed',closed_at=clock_timestamp()
                   WHERE NOT is_lab AND status!='closed' AND (expires_at<=clock_timestamp()
                   OR present_until<=clock_timestamp()
                   OR EXISTS (SELECT 1 FROM access_keys k WHERE k.id=s.key_id
                   AND (k.revoked_at IS NOT NULL OR k.expires_at<=clock_timestamp())))"""
            )
            conn.execute(
                """UPDATE sessions SET status='active' WHERE id IN (SELECT id FROM sessions
                   WHERE status='queued' ORDER BY created_at LIMIT (
                     SELECT greatest(%s-COUNT(*),0) FROM sessions WHERE status='active' AND NOT is_lab
                   ) FOR UPDATE SKIP LOCKED)""",
                (self.cap,),
            )
            conn.execute(
                "DELETE FROM request_limits WHERE bucket < clock_timestamp()-interval '2 minutes'"
            )
            conn.execute(
                """UPDATE provider_calls SET status='unknown',error_code='interrupted'
                   WHERE status='requested' AND created_at<clock_timestamp()-interval '90 seconds'"""
            )
            uncertain = conn.execute(
                """SELECT r.id FROM runs r JOIN provider_calls c ON r.id=c.run_id
                   WHERE r.status='deciding' AND c.status='unknown'
                   FOR UPDATE OF r SKIP LOCKED"""
            ).fetchall()
            for row in uncertain:
                transition(conn, row["id"], "decision_unknown", "decision_timeout")
            closed = conn.execute(
                "SELECT id FROM sessions WHERE status='closed' AND NOT is_lab ORDER BY closed_at LIMIT 8"
            ).fetchall()
        for row in closed:
            self.clean(row["id"])

    def clean(self, sid: UUID):
        with self.db.transaction() as conn:
            worlds = conn.execute("SELECT id FROM runs WHERE session_id=%s", (sid,)).fetchall()
        for world in worlds:
            run_id = world["id"]
            self.remove_slot(run_id)
            path = f"/control/worlds/{run_id}"
            self.gateway.post(path + "/close").raise_for_status()
            if self.proxy.delete(path).status_code != 200:
                return
            self.gateway.delete(path).raise_for_status()
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM sessions WHERE status='closed' AND id=%s", (sid,))

    def remove_slot(self, run_id):
        slot = self.slots.pop(run_id, None)
        if slot:
            slot.close()

    def mark(self, run_id, kind, status, fence, **evidence):
        with self.db.transaction() as conn:
            if not conn.execute("SELECT id FROM runs WHERE id=%s FOR UPDATE", (run_id,)).fetchone():
                return
            changed = conn.execute(
                """UPDATE faults SET status=%s,target_fence=%s WHERE run_id=%s AND status<>%s
                   RETURNING kind""",
                (status, fence, run_id, status),
            ).fetchone()
            if changed:
                event(conn, run_id, "fault", fault=kind, state=status, fence=fence, **evidence)

    def provision(self, row):
        rid = row["id"]
        self.gateway.put(
            f"/control/worlds/{rid}",
            json={
                "mode": row["mode"],
                "visibility_ms": row["visibility_ms"],
                "worker_token": row["world_token"],
                "expires_at": row["expires_at"].isoformat(),
            },
        ).raise_for_status()
        with self.db.transaction() as conn:
            conn.execute("UPDATE runs SET world_ready=true WHERE id=%s", (rid,))

    def ready_jobs(self):
        with self.db.transaction() as conn:
            return conn.execute(
                """SELECT r.id,r.status,r.session_id,r.fence,r.world_ready,r.mode,r.visibility_ms,
                   r.world_token,s.expires_at,f.kind,f.status AS fault_state,
                   (r.lease_until IS NULL OR r.lease_until<=clock_timestamp())
                   AND r.next_wake_at<=clock_timestamp() AS due
                   FROM runs r JOIN sessions s ON s.id=r.session_id LEFT JOIN faults f ON f.run_id=r.id
                   WHERE NOT s.is_lab AND s.status='active' AND s.expires_at>clock_timestamp()
                     AND s.present_until>clock_timestamp()
                     AND (r.status='ready' OR f.status IN ('queued','armed') OR r.id=ANY(%s::uuid[]))
                   ORDER BY r.created_at""",
                (list(self.slots),),
            ).fetchall()

    def launch(self, row, slot):
        if row["fence"] >= 14:
            with self.db.transaction() as conn:
                curr = conn.execute(
                    "SELECT status FROM runs WHERE id=%s FOR UPDATE", (row["id"],)
                ).fetchone()
                if curr and curr["status"] == "ready":
                    transition(conn, row["id"], "needs_human", "replacement_limit")
            return
        slot.fence = row["fence"] + 1
        if slot.fence == 1:
            for point in ("before_send", "after_receipt"):
                slot.gates[point] = slot.stack.enter_context(
                    self.controller.gate(row["id"], point, slot.fence)
                )
        slot.process = spawn_worker(
            row["id"],
            **self.env,
            BARRIER_URL=self.controller.url,
            BARRIER_TOKEN=self.controller.token,
        )

    def strike(self, run_id, slot, kind, mechanism):
        # Remember the signal before journaling it. The next tick can then repair the
        # journal after a storage error instead of aiming at the replacement worker.
        slot.struck = (kind, slot.fence, mechanism)
        self.mark(run_id, kind, "applied", slot.fence, mechanism=mechanism)

    def process_fault(self, row, slot):
        if slot.struck:
            return
        target = "before_send" if row["kind"] == "freeze" else "after_receipt"
        gate = slot.gates.get(target)
        if row["fault_state"] == "queued" and not row["fence"]:
            self.mark(row["id"], row["kind"], "armed", slot.fence)
        if (
            row["fault_state"] not in ("queued", "armed")
            or not slot.running()
            or slot.stopped is not None
        ):
            return
        if row["fault_state"] == "armed" and (not gate or not gate.arrived.is_set()):
            return
        if row["fault_state"] == "queued" and row["fence"] == 0:
            return
        if gate and gate.arrived.is_set() and gate.pid != slot.process.pid:
            raise RuntimeError("gate_child_pid_mismatch")
        if row["kind"] == "kill":
            stop_process(slot.process)
            mechanism = "SIGKILL" if os.name == "posix" else "TerminateProcess"
            slot.stack.close()
            self.strike(row["id"], slot, "kill", mechanism)
        else:
            freeze_process(slot.process)
            slot.stopped, slot.process = slot.process, None
            slot.resume_by = time.monotonic() + 12
            mechanism = "SIGSTOP" if os.name == "posix" else "Windows suspend"
            self.strike(row["id"], slot, "freeze", mechanism)

    def schedule(self, row):
        rid = row["id"]
        kind = row["kind"]
        slot = self.slots.get(rid)
        if slot and slot.struck and row["fault_state"] != "applied":
            struck, fence, mechanism = slot.struck
            self.mark(rid, struck, "applied", fence, mechanism=mechanism)
            return
        if kind == "drop_after" and row["fault_state"] in ("queued", "armed"):
            url = f"/control/worlds/{rid}"
            if row["fault_state"] == "queued":
                result = self.proxy.put(url, json={"kind": "drop_after"})
                if result.status_code == 409:
                    self.mark(rid, kind, "too_late", row["fence"])
                else:
                    result.raise_for_status()
                    self.mark(rid, kind, "armed", row["fence"] + 1)
            else:
                status = self.proxy.get(url).raise_for_status().json()
                if status["applied"]:
                    self.mark(rid, kind, "applied", row["fence"], mechanism="tcp_close")
                elif row["status"] in TERMINAL:
                    self.mark(rid, kind, "too_late", row["fence"])
        if (
            slot
            and slot.stopped
            and (row["fence"] > 1 or time.monotonic() > slot.resume_by or row["status"] in TERMINAL)
        ):
            if not slot.resumed:
                # The process can be exiting on the next tick. Send CONT only once.
                thaw_process(slot.stopped)
                slot.resumed = True
                slot.stack.close()
            if slot.stopped.poll() is not None:
                slot.stopped = None
        if row["status"] in TERMINAL:
            if kind in ("freeze", "kill") and row["fault_state"] in ("queued", "armed"):
                self.mark(rid, kind, "too_late", row["fence"])
            if slot and not slot.running() and not slot.stopped:
                self.remove_slot(rid)
            return
        if row["status"] != "ready":
            return
        if not row["world_ready"]:
            self.provision(row)
        if not slot:
            if any(other.session_id == row["session_id"] for other in self.slots.values()):
                return
            slot = Slot(row["session_id"], row["fence"])
            self.slots[rid] = slot
        if not slot.running() and row["due"]:
            self.launch(row, slot)
        if kind in ("kill", "freeze"):
            self.process_fault(row, slot)
        for point, gate in slot.gates.items():
            pending = (kind == "kill" and point == "after_receipt") or (
                kind == "freeze" and point == "before_send"
            )
            if (
                gate.arrived.is_set()
                and not slot.stopped
                and (not pending or row["fault_state"] == "applied")
            ):
                gate.release.set()

    def tick(self):
        if time.monotonic() >= self.maintenance_at:
            self.maintenance_at = time.monotonic() + 1
            self.maintain()
        jobs = self.ready_jobs()
        live = {row["id"] for row in jobs}
        for stale in set(self.slots) - live:
            self.remove_slot(stale)
        for row in jobs:
            try:
                self.schedule(row)
            except (psycopg.Error, PoolTimeout):
                raise
            except Exception as exc:
                # One visitor's broken worker must not stop the supervisor for everyone else.
                logger.warning("run_skipped run=%s error=%s", row["id"], type(exc).__name__)

    def serve(self):
        with self.controller.serve():
            try:
                while not self.stop.is_set():
                    try:
                        self.tick()
                    except (psycopg.Error, PoolTimeout, httpx.HTTPError):
                        logger.warning("control_plane_unavailable")
                        self.stop.wait(0.5)
                    self.stop.wait(0.075)
            finally:
                for run_id in list(self.slots):
                    self.remove_slot(run_id)
                self.db.close()
                self.proxy.close()
                self.gateway.close()


def main():
    owner = Runner()
    signal.signal(signal.SIGTERM, lambda *_: owner.stop.set())
    signal.signal(signal.SIGINT, lambda *_: owner.stop.set())
    owner.serve()


if __name__ == "__main__":
    main()
