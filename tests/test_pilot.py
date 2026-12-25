"""Regression checks for the batch ledger. All requests use an in-process stub."""

import json
from decimal import Decimal

import httpx
import pytest

from eval import pilot


def test_usage_is_retained_even_when_decision_validation_fails():
    def respond(request):
        assert request.url.path == "/chat/completions"
        return httpx.Response(
            200,
            json={
                "model": pilot.MODEL,
                "usage": {
                    "prompt_tokens": 120,
                    "completion_tokens": 12,
                    "prompt_tokens_details": {"cached_tokens": 30},
                },
                "choices": [{"message": {"content": "{"}}],
            },
        )

    with httpx.Client(
        base_url="https://example.invalid", transport=httpx.MockTransport(respond)
    ) as client:
        row = pilot.perform(client, {}, "approve")
    assert row["status"] == "invalid"
    assert row["usage"] == [120, 12, 30]
    assert row["decision"] is None
    assert pilot.envelope(row["usage"], pilot.RATES) == Decimal("0.00093978")


def test_fixed_receipts_and_unseen_cases_fit_the_plan():
    receipts = pilot.BASE / "decision-pilot"
    rows = list(pilot.prompts())
    assert len(rows) == pilot.CALL_LIMIT
    held = Decimal(0)
    for ident, prompt, claim, *_ in rows:
        body = pilot.case_payload(ident, prompt, claim)
        target = receipts / f"{ident}.json"
        usage = None
        if target.exists():
            row = json.loads(target.read_text(encoding="utf-8"))
            assert row["request_hash"] == pilot.fingerprint(body)
            assert row["status"] != "pending"
            usage = row["usage"]
        held += pilot.envelope(
            usage or [pilot.MAX_INPUT, body["max_tokens"], 0], pilot.rates_for(ident)
        )
    assert held <= pilot.RUBLE_LIMIT


def test_invalid_cache_receipt_is_never_treated_as_a_discount():
    with pytest.raises(ValueError, match="invalid_usage"):
        pilot.envelope([20, 12, 21], pilot.RATES)
