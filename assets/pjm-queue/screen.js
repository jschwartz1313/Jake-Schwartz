/* The data file contains aggregates only. Inputs never leave this page. */
(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const number = n => n.toLocaleString("en-US", { maximumFractionDigits: 3 });
  const percent = n => (100 * n).toFixed(2) + "%";
  const range = (lo, hi) => lo == null ? "—" : percent(lo) + (lo === hi ? "" : "–" + percent(hi));
  const label = (band, split) => ({
    below: "Below " + split + " MW",
    at_or_above: split + " MW and above",
    all: "All sizes"
  })[band];

  function add(parent, tag, content, className) {
    const node = document.createElement(tag);
    if (content !== undefined) node.textContent = content;
    if (className) node.className = className;
    parent.append(node);
    return node;
  }

  function drawBars(rows, split, horizon) {
    const total = rows.all;
    const chart = byId("bars");
    chart.replaceChildren();
    const groups = [total, rows.below, rows.at_or_above];
    const maximum = Math.max(...groups.flatMap(r => [r.request_upper, r.mw_upper]));
    const scale = Math.max(1, Math.ceil(maximum * 100)) / 100;
    byId("chart-title").textContent = "Commercial operation within " + horizon + " years";
    byId("bound-key").hidden = !total.ambiguous;
    for (const group of groups) {
      const block = add(chart, "div", undefined, "group");
      add(block, "strong", label(group.band, split));
      for (const metric of ["request", "mw"]) {
        const isMW = metric === "mw";
        const lo = group[metric + "_confirmed"], hi = group[metric + "_upper"];
        const line = add(block, "div", undefined, "metric " + metric);
        const track = add(line, "span", undefined, "track");
        track.setAttribute("aria-hidden", "true");
        add(track, "span", undefined, "solid").style.width = (100 * lo / scale) + "%";
        add(track, "span", undefined, "uncertain").style.width = (100 * (hi - lo) / scale) + "%";
        add(line, "b", range(lo, hi));
        add(line, "span", isMW
          ? number(group.timely_mw) + " / " + number(group.proposed_mw) + " MW"
          : group.timely + " / " + group.requests + " requests", "fraction");
      }
    }
    byId("chart-note").textContent = "All bars run from 0% to " + Math.round(scale * 100) +
      "%. Fractions show confirmed outcomes over eligible totals. " +
      (total.ambiguous ? "Ranges add all " + total.ambiguous + " ambiguous requests (" +
        number(total.ambiguous_mw) + " MW) at the upper end." : "No ambiguous outcomes in this selection.");
  }

  function showYears(rows, split, horizon, period) {
    const years = rows.all.common_years.split(" ").filter(Boolean);
    const equal = r => range(r.equal_year_request_confirmed, r.equal_year_request_upper) +
      " by count and " + range(r.equal_year_mw_confirmed, r.equal_year_mw_upper) + " by proposed MW";
    byId("equal").textContent = years.length
      ? "Giving equal weight to the years with both sizes (" + years.join(", ") +
        "), the group below " + split + " MW reached " + equal(rows.below) +
        ". The larger group reached " + equal(rows.at_or_above) + "."
      : "No entry year had both sizes. An equal-year comparison is unavailable.";
    const censored = batteryData.coverage.filter(r => r.horizon === horizon && r.coverage === "censored");
    const n = censored.reduce((sum, r) => sum + r.requests, 0);
    byId("censor").textContent = "At December 31, 2025, the " + horizon + "-year screen excludes " + n +
      " requests from " + censored[0].entry_year + "–2025 with incomplete follow-up. " +
      "A further 28 lacked entry dates. The chart pools the selected cohorts.";
    const [first, last] = period.split("-").map(Number);
    const body = byId("annual");
    body.replaceChildren();
    for (const r of batteryData.annual) {
      if (r.cutoff_mw !== split || r.horizon !== horizon || r.entry_year < first || r.entry_year > last) continue;
      const tr = add(body, "tr");
      add(tr, "th", r.entry_year).scope = "row";
      add(tr, "td", label(r.band, split));
      add(tr, "td", r.requests ? r.timely + " / " + r.requests : "No entries");
      add(tr, "td", r.requests ? number(r.timely_mw) + " / " + number(r.proposed_mw) : "—");
      add(tr, "td", r.requests ? r.ambiguous + " · " + number(r.ambiguous_mw) : "—");
    }
  }

  // Only separate priorities when both weighting schemes for years agree,
  // even with every ambiguous outcome assigned in the opposite direction.
  function weaker(a, b) {
    return a.equal_year_mw_upper != null && b.equal_year_mw_confirmed != null &&
      a.mw_upper < b.mw_confirmed && a.equal_year_mw_upper < b.equal_year_mw_confirmed;
  }

  function firstReview(sizes, rows, split) {
    const priority = [rows.below, rows.at_or_above].find((r, i) =>
      weaker(r, i === 0 ? rows.at_or_above : rows.below));
    const focus = !priority ? sizes : sizes.filter(mw => (mw < split) === (priority.band === "below"));
    return {priority, focus};
  }

  function comparison(period, horizon, split) {
    return Object.fromEntries(batteryData.summary
      .filter(r => r.period === period && r.horizon === horizon && r.cutoff_mw === split)
      .map(r => [r.band, r]));
  }

  function decide(rows, split, horizon, period) {
    const target = byId("decision");
    target.replaceChildren();
    const input = byId("pipeline");
    const items = input.value.split(",").map(s => s.trim());
    const invalid = items.some(s => !/^(?:\d+(?:\.\d{1,3})?|\.\d{1,3})$/.test(s) ||
      Number(s) <= 0 || !Number.isSafeInteger(Math.round(Number(s) * 1000) * items.length));
    input.setAttribute("aria-invalid", String(invalid));
    if (invalid) {
      add(target, "p", "Enter positive MW values with up to three decimal places, separated by commas. Omit units and thousands separators.", "error");
      return;
    }
    const sizes = items.map(Number);
    const sum = values => values.reduce((a, b) => a + Math.round(b * 1000), 0) / 1000;
    const {priority, focus} = firstReview(sizes, rows, split);
    add(target, "p", number(sum(focus)) + " of " + number(sum(sizes)) + " MW", "exposure");
    if (!priority) {
      const why = rows.all.ambiguous
        ? "Ambiguous records make the equal-year MW ranges overlap. Neither size group has a clear priority."
        : "Both groups have the same confirmed MW share. Size alone gives no review priority.";
      add(target, "p", "Review all " + sizes.length + " proposals. " + why);
    } else if (focus.length) {
      add(target, "p", "Check " + focus.length + " of " + sizes.length + " proposals first. " +
        label(priority.band, split) + " had the lower " + horizon + "-year MW share under both pooled and equal-year comparisons, even allowing for ambiguous dates.");
    } else {
      add(target, "p", "No proposals fall in the first-review group (" + label(priority.band, split).toLowerCase() +
        "). Check milestones on all remaining proposals.");
    }
    const table = add(target, "table", undefined, "sweep");
    add(table, "caption", "MW to check first by cutoff · All = no priority");
    const headers = add(add(table, "thead"), "tr");
    const values = add(add(table, "tbody"), "tr");
    for (const radio of document.querySelectorAll('input[name="cutoff"]')) {
      const cut = Number(radio.value);
      const other = firstReview(sizes, comparison(period, horizon, cut), cut);
      add(headers, "th", cut + " MW").scope = "col";
      const cell = add(values, "td", other.priority ? number(sum(other.focus)) : "All");
      if (cut === split) cell.className = "chosen";
    }
    add(target, "p", "Review order only. Verify each project's schedule before counting its MW.", "note");
  }

  function render() {
    const [period, years] = byId("period").value.split("/");
    const horizon = Number(years);
    const split = Number(document.querySelector('input[name="cutoff"]:checked').value);
    const rows = comparison(period, horizon, split);
    drawBars(rows, split, horizon);
    showYears(rows, split, horizon, period);
    decide(rows, split, horizon, period);
  }

  byId("tool").addEventListener("change", render);
  byId("pipeline").addEventListener("input", render);
  byId("reset").addEventListener("click", () => {
    byId("period").selectedIndex = 0;
    document.querySelector('input[name="cutoff"][value="50"]').checked = true;
    byId("pipeline").value = byId("pipeline").defaultValue;
    render();
  });
  render();
  byId("tool").hidden = false;
  byId("fallback").hidden = true;
})();
