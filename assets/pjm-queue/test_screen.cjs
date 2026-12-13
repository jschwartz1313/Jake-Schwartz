// Run against the actual site entry, scripts and asset paths. See README.md.
const { JSDOM, VirtualConsole } = require("jsdom");
const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { existsSync } = require("node:fs");

async function check() {
  const entry = resolve(__dirname, "../../pjm-interconnection-queue.html");
  const errors = [];
  const virtualConsole = new VirtualConsole();
  virtualConsole.on("jsdomError", err => errors.push(err.message));
  if (process.argv[2]) {
    const target = new URL(process.argv[2]);
    assert.ok(target.protocol === "http:" && target.hostname === "127.0.0.1" &&
              target.pathname === "/pjm-interconnection-queue.html", "Use a trusted local test server");
  }
  const options = { runScripts: "dangerously", resources: "usable", virtualConsole };
  const dom = process.argv[2] ? await JSDOM.fromURL(process.argv[2], options)
                              : await JSDOM.fromFile(entry, options);
  const { window } = dom;
  const document = window.document;
  try {
    if (document.readyState !== "complete") {
      await new Promise(resolve => window.addEventListener("load", resolve, { once: true }));
    }
    const el = id => document.getElementById(id);
    const content = id => el(id).textContent;
    const fire = (id, event) => el(id).dispatchEvent(new window.Event(event, {bubbles: true}));
    const edit = input => { el("pipeline").value = input; fire("pipeline", "input"); };
    assert.deepEqual(errors, []);
    assert.equal(el("tool").hidden, false);
    assert.equal(el("fallback").hidden, true);
    const card = el("yadkins");
    assert.equal(document.querySelectorAll("#yadkins").length, 1);
    assert.ok(!el("screen").contains(card));
    assert.deepEqual([...card.querySelectorAll("dd")].map(node => node.textContent),
                     ["100 MW", "Unknown", "March 31, 2031"]);
    assert.match(card.textContent, /138 other requests/);
    const originalCard = card.outerHTML;
    assert.equal(content("decision").includes("150 of 185 MW"), true);
    assert.deepEqual([...document.querySelectorAll(".sweep td")].map(e => e.textContent),
                     ["185", "175", "150", "100"]);
    for (const link of document.querySelectorAll("a[href], [src]")) {
      const relative = link.getAttribute("href") || link.getAttribute("src");
      if (/^https:|^#/.test(relative)) continue;
      const name = relative.split("#")[0];
      assert.ok(existsSync(resolve(__dirname, "../..", name)), name);
      if (process.argv[2]) {
        const res = await fetch(new URL(name, process.argv[2]), {method: "HEAD"});
        assert.equal(res.status, 200, name);
      }
    }
    const expected = {
      "2018-2020/5": ["7 / 300 requests", "48.78 / 19,217.79 MW", 453],
      "2018-2020/3": ["4 / 300 requests", "6.48 / 19,217.79 MW", 128],
      "2021-2022/3": ["0 / 325 requests", "0 / 35,966.56 MW", 128],
      "2000-2020/5": ["32 / 462 requests", "311.58 / 20,790.823 MW", 453]
    };
    let combinations = 0;
    for (const [period, [requests, mw, censored]] of Object.entries(expected)) {
      el("period").value = period;
      fire("period", "change");
      for (const cut of [10, 25, 50, 100]) {
        document.querySelector('input[value="' + cut + '"]').click();
        assert.ok(content("bars").includes(requests));
        assert.ok(content("bars").includes(mw));
        assert.ok(content("bars").includes(cut + " MW and above"));
        assert.ok(content("censor").includes(censored + " requests"));
        assert.doesNotMatch(el("tool").textContent, /NaN|undefined|Infinity/);
        assert.equal(document.querySelectorAll(".metric").length, 6);
        assert.equal(card.outerHTML, originalCard, "Model controls should not change the case study");
        if (period === "2000-2020/5") {
          assert.match(content("bars"), /6\.93%–7\.79%/);
          assert.match(content("bars"), /1\.50%–1\.68%/);
          assert.match(content("chart-note"), /4 ambiguous requests \(38 MW\)/);
        } else {
          assert.equal(el("bound-key").hidden, true);
        }
        if (period === "2021-2022/3") {
          assert.match(content("decision"), /Review all 4 proposals/);
          if (cut === 10) {
            assert.match(content("equal"), /\(2021\)/);
            assert.match(content("annual"), /No entries/);
          }
          assert.equal(document.querySelector(".sweep .chosen").textContent, "All");
        } else if (period === "2000-2020/5" && cut === 25) {
          assert.match(content("decision"), /equal-year MW ranges overlap/);
          assert.match(content("equal"), /7\.69%–16\.67%/);
          assert.match(content("equal"), /14\.95%/);
          assert.equal(document.querySelector(".sweep .chosen").textContent, "All");
        } else {
          assert.equal(document.querySelector(".sweep .chosen").textContent,
                       {10:"185",25:"175",50:"150",100:"100"}[cut]);
        }
        combinations++;
      }
    }
    assert.equal(combinations, 16);
    el("reset").click();
    assert.match(content("equal"), /4\.48% by count and 2\.30%/);
    assert.match(content("bars"), /0 \/ 139 requests/);
    for (const invalid of ["", "-1", "0", "NaN", "1e100", "10,,30", "0.0001", "<b>55</b>"]) {
      edit(invalid);
      assert.equal(el("pipeline").getAttribute("aria-invalid"), "true");
      assert.equal(document.querySelector(".exposure"), null);
    }
    edit("49.999, 50, 50.001");
    assert.match(content("decision"), /100\.001 of 150 MW/);
    edit("0.1, .2");
    assert.match(content("decision"), /0 of 0\.3 MW/);
    el("reset").click();
    assert.match(content("decision"), /150 of 185 MW/);
    assert.deepEqual(errors, []);
    console.log("Passed all 16 period/size combinations, links, bounds, empty group, input and reset.");
  } finally {
    window.close();
  }
}

check().catch(error => { console.error(error); process.exitCode = 1; });
