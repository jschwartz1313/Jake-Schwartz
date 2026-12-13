"""Reduce the original EIA balance CSV and PJM labels to daily regional facts."""

import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def prepare(folder):
    hours = defaultdict(dict)
    with (folder / "eia930_pjm_forecasts.csv").open() as f:
        for row in csv.DictReader(f):
            if row["Balancing Authority"] != "PJM":
                raise ValueError("Expected PJM")
            stamp = datetime.strptime(
                row["UTC Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p"
            )
            start = (
                stamp.replace(tzinfo=timezone.utc) - timedelta(hours=1)
            ).astimezone(ZoneInfo("America/New_York"))
            day, he = start.date().isoformat(), start.hour + 1
            if he in hours[day] or start.minute or start.second:
                raise ValueError(stamp)
            hours[day][he] = int(row["Demand Forecast (MW)"])
    with (folder / "pjm_5cp.csv").open() as f:
        labels = {
            r["operating_date"]: int(r["hour_ending_ept"]) for r in csv.DictReader(f)
        }
    if len(hours) != 610 or len(labels) != 25 or labels.keys() - hours.keys():
        raise ValueError("Incomplete data")
    with open("data/daily.csv", "w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["date_et", "forecast_mw", "forecast_he", "official_he"])
        for day, values in sorted(hours.items()):
            if set(values) != set(range(1, 25)) or min(values.values()) <= 0:
                raise ValueError(day)
            he = max(range(13, 25), key=values.get)
            writer.writerow([day, values[he], he, labels.get(day, "")])


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
