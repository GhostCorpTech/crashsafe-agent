import argparse
import os
from threading import Event, Thread
from uuid import UUID

import psycopg
from psycopg_pool import PoolTimeout

from crashsafe.barriers import Barrier, barrier_from_env
from crashsafe.db import Database
from crashsafe.domain import MAX_POSTS
from crashsafe.gateway_client import GatewayClient
from crashsafe.store import Conflict, Lease, LeaseLost, WorkerStore, event, transition


def naive(store: WorkerStore, lease: Lease, client: GatewayClient, barrier: Barrier) -> None:
    run_id = lease.run_id

    def hit(point: str) -> None:
        barrier(point, run_id, lease.fence)

    hit("before_plan")
    with store.db.transaction() as conn:
        run = store.guard(conn, lease)
        payload = store.approved_payload(conn, run)
    hit("after_plan")
    with store.db.transaction() as conn:
        run = store.guard(conn, lease)
        if run["refund_posts"] >= MAX_POSTS:
            transition(conn, run_id, "needs_human", "attempts_exhausted")
            return
        attempt = run["refund_posts"] + 1
        conn.execute("UPDATE runs SET refund_posts = %s WHERE id = %s", (attempt, run_id))
        event(conn, run_id, "refund_attempt", attempt=attempt, fence=lease.fence)
    hit("after_admission")
    with store.db.transaction() as conn:
        store.guard(conn, lease)
    hit("before_send")
    result = client.send(
        "refunds", payload, key=f"naive:{run_id}:{attempt}" if run["mode"] == "A" else None
    )
    if result.receipt:
        hit("after_receipt")
    with store.db.transaction() as conn:
        store.guard(conn, lease)
        event(conn, run_id, "refund_result", outcome=result.kind, reason=result.reason)
        if result.kind == "refused":
            transition(conn, run_id, "failed", result.reason)
            return
        if result.kind != "confirmed":
            store.yield_until(conn, 100)
            return
    hit("after_result")
    with store.db.transaction() as conn:
        store.guard(conn, lease)
        transition(conn, run_id, "succeeded", "refund_returned")


def execute(run_id: UUID) -> None:
    db = Database(os.environ["AGENT_DSN"], pool_size=3)
    lease_ms = int(os.getenv("LEASE_MS", "3000"))
    store = WorkerStore(db, run_id, lease_ms)
    done = Event()
    heartbeat = None
    client = None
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
        )
        naive(store, lease, client, barrier_from_env())
    except (LeaseLost, psycopg.OperationalError, psycopg.errors.LockNotAvailable, PoolTimeout):
        # The next owner reads committed state after the lease expires.
        return
    except Conflict as exc:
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
