// "If the market turns" (D-359): the side-by-side rows read the stored runs under each economy, with "not available"
// and a reason where a run is not stored; every figure the panel shows reads back from its bundle (workspace.json, the
// New Hampshire bundles, market.json); and nothing maps a market signal to an economy (D-169): the signal half of
// lib/market.ts takes and returns no economy, the panel has no economy setter, and the economy is only ever set from the
// question bar's select.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { loadBundle, type BundleReader } from "../../app/lib/loader.ts";
import { nhTurnRows, paTurnRows, parseMarket, periodLabel, readout, SAME_AS_TYPICAL_NOTE, sameAsTypical, segments, valueText, TURN_ECONOMIES } from "../../app/lib/market.ts";
import { insideClass } from "../../app/lib/chartMarks.ts";
import { RECORD_NAMES } from "../../app/lib/plain.ts";
import { citeSource, triple, type WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public");
const read = (p: string) => JSON.parse(readFileSync(join(PUB, p), "utf8"));
const src = (p: string) => readFileSync(join(ROOT, p), "utf8");
const w = read("bundles/pa/workspace.json") as WorkspaceFile;
const nh = parseAnswers(read("bundles/nh/answers.json"));
const market = parseMarket(read("bundles/market.json"));
const fileReader = (dir: string): BundleReader => ({ json: async (p: string) => JSON.parse(readFileSync(join(dir, p), "utf8")) } as unknown as BundleReader);
const STATE = { kind: "state" as const, id: null };
const ptrAt = (doc: unknown, ptr: string): unknown => ptr.slice(1).split("/").reduce<unknown>((x, t) => (x as Record<string, unknown>)?.[t], doc);

test("Pennsylvania statewide: every economy has the current-law path and the bill's added homes, read back from the run cites", () => {
  const rows = paTurnRows(w, STATE, "hb2186", "downturn", "adu");
  assert.deepEqual(rows.map((r) => r.economy), TURN_ECONOMIES);
  assert.deepEqual(rows.map((r) => r.chosen), [false, false, true]);
  for (const r of rows) {
    const cur = w.state.current.five_year[r.economy]!, add = w.state.policy.hb2186!.added_five_year[r.economy]!;
    assert.deepEqual(r.current.q, triple(cur));
    assert.equal(r.current.src, citeSource(w, cur));
    assert.deepEqual(r.added!.q, triple(add));
    assert.equal(r.added!.src, citeSource(w, add));
    assert.match(r.current.src, /^published run /);
  }
  // current law only: no added column
  assert.ok(paTurnRows(w, STATE, "current", "typical", null).every((r) => r.added === null && r.current.q));
});

test("Pennsylvania counties and districts: what is not stored reads \"not available\" with its reason, never a filled-in figure", () => {
  for (const geo of [{ kind: "county" as const, id: "42003" }, { kind: "house" as const, id: "101" }, { kind: "senate" as const, id: "001" }]) {
    const rows = paTurnRows(w, geo, "hb2186", "typical", "adu");
    const [typ, exp, down] = rows;
    assert.ok(typ!.current.q && typ!.added!.q, `${geo.kind}: typical is stored`);
    for (const r of [exp!, down!]) {
      assert.equal(r.current.q, null);
      assert.match(r.current.why!, /^no figure: the runs store the current-law path for (counties|districts) under the typical economy only$/);
    }
    assert.ok(exp!.added!.q, `${geo.kind}: the bill's expansion run is stored`);
    assert.equal(down!.added!.q, null);
    assert.match(down!.added!.why!, /^no figure: no stored run for this bill in (counties|districts) under this economy$/);
  }
  // a bill with no stored expansion run by county
  const fees = paTurnRows(w, { kind: "county", id: "42003" }, "fees", "typical", "fees");
  assert.equal(fees[1]!.added!.q, null);
  assert.match(fees[1]!.added!.why!, /^no figure/);
});

test("New Hampshire: the state from its answer bundle under each economy; districts typical only, no current-law path", async () => {
  const b = await loadBundle(fileReader(join(PUB, "bundles", "nh", "districts")));
  const adu = nh.choices.find((c) => c.id === "adu")!;
  const st = nhTurnRows(nh, b, STATE, adu, "expansion");
  for (const r of st) {
    const q = adu.conditions[r.economy]!.five_year;
    assert.deepEqual(r.added!.q, [q.p10, q.p50, q.p90]);
    assert.ok(r.current.q);
  }
  const single = nh.choices.find((c) => c.id === "single_stair");
  if (single) assert.match(nhTurnRows(nh, b, STATE, single, "typical")[2]!.added!.why!, /^no figure: not in the run for this economy$/);
  const id = Object.keys((read("bundles/nh/districts/draws.json") as { districts: { house: Record<string, unknown> } }).districts.house)[0]!;
  const d = nhTurnRows(nh, b, { kind: "house", id }, adu, "typical");
  assert.ok(d[0]!.added!.q);
  assert.ok(d.every((r) => r.current.q === null && /^no figure: the New Hampshire district bundle has no current-law path by district$/.test(r.current.why!)));
  assert.ok(d.slice(1).every((r) => r.added!.q === null && /typical economy only/.test(r.added!.why!)));
});

test("market conditions: every figure the panel shows is the bundle's own value at a recorded pointer, dated", () => {
  assert.equal(market.signals.length, 3);
  const raw = read("bundles/market.json");
  market.signals.forEach((s, i) => {
    assert.equal(ptrAt(raw, `/signals/${i}/latest/value`), s.latest.value);
    assert.deepEqual(s.history[s.history.length - 1], [s.latest.period, s.latest.value]);
    assert.equal(readout(s), `${valueText(s.latest.value)} ${s.unit}, ${periodLabel(s.latest.period)}`);
    assert.ok(s.history.length > 100, `${s.id}: a history to chart`);
    assert.ok(market.sources[s.source]?.licence && market.sources[s.source]?.terms_url);
  });
  assert.equal(periodLabel("2026-09"), "September 2026");
  assert.equal(periodLabel("2026 Q4"), "2026 Q4");
  assert.match(market.caution, /not a forecast/);
  assert.match(market.caution, /2006 to 2007/);
  assert.match(market.caution, /looked loose for years before the 2006 turn/);
});

test("no automatic mapping from a signal to an economy (D-169)", () => {
  // the bundle names no economy and is marked as unused by any estimate
  const text = JSON.stringify(read("bundles/market.json"));
  assert.doesNotMatch(text, /typical|expansion|downturn|recession|expects|predict/i);
  assert.equal(market._bundle.used_in_estimates, false);
  // the signal half of lib/market.ts never mentions an economy
  const lib = src("app/lib/market.ts");
  const signalHalf = lib.slice(lib.indexOf("// ---------------------------------------------------------------- 2."));
  assert.ok(signalHalf.length > 500);
  assert.doesNotMatch(signalHalf, /Economy|economy|typical|expansion|downturn/);
  // the panel can show the chosen economy but has no way to set one
  const panel = src("app/src/components/workspace/MarketPanel.tsx");
  assert.doesNotMatch(panel, /setEconomy|onEconomy|set\(\{\s*economy|economy\s*:/);
  // Both economy changes require a deliberate user action. The map can only
  // return to typical. It must never infer a setting from market data.
  const ws = src("app/src/components/workspace/Workspace.tsx");
  assert.match(ws, /<select value=\{view\.economy\} onChange=\{\(e\) => set\(\{ economy: e\.target\.value as Economy \}\)\}>/);
  assert.match(ws, /<button [^>]*onClick=\{\(\) => set\(\{ economy: "typical" \}\)\}>Use the typical economy<\/button>/);
  assert.equal(ws.match(/set\(\{[^}]*economy/g)?.length, 2);
  assert.equal(ws.match(/<MarketPanel\b/g)?.length, 1);
  const tag = ws.slice(ws.indexOf("<MarketPanel"), ws.indexOf("/>", ws.indexOf("<MarketPanel")));
  assert.doesNotMatch(tag, /=\{\s*(set|on)[A-Z]/);
  // the on-screen words never say what the model expects
  for (const s of [panel, lib, text]) assert.doesNotMatch(s, /model expects|expects a downturn|signals? (?:a|an) (?:downturn|expansion)/i);
});

test("on-screen text: no en or em dashes, no banned words", () => {
  for (const f of ["app/lib/market.ts", "app/src/components/workspace/MarketPanel.tsx", "app/public/bundles/market.json"]) {
    const s = src(f);
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /engine|predict|algorithm|smart|proprietary|guarantee|magic|black[- ]box|ai-powered/i, f);
  }
});

test("expansion equal to typical is explained by the policy family (D-173), never by comparing numbers", () => {
  const pa = parseAnswers(read("bundles/pa/answers.json"));
  for (const c of pa.choices) {
    const rows = paTurnRows(w, STATE, c.id as never, "typical", c.mechanism);
    const family = ["adu", "missing_middle", "tod"].includes(c.mechanism);
    assert.equal(rows[1]!.note, family ? SAME_AS_TYPICAL_NOTE : null, `${c.id} (${c.mechanism})`);
    assert.equal(rows[0]!.note, null);
    assert.equal(rows[2]!.note, null);
    // the family's expansion figure is the typical one, as the note says
    if (family) assert.deepEqual(rows[1]!.added!.q, rows[0]!.added!.q, c.id);
  }
  // driven by the family: a family policy gets the note even if its numbers were to differ; another family never does
  const fake = { ...w, state: { ...w.state, policy: { ...w.state.policy, hb2186: { ...w.state.policy.hb2186!, added_five_year: { ...w.state.policy.hb2186!.added_five_year, expansion: { ...w.state.policy.hb2186!.added_five_year.expansion!, q: [1, 2, 3] } } } } } } as WorkspaceFile;
  assert.equal(paTurnRows(fake, STATE, "hb2186", "typical", "adu")[1]!.note, SAME_AS_TYPICAL_NOTE);
  assert.equal(paTurnRows(w, STATE, "hb2186", "typical", "parking")[1]!.note, null);
  assert.ok(sameAsTypical("tod") && !sameAsTypical("fees") && !sameAsTypical(null));
  // not shown where the expansion figure is not available, or when no bill is chosen
  assert.equal(paTurnRows(w, { kind: "county", id: "42003" }, "hb2186", "typical", "adu")[2]!.note, null);
  assert.ok(paTurnRows(w, STATE, "current", "typical", null).every((r) => r.note === null));
  // New Hampshire reads the family from the choice
  const nhAdu = nh.choices.find((c) => c.id === "adu")!;
  assert.equal(nhTurnRows(nh, { districts: [], draws: { districts: {} } } as never, STATE, nhAdu, "typical")[1]!.note, SAME_AS_TYPICAL_NOTE);
  // the note's only figure is its decision reference, which the R14 literal list allows; plain, no dashes
  // D-396: no decision code on screen (the sources view keeps D-173)
  assert.equal(SAME_AS_TYPICAL_NOTE.match(/\d+/g), null);
  assert.match(SAME_AS_TYPICAL_NOTE, /own stress path\.$/);
  assert.doesNotMatch(SAME_AS_TYPICAL_NOTE, /[\u2013\u2014]/);
  assert.ok(RECORD_NAMES["D-173"] && RECORD_NAMES["D-359"]);
});

// ---------------------------------------------------------------- D-361

test("spliced survey series are drawn as one segment per survey question, never one joined line", () => {
  const m = market.signals.find((s) => s.id === "sloos_mortgage")!, c = market.signals.find((s) => s.id === "sloos_construction")!;
  assert.deepEqual(m.breaks!.map((b) => b.period), ["2007 Q2", "2015 Q1"]);
  assert.deepEqual(c.breaks!.map((b) => b.period), ["2013 Q4"]);
  for (const s of market.signals) {
    const segs = segments(s);
    assert.equal(segs.length, (s.breaks ?? []).length + 1, s.id);
    assert.deepEqual(segs.flatMap((g) => g.points), s.history, `${s.id}: every point once, in order`);
    segs.slice(1).forEach((g, i) => assert.equal(g.points[0]![0], s.breaks![i]!.period));
  }
  const panel = src("app/src/components/workspace/MarketPanel.tsx");
  assert.match(panel, /segs\.map\(\(g\) => <path key=\{g\.from\} className="ws-signal-line"/);
  assert.doesNotMatch(panel, /<path className="ws-signal-line" d=\{`M\$\{s\.history/, "no single path through the whole history");
});

test("the signals claim no tested lead and keep the failure line", () => {
  for (const s of market.signals) {
    assert.doesNotMatch(s.meaning, /have come before|has come before|moved ahead of|warned early/, s.id);
    assert.match(s.meaning, /not been tested|no lead time has been tested/, s.id);
  }
  assert.doesNotMatch(market.about, /moved ahead of past housing turns/);
  assert.match(market.about, /has not tested whether either one moves ahead/);
  assert.match(market.caution, /did worse than no relation at all in 2020 to 2024/);
  assert.match(market.caution, /No lead time and no record of false alarms has been tested/);
  assert.doesNotMatch(src("app/src/components/workspace/MarketPanel.tsx"), /What it has signalled/);
});

test("the market context tab leaves out survey readings that have no sampling error in the file, and says so", () => {
  const ctx = src("app/src/components/MarketContext.tsx");
  assert.match(ctx, /behind_on_housing_payments: "the Household Pulse reading/);
  assert.match(ctx, /expected_home_price_change: "the Survey of Consumer Expectations reading/);
  assert.match(ctx, /<Readings row=\{shown\(st\)\}/);
  assert.match(ctx, /sampling error is not in the data file/);
  assert.doesNotMatch(ctx.split("\n").filter((l) => !l.trim().startsWith("//") && !l.includes("u2013")).join("\n"), /[\u2013\u2014]/, "no dashes on screen");
});

test("accuracy marks are coloured by the published inside flag, never by the verdict", () => {
  assert.equal(insideClass(true), "ws-acc-in");
  assert.equal(insideClass(false), "ws-acc-out");
  assert.equal(insideClass(null), "ws-acc-na");
  assert.equal(insideClass(undefined, "x"), "x");
  const acc = read("bundles/accuracy.json") as { items: { kind: string; id: string; value: { inside_80pct?: boolean; verdict?: string } }[] };
  const blind = acc.items.filter((i) => i.kind === "blind");
  assert.ok(blind.some((b) => b.value.inside_80pct === true && String(b.value.verdict).startsWith("FAIL")), "a blind test failed with its outcome inside the range");
  for (const b of blind) assert.equal(insideClass(b.value.inside_80pct ?? null), b.value.inside_80pct === true ? "ws-acc-in" : b.value.inside_80pct === false ? "ws-acc-out" : "ws-acc-na");
  assert.match(src("app/src/components/workspace/Charts.tsx"), /r\.inside !== undefined \? insideClass\(r\.inside\)/);
});

test("SB 1346: places its reading leaves out read uncertain reach in the side-by-side rows, not 0 homes", () => {
  for (const geo of [{ kind: "house" as const, id: "180" }, { kind: "county" as const, id: "42101" }]) {
    const rows = paTurnRows(w, geo, "sb1346", "typical", "adu");
    const typical = rows.find((r) => r.economy === "typical")!;
    assert.ok(typical.added && typical.added.q === null && typical.added.uncertain, `${geo.kind} ${geo.id}`);
    assert.match(typical.added!.why!, /^uncertain reach: .*question for counsel/);
  }
  const hb = paTurnRows(w, { kind: "house", id: "180" }, "hb2186", "typical", "adu").find((r) => r.economy === "typical")!;
  assert.ok(!hb.added?.uncertain);
});
