import pytest

from crashsafe.domain import InvalidDecision, validate_decision
from eval.report import clopper_bounds, interval, metrics
from eval.scenarios import FAULTS


@pytest.mark.parametrize("value", [False, 3.14, "300", 0, -100, 400001, None])
def test_invalid_money(value):
    with pytest.raises(InvalidDecision):
        validate_decision(
            {"decision": "approve", "reason_code": "eligible", "amount_minor": value}, 400000
        )


def test_eval_intervals_and_plan():
    assert sum(f.count for f in FAULTS) == 1000
    assert len(FAULTS) == len({f.id for f in FAULTS})
    lower, upper = clopper_bounds(0, 100, 0.05)
    assert lower == 0
    assert upper == pytest.approx(1 - 0.05 ** (1 / 100))
    one = {"ledger": {"payments": []}, "events": [], "status": "needs_human"}
    assert metrics(one)["missing"]
    assert interval([one] * 1000, "duplicate", True) == "≤ 0.299%"
    assert interval([one], "duplicate", False) == "—"
