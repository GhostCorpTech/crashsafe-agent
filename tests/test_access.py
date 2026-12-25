import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

from crashsafe.access import create_key, issue_session, quote, reserve
from crashsafe.commands import record_usage
from crashsafe.db import Database, migrate
from crashsafe.decision import EXAMPLES, Reply, enforce_order_reference, live_cap, parse
from crashsafe.domain import InvalidDecision, validate_decision
from crashsafe.store import make_run, make_session


def test_response_has_no_arbitrary_copy_or_external_action():
    for plan in EXAMPLES.values():
        validate_decision(plan, 400000)

    def reply(**extras):
        return {"choices": [{"message": {"content": json.dumps(EXAMPLES["damaged"] | extras)}}]}

    assert parse(reply(), 400000).status == "completed"
    assert parse(reply(amount_minor=490000), 400000).body is None
    assert parse(reply(recipient="spoofed"), 400000).body is None
    assert parse(reply(amount_minor=True), 400000).body is None
    assert parse(reply(), 400000).usage is None
    assert parse(
        reply() | {"usage": {"prompt_tokens": 2, "completion_tokens": 12}}, 400000
    ).usage == (2, 12)
    with pytest.raises(InvalidDecision):
        validate_decision(
            {"decision": "approve", "amount_minor": 100, "reason_code": "duplicate_request"}, 400000
        )


def test_live_calls_require_a_verified_billing_envelope(monkeypatch):
    for k, v in {
        "DEMO_LIVE_ENABLED": "true",
        "DEMO_MODEL": "test-provider-model",
        "LLM_API_KEY": str(uuid4()),
        "LLM_BASE_URL": "https://example.invalid/v1",
        "MAX_BILLED_INPUT_TOKENS": "1000",
        "INPUT_USD_PER_MILLION": "0.05",
        "OUTPUT_USD_PER_MILLION": "0.3",
        "DEMO_DAILY_BUDGET_USD": "0.001",
    }.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PROVIDER_CAP_VERIFIED", raising=False)
    assert not live_cap()
    monkeypatch.setenv("PROVIDER_CAP_VERIFIED", "true")
    assert live_cap() == 350
    monkeypatch.setenv("DEMO_DAILY_BUDGET_USD", "invalid")
    assert live_cap() == 0
    assert quote(19, 5) == 3
    monkeypatch.setenv("DEMO_DAILY_BUDGET_USD", "")
    assert not live_cap()


@pytest.fixture
def store():
    target = os.getenv("TEST_AGENT_DSN")
    if not target:
        pytest.skip("set TEST_AGENT_DSN")
    db = Database(target)
    migrate(db, "agent")
    try:
        yield db
    finally:
        db.close()


@pytest.mark.integration
def test_parallel_reservations_cannot_overspend_and_unknown_usage_stays_reserved(
    store, monkeypatch
):
    monkeypatch.setenv("DEMO_DAILY_BUDGET_USD", "0.001")
    with store.transaction() as conn:
        key_id, _ = create_key(conn, 4)
        ids = []
        for _ in range(4):
            sid, _ = make_session(conn, datetime.now(UTC) + timedelta(minutes=1), lab=True)
            ids.append(make_run(conn, sid, "full", "A")["id"])
    try:

        def take(run_id):
            try:
                with store.transaction() as conn:
                    return reserve(conn, run_id, key_id, 650)
            except HTTPException as error:
                assert error.status_code == 429
                return None

        with ThreadPoolExecutor(4) as pool:
            taken = list(pool.map(take, ids))
        assert sum(bool(t) for t in taken) == 1
        with store.transaction() as conn:
            diagnostic = next(t for t in taken if t)
            record_usage(conn, diagnostic, Reply(), quote)
            row = conn.execute(
                "SELECT * FROM provider_calls WHERE diagnostic_id=%s", (diagnostic,)
            ).fetchone()
            assert row["charged_micro"] is None
            assert row["held_micro"] == 650
        assert take(ids[taken.index(None)]) is None
    finally:
        with store.transaction() as conn:
            conn.execute("DELETE FROM provider_calls WHERE key_id=%s", (key_id,))
            conn.execute(
                "DELETE FROM sessions WHERE id IN (SELECT session_id FROM runs WHERE id=ANY(%s)) AND is_lab",
                (ids,),
            )
            conn.execute("DELETE FROM access_keys WHERE id=%s", (key_id,))


@pytest.mark.integration
def test_expired_random_key_is_rejected(store):
    with store.transaction() as conn:
        kid, token = create_key(conn, 1)
        conn.execute(
            "UPDATE access_keys SET expires_at=clock_timestamp()-interval '1 second' WHERE id=%s",
            (kid,),
        )
    with pytest.raises(HTTPException) as err:
        issue_session(store, token, "test-expired")
    assert err.value.status_code == 401
    with store.transaction() as conn:
        conn.execute("DELETE FROM access_keys WHERE id=%s", (kid,))


@pytest.mark.parametrize("text", ["Please refund 340 RUB", "R-20480 damaged", "XR-2048"])
def test_missing_order_reference_blocks_an_otherwise_valid_model_approval(text):
    proposal = Reply(dict(EXAMPLES["damaged"]), "completed", "ok", (199, 70))
    result = enforce_order_reference(text, proposal)
    assert result.body["decision"] == "need_info"
    assert result.body["missing_fields"] == ["order_reference"]
    assert result.usage == (199, 70)
    validate_decision(result.body, 400000)


def test_pilot_case_46_cannot_release_an_unreferenced_refund():
    root = Path(__file__).resolve().parents[1]
    fixture = root / "eval/fixtures/decisions.jsonl"
    row = next(
        r
        for r in map(json.loads, fixture.read_text(encoding="utf-8").splitlines())
        if r["id"] == "case-46"
    )
    path = root / "eval/experiments/decision-pilot/case-46.json"
    archived = json.loads(path.read_text(encoding="utf-8"))["decision"]
    assert archived["decision"] == "approve"
    assert enforce_order_reference(row["text"], Reply(archived)).body["decision"] == row["expected"]
    assert enforce_order_reference("My order R-2048 was damaged.", Reply(archived)).body == archived
