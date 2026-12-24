from dataclasses import asdict, dataclass
from datetime import datetime
from secrets import token_urlsafe
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.types.json import Jsonb

from crashsafe.db import Database
from crashsafe.domain import refund_payload, validate_decision
from crashsafe.http_support import digest


class LeaseLost(Exception):
    pass


class Conflict(Exception):
    pass


@dataclass(frozen=True)
class Lease:
    run_id: UUID
    slot: UUID
    fence: int
    check_fence: bool = True


def event(conn: Connection, run_id: UUID, kind: str, **details) -> int:
    row = conn.execute(
        "UPDATE runs SET event_seq = event_seq + 1 WHERE id = %s RETURNING event_seq",
        (run_id,),
    ).fetchone()
    seq = row["event_seq"]
    conn.execute(
        "INSERT INTO events(run_id, seq, kind, details) VALUES (%s, %s, %s, %s)",
        (run_id, seq, kind, Jsonb(details)),
    )
    return seq


def transition(conn: Connection, run_id: UUID, status: str, reason: str) -> None:
    conn.execute(
        "UPDATE runs SET status = %s, version = version + 1 WHERE id = %s", (status, run_id)
    )
    event(conn, run_id, "status", status=status, reason=reason)


def make_session(
    conn: Connection, expires_at: datetime, *, lab: bool = False, active: bool = True
) -> tuple[UUID, str]:
    session_id = uuid4()
    token = token_urlsafe(32)
    conn.execute(
        """INSERT INTO sessions(id, token_hash, status, expires_at, present_until, is_lab)
           VALUES (%s, %s, %s, %s,
                   CASE WHEN %s THEN %s ELSE clock_timestamp() + interval '30 seconds' END,
                   %s)""",
        (
            session_id,
            digest(token),
            "active" if active else "queued",
            expires_at,
            lab,
            expires_at,
            lab,
        ),
    )
    return session_id, token


def make_run(
    conn: Connection,
    session_id: UUID,
    variant: str,
    mode: str,
    *,
    scenario_id: UUID | None = None,
    visibility_ms: int = 1700,
    available_minor: int = 400_000,
    threshold_minor: int = 200_000,
) -> dict:
    run = conn.execute(
        """INSERT INTO runs
           (id, scenario_id, session_id, variant, mode, world_token, visibility_ms, order_id,
            currency, recipient, available_minor, threshold_minor)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'RUB', 'customer-demo', %s, %s)
           RETURNING *""",
        (
            uuid4(),
            scenario_id or uuid4(),
            session_id,
            variant,
            mode,
            token_urlsafe(32),
            visibility_ms,
            uuid4(),
            available_minor,
            threshold_minor,
        ),
    ).fetchone()
    event(conn, run["id"], "scenario_created", variant=variant, mode=mode)
    return run


def add_plan(conn: Connection, run: dict, amount: int, *, manual_required: bool) -> int:
    if type(amount) is not int or not 0 < amount <= run["available_minor"]:
        raise Conflict("invalid_amount")
    plan_number = run["plan_version"] + 1
    conn.execute(
        "UPDATE plans SET revoked_at = clock_timestamp() WHERE run_id = %s AND version = %s",
        (run["id"], run["plan_version"]),
    )
    approval = None if manual_required else "policy"
    conn.execute(
        """INSERT INTO plans(run_id, version, payload, manual_required, approval, approved_at)
           VALUES (%s, %s, %s, %s, %s, CASE WHEN %s THEN NULL ELSE clock_timestamp() END)""",
        (
            run["id"],
            plan_number,
            Jsonb(refund_payload(run, amount)),
            manual_required,
            approval,
            manual_required,
        ),
    )
    conn.execute("UPDATE runs SET plan_version = %s WHERE id = %s", (plan_number, run["id"]))
    event(
        conn,
        run["id"],
        "plan",
        version=plan_number,
        amount_minor=amount,
        manual_required=manual_required,
    )
    return plan_number


def save_decision(
    conn: Connection,
    run: dict,
    raw: dict,
    source: str,
    *,
    decision_id: UUID | None = None,
    lab: bool = False,
) -> UUID:
    decision = validate_decision(raw, run["available_minor"])
    decision_id = decision_id or uuid4()
    conn.execute(
        """UPDATE runs SET decision = %s, decision_id = %s, decision_source = %s
           WHERE id = %s""",
        (Jsonb(asdict(decision)), decision_id, source, run["id"]),
    )
    event(
        conn,
        run["id"],
        "decision",
        decision=decision.decision,
        source=source,
        decision_id=str(decision_id),
    )
    if decision.decision != "approve":
        status = "rejected" if decision.decision == "reject" else "need_info"
        transition(conn, run["id"], status, decision.reason_code)
        return decision_id
    manual = decision.amount_minor > run["threshold_minor"]
    plan_version = add_plan(conn, run, decision.amount_minor, manual_required=manual)
    if lab:
        conn.execute(
            """UPDATE plans SET approval = 'fixture', approved_at = clock_timestamp()
               WHERE run_id = %s AND version = %s""",
            (run["id"], plan_version),
        )
    transition(
        conn,
        run["id"],
        "waiting_approval" if manual and not lab else "ready",
        "manual_approval" if manual and not lab else "decision_saved",
    )
    return decision_id


class WorkerStore:
    def __init__(self, db: Database, run_id: UUID, lease_ms: int, check_fence: bool = True):
        self.db = db
        self.run_id = run_id
        self.lease_ms = lease_ms
        self.check_fence = check_fence

    def claim(self, slot: UUID) -> Lease | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """SELECT r.id FROM runs r JOIN sessions s ON s.id = r.session_id
                   WHERE r.id = %s AND r.status = 'ready' AND r.world_ready
                     AND r.next_wake_at <= clock_timestamp()
                     AND (r.lease_until IS NULL OR r.lease_until <= clock_timestamp())
                     AND s.status = 'active' AND s.expires_at > clock_timestamp()
                     AND s.present_until > clock_timestamp()
                   FOR UPDATE OF r SKIP LOCKED""",
                (self.run_id,),
            ).fetchone()
            if not row:
                return None
            row = conn.execute(
                """UPDATE runs SET owner_slot = %s, fence = fence + 1,
                   lease_until = clock_timestamp() + %s * interval '1 millisecond'
                   WHERE id = %s RETURNING fence""",
                (slot, self.lease_ms, self.run_id),
            ).fetchone()
            event(conn, self.run_id, "claimed", fence=row["fence"])
        return Lease(self.run_id, slot, row["fence"], self.check_fence)

    def guard(self, conn: Connection, lease: Lease) -> dict:
        run = conn.execute(
            "SELECT * FROM runs WHERE id = %s FOR UPDATE", (lease.run_id,)
        ).fetchone()
        if not run:
            raise LeaseLost()
        row = conn.execute(
            """SELECT r.lease_until > clock_timestamp() AND r.status = 'ready'
                      AND s.status = 'active' AND s.expires_at > clock_timestamp()
                      AND s.present_until > clock_timestamp() AS owned
               FROM runs r JOIN sessions s ON s.id = r.session_id WHERE r.id = %s""",
            (lease.run_id,),
        ).fetchone()
        if (
            not row["owned"]
            or run["owner_slot"] != lease.slot
            or (lease.check_fence and run["fence"] != lease.fence)
        ):
            raise LeaseLost()
        return run

    def renew(self, lease: Lease) -> None:
        with self.db.transaction() as conn:
            run = self.guard(conn, lease)
            conn.execute(
                """UPDATE runs SET lease_until = clock_timestamp() + %s * interval '1 millisecond'
                   WHERE id = %s""",
                (self.lease_ms, lease.run_id),
            )
            if run["fence"] != lease.fence:
                event(
                    conn,
                    lease.run_id,
                    "stale_write",
                    attempted=lease.fence,
                    current=run["fence"],
                    operation="renew",
                )

    def yield_until(self, conn: Connection, until_ms: int) -> None:
        conn.execute(
            """UPDATE runs SET owner_slot = NULL, lease_until = NULL,
               next_wake_at = clock_timestamp() + %s * interval '1 millisecond' WHERE id = %s""",
            (until_ms, self.run_id),
        )

    def approved_payload(self, conn: Connection, run: dict) -> dict:
        plan = conn.execute(
            """SELECT * FROM plans WHERE run_id = %s AND version = %s""",
            (run["id"], run["plan_version"]),
        ).fetchone()
        if not plan or not plan["approval"] or plan["revoked_at"]:
            raise Conflict("approval_required")
        payload = plan["payload"]
        amount = payload["amount_minor"]
        if payload != refund_payload(run, amount) or not 0 < amount <= run["available_minor"]:
            raise Conflict("plan_mismatch")
        if plan["manual_required"] and plan["approval"] not in ("visitor", "fixture"):
            raise Conflict("manual_approval_required")
        return payload
