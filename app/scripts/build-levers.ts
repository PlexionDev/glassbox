/**
 * Builds the live-lever extract (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 7, 8 and 12; Phase F): app/public/bundles/pa/levers.json.
 *
 * What: reads the stored lever runs (app/scripts/lever-grid.ts; outputs/levers/<id>/run_42.json, the Phase G live path at
 *       the production draw count) and copies, per run and per scenario a lever acts on, the figures the workspace shows
 *       as cites { run, ptr, q } (q: P10, P50, P90 found at JSON Pointer ptr of that run file):
 *         - state: added homes and the line with the policy, by year and over five years, under each economy (the same
 *           pointers app/scripts/build-workspace.ts reads from the published runs);
 *         - counties and House and Senate districts: added homes over five years, typical economy (with the district's
 *           reached flag);
 *         - the 14-day approval clock's separate line, where the run has it.
 *       It also measures the in-between estimate's error: for each held-out run (a setting left out of the grid), the
 *       straight-line interpolation between the two nearest grid runs is compared with the full run (statewide P10, P50
 *       and P90; county medians). The Rules Gate's number check (tools/brief_check.py levers_problems) recomputes it.
 * Guards: every run must have the published runs' model code hash; each official run (the bundle runs' own flags on the
 *       live path) must reproduce the published figures exactly: its state five-year figures equal the committed PA
 *       answer bundle's and every county and district cite equals workspace.json's at the same pointer; a lever run's
 *       other scenarios (those its lever does not act on) must equal the official run's, so a setting moves only its
 *       own scenario. No model code, assumption, golden or published run is changed.
 * Run:  node app/scripts/build-levers.ts [--outputs outputs]
 */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseAnswers, type Economy } from "../lib/answers.ts";
import { ALL_RUNS, F5_GRID, F5_HELD_OUT, GRID, HELD_OUT, OFFICIAL, ROOT, commandOf, runFile, type GridRun } from "./lever-grid.ts";
import { pointer } from "./build-workspace.ts";
import { assertNoMaskedBundles } from "./no-inspection-check.ts";
import { LEVER_RUN_SETTINGS, interpolate, type LeverBlock, type LeversFile, type LeverCite, type Q, type Settings } from "../lib/levers.ts";

const OUT = join(ROOT, "app", "public", "bundles", "pa", "levers.json");
const ECON: Economy[] = ["typical", "expansion", "downturn"];
type Json = Record<string, unknown>;
const sha = (b: Buffer | string) => createHash("sha256").update(b).digest("hex");
const triple = (v: unknown): Q => { const o = v as { p10: number; p50: number; p90: number }; return [o.p10, o.p50, o.p90]; };

/** Scenarios each run family's lever acts on (the official current-law run carries every benchmark). */
function scenariosOf(r: GridRun): string[] {
  if (r.id.startsWith("f5_")) return f5ScenariosOf(r.id);
  // D-396 C1: the current-law run's parking and ADU benchmarks too, so the opt-out and reach runs on those scenarios
  // have their official anchor (share 0) in the same run settings rather than a parking-cap or reach run
  if (r.id === "official_current") return ["missing_middle_benchmark", "fee_benchmark", "fee_companion_documented_fees", "tod_benchmark", "parking_benchmark", "adu_benchmark"];
  if (r.id.startsWith("mm_") || r.id === "official_hb2185") return ["missing_middle_benchmark"];
  if (r.id.startsWith("fee_cut_")) return ["fee_benchmark", "fee_companion_documented_fees"];
  if (r.id.startsWith("tod_")) return ["tod_benchmark"];
  return ["adu_all_types", "adu_benchmark"];
}
/** D-387: the scenarios each F5 lever run acts on (docs/f5-wiring/*.md). */
function f5ScenariosOf(id: string): string[] {
  if (/^f5_(adu_per_lot|owner|setbacks)_/.test(id) || /^f5_reach_\d+_(hb2186|sb1346)$/.test(id)) return ["adu_all_types", "adu_benchmark"];
  if (id.startsWith("f5_max_stories_")) return ["missing_middle_benchmark"];
  if (id.startsWith("f5_parking_cap_")) return id.endsWith("_hb2185") ? ["missing_middle_benchmark", "parking_benchmark"] : ["parking_benchmark"];
  if (id.startsWith("f5_hearing_") || id.startsWith("f5_local_review_")) return ["adu_benchmark", "missing_middle_benchmark"];
  if (/^f5_reach_\d+_current$/.test(id) || id === "f5_reach_counties_example_current") return ["missing_middle_benchmark", "fee_benchmark", "parking_benchmark", "adu_benchmark"];
  if (id.startsWith("f5_opt_")) return id.endsWith("_current") ? ["missing_middle_benchmark", "fee_benchmark", "parking_benchmark", "adu_benchmark"] : /_hb2185(sw)?$/.test(id) ? ["missing_middle_benchmark"] : ["adu_all_types", "adu_benchmark"];
  if (/_hb2185$/.test(id)) return ["missing_middle_benchmark"];
  if (id.startsWith("f5_tod_stops_")) return ["tod_benchmark"];
  if (id.startsWith("f5_fee_amount_")) return ["fee_benchmark"];
  if (id.startsWith("f5_min_lot_size_")) return ["lot_size_cap_scenario"];
  if (id.startsWith("f5_single_stair_")) return ["single_stair_scenario"];
  return [];
}
/** The official run whose other scenarios a lever run must leave unchanged. */
function officialOf(r: GridRun): string {
  if (r.id.startsWith("official_")) return r.id;
  if (r.id.startsWith("f5_")) {
    if (r.id.endsWith("_hb2186")) return "official_hb2186";
    if (r.id.endsWith("_sb1346") || r.id.endsWith("_sb1346_detached")) return "official_sb1346";
    if (r.id.endsWith("_hb2185")) return "official_hb2185";
    if (r.id.endsWith("_hb2185sw")) return "f5_reach_statewide_hb2185"; // freeze-5: the statewide what-if base
    return "official_current";
  }
  if (r.id.startsWith("adu_")) return "official_hb2186";
  return "official_current";
}
/** Published bundle run each official lever run reproduces. */
const PUBLISHED: Record<string, string> = { official_current: "current", official_hb2186: "hb2186", official_sb1346: "sb1346", official_hb2185: "hb2185" };

/** `checkPublished` false (tests on a lever grid made before the freeze-5 regeneration only): skip the guards that the
 *  runs carry the published runs' model code hash and reproduce the published figures; every other guard stays. */
export function buildLevers(outputsDir: string, opts: { checkPublished?: boolean } = {}): LeversFile {
  const checkPublished = opts.checkPublished ?? true;
  const a = parseAnswers(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/answers.json"), "utf8")));
  const ws = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/workspace.json"), "utf8")) as Json;
  const modelHash = a.runs.current!.model_code_sha256;
  const docs: Record<string, Json> = {};
  const runs: LeversFile["runs"] = {};
  for (const r of ALL_RUNS) {
    const rel = `levers/${r.id}/run_42.json`;
    const buf = readFileSync(runFile(outputsDir, r.id));
    const doc = JSON.parse(buf.toString("utf8")) as Json;
    if (checkPublished && (doc.reproduce as Json).model_code_sha256 !== modelHash) throw new Error(`${rel}: model code hash is not the published runs' ${modelHash}`);
    if (!(doc.yearly_outputs as Json | undefined) || ((doc.yearly_outputs as Json).checks as Json)?.pass !== true) throw new Error(`${rel}: no passing yearly check block`);
    docs[r.id] = doc;
    runs[r.id] = { path: rel, run_id: String(doc.run_id), sha256: sha(buf), command: commandOf(r), held_out: !!r.heldOut, settings: LEVER_RUN_SETTINGS[r.id]! };
    if (!runs[r.id]!.settings) throw new Error(`${r.id}: no settings recorded in lib/levers.ts LEVER_RUN_SETTINGS`);
  }
  const cite = (id: string, ptr: string): LeverCite | null => {
    const v = pointer(docs[id], ptr);
    if (v === undefined || v === null) return null;
    return { run: id, ptr, q: Array.isArray(v) ? v.map(triple) : triple(v) };
  };
  const Y = "/yearly_outputs";
  const econ = (e: Economy) => `${Y}/economies/conditions/${e}`;
  // D-400: the what-if lines of their own are top-level blocks with no economy or yearly figures (five-year, typical only)
  const OWN_LINE = new Set(["lot_size_cap_scenario", "single_stair_scenario"]);
  const scenPtr = (doc: Json, s: string) => s === "adu_all_types" ? "/adu_all_types_scenario" : OWN_LINE.has(s) ? `/${s}` : `/scenarios/${(doc.scenarios as Json[]).findIndex((x) => x.scenario === s)}`;

  const blocks: LeversFile["blocks"] = {};
  for (const r of ALL_RUNS) {
    const doc = docs[r.id]!;
    blocks[r.id] = {};
    for (const s of scenariosOf(r)) {
      const sp = scenPtr(doc, s);
      const ys = (e: Economy) => `${econ(e)}/scenarios/${s}`;
      if (OWN_LINE.has(s)) {
        const state: LeverBlock["state"] = { added_by_year: {}, with_policy_by_year: {}, added_five_year: { typical: cite(r.id, `${sp}/increment_vs_baseline/five_year_total`) }, with_policy_five_year: {} };
        const counties: Record<string, LeverCite | null> = {};
        const cs = pointer(doc, `${sp}/counties`) as Json[] | undefined;
      if (!Array.isArray(cs)) throw new Error(`${r.id} ${s}: the run has no county list at ${sp}/counties`);
      cs.forEach((c, i) => { counties[String(c.geoid)] = cite(r.id, `${sp}/counties/${i}/five_year_total`)!; });
        const districts: LeverBlock["districts"] = { house: {}, senate: {} };
        for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) ((doc.district_increments as Json)[side] as Json[]).forEach((d, i) => {
          const h = (d.homes_added_five_year as Json)?.[s] as { reached: boolean } | undefined;
          if (h) districts[ch][String(d.district)] = { reached: h.reached, added: cite(r.id, `/district_increments/${side}/${i}/homes_added_five_year/${s}/homes_added_five_year`)! };
        });
        blocks[r.id]![s] = { state, counties, districts };
        continue;
      }
      const state: LeverBlock["state"] = {
        added_by_year: Object.fromEntries(ECON.map((e) => [e, cite(r.id, `${ys(e)}/added_by_year`)])),
        with_policy_by_year: Object.fromEntries(ECON.map((e) => [e, cite(r.id, `${ys(e)}/with_reform_by_year`)])),
        added_five_year: Object.fromEntries(ECON.map((e) => [e, cite(r.id, `/economy_conditions/conditions/${e}/increments_five_year/${s}`)])),
        with_policy_five_year: Object.fromEntries(ECON.map((e) => [e, cite(r.id, `/economy_conditions/conditions/${e}/with_reform_five_year/${s}`)])),
      };
      for (const e of ECON) {
        const x = cite(r.id, `${ys(e)}/added_five_year_from_years`);
        if (JSON.stringify(x?.q) !== JSON.stringify(state.added_five_year[e]?.q)) throw new Error(`${r.id} ${s} ${e}: yearly sum differs from the five-year figure`);
      }
      const t = cite(r.id, `${sp}/increment_vs_baseline/five_year_total`);
      if (JSON.stringify(t?.q) !== JSON.stringify(state.added_five_year.typical?.q)) throw new Error(`${r.id} ${s}: typical economy differs from the main result`);
      const counties: Record<string, LeverCite | null> = {};
      const cs = pointer(doc, `${sp}/counties`) as Json[] | undefined;
      if (!Array.isArray(cs)) throw new Error(`${r.id} ${s}: the run has no county list at ${sp}/counties`);
      cs.forEach((c, i) => { counties[String(c.geoid)] = cite(r.id, `${sp}/counties/${i}/five_year_total`); });
      const districts: LeverBlock["districts"] = { house: {}, senate: {} };
      for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) {
        ((doc.district_increments as Json)[side] as Json[]).forEach((d, i) => {
          const h = (d.homes_added_five_year as Json)?.[s] as { reached: boolean } | undefined;
          if (!h) return;
          districts[ch][String(d.district)] = { reached: h.reached, added: cite(r.id, `/district_increments/${side}/${i}/homes_added_five_year/${s}/homes_added_five_year`) };
        });
      }
      const block: LeverBlock = { state, counties, districts };
      // Paul (2026-11-30): rail stop data missing: the scenario's or the areas' reason travels with the block (no figure, never 0)
      const scObj = pointer(doc, sp) as Json;
      if (typeof scObj?.not_available === "string") block.not_available = scObj.not_available;
      const areaNa = (cs as Json[]).find((c) => typeof c.not_available === "string")?.not_available;
      if (typeof areaNa === "string") block.area_not_available = areaNa;
      const clock = cite(r.id, "/approval_clock_scenario/increment_vs_baseline/five_year_total");
      if (clock && s === "adu_all_types") block.approval_clock = clock;
      blocks[r.id]![s] = block;
    }
  }
  // a lever moves only its own scenarios: every other scenario of a lever run equals its official run's
  for (const r of ALL_RUNS) {
    const o = officialOf(r);
    if (o === r.id) continue;
    const d = docs[r.id]!, od = docs[o]!;
    // leaving places out applies to every lot- and cost-based scenario of the run (its excluded_places.applies_to)
    const own = new Set([...scenariosOf(r), ...(r.id === "adu_reach_out_noclock" || r.id.startsWith("f5_reach_") || r.id.startsWith("f5_opt_") ? (((d.excluded_places as Json | undefined)?.applies_to as string[] | undefined) ?? []) : [])]);
    for (const s of (d.scenarios as Json[]).map((x) => String(x.scenario))) {
      if (own.has(s)) continue;
      const x = pointer(d, `${scenPtr(d, s)}/increment_vs_baseline/five_year_total`);
      const y = pointer(od, `${scenPtr(od, s)}/increment_vs_baseline/five_year_total`);
      if (JSON.stringify(x) !== JSON.stringify(y)) throw new Error(`${r.id}: scenario ${s} moved, but its lever does not act on it`);
    }
  }
  // official runs reproduce the published figures exactly (answer bundle statewide; workspace cites at the same pointer)
  const wsCites: { run: string; ptr: string; q: unknown }[] = [];
  const walk = (x: unknown) => {
    if (x && typeof x === "object" && !Array.isArray(x)) {
      const o = x as Json;
      if ("run" in o && "ptr" in o && "q" in o) { wsCites.push(o as never); return; }
      for (const [k, v] of Object.entries(o)) if (k !== "runs") walk(v);
    } else if (Array.isArray(x)) x.forEach(walk);
  };
  walk(ws);
  for (const [id, key] of Object.entries(checkPublished ? PUBLISHED : {})) {
    let compared = 0;
    for (const c of wsCites.filter((w) => w.run === key)) {
      const mine = cite(id, c.ptr);
      if (!mine || JSON.stringify(mine.q) !== JSON.stringify(c.q)) throw new Error(`${id}: ${c.ptr} differs from the published run ${key}`);
      compared++;
    }
    if (compared === 0) throw new Error(`${id}: nothing compared with the published run ${key}`);
  }
  for (const ch of checkPublished ? a.choices : []) {
    const id = ch.run === "current" ? "official_current" : `official_${ch.run}`;
    const s = ch.scenario;
    const b = blocks[id]?.[s];
    if (!b) continue;
    for (const e of ECON) {
      const want = ch.conditions[e]?.five_year;
      const got = b.state.added_five_year[e]?.q as Q | undefined;
      if (want && (!got || got[0] !== want.p10 || got[1] !== want.p50 || got[2] !== want.p90)) throw new Error(`${id} ${s} ${e}: differs from the answer bundle's ${ch.id}`);
    }
  }
  // the in-between estimate's error, measured on the held-out runs
  const file: LeversFile = {
    schema_version: "0.1",
    about: "Live levers: stored full-model runs on the live path at the production draw count (app/scripts/lever-grid.ts), copied as cites { run, ptr, q } by app/scripts/build-levers.ts. Official runs reproduce the published figures exactly; every other run is a changed setting (your assumptions). Between two stored settings the workspace shows a straight-line estimate, labelled approximate, with its error measured on held-out runs.",
    decision: "D-350",
    model_code_sha256: modelHash,
    draws: 5000,
    grid: [...GRID, ...F5_GRID].map((r) => r.id),
    held_out: [...HELD_OUT, ...F5_HELD_OUT].map((r) => r.id),
    official: OFFICIAL.map((r) => r.id),
    runs, blocks,
    emulator: {},
    opt_out_towns: optOutTowns(docs),
  };
  file.emulator = emulatorError(file);
  return file;
}

/**
 * D-396 M2: each area's largest town (2020 population, data/frozen/census_cousub_reach; districts from the funnel's
 * municipality list) and, per opt-out run, which of those towns the run's seeded choice opted out, so the screen can say
 * when the area's largest town is out in the seed shown.
 */
function optOutTowns(docs: Record<string, Json>): NonNullable<LeversFile["opt_out_towns"]> {
  const [head, ...lines] = readFileSync(join(ROOT, "data/frozen/census_cousub_reach/cousub_reach_pa.csv"), "utf8").trim().split("\n");
  const cols = head!.split(",");
  const rows = lines.map((l) => { const x = l.split(","); return Object.fromEntries(cols.map((c, i) => [c, x[i]!])) as Record<string, string>; });
  const pop = new Map<string, number>(), name = new Map<string, string>(), muniOf = new Map<string, string>();
  for (const r of rows) { pop.set(r.muni!, (pop.get(r.muni!) ?? 0) + Number(r.pop_2020)); name.set(r.muni!, r.name!); muniOf.set(r.geoid!, r.muni!); }
  // D-424: the funnel's areas from pipeline/funnel_geo.py's own output (outputs/funnel_geo/areas.json, the same list as the
  // funnel index's areas), not the published funnel bundle, which is built from this lever file
  const fi = { areas: JSON.parse(readFileSync(join(ROOT, "outputs/funnel_geo/areas.json"), "utf8")) as { municipality: { id: string; county: string; house: string[]; senate: string[] }[] } };
  const largest: NonNullable<LeversFile["opt_out_towns"]>["largest"] = { state: null, county: {}, house: {}, senate: {} };
  const better = (cur: { muni: string } | null | undefined, m: string) => !cur || (pop.get(m) ?? 0) > (pop.get(cur.muni) ?? 0) || ((pop.get(m) ?? 0) === (pop.get(cur.muni) ?? 0) && m < cur.muni);
  const town = (m: string) => ({ muni: m, name: name.get(m)! });
  for (const e of fi.areas.municipality) {
    const m = muniOf.get(e.id);
    if (!m) continue;
    if (better(largest.state, m)) largest.state = town(m);
    if (better(largest.county[e.county], m)) largest.county[e.county] = town(m);
    for (const ch of ["house", "senate"] as const) for (const d of e[ch]) if (better(largest[ch][d], m)) largest[ch][d] = town(m);
  }
  const watch = new Set([largest.state!.muni, ...(["county", "house", "senate"] as const).flatMap((k) => Object.values(largest[k]).map((t) => t.muni))]);
  const opted_out: Record<string, string[]> = {};
  for (const [id, d] of Object.entries(docs)) {
    const list = ((d.excluded_places as Json | undefined)?.opt_out as Json | undefined)?.opted_out_municipalities as string[] | undefined;
    if (list) opted_out[id] = list.filter((m) => watch.has(m)).sort();
  }
  return { source: "data/frozen/census_cousub_reach/cousub_reach_pa.csv (2020 population) and outputs/funnel_geo/areas.json (districts; pipeline/funnel_geo.py); each opt-out run's excluded_places.opt_out.opted_out_municipalities", largest, opted_out };
}

/** Held-out error of the straight-line estimate, per lever (recomputed by R14 levers_problems). */
export function emulatorError(f: Pick<LeversFile, "runs" | "blocks" | "held_out" | "grid">): LeversFile["emulator"] {
  const out: LeversFile["emulator"] = {};
  for (const h of f.held_out) {
    const rec = f.runs[h]!;
    // D-387: the F5 sliders (fee level, hearing odds, review premium) interpolate at the held-out run's other settings.
    const f5 = (["opt_out_share", "relief_odds", "design_premium", "fee_amount"].map((k) => [k, (rec.settings as Record<string, number>)[k]]).find(([, v]) => typeof v === "number") as [string, number] | undefined);
    const [lever, value] = f5 ?? Object.entries(rec.settings).find(([k]) => ["fee_cut", "tod_radius", "adu_min_size"].includes(k))! as [string, number];
    // D-396 M1: the same pinned base as the app: the held-out run's own settings without the slider (lib/levers.ts
    // interpolate pins every other F5 key at official)
    const base = Object.fromEntries(Object.entries(rec.settings).filter(([k]) => k !== lever)) as Settings;
    for (const [scen, full] of Object.entries(f.blocks[h]!)) {
      const est = interpolate(f, lever, value, scen, { gridOnly: true, base });
      if (!est) throw new Error(`${h}: no grid runs on both sides of ${lever}=${value}`);
      const fq = full.state.added_five_year.typical!.q as Q;
      const eq = est.state as Q;
      const rel = fq.map((v, i) => v === 0 ? 0 : Math.round(((eq[i]! - v) / v) * 10000) / 10000) as Q;
      const cabs = Object.entries(full.counties).filter((x): x is [string, LeverCite] => !!x[1]).map(([g, c]) => Math.abs((est.counties[g]?.[1] ?? 0) - (c.q as Q)[1]));
      cabs.sort((x, y) => x - y);
      const e = (out[lever] ??= { lever, checks: [], max_abs_rel_error_state: [0, 0, 0] });
      const r1 = (v: number) => Math.round(v * 10) / 10;
      e.checks.push({ run: h, value, scenario: scen, between: est.between, full_state: fq, estimate_state: eq.map(r1) as Q, rel_error_state: rel, county_p50_median_abs_error: r1(cabs[Math.floor((cabs.length - 1) / 2)] ?? 0), county_p50_max_abs_error: r1(cabs[cabs.length - 1] ?? 0) });
      e.max_abs_rel_error_state = e.max_abs_rel_error_state.map((m, i) => Math.max(m, Math.abs(rel[i]!))) as Q;
      // D-387 register emulator rule: statewide P10, P50 and P90 within one tenth of the statewide P10 to P90 width; each
      // county's P50 within one fifth of its width where its P90 exceeds 10 homes. Recorded for the F5 sliders; the app
      // shows their straight line only when every held-out setting passes.
      const width = fq[2] - fq[0];
      const statePass = fq.every((v, i) => Math.abs(eq[i]! - v) <= 0.1 * width + 1e-9);
      const countyPass = Object.entries(full.counties).every(([g, c]) => { if (!c) return true; const q = c.q as Q; return q[2] <= 10 || Math.abs((est.counties[g]?.[1] ?? 0) - q[1]) <= 0.2 * (q[2] - q[0]) + 1e-9; });
      if (f5) (e as { thresholds_pass?: boolean }).thresholds_pass = ((e as { thresholds_pass?: boolean }).thresholds_pass ?? true) && statePass && countyPass;
    }
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const i = process.argv.indexOf("--outputs");
  const doc = buildLevers(i > 0 ? process.argv[i + 1]! : join(ROOT, "outputs"));
  // freeze-5 (R4: no committed file over 5 MB): the per-run blocks go in shards of at most about 4.5 MB
  const shardDir = join(dirname(OUT), "levers_blocks");
  rmSync(shardDir, { recursive: true, force: true });
  mkdirSync(shardDir, { recursive: true });
  const files: string[] = [];
  let cur: Record<string, unknown> = {}, size = 0;
  const flush = () => { if (!Object.keys(cur).length) return; const f = `levers_blocks/${String(files.length).padStart(2, "0")}.json`; writeFileSync(join(dirname(OUT), f), JSON.stringify({ blocks: cur }) + "\n"); files.push(f); cur = {}; size = 0; };
  for (const [id, b] of Object.entries(doc.blocks)) { const n = JSON.stringify(b).length; if (size + n > 4_500_000) flush(); cur[id] = b; size += n; }
  flush();
  const { blocks: _blocks, ...head } = doc;
  writeFileSync(OUT, JSON.stringify({ ...head, block_files: files }) + "\n");
  assertNoMaskedBundles(join(ROOT, "app", "public"), join(ROOT, "validation", "no_inspection.json"));
  console.log(`wrote app/public/bundles/pa/levers.json: ${Object.keys(doc.runs).length} runs; emulator ${Object.values(doc.emulator).map((e) => `${e.lever} max |error| P50 ${(e.max_abs_rel_error_state[1] * 100).toFixed(1)}%`).join(", ")}`);
}
