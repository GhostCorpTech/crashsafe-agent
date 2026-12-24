import argparse
import os
from threading import Event, Thread
from uuid import UUID

import psycopg
from psycopg_pool import PoolTimeout

from crashsafe.barriers import barrier_from_env
from crashsafe.db import Database
from crashsafe.gateway_client import GatewayClient
from crashsafe.recovery import ABLATIONS, Workflow
from crashsafe.store import Conflict, LeaseLost, WorkerStore, transition


def execute(run_id: UUID) -> None:
    db = Database(os.environ["AGENT_DSN"], pool_size=3)
    lease_ms = int(os.getenv("LEASE_MS", "3000"))
    ablation = os.getenv("EVAL_ABLATION", "")
    if ablation and (ablation not in ABLATIONS or not os.getenv("BARRIER_URL")):
        raise ValueError("ablation_requires_evaluation_harness")
    store = WorkerStore(db, run_id, lease_ms, check_fence=ablation != "no_fence")
    done = Event()
    heartbeat = None
    client = None
    lease = None
    try:
        # A replacement uses the same logical slot. The fencing token identifies the owner.
        lease = store.claim(run_id)
        if not lease:
            return

        def renew() -> None:
            while not done.wait(lease_ms / 5000):
                try:
                    store.renew(lease)
                except (LeaseLost, psycopg.Error, PoolTimeout):
                    return

        heartbeat = Thread(target=renew, daemon=True)
        heartbeat.start()
        with db.transaction() as conn:
            run = store.guard(conn, lease)
        client = GatewayClient(
            os.environ["PROXY_URL"],
            run_id,
            run["world_token"],
            float(os.getenv("GATEWAY_TIMEOUT", "2")),
            fence=lease.fence,
        )
        Workflow(
            store,
            lease,
            client,
            barrier_from_env(),
            window_ms=int(os.getenv("RECONCILE_MS", "5000")),
            ablation=ablation,
        ).execute()
    except (LeaseLost, psycopg.OperationalError, psycopg.errors.LockNotAvailable, PoolTimeout):
        # The next owner reads committed state after the lease expires.
        return
    except Conflict as exc:
        if lease:
            with db.transaction() as conn:
                try:
                    store.guard(conn, lease)
                except LeaseLost:
                    return
                transition(conn, run_id, "needs_human", str(exc))
    finally:
        done.set()
        if heartbeat:
            heartbeat.join()
        if client:
            client.close()
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Execute one simulated refund job")
    parser.add_argument("run_id", type=UUID)
    execute(parser.parse_args().run_id)
