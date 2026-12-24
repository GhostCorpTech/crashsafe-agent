import time
from uuid import uuid5

from psycopg import Connection
from psycopg.types.json import Jsonb

from crashsafe.barriers import Barrier
from crashsafe.domain import MAX_POSTS
from crashsafe.gateway_client import GatewayClient, Result
from crashsafe.store import Conflict, Lease, WorkerStore, event, transition

COMPLETED = {"confirmed", "reconciled"}
PROBE_GAPS_MS = (250, 500, 1000, 1500)
ABLATIONS = {"no_reconcile", "no_window", "unsafe_retry_b", "no_fence", "unstable_key"}


def after_unknown(step: str, mode: str) -> str:
    if step == "crm" or (step == "refund" and mode == "A"):
        return "replay"
    if step == "refund" and mode == "B":
        return "lookup"
    return "review"


class Workflow:
    def __init__(
        self,
        store: WorkerStore,
        lease: Lease,
        client: GatewayClient,
        barrier: Barrier,
        *,
        window_ms: int,
        ablation: str = "",
    ):
        self.store = store
        self.lease = lease
        self.client = client
        self.barrier = barrier
        self.run_id = lease.run_id
        self.window_ms = window_ms
        self.ablation = ablation

    def hit(self, point: str, step: str) -> None:
        if step == "refund":
            self.barrier(point, self.run_id, self.lease.fence)

    def prepare(self, step: str) -> None:
        self.hit("before_plan", step)
        with self.store.db.transaction() as conn:
            run = self.store.guard(conn, self.lease)
            plan = self.store.approved_payload(conn, run)
            if step == "refund":
                payload = plan
            else:
                receipt = run["refund_receipt"]
                if not receipt:
                    raise Conflict("refund_not_confirmed")
                payload = {k: v for k, v in plan.items() if k != "merchant_ref"}
                payload["refund_receipt_id"] = receipt["receipt_id"]
            identity = uuid5(self.run_id, step)
            row = conn.execute(
                """INSERT INTO effects(id, run_id, step, plan_version, payload, idempotency_key)
                   VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id""",
                (
                    identity,
                    self.run_id,
                    step,
                    run["plan_version"],
                    Jsonb(payload),
                    f"refund:v1:{self.run_id}:refund"
                    if step == "refund" and run["mode"] == "A"
                    else None,
                ),
            ).fetchone()
            if row:
                event(conn, self.run_id, "effect_planned", step=step)
            elif run["variant"] == "naive" and step != "refund":
                # Naive restarts with a new refund receipt. Diagnostics follow this attempt.
                conn.execute(
                    "UPDATE effects SET payload = %s WHERE run_id = %s AND step = %s",
                    (Jsonb(payload), self.run_id, step),
                )
        self.hit("after_plan", step)

    def unknown(self, conn: Connection, step: str, reason: str) -> None:
        conn.execute(
            """UPDATE effects SET state = 'unknown',
                 unknown_at = COALESCE(unknown_at, clock_timestamp()),
                 reconcile_by = COALESCE(reconcile_by, clock_timestamp() + %s * interval '1 millisecond'),
                 next_probe_at = COALESCE(next_probe_at, clock_timestamp())
               WHERE run_id = %s AND step = %s""",
            (self.window_ms, self.run_id, step),
        )
        event(conn, self.run_id, "effect_unknown", step=step, reason=reason)

    def review(self, conn: Connection, step: str, reason: str) -> None:
        conn.execute(
            """INSERT INTO reviews(run_id, step, reason) VALUES (%s, %s, %s)
               ON CONFLICT DO NOTHING""",
            (self.run_id, step, reason),
        )
        conn.execute(
            "UPDATE effects SET state = 'needs_human' WHERE run_id = %s AND step = %s",
            (self.run_id, step),
        )
        event(conn, self.run_id, "review", step=step, reason=reason)
        transition(conn, self.run_id, "needs_human", reason)

    def choose(self, conn: Connection, run: dict, effect: dict) -> str:
        step = effect["step"]
        if run["variant"] == "full" and effect["state"] == "unknown":
            policy = after_unknown(step, run["mode"])
            if self.ablation == "no_reconcile" or policy == "review":
                self.review(conn, step, "provider_cannot_confirm")
                return "stop"
            if policy == "lookup":
                if self.ablation == "unsafe_retry_b" and effect["last_observation"] == "empty":
                    return "replay"
                return "lookup" if effect["probe_due"] else "wait"
            return "replay"
        if (
            run["variant"] == "checkpoint"
            and step == "refund"
            and run["mode"] == "B"
            and effect["posts"] > effect["probes"]
        ):
            return "lookup"
        return "send"

    def admit(self, conn: Connection, run: dict, effect: dict, kind: str) -> int | None:
        step = effect["step"]
        if kind != "lookup" and effect["posts"] >= MAX_POSTS:
            self.review(conn, step, "attempts_exhausted")
            return None
        if kind != "lookup":
            if step == "refund":
                payload = self.store.approved_payload(conn, run)
                if effect["payload"] != payload or effect["plan_version"] != run["plan_version"]:
                    raise Conflict("plan_mismatch")
                reserve = (
                    payload["amount_minor"] if run["variant"] == "full" else run["reserved_minor"]
                )
                conn.execute(
                    "UPDATE runs SET refund_posts = refund_posts + 1, reserved_minor = %s WHERE id = %s",
                    (reserve, self.run_id),
                )
            state = "sent" if run["variant"] == "full" and kind == "send" else effect["state"]
            conn.execute(
                "UPDATE effects SET posts = posts + 1, state = %s WHERE run_id = %s AND step = %s",
                (state, self.run_id, step),
            )
        else:
            delay = PROBE_GAPS_MS[min(effect["probes"], len(PROBE_GAPS_MS) - 1)]
            conn.execute(
                """UPDATE effects SET probes = probes + 1,
                     next_probe_at = LEAST(reconcile_by, clock_timestamp() + %s * interval '1 millisecond')
                   WHERE run_id = %s AND step = %s""",
                (delay, self.run_id, step),
            )
        attempt = conn.execute(
            """INSERT INTO attempts(run_id, step, kind, fence) VALUES (%s, %s, %s, %s)
               RETURNING id""",
            (self.run_id, step, kind, self.lease.fence),
        ).fetchone()
        event(
            conn,
            self.run_id,
            "effect_attempt",
            step=step,
            kind_of_attempt=kind,
            number=effect["probes" if kind == "lookup" else "posts"] + 1,
            fence=self.lease.fence,
        )
        return attempt["id"]

    def call(self, step: str, effect: dict, kind: str, variant: str) -> Result:
        payload = effect["payload"]
        if kind == "lookup":
            return self.client.lookup(payload)
        key = effect["idempotency_key"]
        if key and (variant == "naive" or self.ablation == "unstable_key"):
            key = f"{key}:{effect['posts'] + 1}"
        path = {"refund": "refunds", "crm": f"crm/{effect['id']}", "mail": "mail"}[step]
        # The naive variant does not preserve the CRM write identity across different refunds.
        if step == "crm" and variant == "naive":
            path = f"crm/{uuid5(effect['id'], payload['refund_receipt_id'])}"
        return self.client.send(path, payload, key=key, put=step == "crm")

    def confirm(self, conn: Connection, effect: dict, result: Result, recovered: bool) -> None:
        state = "reconciled" if recovered else "confirmed"
        step = effect["step"]
        conn.execute(
            "UPDATE effects SET state = %s, receipt = %s WHERE run_id = %s AND step = %s",
            (state, Jsonb(result.receipt), self.run_id, step),
        )
        if step == "refund":
            conn.execute(
                """UPDATE runs SET refund_receipt = %s, reserved_minor = 0, returned_minor = %s,
                   recovery = %s WHERE id = %s""",
                (Jsonb(result.receipt), effect["payload"]["amount_minor"], state, self.run_id),
            )
        event(
            conn,
            self.run_id,
            "effect_confirmed",
            step=step,
            state=state,
            receipt_id=result.receipt["receipt_id"],
        )

    def finish(
        self,
        conn: Connection,
        run: dict,
        effect: dict,
        attempt: int,
        kind: str,
        result: Result,
    ) -> str:
        step = effect["step"]
        if run["fence"] != self.lease.fence:
            event(
                conn,
                self.run_id,
                "stale_write",
                attempted=self.lease.fence,
                current=run["fence"],
                operation="result",
            )
        conn.execute(
            "UPDATE attempts SET outcome = %s, reason = %s, receipt_id = %s WHERE id = %s",
            (
                result.kind,
                result.reason,
                result.receipt["receipt_id"] if result.receipt else None,
                attempt,
            ),
        )
        event(
            conn, self.run_id, "effect_result", step=step, outcome=result.kind, reason=result.reason
        )
        if result.kind == "confirmed":
            self.confirm(conn, effect, result, kind in ("lookup", "replay"))
            return "advance"

        if result.kind == "unsafe":
            if run["variant"] == "full" and effect["state"] != "unknown":
                self.unknown(conn, step, result.reason)
            self.review(conn, step, result.reason)
            return "stop"
        if result.kind == "refused" and kind == "send" and effect["posts"] == 0:
            conn.execute(
                "UPDATE effects SET state = 'failed' WHERE run_id = %s AND step = %s",
                (self.run_id, step),
            )
            if step == "refund":
                conn.execute("UPDATE runs SET reserved_minor = 0 WHERE id = %s", (self.run_id,))
            transition(conn, self.run_id, "failed", result.reason)
            return "stop"
        if kind == "lookup":
            conn.execute(
                "UPDATE effects SET last_observation = %s WHERE run_id = %s AND step = %s",
                (result.kind, self.run_id, step),
            )
            if run["variant"] == "checkpoint":
                if result.kind == "empty":
                    return "stay"
                self.review(conn, step, "lookup_unavailable")
                return "stop"
            if effect["window_elapsed"] or self.ablation == "no_window":
                self.review(conn, step, "reconciliation_window_elapsed")
                return "stop"
        elif run["variant"] != "full":
            # Restart from the beginning or the most recent checkpoint.
            self.store.yield_until(conn, 100)
            return "stop"
        elif effect["state"] != "unknown":
            self.unknown(conn, step, result.reason)
        return "stay"

    def step(self, step: str) -> bool:
        self.prepare(step)
        while True:
            with self.store.db.transaction() as conn:
                run = self.store.guard(conn, self.lease)
                effect = conn.execute(
                    """SELECT *, next_probe_at <= clock_timestamp() AS probe_due,
                         reconcile_by <= clock_timestamp() AS window_elapsed
                       FROM effects WHERE run_id = %s AND step = %s FOR UPDATE""",
                    (self.run_id, step),
                ).fetchone()
                if run["variant"] != "naive" and effect["state"] in COMPLETED:
                    return True
                if run["variant"] == "full" and effect["state"] == "sent":
                    self.unknown(conn, step, "ownership_changed")
                    effect.update(state="unknown", probe_due=True, window_elapsed=False)
                kind = self.choose(conn, run, effect)
                if kind == "stop":
                    return False
                attempt = self.admit(conn, run, effect, kind) if kind != "wait" else None
            if kind == "wait":
                time.sleep(0.045)
                continue
            if attempt is None:
                return False
            if kind != "lookup":
                self.hit("after_admission", step)
            with self.store.db.transaction() as conn:
                self.store.guard(conn, self.lease)
            if kind != "lookup":
                self.hit("before_send", step)
            result = self.call(step, effect, kind, run["variant"])
            if result.receipt and kind != "lookup":
                self.hit("after_receipt", step)
            with self.store.db.transaction() as conn:
                run = self.store.guard(conn, self.lease)
                directive = self.finish(conn, run, effect, attempt, kind, result)
            if directive == "advance":
                self.hit("after_result", step)
                return True
            if directive == "stop":
                return False

    def execute(self) -> None:
        for step in ("refund", "crm", "mail"):
            if not self.step(step):
                return
        with self.store.db.transaction() as conn:
            self.store.guard(conn, self.lease)
            transition(conn, self.run_id, "succeeded", "all_effects_confirmed")
