# Reviewing the energy portfolio

Open the repository root `index.html` and use **Selected Projects**. The alternate entry is `portfolio.html#energy-case-studies`. Both pages link directly to the decision, evidence and code for each case. All routes are relative to the repository subdirectory. The interactive comparisons use native radio buttons and CSS. No site build or client-side data fetch is required.

## Repeat the checks

Run from the repository root with Python 3.10+ and Node 22. The npm packages are for tests only.

```sh
python3 assets/energy/verify.py
qa=$(mktemp -d)
npm install --prefix "$qa" --ignore-scripts --no-fund --no-audit jsdom@26.1.0 @testing-library/dom@10.4.2 @testing-library/user-event@14.6.15 axe-core@4.11.0 postcss@8.5.35 css-mediaquery@0.1.2
NODE_PATH="$qa/node_modules" node tests/portfolio/check.cjs
```

The checks load both entry documents and all three studies, resolve local files and fragments, exercise forward and reverse tabbing, switch the comparisons with arrow keys and run the exact two-file download instructions in clean temporary directories. The accessibility checks use axe in a simulated DOM. Media queries are selected at 320, 375, 430, 768, 900, 1024 and 1440 CSS pixels. These checks cannot measure browser geometry, color contrast or assistive technology behavior.

For browser review, follow the homepage skip link, enter each study from both directories, change both radio selections and expand the table. Repeat at 320 and 1440 pixels, with reduced motion and keyboard focus visible. Check the source links and downloads, return through Selected Projects and confirm the separate simulated example at [the original anchor](../../portfolio.html#pjm-peak-shaving).

## What each entry must establish

| Reader | Decision | Evidence to keep visible | Reproduction boundary |
| --- | --- | --- | --- |
| Demand response operator | When should reserved calls become available? | Show the earlier qualifying days alongside peak coverage. A ninth slot with the same thresholds would go to a non-peak day. | The log check scores the existing windows. The ZIP contains the full replay. |
| Building program analyst | Which picks need a scope or floor-area check? | Separate membership turnover from movement within a list. | The CSV supports list arithmetic. Testing individual exclusions requires city disclosures. |
| Grid planner | Which proposals need milestone checks? | Contrast request and proposed-MW shares, then match entry years. | Size totals support both denominators and bounds. The source workbook is needed to classify individual requests. |

## Shared structure

Keep each study usable without JavaScript. Start with a named user, decision, measured baseline and bounded action. Preserve `#case-study`, `#decision`, `#evidence`, `#method` and `#code`. Include a text equivalent for each graphic, named controls, a table with scoped headers, source attribution, a check a reader can run and a return link. Update the entries and expected results together when a verified analysis changes.

Before combining new work, verify all three source revisions, check the changed paths and reuse terms, reproduce the published totals, and review the files for identifiers or unaggregated inputs. Reconcile overlapping page edits individually. Recheck the synthetic example, résumé, professional samples and existing anchors against the latest main branch.
