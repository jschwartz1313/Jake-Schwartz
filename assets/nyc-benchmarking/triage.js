"use strict";

const base = "assets/nyc-benchmarking/";
const $ = id => document.getElementById(id);
const fmt = n => Number(n).toLocaleString("en-US");
const cohorts = ["Multifamily Housing", "Office"];
const screens = [
  ["naive", "Highest EUI"], ["scope", "Scope only"], ["area", "Area only"],
  ["both", "Scope + area"], ["coverage", "Add coverage"],
  ["meters", "Add meter checks"], ["program", "Full screen"]
];

for (const tiles of document.querySelectorAll(".tiles")) {
  for (let i = 0; i < 20; i++) {
    const tile = document.createElement("i");
    if (i >= 20 - Number(tiles.dataset.kept)) tile.className = "kept";
    tiles.append(tile);
  }
}

// These generated tables have a single line per record, including quoted next steps.
// Preserve each line for export without serializing CSV through the browser.
async function readTable(name) {
  const response = await fetch(base + name + ".csv");
  if (!response.ok) throw new Error(name + " unavailable");
  const [header, ...lines] = (await response.text()).trimEnd().split(/\r?\n/);
  const fields = header.split(",");
  const rows = lines.map(line => {
    const parts = line.split(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/);
    if (parts.length !== fields.length) throw new Error("Invalid " + name);
    const row = {line};
    fields.forEach((key, i) => { row[key] = parts[i].replace(/^"|"$/g, "").replace(/""/g, '"'); });
    return row;
  });
  return {header, rows};
}

function cell(tr, tag, value) {
  const node = document.createElement(tag);
  if (tag === "th") node.scope = "row";
  node.textContent = value;
  tr.append(node);
  return node;
}

function setupComparison([{rows: scenarios}, {rows: routes}]) {
  function update() {
    const year = $("year").value;
    const n = Number($("budget").value);
    const area = Number($("floor").value);
    const matches = r => r.year === year && +r.budget === n && +r.floor_ft2 === area;
    const rows = scenarios.filter(matches);
    const groups = routes.filter(matches);
    const sum = key => groups.reduce((s, row) => s + Number(row[key]), 0);
    const pair = rule => cohorts.map(c => rows.find(r => r.cohort === c && r.rule === rule));
    const program = pair("program");
    const total = key => Number(program[0][key]) + Number(program[1][key]);
    const fragment = document.createDocumentFragment();
    for (const [rule, label] of screens) {
      const tr = document.createElement("tr");
      cell(tr, "th", label);
      const values = pair(rule).map(r => +r.replaced);
      for (const v of values) {
        const bar = document.createElement("span");
        bar.className = "bar";
        const track = document.createElement("span");
        track.className = "track";
        track.setAttribute("aria-hidden", "true");
        const fill = document.createElement("i");
        fill.style.width = (100 * v / n) + "%";
        track.append(fill);
        bar.append(track, String(v));
        cell(tr, "td", "").append(bar);
      }
      cell(tr, "td", values[0] + values[1]);
      fragment.append(tr);
    }
    $("results").replaceChildren(fragment);
    $("headline").textContent = "In " + year + ", the full screen replaced " +
      total("replaced") + " of " + (2 * n) + " picks.";
    $("overlap").textContent = "Of " + (2 * n) + " original picks, " + sum("scope_only") +
      " failed scope alone, " + sum("area_only") + " failed area alone, " + sum("both") +
      " failed both and " + sum("neither") + " passed both. Adding area to the refilled scope list replaced " +
      sum("refill_vs_scope") + " of its picks.";
    $("depth").textContent = "To fill " + n + " slots each, the algorithm reached rank " +
      program[0].last_raw_rank + " in multifamily and " + program[1].last_raw_rank +
      " in office. That put " + (total("last_raw_rank") - 2 * n) + " records on hold.";
    const swaps = pair("scope").reduce((s, r) => s + Number(r.different_from_program), 0);
    $("scope-effect").textContent = "The full screen changed " + swaps + " of " + (2 * n) +
      " picks compared with the refilled scope-only list.";
    $("floor-effect").textContent = "At " + fmt(area) + " ft², " + fmt(program[0].eligible) +
      " multifamily and " + fmt(program[1].eligible) + " office records qualify." +
      (area === 1000 ? " This is the reference minimum." :
        " Compared with 1,000 ft², " + total("different_from_1000") +
        " of the " + (2 * n) + " final picks changed.");
  }
  update();
  $("controls").addEventListener("change", update);
  $("controls").addEventListener("reset", () => setTimeout(update, 0));
  $("load-note").hidden = true;
  $("controls").hidden = false;
}

function setupQueue({header, rows}) {
  const size = 5;
  let page = 0;
  let selected = [];
  function draw() {
    const start = page * size;
    const end = Math.min(start + size, selected.length);
    $("queue-status").textContent = selected.length ?
      "Showing " + (start + 1) + "–" + end + " of " + selected.length + " records. Save view includes every matching row." :
      "No records have this first check. Other flags can still appear alongside an earlier check.";
    $("prev").disabled = page === 0;
    $("next").disabled = end === selected.length;
    $("export").disabled = !selected.length;
    $("preview").replaceChildren();
    for (const row of selected.slice(start, end)) {
      const item = document.createElement("div");
      item.className = "item";
      const rank = document.createElement("strong");
      rank.textContent = "Raw #" + row.raw_rank + (row.desk_rank ? " · Desk #" + row.desk_rank : " · Hold");
      const codes = document.createElement("code");
      codes.textContent = row.codes.split("|").join(" · ");
      const todo = document.createElement("span");
      todo.textContent = row.next_check;
      item.append(rank, codes, todo);
      $("preview").append(item);
    }
  }
  function filter() {
    const route = $("qroute").value;
    selected = rows.filter(r => r.year === $("qyear").value && r.cohort === $("qcohort").value &&
      (route === "all" || (route === "hold" ? r.route !== "desk" : r.route === route)));
    page = 0;
    draw();
  }
  for (const id of ["qyear", "qcohort", "qroute"]) $(id).addEventListener("change", filter);
  $("prev").onclick = () => { page--; draw(); };
  $("next").onclick = () => { page++; draw(); };
  $("export").onclick = () => {
    const content = [header, ...selected.map(r => r.line)].join("\n") + "\n";
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([content], {type:"text/csv;charset=utf-8"}));
    link.download = ["ll84", $("qyear").value, $("qcohort").value.split(" ")[0], $("qroute").value].join("-") + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  filter();
  $("viewer").hidden = false;
}

// Retain the static case and direct CSV links if hosting blocks a data request.
Promise.all([readTable("scenarios"), readTable("routing")])
  .then(setupComparison).catch(() => { $("load-note").hidden = false; });
readTable("review-queue").then(setupQueue).catch(() => { $("viewer").hidden = true; });
