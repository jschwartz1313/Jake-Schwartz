import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

import source


def metadata(stamp=100, fields=source.FIELDS):
    return {"rowsUpdatedAt": stamp, "columns": [{"fieldName": name} for name in fields]}


def api_row(row_key, property_id="101"):
    return {"row_key": row_key, "property_id": property_id, "report_year": "2024"}


def disclosure(**values):
    return dict.fromkeys(source.FIELDS) | {"report_year": "2024", "property_id": "101"} | values


class FetchTests(unittest.TestCase):
    def test_fetch_uses_counted_id_ordered_pages(self):
        responses = [
            metadata(),
            [{"n": "3"}],
            [api_row("r1"), api_row("r2")],
            [api_row("r3", "102")],
            [{"n": "3"}],
            metadata(),
        ]
        with patch.object(source, "get_json", side_effect=responses) as request:
            batch = source.fetch(2024, page_size=2)

        count_call = call(source.RESOURCE, select="count(*) as n", where="report_year=2024")
        page_queries = {
            "select": ":id as row_key," + ",".join(source.FIELDS),
            "where": "report_year=2024",
            "order": ":id",
            "limit": 2,
        }
        self.assertEqual(request.call_args_list, [
            call(source.METADATA),
            count_call,
            call(source.RESOURCE, **page_queries, offset=0),
            call(source.RESOURCE, **page_queries, offset=2),
            count_call,
            call(source.METADATA),
        ])
        self.assertEqual(batch, {
            "api_count": 3,
            "rows_updated": 100,
            "rows": [disclosure(), disclosure(), disclosure(property_id="102")],
        })

    def test_fetch_rejects_wrong_metadata_schema(self):
        with patch.object(source, "get_json", return_value=metadata(fields=source.FIELDS[:-1])):
            with self.assertRaisesRegex(ValueError, "schema changed"):
                source.fetch(2024)

    def test_fetch_rejects_short_pages_and_duplicate_api_keys(self):
        for page, error in (
            ([], "Short page"),
            ([api_row("r1", "102")], "duplicate API row key"),
        ):
            with self.subTest(error=error):
                responses = [metadata(), [{"n": "2"}], [api_row("r1")], page]
                with patch.object(source, "get_json", side_effect=responses):
                    with self.assertRaisesRegex(ValueError, error):
                        source.fetch(2024, page_size=1)

    def test_fetch_rejects_empty_or_changing_source(self):
        for scenario, responses in (
            ("empty", [metadata(), [{"n": "0"}]]),
            ("count changed", [metadata(), [{"n": "1"}], [api_row("r1")], [{"n": "2"}]]),
            ("stamp changed", [
                metadata(), [{"n": "1"}], [api_row("r1")], [{"n": "1"}], metadata(stamp=101),
            ]),
        ):
            with self.subTest(scenario=scenario):
                with patch.object(source, "get_json", side_effect=responses):
                    with self.assertRaisesRegex(ValueError, "Source changed or empty"):
                        source.fetch(2024)


class ValidationAndCacheTests(unittest.TestCase):
    def test_validate_rejects_wrong_year_schema_or_annual_count(self):
        incomplete = disclosure()
        incomplete.pop("weather_normalized_site_eui")
        for rows, count, error in (
            ([disclosure(report_year="2025")], 1, "calendar year or schema"),
            ([incomplete], 1, "calendar year or schema"),
            ([disclosure()], 2, "Annual row count"),
        ):
            with self.subTest(error=error, rows=rows):
                with self.assertRaisesRegex(ValueError, error):
                    source.validate(2024, {"rows": rows, "api_count": count, "rows_updated": 100})

    def test_private_cache_round_trip_does_not_fetch_offline(self):
        batch = {"rows": [disclosure()], "api_count": 1, "rows_updated": 100}
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "private"
            with patch.object(source, "fetch", return_value=batch) as fetch:
                online = source.load(2024, cache=cache)
            fetch.assert_called_once_with(2024)
            self.assertTrue((cache / "ll84-2024.json.gz").is_file())
            self.assertEqual((cache / "ll84-2024.json.gz").stat().st_mode & 0o077, 0)
            self.assertEqual(cache.stat().st_mode & 0o077, 0)
            with patch.object(source, "fetch") as fetch:
                self.assertEqual(source.load(2024, cache=cache, offline=True), online)
            fetch.assert_not_called()

    def test_reject_shared_cache_directory(self):
        batch = {"rows": [disclosure()], "api_count": 1, "rows_updated": 100}
        with tempfile.TemporaryDirectory() as tmp, patch.object(source, "fetch", return_value=batch):
            cache = Path(tmp) / "shared"
            cache.mkdir()
            cache.chmod(0o755)
            with self.assertRaisesRegex(ValueError, "private cache directory"):
                source.load(2024, cache=cache)
            self.assertEqual(list(cache.iterdir()), [])

    def test_offline_requires_cache_and_project_cache_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "offline needs --cache"):
            source.load(2024, offline=True)
        project_cache = Path(source.__file__).resolve().parent / "unused-test-cache"
        with self.assertRaisesRegex(ValueError, "private cache path outside the repository"):
            source.load(2024, cache=project_cache, offline=True)


if __name__ == "__main__":
    unittest.main()
