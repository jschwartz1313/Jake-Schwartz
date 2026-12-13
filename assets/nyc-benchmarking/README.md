# NYC building energy triage

A program team has 20 multifamily and 20 office desk reviews. Should it start with the highest reported energy use per square foot?

**Route questionable records to data verification first.** The full screen replaced 35 of the original 40 picks in 2024 and 34 in a second run on 2025 disclosures. Even a team already screening for standalone buildings would change **eight** of its refilled 40 picks in 2024 and **seven** in 2025. Comparing the headline counts alone misses the records that enter during refill and then fail another check.

[Review queue](review-queue.csv) · [Scenario results](scenarios.csv) · [Overlap and routing](routing.csv) · [Worked example](worked-example.csv) · [Case study source](../../nyc-energy-benchmarking.html)

## What changed

Each column has 20 slots. Each number counts **different properties** relative to the original highest-EUI list, after refilling. Scope and area run separately before being combined. The minimum calculated building floor area is 1,000 ft² here.

| Screen | 2024 multifamily | 2024 office | 2025 multifamily | 2025 office |
|---|---:|---:|---:|---:|
| Highest positive normalized site EUI | 0 | 0 | 0 | 0 |
| Scope alone | 19 | 13 | 20 | 11 |
| Area alone | 20 | 2 | 20 | 2 |
| Scope and area | 20 | 14 | 20 | 11 |
| Add four coverage checks | 20 | 14 | 20 | 11 |
| Add whole-property and long-entry checks | 20 | 14 | 20 | 13 |
| Add EUI range, the full program screen | **20** | **15** | **20** | **14** |
| Last raw rank scanned to fill 20 full-screen slots | 180 | 40 | 233 | 57 |

- **2024.** Of the 40 original picks, 12 failed scope alone, two failed area alone, 20 failed both and six passed both. All 20 multifamily picks reported 1 ft². The scope-only list still included four records reporting 1 or 10 ft² after refill. Adding area displaced those four. The additional EUI check displaced four more from the refilled list.
- **2025.** Nine failed scope alone, zero failed area alone, 22 failed both and nine passed both. All 20 original multifamily picks failed both checks. The expanded meter checks and EUI screen still changed seven picks on the refilled scope list. The program scanned 290 ranked records, held 250 and filled 40 desk reviews. This is automated scan depth, not a requirement to complete 290 manual reviews.
- **Sensitivity.** At 20 per cohort, 5,000 ft² gave identical full-screen lists to 1,000 ft². At 25,000 ft², two multifamily picks changed in 2024 and one in 2025. No office picks changed. At 1,000 ft² and **50** slots per cohort the full screen replaced **72/100** in 2024 and **83/100** in 2025. Changes in membership depend on the budget.
- **Original project.** [shortlist-summary.csv](shortlist-summary.csv) preserves the earlier 2024 comparison. Its 32 replacements and 37 changed rank positions match this run’s scope-only top 20s. Its broader eligibility rules and pool sizes differ from this isolation of the scope effect.

## Work the queue

Open [review-queue.csv](review-queue.csv) in a spreadsheet or use **Save view** on the page. The worklist always uses the 1,000 ft² and 20-per-cohort settings. Scenario controls only change the comparison. Filter by year and cohort, then by route. Assign the reviewer and track status and disposition in a private copy. Keep any notes or crosswalks out of the public repo.

1. Start the program team on `desk`, in desk-rank order. This is a verification shortlist. Confirm meter boundaries, floor area, occupancy, unusual loads and program eligibility before outreach.
2. Give each hold to the team responsible for its first failed check. Review **all** codes on the row. Qualify a corrected record by rerunning the ranking, never by deleting flags manually. A legitimate campus or unusual load may merit a separate peer group.
3. Document a disposition such as verified, needs correction, separate cohort or unresolved. Never infer missing bills from an annual alert. The public queue has no contacts, property IDs, names, addresses or lookup keys. A raw rank is meaningful only within the same year, cohort and input snapshot. Analysts with authorized underlying data can reproduce that order using [audit.sql](audit.sql). Ranks and extreme values may still be recognizable in the public source.

| First route, in order | Codes | What to check |
|---|---|---|
| Scope | `PARENT_LINK`, `UNKNOWN_SCOPE`, `REFERENCED_PARENT`, `BUILDING_COUNT` | Confirm explicit standalone status, exactly one building, campus links and shared meters. |
| Area | `AREA_INVALID`, `AREA_SMALL` | Reconcile missing, nonpositive or subminimum calculated building area with use totals, plans and effective dates. |
| Coverage | `SHORT_YEAR`, `GAP`, `OVERLAP`, `NO_METERS` | Confirm selected energy meters and full January–December coverage. |
| Boundary | `METER_SCOPE`, `LONG_ENTRY` | Verify whole-property energy and investigate a meter entry longer than 65 days. |
| Range | `EUI_RANGE` | Outside 5–1,000 inclusive, check units, multipliers, denominator and exceptional loads. |
| Desk | `DESK_CHECK` | No automated hold. Perform human review before outreach. |

A suffix of `_UNKNOWN` means the meter alert was missing or unresolved. Only an explicit `Ok` passes. Missing, zero and negative EUI are counted before ranking in [cohorts.csv](cohorts.csv) and receive no queue position.

**Worked case.** The highest 2024 multifamily record passed the scope and meter checks. Calculated and self-reported area both read **1 ft²**. Normalized site EUI was **11,735,310 kBtu/ft² per year**. The first route is area, with both `AREA_SMALL` and `EUI_RANGE` preserved. Reconcile nonparking building areas and dates, verify meter assignments and units for that boundary, and recalculate before judging performance. The screening data do not establish a corrected area or identify the cause.

## Reproduce it

From the repository root, use Python 3.10+ with SQLite 3.25+ and the standard library. No keys or packages are needed.

```sh
python3 -B -m unittest discover -s assets/nyc-benchmarking -v
python3 -B assets/nyc-benchmarking/triage.py --check
python3 -B -m http.server 8000 --bind 127.0.0.1
```

Open [the local case study](http://127.0.0.1:8000/nyc-energy-benchmarking.html). Static results and links remain available if scripts are disabled. Serve over HTTP to enable filtering and CSV export. The browser reads the published CSVs locally and sends no data to another service.

The first command tests fixtures and the committed results offline. The second downloads both years and compares **all seven generated files byte for byte**. An upstream revision causes a mismatch. To inspect a new release without overwriting the reviewed files, use a private working directory outside git.

```sh
work=$(mktemp -d)
python3 -B assets/nyc-benchmarking/triage.py --cache "$work/private" --output "$work/results"
python3 -B assets/nyc-benchmarking/triage.py --cache "$work/private" --offline --output "$work/results" --check
```

By default the input stays in memory. The optional private cache contains source IDs. Never commit it. Running without `--output` or `--check` replaces the seven public results here. Reconcile any changes with the narrative, fallback tables and regression tests before publication.

## Audit trail and limitations

- **Source.** [NYC Department of Buildings, Local Law 84 disclosures](https://data.cityofnewyork.us/d/5zyy-y8am) via NYC Open Data, calendar years 2024 and 2025. Public use is described in [NYC Open Data Technical Standards Manual §2.3.2](https://opendata.cityofnewyork.us/wp-content/uploads/NYC_OpenData_TechnicalStandardsManual.pdf). City data are supplied as-is. This independent analysis is not endorsed by the City.
- **Integrity.** [source.py](source.py) selects 14 fields from Socrata, ordered by `:id`, keeping all property types. It checks source revision, annual counts before and after pagination, unique API keys, page lengths, schema and year. [source-manifest.json](source-manifest.json) records the revision timestamp and SHA-256 of the ordered projected rows, one compact sorted-key JSON object per line, missing fields represented as null. This fingerprint differs from a CSV byte hash.
- **Keys.** [year-audit.csv](year-audit.csv) reconciles 39,090 and 43,016 rows with no missing or duplicate property IDs. The SQL collapses identical analytic variants and quarantines conflicting keys across uses. Parent lists are expanded before cohort selection, including 55 multi-parent rows in 2024 and 90 in 2025.
- **Metric.** [triage.py](triage.py) ranks descending weather-normalized **site** EUI in kBtu/ft² per year, breaking ties by numeric property ID ascending within each calendar year and Portfolio Manager calculated primary type. Source EUI accounts for upstream energy and is never selected. The floor-area screen uses calculated building GFA excluding parking. Self-reported area supplies context only. The area thresholds are analyst choices, unrelated to legal eligibility. Applying [NYC’s general EUI reasonableness guidance](https://www.nyc.gov/site/buildings/codes/ll84-benchmarking-law.page) to the normalized metric is a screening assumption.
- **Output definitions.** [scenarios.csv](scenarios.csv) covers two years, two cohorts, three area minimums, four budgets and seven policies. `replaced` compares membership with the original top N. `changed_positions` includes reordering. `different_from_program` compares each rule’s refilled list with the full screen. `different_from_1000` holds the rule and budget constant while changing the area minimum. [routing.csv](routing.csv) partitions original picks by overlapping scope and area failures, then counts first routes through the last full-screen selection.
- **Interpretation.** Missing or nonpositive multifamily readings grew from 6,952 of 26,613 to 9,050 of 29,152. The second year repeats the decision on a changing population. No monthly summaries or bills were joined. The analysis cannot establish energy waste, savings, actual bill gaps, program acceptance or changes in efficiency over time. A high but genuine end use can require manual review, and the screen can miss reporting problems.
