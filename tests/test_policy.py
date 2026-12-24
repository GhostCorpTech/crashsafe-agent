from hypothesis import given
from hypothesis import strategies as st

from crashsafe.domain import InvalidDecision, validate_decision
from crashsafe.recovery import after_unknown


@given(st.integers(), st.integers(min_value=1, max_value=100_000_000))
def test_model_amount_never_exceeds_order(amount, available):
    raw = {"decision": "approve", "amount_minor": amount, "reason_code": "eligible"}
    try:
        decision = validate_decision(raw, available)
    except InvalidDecision:
        assert not 0 < amount <= available
    else:
        assert decision.amount_minor == amount
        assert 0 < decision.amount_minor <= available


def test_unknown_side_effects_follow_destination_contracts():
    assert after_unknown("refund", "A") == "replay"
    assert after_unknown("refund", "B") == "lookup"
    assert after_unknown("refund", "C") == "review"
    for mode in "ABC":
        assert after_unknown("crm", mode) == "replay"
        assert after_unknown("mail", mode) == "review"
