import argparse
import gzip
import hashlib
import json
import os
import platform
import random
import signal
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from uuid import UUID

import psycopg

from crashsafe.children import freeze_process, is_frozen, thaw_process
from crashsafe.controller import Controller
from crashsafe.db import ROOT
from eval.harness import Lab, stop_process, until
from eval.postgres import Postgres
from eval.scenarios import (
    BY_ID,
    CLEAN,
    MODES,
    VARIANTS,
    Fault,
    active_mutations,
    primary_faults,
    suffixes,
)


@dataclass(frozen=True)
class Trial:
    label: str
    seed: int
    variant: str
    mode: str
    fault: Fault
    ablation: str = ""


def trials(profile: str, seed: int):
    rng = random.Random(seed)
    for fault in primary_faults(profile):
        for index in range(fault.count if profile == "final" else 1):
            variants = list(product(VARIANTS, MODES))
            rng.shuffle(variants)
            schedule_seed = rng.randrange(2**32)
            for variant, mode in variants:
                yield Trial(f"{fault.id}-{index:03}", schedule_seed, variant, mode, fault)
    for suffix in suffixes(profile):
        for variant, mode in product(VARIANTS, MODES):
            clean_seed = rng.randrange(2**32)
            yield Trial(f"aa-left{suffix}", clean_seed, variant, mode, CLEAN)
            yield Trial(f"aa-right{suffix}", clean_seed, variant, mode, CLEAN)
        for mutation, mode, fault_id in active_mutations(profile, platform.system()):
            fault = BY_ID[fault_id]
            mutation_seed = rng.randrange(2**32)
            yield Trial(f"control-{mutation}{suffix}", mutation_seed, "full", mode, fault)
            yield Trial(
                f"mutation-{mutation}{suffix}", mutation_seed, "full", mode, fault, mutation
            )


def run_settings(trial: Trial) -> dict:
    rng = random.Random(trial.seed)
    amount = 240000 + rng.randrange(0, 10000, 50)
    if "mutation" in trial.label or "control-" in trial.label:
        visibility = 1600
    else:
        visibility = rng.choice((0, 400, 1800, 6700))
    return {
        "amount": amount,
        "visibility_ms": visibility,
        "delivery_ms": rng.randrange(750, 1050),
        "window_ms": 5000,
        "timeout": "0.45" if trial.fault.action == "delay" else "5",
    }


def wait_gate(gate):
    if not gate.arrived.wait(10):
        raise TimeoutError(f"barrier_not_reached_{gate.point}")


def inject_process(lab, controller, run_id, fault, env, clusters):
    with controller.gate(run_id, fault.point, 1) as first:
        worker = lab.worker(run_id, **env)
        wait_gate(first)
        if first.pid is not None and worker.pid != first.pid:
            raise RuntimeError("gate_child_pid_mismatch")
        applied_at = time.monotonic()
        if fault.action == "kill":
            worker.kill()
            code = worker.wait(timeout=5)
            if code != (-signal.SIGKILL if os.name == "posix" else 1):
                raise RuntimeError(f"unexpected_kill_exit_{code}")
            return applied_at, {
                "exit_code": code,
                "point": fault.point,
                "mechanism": "SIGKILL" if os.name == "posix" else "TerminateProcess",
            }
        if fault.action.startswith("restart_"):
            conn = clusters[fault.action.removeprefix("restart_")]
            result = conn.restart()
            # Recheck the harness pool outside the worker. Requests from the worker
            # still see the actual database interruption and use normal recovery.
            if fault.action == "restart_agent":
                lab.db.pool.check()

                def recovered():
                    try:
                        return lab.row(run_id)
                    except (psycopg.OperationalError, TimeoutError):
                        return None

                until(recovered, 12)
            else:
                # The read-only observer has its own pool and must also reconnect.
                until(lambda: lab.gateway.get("/health").is_success, 20)
                until(lambda: lab.observer.get("/health").is_success, 20)
            first.release.set()
            worker.wait(timeout=12)
            return applied_at, {"mechanism": "postgres_restart", **result}
        freeze_process(worker)
        until(lambda: is_frozen(worker.pid), 3)
        try:
            until(lambda: lab.row(run_id)["runnable"], 8)
            with controller.gate(run_id, "before_plan", 2) as second:
                replacement = lab.worker(run_id, **env)
                wait_gate(second)
                thaw_process(worker)
                first.release.set()
                worker.wait(timeout=12)
                second.release.set()
                replacement.wait(timeout=12)
        finally:
            if worker.poll() is None:
                stop_process(worker)
        return applied_at, {
            "mechanism": "SIGSTOP" if os.name == "posix" else "Windows suspend",
            "old_pid": worker.pid,
            "replacement_pid": replacement.pid,
            "fence": 2,
        }


def observe(lab, run_id: UUID) -> dict:
    return lab.proxy_client.get(f"/control/worlds/{run_id}").raise_for_status().json()


def trace(lab, run_id: UUID) -> list:
    with lab.db.transaction() as conn:
        return conn.execute(
            "SELECT seq, kind, details, at FROM events WHERE run_id = %s ORDER BY seq", (run_id,)
        ).fetchall()


def case(trial, lab, controller, clusters):
    recipe = run_settings(trial)
    run = lab.seed(trial.variant, trial.mode, recipe["visibility_ms"], recipe["amount"])
    run_id = run["id"]
    env = {
        "BARRIER_URL": controller.url,
        "BARRIER_TOKEN": controller.token,
        "RECONCILE_MS": str(recipe["window_ms"]),
        "GATEWAY_TIMEOUT": recipe["timeout"],
        "EVAL_ABLATION": trial.ablation,
    }
    action = trial.fault.action
    started = time.monotonic()
    evidence = {}
    diagnostic = None
    if action != "none" and trial.fault.point is None:
        lab.arm(run_id, action, recipe["delivery_ms"])
    if action == "restart_gateway":
        lab.arm(run_id, "restart_after")
    try:
        if trial.fault.point:
            started, evidence = inject_process(lab, controller, run_id, trial.fault, env, clusters)
        lab.drive(run_id, timeout=30, **env)
    except TimeoutError as exc:
        diagnostic = str(exc)
    finished = time.monotonic()
    with lab.db.transaction() as conn:
        terminal_observed = conn.execute("SELECT clock_timestamp() AS t").fetchone()["t"]
    # Quiesce this world after allowing an already forwarded request to finish.
    try:
        until(lambda: not observe(lab, run_id)["in_flight"], 9)
    except TimeoutError:
        diagnostic = "proxy_not_drained"
    if action in ("drop_after", "drop_before", "delay", "error_after"):
        evidence = {"mechanism": action, **observe(lab, run_id)}
        applied_at = evidence.pop("applied_at")
        if applied_at is not None:
            started = applied_at
        if not evidence["applied"]:
            diagnostic = diagnostic or "fault_not_applied"
    if trial.fault.point and not evidence:
        diagnostic = diagnostic or "fault_not_applied"
    events = trace(lab, run_id)
    lab.gateway.post(f"/control/worlds/{run_id}/close").raise_for_status()
    ledger = lab.witness(run_id)
    last = lab.row(run_id)
    lab.gateway.delete(f"/control/worlds/{run_id}").raise_for_status()
    lab.proxy_client.delete(f"/control/worlds/{run_id}").raise_for_status()
    with lab.db.transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE id = %s", (run["session_id"],))
    return {
        "id": f"{trial.label}:{trial.variant}:{trial.mode}",
        "scenario": trial.label,
        "variant": trial.variant,
        "mode": trial.mode,
        "seed": trial.seed,
        "fault": trial.fault.id,
        "ablation": trial.ablation,
        "recipe": recipe,
        "expected": {
            "order_id": str(run["order_id"]),
            "recipient": run["recipient"],
            "amount_minor": recipe["amount"],
            "currency": run["currency"],
            "merchant_ref": f"refund-{run_id}",
        },
        "applied": evidence,
        "status": last["status"],
        "agent_receipt": last["refund_receipt"],
        "reserved_minor": last["reserved_minor"],
        "fence": last["fence"],
        "elapsed_ms": round((finished - started) * 1000),
        "terminal_observed_at": terminal_observed.isoformat(),
        "diagnostic": diagnostic,
        "events": events,
        "ledger": ledger,
    }


def protocol_digest():
    digest = hashlib.sha256()
    for folder in ("src", "services", "db", "eval"):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix not in (".py", ".sql") or "__pycache__" in path.parts:
                continue
            digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
            digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def postgres_version(dsn: str) -> str:
    with psycopg.connect(dsn) as conn:
        return conn.execute("SHOW server_version").fetchone()[0]


def execute(args):
    with ExitStack() as stack:
        if args.existing:
            clusters = {}
            agent, gateway = os.environ["TEST_AGENT_DSN"], os.environ["TEST_GATEWAY_DSN"]
        else:
            data = args.output.resolve() / "clusters"
            data.mkdir()
            clusters = {
                name: stack.enter_context(Postgres(data, name, args.pg_bin))
                for name in ("agent", "gateway")
            }
            agent, gateway = (clusters[key].dsn for key in ("agent", "gateway"))
        control = stack.enter_context(Controller().serve())
        lab = stack.enter_context(Lab(agent, gateway, control.hit))
        jobs = max(1, min(args.jobs, 8))
        agent_version = postgres_version(agent)
        gateway_version = postgres_version(gateway)
        planned = list(trials(args.profile, args.seed))
        args.output.mkdir(parents=True, exist_ok=True)
        manifest = {
            "profile": args.profile,
            "planned": len(planned),
            "seed": args.seed,
            "jobs": jobs,
            "system": platform.system(),
            "python": platform.python_version(),
            "agent_postgres": agent_version,
            "gateway_postgres": gateway_version,
            "paid_calls": 0,
            "source_digest": protocol_digest(),
        }
        (args.output / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        raw_file = args.output / "trials.jsonl.gz"
        with raw_file.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as out:
            count = 0

            def record(row):
                nonlocal count
                out.write((json.dumps(row, default=str, sort_keys=True) + "\n").encode())
                count += 1
                if count % 25 == 0:
                    print(f"{count}/{len(planned)}", flush=True)

            independent = [
                trial for trial in planned if not trial.fault.action.startswith("restart_")
            ]
            exclusive = [trial for trial in planned if trial.fault.action.startswith("restart_")]
            for trial in exclusive:
                record(case(trial, lab, control, clusters))
            with ThreadPoolExecutor(jobs) as pool:
                for row in pool.map(lambda trial: case(trial, lab, control, clusters), independent):
                    record(row)
        print(f"Wrote {count} trials to {raw_file}", flush=True)


def main():
    parser = argparse.ArgumentParser(
        description="Run real failure scenarios against a simulated gateway"
    )
    parser.add_argument("--profile", default="smoke", choices=("smoke", "native", "final"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/matrix"))
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=54127)
    parser.add_argument("--existing", action="store_true", help="Use two isolated local test DSNs")
    parser.add_argument("--pg-bin", type=Path, default=None)
    args = parser.parse_args()
    if args.profile == "native" and args.existing:
        parser.error("native requires isolated PostgreSQL clusters")
    if args.profile == "final" and (sys.platform != "linux" or args.existing):
        parser.error("the final profile requires Linux and evaluation-owned PostgreSQL clusters")
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("use an empty output directory")
    args.output.mkdir(parents=True, exist_ok=True)
    execute(args)


if __name__ == "__main__":
    main()
