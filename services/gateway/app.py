import os
from contextlib import asynccontextmanager
from datetime import datetime
from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from crashsafe.db import Database
from crashsafe.http_support import require_token, storage_errors
from crashsafe.tokens import bearer, digest

Authorization = Annotated[str | None, Header()]
Reference = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9._:-]+$")]


class World(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["A", "B", "C"]
    worker_token: Annotated[str, Field(min_length=24, max_length=128)]
    visibility_ms: Annotated[int, Field(ge=0, le=60_000)] = 0
    expires_at: AwareDatetime


class Refund(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: UUID
    recipient: Reference
    amount_minor: Annotated[int, Field(strict=True, gt=0, le=100_000_000)]
    currency: Literal["RUB", "USD"]
    merchant_ref: Reference


class Notification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refund_receipt_id: UUID
    order_id: UUID
    recipient: Reference
    amount_minor: Annotated[int, Field(strict=True, gt=0, le=100_000_000)]
    currency: Literal["RUB", "USD"]


def record(conn: Connection, world: UUID, kind: str, outcome: str, receipt=None) -> None:
    conn.execute(
        """INSERT INTO gateway_requests(world_id, kind, outcome, receipt_id)
           VALUES (%s, %s, %s, %s)""",
        (world, kind, outcome, receipt),
    )


def active_world(conn: Connection, world: UUID, authorization: str | None) -> dict:
    row = conn.execute(
        """SELECT *, expires_at > clock_timestamp() AS active
           FROM worlds WHERE id = %s FOR SHARE""",
        (world,),
    ).fetchone()
    if not row or not compare_digest(row["worker_token_hash"], digest(bearer(authorization))):
        raise HTTPException(404, "world_not_found")
    if row["closed_at"] or not row["active"]:
        raise HTTPException(410, "world_closed")
    return row


def build_app(dsn: str) -> tuple[FastAPI, Database]:
    db = Database(dsn)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            db.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    storage_errors(app)

    @app.get("/health")
    def health():
        with db.transaction() as conn:
            conn.execute("SELECT 1 FROM worlds LIMIT 1")
        return {"ok": True}

    return app, db


def gateway(dsn: str, control_token: str) -> FastAPI:
    app, db = build_app(dsn)

    @app.put("/control/worlds/{world_id}")
    def new_world(world_id: UUID, body: World, authorization: Authorization = None):
        require_token(authorization, control_token)
        properties = (body.mode, digest(body.worker_token), body.visibility_ms, body.expires_at)
        with db.transaction() as conn:
            created = conn.execute(
                """INSERT INTO worlds(id, mode, worker_token_hash, visibility_ms, expires_at)
                   VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id""",
                (world_id, *properties),
            ).fetchone()
            if not created:
                row = conn.execute("SELECT * FROM worlds WHERE id = %s", (world_id,)).fetchone()
                fields = ("mode", "worker_token_hash", "visibility_ms", "expires_at")
                if not row or row["closed_at"] or tuple(row[k] for k in fields) != properties:
                    raise HTTPException(409, "world_conflict")
        return {"world_id": world_id}

    @app.post("/control/worlds/{world_id}/close")
    def close_world(world_id: UUID, authorization: Authorization = None):
        require_token(authorization, control_token)
        with db.transaction() as conn:
            conn.execute(
                """UPDATE worlds SET closed_at = COALESCE(closed_at, clock_timestamp())
                   WHERE id = %s""",
                (world_id,),
            )
        return {"closed": True}

    @app.delete("/control/worlds/{world_id}")
    def remove_world(world_id: UUID, authorization: Authorization = None):
        require_token(authorization, control_token)
        with db.transaction() as conn:
            deleted = conn.execute(
                "DELETE FROM worlds WHERE id = %s AND closed_at IS NOT NULL RETURNING id",
                (world_id,),
            ).fetchone()
            if (
                not deleted
                and conn.execute("SELECT 1 FROM worlds WHERE id = %s", (world_id,)).fetchone()
            ):
                raise HTTPException(409, "world_open")
        return {"deleted": True}

    @app.post("/work/{world_id}/refunds")
    def refund(
        world_id: UUID,
        body: Refund,
        authorization: Authorization = None,
        idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
    ):
        payload = body.model_dump(mode="json")
        failure = None
        with db.transaction() as conn:
            world = active_world(conn, world_id, authorization)
            key = idempotency_key if world["mode"] == "A" else None
            if world["mode"] == "A" and not key:
                record(conn, world_id, "refund", "key_required")
                failure = (400, "key_required")
            else:
                result = conn.execute(
                    """
                    INSERT INTO payments (receipt_id, world_id, idempotency_key, merchant_ref,
                                          payload, visible_at)
                    VALUES (%s, %s, %s, %s, %s,
                            clock_timestamp() + %s * interval '1 millisecond')
                    ON CONFLICT (world_id, idempotency_key) WHERE idempotency_key IS NOT NULL
                    DO NOTHING RETURNING receipt_id, payload
                    """,
                    (
                        uuid4(),
                        world_id,
                        key,
                        body.merchant_ref,
                        Jsonb(payload),
                        world["visibility_ms"],
                    ),
                ).fetchone()
                outcome = "posted"
                if not result:
                    result = conn.execute(
                        """SELECT receipt_id, payload FROM payments
                           WHERE world_id = %s AND idempotency_key = %s""",
                        (world_id, key),
                    ).fetchone()
                    outcome = "replayed"
                    if result["payload"] != payload:
                        failure = (409, "key_conflict")
                        outcome = "key_conflict"
                record(conn, world_id, "refund", outcome, result["receipt_id"])
        if failure:
            return JSONResponse({"detail": failure[1]}, status_code=failure[0])
        return {"receipt_id": result["receipt_id"], **result["payload"]}

    @app.get("/work/{world_id}/refunds")
    def lookup(
        world_id: UUID,
        merchant_ref: Annotated[str, Query(max_length=128)],
        authorization: Authorization = None,
    ):
        with db.transaction() as conn:
            world = active_world(conn, world_id, authorization)
            if world["mode"] != "B":
                raise HTTPException(405, "lookup_unsupported")
            results = conn.execute(
                """SELECT receipt_id, payload FROM payments
                   WHERE world_id = %s AND merchant_ref = %s AND visible_at <= clock_timestamp()
                   ORDER BY seq""",
                (world_id, merchant_ref),
            ).fetchall()
            record(conn, world_id, "lookup", "found" if results else "empty")
        return {"matches": [{"receipt_id": r["receipt_id"], **r["payload"]} for r in results]}

    @app.put("/work/{world_id}/crm/{effect_id}")
    def crm(
        world_id: UUID, effect_id: UUID, body: Notification, authorization: Authorization = None
    ):
        payload = body.model_dump(mode="json")
        with db.transaction() as conn:
            active_world(conn, world_id, authorization)
            changed = conn.execute(
                """INSERT INTO crm_records(world_id, effect_id, payload) VALUES (%s, %s, %s)
                   ON CONFLICT DO NOTHING RETURNING effect_id""",
                (world_id, effect_id, Jsonb(payload)),
            ).fetchone()
            row = conn.execute(
                "SELECT payload FROM crm_records WHERE world_id = %s AND effect_id = %s",
                (world_id, effect_id),
            ).fetchone()
            valid = row["payload"] == payload
            record(
                conn,
                world_id,
                "crm",
                ("posted" if changed else "replayed") if valid else "conflict",
            )
        if not valid:
            return JSONResponse({"detail": "crm_conflict"}, status_code=409)
        return {"receipt_id": effect_id, **payload}

    @app.post("/work/{world_id}/mail")
    def mail(world_id: UUID, body: Notification, authorization: Authorization = None):
        receipt_id = uuid4()
        payload = body.model_dump(mode="json")
        with db.transaction() as conn:
            active_world(conn, world_id, authorization)
            conn.execute(
                "INSERT INTO mail_acceptances(receipt_id, world_id, payload) VALUES (%s, %s, %s)",
                (receipt_id, world_id, Jsonb(payload)),
            )
            record(conn, world_id, "mail", "accepted", receipt_id)
        return {"receipt_id": receipt_id, **payload}

    return app


def observer(dsn: str, token: str) -> FastAPI:
    app, db = build_app(dsn)

    @app.get("/observe/{world_id}")
    def observe(world_id: UUID, authorization: Authorization = None):
        require_token(authorization, token)
        with db.transaction() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            world = conn.execute(
                "SELECT closed_at FROM worlds WHERE id = %s", (world_id,)
            ).fetchone()
            if not world:
                raise HTTPException(404, "world_not_found")
            payments = conn.execute(
                """SELECT receipt_id, seq, committed_at, visible_at, payload FROM payments
                   WHERE world_id = %s ORDER BY seq""",
                (world_id,),
            ).fetchall()
            requests = conn.execute(
                """SELECT seq, kind, outcome, receipt_id, recorded_at FROM gateway_requests
                   WHERE world_id = %s ORDER BY seq""",
                (world_id,),
            ).fetchall()
            crm = conn.execute(
                "SELECT effect_id, payload FROM crm_records WHERE world_id = %s", (world_id,)
            ).fetchall()
            mail = conn.execute(
                """SELECT receipt_id, payload, accepted_at FROM mail_acceptances
                   WHERE world_id = %s ORDER BY accepted_at""",
                (world_id,),
            ).fetchall()
            at: datetime = conn.execute("SELECT clock_timestamp() AS at").fetchone()["at"]
        return {
            "at": at,
            **world,
            "payments": payments,
            "requests": requests,
            "crm": crm,
            "mail": mail,
        }

    return app


def create_gateway() -> FastAPI:
    return gateway(os.environ["GATEWAY_DSN"], os.environ["CONTROL_TOKEN"])


def create_observer() -> FastAPI:
    return observer(os.environ["OBSERVER_DSN"], os.environ["OBSERVER_TOKEN"])
