"""PJM same-day noon ET budget replay. Python 3.10+, standard library."""

import argparse
import csv
import json
from graphic import graphic
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
RULES = ("fixed", "monthly", "paced")
YEARS = range(2022, 2027)
BUDGETS = (4, 8, 12)


# Diagnostic customer policies only. Published 5CP outcomes never change.
ACTUAL = frozenset(
    date.fromisoformat(x)
    for x in (
        "2022-07-04",
        "2022-09-05",
        "2023-07-04",
        "2023-09-04",
        "2024-07-04",
        "2024-09-02",
        "2025-07-04",
        "2025-09-01",
        "2026-09-07",
    )
)
SCREENS = {
    "weekday": frozenset(),
    "actual": ACTUAL,
    "observed": ACTUAL | {date(2026, 7, 3)},
}


class Day(NamedTuple):
    day: date
    mw: int
    he: int
    official: int


def load(path=ROOT / "data/daily.csv"):
    seasons = {y: [] for y in YEARS}
    with path.open() as f:
        for r in csv.DictReader(f):
            d = date.fromisoformat(r["date_et"])
            item = Day(
                d,
                int(r["forecast_mw"]),
                int(r["forecast_he"]),
                int(r["official_he"] or 0),
            )
            if item.mw <= 0 or not 13 <= item.he <= 24 or not 0 <= item.official <= 24:
                raise ValueError(d)
            seasons[d.year].append(item)
    for y, days in seasons.items():
        expected = [date(y, 6, 1) + timedelta(days=i) for i in range(122)]
        if [x.day for x in days] != expected or sum(
            bool(x.official) for x in days
        ) != 5:
            raise ValueError(f"Invalid coverage for {y}")
    return seasons


def quantile(values, p):
    i, r = divmod((len(values) - 1) * p, 100)
    return (values[i] * (100 - r) + values[min(i + 1, len(values) - 1)] * r) / 100


def decide(day, mw, threshold, remaining, reserve, extreme):
    if day.weekday() >= 5:
        return "weekend"
    if mw < threshold:
        return "below"
    if not remaining:
        return "empty"
    if remaining <= reserve:
        return "override" if mw >= extreme else "save"
    return "call"


def replay(days, budget, thresholds, extreme, paced=False, excluded=frozenset()):
    left = budget
    for d, mw, he, official in days:
        reserve = 0
        if paced:
            reserve = (
                budget // 4 if d.month < 8 else (budget + 7) // 8 if d.month == 8 else 0
            )
        threshold = thresholds[d.month]
        action = (
            "screened"
            if d in excluded
            else decide(d, mw, threshold, left, reserve, extreme)
        )
        call = int(action in ("call", "override"))
        left -= call
        first = min(22, max(13, he - 1))
        yield dict(
            date_et=d.isoformat(),
            forecast_mw=mw,
            forecast_he=he,
            threshold=threshold,
            reserve=reserve,
            extreme=extreme if paced else "",
            action=action,
            left=left,
            first_he=first if call else "",
            last_he=first + 2 if call else "",
            official_he=official or "",
            spent=call,
            date_hit=call * bool(official),
            hit=call * (first <= official <= first + 2),
        )


def score(rows, budget):
    spent, dates, hits = (sum(r[k] for r in rows) for k in ("spent", "date_hit", "hit"))
    return dict(
        spent=spent,
        unused=budget - spent,
        date_hits=dates,
        date_misses=5 - dates,
        false_dates=spent - dates,
        hits=hits,
        misses=5 - hits,
        false_calls=spent - hits,
    )


def fit(training, budget, monthly):
    candidates = []
    eligible = [x for days in training for x in days if x.day.weekday() < 5]
    grouped = {
        m: sorted(x.mw for x in eligible if not monthly or x.day.month == m)
        for m in range(6, 10)
    }
    for p in range(60, 100):
        thresholds = {m: quantile(values, p) for m, values in grouped.items()}
        rows = [r for days in training for r in replay(days, budget, thresholds, None)]
        dates = sum(r["date_hit"] for r in rows)
        hits = sum(r["hit"] for r in rows)
        false = sum(r["spent"] for r in rows) - dates
        candidates.append(((dates, hits, -false, p), thresholds))
    key, thresholds = max(candidates)
    return key[-1], thresholds


def run(seasons, excluded=frozenset()):
    totals, log = [], []
    for y in (2024, 2025, 2026):
        training = [
            [x for x in seasons[t] if x.day not in excluded] for t in YEARS if t < y
        ]
        extreme = quantile(
            sorted(x.mw for days in training for x in days if x.day.weekday() < 5), 99
        )
        for b in BUDGETS:
            fixed = fit(training, b, False)
            monthly = fit(training, b, True)
            for rule in RULES:
                p, thresholds = monthly if rule == "monthly" else fixed
                rows = list(
                    replay(
                        seasons[y], b, thresholds, extreme, rule == "paced", excluded
                    )
                )
                meta = dict(year=y, budget=b, rule=rule, percentile=p)
                totals.append(dict(**meta, **score(rows, b)))
                log.extend(dict(**meta, **r) for r in rows)
    return totals, log


def economics(scores, false_cost, unused_cost):
    for b in BUDGETS:
        results = []
        for rule in RULES:
            group = [r for r in scores if r["budget"] == b and r["rule"] == rule]
            counts = {
                k: sum(r[k] for r in group)
                for k in ("spent", "hits", "misses", "false_calls", "unused")
            }
            value = (
                counts["hits"]
                - false_cost * counts["false_calls"]
                - unused_cost * counts["unused"]
            )
            results.append(
                dict(
                    budget=b,
                    rule=rule,
                    **counts,
                    false_cost=false_cost,
                    unused_cost=unused_cost,
                    net=value,
                )
            )
        best = max(r["net"] for r in results)
        for r in results:
            yield dict(**r, best_at_budget=r["net"] == best)


def write(folder, name, rows):
    with (folder / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def calendar_table(calendar):
    rows = []
    for screen in SCREENS:
        group = [x for x in calendar if x["screen"] == screen]
        totals = list(economics(group, 0, 0))
        for b in BUDGETS:
            cells = "".join(
                f"<td>{x['hits']} / {x['false_calls']} / {x['unused']}</td>"
                for x in totals
                if x["budget"] == b
            )
            rows.append(f"<tr><th>{screen.title()} · {b}</th>{cells}</tr>")
    return "".join(rows)


def exclusion_table():
    def dates(screen, year):
        return ", ".join(
            f"{'July' if day.month == 7 else 'Sept'} {day.day}"
            for day in sorted(screen) if day.year == year
        ) or "None"

    extra = SCREENS["observed"] - ACTUAL
    return "".join(
        f'<tr><th scope="row">{year}</th><td>{dates(ACTUAL, year)}</td>'
        f'<td>{dates(extra, year)}</td></tr>' for year in YEARS
    )


def render(scores, calendar):
    table = []
    for y in (2024, 2025, 2026):
        cells = "".join(
            f"<td>{r['date_hits']} / {r['hits']}</td>"
            for r in scores
            if r["year"] == y and r["budget"] == 8
        )
        table.append(f"<tr><th>{y}</th>{cells}</tr>")
    # Feed the same screened and refitted rows to the interactive and static views.
    data = {
        name: [
            {key: row[key] for key in ("rule", "budget", "hits", "false_calls", "unused")}
            for row in economics([x for x in calendar if x["screen"] == name], 0, 0)
        ]
        for name in SCREENS
    }
    return (
        (ROOT / "case.template")
        .read_text()
        .replace("CALENDAR_ROWS", calendar_table(calendar))
        .replace("EXCLUSION_ROWS", exclusion_table())
        .replace("SEASON_ROWS", "".join(table))
        .replace("SUMMARY_DATA", json.dumps(data))
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--false-cost", type=Decimal, default=Decimal("0.25"))
    parser.add_argument("--unused-cost", type=Decimal, default=Decimal("0"))
    parser.add_argument("--screen", choices=SCREENS, default="weekday",
                        help="Calendar for terminal scores. Files always include the weekday baseline.")
    parser.add_argument("--out", type=Path, default=None)
    a = parser.parse_args()
    if any(not x.is_finite() or x < 0 for x in (a.false_cost, a.unused_cost)):
        parser.error("Use finite nonnegative costs")
    seasons = load()
    scores, log = run(seasons)
    calendar = []
    for name, excluded in SCREENS.items():
        group = run(seasons, excluded)[0] if excluded else scores
        calendar.extend(dict(screen=name, **row) for row in group)
    folder = a.out or ROOT
    a.out = folder / "results"
    a.out.mkdir(exist_ok=True, parents=True)
    (a.out / "allocation.svg").write_text(graphic(list(economics(scores, 0, 0))))
    write(a.out, "seasons.csv", scores)
    write(a.out, "calendar.csv", calendar)
    write(a.out, "decisions.csv", log)
    grid = [
        r
        for f in ("0", "0.25", "0.5", "1", "2")
        for u in ("0", "0.25", "0.5", "1")
        for r in economics(scores, Decimal(f), Decimal(u))
    ]
    write(a.out, "costs.csv", grid)
    (folder / "index.html").write_text(render(scores, calendar))
    selected = [row for row in calendar if row["screen"] == a.screen]
    print(f"Three summers | {a.screen} | budget per summer | * best within cap among three rules")
    for r in economics(selected, a.false_cost, a.unused_cost):
        print(
            "{budget:2} {rule:7} {hits:2}/15 hits  {false_calls:2} false  {unused:2} unused  net {net}".format(
                **r
            ),
            "*" if r["best_at_budget"] else "",
        )


if __name__ == "__main__":
    main()
