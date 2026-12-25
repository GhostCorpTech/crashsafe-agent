import argparse
import gzip
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from eval.scenarios import FAULTS, MODES, VARIANTS, active_mutations, declared_ids, suffixes


def read(directory: Path) -> tuple[dict, list[dict]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    with gzip.open(directory / "trials.jsonl.gz", "rt", encoding="utf-8") as file:
        rows = [json.loads(line) for line in file]
    return manifest, rows


def metrics(row: dict) -> dict:
    postings = row["ledger"]["payments"]
    count = len(postings)
    wrong = any(payment["payload"] != row["expected"] for payment in postings)
    confirmed = bool(
        count == 1
        and not wrong
        and row["agent_receipt"]
        and row["agent_receipt"]["receipt_id"] == postings[0]["receipt_id"]
    )
    review = any(
        ev["kind"] == "review" and ev["details"]["step"] == "refund" for ev in row["events"]
    )
    return {
        "count": count,
        "duplicate": count > 1,
        "extra": max(0, count - 1),
        "missing": count == 0,
        "wrong": wrong,
        "bad": count != 1 or wrong,
        "confirmed": confirmed,
        "review": review,
        "silent_loss": count == 0 and not review and row["status"] in ("ready", "succeeded"),
        "review_with_payment": review and count > 0,
        "stale_writes": sum(e["kind"] == "stale_write" for e in row["events"]),
        "unresolved": bool(row.get("diagnostic")),
        "late": sum(
            datetime.fromisoformat(payment["committed_at"])
            > datetime.fromisoformat(row["terminal_observed_at"])
            for payment in postings
        )
        if "terminal_observed_at" in row
        else None,
    }


def p95(items: list[int]) -> str:
    return str(sorted(items)[math.ceil(0.95 * len(items)) - 1]) if items else "—"


def clean_signature(row: dict) -> tuple:
    stats = metrics(row)
    ledger = row["ledger"]
    return (
        stats["count"],
        stats["wrong"],
        stats["confirmed"],
        row["status"],
        len(ledger["crm"]),
        len(ledger["mail"]),
    )


def control_effect(name: str, original: dict, mutation: dict) -> bool:
    if name in ("unstable_key", "unsafe_retry_b"):
        return not original["duplicate"] and mutation["duplicate"]
    if name == "no_fence":
        return original["stale_writes"] == 0 and mutation["stale_writes"] > 0
    return original["confirmed"] and not original["review"] and mutation["review"]


def binomial_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_bounds(successes: int, total: int, tail: float) -> tuple[float, float]:
    # Invert the two binomial tests by bisection. Each stratum has at most 100 trials.
    def invert(k, probability):
        low, high = 0.0, 1.0
        for _ in range(44):
            mid = (low + high) / 2
            if binomial_cdf(k, total, mid) > probability:
                low = mid
            else:
                high = mid
        return (low + high) / 2

    lower = invert(successes - 1, 1 - tail) if successes else 0
    upper = invert(successes, tail) if successes < total else 1
    return lower, upper


def zero_bound(total: int) -> float:
    """One-sided 95% upper bound, in percent, after zero events in independent trials."""
    return -100 * math.expm1(math.log(0.05) / total)


def interval(cases: list[dict], field: str, conditional: bool) -> str:
    if not conditional or not cases or any(metrics(row)["unresolved"] for row in cases):
        return "—"
    if all(not metrics(row)[field] for row in cases):
        return f"≤ {zero_bound(len(cases)):.3f}%"
    strata = Counter(row["fault"] for row in cases)
    successes = Counter(row["fault"] for row in cases if metrics(row)[field])
    lower, upper = 0.0, 0.0
    for name, count in strata.items():
        low, high = clopper_bounds(successes[name], count, 0.05 / (2 * len(strata)))
        lower += low * count / len(cases)
        upper += high * count / len(cases)
    return f"{100 * lower:.2f}–{100 * upper:.2f}%"


def index_data(manifest: dict, rows: list[dict]) -> dict[str, dict]:
    expected = declared_ids(manifest["profile"], manifest["system"])
    index = {row["id"]: row for row in rows}
    if set(index) != expected or len(index) != len(rows) or len(index) != manifest["planned"]:
        raise ValueError("trial IDs do not match the predeclared coverage")
    for row in rows:
        if row["fault"] != "clean" and not row["applied"] and not row["diagnostic"]:
            raise ValueError(f"unverified fault {row['id']}")
        if row["ledger"]["closed_at"] is None:
            raise ValueError(f"ledger was not closed {row['id']}")
        if len({p["receipt_id"] for p in row["ledger"]["payments"]}) != len(
            row["ledger"]["payments"]
        ):
            raise ValueError(f"ledger has duplicate receipt identifiers {row['id']}")
    return index


def render(manifest, rows) -> str:
    index = index_data(manifest, rows)
    primary = [r for r in rows if r["scenario"].startswith("F")]
    complete = manifest["profile"] == "final"
    title = {
        "final": "Final fault matrix",
        "native": "Native fault evaluation",
        "smoke": "Portable smoke evaluation",
    }[manifest["profile"]]
    lines = [
        f"# {title}",
        "",
        f"{manifest['system']} · PostgreSQL {manifest['gateway_postgres']} · "
        f"{len(primary)} primary trials · {len(rows) - len(primary)} controls · "
        f"{manifest['paid_calls']} paid calls",
        "",
        (
            (
                "The individual 95% bounds below assume independent schedules within each declared "
                "stratum. They apply to the tested mixture."
            )
            if complete
            else "Descriptive counts on this host. The Linux matrix in MATRIX.md uses a larger sample."
        ),
        "",
        "| Variant | Mode | N | Bad | Duplicates | No payment | Wrong fields | Reviews | "
        "Unresolved | p50 / p95 ms, confirmed | 95% bound for bad |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant in VARIANTS:
        for mode in MODES:
            cases = [r for r in primary if (r["variant"], r["mode"]) == (variant, mode)]
            stats = [metrics(r) for r in cases]
            totals = {
                k: sum(s[k] for s in stats)
                for k in (
                    "bad",
                    "duplicate",
                    "missing",
                    "wrong",
                    "review",
                    "unresolved",
                )
            }
            latencies = [
                r["elapsed_ms"]
                for r, s in zip(cases, stats, strict=True)
                if s["confirmed"] and not s["unresolved"]
            ]
            typical = str(round(median(latencies))) if latencies else "—"
            lines.append(
                f"| {variant} | {mode} | {len(stats)} | {totals['bad']} | {totals['duplicate']} | "
                f"{totals['missing']} | {totals['wrong']} | {totals['review']} | "
                f"{totals['unresolved']} | {typical} / {p95(latencies)} | "
                f"{interval(cases, 'bad', complete)} |"
            )
    lines += [
        "",
        "## Results by fault",
        "",
        "| Fault | Variant | Mode | N | Extra postings | Silent losses | Reviews with payment | "
        "Confirmed by agent | Stale writes | 95% upper bound for duplicates¹ |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for fault in FAULTS:
        for variant in VARIANTS:
            for mode in MODES:
                cases = [
                    r
                    for r in primary
                    if (r["fault"], r["variant"], r["mode"]) == (fault.id, variant, mode)
                ]
                if not cases:
                    continue
                stats = [metrics(r) for r in cases]
                nums = [
                    sum(s[k] for s in stats)
                    for k in (
                        "extra",
                        "silent_loss",
                        "review_with_payment",
                        "confirmed",
                        "stale_writes",
                    )
                ]
                bound = interval(cases, "duplicate", complete)
                lines.append(
                    f"| {fault.id} | {variant} | {mode} | {len(stats)} | "
                    + " | ".join(map(str, nums))
                    + f" | {bound} |"
                )
    repeats = suffixes(manifest["profile"])
    pairs = [(v, m, s) for v in VARIANTS for m in MODES for s in repeats]
    false_alarms = sum(
        clean_signature(index[f"aa-left{s}:{v}:{m}"])
        != clean_signature(index[f"aa-right{s}:{v}:{m}"])
        for v, m, s in pairs
    )
    alarm_bound = (
        f" The one-sided 95% upper bound on the false alarm rate is {zero_bound(len(pairs)):.2f}%."
        if complete and not false_alarms
        else ""
    )
    lines += [
        "",
        "¹ A one-sided upper bound is shown for zero observations in the final profile. "
        "Intervals for positive counts are two-sided.",
        "",
        "## Controls",
        "",
        f"A/A outcome comparisons raised {false_alarms} alerts in {len(pairs)} pairs.{alarm_bound}",
        "",
        "Each ablation removes one mechanism from the protected agent and replays the same seed.",
        "",
        "| Removed mechanism | Gateway | Fault | Pairs | Pairs that got worse in the expected way |",
        "|---|---|---|---:|---:|",
    ]
    for name, mode, fault in active_mutations(manifest["profile"], manifest["system"]):
        worse = sum(
            control_effect(
                name,
                metrics(index[f"control-{name}{s}:full:{mode}"]),
                metrics(index[f"mutation-{name}{s}:full:{mode}"]),
            )
            for s in repeats
        )
        lines.append(f"| {name} | {mode} | {fault} | {len(repeats)} | {worse} |")
    late = Counter(
        (row["fault"], row["variant"], row["mode"]) for row in primary if metrics(row)["late"]
    )
    lines += [
        "",
        "## Late postings",
        "",
        "Trials where the gateway committed a payment after the agent had already stopped.",
        "",
        "| Fault | Variant | Mode | Trials |",
        "|---|---|---|---:|",
        *(f"| {fault} | {v} | {m} | {count} |" for (fault, v, m), count in sorted(late.items())),
        "",
        "The observer supplies posting counts. A missing payment can coexist with an open "
        "review. See the raw rows for separately timed process and network evidence.",
    ]
    lines += [
        "",
        "## Payment integrity by strategy",
        "",
        "| Strategy | Primary trials | Duplicate cases | Missing postings | Reviews | Confirmed with correct payment |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for variant in VARIANTS:
        values = [metrics(r) for r in primary if r["variant"] == variant]
        totals = [
            sum(v[key] for v in values) for key in ("duplicate", "missing", "review", "confirmed")
        ]
        lines.append(f"| {variant} | {len(values)} | " + " | ".join(map(str, totals)) + " |")
    lines += ["", "## Ordered receipt checks", ""]
    for component in ("crm", "mail"):
        extra = sum(max(0, len(row["ledger"][component]) - 1) for row in primary)
        absent = sum(not row["ledger"][component] and metrics(row)["confirmed"] for row in primary)
        lines.append(
            f"- {component.upper()} · {extra} extra effects, {absent} missing after a verified refund."
        )
    if not complete:
        lines += ["", "## How to read a zero count", ""]
        n = sum(r["mode"] == "A" and r["variant"] == "full" for r in primary)
        lines.append(
            f"For illustration only, a zero count in {n} independent draws would give "
            f"a one-sided 95% upper bound of {zero_bound(n):.2f}%. Each cell here uses fixed fault "
            "locations with sparse sampling. This is a calculation example, not an estimate of field risk."
        )
    return "\n".join(lines) + "\n"


PUBLISHED = {"eval/data/final": "docs/MATRIX.md", "eval/data/native": "docs/NATIVE.md"}


def main():
    parser = argparse.ArgumentParser(
        description="Rebuild the evaluation reports offline. Without --data, all published ones."
    )
    parser.add_argument("--data", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if bool(args.data) != bool(args.output):
        parser.error("--data and --output go together")
    targets = {args.data: args.output} if args.data else PUBLISHED
    for data, output in targets.items():
        output = Path(output)
        expected = render(*read(Path(data)))
        if not args.check:
            output.parent.mkdir(exist_ok=True, parents=True)
            output.write_text(expected, encoding="utf-8", newline="\n")
        elif output.read_text(encoding="utf-8") != expected:
            raise SystemExit(f"{output} differs from the raw trials in {data}")


if __name__ == "__main__":
    main()
