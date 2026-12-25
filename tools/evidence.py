"""Calculate the bilingual result tables from the same raw independent receipts."""

import argparse
from pathlib import Path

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
    print("Payment tables verified against the native ledger")


if __name__ == "__main__":
    main()
