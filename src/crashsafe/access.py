import argparse
import os
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import HTTPException
from psycopg import Connection

from crashsafe.db import Database
from crashsafe.http_support import digest
from crashsafe.store import make_session


def create_key(conn: Connection, limit: int) -> tuple[UUID, str]:
    identity, token = uuid4(), token_urlsafe(32)
    conn.execute(
        "INSERT INTO access_keys(id, key_hash, daily_limit) VALUES (%s, %s, %s)",
        (identity, digest(token), limit),
    )
    return identity, token


def spend_limit() -> int:
    amount = Decimal(os.getenv("DEMO_DAILY_BUDGET_USD") or "0")
    return int(amount * 1_000_000) if amount.is_finite() and amount > 0 else 0


def issue_session(db: Database, token: str, host: str) -> tuple[UUID, str]:
    with db.transaction() as conn:
        attempts = conn.execute(
            """INSERT INTO request_limits(source_hash, bucket, attempts)
               VALUES (%s, date_trunc('minute', clock_timestamp()), 1)
               ON CONFLICT (source_hash, bucket) DO UPDATE SET attempts = request_limits.attempts + 1
               RETURNING attempts""",
            (digest(host),),
        ).fetchone()
    if attempts["attempts"] > 15:
        raise HTTPException(429, "too_many_requests")
    with db.transaction() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(57660001)")
        key_id = None
        if token:
            key = conn.execute(
                """SELECT id FROM access_keys WHERE key_hash = %s AND revoked_at IS NULL
                   AND expires_at > clock_timestamp()""",
                (digest(token),),
            ).fetchone()
            if not key:
                raise HTTPException(401, "invalid_demo_key")
            key_id = key["id"]
        counts = conn.execute(
            """SELECT COUNT(*) FILTER(WHERE status='active') AS active,
               COUNT(*) FILTER(WHERE status='queued') AS queued FROM sessions WHERE NOT is_lab"""
        ).fetchone()
        limit = int(os.getenv("DEMO_MAX_SESSIONS", "6"))
        if counts["queued"] >= max(2, 3 * limit):
            raise HTTPException(429, "queue_full")
        session, secret = make_session(
            conn,
            datetime.now(UTC) + timedelta(minutes=15),
            active=counts["active"] < limit and not counts["queued"],
        )
        conn.execute("UPDATE sessions SET key_id=%s WHERE id=%s", (key_id, session))
    return session, secret


def authorized(conn: Connection, session_id: UUID, token: str, *, locked: bool = False) -> dict:
    suffix = " FOR UPDATE" if locked else ""
    session = conn.execute(
        """SELECT id, key_id, status, expires_at FROM sessions
           WHERE id=%s AND token_hash=%s AND NOT is_lab AND status <> 'closed'
           AND expires_at > clock_timestamp() AND present_until > clock_timestamp()"""
        + suffix,
        (session_id, digest(token)),
    ).fetchone()
    if not session:
        raise HTTPException(401, "session_expired")
    if (
        session["key_id"]
        and not conn.execute(
            """SELECT id FROM access_keys WHERE id=%s AND expires_at>clock_timestamp() AND revoked_at IS NULL""",
            (session["key_id"],),
        ).fetchone()
    ):
        raise HTTPException(401, "access_expired")
    return session


def rate_command(conn: Connection, session_id: UUID) -> None:
    row = conn.execute(
        """UPDATE sessions SET commands_in_window =
                CASE WHEN quota_window < clock_timestamp() - interval '1 minute'
                     THEN 1 ELSE commands_in_window + 1 END,
             quota_window = CASE WHEN quota_window < clock_timestamp() - interval '1 minute'
                                 THEN clock_timestamp() ELSE quota_window END
           WHERE id=%s RETURNING commands_in_window""",
        (session_id,),
    ).fetchone()
    if row["commands_in_window"] > 45:
        raise HTTPException(429, "command_rate_limited")


def reserve(conn: Connection, run_id: UUID, key_id: UUID, max_cost: int) -> UUID:
    if key_id is None:
        raise HTTPException(403, "demo_key_required")
    conn.execute("SELECT pg_advisory_xact_lock(57660002)")
    key = conn.execute(
        """SELECT daily_limit FROM access_keys WHERE id=%s AND revoked_at IS NULL
           AND expires_at > clock_timestamp() FOR UPDATE""",
        (key_id,),
    ).fetchone()
    if not key:
        raise HTTPException(401, "access_expired")
    usage = conn.execute(
        """SELECT COUNT(*) FILTER (WHERE status <> 'provider_failed') AS total,
             COUNT(*) FILTER (WHERE status <> 'provider_failed' AND key_id=%s) AS personal,
             COALESCE(SUM(COALESCE(charged_micro,held_micro)),0) AS cost
           FROM provider_calls WHERE day=(clock_timestamp() AT TIME ZONE 'utc')::date""",
        (key_id,),
    ).fetchone()
    if (
        usage["total"] >= int(os.getenv("DEMO_SERVER_RUNS", "100"))
        or usage["personal"] >= key["daily_limit"]
    ):
        raise HTTPException(429, "daily_runs_exhausted")
    if max_cost <= 0 or usage["cost"] + max_cost > spend_limit():
        raise HTTPException(429, "daily_budget_exhausted")
    diagnostic = uuid4()
    conn.execute(
        "INSERT INTO provider_calls(diagnostic_id, run_id, key_id, held_micro) VALUES (%s,%s,%s,%s)",
        (diagnostic, run_id, key_id, max_cost),
    )
    return diagnostic


def quote(tokens_in: int, tokens_out: int) -> int:
    rate_in = Decimal(os.environ["INPUT_USD_PER_MILLION"])
    rate_out = Decimal(os.environ["OUTPUT_USD_PER_MILLION"])
    if not all(v.is_finite() and v > 0 for v in (rate_in, rate_out)):
        raise ValueError("invalid_price")
    return int(
        (rate_in * tokens_in + rate_out * tokens_out).to_integral_value(rounding=ROUND_CEILING)
    )


def main():
    parser = argparse.ArgumentParser(description="Manage access to the live decision service")
    tasks = parser.add_subparsers(dest="action", required=True)
    create = tasks.add_parser("create-key")
    create.add_argument("--daily-limit", type=int, default=5)
    tasks.add_parser("list-keys")
    for action in ("revoke-key", "extend-key"):
        sub = tasks.add_parser(action)
        sub.add_argument("id", type=UUID)
        if action == "extend-key":
            sub.add_argument("--days", type=int, default=30, choices=range(1, 366), metavar="DAYS")
    args = parser.parse_args()
    db = Database(os.environ["AGENT_DSN"])
    try:
        with db.transaction() as conn:
            if args.action == "create-key":
                if not 1 <= args.daily_limit <= 10000:
                    parser.error("limit must be between 1 and 10000")
                key_id, key = create_key(conn, args.daily_limit)
            elif args.action == "list-keys":
                rows = conn.execute(
                    "SELECT id, daily_limit, expires_at, revoked_at FROM access_keys ORDER BY created_at DESC"
                ).fetchall()
                for row in rows:
                    print(
                        row["id"],
                        row["daily_limit"],
                        row["expires_at"],
                        "revoked" if row["revoked_at"] else "issued",
                    )
            else:
                if args.action == "extend-key":
                    row = conn.execute(
                        """UPDATE access_keys SET expires_at=greatest(expires_at,clock_timestamp())
                           + %s * interval '1 day' WHERE id=%s AND revoked_at IS NULL RETURNING id""",
                        (args.days, args.id),
                    ).fetchone()
                else:
                    row = conn.execute(
                        """UPDATE access_keys SET revoked_at=clock_timestamp()
                           WHERE id=%s AND revoked_at IS NULL RETURNING id""",
                        (args.id,),
                    ).fetchone()
                if not row:
                    parser.error("access key missing or revoked")
        if args.action == "create-key":
            print(key_id)
            print(f"#/?key={key}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
