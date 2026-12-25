"""Write every published number from the raw receipts, or verify it with --check.

Documents mark generated text with `<!-- name:begin -->` and `<!-- name:end -->`.
"""

import argparse
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from eval import pilot
from eval.report import index_data, metrics, read, zero_bound
from eval.scenarios import MODES, VARIANTS

HERE = Path(__file__).resolve().parents[1]
CONTRACTS = {
    "en": {"A": "A · idempotency key", "B": "B · delayed search", "C": "C · neither"},
    "ru": {"A": "A · ключ идемпотентности", "B": "B · поиск с задержкой", "C": "C · ничего"},
}


def number(value: int, lang: str) -> str:
    return f"{value:,}".replace(",", "," if lang == "en" else " ")


def percent(value: float, lang: str) -> str:
    return f"{value:.2f}%".replace(".", "." if lang == "en" else ",")


def matrix():
    manifest, rows = read(HERE / "eval/data/final")
    index_data(manifest, rows)
    primary = [r for r in rows if r["scenario"].startswith("F")]
    if manifest["profile"] != "final":
        raise SystemExit("eval/data/final does not hold the final profile")
    cells = {(v, m): [] for v in VARIANTS for m in MODES}
    for row in primary:
        cells[row["variant"], row["mode"]].append(metrics(row))
    return cells


def count(rows, field) -> int:
    return sum(row[field] for row in rows)


def headline(cells, lang):
    by_variant = {v: [r for m in MODES for r in cells[v, m]] for v in VARIANTS}
    full, naive, checkpoint = (by_variant[v] for v in ("full", "naive", "checkpoint"))
    duplicates = count(full, "duplicate")
    total = number(len(full), lang)
    reviews, unpaid = count(full, "review"), count(full, "missing")
    n = {
        k: number(v, lang)
        for k, v in {
            "naive": count(naive, "duplicate"),
            "checkpoint": count(checkpoint, "duplicate"),
            "review": reviews,
            "unpaid": unpaid,
        }.items()
    }
    bound = percent(zero_bound(len(full)), lang)
    if duplicates:
        raise SystemExit("The protected agent paid twice. Rewrite the headline by hand.")
    if lang == "en":
        return (
            f"**{total} injected failures, 0 double refunds** (95% upper bound {bound}). Under the "
            f"same failures an agent with ordinary checkpoints paid twice {n['checkpoint']} times, "
            f"a naive one {n['naive']} times. The price is manual work: {n['review']} of our "
            f"{total} claims went to a person, and in {n['unpaid']} of them the money had not left."
        )
    return (
        f"**{total} внедрённых сбоев, 0 двойных возвратов** (верхняя граница 95% — {bound}). При тех "
        f"же сбоях агент с обычными чекпоинтами заплатил дважды {n['checkpoint']} раз, наивный — "
        f"{n['naive']}. Цена этого — ручная работа: {n['review']} из {total} наших заявок ушли "
        f"человеку, в {n['unpaid']} из них деньги так и не были отправлены."
    )


def results(cells, lang):
    head = {
        "en": "| What the gateway offers | Failures per agent | Naive: paid twice | Checkpoints: "
        "paid twice | Protected: paid twice | Protected: sent to a person | of those, unpaid |",
        "ru": "| Что умеет шлюз | Сбоев на агента | Наивный: двойных | Чекпоинты: двойных | "
        "Защищённый: двойных | Защищённый: ушло человеку | из них без выплаты |",
    }[lang]
    lines = [head, "|---|---:|---:|---:|---:|---:|---:|"]
    for mode in MODES:
        full = cells["full", mode]
        duplicates = count(full, "duplicate")
        ours = str(duplicates)
        if not duplicates:
            ours += f" (≤ {percent(zero_bound(len(full)), lang)})"
        lines.append(
            f"| {CONTRACTS[lang][mode]} | {number(len(full), lang)} | "
            f"{count(cells['naive', mode], 'duplicate')} | "
            f"{count(cells['checkpoint', mode], 'duplicate')} | {ours} | "
            f"{count(full, 'review')} | {count(full, 'missing')} |"
        )
    missed = [variant for (variant, _), rows in cells.items() for r in rows if r["unresolved"]]
    if missed:
        if set(missed) != {"checkpoint"}:
            raise SystemExit("Unresolved trials outside the baseline. Describe them by hand.")
        lines += [
            "",
            {
                "en": f"In {len(missed)} checkpoint trials the failure was not injected as planned. "
                "They stay in the totals and are not counted as double refunds.",
                "ru": f"В {len(missed)} прогонах агента с чекпоинтами сбой не удалось внедрить как "
                "задумано. Они остались в общем числе, двойными возвратами не считаются.",
            }[lang],
        ]
    return "\n".join(lines)


def pilots():
    fixtures = {c.id: c for c in pilot.claims()}
    lines = [
        "| Model as requested | Claims | Answered | Answer correct | Unusable answer | "
        "No answer | Interrupted by us | p50 | Slowest | Known cost | Held for missing usage |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for experiment in pilot.PILOTS.values():
        summary = pilot.rebuild(experiment)
        receipts = [
            pilot.load(p) for p in sorted((pilot.BASE / experiment.name).glob("case-*.json"))
        ]
        if {r["case"] for r in receipts} != {c for c in fixtures if c.startswith("case-")}:
            raise SystemExit(f"{experiment.name} is incomplete")
        status = Counter(r["status"] for r in receipts)
        silent = status["provider_failed"] + status["transport_unknown"] + status["usage_unknown"]
        lines.append(
            f"| `{experiment.model}` | {len(receipts)} | {status['completed']} | "
            f"{summary['decision_and_amount_matches']} | {status['invalid']} | {silent} | "
            f"{status['interrupted']} | {summary['p50_valid_ms'] / 1000:.1f} s | "
            f"{summary['max_valid_ms'] / 1000:.1f} s | "
            f"₽{Decimal(summary['known_usage_rub']):.3f} | "
            f"₽{Decimal(summary['reserved_for_missing_usage_rub']):.3f} |"
        )
    return "\n".join(lines)


def blocks():
    cells = matrix()
    for lang, suffix in (("en", ""), ("ru", ".ru")):
        text = {"headline": headline(cells, lang), "results": results(cells, lang)}
        yield f"README{suffix}.md", text
        yield f"docs/CASE_STUDY{suffix}.md", text
    yield "docs/PILOT.md", {"pilots": pilots()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, generated in blocks():
        target = HERE / path
        text = target.read_text(encoding="utf-8")
        updated = text
        for name, body in generated.items():
            pattern = re.compile(rf"(<!-- {name}:begin -->\n).*?(<!-- {name}:end -->)", re.S)
            updated, hits = pattern.subn(lambda m, b=body: f"{m[1]}\n{b}\n\n{m[2]}", updated)
            if hits != 1:
                raise SystemExit(f"Expected one {name} block in {path}")
        if not args.check:
            target.write_text(updated, encoding="utf-8", newline="\n")
        elif updated != text:
            raise SystemExit(f"Published numbers differ from the receipts in {path}")
    print("Published numbers match the receipts")


if __name__ == "__main__":
    main()
