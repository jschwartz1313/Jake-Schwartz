"""Rebuild the PJM standalone battery screen from Queued Up 2026."""

import argparse
import csv
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import hashlib
import json
from math import fsum, isfinite
from pathlib import Path, PurePosixPath
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from decision_chart import write_chart


SOURCE_URL = ("https://eta-publications.lbl.gov/sites/default/files/2026-05/"
              "lbnl_ix_queue_data_file_thru2025.xlsx")
SHA256 = "794582d3281c6a305e9615fcfec3fae9dc85be2165216d33760b677e976a08b6"
CUTOFFS = (10, 25, 50, 100)
PERIODS = ((2018, 2020, 5), (2018, 2020, 3), (2021, 2022, 3), (2000, 2020, 5))
AS_OF = date(2025, 12, 31)
FIRST_ENTRY = date(2000, 1, 1)
QUEUE_SHEET = "03. Complete Queue Data"
REQUIRED_COLUMNS = {
    "entity", "q_id", "q_date", "q_status", "on_date", "project_type",
    "type_1", "type_2", "type_3", "type_clean", "mw_1", "mw_2", "mw_3",
}
NON_OPERATIONAL = {"active", "withdrawn", "suspended"}
MISSING = {"", "na", "n/a", "null", "nan", "-", "not available"}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def text(value):
    value = str(value or "").strip()
    return "" if value.casefold() in MISSING else value


def spreadsheet_rows(archive, sheet_path, shared_strings):
    """Read cached cell values for the selected sheet, preserving row numbers."""
    with archive.open(sheet_path) as stream:
        for _, row in ET.iterparse(stream, events=("end",)):
            if row.tag != NS + "row":
                continue
            cells = {}
            for cell in row.findall(NS + "c"):
                column = cell.attrib["r"].rstrip("0123456789")
                value = cell.findtext(NS + "v", default="")
                kind = cell.get("t")
                if kind == "s":
                    value = shared_strings[int(value)]
                elif kind == "inlineStr":
                    value = "".join(item.text or "" for item in cell.iter(NS + "t"))
                cells[column] = value
            yield int(row.attrib["r"]), cells
            row.clear()


def read_workbook(path):
    with ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {relation.get("Id"): relation.get("Target") for relation in relations}
        sheets = {sheet.get("name"): sheet.get(REL_NS + "id")
                  for sheet in workbook.iter(NS + "sheet")}
        codebook_sheets = [name for name in sheets if re.search(r"code\s*book|data dictionary", name, re.I)]
        if QUEUE_SHEET not in sheets or not codebook_sheets:
            raise ValueError(f"Expected the queue sheet and embedded codebook. Sheets: {', '.join(sheets)}")
        properties = workbook.find(NS + "workbookPr")
        epoch = date(1899, 12, 30)
        if properties is not None and properties.get("date1904") in {"1", "true"}:
            epoch = date(1904, 1, 1)
        shared_strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(node.text or "" for node in entry.iter(NS + "t"))
                for entry in root
            ]
        target = targets[sheets[QUEUE_SHEET]]
        sheet_path = target.lstrip("/") if target.startswith("/") else str(PurePosixPath("xl", target))
        rows = spreadsheet_rows(archive, sheet_path, shared_strings)
        for source_row, cells in rows:
            headers = {text(name).casefold(): column for column, name in cells.items()}
            if REQUIRED_COLUMNS <= headers.keys():
                break
            if source_row >= 20:
                raise ValueError(f"Queue data header not found. Expected fields: {sorted(REQUIRED_COLUMNS)}")
        else:
            raise ValueError("Queue sheet has no header.")
        keep = REQUIRED_COLUMNS
        columns = {name: column for name, column in headers.items() if name in keep}
        records = [{"source_row": number, **{name: cells.get(column, "") for name, column in columns.items()}}
                   for number, cells in rows if cells]
        return records, epoch


def read_date(value, epoch):
    value = text(value)
    if not value:
        return None
    try:
        if re.fullmatch(r"\d{5}(?:\.\d+)?", value):
            return epoch + timedelta(days=int(float(value)))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[ T].*)?", value):
            return datetime.fromisoformat(value).date()
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", value):
            return datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        return None
    return None


def anniversary(entry, horizon):
    # A February 29 entry reaches its third or fifth anniversary on February 28.
    return entry.replace(year=entry.year + horizon, day=28 if (entry.month, entry.day) == (2, 29) else entry.day)


def positive_mw(value):
    try:
        capacity = float(text(value).replace(",", ""))
    except ValueError:
        return None
    return capacity if isfinite(capacity) and capacity > 0 else None


def classify(status, raw_online, online, entry, deadline):
    if not status or status not in NON_OPERATIONAL | {"operational"}:
        return "ambiguous", "missing_status" if not status else "unrecognized_status"
    if raw_online and online is None:
        return "ambiguous", "unusable_actual_online_date"
    if online and not entry <= online <= AS_OF:
        return "ambiguous", "actual_online_date_outside_valid_range"
    if status != "operational":
        if online:
            return "ambiguous", "non_operational_status_with_actual_online_date"
        return status, ""
    if not online:
        return "ambiguous", "operational_missing_actual_online_date"
    return ("timely" if online <= deadline else "late"), ""


@dataclass(frozen=True)
class Request:
    entry: date
    mw: float
    status: str
    actual: str


def select(records, epoch):
    """Only the four fields needed for analysis leave this selection step."""
    seen, requests = set(), []
    audit = Counter()
    for row in records:
        if text(row["entity"]).casefold() != "pjm":
            continue
        audit["pjm_rows"] += 1
        key = text(row["q_id"]).casefold()
        if not key or key in seen:
            raise ValueError("Missing or repeated PJM identifier. Review the request unit.")
        seen.add(key)
        types = [text(row[f"type_{i}"]).casefold() for i in (1, 2, 3)]
        combined = text(row["type_clean"]).casefold()
        if "battery" not in types and "battery" not in combined:
            continue
        if any(types[1:]) or "+" in combined:
            audit["battery_hybrids"] += 1
            component = [positive_mw(row[f"mw_{i}"]) for i, t in enumerate(types, 1) if t == "battery"]
            if not any(component):
                audit["hybrids_without_positive_battery_mw"] += 1
            continue
        if types[0] != "battery" or combined != "battery":
            raise ValueError("Unresolved standalone technology coding.")
        if text(row["project_type"]).casefold() != "generation":
            audit["excluded_non_generation"] += 1
            continue
        audit["standalone_batteries"] += 1
        entry = read_date(row["q_date"], epoch)
        mw = positive_mw(row["mw_1"])
        status = text(row["q_status"]).casefold()
        if entry is None:
            audit["invalid_entry" if text(row["q_date"]) else "missing_entry"] += 1
            audit["undated_withdrawn"] += int(status == "withdrawn")
            audit["undated_proposed_mw"] += mw or 0
            continue
        if not FIRST_ENTRY <= entry <= AS_OF:
            audit["entry_outside_study"] += 1
            continue
        if mw is None:
            raise ValueError("Cannot assign size for a dated battery. Review denominator rules.")
        requests.append(Request(entry, mw, status, text(row["on_date"])))
    if not requests:
        raise ValueError("No dated PJM standalone batteries.")
    audit["dated_with_positive_mw"] = len(requests)
    return requests, audit


def score(requests, epoch, horizon):
    scored, issues, inventory = [], Counter(), []
    for year in range(FIRST_ENTRY.year, AS_OF.year + 1):
        group = [r for r in requests if r.entry.year == year]
        # Even an observed early success stays out if its entry cohort lacks follow-up.
        complete = anniversary(date(year, 12, 31), horizon) <= AS_OF
        inventory.append(dict(horizon=horizon, entry_year=year,
                              coverage="complete" if complete else "censored",
                              requests=len(group), proposed_mw=round(fsum(r.mw for r in group), 6)))
        if complete:
            for r in group:
                result, issue = classify(r.status, r.actual, read_date(r.actual, epoch),
                                         r.entry, anniversary(r.entry, horizon))
                scored.append((year, r.mw, result))
                if issue:
                    issues[issue] += 1
    return scored, issues, inventory


def summarize(rows):
    counts = Counter(result for _, _, result in rows)
    summary = {"requests": len(rows), "proposed_mw": round(fsum(m for _, m, _ in rows), 6)}
    for outcome in ("timely", "ambiguous", "late", "active", "suspended", "withdrawn"):
        summary[outcome] = counts[outcome]
        summary[outcome + "_mw"] = round(fsum(m for _, m, r in rows if r == outcome), 6)
    for unit, total, suffix in (("request", "requests", ""), ("mw", "proposed_mw", "_mw")):
        for bound in ("confirmed", "upper"):
            numerator = summary["timely" + suffix]
            if bound == "upper":
                numerator += summary["ambiguous" + suffix]
            summary[unit + "_" + bound] = numerator / summary[total] if summary[total] else None
    return summary


RATES = ("request_confirmed", "request_upper", "mw_confirmed", "mw_upper")


def compare(scored, start, end, horizon, cutoff):
    """Pool each band, then standardize to an identical mix of supported years."""
    group = [r for r in scored if start <= r[0] <= end]
    bands = {"below": [r for r in group if r[1] < cutoff],
             "at_or_above": [r for r in group if r[1] >= cutoff], "all": group}
    annual = {}
    for year in range(start, end + 1):
        annual[year] = {band: summarize([r for r in rows if r[0] == year])
                        for band, rows in bands.items()}
    common = [y for y, a in annual.items() if a["below"]["requests"] and a["at_or_above"]["requests"]]
    summaries = []
    for band, rows in bands.items():
        means = {"equal_year_" + rate: (fsum(annual[y][band][rate] for y in common) / len(common)
                                       if common else None) for rate in RATES}
        summaries.append(dict(period=f"{start}-{end}", horizon=horizon, cutoff_mw=cutoff, band=band,
                              **summarize(rows), common_years=" ".join(map(str, common)), **means))
    return summaries, annual


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(workbook, out):
    with workbook.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("Unexpected workbook SHA-256. Use the pinned 2026 release.")
    records, epoch = read_workbook(workbook)
    requests, audit = select(records, epoch)
    annual, inventory, summaries, issues = [], [], [], {}
    for horizon in (5, 3):
        scored, issues[horizon], coverage = score(requests, epoch, horizon)
        inventory.extend(coverage)
        for cutoff in CUTOFFS:
            _, years = compare(scored, FIRST_ENTRY.year, AS_OF.year - horizon, horizon, cutoff)
            for year, bands in years.items():
                if bands["all"]["requests"]:
                    for band, data in bands.items():
                        annual.append(dict(entry_year=year, horizon=horizon, cutoff_mw=cutoff,
                                           band=band, **data))
            for start, end, window in PERIODS:
                if window != horizon:
                    continue
                if end + horizon > AS_OF.year:
                    raise ValueError("Incomplete cohort in reporting period.")
                rows, _ = compare(scored, start, end, horizon, cutoff)
                summaries.extend(rows)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "annual.csv", annual)
    write_csv(out / "coverage.csv", inventory)
    write_csv(out / "sensitivity.csv", summaries)
    metadata = dict(source=SOURCE_URL, sha256=SHA256, snapshot=AS_OF.isoformat(),
                    credit="Lawrence Berkeley National Laboratory and GridTracker, Queued Up 2026",
                    license="https://creativecommons.org/licenses/by/4.0/",
                    adaptation="PJM battery filters, calendar horizons, size bands and aggregation",
                    audit=audit, ambiguous_by_horizon=issues)
    (out / "audit.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    # Classic script so a downloaded copy works offline under file:// as well as on Pages.
    compact = [{k: row[k] for k in ("entry_year", "horizon", "cutoff_mw", "band", "requests",
                "timely", "ambiguous", "proposed_mw", "timely_mw", "ambiguous_mw")} for row in annual
               if row["band"] != "all"]
    data = dict(summary=summaries, annual=compact, coverage=inventory)
    (out / "screen-data.js").write_text(
        "// Adapted from LBNL & GridTracker, Queued Up 2026, CC BY 4.0. See README.md.\n"
        "const batteryData = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8")
    write_chart(out / "decision.svg", summaries)
    return metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    print(json.dumps(build(args.workbook, args.out), indent=2))


if __name__ == "__main__":
    main()
