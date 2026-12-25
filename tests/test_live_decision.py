"""The paid path, exercised with a stub in place of the provider."""

import asyncio
from uuid import uuid4

import httpx
import pytest

from crashsafe import decision
from crashsafe.access import create_key
from crashsafe.decision import Reply
from eval.harness import loopback_client, until
from tests.test_demo import API, demo, submit

__all__ = ["demo"]
pytestmark = pytest.mark.integration
APPROVAL = {
    "decision": "approve",
    "reason_code": "eligible",
    "amount_minor": 240000,
    "missing_fields": [],
}
CLAIM = "Order R-2048 arrived damaged. Please refund 2,400 RUB."


@pytest.fixture
def visitor(demo, monkeypatch):
    lab, url = demo
    for name, value in {
        "DEMO_LIVE_ENABLED": "true",
        "PROVIDER_CAP_VERIFIED": "true",
        "DEMO_MODEL": "stub",
        "LLM_API_KEY": str(uuid4()),
        "LLM_BASE_URL": "https://example.invalid/v1",
        "MAX_BILLED_INPUT_TOKENS": "4000",
        "INPUT_USD_PER_MILLION": "0.013",
        "OUTPUT_USD_PER_MILLION": "0.066",
        "DEMO_DAILY_BUDGET_USD": "0.01",
    }.items():
        monkeypatch.setenv(name, value)
    with lab.db.transaction() as conn:
        key_id, secret = create_key(conn, 1)
    with loopback_client(url) as client:
        created = client.post(
            API + "/sessions", json={}, headers={"Authorization": f"Bearer {secret}"}
        ).raise_for_status()
        client.headers["Authorization"] = "Bearer " + created.json()["token"]
        yield client
        client.post(API + "/close", json={})
    with lab.db.transaction() as conn:
        conn.execute("DELETE FROM provider_calls WHERE key_id=%s", (key_id,))
        conn.execute("UPDATE access_keys SET revoked_at=clock_timestamp() WHERE id=%s", (key_id,))


def draft(client):
    return "/runs/" + submit(client, "/scenarios", variant="full", mode="A").json()["id"]


def ask(client, path, **options):
    return submit(client, path + "/start", text=CLAIM, consent=True, **options)


def stub(monkeypatch, reply):
    async def answer(_text, _available):
        return reply

    monkeypatch.setattr(decision, "request_decision", answer)


def test_live_decision_is_charged_once_and_still_needs_approval(visitor, monkeypatch):
    stub(monkeypatch, Reply(dict(APPROVAL), "completed", "ok", (200, 50)))
    path = draft(visitor)
    assert submit(visitor, path + "/start", text=CLAIM).status_code == 409
    ask(visitor, path).raise_for_status()
    run = visitor.get(API + path).json()["run"]
    assert (run["status"], run["decision_source"]) == ("waiting_approval", "live")
    assert run["usage"]["charged_micro"] == 6
    assert ask(visitor, path).status_code == 409
    submit(visitor, path + "/cancel").raise_for_status()
    # The key allows one run a day.
    assert ask(visitor, draft(visitor)).status_code == 429


def test_provider_failure_returns_the_run_to_the_visitor(visitor, monkeypatch):
    stub(monkeypatch, Reply(None, "provider_failed", "provider_balance"))
    path = draft(visitor)
    ask(visitor, path).raise_for_status()
    run = visitor.get(API + path).json()["run"]
    assert (run["status"], run["usage"]["error_code"]) == ("decision_failed", "provider_balance")
    stub(monkeypatch, Reply(dict(APPROVAL), "completed", "ok", (200, 50)))
    ask(visitor, draft(visitor)).raise_for_status()


def test_closing_the_tab_cancels_the_model_call(visitor, monkeypatch):
    seen = []

    async def slow(_text, _available):
        seen.append("started")
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            seen.append("cancelled")
            raise

    monkeypatch.setattr(decision, "request_decision", slow)
    path = draft(visitor)
    with pytest.raises(httpx.ReadTimeout):
        visitor.post(
            API + path + "/start",
            json={"command_id": str(uuid4()), "text": CLAIM, "consent": True},
            timeout=0.7,
        )
    until(lambda: seen == ["started", "cancelled"], 3)

    def settled():
        run = visitor.get(API + path).json()["run"]
        return run["terminal"] and run

    run = until(settled, 3)
    assert (run["status"], run["usage"]["error_code"]) == ("decision_unknown", "interrupted")


def test_body_without_a_declared_length_is_refused(demo):
    _lab, url = demo
    with loopback_client(url) as client:
        chunks = client.post(
            API + "/sessions", content=iter([b"{}"]), headers={"Content-Type": "application/json"}
        )
    assert chunks.status_code == 411
