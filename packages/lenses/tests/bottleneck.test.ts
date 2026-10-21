/**
 * Bottleneck and "what would change it" (LENSES-MOTOR-BUILD.md §3, V4): earliest red lens, the most severe when several
 * are red, no bottleneck when none is red; options listed by name from the lever library with effects read from paired
 * runs at the result's geography; the result under review is not offered as its own option.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { findBottleneck, pairedEffect, reviewBottleneck, severity, type ChangesMap, type Lever } from "../src/bottleneck.ts";
import { reviewLenses, type Block, type Entry, type LensResult, type Product, type Result } from "../src/lenses.ts";
import { leverLibrary } from "../src/cli.ts";
import { loadRegister } from "../src/thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const MAP = readJson(join(PKG, "changes.json")) as ChangesMap;
const CFG = readJson(join(PKG, "results.json")) as { products: Record<string, Product> };
const RUN = readJson(join(PKG, "fixtures/run/synthetic_run_42.json"));
const LAW = { reach: readJson(join(PKG, "fixtures/law/reach.json")), loopholes: readJson(join(PKG, "fixtures/law/loopholes.json")), durability: null };

const red = (share?: number): Entry => ({ id: "x", view: "colored", color: "red", value: 1, reason: "red reason.", ...(share !== undefined ? { rollup: { majority: "red", shares: { green: 1 - share, yellow: 0, red: share }, mixed: true, counties: 2 } } : {}) });
const lens = (id: string, status: LensResult["status"], checks: Entry[] = []): LensResult => ({ id, name: id[0]!.toUpperCase() + id.slice(1), status, basis: "full", checks });
const result = (lenses: LensResult[]): Result => ({ id: "t.r", kind: "scenario", label: "t", state_fips: "42", block: "adu_benchmark", product: "adu", geography: { level: "state", id: "42" }, lenses });

test("bottleneck: the earliest red lens; when several are red, the most severe; ties to the earlier lens", () => {
  const one = findBottleneck(result([lens("rules", "green"), lens("site", "yellow"), lens("market", "red", [red(0.4)]), lens("money", "interim"), lens("builder", "green")]));
  assert.equal(one.lens, "market");
  const two = findBottleneck(result([lens("rules", "green"), lens("site", "red", [red(0.2)]), lens("market", "red", [red(0.6)]), lens("money", "yellow"), lens("builder", "green")]));
  assert.equal(two.lens, "market", "more homes behind its red check");
  const tie = findBottleneck(result([lens("rules", "red", [red()]), lens("site", "green"), lens("market", "green"), lens("money", "red", [red()]), lens("builder", "green")]));
  assert.equal(tie.lens, "rules");
  assert.deepEqual(tie.red_lenses.map((x) => x.id), ["rules", "money"]);
  assert.match(tie.sentence, /^Bottleneck: Rules\. red reason/);
  assert.equal(severity(lens("site", "red", [red(0.25), red(0.5)])), 0.5);
});

test("no red lens: no bottleneck, and interim lenses are said to be uncolored", () => {
  const b = findBottleneck(result([lens("rules", "green"), lens("site", "yellow"), lens("market", "green"), lens("money", "interim"), lens("builder", "interim")]));
  assert.equal(b.lens, null);
  assert.match(b.sentence, /No lens is red: no bottleneck\. Money and Builder are on interim basis/);
  assert.match(b.strip, /^Rules green · Site yellow · Market green · Money interim, not colored · Builder interim, not colored$/);
});

test("lever library: every entry has a name, a status and mechanisms; the change map names real levers and lenses", () => {
  const levers = leverLibrary(ROOT);
  if (!levers.length) return; // package alone: no lever library
  const ids = new Set(levers.map((l) => l.id));
  for (const l of levers) assert.ok(l.name && l.status && l.mechanisms.length, l.id);
  for (const id of Object.keys(MAP.paired_runs)) assert.ok(ids.has(id), `changes.json names unknown lever ${id}`);
  assert.deepEqual(Object.keys(MAP.lens_mechanisms), ["rules", "site", "market", "money", "builder"]);
  for (const v of Object.values(MAP.lens_mechanisms)) for (const m of v.mechanisms) assert.match(m, /^M[1-7]$/);
  // Flags named as evidence appear in the lever's own file.
  for (const [id, pr] of Object.entries(MAP.paired_runs)) {
    const flag = /^flag (\S+)/.exec(pr.evidence)?.[1];
    if (flag) assert.ok(readFileSync(join(ROOT, "levers", `${id}.yaml`), "utf8").includes(`id: ${flag}`), `${id}: flag ${flag}`);
  }
});

test("options: listed by name for the bottleneck lens, effects read from the paired run at the result's geography, never the result itself", () => {
  const levers: Lever[] = [
    { id: "a_fee", name: "Fee cut", status: "modeled", mechanisms: ["M2"] },
    { id: "b_adu", name: "ADUs", status: "modeled", mechanisms: ["M1", "M2"] },
    { id: "c_demand", name: "Demand", status: "modeled", mechanisms: ["M7"] },
  ];
  const map: ChangesMap = { ...MAP, paired_runs: { a_fee: { block: "fee_benchmark", evidence: "" }, b_adu: { block: "adu_benchmark", evidence: "" } } };
  const adu: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU", product: "adu" };
  const reg = loadRegister();
  const rs = reviewLenses(RUN, LAW, reg, adu, CFG.products);
  const paired = new Map([["adu_benchmark", { block: adu, run: RUN }]]);
  const s = rs[0]!;
  const forced: Result = { ...s, lenses: s.lenses.map((l) => (l.id === "money" ? { ...l, status: "red" as const, checks: [red()] } : l.id === "rules" ? { ...l, status: "green" as const } : l)) };
  const b = reviewBottleneck(forced, levers, map, paired);
  assert.equal(b.lens, "money");
  assert.deepEqual(b.options.map((o) => o.lever), ["a_fee", "b_adu"], "M2 levers, library order, the demand lever left out");
  assert.equal(b.options[0]!.effect_note, "no paired run for this state");
  assert.equal(b.options[1]!.effect_note, "this is the result under review");
  const other: Block = { ...adu, id: "t.other" };
  const e = pairedEffect(RUN, "t", other, { level: "state", id: "42" });
  const t = RUN.scenarios.find((x: any) => x.scenario === "adu_benchmark").increment_vs_baseline.five_year_total;
  assert.deepEqual(e.homes, { p10: t.p10, p50: t.p50, p90: t.p90 });
  const ptr = e.pointer.split("/").slice(1);
  let v: any = RUN; for (const k of ptr) v = v[k];
  assert.equal(v.p50, e.homes!.p50, "the pointer reads the shown number");
  const c = pairedEffect(RUN, "t", other, { level: "county", id: "42001" });
  assert.equal(c.homes!.p50, RUN.scenarios.find((x: any) => x.scenario === "adu_benchmark").counties[0].five_year_total.p50);
  assert.ok(!/recommend/i.test(JSON.stringify(b)), "never recommends");
});
