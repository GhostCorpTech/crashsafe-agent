from dataclasses import dataclass
from typing import Literal

Variant = Literal["naive", "checkpoint", "full"]
Mode = Literal["A", "B", "C"]
MAX_POSTS = 3
TERMINAL = frozenset(
    {
        "succeeded",
        "needs_human",
        "failed",
        "rejected",
        "need_info",
        "cancelled",
        "decision_failed",
        "decision_unknown",
    }
)
REASONS = frozenset({"eligible", "duplicate_request", "outside_policy", "missing_details"})
MISSING_FIELDS = frozenset({"order_reference", "reason", "requested_amount"})


class InvalidDecision(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    decision: str
    reason_code: str
    amount_minor: int | None
    missing_fields: tuple[str, ...] = ()


def validate_decision(data: dict, available: int) -> Decision:
    if set(data) - {"decision", "reason_code", "amount_minor", "missing_fields"}:
        raise InvalidDecision("extra_fields")
    action = data.get("decision")
    reason = data.get("reason_code")
    amount = data.get("amount_minor")
    fields = data.get("missing_fields", [])
    if action not in ("approve", "reject", "need_info"):
        raise InvalidDecision("invalid_action")
    if not isinstance(reason, str) or reason not in REASONS:
        raise InvalidDecision("invalid_reason")
    allowed_reasons = {
        "approve": {"eligible"},
        "reject": {"duplicate_request", "outside_policy"},
        "need_info": {"missing_details"},
    }
    if reason not in allowed_reasons[action]:
        raise InvalidDecision("inconsistent_reason")
    if action == "approve":
        if type(amount) is not int or not 0 < amount <= available:
            raise InvalidDecision("invalid_amount")
    elif amount is not None:
        raise InvalidDecision("unexpected_amount")
    if not isinstance(fields, list) or any(
        not isinstance(field, str) or field not in MISSING_FIELDS for field in fields
    ):
        raise InvalidDecision("invalid_missing_fields")
    if (action == "need_info") != bool(fields):
        raise InvalidDecision("invalid_missing_fields")
    return Decision(action, reason, amount, tuple(fields))


def refund_payload(run: dict, amount_minor: int) -> dict:
    return {
        "order_id": str(run["order_id"]),
        "recipient": run["recipient"],
        "currency": run["currency"],
        "amount_minor": amount_minor,
        "merchant_ref": f"refund-{run['id']}",
    }
