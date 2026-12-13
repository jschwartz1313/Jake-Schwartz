import unittest

from source import ALERTS
from triage import STANDALONE, assess, compare, prepare, worklist


def disclosure(property_id, eui=100, **overrides):
    return {
        "report_year": "2024",
        "property_id": property_id,
        "parent_property_id": STANDALONE,
        "primary_property_type": "Office",
        "number_of_buildings": 1,
        "property_gfa_calculated_1": 1000,
        "property_gfa_self_reported": 1000,
        "weather_normalized_site_eui": eui,
        "metered_areas_energy": "Whole Property",
        **dict.fromkeys(ALERTS, "Ok"),
        "alert_energy_meter_has_single": "Ok",
        **overrides,
    }


def audited_case(property_id, raw_rank, eui=100, **overrides):
    return assess({
        "id": property_id,
        "raw_rank": raw_rank,
        "eui": eui,
        "parent": "standalone|" + STANDALONE,
        "referenced": 0,
        "buildings": 1,
        "area": 1000,
        "months": "Ok",
        "gaps": "Ok",
        "overlaps": "Ok",
        "meters": "Ok",
        "boundary": "Whole Property",
        "long_entry": "Ok",
        **overrides,
    }, floor=1000)


class PrepareTests(unittest.TestCase):
    def test_property_keys_parent_links_and_ranking(self):
        rows = [
            disclosure("10"),
            disclosure("2"),
            disclosure("002"),
            disclosure("3", 999),
            disclosure("3", 999, primary_property_type="Warehouse"),
            disclosure("bad-id", parent_property_id="2, 10; 10", primary_property_type="Warehouse"),
            disclosure("0"),
            disclosure("5", "NaN"),
            disclosure("6", 0),
            disclosure("7", -3),
            disclosure("8", 120, primary_property_type="Multifamily Housing"),
        ]
        db, profile = prepare(rows)
        self.addCleanup(db.close)
        self.assertEqual(profile, {
            "rows": 11, "invalid_ids": 2, "multi_parent_rows": 1,
            "unique_ids": 7, "duplicate_keys": 2, "identical_extra_rows": 1, "conflict_keys": 1,
        })
        reading_rows = db.execute("SELECT id, reading FROM peers WHERE id >= 5 AND id <= 7 ORDER BY id")
        self.assertEqual([tuple(row) for row in reading_rows], [
            (5, "EUI_MISSING"), (6, "EUI_ZERO"), (7, "EUI_NEGATIVE"),
        ])
        ranked = db.execute("SELECT kind, id, referenced, raw_rank FROM ranked ORDER BY kind, raw_rank")
        self.assertEqual([tuple(row) for row in ranked], [
            ("Multifamily Housing", 8, 0, 1), ("Office", 2, 1, 1), ("Office", 10, 1, 2),
        ])


class AssessTests(unittest.TestCase):
    def test_floor_and_eui_thresholds_are_inclusive(self):
        for eui, area, code in (
            (5, 1000, "DESK_CHECK"),
            (1000, 1000, "DESK_CHECK"),
            (4.99, 1000, "EUI_RANGE"),
            (1000.01, 1000, "EUI_RANGE"),
            (5, 999.99, "AREA_SMALL"),
            (5, 0, "AREA_INVALID"),
            (5, None, "AREA_INVALID"),
        ):
            with self.subTest(eui=eui, area=area):
                case = audited_case(1, 1, eui, area=area)
                self.assertEqual(case.codes, code)
                self.assertEqual(case.passes("program"), code == "DESK_CHECK")

    def test_overlapping_flags_keep_primary_route_and_unknowns(self):
        case = audited_case(
            1, 1, 1001, parent="unknown|Unresolved", referenced=1, buildings=None,
            area=999, months="Possible Issue", gaps="Unable to Check", overlaps=None,
            boundary="Common Area", long_entry=None,
        )
        self.assertEqual(case.flags, {
            "scope": ["UNKNOWN_SCOPE", "REFERENCED_PARENT", "BUILDING_COUNT"],
            "area": ["AREA_SMALL"],
            "coverage": ["SHORT_YEAR", "GAP_UNKNOWN", "OVERLAP_UNKNOWN"],
            "boundary": ["METER_SCOPE", "LONG_ENTRY_UNKNOWN"],
            "range": ["EUI_RANGE"],
        })
        self.assertEqual(case.route, "scope")
        self.assertTrue(case.passes("naive"))
        self.assertFalse(case.passes("program"))
        self.assertEqual(
            audited_case(2, 2, parent="linked|1, 3", long_entry="Possible Issue").codes,
            "PARENT_LINK|LONG_ENTRY",
        )


class WorklistTests(unittest.TestCase):
    def setUp(self):
        self.cases = [
            audited_case(1, 1, 100),
            audited_case(2, 2, 90, area=999, gaps="Possible Issue"),
            audited_case(3, 3, 80),
            audited_case(4, 4, 70, boundary=None),
            audited_case(5, 5, 60),
            audited_case(6, 6, 50),
        ]

    def test_compare_counts_replacements_separately_from_changed_slots(self):
        screened = [case for case in self.cases if case.passes("program")]
        self.assertEqual(compare(self.cases, screened, 3), {
            "eligible": 4, "retained": 2, "replaced": 1, "changed_positions": 2,
            "last_raw_rank": 5, "cutoff_site_eui": 60,
        })
        with self.assertRaisesRegex(ValueError, "Too few eligible"):
            compare(self.cases, screened[:2], 3)

    def test_worklist_keeps_held_records_and_refills_until_budget(self):
        review = list(worklist(self.cases, 2024, "Office", budget=3))
        self.assertEqual([r["raw_rank"] for r in review], [1, 2, 3, 4, 5])
        self.assertEqual([r["desk_rank"] for r in review], [1, "", 2, "", 3])
        self.assertEqual([r["route"] for r in review], ["desk", "area", "desk", "boundary", "desk"])
        self.assertEqual(review[1]["codes"], "AREA_SMALL|GAP")
        self.assertEqual(review[3]["codes"], "METER_SCOPE")
        self.assertEqual([r["in_naive_top20"] for r in review], ["yes", "yes", "yes", "no", "no"])
        self.assertTrue(all("id" not in r and r["status"] == "Pending" for r in review))
        with self.assertRaisesRegex(ValueError, "budget not filled"):
            list(worklist(self.cases[:4], 2024, "Office", budget=3))


if __name__ == "__main__":
    unittest.main()
