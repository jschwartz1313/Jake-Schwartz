"""Build the public LL84 triage case. Python 3.10+ with SQLite, no packages."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from io import StringIO
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median
import sys

from source import ALERTS, YEARS, load

HERE = Path(__file__).resolve().parent
COHORTS = ("Multifamily Housing", "Office")
STANDALONE = "Not Applicable: Standalone Property"
FLOORS = (1000, 5000, 25000)
BUDGETS = (10, 20, 50, 100)
# Each rule specifies its own complete set of required checks.
RULES = {
    "naive": (),
    "scope": ("scope",),
    "area": ("area",),
    "both": ("scope", "area"),
    "coverage": ("scope", "area", "coverage"),
    "meters": ("scope", "area", "coverage", "boundary"),
    "program": ("scope", "area", "coverage", "boundary", "range"),
}
ACTIONS = {
    "scope": "Match the campus, building count and shared meters to one reporting boundary.",
    "area": "Check nonparking building area, use totals, effective dates and units.",
    "coverage": "Reconcile selected meters, gaps, overlaps and January to December dates.",
    "boundary": "Confirm whole-property coverage and inspect entries longer than 65 days.",
    "range": "Confirm energy units, meter multipliers, floor area and unusual loads.",
    "desk": "Confirm scope, floor area, full-year meters, occupancy and loads before outreach.",
}
ALERT_CODES = ("SHORT_YEAR", "GAP", "OVERLAP", "NO_METERS")


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def pm_id(value):
    s = str(value).strip()
    if re.fullmatch(r"[0-9]{1,18}", s) and int(s) > 0:
        return int(s)
    return None


def prepare(rows):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    schema, derived = (HERE / "audit.sql").read_text().split("-- @after_load", 1)
    db.executescript(schema)
    years = {str(r["report_year"]) for r in rows}
    if len(years) != 1:
        raise ValueError("Expected exactly one calendar year")
    observations, parents = [], set()
    multi = invalid = 0
    for r in rows:
        parent = (r["parent_property_id"] or "").strip()
        links = {n for t in re.split(r"[,;]", parent) if (n := pm_id(t))}
        parents.update(links)  # Even a child with a missing ID can identify a parent.
        multi += len(links) > 1
        key = pm_id(r["property_id"])
        if key is None:
            invalid += 1
            continue
        marker = "standalone" if parent == STANDALONE else "linked" if links else "unknown"
        observations.append((key, r["primary_property_type"], marker + "|" + parent,
                             number(r["number_of_buildings"]), number(r["property_gfa_calculated_1"]),
                             number(r["property_gfa_self_reported"]), number(r["weather_normalized_site_eui"]),
                             r["metered_areas_energy"], *(r[name] for name in ALERTS),
                             r["alert_energy_meter_has_single"]))
    db.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", observations)
    db.executemany("INSERT INTO parents VALUES (?)", [(i,) for i in parents])
    db.executescript(derived)

    def scalar(query):
        return db.execute(query).fetchone()[0]

    profile = dict(rows=len(rows), invalid_ids=invalid, multi_parent_rows=multi,
                   unique_ids=scalar("SELECT count(DISTINCT id) FROM observations"),
                   duplicate_keys=scalar("SELECT count(*) FROM (SELECT id FROM observations GROUP BY id HAVING count(*)>1)"),
                   identical_extra_rows=len(observations) - scalar("SELECT count(*) FROM variants"),
                   conflict_keys=scalar("SELECT count(*) FROM conflicts"))
    return db, profile


@dataclass
class Case:
    row: sqlite3.Row
    flags: dict

    def passes(self, rule):
        return all(not self.flags[group] for group in RULES[rule])

    @property
    def route(self):
        return next((g for g in RULES["program"] if self.flags[g]), "desk")

    @property
    def codes(self):
        return "|".join(code for group in self.flags.values() for code in group) or "DESK_CHECK"


def assess(r, floor):
    flags = {g: [] for g in RULES["program"]}
    marker = r["parent"].partition("|")[0]
    if marker != "standalone":
        flags["scope"].append("PARENT_LINK" if marker == "linked" else "UNKNOWN_SCOPE")
    if r["referenced"]:
        flags["scope"].append("REFERENCED_PARENT")
    if r["buildings"] != 1:
        flags["scope"].append("BUILDING_COUNT")
    if r["area"] is None or r["area"] <= 0:
        flags["area"].append("AREA_INVALID")
    elif r["area"] < floor:
        flags["area"].append("AREA_SMALL")
    for col, code in zip(("months", "gaps", "overlaps", "meters"), ALERT_CODES):
        if r[col] != "Ok":
            flags["coverage"].append(code if r[col] == "Possible Issue" else code + "_UNKNOWN")
    if r["boundary"] != "Whole Property":
        flags["boundary"].append("METER_SCOPE")
    if r["long_entry"] != "Ok":
        flags["boundary"].append("LONG_ENTRY" if r["long_entry"] == "Possible Issue" else "LONG_ENTRY_UNKNOWN")
    if not 5 <= r["eui"] <= 1000:
        flags["range"].append("EUI_RANGE")
    return Case(r, flags)


def compare(baseline, screened, budget):
    old = [c.row["id"] for c in baseline[:budget]]
    new = [c.row["id"] for c in screened[:budget]]
    retained = len(set(old) & set(new))
    if min(len(old), len(new)) < budget:
        raise ValueError("Too few eligible records for a fixed-size comparison")
    return dict(eligible=len(screened), retained=retained, replaced=budget-retained,
                changed_positions=sum(a != b for a, b in zip(old, new)),
                last_raw_rank=screened[budget-1].row["raw_rank"],
                cutoff_site_eui=screened[budget-1].row["eui"])


def summarize(lists, reference, year, cohort, floor, budget):
    base = dict(year=year, cohort=cohort, floor_ft2=floor, budget=budget)
    cases = lists["naive"]
    rows = []
    for rule, screened in lists.items():
        stats = compare(cases, screened, budget)
        stats["different_from_program"] = compare(lists["program"], screened, budget)["replaced"]
        stats["different_from_1000"] = compare(reference[rule], screened, budget)["replaced"]
        stats["one_ft2"] = sum(c.row["area"] == 1 for c in screened[:budget])
        stats["one_or_ten_ft2"] = sum(c.row["area"] in (1, 10) for c in screened[:budget])
        rows.append(dict(**base, rule=rule, **stats))
    overlap = Counter((bool(c.flags["scope"]), bool(c.flags["area"])) for c in cases[:budget])
    counts = dict(**base, scope_only=overlap[True, False], area_only=overlap[False, True],
                  both=overlap[True, True], neither=overlap[False, False])
    routes = Counter(c.route for c in cases[:rows[-1]["last_raw_rank"]])
    counts.update({"route_" + k: routes[k] for k in ACTIONS})
    counts["refill_vs_scope"] = compare(lists["scope"], lists["both"], budget)["replaced"]
    counts["range_effect"] = compare(lists["meters"], lists["program"], budget)["replaced"]
    return rows, counts


def worklist(cases, year, cohort, budget=20):
    """Stop at the last filled slot. Every intervening hold keeps all its codes."""
    filled = 0
    for c in cases:
        r = c.row
        ready = c.route == "desk"
        filled += ready
        yield dict(year=year, cohort=cohort, raw_rank=r["raw_rank"],
                   in_naive_top20="yes" if r["raw_rank"] <= budget else "no",
                   desk_rank=filled if ready else "", route=c.route, codes=c.codes,
                   next_check=ACTIONS[c.route], status="Pending", reviewer="", disposition="")
        if filled == budget:
            break
    if filled < budget:
        raise ValueError("Desk review budget not filled")


def analyze(rows, year):
    db, profile = prepare(rows)
    if str(rows[0]["report_year"]) != str(year):
        raise ValueError("Calendar year mismatch")
    summary, overlap, queue, groups = [], [], [], []
    for cohort in COHORTS:
        readings = Counter(r[0] for r in db.execute("SELECT reading FROM peers WHERE kind=?", (cohort,)))
        ranked = db.execute("SELECT * FROM ranked WHERE kind=? ORDER BY raw_rank", (cohort,)).fetchall()
        for floor in FLOORS:
            cases = [assess(r, floor) for r in ranked]
            lists = {rule: [c for c in cases if c.passes(rule)] for rule in RULES}
            if floor == FLOORS[0]:
                reference = lists
            for n in BUDGETS:
                stats, counts = summarize(lists, reference, year, cohort, floor, n)
                summary.extend(stats)
                overlap.append(counts)
            if floor == FLOORS[0]:
                queue.extend(worklist(cases, year, cohort))
                eligible = [c.row["eui"] for c in lists["program"]]
                groups.append(dict(year=year, cohort=cohort, unique_peers=sum(readings.values()),
                                   missing=readings["EUI_MISSING"], zero=readings["EUI_ZERO"],
                                   negative=readings["EUI_NEGATIVE"], positive=len(ranked),
                                   program=len(eligible), program_median=median(eligible)))
    example = None
    if year == YEARS[0]:
        r = db.execute("SELECT * FROM ranked WHERE kind=? AND raw_rank=1", (COHORTS[0],)).fetchone()
        c = assess(r, FLOORS[0])
        example = dict(year=year, cohort=COHORTS[0], raw_rank=1, normalized_site_eui=r["eui"],
                       calculated_area_ft2=r["area"], reported_area_ft2=r["reported_area"],
                       passes_scope=c.passes("scope"), meter_checks_pass=not (
                           c.flags["coverage"] or c.flags["boundary"]), codes=c.codes, route=c.route)
    db.close()
    return dict(example=example, profile=dict(year=year, **profile), groups=groups, summary=summary,
                overlap=overlap, queue=queue)


def as_csv(rows):
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def build(cache=None, offline=False):
    results, manifests = [], []
    for year in YEARS:
        rows, manifest = load(year, cache, offline)
        print(f"{year}  API rows {len(rows):,}  SHA-256 {manifest['sha256']}", flush=True)
        manifests.append(manifest)
        results.append(analyze(rows, year))
    if len({m["rows_updated"] for m in manifests}) != 1:
        raise ValueError("Source changed between years. Retry with a consistent snapshot.")
    files = {"source-manifest.json": json.dumps(manifests, indent=2) + "\n",
             "worked-example.csv": as_csv([results[0]["example"]]),
             "year-audit.csv": as_csv([r["profile"] for r in results])}
    for key, filename in (("groups", "cohorts"), ("summary", "scenarios"),
                          ("overlap", "routing"), ("queue", "review-queue")):
        files[filename + ".csv"] = as_csv([row for result in results for row in result[key]])
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Optional private source directory outside git")
    parser.add_argument("--offline", action="store_true", help="Read a previous private cache")
    parser.add_argument("--output", type=Path, default=HERE, help="Directory for sanitized results")
    parser.add_argument("--check", action="store_true", help="Compare with published files without writing")
    args = parser.parse_args()
    files = build(args.cache, args.offline)
    if args.check:
        changed = [k for k, v in files.items() if not (args.output/k).is_file()
                   or (args.output/k).read_bytes() != v.encode()]
        if changed:
            sys.exit("Snapshot differs. Review before updating: " + ", ".join(changed))
        print("Matched all seven public files byte for byte.")
    else:
        args.output.mkdir(exist_ok=True, parents=True)
        for name, content in files.items():
            (args.output/name).write_bytes(content.encode())
        print("Wrote seven sanitized files.")


if __name__ == "__main__":
    main()
