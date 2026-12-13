# Which PJM battery proposals need a closer look?

Open [the screening page](../../pjm-interconnection-queue.html) from a local checkout in a browser, or use the [decision chart](decision.svg). The page runs offline. It accepts proposed MW values separated by commas, recalculates review priorities in the tab and sends no inputs to a server.

## Decision

A planner with four illustrative requests of 10, 25, 50 and 100 MW would review **150 of 185 MW first** at the 50 MW split. Moving the split to 25 MW raises that workload to 175 MW. With the 2021–2022 three-year data, both groups have zero timely outcomes. Those data give no reason to favor either group, so review all 185 MW. This is a diligence rule. Verify the signed interconnection agreement, network upgrade schedule and construction progress before relying on any project in a base case. Hold unsupported capacity in a separate scenario.

The screen puts a group first only when its **upper proposed-MW share falls below the other group's confirmed share** in both the pooled sample and the equal-year comparison. If the comparisons disagree, the bounds overlap, or no years overlap, it recommends reviewing both groups. Where a group is consistently lower, the displayed workload sums only the user's proposed MW in that group. It never multiplies current pipeline MW by historical completion rates. Cutoffs are exploratory, not technical or regulatory thresholds.

One exception illustrates why the rule uses bounds. At the 25 MW split across 2000–2020, six entry years have both bands. The equal-year proposed-MW rate is 14.95% below 25 MW versus 7.69–16.67% at or above 25 MW. A status/date conflict can reverse the ranking. The screen shows **All** at that cutoff, even though the pooled rates favor smaller requests.

## Why matching changes the baseline

Across the 2000–2020 eligibility window, 32 of 462 standalone requests met the five-year deadline. They carried 311.58 of 20,790.823 proposed MW. Four ambiguous requests carried 38 MW. The resulting ranges are **6.93–7.79% by count** and **1.50–1.68% by proposed MW**. Below 50 MW, 32 of 321 were confirmed. Of the 141 larger requests, 139 entered in 2018–2020. Holding the years to that period reduces the smaller group's confirmed share from 9.97% to 4.35%.

| Entry years | Follow-up | Confirmed / eligible | Timely proposed MW / total | Count share | MW share |
|---|---:|---:|---:|---:|---:|
| 2018–2020 | 5 years | 7 / 300 | 48.78 / 19,217.79 | 2.33% | 0.25% |
| 2018–2020 | 3 years | 4 / 300 | 6.48 / 19,217.79 | 1.33% | 0.03% |
| 2021–2022 | 3 years | 0 / 325 | 0 / 35,966.56 | 0% | 0% |

Compare the last two rows at a common three-year horizon. The first two hold requests fixed while changing the horizon. No outcomes are ambiguous in these rows. There is no five-year result for 2021–2022 in the December 2025 snapshot.

![Matched five-year results and size sensitivity](decision.svg)

At 50 MW in 2018–2020 the raw comparison is 7/161 versus 0/139. Weighting each common entry year equally gives 4.48% versus 0% by count and 2.30% versus 0% by proposed MW. At 10 MW the larger group includes two timely requests. Zeroes at other cutoffs do not imply zero future success. Among those 139 larger requests, 101 were withdrawn, 32 active and six suspended in the snapshot. Only seven timely events support the matched five-year comparison. Changes in rules, geography, development stage and reporting lags can all matter. Neither matching nor reweighting identifies a causal effect of size.

## Yadkins diligence example

The [separate card](../../pjm-interconnection-queue.html#yadkins) illustrates a review decision as of December 12, 2026. The [PJM table](https://www.pjm.com/planning/m/cycle-service-request-status) lists Yadkin 115 kV under AE2-156 with [EP status](https://www.pjm.com/-/media/DotCom/committees-groups/subcommittees/ips/2025/20250626/20250626-item-05---construction-metrics.pdf#page=3) and an empty MW In Service field. The table is dynamic. The review date refers to the check, not an update date for that row.

The [FERC notice](https://www.govinfo.gov/content/pkg/FR-2026-03-09/html/2026-04541.htm) ties the request to ER26-1598-000 and accession 20260304-5056. The [filing, pages 1–2](https://storage.googleapis.com/ferc_filings/20260304-5056.pdf#page=1) documents an executed agreement superseding the earlier procurement agreement. [Page 24](https://storage.googleapis.com/ferc_filings/20260304-5056.pdf#page=24) identifies Yadkins and the proposed 100 MW maximum output. [Section 6.9 on page 15](https://storage.googleapis.com/ferc_filings/20260304-5056.pdf#page=15) sets the deadline for demonstrating full commercial operation. The [DEQ notice](https://townhall.virginia.gov/l/ViewNotice.cfm?gnid=3075) records intent only. Operating MW remains unknown until dated evidence confirms the project's identity, operational status and capacity. Check PJM, the operator or a matching operating unit in [EIA-860M](https://www.eia.gov/electricity/data/eia860m/).

**Separate denominator.** The frozen workbook already records AE2-156 on March 15, 2019. The card excludes that exact request before comparing it with the other 2018–2020 standalone batteries at or above 50 MW. That leaves 138 peers totaling 16,055.27 proposed MW, with zero confirmed or ambiguous five-year outcomes in that band. The original population analysis keeps its historical records unchanged. No 2026 evidence is used to rescore any request or add a row. The peer comparison is descriptive and gives no individual probability.

## Rebuild and verify

Python 3.11+ uses only the standard library. Run from the repository root. The workbook stays outside the repository. The CLI validates the SHA-256 before parsing the workbook. A different vintage requires explicit review of fields, reporting cutoff and chart claims.

~~~sh
work=$(mktemp -d)
export QUEUED_UP_XLSX="$work/queued.xlsx"
curl -fL 'https://eta-publications.lbl.gov/sites/default/files/2026-05/lbnl_ix_queue_data_file_thru2025.xlsx' -o "$QUEUED_UP_XLSX"
python3 -B assets/pjm-queue/analyze.py "$QUEUED_UP_XLSX" --out "$work/rebuilt"
python3 -B -m unittest discover -s assets/pjm-queue -v
~~~

The [checksum-matched mirror](https://raw.githubusercontent.com/Noah-Parsons/western-queue-reporting/main/data/LBNL_Ix_Queue_Data_File_thru2025.xlsx) is an alternate download for the same licensed workbook. Its SHA-256 is `794582d3281c6a305e9615fcfec3fae9dc85be2165216d33760b677e976a08b6`. Without `--out`, the script refreshes the six generated files beside the source. Without `QUEUED_UP_XLSX`, the full rebuild and Yadkins exclusion checks are skipped. The rebuild test runs the real CLI and requires byte-identical output for all six files. The other tests cover leap years, inclusive anniversaries, censoring, conflicts, weights, missing denominators, overlap, size boundaries, the previous site baseline and all annual sums.

Run the page tests with Node 22 and a temporary installation of jsdom. The static site has no runtime package dependency.

~~~sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --no-audit --no-fund jsdom@26.1.0
NODE_PATH="$deps/node_modules" node assets/pjm-queue/test_screen.cjs
~~~

To check the same entry over HTTP, run `python3 -m http.server 8736 --bind 127.0.0.1` at the repository root in a separate terminal. Append `http://127.0.0.1:8736/pjm-interconnection-queue.html` to the Node command. This also checks local HTTP links. The test checks that the separate card stays fixed across all 16 selections. It also exercises example arithmetic, exact boundaries, empty cells, invalid input and reset.

## Cohort rules and fields

- Use sheets **03. Complete Queue Data** and **04. Data Codebook** from [Queued Up 2026](https://emp.lbl.gov/publications/queued-2026-edition-characteristics). The unit is one queue request. The reader checks PJM identifiers for blanks and duplicates. It requires generation, Battery in both type_1 and type_clean, and no other technologies in type_2 or type_3. A request can differ from a physical plant.
- Among 7,666 PJM rows, 943 are standalone battery requests. The 28 with missing q_date were withdrawn and carried 6,249 proposed MW. They cannot be assigned to an entry year. All 915 dated requests have positive mw_1. The build stops if a dated request cannot be sized. All 525 battery hybrids lack a reported positive MW in the slot corresponding to Battery. Neither the partner generator's MW nor a project-level online date is a reliable battery outcome. Hybrids are counted separately and excluded from rates.
- Count only whole entry years with sufficient follow-up through December 31, 2025. The historical window opens in 2000, with the first dated standalone battery in 2008. At five years, 462 requests qualify and 453 from 2021–2025 are censored. At three years, 787 qualify and 128 from 2023–2025 are censored. Exclude all outcomes in incomplete years, even early completions. Censoring differs from missing entry dates and ambiguity within eligible groups.
- Use q_status = operational and an actual on_date between q_date and its third or fifth anniversary, inclusive. February 29 maps to February 28. Later operation misses that horizon. Active, suspended and withdrawn records without actual dates are outside the numerator. Proposed dates never establish completion.
- Treat missing or unknown status, invalid dates, actual dates outside entry through snapshot, operational records without dates, and conflicting non-operational records with actual dates as ambiguous. Here there is one missing operational date and three conflicts. Keep them in both denominators. The lower bound uses only timely confirmations and the upper adds all ambiguous requests, even a conflicting late date. These are conservative record-quality bounds, not statistical intervals.
- The pooled count share divides timely requests by eligible requests. The MW share sums their reported proposed mw_1 over all eligible proposed mw_1. The workbook may reflect revisions. Actual installed MW is unknown. Equal-year rates average each band's annual shares over only years populated on both sides of the split. A missing band has no rate. At 10 MW in 2021–2022 only 2021 supports both bands. The lower band is strictly below the cutoff, with equality in the upper band.

## Outputs

| File | Contents |
|---|---|
| [sensitivity.csv](sensitivity.csv) | Pooled and equal-year rates, common years, counts, MW and outcome breakdown for every selection |
| [annual.csv](annual.csv) | Complete entry years with requests, both bands and all sizes at each split and horizon |
| [coverage.csv](coverage.csv) | Complete and censored annual inventories including zero-entry years |
| [audit.json](audit.json) | Source, checksum, exclusions and ambiguity reasons |
| [screen-data.js](screen-data.js) | Static browser aggregates generated with the CSVs |
| [decision.svg](decision.svg) | Five-year decision chart generated by [decision_chart.py](decision_chart.py) |

Rates in CSV files are fractions. Empty rate fields mean no denominator. Pick one horizon and cutoff, then use either the two bands or the all-size row. Adding across cutoffs, horizons, overlapping periods or the all-size total double-counts requests. [The original size comparison](battery-size-comparison.csv) and [cross-technology figure](five-year-outcomes.svg) are retained from the earlier site as reference files.

## Attribution

Data from Lawrence Berkeley National Laboratory and GridTracker, *Queued Up Data File*, 2026 edition. Copyright © 2026 The Regents of the University of California through Lawrence Berkeley National Laboratory, subject to any required U.S. Department of Energy approvals, and GridTracker. Adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) by filtering PJM requests, classifying follow-up and outcomes, and computing aggregates and charts. Only code, documentation and aggregate outputs are included.
