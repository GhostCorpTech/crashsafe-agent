from dataclasses import dataclass

VARIANTS = ("naive", "checkpoint", "full")
MODES = ("A", "B", "C")


@dataclass(frozen=True)
class Fault:
    id: str
    action: str
    point: str | None
    count: int


FAULTS = (
    Fault("F01", "kill", "before_plan", 50),
    Fault("F02", "kill", "after_plan", 50),
    Fault("F03", "kill", "after_admission", 80),
    Fault("F04", "kill", "proxy_received", 80),
    Fault("F05", "kill", "after_gateway_commit", 100),
    Fault("F06", "kill", "after_receipt", 80),
    Fault("F07", "kill", "after_result", 60),
    Fault("F08", "drop_after", None, 100),
    Fault("F09", "delay", None, 80),
    Fault("F10", "error_after", None, 80),
    Fault("F11", "freeze", "before_send", 80),
    Fault("F12", "freeze", "after_receipt", 80),
    Fault("F13", "drop_before", None, 60),
    Fault("F14", "restart_agent", "after_admission", 10),
    Fault("F15", "restart_gateway", "after_gateway_commit", 10),
)
BY_ID = {fault.id: fault for fault in FAULTS}
CLEAN = Fault("clean", "none", None, 0)
SMOKE = ("F03", "F05", "F08", "F09", "F13")
MUTATIONS = (
    ("no_reconcile", "A", "F08"),
    ("no_window", "B", "F08"),
    ("unsafe_retry_b", "B", "F08"),
    ("unstable_key", "A", "F08"),
    ("no_fence", "A", "F12"),
)
