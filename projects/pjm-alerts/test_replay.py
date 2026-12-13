import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
import replay as r


class Policy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = r.load()
        cls.scores, cls.log = r.run(cls.data)

    def test_gate(self):
        monday = date(2026, 7, 6)
        for mw, left, expected in [
            (10, 2, "save"),
            (20, 2, "override"),
            (20, 0, "empty"),
            (9, 3, "below"),
            (10, 3, "call"),
        ]:
            self.assertEqual(r.decide(monday, mw, 10, left, 2, 20), expected)
        self.assertEqual(r.decide(date(2026, 7, 5), 21, 10, 4, 2, 20), "weekend")

    def test_no_lookahead(self):
        data = dict(self.data)
        data[2026] = [
            x._replace(official=0, mw=x.mw if x.day.month < 9 else 1)
            for x in data[2026]
        ]
        _, log = r.run(data)
        for a, b in zip(self.log, log, strict=True):
            if a["date_et"] < "2026-09-01":
                for key in ("action", "threshold", "left", "extreme", "first_he"):
                    self.assertEqual(a[key], b[key])

    def test_clipping_and_wrong_hour(self):
        days = [
            r.Day(date(2026, 6, i), 11, h, label)
            for i, h, label in [(1, 13, 15), (2, 24, 21)]
        ]
        rows = list(r.replay(days, 4, {6: 10}, 20))
        self.assertEqual(
            [(x["first_he"], x["last_he"]) for x in rows], [(13, 15), (22, 24)]
        )
        self.assertEqual([x["hit"] for x in rows], [1, 0])

    def test_accounting(self):
        self.assertEqual(len(self.scores), 27)
        self.assertEqual(len(self.log), 3294)
        for s in self.scores:
            rows = [
                x
                for x in self.log
                if all(s[k] == x[k] for k in ("year", "budget", "rule"))
            ]
            self.assertEqual(len(rows), 122)
            left = s["budget"]
            for row in rows:
                left -= row["spent"]
                self.assertGreaterEqual(left, 0)
                self.assertEqual(left, row["left"])
                if row["spent"]:
                    self.assertTrue(13 <= row["first_he"] == row["last_he"] - 2 <= 22)
            self.assertEqual(left, s["unused"])
            self.assertEqual(s["hits"] + s["misses"], 5)
            self.assertEqual(s["hits"] + s["false_calls"], s["spent"])

    def test_costs_and_replay(self):
        self.assertEqual(
            [(x["date_hits"], x["hits"]) for x in self.scores if x["budget"] == 8],
            [(2, 2), (3, 3), (3, 2), (3, 2), (4, 3), (5, 4), (4, 4), (4, 4), (5, 5)],
        )
        for idle, winners in [
            (0, ["monthly"]),
            (0.25, ["monthly", "paced"]),
            (0.5, ["paced"]),
            (3, ["fixed"]),
        ]:
            self.assertEqual(
                [
                    x["rule"]
                    for x in r.economics(self.scores, 0.25, idle)
                    if x["budget"] == 12 and x["best_at_budget"]
                ],
                winners,
            )

    def test_calendar_sensitivity(self):
        actual = {
            x.day
            for days in self.data.values()
            for x in days
            if (x.day.month == 7 and x.day.day == 4 and x.day.weekday() < 5)
            or (x.day.month == 9 and x.day.day <= 7 and x.day.weekday() == 0)
        }
        self.assertEqual(r.SCREENS["actual"], actual)
        self.assertEqual(r.SCREENS["observed"], actual | {date(2026, 7, 3)})
        self.assertFalse(r.SCREENS["weekday"])
        for name, excluded in r.SCREENS.items():
            scores, log = r.run(self.data, excluded)
            self.assertEqual(len(log), 3294)
            for row in log:
                self.assertEqual(
                    row["action"] == "screened",
                    date.fromisoformat(row["date_et"]) in excluded,
                )
                if row["action"] == "screened":
                    self.assertEqual(row["spent"], 0)
            self.assertEqual(
                [
                    x["hit"]
                    for x in log
                    if x["date_et"] == "2026-09-01"
                    and x["rule"] == "paced"
                    and x["budget"] == 8
                ],
                [1],
            )
            base = name == "weekday"
            totals = list(r.economics(scores, 0, 0))
            self.assertEqual(
                [x["hits"] for x in totals],
                [
                    7,
                    4,
                    7 if name == "actual" else 8,
                    8,
                    10 if base else 9,
                    11,
                    10 if base else 12,
                    12,
                    12,
                ],
            )
            self.assertEqual(
                [(x["false_calls"], x["unused"]) for x in totals[-3:]],
                [(26 if base else 24, 0), (22, 2), (23, 1)],
            )
            if not base:
                for idle, winners in [
                    (0, ["monthly"]),
                    (0.25, list(r.RULES)),
                    (0.5, ["fixed"]),
                ]:
                    self.assertEqual(
                        [
                            x["rule"]
                            for x in r.economics(scores, 0.25, idle)
                            if x["budget"] == 12 and x["best_at_budget"]
                        ],
                        winners,
                    )

    def test_reader_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            cmd = [sys.executable, str(r.ROOT / "replay.py"), "--out", folder]
            subprocess.run(cmd, check=True, capture_output=True, cwd=folder)
            for name in [
                "index.html",
                "results/seasons.csv",
                "results/calendar.csv",
                "results/allocation.svg",
                "results/decisions.csv",
                "results/costs.csv",
            ]:
                self.assertEqual(
                    (Path(folder) / name).read_bytes(), (r.ROOT / name).read_bytes()
                )
            self.assertNotEqual(
                subprocess.run(
                    cmd + ["--false-cost", "-1"], capture_output=True
                ).returncode,
                0,
            )

    def test_screen_cli(self):
        with tempfile.TemporaryDirectory() as folder:
            cmd = [sys.executable, str(r.ROOT / "replay.py"), "--out", folder,
                   "--screen", "actual", "--unused-cost", "0.50"]
            report = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
            self.assertIn("| actual |", report)
            self.assertEqual(
                [line.split()[1] for line in report.splitlines()
                 if line.startswith("12 ") and line.endswith("*")], ["fixed"])
            for name in ["index.html", "results/calendar.csv", "results/seasons.csv",
                         "results/costs.csv", "results/decisions.csv"]:
                self.assertEqual((Path(folder) / name).read_bytes(), (r.ROOT / name).read_bytes())

    def test_paced_budget_tradeoff(self):
        for name, excluded in r.SCREENS.items():
            rows, _ = r.run(self.data, excluded)
            totals = {x["budget"]: x for x in r.economics(rows, 0, 0) if x["rule"] == "paced"}
            gain = tuple(totals[8][k] - totals[4][k] for k in ("hits", "false_calls"))
            self.assertEqual(gain, (4, 8) if name == "actual" else (3, 9))
