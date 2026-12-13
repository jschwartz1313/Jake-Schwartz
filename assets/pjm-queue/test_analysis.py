"""Boundary cases, published-result regressions and an optional full CLI rebuild."""

import csv
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

import analyze as a


HERE = Path(__file__).resolve().parent
EPOCH = date(1899, 12, 30)
WORKBOOK = os.environ.get("QUEUED_UP_XLSX")


def read(name):
    with (HERE / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class Rules(unittest.TestCase):
    def test_anniversaries_are_inclusive(self):
        entry = date(2020, 2, 29)
        for years in (3, 5):
            limit = a.anniversary(entry, years)
            self.assertEqual(limit, date(2020 + years, 2, 28))
            for actual, expected in ((entry, "timely"), (limit, "timely"),
                                     (date(limit.year, 3, 1), "late")):
                self.assertEqual(a.classify("operational", str(actual), actual, entry, limit)[0], expected)

    def test_status_date_ambiguities(self):
        for status, raw in [("operational", ""), ("active", "2021-02-01"),
                            ("withdrawn", "2025-02-02"), ("suspended", "bad"),
                            ("operational", "2017-12-31"), ("operational", "2026-01-01"),
                            ("", ""), ("unexpected", "")]:
            self.assertEqual(a.classify(status, raw, a.read_date(raw, EPOCH),
                                        date(2018, 1, 1), date(2023, 1, 1))[0], "ambiguous")
        for status in a.NON_OPERATIONAL:
            self.assertEqual(a.classify(status, "", None, date(2018, 1, 1), date(2023, 1, 1))[0], status)

    def test_censor_even_known_early_outcomes(self):
        rows = [a.Request(date(2020, 12, 31), 40, "operational", "2025-12-31"),
                a.Request(date(2021, 1, 1), 20, "operational", "2021-07-01"),
                a.Request(date(2023, 1, 1), 10, "withdrawn", "")]
        self.assertEqual(a.score(rows, EPOCH, 5)[0], [(2020, 40, "timely")])
        self.assertEqual(a.score(rows, EPOCH, 3)[0], [(2020, 40, "late"), (2021, 20, "timely")])

    def test_overlap_and_threshold(self):
        rows = [(2018, 1, "timely"), (2019, 1, "timely"), (2019, 49, "active"),
                (2019, 50, "withdrawn"), (2020, 2, "active"), (2020, 90, "active")]
        (small, large, _), years = a.compare(rows, 2018, 2020, 5, 50)
        self.assertEqual(large["requests"], 2)
        self.assertEqual(small["common_years"], "2019 2020")
        self.assertEqual(small["request_confirmed"], 0.5)
        self.assertEqual(small["equal_year_request_confirmed"], 0.25)
        self.assertEqual(small["equal_year_mw_confirmed"], 0.01)
        self.assertIsNone(years[2018]["at_or_above"]["request_confirmed"])
        self.assertIsNone(a.compare(rows, 2018, 2018, 5, 50)[0][0]["equal_year_mw_upper"])

    def test_keep_ambiguity_in_both_denominators(self):
        s = a.summarize([(2018, 1, "timely"), (2018, 50, "ambiguous"), (2018, 49, "late")])
        self.assertEqual((s["request_confirmed"], s["request_upper"]), (1 / 3, 2 / 3))
        self.assertEqual((s["mw_confirmed"], s["mw_upper"]), (0.01, 0.51))

    def test_hybrids_ids_and_invalid_sizes(self):
        r = dict(entity="PJM", q_id="test", type_1="Battery", type_2="", type_3="",
                 type_clean="Battery", project_type="Generation", q_status="active",
                 q_date="2019-01-01", on_date="", mw_1="50")
        hybrid = dict(r, q_id="hybrid", type_1="Solar", type_2="Battery",
                      type_clean="Solar+Battery", mw_2="")
        selected, audit = a.select([r, hybrid], EPOCH)
        self.assertEqual(len(selected), 1)
        self.assertEqual(audit["hybrids_without_positive_battery_mw"], 1)
        for bad in [[r, r], [dict(r, mw_1="0")], [dict(r, mw_1="NaN")], [dict(r, q_id="")]]:
            with self.assertRaises(ValueError):
                a.select(bad, EPOCH)

    def test_checksum_before_processing(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                a.build(HERE / "audit.json", Path(tmp) / "out")
            self.assertFalse((Path(tmp) / "out").exists())


class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {(s["period"], int(s["horizon"]), int(s["cutoff_mw"]), s["band"]): s
                    for s in read("sensitivity.csv")}

    def test_original_site_baseline(self):
        for legacy in read("battery-size-comparison.csv"):
            band = "below" if legacy["size_band"].startswith("Below") else "at_or_above"
            period = "2000-2020" if legacy["entry_year"].startswith("All") else "2018-2020"
            s = self.data[period, 5, 50, band]
            for new, old in [("requests", "eligible_requests"), ("timely", "within_five_requests"),
                             ("ambiguous", "ambiguous_requests"), ("proposed_mw", "eligible_proposed_mw"),
                             ("timely_mw", "within_five_proposed_mw"), ("ambiguous_mw", "ambiguous_proposed_mw")]:
                self.assertEqual(float(s[new]), float(legacy[old]))

    def test_matched_cutoffs_and_equal_years(self):
        for cut, count, timely in [(10, 269, 2), (25, 176, 0), (50, 139, 0), (100, 69, 0)]:
            s = self.data["2018-2020", 5, cut, "at_or_above"]
            self.assertEqual((int(s["requests"]), int(s["timely"])), (count, timely))
            self.assertEqual(s["common_years"], "2018 2019 2020")
        below = self.data["2018-2020", 5, 50, "below"]
        self.assertAlmostEqual(float(below["equal_year_request_confirmed"]), 0.0447839506)
        self.assertAlmostEqual(float(below["equal_year_mw_confirmed"]), 0.023008389)

    def test_period_totals_and_coverages(self):
        expected = [("2000-2020", 5, 462, 32, 4, 20790.823, 311.58, 38),
                    ("2018-2020", 5, 300, 7, 0, 19217.79, 48.78, 0),
                    ("2018-2020", 3, 300, 4, 0, 19217.79, 6.48, 0),
                    ("2021-2022", 3, 325, 0, 0, 35966.56, 0, 0)]
        for period, horizon, *values in expected:
            row = self.data[period, horizon, 50, "all"]
            self.assertEqual([float(row[k]) for k in ("requests", "timely", "ambiguous", "proposed_mw",
                                                       "timely_mw", "ambiguous_mw")], values)
        coverage = read("coverage.csv")
        for h, n in [(5, 453), (3, 128)]:
            rows = [r for r in coverage if int(r["horizon"]) == h]
            self.assertEqual(sum(int(r["requests"]) for r in rows), 915)
            self.assertEqual(sum(int(r["requests"]) for r in rows if r["coverage"] == "censored"), n)
        audit = json.loads((HERE / "audit.json").read_text())["audit"]
        self.assertEqual((audit["missing_entry"], audit["hybrids_without_positive_battery_mw"]), (28, 525))

    def test_every_summary_reconciles_to_annual_data(self):
        self.assertEqual(len(self.data), 48)
        annual = read("annual.csv")
        for (period, h, cutoff, band), summary in self.data.items():
            start, end = map(int, period.split("-"))
            self.assertLessEqual(end + h, a.AS_OF.year)
            rows = [r for r in annual if r["band"] == band and int(r["horizon"]) == h
                    and int(r["cutoff_mw"]) == cutoff and start <= int(r["entry_year"]) <= end]
            for unit, suffix in [("requests", ""), ("proposed_mw", "_mw")]:
                parts = [x + suffix for x in ("timely", "ambiguous", "late", "active", "withdrawn", "suspended")]
                self.assertAlmostEqual(sum(float(summary[p]) for p in parts), float(summary[unit]))
                for k in [unit] + parts:
                    self.assertAlmostEqual(sum(float(r[k]) for r in rows), float(summary[k]))

    def test_chart_and_no_source_fields(self):
        root = ElementTree.parse(HERE / "decision.svg").getroot()
        self.assertIn("48.78 / 19,217.79", "".join(root.itertext()))
        for name in ("screen-data.js", "annual.csv", "audit.json", "sensitivity.csv", "coverage.csv"):
            content = (HERE / name).read_text()
            for raw in ("q_id", "q_date", "on_date", "source_row"):
                self.assertNotIn(raw, content)

    @unittest.skipUnless(WORKBOOK, "Set QUEUED_UP_XLSX to verify the separate diligence example")
    def test_yadkins_is_held_out_of_its_own_comparison(self):
        records, epoch = a.read_workbook(Path(WORKBOOK))
        case = [r for r in records if a.text(r["entity"]).casefold() == "pjm"
                and a.text(r["q_id"]).upper() == "AE2-156"]
        self.assertEqual(len(case), 1)
        self.assertEqual(a.read_date(case[0]["q_date"], epoch), date(2019, 3, 15))
        self.assertEqual(a.positive_mw(case[0]["mw_1"]), 100)
        others, _ = a.select([r for r in records if r is not case[0]], epoch)
        scored, _, _ = a.score(others, epoch, 5)
        (_, peers, total), _ = a.compare(scored, 2018, 2020, 5, 50)
        self.assertEqual((peers["requests"], peers["proposed_mw"]), (138, 16055.27))
        self.assertEqual((peers["timely"], peers["ambiguous"]), (0, 0))
        self.assertEqual((total["requests"], total["timely"]), (299, 7))
        for file in ("annual.csv", "sensitivity.csv", "coverage.csv", "screen-data.js", "audit.json"):
            self.assertNotIn("AE2-156", (HERE / file).read_text())

    @unittest.skipUnless(WORKBOOK, "Set QUEUED_UP_XLSX to test the real workbook CLI")
    def test_rebuild_cli_byte_for_byte(self):
        with TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-B", str(HERE / "analyze.py"), WORKBOOK, "--out", tmp],
                           check=True, capture_output=True)
            names = {"screen-data.js", "annual.csv", "audit.json", "coverage.csv", "sensitivity.csv", "decision.svg"}
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, names)
            for name in names:
                self.assertTrue((HERE / name).read_bytes() == (Path(tmp) / name).read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
