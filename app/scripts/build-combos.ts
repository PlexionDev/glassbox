/**
 * Builds the combined-bills extract (D-367): app/public/bundles/pa/combos.json, the committed results file
 * validation/combos/results.json it cites (with its SHA-256 and model code; D-432), and the committed check record
 * validation/combos/checks.json.
 *
 * What: reads the four bill runs and their ledger dumps (app/scripts/combo-runs.ts) and, for every combination of two or
 *       more of HB 2186, SB 1346, HB 2185 and HB 2155 under each economy, combines them (cli/bill-package.ts): each bill
 *       alone (its own run), the combined effect (one lot ledger, reach lever by lever, parking added per draw) and the
 *       interaction (combined minus the sum of the alone effects, draw by draw), statewide under each economy and by
 *       county under the typical economy; SB 1346's 14-day clock as its own line.
 * Guards (each refuses the build): every run with the dump is byte-identical to the same run without it and carries the
 *       lever grid's official run ID and the published model code hash; the runs are paired (same baseline and lot draws);
 *       each lever alone through the ledger path reproduces its own run (relative difference at most 1e-9, and every
 *       published state and county figure equal after rounding); each bill alone equals the published figures (the PA
 *       answer bundle under each economy, and its run's county figures); combined <= sum of the alone effects in every
 *       county and draw; the per-draw interaction identity holds.
 * Run:  node app/scripts/build-combos.ts [--outputs outputs]
 */
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { BILL_LABEL, BILL_RUN, ECONOMIES, Dump, aduNesting, combinations, combine, comboId, nullRecovery, pairing, roundQ, type Bill, type Econ } from "../../cli/bill-package.ts";
import { COMBO_RUNS, commandOf, dumpDir, flagsOf, runPath } from "./combo-runs.ts";
import { ROOT } from "./lever-grid.ts";
import { pointer } from "./build-workspace.ts";
import type { CombosFile, Combo, ComboCite, Q } from "../lib/combos.ts";

type Json = Record<string, unknown>;
const sha = (b: Buffer | string) => createHash("sha256").update(b).digest("hex");
const OUT = join(ROOT, "app", "public", "bundles", "pa", "combos.json");
const CHECKS = join(ROOT, "validation", "combos", "checks.json");
/** D-432: the committed results file every combination figure is read from (the bundle's cites with run "combos"). */
export const RESULTS_PATH = "validation/combos/results.json";
const RESULTS = join(ROOT, RESULTS_PATH);
const SCEN: Record<Bill, string> = { hb2186: "adu_all_types", sb1346: "adu_all_types", hb2185: "missing_middle_benchmark", hb2155: "parking_benchmark" };
const REACH: Record<Bill, string> = {
  hb2186: "every municipality with zoning, Philadelphia and Pittsburgh included",
  sb1346: "every municipality the Municipalities Planning Code covers, so not Philadelphia or Pittsburgh (in the model: its reach into municipalities without zoning is not modelled)",
  hb2185: "every municipality, Philadelphia and Pittsburgh included (their reach is uncertain; see the bill's note)",
  hb2155: "every municipality",
};
const triple = (v: unknown): Q => { const o = v as { p10: number; p50: number; p90: number }; return [o.p10, o.p50, o.p90]; };
const obj = (q: Q) => ({ p10: q[0], p50: q[1], p90: q[2] });

export function countyPtr(doc: Json, scenario: string, i: number): string {
  if (scenario === "adu_all_types") return `/adu_all_types_scenario/counties/${i}/five_year_total`;
  const k = (doc.scenarios as Json[]).findIndex((s) => s.scenario === scenario);
  if (k < 0) throw new Error(`no scenario ${scenario}`);
  return `/scenarios/${k}/counties/${i}/five_year_total`;
}

/** SB 1346's run flags are HB 2186's plus its place exclusions and its 14-day clock, and nothing else. */
export function sb1346FlagsAreHb2186Plus(): boolean {
  const sb = [...flagsOf("sb1346")], drop = (f: string) => { const k = sb.indexOf(f); if (k >= 0) sb.splice(k, 2); return k >= 0; };
  return drop("--exclude-places") && drop("--approval-clock") && JSON.stringify(sb) === JSON.stringify(flagsOf("hb2186"));
}

export function buildCombos(outputs: string) {
  const answers = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/answers.json"), "utf8")) as Json;
  const levers = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/levers.json"), "utf8")) as { runs: Record<string, { run_id: string; sha256: string }>; model_code_sha256: string };
  const modelHash = levers.model_code_sha256;
  // 1. runs: the dump changes nothing (bytes), and each is the lever grid's official run
  const docs: Record<string, Json> = {}, runs: CombosFile["runs"] = {};
  const flagOff: Record<string, { identical: boolean; run_id: string; official_run_id: string; sha256: string; lever_grid_sha256: string; equals_lever_grid_file: boolean }> = {};
  for (const [run, official] of Object.entries(COMBO_RUNS)) {
    const on = readFileSync(runPath(outputs, run)), off = readFileSync(runPath(outputs, run, "off"));
    const doc = JSON.parse(on.toString("utf8")) as Json;
    const id = String(doc.run_id), want = levers.runs[official]!.run_id;
    // L4: the flag-off run file is the lever grid's stored official run file, byte for byte
    flagOff[run] = { identical: on.equals(off), run_id: id, official_run_id: want, sha256: sha(off), lever_grid_sha256: levers.runs[official]!.sha256, equals_lever_grid_file: sha(off) === levers.runs[official]!.sha256 };
    if (!flagOff[run]!.equals_lever_grid_file) throw new Error(`${run}: the run without the dump (${sha(off)}) differs from the lever grid's stored ${official} file (${levers.runs[official]!.sha256})`);
    if (!on.equals(off)) throw new Error(`${run}: the run with --ledger-dump is not byte-identical to the run without it`);
    if (id !== want) throw new Error(`${run}: run ID ${id} is not the lever grid's ${official} (${want})`);
    if ((doc.reproduce as Json).model_code_sha256 !== modelHash) throw new Error(`${run}: model code hash differs from the published runs'`);
    docs[run] = doc;
    runs[run] = { run_id: id, command: commandOf(run), sha256: sha(on), lever_official_run: official };
  }
  const dumps = Object.fromEntries(Object.keys(COMBO_RUNS).map((r) => [r, new Dump(dumpDir(outputs, r))]));
  // L3: each dump was written by the run file beside it
  for (const [r, dp] of Object.entries(dumps)) if (dp.geo.run_id !== runs[r]!.run_id || dp.geo.run_sha256 !== runs[r]!.sha256) throw new Error(`${r}: the dump was not written by this run (run ${dp.geo.run_id ?? "unrecorded"})`);
  // M3: the ADU union rule takes HB 2186's run, so HB 2186's modelled reach must hold SB 1346's
  const nesting = { ...aduNesting(dumps), flags_differ_only_by_reach_and_clock: sb1346FlagsAreHb2186Plus() };
  if (!nesting.flags_differ_only_by_reach_and_clock || nesting.reach_max_excess > 0 || nesting.adu_max_excess > 1e-9) throw new Error(`HB 2186's modelled reach does not hold SB 1346's: ${JSON.stringify(nesting)}`);
  // 2. paired draws
  const paired = pairing(dumps);
  for (const [k, v] of Object.entries(paired)) if (v !== 0) throw new Error(`${k}: not paired with the current-law run (largest difference ${v})`);
  // 3. null recovery
  const nulls = Object.fromEntries(ECONOMIES.map((c) => [c, nullRecovery(c, dumps)]));
  for (const [c, r] of Object.entries(nulls)) for (const [k, v] of Object.entries(r)) if (!(v <= 1e-9)) throw new Error(`null recovery ${c} ${k}: ${v}`);
  // 4. the combinations
  const choices = answers.choices as { id: string; conditions: Record<string, { five_year: { p10: number; p50: number; p90: number } }>; separate_lines?: { id: string; five_year: { p10: number; p50: number; p90: number } }[] }[];
  const published = (b: Bill, c: Econ): Q => triple(choices.find((x) => x.id === b)!.conditions[c]!.five_year);
  const results: Json = {};
  // a combination of one bill is that bill's run: combined = alone (rounded figures equal the published ones), interaction 0
  const singles: Json = {};
  for (const b of ["hb2186", "sb1346", "hb2185", "hb2155"] as Bill[]) for (const c of ECONOMIES) {
    const r = combine([b], c, dumps);
    const q = roundQ(r.combined), inter = r.interaction.reduce((m, x) => Math.max(m, Math.abs(x)), 0);
    if (q.join() !== published(b, c).join() || inter !== 0) throw new Error(`single ${b} ${c}: ${q} vs published ${published(b, c)}, interaction ${inter}`);
    singles[`${b}|${c}`] = { combined: obj(q), published: obj(published(b, c)), interaction_max_abs: inter };
  }
  const combos: Combo[] = [];
  const summary: Json[] = [];
  const geo = dumps.current!.geo;
  const cache = new Map();
  const RES = "combos";
  const cite = (ptr: string, q: Q): ComboCite => ({ run: RES, ptr, q });
  for (const bills of combinations()) {
    const id = comboId(bills);
    const res: Json = {}, econ: Combo["economies"] = {};
    let countyRows: Combo["counties"] = [];
    let checks: Json = {};
    for (const c of ECONOMIES) {
      const r = combine(bills, c, dumps, cache);
      const alone: Partial<Record<Bill, ComboCite>> = {};
      for (const b of bills) {
        const q = roundQ(r.alone[b]!);
        const ptr = `/economy_conditions/conditions/${c}/increments_five_year/${SCEN[b]}`;
        const inRun = triple(pointer(docs[BILL_RUN[b]], ptr));
        if (q.join() !== inRun.join() || q.join() !== published(b, c).join()) throw new Error(`${id} ${c}: ${b} alone ${q} differs from its run ${inRun} or the answer bundle ${published(b, c)}`);
        alone[b] = { run: BILL_RUN[b], ptr, q };
      }
      const comb = roundQ(r.combined), inter = roundQ(r.interaction);
      const er: Json = { combined: obj(comb), interaction: obj(inter), alone: Object.fromEntries(bills.map((b) => [b, obj(roundQ(r.alone[b]!))])), levers: Object.fromEntries(Object.entries(r.levers).map(([k, v]) => [k, obj(roundQ(v))])) };
      let clock: ComboCite | undefined;
      if (r.clock) {
        const q = roundQ(r.clock);
        const line = choices.find((x) => x.id === "sb1346")!.separate_lines!.find((l) => l.id === "approval_clock")!;
        if (q.join() !== triple(line.five_year).join()) throw new Error(`${id}: clock line ${q} differs from the published ${triple(line.five_year)}`);
        er.clock = obj(q); clock = cite(`/${id}/${c}/clock`, q);
      }
      res[c] = er;
      econ[c] = { alone, combined: cite(`/${id}/${c}/combined`, comb), interaction: cite(`/${id}/${c}/interaction`, inter), ...(clock ? { clock } : {}) };
      if (c === "typical") {
        checks = r.checks;
        const county: Json = {};
        countyRows = geo.counties.map((g, i) => {
          const a: Partial<Record<Bill, ComboCite>> = {};
          for (const b of bills) {
            const q = roundQ(r.county!.alone[b]![i]!), ptr = countyPtr(docs[BILL_RUN[b]]!, SCEN[b], i);
            const inRun = triple(pointer(docs[BILL_RUN[b]], ptr));
            if (pointer(docs[BILL_RUN[b]], ptr.replace(/\/five_year_total$/, "/geoid")) !== g) throw new Error(`${id}: county order differs at ${ptr}`);
            if (q.join() !== inRun.join()) throw new Error(`${id}: ${b} county ${g} alone ${q} differs from its run ${inRun}`);
            a[b] = { run: BILL_RUN[b], ptr, q };
          }
          const cq = roundQ(r.county!.combined[i]!), iq = roundQ(r.county!.interaction[i]!);
          county[g] = { combined: obj(cq), interaction: obj(iq), ...(r.county!.overlap_lots_median ? { overlap_lots_median: Math.round(r.county!.overlap_lots_median[i]!) } : {}) };
          return { geoid: g, name: geo.names[i]!, alone: a, combined: cite(`/${id}/counties/${g}/combined`, cq), interaction: cite(`/${id}/counties/${g}/interaction`, iq) };
        });
        res.counties = county;
      }
      if (!((r.checks.combined_not_above_sum_max as number) <= 1e-9)) throw new Error(`${id} ${c}: combined above the sum of the alone effects by ${r.checks.combined_not_above_sum_max}`);
      if (!((r.checks.interaction_identity_max_abs as number) <= 1e-6)) throw new Error(`${id} ${c}: interaction identity off by ${r.checks.interaction_identity_max_abs}`);
      res[`checks_${c}`] = r.checks;
    }
    results[id] = res;
    const aduBill = bills.includes("hb2186") ? "hb2186" : bills.includes("sb1346") ? "sb1346" : undefined;
    const reach = [
      ...(aduBill ? [{ lever: "ADUs", bill: bills.includes("hb2186") && bills.includes("sb1346") ? "HB 2186's modelled reach, which holds SB 1346's modelled reach" : BILL_LABEL[aduBill], where: REACH[aduBill] }] : []),
      ...(bills.includes("hb2185") ? [{ lever: "duplexes to quadplexes", bill: "HB 2185", where: REACH.hb2185 }] : []),
      ...(bills.includes("hb2155") ? [{ lever: "parking minimums", bill: "HB 2155", where: REACH.hb2155 }] : []),
      ...(bills.includes("sb1346") ? [{ lever: "the 14-day ADU approval clock (own line)", bill: "SB 1346", where: REACH.sb1346 }] : []),
    ];
    combos.push({ id, bills: [...bills], shared_lots: !!aduBill && bills.includes("hb2185"), reach, economies: econ, counties: countyRows, checks });
    summary.push({ id, ...Object.fromEntries(ECONOMIES.map((c) => [c, res[c]])) });
  }
  // per-draw statewide alone effects, copied from each run's own dump, for an independent recomputation (tests/python/test_combos_recompute.py)
  const stateDraws = { decision: "D-367", about: "Statewide five-year draws of each bill alone, read from its own run's ledger dump (summed over counties and years in the run's order); for recomputing the combinations that need no lot ledger.",
    runs: Object.fromEntries(Object.entries(runs).map(([k, v]) => [k, v.run_id])),
    economies: Object.fromEntries(ECONOMIES.map((c) => [c, Object.fromEntries((["hb2186", "sb1346", "hb2185", "hb2155"] as Bill[]).map((b) => [b, Array.from(combine([b], c, dumps).alone[b]!)]))])) };
  writeFileSync(join(ROOT, "validation", "combos", "state_draws.json"), JSON.stringify(stateDraws) + "\n");
  // D-432: the results file is committed (validation/combos/results.json, well under the 5 MB limit) with the model code
  // it was computed on, so the bundle and the Rules Gate's number check (R14) anchor to a file in the repository
  const resultsDoc = { decision: "D-367", about: "Combined pending bills: statewide and county figures of every combination (app/scripts/build-combos.ts from cli/bill-package.ts); P10, P50, P90 of the draws, rounded.",
    model_code_sha256: modelHash, runs: Object.fromEntries(Object.entries(runs).map(([k, v]) => [k, v.run_id])), ...results };
  const resultsBuf = JSON.stringify(resultsDoc, null, 1) + "\n";
  mkdirSync(dirname(RESULTS), { recursive: true });
  writeFileSync(RESULTS, resultsBuf);
  const bundle: CombosFile = {
    schema_version: "0.1", decision: "D-367", model_code_sha256: modelHash, draws: geo.draws, runs,
    results: { path: RESULTS_PATH, sha256: sha(resultsBuf), bytes: Buffer.byteLength(resultsBuf), model_code_sha256: modelHash },
    bills: Object.fromEntries((["hb2186", "sb1346", "hb2185", "hb2155"] as Bill[]).map((b) => [b, { label: BILL_LABEL[b], scenario: SCEN[b], reach: REACH[b] }])) as CombosFile["bills"],
    combos,
  };
  const checkRecord = {
    decision: "D-367", built_with: "node app/scripts/combo-runs.ts --data-dir data/processed && node app/scripts/build-combos.ts (make bill-combos)",
    runs, flag_off_identical: flagOff, adu_reach_nesting: nesting, single_bill_combinations: singles, paired_draws_max_abs_difference: paired, null_recovery_max_relative_difference: nulls,
    results_sha256: sha(resultsBuf),
    combinations: combos.map((c) => ({ id: c.id, shared_lots: c.shared_lots, checks_typical: c.checks, ...Object.fromEntries(ECONOMIES.map((e) => [e, (results[c.id] as Json)[e]])), checks_expansion: (results[c.id] as Json).checks_expansion, checks_downturn: (results[c.id] as Json).checks_downturn })),
  };
  return { bundle, checkRecord, summary };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { values } = parseArgs({ options: { outputs: { type: "string", default: join(ROOT, "outputs") } } });
  if (!existsSync(join(values.outputs!, "combos", "dumps"))) throw new Error("no dumps: run node app/scripts/combo-runs.ts first");
  const { bundle, checkRecord } = buildCombos(values.outputs!);
  writeFileSync(OUT, JSON.stringify(bundle) + "\n");
  mkdirSync(dirname(CHECKS), { recursive: true });
  writeFileSync(CHECKS, JSON.stringify(checkRecord, null, 1) + "\n");
  console.log(`combos: ${bundle.combos.length} combinations -> ${OUT}; checks -> ${CHECKS}`);
}
