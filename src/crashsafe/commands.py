from uuid import UUID, uuid4

from psycopg import Connection

from crashsafe.domain import TERMINAL
from crashsafe.store import Conflict, add_plan, event, make_run, save_decision, transition


def owned_run(conn: Connection, session_id: UUID, run_id: UUID, *, lock=False) -> dict:
    suffix = " FOR UPDATE" if lock else ""
    run = conn.execute(
        "SELECT * FROM runs WHERE session_id=%s AND id=%s" + suffix,
        (session_id, run_id),
    ).fetchone()
    if not run:
        raise Conflict("run_missing")
    return run


def current_plan(conn: Connection, run: dict):
    return conn.execute(
        "SELECT * FROM plans WHERE run_id=%s AND version=%s", (run["id"], run["plan_version"])
    ).fetchone()


def fault(conn: Connection, run: dict, kind: str) -> None:
    if run["status"] in TERMINAL or run["status"] == "deciding":
        raise Conflict("fault_point_passed")
    inserted = conn.execute(
        "INSERT INTO faults(run_id,kind) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING kind",
        (run["id"], kind),
    ).fetchone()
    if not inserted:
        raise Conflict("fault_already_set")
    event(conn, run["id"], "fault", fault=kind, state="queued")


def apply(conn: Connection, run: dict, action: str, payload) -> None:
    if action == "fault":
        fault(conn, run, payload.fault)
        return
    if run["status"] in TERMINAL:
        raise Conflict("already_closed")
    if action == "cancel":
        conn.execute(
            "UPDATE runs SET fence=fence+1, lease_until=NULL, owner_slot=NULL WHERE id=%s",
            (run["id"],),
        )
        if run["refund_posts"]:
            # Only the full variant reserves funds. Any admitted send may have moved money.
            event(conn, run["id"], "review", step="refund", reason="cancelled_after_admission")
            transition(conn, run["id"], "needs_human", "cancelled_after_admission")
        else:
            transition(conn, run["id"], "cancelled", "cancelled_by_visitor")
        return
    if (
        run["status"] not in ("waiting_approval", "approved")
        or run["refund_posts"]
        or payload.plan_version != run["plan_version"]
    ):
        raise Conflict("approval_expired")
    if action == "plan":
        add_plan(conn, run, payload.amount_minor, manual_required=True)
        transition(conn, run["id"], "waiting_approval", "plan_changed")
    elif action == "approve":
        if run["status"] != "waiting_approval":
            raise Conflict("approval_expired")
        plan = conn.execute(
            """UPDATE plans SET approval='visitor', approved_at=clock_timestamp()
               WHERE run_id=%s AND version=%s AND revoked_at IS NULL AND approval IS NULL
               AND (payload->>'amount_minor')::int=%s RETURNING version""",
            (run["id"], run["plan_version"], payload.amount_minor),
        ).fetchone()
        if not plan:
            raise Conflict("approval_expired")
        event(
            conn,
            run["id"],
            "approved",
            version=run["plan_version"],
            amount_minor=payload.amount_minor,
        )
        transition(conn, run["id"], "approved", "visitor_approved")
    elif action == "continue":
        plan = current_plan(conn, run)
        if run["status"] != "approved" or plan["approval"] != "visitor" or plan["revoked_at"]:
            raise Conflict("approval_required")
        transition(conn, run["id"], "ready", "visitor_continued")
    else:
        raise Conflict("invalid_command")


def replicate(conn: Connection, source: dict, variant: str) -> dict:
    if source["status"] not in TERMINAL or not source["decision"]:
        raise Conflict("source_not_finished")
    if conn.execute(
        "SELECT 1 FROM runs WHERE scenario_id=%s AND variant=%s",
        (source["scenario_id"], variant),
    ).fetchone():
        raise Conflict("variant_already_exists")
    clone = make_run(
        conn,
        source["session_id"],
        variant,
        source["mode"],
        scenario_id=source["scenario_id"],
        visibility_ms=source["visibility_ms"],
        available_minor=source["available_minor"],
        threshold_minor=source["threshold_minor"],
    )
    save_decision(conn, clone, source["decision"], "reused", decision_id=source["decision_id"])
    old = current_plan(conn, source)
    if old and old["payload"]["amount_minor"] != source["decision"]["amount_minor"]:
        clone = owned_run(conn, source["session_id"], clone["id"], lock=True)
        add_plan(conn, clone, old["payload"]["amount_minor"], manual_required=True)
        transition(conn, clone["id"], "waiting_approval", "copied_edited_amount")
    original = conn.execute("SELECT kind FROM faults WHERE run_id=%s", (source["id"],)).fetchone()
    if original and source["decision"]["decision"] == "approve":
        fresh = owned_run(conn, source["session_id"], clone["id"])
        fault(conn, fresh, original["kind"])
    return clone


def record_usage(conn, ident: UUID, reply, quote):
    amounts = reply.usage or (None, None)
    charge = quote(*amounts) if reply.usage else None
    return conn.execute(
        """UPDATE provider_calls SET status=%s, charged_micro=%s, prompt_tokens=%s,
           completion_tokens=%s, elapsed_ms=%s, error_code=%s
           WHERE diagnostic_id=%s AND status='requested' RETURNING held_micro""",
        (
            reply.status,
            charge,
            *amounts,
            reply.elapsed_ms,
            reply.reason if reply.status != "completed" else None,
            ident,
        ),
    ).fetchone()


def finish_model(db, session_id: UUID, run_id: UUID, diagnostic: UUID, reply, quote) -> None:
    with db.transaction() as conn:
        recorded = record_usage(conn, diagnostic, reply, quote)
        if not recorded:
            return
        session = conn.execute(
            """SELECT id FROM sessions WHERE id=%s AND status='active'
               AND expires_at>clock_timestamp() AND present_until>clock_timestamp() FOR UPDATE""",
            (session_id,),
        ).fetchone()
        if not session:
            return
        run = owned_run(conn, session_id, run_id, lock=True)
        if run["status"] != "deciding":
            return
        if reply.usage and quote(*reply.usage) > recorded["held_micro"]:
            transition(conn, run_id, "decision_failed", "billing_envelope_exceeded")
        elif reply.body is None:
            transition(
                conn,
                run_id,
                "decision_unknown" if reply.status == "unknown" else "decision_failed",
                reply.reason,
            )
        else:
            save_decision(conn, run, reply.body, "live", decision_id=uuid4())
