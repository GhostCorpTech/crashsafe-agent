import pytest
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from crashsafe.domain import InvalidDecision, validate_decision
from crashsafe.recovery import after_unknown
from eval.report import clopper_bounds, interval, metrics
from eval.scenarios import FAULTS


class RecoveryModel(RuleBasedStateMachine):
    """Compare the policy to a ledger with independent visibility and response delivery."""

    def __init__(self):
        super().__init__()
        self.mode = "C"
        self.reserved = False
        self.in_flight = False
        self.charged = False
        self.visible = False
        self.window = False
        self.status = "planned"
        self.posts = 0

    @precondition(lambda self: self.status == "planned")
    @rule(mode=st.sampled_from(("A", "B", "C")))
    def approve(self, mode):
        self.mode = mode
        self.status = "approved"

    @precondition(lambda self: self.status == "approved")
    @rule()
    def admit(self):
        self.status = "sent"
        self.reserved = self.in_flight = True
        self.posts += 1

    @precondition(lambda self: self.in_flight)
    @rule(deliver=st.booleans())
    def forward(self, deliver):
        self.charged |= deliver
        self.in_flight = False

    @rule()
    def crash(self):
        if self.status == "sent":
            self.status = "unknown"

    @rule()
    def make_visible(self):
        self.visible |= self.charged

    @rule()
    def expire_window(self):
        self.window = True

    @precondition(lambda self: self.status == "unknown")
    @rule()
    def recover(self):
        policy = after_unknown("refund", self.mode)
        if policy == "replay":
            assert self.mode == "A"
            self.posts += 1
            self.charged = True
            self.status = "confirmed"
            self.reserved = False
        elif policy == "lookup":
            assert self.mode == "B"
            if self.visible:
                self.status = "confirmed"
                self.reserved = False
            elif self.window:
                self.status = "review"
        else:
            assert self.mode == "C"
            self.status = "review"

    @invariant()
    def check_outcome(self):
        if self.mode != "A":
            assert self.posts <= 1
        if self.status == "confirmed":
            assert self.charged and not self.reserved
        if self.status == "review":
            assert self.reserved


TestRecoveryModel = RecoveryModel.TestCase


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
