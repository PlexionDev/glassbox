// Workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3, Phase C): view URL, history and forecast series read as
// stored from app/public/bundles/pa (history.json, workspace.json); missing figures null; on-screen text rules.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { forecastFor, historyFor, parseView, triple, viewQuery, yearTotal, type HistoryFile, type WorkspaceFile } from "../../app/lib/workspace.ts";
import { createHash } from "node:crypto";
import { yearlyText, type YearlyBlockFile } from "../../app/scripts/build-workspace.ts";
import { funnelFor, judgmentFor, judgmentScope, stages, type NextFunnelFile } from "../../app/lib/funnel.ts";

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
  assert.equal(st.withPolicyByYear!.q.length, 5);
  // D-318: the state has yearly paths under every economy
  const down = forecastFor(w, { kind: "state", id: null }, "hb2186", "downturn")!;
  assert.equal(down.currentByYear!.q.length, 5);
  assert.equal(down.withPolicyByYear!.q.length, 5);
  assert.deepEqual(triple(down.addedFive), [c.conditions.downturn!.five_year.p10, c.conditions.downturn!.five_year.p50, c.conditions.downturn!.five_year.p90]);
  // counties: yearly under the typical economy; under a downturn the five-year box only (and nothing for the bill)
  const county = forecastFor(w, { kind: "county", id: "42003" }, "hb2185", "typical")!;
  assert.equal(county.currentByYear!.q.length, 5);
  assert.equal(county.withPolicyByYear!.q.length, 5);
  assert.ok(triple(county.withPolicyFive));
  const cDown = forecastFor(w, { kind: "county", id: "42003" }, "hb2185", "downturn")!;
  assert.equal(cDown.addedFive, null);
  assert.equal(cDown.currentByYear, null);
  assert.equal(cDown.withPolicyByYear, null);
  const hb2185 = a.choices.find((x) => x.id === "hb2185")!;
  const top = hb2185.top_counties.find((t) => t.name === "Allegheny County")!;
  assert.deepEqual(triple(county.addedFive), [top.five_year.p10, top.five_year.p50, top.five_year.p90]);
  // districts: yearly under the typical economy too
  const dist = forecastFor(w, { kind: "house", id: "101" }, "sb1346", "typical")!;
  assert.equal(dist.currentByYear!.q.length, 5);
  assert.equal(dist.withPolicyByYear!.q.length, 5);
  assert.ok(triple(dist.currentFive));
  assert.equal(forecastFor(w, { kind: "house", id: "101" }, "sb1346", "expansion")!.currentByYear, null);
  const philly = Object.keys(w.districts.senate).find((d) => w.districts.senate[d]!.policy.sb1346?.reached === false)!;
  assert.equal(forecastFor(w, { kind: "senate", id: philly }, "sb1346", "typical")!.reached, false);
});

test("D-318: every by-year figure is a yearly field of the runs; the bill line has its own range, never stacked medians", () => {
  const ptrs: string[] = [];
  const walk = (x: unknown, path: string): void => {
    if (x && typeof x === "object" && "ptr" in x && "q" in x) { const c = x as { ptr: string; q: unknown[] }; if (Array.isArray(c.q[0])) ptrs.push(`${path} ${c.ptr}`); return; }
    if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) if (k !== "runs") walk(v, `${path}/${k}`);
  };
  walk(w, "");
  assert.ok(ptrs.length > 2000, `${ptrs.length} by-year series`);
  for (const p of ptrs) assert.match(p, / \/yearly_outputs\//, p);
  for (const p of ptrs.filter((x) => x.includes("with_policy_by_year"))) assert.match(p, /with_reform_by_year$/, p);
  // the bill line's median is its own: in some year it differs from the current median plus the added median
  const s = forecastFor(w, { kind: "state", id: null }, "hb2186", "typical")!;
  const cur = s.currentByYear!.q as number[][], add = s.addedByYear!.q as number[][], pol = s.withPolicyByYear!.q as number[][];
  assert.ok(pol.some((q, i) => q[1] !== cur[i]![1]! + add[i]![1]!), "the line is not the stacked medians");
  // each run record is the committed bundle's; its yearly block is committed in the repository, anchored by SHA-256
  for (const [k, r] of Object.entries(w.runs)) {
    assert.equal(r.sha256, a.runs[k]!.run_json_sha256, k);
    assert.equal(r.path, `app-runs/pa-${k}/run_42.json`, k);
    const buf = readFileSync(join(ROOT, r.yearly!.path));
    assert.equal(createHash("sha256").update(buf).digest("hex"), r.yearly!.sha256, `${k}: yearly block as recorded`);
    const y = JSON.parse(buf.toString("utf8")) as YearlyBlockFile;
    assert.equal(y.run_id, a.runs[k]!.run_id);
    assert.equal(y.published_run_sha256, a.runs[k]!.run_json_sha256);
    assert.equal(createHash("sha256").update(yearlyText(y.yearly_outputs)).digest("hex"), y.yearly_text_sha256, `${k}: block prints back to its recorded text`);
    assert.equal((y.yearly_outputs as { checks: { pass: boolean } }).checks.pass, true);
  }
});

test("workspace extract equals what the builder writes from the published run files and the committed yearly blocks (when GLASSBOX_FREEZE3_OUTPUTS is set)", { skip: process.env.GLASSBOX_FREEZE3_OUTPUTS ? false : "run files not pointed to (GLASSBOX_FREEZE3_OUTPUTS)" }, async () => {
  const { buildWorkspace } = await import("../../app/scripts/build-workspace.ts");
  assert.deepEqual(buildWorkspace(process.env.GLASSBOX_FREEZE3_OUTPUTS!), w);
});

test("next-version funnel: copied from the Part A output; null steps stay null; districts and current law say why", async () => {
  const { buildNextFunnel, NEXT_FUNNEL_LABEL } = await import("../../app/scripts/build-next-funnel.ts");
  const f = JSON.parse(readFileSync(join(PA, "next_funnel.json"), "utf8")) as NextFunnelFile;
  assert.deepEqual(buildNextFunnel(), f, "the committed extract equals a rebuild from validation/parta/next_version/funnel_pa.json");
  assert.equal(f.label, "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)");
  assert.equal(f.label, NEXT_FUNNEL_LABEL);
  for (const id of ["hb2186", "sb1346", "hb2185"]) {
    const pick = funnelFor(f, { kind: "state", id: null }, id as "hb2186");
    assert.ok(pick.ok);
    const st = stages(pick.block);
    assert.deepEqual(st.map((s) => s.level), ["L0", "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"]);
    for (const s of st) {
      assert.ok(s.count && s.count.p10 <= s.count.p50 && s.count.p50 <= s.count.p90, `${id} ${s.level}`);
      if (s.index > 0) { assert.ok(s.step, `${id} ${s.level} has its step`); assert.ok(s.step!.label && s.step!.source && s.step!.status); }
    }
    for (const k of [4, 5, 8]) {
      const step = st[k]!.step!;
      assert.equal(step.status, "not available");
      assert.equal(step.removed, null, `${id} step ${k}: unknown, not zero`);
      assert.equal(step.standalone, null);
    }
    assert.ok(funnelFor(f, { kind: "county", id: "42003" }, id as "hb2186").ok);
  }
  assert.equal(funnelFor(f, { kind: "house", id: "101" }, "hb2186").ok, false);
  assert.equal(funnelFor(f, { kind: "state", id: null }, "current").ok, false);
  const r = judgmentFor(f.judgment.find((j) => j.key === "yard_side_ft")!, "hb2186");
  assert.ok("none" in r && /no effect in this build/.test(r.none));
  const rt = judgmentFor(f.judgment.find((j) => j.key === "r_t_adu")!, "hb2186");
  assert.ok(!("none" in rt) && typeof rt.central === "number");
  // the screen never turns a missing count into 0 and shows the label as stored (the legacy card since D-392; the
  // freeze-5 card neither)
  const src = readFileSync(join(ROOT, "app", "src", "components", "workspace", "FunnelLegacy.tsx"), "utf8");
  assert.doesNotMatch(src, /\?\?\s*0\b/, "no missing count falls back to 0");
  assert.doesNotMatch(readFileSync(join(ROOT, "app", "src", "components", "workspace", "Funnel.tsx"), "utf8"), /\?\?\s*0\b/, "no missing count falls back to 0 (freeze-5 card)");
  assert.match(src, /not available/);
  assert.match(src, /f\.label/);
  assert.match(src, /These stay the official figures/);
});

test("workspace source: no en or em dashes, no banned words, no parcel layer, builder view hidden", () => {
  const dir = join(ROOT, "app", "src", "components", "workspace");
  const files = [...readdirSync(dir).map((f) => join(dir, f)), join(ROOT, "app", "lib", "workspace.ts"), join(ROOT, "app", "workspace", "index.html")];
  for (const f of files) {
    const s = readFileSync(f, "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /\b(predict\w*|engine\w*|algorithm\w*|smart\w*|proprietary|guarantee\w*|magic\w*|black[- ]box)\b/i, f);
    assert.doesNotMatch(s, /parcels?\b|builder view/i, f);
    // D-271: nothing in the workspace is back-tested as shown, so no odds wording ("19 in 20" and the like)
    assert.doesNotMatch(s, /\b(?:1|9|19) in (?:2|10|20)\b|\bodds\b|chance it/i, f);
  }
});

test("D-320 follow-up: judgment sensitivity is statewide only, so a county labels it statewide and never as the county's", () => {
  const src = JSON.parse(readFileSync(join(ROOT, "validation", "parta", "next_version", "funnel_pa.json"), "utf8")) as {
    s1: Record<string, Record<string, unknown>>; results: Record<string, { counties: Record<string, Record<string, unknown>> }>;
  };
  // the Part A output registers S1 for the state only: no county block and no judgment value carries county results
  for (const r of Object.values(src.results)) for (const c of Object.values(r.counties)) assert.equal("s1" in c, false);
  for (const v of Object.values(src.s1)) assert.equal(Object.keys(v).some((k) => /count/i.test(k)), false);
  const f = JSON.parse(readFileSync(join(PA, "next_funnel.json"), "utf8")) as NextFunnelFile;
  assert.equal(judgmentScope(f, { kind: "state", id: null }).statewide, false);
  const c = judgmentScope(f, { kind: "county", id: "42003" });
  assert.equal(c.statewide, true);
  // Phase F (D-350): the same labels in plain words (the stack's L8 is "the last step"; the code stays in the sources view)
  assert.match(c.heading, /^statewide sensitivity \(lots left after the last step, for Pennsylvania\)$/);
  assert.match(c.column, /Statewide median of lots left after the last step, for Pennsylvania/);
  assert.match(c.note ?? "", /not comparable with the county's lots left after the last step/);
  // the figures in the table are the state's, of another size than the county's own L8
  const l8 = (geo: { kind: "county" | "state"; id: string | null }) => {
    const p = funnelFor(f, geo, "hb2186");
    assert.ok(p.ok);
    return stages(p.block).at(-1)!.count!.p50;
  };
  const countyL8 = l8({ kind: "county", id: "42003" }), stateL8 = l8({ kind: "state", id: null });
  const central = judgmentFor(f.judgment.find((j) => j.key === "r_t_adu")!, "hb2186") as { central: number };
  assert.ok(Math.abs(central.central - stateL8) < Math.abs(central.central - countyL8));
  // the screen uses the scope's labels
  const ui = readFileSync(join(ROOT, "app", "src", "components", "workspace", "FunnelLegacy.tsx"), "utf8");
  assert.match(ui, /judgmentScope\(f, geo\)/);
  assert.match(ui, /\{scope\.column\}/);
  assert.match(ui, /scope\.note/);
});
