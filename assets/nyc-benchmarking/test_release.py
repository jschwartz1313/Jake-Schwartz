"""Regression and reconciliation tests on the public, identifier-free release."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import unittest

from triage import ACTIONS, BUDGETS, COHORTS, FLOORS, RULES, YEARS

ROOT = Path(__file__).resolve().parent


def table(name):
    with (ROOT / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def key(row):
    return int(row["year"]), row["cohort"], int(row["floor_ft2"]), int(row["budget"])


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.rules = {(key(r), r["rule"]): r for r in table("scenarios")}
        self.routes = {key(r): r for r in table("routing")}

    def test_annual_funnel(self):
        source = json.loads((ROOT / "source-manifest.json").read_text())
        self.assertEqual([r["api_count"] for r in source], [39090, 43016])
        self.assertEqual(len(set(r["rows_updated"] for r in source)), 1)
        for r, m in zip(table("year-audit"), source, strict=True):
            self.assertEqual(int(r["year"]), m["year"])
            self.assertEqual(int(r["rows"]), m["api_count"])
            self.assertEqual(r["unique_ids"], r["rows"])
            self.assertEqual(r["duplicate_keys"], "0")
        for row in table("cohorts"):
            k = int(row["year"]), row["cohort"], 1000, 20
            self.assertEqual(int(row["unique_peers"]),
                             sum(int(row[x]) for x in ("positive", "zero", "negative", "missing")))
            self.assertEqual(self.rules[k, "naive"]["eligible"], row["positive"])
            self.assertEqual(self.rules[k, "program"]["eligible"], row["program"])

    def test_every_scenario_and_routing_partition(self):
        self.assertEqual(len(table("scenarios")), 336)
        self.assertEqual(len(self.rules), 336)
        self.assertEqual(len(self.routes), 48)
        for k, route in self.routes.items():
            year, cohort, area, n = k
            self.assertIn(year, YEARS)
            self.assertIn(cohort, COHORTS)
            self.assertIn(area, FLOORS)
            self.assertIn(n, BUDGETS)
            both, scope, size, neither = (int(route[c]) for c in ("both", "scope_only", "area_only", "neither"))
            self.assertEqual(both + scope + size + neither, n)
            self.assertEqual(int(self.rules[k, "scope"]["replaced"]), scope + both)
            self.assertEqual(int(self.rules[k, "area"]["replaced"]), size + both)
            self.assertEqual(int(self.rules[k, "both"]["retained"]), neither)
            self.assertEqual(int(self.rules[k, "program"]["last_raw_rank"]),
                             sum(int(route["route_" + action]) for action in ACTIONS))
            self.assertEqual(int(route["route_desk"]), n)
            for rule in RULES:
                line = self.rules[k, rule]
                self.assertEqual(int(line["replaced"]) + int(line["retained"]), n)
                self.assertLessEqual(int(line["replaced"]), int(line["changed_positions"]))
                self.assertLessEqual(int(line["changed_positions"]), n)
                self.assertGreaterEqual(int(line["eligible"]), n)
                if area == 1000:
                    self.assertEqual(int(line["different_from_1000"]), 0)
            for axis in ("scope", "area"):
                sequence = ("naive", axis, "both", "coverage", "meters", "program")
                for col in ("eligible", "retained"):
                    values = [int(self.rules[k, rule][col]) for rule in sequence]
                    self.assertEqual(values, sorted(values, reverse=True))

    def test_case_study_claims(self):
        def pair(year, rule, field="replaced", area=1000, n=20):
            return [int(self.rules[(year, cohort, area, n), rule][field]) for cohort in COHORTS]
        for year, final, scope, swaps, depth, changed, larger in (
            (2024, [20, 15], [19, 13], 8, [180, 40], [2, 0], 72),
            (2025, [20, 14], [20, 11], 7, [233, 57], [1, 0], 83),
        ):
            self.assertEqual(pair(year, "program"), final)
            self.assertEqual(pair(year, "scope"), scope)
            self.assertEqual(pair(year, "area"), [20, 2])
            self.assertEqual(sum(pair(year, "scope", "different_from_program")), swaps)
            self.assertEqual(pair(year, "program", "last_raw_rank"), depth)
            self.assertEqual(pair(year, "program", "different_from_1000", 5000), [0, 0])
            self.assertEqual(pair(year, "program", "different_from_1000", 25000), changed)
            self.assertEqual(sum(pair(year, "program", n=50)), larger)
        self.assertEqual(pair(2024, "naive", "one_ft2")[0], 20)
        self.assertEqual(pair(2024, "scope", "one_or_ten_ft2"), [3, 1])
        for old in table("shortlist-summary"):
            new = self.rules[(2024, old["property_type"], 1000, 20), "scope"]
            self.assertEqual(old["removed_n"], new["replaced"])
            self.assertEqual(old["changed_slot_n"], new["changed_positions"])

    def test_public_queue_reconstructs_results(self):
        queue = table("review-queue")
        self.assertEqual(len(queue), 510)
        self.assertEqual(set(queue[0]), set(
            "year cohort raw_rank in_naive_top20 desk_rank route codes next_check status reviewer disposition".split()))
        for r in queue:
            self.assertEqual(r["next_check"], ACTIONS[r["route"]])
            self.assertRegex(r["codes"], r"^[A-Z_|]+$")
            self.assertEqual((r["status"], r["reviewer"], r["disposition"]), ("Pending", "", ""))
        for year in YEARS:
            for cohort in COHORTS:
                k = year, cohort, 1000, 20
                rows = [r for r in queue if int(r["year"]) == year and r["cohort"] == cohort]
                self.assertEqual([int(r["raw_rank"]) for r in rows], list(range(1, len(rows)+1)))
                self.assertEqual([int(r["desk_rank"]) for r in rows if r["route"] == "desk"], list(range(1, 21)))
                self.assertEqual(rows[-1]["desk_rank"], "20")
                counts = Counter(r["route"] for r in rows)
                for action in ACTIONS:
                    self.assertEqual(counts[action], int(self.routes[k]["route_" + action]))
                self.assertEqual(sum(r["route"] != "desk" for r in rows[:20]),
                                 int(self.rules[k, "program"]["replaced"]))
        example, = table("worked-example")
        self.assertEqual(example["codes"], queue[0]["codes"])
        self.assertEqual(example["codes"], "AREA_SMALL|EUI_RANGE")
        self.assertEqual(float(example["normalized_site_eui"]), 11735310)
        self.assertEqual(float(example["calculated_area_ft2"]), 1)
        self.assertEqual(float(example["reported_area_ft2"]), 1)

    def test_local_assets_and_static_fallback(self):
        page = ROOT.parents[1] / "nyc-energy-benchmarking.html"
        html = page.read_text()
        ids = re.findall(r'\bid="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)))
        for ref in re.findall(r'(?:href|src)="([^"]+)"', html):
            if ref.startswith("#"):
                self.assertIn(ref[1:], ids)
            elif not ref.startswith("https://"):
                self.assertTrue((page.parent / ref.split("#")[0]).is_file(), ref)
        fallback = html.split('<tbody id="results">')[1].split("</tbody>")[0]
        expected = []
        for rule in RULES:
            values = [int(self.rules[(2024, c, 1000, 20), rule]["replaced"]) for c in COHORTS]
            expected.extend([*values, sum(values)])
        self.assertEqual([int(v) for v in re.findall(r"<td>(\d+)</td>", fallback)], expected)
        self.assertEqual(re.findall(r'data-kept="(\d+)"', html),
                         [self.rules[(y, c, 1000, 20), "program"]["retained"] for y in YEARS for c in COHORTS])


if __name__ == "__main__":
    unittest.main()
