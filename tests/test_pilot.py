"""Regression checks for the pilot receipts. All requests use an in-process stub."""

import json
from decimal import Decimal

import httpx
import pytest

from crashsafe.decision import chat_request
from eval import pilot
from eval.pilot import LATE, LUNA, PILOTS

CLAIM = next(c for c in pilot.claims() if c.id == "case-16")


def answer(content, usage):
    def respond(request):
        assert request.url.path == "/chat/completions"
        return httpx.Response(
            200,
            json={
                "model": "gpt-6-luna",
                "usage": usage,
                "choices": [{"message": {"content": content}}],
            },
        )

    with httpx.Client(
        base_url="https://example.invalid", transport=httpx.MockTransport(respond)
    ) as client:
        return pilot.perform(client, PILOTS["decision-luna"], CLAIM)


def test_usage_is_retained_even_when_decision_validation_fails():
    usage = {
        "prompt_tokens": 120,
        "completion_tokens": 12,
        "prompt_tokens_details": {"cached_tokens": 30},
    }
    row = answer("{", usage)
    assert (row["status"], row["usage"], row["decision"]) == ("invalid", [120, 12, 30], None)
    assert LATE.cost(row["usage"]) == Decimal("0.00093978")


def test_invalid_cache_receipt_is_never_treated_as_a_discount():
    with pytest.raises(ValueError, match="invalid_usage"):
        LUNA.cost([20, 12, 21])


@pytest.mark.parametrize("experiment", PILOTS.values(), ids=PILOTS)
def test_saved_receipts_match_the_declared_requests_and_limit(experiment):
    result = pilot.rebuild(experiment)
    spent = Decimal(result["known_usage_rub"]) + Decimal(result["reserved_for_missing_usage_rub"])
    assert result["calls"] == pilot.CALLS
    assert spent <= experiment.limit_rub
    for path in (pilot.BASE / experiment.name).glob("case-*.json"):
        assert json.loads(path.read_text(encoding="utf-8"))["status"] != "pending"


def test_current_pilot_measures_the_live_request():
    request = PILOTS["decision-luna"].request(CLAIM.id, CLAIM.instructions, CLAIM.text)
    assert request == chat_request("gpt-6-luna", CLAIM.text)


def test_closed_experiment_cannot_spend_again():
    with pytest.raises(SystemExit, match="closed"):
        pilot.run(PILOTS["decision-pilot"])
