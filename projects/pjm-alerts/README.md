# How many PJM peak alerts are worth sending?

**Pilot the eight-call reserve if a false call costs about one quarter of a covered peak and unused slots cost nothing.** It caught 11 of 15 PJM peak hours, versus 10 for monthly and 8 for fixed. All three spent 24 alerts. The one-hour edge over monthly came from 2026, the summer that inspired this policy. Across 2024 and 2025 they tied at six. Evaluate prospectively before relying on the edge.

![Three budgets and three rules. Paced caught 8, 11 and 12 hours at caps of 4, 8 and 12.](results/allocation.svg)

## Try the decision

Download this branch or clone it into a fresh directory. Open **index.html** in the project directory for the offline interactive case study. GitHub's source viewer displays HTML as code. No server, login, packages or network needed after checkout.

```sh
git clone --depth 1 --single-branch --branch review/project-2-pjm-pacing https://github.com/jschwartz1313/Jake-Schwartz.git pjm-review
cd pjm-review/projects/pjm-alerts
python3 replay.py
python3 replay.py --false-cost 0.25 --unused-cost 0.50
python3 -B -m unittest -v
```

Python 3.10+ rebuilds the page, graphic, [27 seasonal scores](results/seasons.csv), [3,294 daily decisions](results/decisions.csv) and [180 cost comparisons](results/costs.csv). Custom costs change terminal scores only. Adjust the page inputs separately. The page narrative describes the frozen data release. Review it before changing inputs.

## Calendar sensitivity

[PJM Manual 19 §4.3](https://www.pjm.com/-/media/DotCom/documents/manuals/m19#page=20) selects non-holiday weekday peaks. The [2026 business calendar](https://www.pjm.com/-/media/DotCom/markets-ops/settlements/2026-business-calendar.pdf#page=1) distinguishes July 3 office observance from July 4 NERC off-peak treatment. Neither diagnostic claims to reconstruct PJM’s eligibility calendar.

The calculator and original CSVs retain the weekday customer policy. The [81 seasonal rows](results/calendar.csv) and case study compare it with two screens. Actual excludes July 4 in 2022–25 and Labor Day on September 5, 4, 2, 1 and 7 respectively in 2022–26. July 4, 2026 was already a Saturday. Observed also excludes July 3, 2026. Each screen removes dates before fitting percentiles, training simulations and the override threshold, then blocks those calls during replay. All 122 evaluation dates and five official labels remain per season. September 1, 2026 stays eligible. All results are retrospective.

| Policy | Four calls | Eight calls | Twelve calls |
|---|---|---|---|
| Weekday | 7 / 4 / 8 | 8 / 10 / 11 | 10 / 12 / 12 |
| Actual | 7 / 4 / 7 | 8 / 9 / 11 | 12 / 12 / 12 |
| Observed | 7 / 4 / 8 | 8 / 9 / 11 | 12 / 12 / 12 |

Cells show fixed / monthly / paced hours caught out of 15. Pacing at eight still catches September 1 on both screens. At four it ties fixed under actual. At twelve both screens give fixed 24 false and 0 unused, monthly 22 and 2, paced 23 and 1. Fixed wins when idle costs more than false, monthly wins when false costs more, and all tie at equal costs.

## Customer choice under the original weekday policy

One correct three-hour call earns one unit. Subtract the cost of each false window and the penalty for each unused slot. A penalty only makes sense for a real underuse obligation. A sunk enrollment fee is different. The cost grid scores existing policies without refitting. It omits load reduction, tariffs, execution costs on hits and site-specific response. These are scenario units, not dollars.

- With free unused slots, twelve monthly calls beat eight paced below a false cost of 1/9. One additional hit costs nine additional false calls over three summers. Eight paced beat four paced below 1/3. Above 1/3 choose four paced among the tested options. At 2 even that rule ties a zero-value opt-out. Boundaries are ties.
- At twelve, monthly and paced each caught twelve. Monthly used 34 slots and paced used 35. Prefer monthly when a false call costs more than an idle slot, paced in the reverse case, unless idle penalties exceed two plus triple the false cost. Then fixed wins by using all 36 slots. Fixed also offers the simplest operating rule, but trails pacing across the four and eight cap totals.
- Monthly beat pacing 3–2 in 2024 at eight. Pacing skipped July 16 and called the wrong hours August 28. At four that year fixed beat pacing 3–2. Check annual scores before generalizing.

## Replay specification

Each test summer from 2024 through 2026 uses only 2022 through the prior summer to fit thresholds. The design is retrospective throughout. No untouched validation season remains. Each June 1 resets the cap. All rules replay 122 dates through September 30 in order. Weekends are excluded, weekday holidays retained. No ranking after the season.

At noon Eastern take the largest forecast for hours ending 13–24. Ties favor the earlier hour. Center three consecutive hours on that hour, clipping the window to noon–midnight. A noon start assumes immediate response. Each date receives at most one alert per rule. A date hit needs an alert on an official peak day. A window hit also needs the official hour inside the inclusive HE range. A wrong window counts as a miss and a false call. Decision log fields left and reserve mean remaining after action and protected target respectively.

Fixed uses a pooled weekday forecast percentile. Monthly uses the same percentile across four month-specific distributions. For each budget and baseline independently try integer percentiles 60–99 with linear interpolation, maximizing total training date hits, then window hits, then minimizing false dates, then preferring the higher percentile.

Paced inherits fixed thresholds unchanged. Through July protect 1, 2 or 3 slots for caps of 4, 8 or 12. In August protect 1, 1 or 2. September releases all. At or below that reserve, a qualifying forecast also needs to meet the 99th percentile of prior summers' pooled weekdays. No override can exceed the cap. This heuristic can spend everything early, as it did by July 29 in 2025. Both pacing gates are design choices, not optimized parameters.

## Inputs and limits

- Source · U.S. Energy Information Administration, December 3, 2026. [Public domain reuse](https://www.eia.gov/about/copyrights_reuse.php) and [EIA-930 hourly data](https://www.eia.gov/opendata/browser/electricity/rto/region-data). Respondent PJM, type DF, hourly value, each June 1 05 UTC through October 1 04 UTC inclusive, 2022–26. The original export contained 14,640 hourly observations. One-hour MWh equals interval-average MW numerically. [Release notes](https://www.eia.gov/electricity/930-content/about.html) place typical availability at 11 a.m. Eastern on the operating day. This is a **same-day noon simulation**. First-publication timestamps and revision vintages were unavailable. Delays could make individual calls infeasible.
- PJM unrestricted RTO peak date and hour facts from the official summer reports for [2022](https://www.pjm.com/-/media/DotCom/planning/res-adeq/load-forecast/summer-2022-peaks-and-5cps.pdf), [2023](https://www.pjm.com/-/media/DotCom/planning/res-adeq/load-forecast/summer-2023-peaks-and-5cps.pdf), [2024](https://www.pjm.com/-/media/DotCom/planning/res-adeq/load-forecast/summer-2024-peaks-and-5cps.pdf), [2025](https://www.pjm.com/-/media/DotCom/planning/res-adeq/load-forecast/summer-2025-peaks-and-5cps.pdf) and [2026](https://www.pjm.com/-/media/DotCom/planning/res-adeq/load-forecast/summer-2026-peaks-and-5cps.pdf). Only factual labels are used. No PJM report or Data Miner feed is redistributed.
- [Daily regional aggregates](data/daily.csv) are sufficient to reproduce every decision. The official hour is blank outside the five peaks each year. The optional prepare.py records the aggregation from the original balance-format CSV and date labels, which are excluded. To reconstruct independently, use eia930_pjm_forecasts.csv with Balancing Authority, UTC Time at End of Hour (MM/DD/YYYY h:mm:ss AM/PM), Demand Forecast (MW), and pjm_5cp.csv with operating_date (ISO), hour_ending_ept. Run python3 prepare.py INPUT_DIRECTORY from this directory with IANA time zones installed. Later EIA revisions may differ.

## Verification

The seven Python tests check calendar exclusions and cost rankings, the reserve and override, budget conservation, weekend exclusion, clipped windows and wrong-hour scoring, future-data perturbation, cost ties, historical regression and a subprocess rebuild against the checked-in files. All 244 original 2026 eight-cap baseline rows matched on dates, rule, forecast MW and HE, threshold, call start and spending.

Optional calculator test with Node 22 and jsdom 26 in an isolated directory, from here

```sh
qa=$(mktemp -d)
npm install --prefix "$qa" --ignore-scripts --no-audit --no-fund jsdom@26
NODE_PATH="$qa/node_modules" node test_page.cjs
```

The DOM test exercises the actual HTML controls across 60 scenarios against Python's scores, invalid input and relative links. The SVG was rasterized and visually checked. Headless Chrome exited before rendering, so desktop and phone layout were not visually verified. No live deployment or customer dispatch was tested.
