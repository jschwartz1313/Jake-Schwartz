"""Recalculate the published comparisons. Python 3.10+, no external packages.

From the repository root run python3 assets/energy/verify.py [alerts|buildings|queue].
Alternatively put a downloaded CSV or the alert ZIP beside this file and specify its case.
This checks the published summaries. It does not re-screen buildings or classify requests.
"""

import argparse
import csv
from decimal import Decimal
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def asset(relative):
    colocated = HERE / Path(relative).name
    return colocated if colocated.is_file() else HERE.parent / relative


def records(path):
    with asset(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def alerts():
    """Use the daily log and official hours to check timing independently."""
    with ZipFile(asset("pjm-peak-alerts/pjm-peak-alerts-reproduction.zip")) as archive:
        with archive.open("Project_2_PJM_Peak_Alerts/outputs/alert_log.csv") as file:
            log = list(csv.DictReader(TextIOWrapper(file, encoding="utf-8-sig")))
    for rule in ("fixed", "monthly"):
        days = [row for row in log if row["rule"] == rule]
        if len(days) != 122 or len({x["date_et"] for x in days}) != 122:
            raise ValueError("Expected one daily decision per summer date")
        calls = [d for d in days if d["decision"] == "alert"]
        peaks = [d for d in days if d["official_5cp_he"]]
        hits = [d for d in calls if d["official_5cp_he"]
                and int(d["alert_window_first_he"]) <= int(d["official_5cp_he"])
                <= int(d["alert_window_last_he"])]
        missed = [d for d in peaks if d not in hits]
        print(f"{rule}: covered {len(hits)}/{len(peaks)} hours, {len(calls)} calls, "
              f"{len(calls)-len(hits)} false, last call {calls[-1]['date_et']}")
        for peak in missed:
            prior = [d for d in days if d["decision"] == "budget_exhausted"
                     and d["date_et"] < peak["date_et"]]
            print(f"  Missed {peak['date_et']} at {float(peak['forecast_peak_mw']):,.0f} MW forecast. "
                  f"Earlier blocked calls: {len(prior)}")


def buildings():
    """A change in rank alone does not remove a candidate from the list."""
    rows = records("nyc-benchmarking/shortlist-summary.csv")
    if {r["property_type"] for r in rows} != {"Office", "Multifamily Housing"} or len(rows) != 2:
        raise ValueError("Expected two peer groups")
    for r in rows:
        if (r["report_year"] != "2024" or int(r["retained_n"]) + int(r["removed_n"]) != int(r["naive_n"])
                or int(r["retained_n"]) + int(r["added_n"]) != int(r["audited_n"])):
            raise ValueError("Cannot reconcile cohort membership")
        print(f"{r['property_type']}: replaced {r['removed_n']}/{r['naive_n']}, "
              f"retained {r['retained_n']}")
    replaced = sum(int(r["removed_n"]) for r in rows)
    total = sum(int(r["naive_n"]) for r in rows)
    changed = sum(int(r["changed_slot_n"]) for r in rows)
    print(f"Replaced {replaced}/{total} ({replaced/total:.0%}), {changed} ranks changed, "
          f"{changed-replaced} retained picks moved")


def queue():
    """Sum eligible rows within each period, never across overlapping periods."""
    data = records("pjm-queue/battery-size-comparison.csv")
    for period in ("All eligible years", "2018–2020"):
        rows = [r for r in data if r["entry_year"] == period]
        if len(rows) != 2 or len({r["size_band"] for r in rows}) != 2:
            raise ValueError("Expected two size groups per period")
        print(period)
        for r in rows:
            print(f"  {r['size_band']}: {r['within_five_requests']}/{r['eligible_requests']} confirmed")
        for unit in ("requests", "proposed_mw"):
            def total(field):
                return sum(Decimal(r[f"{field}_{unit}"]) for r in rows)
            eligible = total("eligible")
            timely = total("within_five")
            possible = timely + total("ambiguous")
            if possible + total("non_operational") + total("after_five") != eligible:
                raise ValueError("Outcomes do not reconcile")
            print(f"  {unit}: {timely:,}/{eligible:,}, confirmed {timely/eligible:.2%}, "
                  f"upper bound {possible/eligible:.2%}")


if __name__ == "__main__":
    cases = {"alerts": alerts, "buildings": buildings, "queue": queue}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=cases)
    selected = parser.parse_args().case
    for name, run in cases.items():
        if not selected or name == selected:
            run()
