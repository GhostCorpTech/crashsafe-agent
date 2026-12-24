import os
from datetime import UTC, datetime, timedelta

import pytest

from crashsafe.db import Database, migrate
from crashsafe.store import LeaseLost, WorkerStore, make_run, make_session, save_decision
from eval.harness import DECISION


@pytest.mark.integration
def test_expired_owner_cannot_renew_or_publish_in_the_same_logical_slot():
    target = os.getenv("TEST_AGENT_DSN")
    if not target:
        pytest.skip("TEST_AGENT_DSN required")
    db = Database(target)
    try:
        migrate(db, "agent")
        with db.transaction() as conn:
            sid, _ = make_session(conn, datetime.now(UTC) + timedelta(minutes=5), lab=True)
            run = make_run(conn, sid, "full", "C")
            save_decision(conn, run, DECISION, "recorded", lab=True)
            conn.execute("UPDATE runs SET world_ready=true WHERE id=%s", (run["id"],))
        store = WorkerStore(db, run["id"], 3000)
        first = store.claim(run["id"])
        assert first
        assert store.claim(run["id"]) is None
        with db.transaction() as conn:
            conn.execute(
                "UPDATE runs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=%s",
                (run["id"],),
            )
        with pytest.raises(LeaseLost):
            store.renew(first)
        new = store.claim(run["id"])
        assert new and new.fence == first.fence + 1
        with pytest.raises(LeaseLost), db.transaction() as conn:
            store.guard(conn, first)
        with db.transaction() as conn:
            assert store.guard(conn, new)["fence"] == new.fence
            conn.execute("DELETE FROM sessions WHERE id=%s AND is_lab", (sid,))
    finally:
        db.close()
