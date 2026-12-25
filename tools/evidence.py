"""Calculate the bilingual result tables from the same raw independent receipts."""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path

from eval import pilot
from eval.report import index_data, metrics, read
from eval.scenarios import VARIANTS

HERE = Path(__file__).resolve().parents[1]
BEGIN = "<!-- results:begin -->"
END = "<!-- results:end -->"


def summary():
    manifest, rows = read(HERE / "eval/data/native")
    index_data(manifest, rows)
    primary = [r for r in rows if r["scenario"].startswith("F")]
    if manifest["profile"] != "native" or any(metrics(r)["unresolved"] for r in primary):
        raise ValueError("unverified_native_run")
    return {
        label: [metrics(row) for row in primary if row["variant"] == label] for label in VARIANTS
    }


def table(values, ru):
    heading = (
        "| Стратегия | Заявки | С дублем | Без проводки | На проверку | Подтверждены |"
        if ru
        else "| Strategy | Trials | Duplicate cases | No posting | Reviews | Confirmed |"
    )
    lines = [heading, "|---|---:|---:|---:|---:|---:|"]
    en_names = ["Naive", "Checkpoints", "Protected"]
    ru_names = ["Наивная", "Чекпоинты", "С защитой"]
    for title, group in zip(ru_names if ru else en_names, values.values(), strict=True):
        counts = [len(group)] + [
            sum(row[field] for row in group)
            for field in ("duplicate", "missing", "review", "confirmed")
        ]
        lines.append(f"| {title} | " + " | ".join(map(str, counts)) + " |")
    return "\n".join(lines)


def pilot_block():
    directory = pilot.BASE / "decision-pilot"
    result = pilot.rebuild(directory)
    receipts = [pilot.load(p) for p in sorted(directory.glob("case-*.json"))]
    fixtures = {f["id"]: f for f in pilot.cases()}
    if set(fixtures) != {r["case"] for r in receipts} or result["calls"] != pilot.CALL_LIMIT:
        raise ValueError("pilot_incomplete")
    groups = [receipts[:15], receipts[15:], receipts]
    lines = [
        "| Claims | Sent | Valid | Decision + amount match | Invalid | No usage |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, group in zip(("01–15", "16–50", "All"), groups, strict=True):
        counts = Counter(r["status"] for r in group)
        hits = sum(
            pilot.summarize(r, fixtures[r["case"]]["expected"], fixtures[r["case"]]["amount_minor"])
            for r in group
        )
        no_usage = sum(r["usage"] is None for r in group)
        lines.append(
            f"| {name} | {len(group)} | {counts['completed']} | {hits} | {counts['invalid']} | {no_usage} |"
        )
    unknown = result["cost_unknown_count"]
    known = Decimal(result["known_usage_rub"])
    held = Decimal(result["reserved_for_missing_usage_rub"])
    lines += [
        "",
        f"Usage was available for {result['calls'] - unknown} of {result['calls']} attempts, including preflight. "
        f"Known usage costs an estimated ₽{known:.6f}. The {unknown} missing receipts hold ₽{held:.6f} "
        f"under the declared token envelopes. Total budget accounted for is ₽{known + held:.6f}. "
        "The final bill is unknown.",
        "",
        f"Across {result['cases']} claims the model returned {result['valid']} valid decisions. "
        f"Of these, {result['decision_matches']} matched the expected class, "
        f"{result['decision_and_amount_matches']} also matched the amount. "
        f"Median response time for valid decisions was {result['p50_valid_ms']} ms.",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    values = summary()
    for path in ("README.md", "README.ru.md", "docs/CASE_STUDY.md", "docs/CASE_STUDY.ru.md"):
        target = HERE / path
        text = target.read_text(encoding="utf-8")
        if text.count(BEGIN) != 1 or text.count(END) != 1:
            raise SystemExit(f"Expected one results block in {path}")
        head, tail = text.split(BEGIN)
        _, foot = tail.split(END)
        expected = head + BEGIN + "\n\n" + table(values, ".ru." in path) + "\n\n" + END + foot
        if not args.check:
            target.write_text(expected, encoding="utf-8", newline="\n")
        elif expected != text:
            raise SystemExit(f"Refund counts differ in {path}")
    pilot_path = HERE / "docs/PILOT.md"
    content = pilot_path.read_text(encoding="utf-8")
    top, tail = content.split(BEGIN)
    _, foot = tail.split(END)
    expected = top + BEGIN + "\n\n" + pilot_block() + "\n\n" + END + foot
    if not args.check:
        pilot_path.write_text(expected, encoding="utf-8", newline="\n")
    elif expected != content:
        raise SystemExit("Pilot totals differ from the receipts")
    print("Refund and pilot metrics verified from local records")


if __name__ == "__main__":
    main()
