"""Drive the real workflow and journal through arbitrary crashes and late deliveries.

The gateway is an in-memory ledger that follows the three contracts. Crashes are raised at
the same barriers the fault matrix uses, so nothing after them reaches the journal.
"""

import os
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)

from crashsafe import recovery
from crashsafe.db import Database, migrate
from crashsafe.gateway_client import Result
from crashsafe.recovery import Workflow
from crashsafe.store import LeaseLost, WorkerStore, make_run, make_session, save_decision

pytestmark = pytest.mark.integration
DECISION = {"decision": "approve", "amount_minor": 240000, "reason_code": "eligible"}
POINTS = ("before_plan", "after_plan", "after_admission", "before_send", "after_receipt")
NETWORK = ("ok", "reply_lost", "never_delivered", "delivered_later")


class Crash(BaseException):
    """A process that dies here runs no handlers, so nothing may catch it by accident."""


class Ledger:
    def __init__(self, mode):
        self.mode = mode
        self.payments = []
        self.pending = []
        self.visible = 0
        self.network = "ok"

    def post(self, payload, key):
        if self.mode == "A":
            for receipt, original, saved in self.payments:
                if saved == key:
                    return Result("confirmed", receipt | original)
        receipt = {"receipt_id": str(uuid4())}
        self.payments.append((receipt, dict(payload), key))
        return Result("confirmed", receipt | payload)

    def send(self, path, payload, *, key=None, put=False):
        if path != "refunds":
            return Result("confirmed", {"receipt_id": str(uuid4()), **payload})
        network, self.network = self.network, "ok"
        if network == "ok":
            return self.post(payload, key)
        if network == "reply_lost":
            self.post(payload, key)
        elif network == "delivered_later":
            self.pending.append((payload, key))
        return Result("unknown", reason="response_missing")

    def lookup(self, _payload):
        assert self.mode == "B", "only B offers a search"
        found = self.payments[: self.visible]
        if not found:
            return Result("empty", reason="lookup_empty")
        assert len(found) == 1
        return Result("confirmed", found[0][0] | found[0][1])


class RefundMachine(RuleBasedStateMachine):
    db: Database

    @initialize(mode=st.sampled_from("ABC"))
    def open(self, mode):
        with self.db.transaction() as conn:
            self.session, _ = make_session(conn, datetime.now(UTC) + timedelta(minutes=5), lab=True)
            run = make_run(conn, self.session, "full", mode)
            save_decision(conn, run, DECISION, "recorded", lab=True)
            conn.execute("UPDATE runs SET world_ready=true WHERE id=%s", (run["id"],))
        self.run_id = run["id"]
        self.ledger = Ledger(mode)
        self.frozen = []

    def row(self):
        with self.db.transaction() as conn:
            return conn.execute("SELECT * FROM runs WHERE id=%s", (self.run_id,)).fetchone()

    def execute(self, crash_at, network):
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE runs SET lease_until=NULL, next_wake_at=clock_timestamp() WHERE id=%s",
                (self.run_id,),
            )
        store = WorkerStore(self.db, self.run_id, 60_000)
        lease = store.claim(self.run_id)
        assert lease
        self.frozen.append((store, lease))
        self.ledger.network = network

        def barrier(point, _run, _fence):
            if point == crash_at:
                raise Crash

        with suppress(Crash):
            Workflow(store, lease, self.ledger, barrier, window_ms=60).execute()

    def ready(self):
        return hasattr(self, "run_id") and self.row()["status"] == "ready"

    @precondition(ready)
    @rule(crash_at=st.sampled_from((None, *POINTS)), network=st.sampled_from(NETWORK))
    def worker(self, crash_at, network):
        self.execute(crash_at, network)

    @precondition(lambda self: self.ledger.pending)
    @rule()
    def late_delivery(self):
        self.ledger.post(*self.ledger.pending.pop())

    @rule()
    def search_catches_up(self):
        self.ledger.visible = len(self.ledger.payments)

    @precondition(lambda self: len(self.frozen) > 1)
    @rule()
    def zombie_wakes_up(self):
        store, lease = self.frozen[0]
        with pytest.raises(LeaseLost):
            store.renew(lease)

    @invariant()
    def money_is_accounted_for(self):
        if not hasattr(self, "run_id"):
            return
        run = self.row()
        posted = len(self.ledger.payments)
        assert posted <= 1
        if self.ledger.mode != "A":
            assert run["refund_posts"] <= 1
        if run["status"] == "succeeded":
            assert posted == 1
            assert run["refund_receipt"]["receipt_id"] == self.ledger.payments[0][0]["receipt_id"]
        if run["refund_posts"] and not run["refund_receipt"]:
            assert run["reserved_minor"] == DECISION["amount_minor"]
        if self.ledger.mode == "A":
            # A stable key resolves every uncertain refund without an operator, unless the
            # attempt budget runs out first.
            assert run["status"] != "needs_human" or run["refund_posts"] == 3

    def teardown(self):
        if hasattr(self, "session"):
            with self.db.transaction() as conn:
                conn.execute("DELETE FROM sessions WHERE id=%s", (self.session,))


@pytest.fixture(scope="module")
def journal():
    dsn = os.getenv("TEST_AGENT_DSN")
    if not dsn:
        pytest.skip("set TEST_AGENT_DSN to an isolated real PostgreSQL database")
    db = Database(dsn)
    migrate(db, "agent")
    yield db
    db.close()


def explore(journal, examples):
    run_state_machine_as_test(
        type("BoundMachine", (RefundMachine,), {"db": journal}),
        settings=settings(
            max_examples=examples,
            stateful_step_count=8,
            deadline=None,
            database=None,
            report_multiple_bugs=False,
            suppress_health_check=list(HealthCheck),
        ),
    )


def test_real_workflow_never_pays_twice(journal):
    explore(journal, 200)


@pytest.mark.parametrize("weakened", ["retry_without_evidence", "fencing_disabled"])
def test_machine_notices_a_removed_safeguard(journal, monkeypatch, weakened):
    if weakened == "retry_without_evidence":
        monkeypatch.setattr(recovery, "after_unknown", lambda _step, _mode: "replay")
    else:
        monkeypatch.setattr(
            WorkerStore,
            "__init__",
            lambda self, db, run_id, lease_ms: self.__dict__.update(
                db=db, run_id=run_id, lease_ms=lease_ms, check_fence=False
            ),
        )
    # A failed invariant is an AssertionError. pytest.raises inside a rule fails differently.
    with pytest.raises((AssertionError, pytest.fail.Exception)):
        explore(journal, 100)
