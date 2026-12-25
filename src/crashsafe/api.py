import asyncio
import json
import os
import signal
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from crashsafe.access import authorized, issue_session, quote, rate_command, reserve
from crashsafe.commands import apply, current_plan, finish_model, owned_run, replicate
from crashsafe.db import Database
from crashsafe.decision import EXAMPLES, decide_while_connected, live_cap
from crashsafe.domain import TERMINAL, Mode, Variant
from crashsafe.http_support import storage_errors
from crashsafe.store import Conflict, make_run, save_decision, transition
from crashsafe.tokens import bearer, digest


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command_id: UUID


class NewRun(Input):
    variant: Variant
    mode: Mode


class Start(Input):
    example: str | None = Field(default=None, max_length=24)
    text: str | None = Field(default=None, max_length=700)
    consent: bool = False


class Approval(Input):
    plan_version: int = Field(strict=True, gt=0)
    amount_minor: int = Field(strict=True, gt=0, le=400000)


class Continue(Input):
    plan_version: int = Field(strict=True, gt=0)


class Fault(Input):
    fault: str = Field(pattern=r"^(kill|freeze|drop_after)$")


class Comparison(Input):
    variant: Variant


def credentials(request: Request) -> tuple[UUID, str]:
    identity, _, token = bearer(request.headers.get("authorization")).partition(".")
    try:
        return UUID(identity), token
    except ValueError:
        raise HTTPException(401, "session_required") from None


def state(conn: Connection, run: dict) -> dict:
    public = {
        key: run[key]
        for key in (
            "id",
            "status",
            "variant",
            "mode",
            "version",
            "plan_version",
            "currency",
            "decision",
            "decision_source",
            "decision_id",
            "order_id",
            "available_minor",
            "threshold_minor",
            "returned_minor",
            "reserved_minor",
            "refund_posts",
            "fence",
            "recovery",
            "scenario_id",
            "event_seq",
            "created_at",
            "world_ready",
        )
    }
    plan = current_plan(conn, run)
    public["amount_minor"] = plan["payload"]["amount_minor"] if plan else None
    public["approved"] = bool(plan and plan["approval"] and not plan["revoked_at"])
    public["fault"] = conn.execute(
        "SELECT kind, status FROM faults WHERE run_id=%s", (run["id"],)
    ).fetchone()
    public["effects"] = conn.execute(
        """SELECT step,state,posts,probes FROM effects WHERE run_id=%s ORDER BY step""",
        (run["id"],),
    ).fetchall()
    public["usage"] = conn.execute(
        """SELECT diagnostic_id, status, charged_micro, prompt_tokens, completion_tokens,
           elapsed_ms, error_code FROM provider_calls WHERE run_id=%s""",
        (run["id"],),
    ).fetchone()
    public["terminal"] = run["status"] in TERMINAL
    return public


def command(conn, session_id, payload, action, callback):
    fingerprint = digest(action + payload.model_dump_json())
    previous = conn.execute(
        "SELECT * FROM commands WHERE session_id=%s AND id=%s", (session_id, payload.command_id)
    ).fetchone()
    if previous:
        if fingerprint != previous["fingerprint"]:
            raise Conflict("command_conflict")
        return previous["result"], None
    rate_command(conn, session_id)
    result, ticket = callback()
    conn.execute(
        "INSERT INTO commands(session_id,id,fingerprint,result) VALUES (%s,%s,%s,%s)",
        (session_id, payload.command_id, fingerprint, Jsonb(result)),
    )
    return result, ticket


def session_command(db, request, payload, path, callback):
    sid, token = credentials(request)
    with db.transaction() as conn:
        session = authorized(conn, sid, token, locked=True)
        if session["status"] != "active":
            raise HTTPException(409, "session_queued")
        return command(conn, sid, payload, path, lambda: callback(conn, session))


def space(conn, sid):
    counts = conn.execute(
        """SELECT COUNT(*) AS n, count(*) FILTER(WHERE status IN
            ('draft','deciding','waiting_approval','approved','ready')) AS busy
           FROM runs WHERE session_id=%s""",
        (sid,),
    ).fetchone()
    if counts["busy"]:
        raise Conflict("finish_current_run")
    if counts["n"] >= 20:
        raise HTTPException(429, "session_limit")


def get_session(db, request: Request, *, touch=False) -> dict:
    sid, secret = credentials(request)
    with db.transaction() as conn:
        session = authorized(conn, sid, secret, locked=touch)
        if touch:
            conn.execute(
                """UPDATE sessions SET present_until=least(expires_at,clock_timestamp()+interval '30 seconds'),
                   touched_at=clock_timestamp() WHERE id=%s""",
                (sid,),
            )
        recent = conn.execute(
            """SELECT id,status,mode,variant FROM runs WHERE session_id=%s ORDER BY created_at DESC""",
            (sid,),
        ).fetchall()
        queue = (
            conn.execute(
                """SELECT count(*) AS place FROM sessions WHERE status='queued'
               AND created_at<=(SELECT created_at FROM sessions WHERE id=%s)""",
                (sid,),
            ).fetchone()["place"]
            if session["status"] == "queued"
            else 0
        )
    return {
        "id": sid,
        "status": session["status"],
        "expires_at": session["expires_at"],
        "key": bool(session["key_id"]),
        "live": bool(session["key_id"] and live_cap()),
        "can_freeze": os.name == "nt" or hasattr(signal, "SIGSTOP"),
        "queue_position": queue,
        "runs": recent,
    }


class RequestBoundary:
    """Refuse unexpected bodies and mark responses as private.

    This is plain ASGI on purpose. The decorator form of HTTP middleware wraps the receive
    channel, after which `request.is_disconnected()` never reports a closed tab and an
    abandoned model call runs to completion at our expense.
    """

    def __init__(self, app):
        self.app = app

    @staticmethod
    def refusal(method: str, headers: Headers) -> tuple[int, str] | None:
        if method in ("GET", "HEAD"):
            return None
        if not headers.get("content-type", "").startswith("application/json"):
            return 415, "json_required"
        length = headers.get("content-length", "")
        if not length.isdecimal():
            return 411, "length_required"
        if int(length) > 8192:
            return 413, "body_too_large"
        if headers.get("sec-fetch-site") == "cross-site":
            return 403, "cross_site"
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def private(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["Referrer-Policy"] = "no-referrer"
            await send(message)

        refused = self.refusal(scope["method"], Headers(scope=scope))
        if refused:
            await JSONResponse({"detail": refused[1]}, status_code=refused[0])(
                scope, receive, private
            )
            return
        await self.app(scope, receive, private)


def create_api() -> FastAPI:
    db = Database(os.environ["AGENT_DSN"], pool_size=16)
    witness = httpx.Client(
        base_url=os.environ["OBSERVER_URL"],
        headers={"Authorization": "Bearer " + os.environ["OBSERVER_TOKEN"]},
        trust_env=False,
        timeout=3,
    )

    @asynccontextmanager
    async def lifetime(_app: FastAPI):
        try:
            yield
        finally:
            witness.close()
            db.close()

    app = FastAPI(lifespan=lifetime, docs_url=None, redoc_url=None, openapi_url=None)
    storage_errors(app)

    @app.exception_handler(Conflict)
    async def conflict(_req: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def validation(_req: Request, _exc: RequestValidationError):
        return JSONResponse({"detail": "invalid_request"}, status_code=422)

    app.add_middleware(RequestBoundary)

    @app.get("/api/v1/health")
    def health():
        with db.transaction() as conn:
            conn.execute("SELECT 1 FROM faults LIMIT 1")
        return {"ok": True}

    @app.post("/api/v1/sessions")
    def create_session(request: Request):
        host = request.client.host if request.client else "local"
        sid, token = issue_session(db, bearer(request.headers.get("authorization")), host)
        return {"id": sid, "token": f"{sid}.{token}"}

    @app.post("/api/v1/heartbeat")
    def heartbeat(request: Request):
        return get_session(db, request, touch=True)

    @app.post("/api/v1/close")
    def close_session(request: Request):
        sid, token = credentials(request)
        with db.transaction() as conn:
            authorized(conn, sid, token, locked=True)
            conn.execute(
                "UPDATE sessions SET status='closed',closed_at=clock_timestamp() WHERE id=%s",
                (sid,),
            )
        return {"closed": True}

    @app.post("/api/v1/scenarios")
    def create(request: Request, body: NewRun):
        def new(conn, session):
            space(conn, session["id"])
            run = make_run(conn, session["id"], body.variant, body.mode)
            return {"id": str(run["id"])}, None

        return session_command(db, request, body, "create", new)[0]

    @app.post("/api/v1/runs/{run_id}/start")
    async def start(run_id: UUID, body: Start, request: Request):
        def begin(conn, session):
            run = owned_run(conn, session["id"], run_id, lock=True)
            if run["status"] != "draft":
                raise Conflict("decision_already_requested")
            if body.example in EXAMPLES and body.text is None:
                save_decision(conn, run, EXAMPLES[body.example], "recorded")
                return {"id": str(run_id)}, None
            if (
                body.example is not None
                or not body.text
                or not body.text.strip()
                or not body.consent
            ):
                raise Conflict("valid_example_or_consent_required")
            if not session["key_id"]:
                raise HTTPException(403, "demo_key_required")
            ceiling = live_cap()
            if not ceiling:
                raise HTTPException(503, "live_disabled")
            ticket = reserve(conn, run_id, session["key_id"], ceiling)
            transition(conn, run_id, "deciding", "decision_requested")
            return {"id": str(run_id)}, (session["id"], ticket, run["available_minor"])

        answer, ticket = await run_in_threadpool(
            session_command, db, request, body, f"start:{run_id}", begin
        )
        if ticket:
            sid, diagnostic, balance = ticket
            reply = await decide_while_connected(request, body.text, balance)
            await run_in_threadpool(finish_model, db, sid, run_id, diagnostic, reply, quote)
        return answer

    def change(request, run_id, body, action):
        def mutate(conn, session):
            run = owned_run(conn, session["id"], run_id, lock=True)
            apply(conn, run, action, body)
            return {"id": str(run_id)}, None

        return session_command(db, request, body, f"{action}:{run_id}", mutate)[0]

    @app.post("/api/v1/runs/{run_id}/approve")
    def approve(request: Request, run_id: UUID, body: Approval):
        return change(request, run_id, body, "approve")

    @app.post("/api/v1/runs/{run_id}/plan")
    def edit(request: Request, run_id: UUID, body: Approval):
        return change(request, run_id, body, "plan")

    @app.post("/api/v1/runs/{run_id}/continue")
    def resume(request: Request, run_id: UUID, body: Continue):
        return change(request, run_id, body, "continue")

    @app.post("/api/v1/runs/{run_id}/cancel")
    def cancel(request: Request, run_id: UUID, body: Input):
        return change(request, run_id, body, "cancel")

    @app.post("/api/v1/runs/{run_id}/faults")
    def fault(request: Request, run_id: UUID, body: Fault):
        if body.fault == "freeze" and os.name != "nt" and not hasattr(signal, "SIGSTOP"):
            raise HTTPException(409, "requires_linux")
        return change(request, run_id, body, "fault")

    @app.post("/api/v1/runs/{run_id}/compare")
    def compare(request: Request, run_id: UUID, body: Comparison):
        def clone(conn, session):
            space(conn, session["id"])
            run = owned_run(conn, session["id"], run_id, lock=True)
            result = replicate(conn, run, body.variant)
            return {"id": str(result["id"])}, None

        return session_command(db, request, body, f"compare:{run_id}", clone)[0]

    def read_run(sid, token, run_id, cursor):
        with db.transaction() as conn:
            authorized(conn, sid, token)
            run = owned_run(conn, sid, run_id)
            events = conn.execute(
                """SELECT seq,kind,details,at FROM events WHERE run_id=%s AND seq>%s AND seq<=%s
                   ORDER BY seq""",
                (run_id, cursor, run["event_seq"]),
            ).fetchall()
            return {"run": state(conn, run), "events": events}

    @app.get("/api/v1/runs/{run_id}")
    def detail(request: Request, run_id: UUID):
        return read_run(*credentials(request), run_id, 0)

    @app.get("/api/v1/runs/{run_id}/events")
    async def stream(request: Request, run_id: UUID):
        sid, token = credentials(request)
        try:
            after = int(request.headers.get("last-event-id", "0"))
            if not 0 <= after < 2**63:
                raise ValueError()
        except ValueError as exc:
            raise HTTPException(400, "invalid_cursor") from exc
        first = await run_in_threadpool(read_run, sid, token, run_id, after)

        async def live():
            frame = first
            cursor = after
            ticks = 0
            while True:
                if await request.is_disconnected():
                    return
                seq = frame["run"]["event_seq"]
                if seq > cursor or not ticks:
                    cursor = seq
                    data = json.dumps(jsonable_encoder(frame), separators=(",", ":"))
                    yield f"id: {seq}\ndata: {data}\n\n"
                elif ticks % 25 == 0:
                    yield ": keepalive\n\n"
                if frame["run"]["terminal"]:
                    return
                await asyncio.sleep(0.2)
                ticks += 1
                try:
                    frame = await run_in_threadpool(read_run, sid, token, run_id, cursor)
                except HTTPException:
                    return

        return StreamingResponse(
            live(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )

    @app.get("/api/v1/runs/{run_id}/ledger")
    def ledger(request: Request, run_id: UUID):
        sid, token = credentials(request)
        with db.transaction() as conn:
            authorized(conn, sid, token)
            run = owned_run(conn, sid, run_id)
        if not run["world_ready"]:
            return {"payments": [], "requests": [], "crm": [], "mail": [], "at": None}
        try:
            return witness.get(f"/observe/{run_id}").raise_for_status().json()
        except httpx.HTTPError as exc:
            raise HTTPException(503, "observer_unavailable") from exc

    if os.getenv("WEB_DIST"):
        app.mount("/", StaticFiles(directory=Path(os.environ["WEB_DIST"]), html=True), name="web")
    return app
