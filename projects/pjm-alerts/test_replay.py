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

    def test_reader_entry(self):
        with tempfile.TemporaryDirectory() as folder:
            cmd = [sys.executable, str(r.ROOT / "replay.py"), "--out", folder]
            subprocess.run(cmd, check=True, capture_output=True, cwd=folder)
            for name in [
                "index.html",
                "results/seasons.csv",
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
