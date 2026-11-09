// "If the market turns" (D-358): the side-by-side rows read the stored runs under each economy, with "not available"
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
import { nhTurnRows, paTurnRows, parseMarket, periodLabel, readout, valueText, TURN_ECONOMIES } from "../../app/lib/market.ts";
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
  const rows = paTurnRows(w, STATE, "hb2186", "downturn");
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
  assert.ok(paTurnRows(w, STATE, "current", "typical").every((r) => r.added === null && r.current.q));
});

test("Pennsylvania counties and districts: what is not stored reads \"not available\" with its reason, never a filled-in figure", () => {
  for (const geo of [{ kind: "county" as const, id: "42003" }, { kind: "house" as const, id: "101" }, { kind: "senate" as const, id: "001" }]) {
    const rows = paTurnRows(w, geo, "hb2186", "typical");
    const [typ, exp, down] = rows;
    assert.ok(typ!.current.q && typ!.added!.q, `${geo.kind}: typical is stored`);
    for (const r of [exp!, down!]) {
      assert.equal(r.current.q, null);
      assert.match(r.current.why!, /^not available: the runs store the current-law path for (counties|districts) under the typical economy only$/);
    }
    assert.ok(exp!.added!.q, `${geo.kind}: the bill's expansion run is stored`);
    assert.equal(down!.added!.q, null);
    assert.match(down!.added!.why!, /^not available: no stored run for this bill in (counties|districts) under this economy$/);
  }
  // a bill with no stored expansion run by county
  const fees = paTurnRows(w, { kind: "county", id: "42003" }, "fees", "typical");
  assert.equal(fees[1]!.added!.q, null);
  assert.match(fees[1]!.added!.why!, /^not available/);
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
  if (single) assert.match(nhTurnRows(nh, b, STATE, single, "typical")[2]!.added!.why!, /^not available: not in the run for this economy$/);
  const id = Object.keys((read("bundles/nh/districts/draws.json") as { districts: { house: Record<string, unknown> } }).districts.house)[0]!;
  const d = nhTurnRows(nh, b, { kind: "house", id }, adu, "typical");
  assert.ok(d[0]!.added!.q);
  assert.ok(d.every((r) => r.current.q === null && /^not available: the New Hampshire district bundle has no current-law path by district$/.test(r.current.why!)));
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
  // the workspace sets the economy only from the question bar's select, and passes the panel no setter
  const ws = src("app/src/components/workspace/Workspace.tsx");
  assert.equal(ws.match(/economy: e\.target\.value/g)?.length, 1);
  assert.equal(ws.match(/set\(\{[^}]*economy/g)?.length, 1);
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
