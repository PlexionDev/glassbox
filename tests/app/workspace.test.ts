// Workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3, Phase C): view URL, history and forecast series read as
// stored from app/public/bundles/pa (history.json, workspace.json); missing figures null; on-screen text rules.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { forecastFor, historyFor, parseView, triple, viewQuery, yearTotal, type HistoryFile, type WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const h = JSON.parse(readFileSync(join(PA, "history.json"), "utf8")) as HistoryFile;
const w = JSON.parse(readFileSync(join(PA, "workspace.json"), "utf8")) as WorkspaceFile;
const a = parseAnswers(JSON.parse(readFileSync(join(PA, "answers.json"), "utf8")));

test("the view round-trips through the address", () => {
  const v = parseView("?state=PA&geo=house:101&policy=sb1346&economy=downturn&from=2010", 2031);
  assert.deepEqual(v, { state: "PA", geo: { kind: "house", id: "101" }, policy: "sb1346", economy: "downturn", from: 2010, to: 2031 });
  assert.deepEqual(parseView(viewQuery(v, 2031), 2031), v);
  assert.equal(parseView("?geo=nonsense&policy=x", 2031).geo.kind, "state");
});

test("history: 1990 to the latest year by type; the state is the sum of its counties; districts carry their unplaced counts", () => {
  assert.equal(h.years[0], 1990);
  assert.deepEqual(Object.keys(h.types), ["1", "2-4", "5+"]);
  assert.equal(Object.keys(h.counties).length, 67);
  assert.equal(Object.keys(h.districts.house).length, 203);
  assert.equal(Object.keys(h.districts.senate).length, 50);
  const s = historyFor(h, { kind: "state", id: null })!;
  for (let i = 0; i < h.years.length; i++)
    for (const t of Object.keys(h.types)) assert.equal(s.byType[t]![i], Object.values(h.counties).reduce((x, c) => x + (c[t]![i] ?? 0), 0));
  const d = historyFor(h, { kind: "house", id: "101" })!;
  assert.ok(d.unplaced && d.unplaced.length === h.years.length);
  assert.ok(yearTotal(s, h.years.indexOf(2024))! > 0);
});

test("forecast: state figures equal the PA answer bundle; county and district rules; missing figures are null", () => {
  const st = forecastFor(w, { kind: "state", id: null }, "hb2186", "typical")!;
  const c = a.choices.find((x) => x.id === "hb2186")!;
  assert.deepEqual(triple(st.addedFive), [c.conditions.typical!.five_year.p10, c.conditions.typical!.five_year.p50, c.conditions.typical!.five_year.p90]);
  assert.deepEqual(triple(st.currentFive), [a.context.baseline_five_year.p10, a.context.baseline_five_year.p50, a.context.baseline_five_year.p90]);
  assert.equal(st.addedByYear!.q.length, 5);
  const down = forecastFor(w, { kind: "state", id: null }, "hb2186", "downturn")!;
  assert.equal(down.currentByYear, null);
  assert.deepEqual(triple(down.addedFive), [c.conditions.downturn!.five_year.p10, c.conditions.downturn!.five_year.p50, c.conditions.downturn!.five_year.p90]);
  const county = forecastFor(w, { kind: "county", id: "42003" }, "hb2185", "typical")!;
  assert.equal(county.currentByYear!.q.length, 5);
  assert.equal(county.withPolicyFive, null);
  assert.equal(forecastFor(w, { kind: "county", id: "42003" }, "hb2185", "downturn")!.addedFive, null);
  const hb2185 = a.choices.find((x) => x.id === "hb2185")!;
  const top = hb2185.top_counties.find((t) => t.name === "Allegheny County")!;
  assert.deepEqual(triple(county.addedFive), [top.five_year.p10, top.five_year.p50, top.five_year.p90]);
  const dist = forecastFor(w, { kind: "house", id: "101" }, "sb1346", "typical")!;
  assert.equal(dist.currentByYear, null);
  assert.ok(triple(dist.currentFive));
  const philly = Object.keys(w.districts.senate).find((d) => w.districts.senate[d]!.policy.sb1346?.reached === false)!;
  assert.equal(forecastFor(w, { kind: "senate", id: philly }, "sb1346", "typical")!.reached, false);
});

test("workspace source: no en or em dashes, no banned words, no parcel layer, builder view hidden", () => {
  const dir = join(ROOT, "app", "src", "components", "workspace");
  const files = [...readdirSync(dir).map((f) => join(dir, f)), join(ROOT, "app", "lib", "workspace.ts"), join(ROOT, "app", "workspace", "index.html")];
  for (const f of files) {
    const s = readFileSync(f, "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /\b(predict\w*|engine\w*|algorithm\w*|smart\w*|proprietary|guarantee\w*|magic\w*|black[- ]box)\b/i, f);
    assert.doesNotMatch(s, /parcels?\b|builder view/i, f);
  }
});
