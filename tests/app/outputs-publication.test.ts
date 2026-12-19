import { strict as assert } from "node:assert";
import { test } from "node:test";
import { Reader, YOURS_RUN, checkDoc, docCsvs, docHtml, type Doc } from "../../app/lib/outputs/doc.ts";
import { resultNotes, type Ctx } from "../../app/lib/outputs/generate.ts";
import { HELD_OUT_GROUP } from "../../app/lib/evidence.ts";
import { RESULT_LABELS } from "../../app/lib/resultLabels.ts";

const source = { site: "North, South & West", original: 1024, estimate: 1284.375, run: "abc1def2" };
const paths = { data: "area.json" };
const reader = new Reader({ data: source }, paths);
const doc: Doc = {
  kind: "report", title: ["Test <area>"], banner: null, sources: paths,
  edition: {
    area: [reader.n("data", "/site", "str")], policy: ["Current law"], period: ["Five years"],
    run: [reader.q("data", "/run")], economy: "Downturn", billAsOf: [],
    workspace: "https://glassbox.org/workspace/?state=PA&economy=downturn",
    url: "https://glassbox.org/outputs/?state=PA&economy=downturn&doc=report",
  },
  blocks: [{
    b: "table", name: "example", caption: ["Permitted homes"], head: ["Place", "Observed", "Estimate"],
    rows: [[[reader.n("data", "/site", "str")], [reader.n("data", "/original", "exact")], [reader.n("data", "/estimate")]]],
  }],
};

test("CSV keeps literal commas, removes thousands separators, and preserves an unrounded estimate with the run and sources", () => {
  const [file] = docCsvs(doc);
  assert.equal(file!.name, "example.csv");
  assert.match(file!.csv, /"North, South & West",1024,1284\.375,/);
  assert.match(file!.csv, /Current law,Downturn,Five years,abc1def2,/);
  assert.match(file!.csv, /Permitted homes,,area\.json#\/site; area\.json#\/original; area\.json#\/estimate/);
});

test("A standalone report keeps the selected scenario, accessible columns and repeatable assumption notice", () => {
  const html = docHtml({ ...doc, banner: ["Staff assumptions"] }, "");
  assert.match(html, /<h1>Test &lt;area&gt;<\/h1>/);
  assert.match(html, /<th scope="row"/);
  assert.match(html, /<th scope="col"/);
  assert.match(html, /href="https:\/\/glassbox.org\/outputs\/\?state=PA&amp;economy=downturn&amp;doc=report"/);
  assert.ok(html.includes(YOURS_RUN));
  assert.ok(!docHtml(doc, "").includes(YOURS_RUN));
  assert.deepEqual(checkDoc(doc, reader, { yours: false }), []);
  const bad = { ...doc, edition: { ...doc.edition!, run: ["unanchored 1234"] } };
  assert.match(checkDoc(bad, reader, { yours: false }).join(" "), /digit outside an anchor/);
});

test("District ADU warning quotes its calibration record and held-out comparisons before the result", () => {
  const ev = { calibration: {
    locked_adu: { actual_over_estimate: 0.694 },
    groups: [{ label: HELD_OUT_GROUP, cases: 8, compared_with_no_reform_range: 8, beat_no_reform_range: 2 }],
  } };
  const sources = { ev: "evidence.json" };
  const r = new Reader({ ev }, sources);
  const c = { v: { policy: "hb2186" }, district: true, b: { bills: {}, ev }, choice: { mechanism: "adu" }, r } as unknown as Ctx;
  const d: Doc = { kind: "memo", title: ["Memo"], banner: null, sources,
    blocks: [...resultNotes(c), { b: "p", segs: ["Result follows"] }] };
  const html = docHtml(d, "");
  assert.match(html, /Likely high:.*0\.69/);
  assert.match(html, /Track record:.*>8<.*>2</);
  assert.ok(html.indexOf("District ranges") > 0 && html.indexOf("District ranges") < html.indexOf("Result follows"));
  assert.deepEqual(checkDoc(d, r, { yours: false }), []);
});

test("A scenario-only reform carries its required caution without an ADU check", () => {
  const c = { v: { policy: "fees" }, choice: { mechanism: "fees" } } as unknown as Ctx;
  const html = docHtml({ ...doc, blocks: resultNotes(c) }, "");
  assert.ok(html.includes(RESULT_LABELS.fees));
  assert.ok(!html.includes("Likely high"));
});
