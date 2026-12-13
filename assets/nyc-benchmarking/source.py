"""Read the public NYC DOB disclosure. Keep identifiers in memory or a private cache."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError

RESOURCE = "https://data.cityofnewyork.us/resource/5zyy-y8am.json"
METADATA = "https://data.cityofnewyork.us/api/views/5zyy-y8am.json"
ALERTS = ("alert_energy_meter_has_less", "alert_energy_meter_has_gaps",
          "alert_energy_meter_has", "alert_energy_no_meters")
FIELDS = ("report_year", "property_id", "parent_property_id", "primary_property_type",
          "number_of_buildings", "property_gfa_calculated_1", "property_gfa_self_reported",
          "weather_normalized_site_eui", "metered_areas_energy", *ALERTS,
          "alert_energy_meter_has_single")
YEARS = (2024, 2025)


def get_json(url, **params):
    url += "?" + urlencode({"$" + k: v for k, v in params.items()}) if params else ""
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers={"User-Agent": "NYC-LL84-triage/2.0"}),
                         timeout=90) as response:
                return json.load(response)
        except (URLError, TimeoutError, json.JSONDecodeError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def fetch(year, page_size=10000):
    where = f"report_year={year}"

    def count():
        return int(get_json(RESOURCE, select="count(*) as n", where=where)[0]["n"])

    meta = get_json(METADATA)
    if set(FIELDS) - {c["fieldName"] for c in meta["columns"]}:
        raise ValueError("Disclosure schema changed")
    n = count()
    rows, seen = [], set()
    for offset in range(0, n, page_size):
        page = get_json(RESOURCE, select=":id as row_key," + ",".join(FIELDS),
                        where=where, order=":id", offset=offset, limit=page_size)
        if len(page) != min(n - offset, page_size):
            raise ValueError("Short page. Retry the extraction.")
        for item in page:
            key = item.pop("row_key")
            if not key or key in seen:
                raise ValueError("Missing or duplicate API row key")
            seen.add(key)
            rows.append({k: item.get(k) for k in FIELDS})
    if not n or count() != n or get_json(METADATA)["rowsUpdatedAt"] != meta["rowsUpdatedAt"]:
        raise ValueError("Source changed or empty. Retry the extraction.")
    return dict(api_count=n, rows_updated=meta["rowsUpdatedAt"], rows=rows)


def validate(year, batch):
    rows = batch["rows"]
    if not rows or len(rows) != batch["api_count"]:
        raise ValueError("Annual row count does not match the API")
    digest = sha256()
    for row in rows:
        if set(row) != set(FIELDS) or str(row["report_year"]) != str(year):
            raise ValueError("Incorrect calendar year or schema")
        digest.update((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode())
    return dict(year=year, api_count=len(rows), rows_updated=batch["rows_updated"],
                sha256=digest.hexdigest())


def load(year, cache=None, offline=False):
    if cache:
        cache = Path(cache).expanduser().resolve()
        # Refuse paths within this project or a git worktree, including nested folders.
        here = Path(__file__).resolve().parent
        if cache == here or here in cache.parents or any(
                (p / ".git").exists() for p in (cache, *cache.parents)):
            raise ValueError("Use a private cache path outside the repository")
        path = cache / f"ll84-{year}.json.gz"
    if offline:
        if not cache:
            raise ValueError("--offline needs --cache")
        with gzip.open(path, "rt", encoding="utf-8") as f:
            batch = json.load(f)
    else:
        batch = fetch(year)
    manifest = validate(year, batch)
    if cache and not offline:
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        if cache.stat().st_mode & 0o077:
            raise ValueError("Use a new private cache directory, accessible only to its owner")
        # Atomic replacement avoids partial replays and retains mode 0600.
        with NamedTemporaryFile(dir=cache, delete=False) as tmp:
            scratch = Path(tmp.name)
            try:
                with gzip.open(tmp, "wt", encoding="utf-8") as f:
                    json.dump(batch, f, separators=(",", ":"))
                tmp.close()
                scratch.replace(path)
            finally:
                scratch.unlink(missing_ok=True)
    return batch["rows"], manifest
