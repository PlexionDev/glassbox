/**
 * D-387 full-run checks of the F5 levers, written before any lever result was read (docs/f5-wiring/*.md, the
 * coordinator's mandatory list). Reads the lever runs made by app/scripts/lever-grid.ts (F5_GRID, F5_HELD_OUT and the
 * official runs) and the extra check runs, each with its per-draw scenario values (cli/run.ts GLASSBOX_SCENARIO_DRAWS),
 * and writes one verdict per check with where and by how much it failed. A failure is reported, never tuned.
 *
 * Usage: node tools/d387-checks.ts --runs <dir holding <id>/run_42.json> --out validation/d387/checks.json
 */
import { existsSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { runs: { type: "string" }, out: { type: "string" } } });
const RUNS = values.runs!;
type Json = Record<string, any>;
type Q = { p10: number; p50: number; p90: number };
const docs = new Map<string, Json>();
const run = (id: string): Json => {
  if (!docs.has(id)) {
    const p = join(RUNS, id, "run_42.json");
    if (!existsSync(p)) throw new Error(`missing run ${id}`);
    docs.set(id, JSON.parse(readFileSync(p, "utf8")));
  }
  return docs.get(id)!;
};
const has = (id: string) => existsSync(join(RUNS, id, "run_42.json"));
/** A check that needs runs fails loudly when one is missing (never skipped). */
const need = (lever: string, check: string, ids: string[]): boolean => {
  const miss = ids.filter((id) => !has(id));
  if (miss.length) results.push({ lever, check, pass: false, detail: `run missing: ${miss.join(", ")}` });
  return !miss.length;
};
type Cube = { C: number; Y: number; D: number; v: Float32Array; counties: string[] };
const cubes = new Map<string, Cube | null>();
/** One scenario's values [county][year][draw] from a run's dump (null when the run has no such scenario). */
const cube = (id: string, name: string): Cube | null => {
  const k = `${id}|${name}`;
  if (!cubes.has(k)) {
    const dir = join(RUNS, id, "scenario_draws_42");
    const idx = JSON.parse(readFileSync(join(dir, "index.json"), "utf8")) as Json;
    const f = join(dir, `${name}.f32`);
    if (!existsSync(f)) { cubes.set(k, null); return null; }
    const b = readFileSync(f);
    cubes.set(k, { C: idx.counties.length, Y: idx.years, D: idx.draws, v: new Float32Array(b.buffer, b.byteOffset, b.byteLength / 4), counties: idx.counties });
  }
  return cubes.get(k)!;
};
const index = (id: string): Json => JSON.parse(readFileSync(join(RUNS, id, "scenario_draws_42", "index.json"), "utf8"));
const scen = (doc: Json, name: string): Json | undefined => name === "adu_all_types" ? doc.adu_all_types_scenario : (doc.scenarios as Json[]).find((s) => s.scenario === name);
const total = (doc: Json, name: string): Q => scen(doc, name)!.increment_vs_baseline.five_year_total;

interface Result { check: string; lever: string; pass: boolean; detail: string }
const results: Result[] = [];
const record = (lever: string, check: string, pass: boolean, detail = "") => results.push({ lever, check, pass, detail });
const TOL = 1e-3; // Float32 dumps: a tolerance of a thousandth of a home

/** Every cell of a <= b (or a >= b), with where and by how much the worst cell fails. */
function order(a: Cube, b: Cube, dir: "le" | "ge"): { pass: boolean; detail: string } {
  let worst = 0, at = "";
  for (let i = 0; i < a.v.length; i++) {
    const gap = dir === "le" ? a.v[i]! - b.v[i]! : b.v[i]! - a.v[i]!;
    if (gap > worst) { worst = gap; const d = i % a.D, y = Math.floor(i / a.D) % a.Y, c = Math.floor(i / (a.D * a.Y)); at = `county ${a.counties[c]}, year ${y + 1}, draw ${d}`; }
  }
  return worst > TOL ? { pass: false, detail: `worst ${worst.toFixed(3)} homes at ${at}` } : { pass: true, detail: "every county, year and draw" };
}
function equal(a: Cube, b: Cube): { pass: boolean; detail: string } {
  let worst = 0, at = "";
  for (let i = 0; i < a.v.length; i++) { const g = Math.abs(a.v[i]! - b.v[i]!); if (g > worst) { worst = g; at = `cell ${i}`; } }
  return worst > TOL ? { pass: false, detail: `differs by up to ${worst.toFixed(3)} homes (${at})` } : { pass: true, detail: "equal in every county, year and draw" };
}
const allZero = (a: Cube) => { let m = 0; for (const x of a.v) m = Math.max(m, Math.abs(x)); return { pass: m <= TOL, detail: `largest |value| ${m.toFixed(4)}` }; };
const nonNeg = (a: Cube) => { let m = 0; for (const x of a.v) m = Math.min(m, x); return { pass: m >= -TOL, detail: `smallest value ${m.toFixed(4)}` }; };
/** a run's state five-year totals per draw (summed over counties and years). */
const stateDraws = (a: Cube) => { const out = new Float64Array(a.D); for (let i = 0; i < a.v.length; i++) out[i % a.D]! += a.v[i]!; return out; };
const chain = (lever: string, check: string, ids: string[], name: string, dir: "le" | "ge") => {
  const cs = ids.map((id) => cube(id, name));
  if (cs.some((c) => !c)) { record(lever, check, false, `scenario ${name} missing in ${ids.filter((_, i) => !cs[i]).join(", ")}`); return; }
  const fails = [];
  for (let i = 0; i + 1 < cs.length; i++) { const r = order(cs[i]!, cs[i + 1]!, dir); if (!r.pass) fails.push(`${ids[i]} vs ${ids[i + 1]}: ${r.detail}`); }
  record(lever, check, !fails.length, fails.length ? fails.join("; ") : `${ids.join(dir === "le" ? " <= " : " >= ")}: every county, year and draw`);
};
const same = (lever: string, check: string, a: string, b: string, names: string[]) => {
  const fails = [];
  for (const n of names) {
    const x = cube(a, n), y = cube(b, n);
    if (!x || !y) { if (x || y) fails.push(`${n}: present in one run only`); continue; }
    const r = equal(x, y); if (!r.pass) fails.push(`${n}: ${r.detail}`);
  }
  record(lever, check, !fails.length, fails.length ? fails.join("; ") : `${a} = ${b} for ${names.join(", ")}`);
};
const OTHERS_ALL = ["adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark", "adu_all_types"];
const others = (except: string[]) => OTHERS_ALL.filter((x) => !except.includes(x));

/** Generic checks on every run: P10 <= P50 <= P90 for every block, the run's own yearly checks (counties and districts
 *  sum to the state), and no negative value in the scenarios the lever moves. */
function generic(lever: string, id: string, moved: string[]) {
  const d = run(id);
  const qs: [string, Q][] = [];
  for (const s of d.scenarios as Json[]) qs.push([s.scenario, s.increment_vs_baseline.five_year_total]);
  if (d.adu_all_types_scenario) qs.push(["adu_all_types", d.adu_all_types_scenario.increment_vs_baseline.five_year_total]);
  for (const k of ["lot_size_cap_scenario", "single_stair_scenario"]) if (d[k]) qs.push([k, d[k].increment_vs_baseline.five_year_total]);
  const bad = qs.filter(([, q]) => !(q.p10 <= q.p50 && q.p50 <= q.p90)).map(([n]) => n);
  record(lever, `${id}: P10 <= P50 <= P90`, !bad.length, bad.join(", "));
  const y = d.yearly_outputs?.checks;
  record(lever, `${id}: counties and districts sum to the state (run's yearly checks)`, y?.pass === true, y?.pass === true ? "" : JSON.stringify(y).slice(0, 300));
  for (const n of moved) { const c = cube(id, n); if (c) { const r = nonNeg(c); record(lever, `${id}: ${n} >= 0`, r.pass, r.detail); } }
}

/** The EVIDENCE-BASE consistency rule (docs/F4-LEVER-DESIGN.md): fails if the central value is outside the published
 *  range, or the P10 to P90 band excludes the published centre, or (three or more estimates) the band is narrower than
 *  their interquartile range. */
function comparison(central: number, band: [number, number], pub: { min: number; max: number; median: number; iqr: [number, number]; n: number }) {
  const reasons: string[] = [];
  if (central < pub.min || central > pub.max) reasons.push(`central ${central.toFixed(3)} outside the published range ${pub.min} to ${pub.max}`);
  if (pub.median < band[0] || pub.median > band[1]) reasons.push(`band ${band[0].toFixed(3)} to ${band[1].toFixed(3)} excludes the published centre ${pub.median}`);
  if (pub.n >= 3 && band[1] - band[0] < pub.iqr[1] - pub.iqr[0]) reasons.push(`band width ${(band[1] - band[0]).toFixed(3)} narrower than the interquartile range ${pub.iqr[0]} to ${pub.iqr[1]}`);
  return { pass: !reasons.length, reasons };
}
const K10 = { min: 0, max: 4.5, median: 2.4, iqr: [0, 4.1] as [number, number], n: 5 }; // % of affected-area stock, docs/EVIDENCE-BASE.md
const K1 = { min: 1.0, max: 2.77, median: 1.74, iqr: [1.52, 2.04] as [number, number], n: 4 }; // short run, docs/EVIDENCE-BASE.md
const comparisons: Json[] = [];

// ------------------------------------------------------------------------------------------------ official live runs
for (const id of ["official_current", "official_hb2186", "official_sb1346", "official_hb2185"]) if (need("official", `${id} present`, [id])) generic("official", id, []);
// An explicit official setting (spelled 0.0, 3, by_right, 15) is the run without the flag: same run ID and every value.
if (need("official", "explicit official flags", ["f5x_official_0_flags_current", "official_current"])) {
  record("official", "explicit official flags give the official run ID", run("f5x_official_0_flags_current").run_id === run("official_current").run_id, `${run("f5x_official_0_flags_current").run_id} vs ${run("official_current").run_id}`);
  same("official", "explicit official flags give every official value", "f5x_official_0_flags_current", "official_current", OTHERS_ALL);
}

// ------------------------------------------------------------------------------------------------ A tod_frequency
{
  const L = "tod_frequency", ids = ["f5_tod_stops_rail", "f5_tod_stops_10", "official_current", "f5_tod_stops_20", "f5_tod_stops_30"];
  for (const id of ids) if (id !== "official_current") generic(L, id, ["tod_benchmark"]);
  chain(L, "TOD five-year output never falls from rail to 10 to 15 to 20 to 30 (county, year, draw)", ids, "tod_benchmark", "le");
  const ix = ids.map(index);
  const fall = (k: "tod_station_area_homes_by_tract" | "tod_station_area_homes_by_county") => {
    const out: string[] = [];
    for (let i = 0; i + 1 < ix.length; i++) for (const [t, h] of Object.entries(ix[i]![k] as Record<string, number>)) {
      const nxt = (ix[i + 1]![k] as Record<string, number>)[t] ?? 0;
      if (nxt < h - 1e-6) out.push(`${t}: ${ids[i]} ${h.toFixed(2)} > ${ids[i + 1]} ${nxt.toFixed(2)}`);
    }
    return out;
  };
  const ft = fall("tod_station_area_homes_by_tract"), fc = fall("tod_station_area_homes_by_county");
  record(L, "station-area homes never fall as headway loosens, by tract", !ft.length, ft.length ? `${ft.length} tracts: ${ft.slice(0, 10).join("; ")}` : `${Object.keys(ix[4]!.tod_station_area_homes_by_tract).length} tracts`);
  record(L, "station-area homes never fall as headway loosens, by county", !fc.length, fc.slice(0, 10).join("; "));
  const st = ix.map((x) => Object.values(x.tod_station_area_homes_by_county as Record<string, number>).reduce((a, b) => a + b, 0));
  record(L, "station-area homes never fall as headway loosens, statewide", st.every((x, i) => i === 0 || x >= st[i - 1]! - 1e-6), st.map((x) => x.toFixed(0)).join(" <= "));
  const over = ix.flatMap((x, i) => Object.entries(x.tod_station_area_homes_by_county as Record<string, number>).filter(([g, h]) => h > (x.county_homes_from_tracts[g] ?? 0) + 1e-6).map(([g]) => `${ids[i]} ${g}`));
  record(L, "station-area homes never exceed county homes", !over.length, over.slice(0, 5).join(", "));
  for (const id of ids.slice(0, 2).concat(ids.slice(3))) same(L, `${id}: other scenarios unchanged`, id, "official_current", others(["tod_benchmark"]));
  const rail = run("f5_tod_stops_rail");
  const tb = scen(rail, "tod_benchmark")!;
  const railFlag = (x: unknown): boolean => !!x && typeof x === "object" && (Object.keys(x as object).includes("tod_rail_only") || Object.values(x as object).some(railFlag));
  record(L, "rail only carries its own label and never the tod_rail_only field", typeof tb.tod_stops?.label === "string" && !railFlag(rail), tb.tod_stops?.label ?? "no label");
  record(L, "Pennsylvania line on every non-official setting", ids.filter((x) => x !== "official_current").every((id) => !!scen(run(id), "tod_benchmark")!.tod_stops?.pennsylvania), "");
  // Published comparison (K10: 0 to 4.5%, median 2.4%, IQR 0 to 4.1%, n 5): implied five-year added homes as a share of
  // station-area homes, at each setting. A failure is a label and a limits line, never a re-tune.
  // Published comparison K10 under the rule; the central value is the P50 (the TOD rate's own central sits in the share).
  // A failure is a label and a limits line on every TOD result, never a re-tune (coordinator ruling, D-387).
  for (const [i, id] of ids.entries()) {
    const homes = Object.values(ix[i]!.tod_station_area_homes_by_county as Record<string, number>).reduce((a, b) => a + b, 0);
    const q = total(run(id), "tod_benchmark"), pc = (x: number) => (100 * x) / homes;
    const c = comparison(pc(q.p50), [pc(q.p10), pc(q.p90)], K10);
    comparisons.push({ key: "K10", lever: L, run: id, quantity: "five-year added homes, % of station-area homes", p10: pc(q.p10), p50: pc(q.p50), p90: pc(q.p90), ...c });
  }
  const k10 = comparisons.filter((c) => c.key === "K10");
  record(L, "published comparison K10 (rule recorded; a failure means the label and limits line)", true, k10.map((c) => `${c.run} ${c.pass ? "passes" : "fails"}: P10 ${c.p10.toFixed(2)}%, P50 ${c.p50.toFixed(2)}%, P90 ${c.p90.toFixed(2)}%${c.pass ? "" : ` (${c.reasons.join("; ")})`}`).join(" | "));
  const lab = ids.every((id) => scen(run(id), "tod_benchmark")!.evidence_label === "disagrees with published evidence: see limits" && !!scen(run(id), "tod_benchmark")!.evidence_limit);
  record(L, "K10 fails, so every TOD result carries the label and the limits line", k10.some((c) => !c.pass) ? lab : true, "");
  if (need(L, "repeat run", ["f5x_repeat_tod_stops_30"])) same(L, "same seed gives identical results (30 minutes, run twice)", "f5_tod_stops_30", "f5x_repeat_tod_stops_30", ["tod_benchmark"]);
}

// ------------------------------------------------------------------------------------------------ B single_stair
{
  const L = "single_stair", ids = ["f5_single_stair_4", "f5_single_stair_5", "f5_single_stair_6"];
  for (const id of ids) {
    generic(L, id, ["single_stair_cost_channel"]);
    const b = run(id).single_stair_scenario;
    const c = b.plausibility_checks_by_draw;
    for (const k of ["non_negative", "lower_story_limit_not_higher", "no_saving_no_homes", "within_ranges", "channel_a_4_le_5_le_6", "pa_whatif_6_equals_mt_sb213", "pa_whatif_4_equals_nh_sb282"]) record(L, `${id}: ${k}`, c[k] === true, String(c[k]));
    record(L, `${id}: headline is the cost channel; the small-lot channel is reported apart`, ["p10", "p50", "p90"].every((k) => b.increment_vs_baseline.five_year_total[k] === b.channels_five_year.cost[k]) && !!b.possible_additional_effect, "");
    record(L, `${id}: other variants are the six statute rows`, (b.other_variants as Json[]).every((o) => !String(o.variant).startsWith("pa_")) && (b.other_variants as Json[]).length === 6, (b.other_variants as Json[]).map((o) => o.variant).join(", "));
    same(L, `${id}: other scenarios unchanged`, id, "official_current", OTHERS_ALL);
  }
  chain(L, "channel A at 4 <= 5 <= 6 stories (county, year, draw)", ids, "single_stair_cost_channel", "le");
}

// ------------------------------------------------------------------------------------------------ C min_lot_size
{
  const L = "min_lot_size", ids = ["f5_min_lot_size_3000", "f5_min_lot_size_5000", "f5_min_lot_size_10000"];
  for (const id of ids) {
    generic(L, id, ["lot_size_cap_total", "lot_size_cap_splits", "lot_size_cap_subdivisions"]);
    const c = run(id).lot_size_cap_scenario.plausibility_checks_by_draw;
    for (const k of ["non_negative", "m2_direction", "smaller_cap_not_lower", "pa_smaller_cap_not_fewer_total", "pa_smaller_cap_not_fewer_splits", "pa_smaller_cap_not_fewer_subdivisions", "pa_split_lots_at_most_lots_twice_the_cap", "pa_split_homes_at_most_lots_times_homes_less_one"]) record(L, `${id}: ${k}`, c[k] === true, String(c[k]));
    record(L, `${id}: other variants are statute rows only`, (run(id).lot_size_cap_scenario.other_variants as Json[]).every((o) => !String(o.variant).startsWith("pa_")), (run(id).lot_size_cap_scenario.other_variants as Json[]).map((o) => o.variant).join(", "));
    same(L, `${id}: other scenarios unchanged`, id, "official_current", OTHERS_ALL);
  }
  for (const n of ["lot_size_cap_total", "lot_size_cap_splits", "lot_size_cap_subdivisions"]) chain(L, `smaller cap never gives fewer homes: ${n} (county, year, draw)`, ids, n, "ge");
  if (need(L, "binding share 0", ["f5x_lsc_binding0"])) {
    const z = cube("f5x_lsc_binding0", "lot_size_cap_splits"), t = cube("f5x_lsc_binding0", "lot_size_cap_total"), s = cube("f5x_lsc_binding0", "lot_size_cap_subdivisions");
    record(L, "binding share 0 gives zero split homes", z ? allZero(z).pass : false, z ? allZero(z).detail : "missing");
    record(L, "binding share 0: total equals the subdivision channel", !!(t && s) && equal(t!, s!).pass, t && s ? equal(t, s).detail : "missing");
  }
}

// ------------------------------------------------------------------------------------------------ D reach_population
{
  const L = "reach_population";
  for (const [base, names] of [["current", ["missing_middle_benchmark", "parking_benchmark", "fee_benchmark", "adu_benchmark"]], ["hb2186", ["adu_all_types", "adu_benchmark"]], ["sb1346", ["adu_all_types", "adu_benchmark"]], ["hb2185", ["missing_middle_benchmark"]]] as const) {
    // freeze-5: HB 2185's official run is its 602(d) reading, so its population chain starts at the statewide what-if run
    const off = base === "current" ? "official_current" : base === "hb2185" ? "f5_reach_statewide_hb2185" : `official_${base}`;
    const ids = [off, `f5_reach_5000_${base}`, `f5_reach_10000_${base}`, `f5_reach_20000_${base}`];
    if (!need(L, `${base}: reach runs`, ids)) continue;
    for (const id of ids.slice(1)) generic(L, id, [...names]);
    for (const n of names) chain(L, `${base}: ${n} non-increasing from statewide to 5,000 to 10,000 to 20,000 (county, year, draw)`, ids, n, "ge");
    same(L, `${base}: TOD unchanged at 20,000 (not split by place)`, `f5_reach_20000_${base}`, off, ["tod_benchmark"]);
  }
  if (need(L, "threshold above Philadelphia's population", ["f5x_reach_2000000_current"])) for (const n of ["missing_middle_benchmark", "parking_benchmark", "fee_benchmark", "adu_benchmark"]) {
    const c = cube("f5x_reach_2000000_current", n); const r = c ? allZero(c) : { pass: false, detail: "missing" };
    record(L, `threshold above Philadelphia's population gives 0: ${n}`, r.pass, r.detail);
  }
  if (need(L, "nesting with --exclude-places", ["f5x_reach_10000_sb1346", "official_sb1346"])) {
    const a = run("f5x_reach_10000_sb1346").excluded_places.counties as Record<string, Json>, b = run("official_sb1346").excluded_places.counties as Record<string, Json>;
    const bad = Object.entries(b).filter(([g, x]) => (a[g]?.lots_reached ?? 1) > x.lots_reached + 1e-9).map(([g]) => g);
    record(L, "with --exclude-places, each county's reach is at most the place-only reach (nesting)", !bad.length, bad.join(", ") || `${Object.keys(b).length} counties with places`);
  }
  if (need(L, "hb2185 district share", ["official_hb2185", "f5x_reach_hb2185_ds0p5_hb2185", "f5_reach_statewide_hb2185"])) {
    const t0 = run("official_hb2185").excluded_places.reach_population.counties as Record<string, Json>;
    const t5 = run("f5x_reach_hb2185_ds0p5_hb2185").excluded_places.reach_population.counties as Record<string, Json>;
    const half = Object.entries(t0).filter(([g, x]) => Math.abs((1 - t5[g]!.lots_reached_2_or_more) - 0.5 * (1 - x.lots_reached_2_or_more)) > 2e-4).map(([g]) => g);
    record(L, "hb2185 at district share 0.5: each county's excluded lot share is half that at 0 (2-home tier, 4-decimal records)", !half.length, half.slice(0, 5).join(", "));
    for (const id of ["official_hb2185", "f5x_reach_hb2185_ds0p5_hb2185"]) { generic(L, id, ["missing_middle_benchmark"]); same(L, `${id}: other scenarios unchanged (602(d) acts on missing middle only)`, id, "f5_reach_statewide_hb2185", others(["missing_middle_benchmark"])); }
    generic(L, "f5_reach_statewide_hb2185", ["missing_middle_benchmark"]);
    chain(L, "hb2185: district share 0.5 never below share 0 (county, year, draw)", ["official_hb2185", "f5x_reach_hb2185_ds0p5_hb2185"], "missing_middle_benchmark", "le");
    chain(L, "hb2185: the 602(d) reading never above the statewide reading (county, year, draw)", ["official_hb2185", "f5_reach_statewide_hb2185"], "missing_middle_benchmark", "le");
    // freeze-5: each tier's excluded county parts are recorded and nested (tier 4 leaves out the most)
    const byTier = run("official_hb2185").excluded_places.reach_population.excluded_county_subdivisions_by_tier as Record<string, string[]> | undefined;
    const sub = (a: string[], b: string[]) => { const B = new Set(b); return a.every((x) => B.has(x)); };
    record(L, "hb2185: excluded county parts recorded for each tier, tier 2 inside tier 3 inside tier 4", !!byTier && sub(byTier["2"]!, byTier["3"]!) && sub(byTier["3"]!, byTier["4"]!) && byTier["4"]!.every((x) => /^\d{10}$/.test(x)),
      byTier ? `tier 4 ${byTier["4"]!.length}, tier 3 ${byTier["3"]!.length}, tier 2 ${byTier["2"]!.length} county parts` : "not recorded");
  }
  // District check 6: the districts whose 2020 populated blocks all lie in excluded municipalities (from the frozen
  // block to county-subdivision map and the block assignment) must be exactly the run's districts_not_reached.
  const districtsWhollyExcluded = async (codes: Set<string>, munis = false) => {
    const { parquetReadObjects, asyncBufferFromFile } = await import("hyparquet");
    const bc = await parquetReadObjects({ file: await asyncBufferFromFile("data/frozen/census_cousub_reach/block_cousub_pa.parquet") }) as { block: string; cousub: string }[];
    const cousubOf = new Map(bc.map((r) => [r.block, r.block.slice(0, 5) + r.cousub]));
    const rows = await parquetReadObjects({ file: await asyncBufferFromFile("data/processed/districts/sld_block_assignment.parquet"), columns: ["block", "state_fips", "pop", "sldu_district", "sldl_district"] }) as { block: string; state_fips: string; pop: number | bigint; sldu_district: string | null; sldl_district: string | null }[];
    const out: Record<"lower" | "upper", Set<string>> = { lower: new Set(), upper: new Set() };
    for (const [ch, col] of [["upper", "sldu_district"], ["lower", "sldl_district"]] as const) {
      const all = new Map<string, boolean>();
      for (const r of rows) {
        if (r.state_fips !== "42" || !(Number(r.pop) > 0) || !r[col]) continue;
        const cs = cousubOf.get(r.block) ?? "";
        const inside = munis ? codes.has(cs.slice(0, 2) + cs.slice(5)) : codes.has(cs);
        all.set(r[col]!, (all.get(r[col]!) ?? true) && inside);
      }
      for (const [d, w] of all) if (w) out[ch].add(d);
    }
    return out;
  };
  for (const [id, scenarios, codesOf] of [["f5_reach_20000_current", ["missing_middle_benchmark", "parking_benchmark", "fee_benchmark", "adu_benchmark"], (d: Json) => d.excluded_places.reach_population.excluded_county_subdivisions as string[]],
    ["official_hb2185", ["missing_middle_benchmark"], (d: Json) => d.district_increments.hb2185_tiers_district_excluded_county_subdivisions as string[]]] as const) {
    if (!need(L, `${id}: districts wholly outside the reach`, [id])) continue;
    const d = run(id), codes = codesOf(d);
    if (!codes) { record(L, `${id}: districts wholly in excluded municipalities equal districts_not_reached`, false, "the run lists no excluded county subdivisions"); continue; }
    const want = await districtsWhollyExcluded(new Set(codes));
    const nr = d.district_increments.checks.districts_not_reached as Record<string, string[]>;
    for (const s of scenarios) for (const ch of ["lower", "upper"] as const) {
      const got = new Set(nr[`${ch}:${s}`] ?? []), w = want[ch];
      const missing = [...w].filter((x) => !got.has(x)), extra = [...got].filter((x) => !w.has(x));
      record(L, `${id}: ${ch} districts wholly in excluded municipalities = districts_not_reached, ${s}`, !missing.length && !extra.length, `${w.size} expected${missing.length ? `; not listed: ${missing.slice(0, 8).join(", ")}` : ""}${extra.length ? `; listed but not wholly excluded: ${extra.slice(0, 8).join(", ")}` : ""}`);
    }
  }
  if (need(L, "counties example", ["f5x_reach_counties_example_current"])) generic(L, "f5x_reach_counties_example_current", ["missing_middle_benchmark"]);

  // ---------------------------------------------------------------------------------------------- D-388 opt_out (I.md)
  const O = "opt_out", OPT_SC: Record<string, string[]> = { current: ["missing_middle_benchmark", "parking_benchmark", "fee_benchmark", "adu_benchmark"], hb2186: ["adu_all_types", "adu_benchmark"], sb1346: ["adu_all_types", "adu_benchmark"], hb2185: ["missing_middle_benchmark"], hb2185sw: ["missing_middle_benchmark"] };
  const offOf = (b: string) => (b === "current" ? "official_current" : b === "hb2185sw" ? "f5_reach_statewide_hb2185" : `official_${b}`);
  for (const [b, names] of Object.entries(OPT_SC)) for (const m of ["no_floor", "floor"]) for (const sd of [1, 2, 3]) {
    const ids = [offOf(b), ...["0p25", "0p5", "0p7"].map((x) => `f5_opt_${m}_${x}_s${sd}_${b}`)];
    if (!need(O, `${b} ${m} seed ${sd}: share runs`, ids)) continue;
    for (const id of ids.slice(1)) {
      generic(O, id, names);
      const o = run(id).excluded_places?.opt_out;
      record(O, `${id}: label, disclosure, bias and the seed recorded`, o?.label === "assumption-driven: shows direction, not size" && typeof o?.disclosure === "string" && o?.bias === "unknown" && o?.selection_seed === sd, `seed ${o?.selection_seed}, ${o?.municipalities_opted_out} towns, share taken ${o?.share_taken}`);
      same(O, `${id}: TOD unchanged (not split by place)`, id, offOf(b), ["tod_benchmark"]);
    }
    for (const n of names) chain(O, `${b} ${m} seed ${sd}: ${n} non-increasing in the share 0 to 0.25 to 0.5 to 0.7 (county, year, draw)`, ids, n, "ge");
  }
  for (const [b, names] of Object.entries(OPT_SC)) for (const x of ["0p25", "0p5", "0p7"]) {
    const a = `f5_opt_no_floor_${x}_s1_${b}`, f = `f5_opt_floor_${x}_s1_${b}`;
    if (need(O, `${b} ${x}: floor pair`, [a, f])) for (const n of names) { const r = order(cube(a, n)!, cube(f, n)!, "le"); record(O, `${b} share ${x}: no floor <= floor, ${n}`, r.pass, r.detail); }
  }
  if (need(O, "share 0", ["f5x_opt_floor_0_current", "official_current"])) same(O, "share 0 equals no opt-out exactly", "f5x_opt_floor_0_current", "official_current", OTHERS_ALL);
  // freeze-5 (D-396 Minor 1): the opt-out on HB 2185's 602(d) reading, four checks
  if (need(O, "share 0 on the 602(d) reading", ["f5x_opt_floor_0_hb2185", "official_hb2185"])) same(O, "602(d) reading: share 0 equals no opt-out exactly", "f5x_opt_floor_0_hb2185", "official_hb2185", OTHERS_ALL);
  {
    const ids = ["no_floor", "floor"].flatMap((m) => ["0p125", "0p25", "0p375", "0p5", "0p7"].flatMap((x) => [1, 2, 3].map((sd) => `f5_opt_${m}_${x}_s${sd}_hb2185`)));
    if (need(O, "602(d) reading: opt-out runs", ["official_hb2185", ...ids])) {
      const t0 = run("official_hb2185").excluded_places.reach_population.counties as Record<string, Json>;
      const nest: string[] = [], above: string[] = [], dist: string[] = [], rec: string[] = [];
      for (const id of ids) {
        const d = run(id), t = d.excluded_places.reach_population?.counties as Record<string, Json> | undefined;
        if (!t || !d.excluded_places.opt_out?.hb2185_602d) { rec.push(id); continue; }
        for (const [g, x] of Object.entries(t)) {
          if (!(x.lots_reached_4 <= x.lots_reached_3_or_more + 1e-4 && x.lots_reached_3_or_more <= x.lots_reached_2_or_more + 1e-4)) nest.push(`${id} ${g}`);
          for (const k of ["lots_reached_4", "lots_reached_3_or_more", "lots_reached_2_or_more"]) if (x[k] > t0[g]![k] + 1e-4) above.push(`${id} ${g} ${k}`);
        }
        const sums = d.district_increments.checks.districts_sum_to_state_per_draw as Record<string, boolean>;
        const bad = Object.entries(sums).filter(([, ok]) => !ok).map(([k]) => k);
        if (bad.length || !Object.keys(sums).some((k) => k.endsWith(":missing_middle_benchmark"))) dist.push(`${id}: ${bad.join(", ") || "no missing-middle district identity"}`);
      }
      record(O, "602(d) reading with an opt-out: the opt-out record and its 602(d) disclosure in every run", !rec.length, rec.slice(0, 5).join(", "));
      record(O, "602(d) reading with an opt-out: tiers stay nested (4 inside 3 inside 2) in every county of every run", !nest.length, nest.slice(0, 5).join(", "));
      record(O, "602(d) reading with an opt-out: no tier reaches more lots than the reading alone", !above.length, above.slice(0, 5).join(", "));
      record(O, "602(d) reading with an opt-out: districts add to the state draw by draw in every scenario (missing middle's tier split included)", !dist.length, dist.slice(0, 5).join("; "));
    }
  }
  if (need(O, "floor credit 0", ["f5x_opt_floor0_current", "f5_opt_no_floor_0p25_s1_current"])) same(O, "a floor of 0 equals no floor (share 0.25, seed 1)", "f5x_opt_floor0_current", "f5_opt_no_floor_0p25_s1_current", OPT_SC.current!);
  if (need(O, "share 1", ["f5x_opt_no_floor_1_current"])) {
    for (const n of OPT_SC.current!) { const c = cube("f5x_opt_no_floor_1_current", n); const r = c ? allZero(c) : { pass: false, detail: "missing" }; record(O, `share 1 with no floor gives 0: ${n} (every county, year and draw)`, r.pass, r.detail); }
    const d = run("f5x_opt_no_floor_1_current"); const bad: string[] = [];
    for (const side of ["lower", "upper"]) for (const row of d.district_increments[side] as Json[]) for (const s of OPT_SC.current!) { const h = row.homes_added_five_year?.[s]; if (h && (h.homes_added_five_year?.p90 ?? 0) > 0) bad.push(`${side} ${row.district} ${s}`); }
    record(O, "share 1 with no floor gives 0 in every district", !bad.length, bad.slice(0, 5).join(", "));
  }
  for (const id of ["f5x_opt_weight1_current", "f5x_opt_weight4_current", "f5x_opt_floor0p5_current", "f5x_opt_reach10000_current"]) if (need(O, `${id} sensitivity`, [id])) generic(O, id, OPT_SC.current!);
  for (const x of ["0p25", "0p5", "0p7"]) {
    const id = `f5_opt_floor_${x}_s1_sb1346`;
    if (!need(O, `${id}: nesting`, [id, "official_sb1346"])) continue;
    const a = run(id).excluded_places.counties as Record<string, Json>, b = run("official_sb1346").excluded_places.counties as Record<string, Json>;
    const bad = Object.entries(b).filter(([g, v]) => (a[g]?.lots_reached ?? 1) > v.lots_reached + 1e-9).map(([g]) => g);
    const ppp = (run(id).excluded_places.opt_out.opted_out_municipalities as string[]).filter((m) => m === "4260000" || m === "4261000");
    record(O, `${id}: each county's reach at most the place-only reach, and Philadelphia and Pittsburgh never opt out`, !bad.length && !ppp.length, `${bad.join(", ")} ${ppp.join(", ")}`);
  }
  // check 8: at no floor, districts wholly in opted-out towns get 0 (= districts_not_reached); at a floor they get homes
  for (const [id, floor] of [["f5_opt_no_floor_0p5_s1_current", false], ["f5_opt_floor_0p5_s1_current", true]] as const) {
    if (!need(O, `${id}: districts`, [id])) continue;
    const d = run(id), munis = new Set(d.excluded_places.opt_out.opted_out_municipalities as string[]);
    const want = await districtsWhollyExcluded(munis, true);
    const nr = d.district_increments.checks.districts_not_reached as Record<string, string[]>;
    for (const s of OPT_SC.current!) for (const ch of ["lower", "upper"] as const) {
      const got = new Set(nr[`${ch}:${s}`] ?? []), w = want[ch];
      if (!floor) {
        // I.md check 8, strict (restored under D-396 M5): the run's districts_not_reached equals the districts wholly in
        // opted-out towns, plus those the official run already does not reach for this scenario, and each shows 0 homes.
        // It first failed for parking and fees: cli/district-increments.ts left float residue in an emptied component's
        // mass and read reached from the county parts; both are fixed there.
        const homes = (dd: string) => (d.district_increments[ch] as Json[]).find((x) => x.district === dd)?.homes_added_five_year?.[s]?.homes_added_five_year as Q | undefined;
        const nonzero = [...w].filter((x) => { const q = homes(x); return !q || q.p10 !== 0 || q.p50 !== 0 || q.p90 !== 0; });
        const offNr = new Set((run("official_current").district_increments.checks.districts_not_reached as Record<string, string[]>)[`${ch}:${s}`] ?? []);
        const expect = new Set([...w, ...offNr]);
        const extra = [...got].filter((x) => !expect.has(x));
        const missing = [...expect].filter((x) => !got.has(x));
        record(O, `${id}: ${ch} districts not reached = districts wholly in opted-out towns (plus those the official run does not reach), each at 0 homes, ${s}`, !nonzero.length && !extra.length && !missing.length, `${w.size} such districts${nonzero.length ? `; with homes: ${nonzero.slice(0, 6).join(", ")}` : ""}${extra.length ? `; listed not reached for no reason: ${extra.slice(0, 6).join(", ")}` : ""}${missing.length ? `; flagged reached: ${missing.join(", ")}` : ""}`);
      }
      else { const zero = [...w].filter((x) => got.has(x)); record(O, `${id}: ${ch} districts wholly in opted-out towns still get homes at a floor, ${s}`, !zero.length, `${w.size} such districts${zero.length ? `; at 0: ${zero.slice(0, 6).join(", ")}` : ""}`); }
    }
  }
}

// ------------------------------------------------------------------------------------------------ E by_right, design_standards
{
  const L = "by_right / design_standards";
  // The middle runs also serve HB 2186's detached ADUs (no ADU flags); every base checks both ADU and missing middle.
  const bases: [string, string, string[]][] = [["middle", "official_current", ["missing_middle_benchmark", "adu_benchmark"]], ["hb2185", "official_hb2185", ["missing_middle_benchmark", "adu_benchmark"]],
    ["sb1346_detached", "official_sb1346", ["adu_benchmark", "missing_middle_benchmark"]]];
  for (const [base, off, names] of bases) {
    const odds = ["0p5", "0p6", "0p7", "0p8", "0p875", "0p95"].map((o) => `f5_hearing_${o}_${base}`);
    const prem = ["0", "0p02", "0p035", "0p05", "0p08"].map((x) => `f5_local_review_${x}_${base}`);
    if (!need(L, `${base}: process runs`, [off, ...odds, ...prem])) continue;
    for (const id of [...odds, ...prem]) generic(L, id, names);
    for (const n of names) {
      for (const id of odds) { const r = order(cube(id, n)!, cube(off, n)!, "le"); record(L, `${id}: hearing <= by right, ${n}`, r.pass, r.detail); }
      for (const id of prem) { const r = order(cube(id, n)!, cube(off, n)!, "le"); record(L, `${id}: local review <= objective, ${n}`, r.pass, r.detail); }
      chain(L, `${base}: non-decreasing in the odds 0.5 to 0.95, ${n}`, odds, n, "le");
      chain(L, `${base}: non-increasing in the premium 0 to 0.08, ${n}`, prem, n, "ge");
    }
    // The flags act on every ADU and missing-middle scenario of a run (E.md), so only parking, TOD and fees must stay.
    // (As first written this list also held missing middle for the detached-ADU bases; corrected to the lever's scope.)
    const keep = ["parking_benchmark", "tod_benchmark", "fee_benchmark"];
    same(L, `${base}: other scenarios unchanged (hearing 0.8)`, `f5_hearing_0p8_${base}`, off, keep);
    if (names.includes("adu_benchmark")) for (const id of [`f5_hearing_0p8_${base}`, `f5_local_review_0p05_${base}`]) {
      const a = scen(run(id), "adu_benchmark")!.current_law_alone_five_year, b = scen(run(off), "adu_benchmark")!.current_law_alone_five_year;
      record(L, `${id}: current-law ADUs identical to the official run`, JSON.stringify(a) === JSON.stringify(b), `${JSON.stringify(a)} vs ${JSON.stringify(b)}`);
    }
  }
  if (need(L, "neutral hearing (middle)", ["f5x_hearing_neutral_middle"])) same(L, "odds 1, extra months 0, deterrence 0 equals by right (middle and detached ADUs)", "f5x_hearing_neutral_middle", "official_current", ["missing_middle_benchmark", "adu_benchmark"]);
  if (need(L, "neutral hearing (HB 2185)", ["f5x_hearing_neutral_hb2185"])) same(L, "odds 1, extra months 0, deterrence 0 equals by right (HB 2185)", "f5x_hearing_neutral_hb2185", "official_hb2185", ["missing_middle_benchmark"]);
  if (need(L, "neutral review (middle)", ["f5x_review_neutral_middle"])) same(L, "local review with premium 0 and time share 0 equals objective (middle and detached ADUs)", "f5x_review_neutral_middle", "official_current", ["missing_middle_benchmark", "adu_benchmark"]);
  if (need(L, "neutral review (HB 2185)", ["f5x_review_neutral_hb2185"])) same(L, "local review with premium 0 and time share 0 equals objective (HB 2185)", "f5x_review_neutral_hb2185", "official_hb2185", ["missing_middle_benchmark"]);
  // E check 5: the E-083 covered draws (SB 1346's clock run) identical to the official run under either lever
  for (const id of ["f5_hearing_0p8_sb1346_detached", "f5_local_review_0p05_sb1346_detached"]) if (need(L, `${id}: covered draws`, [id, "official_sb1346"])) {
    const a = cube(id, "adu_covered"), b = cube("official_sb1346", "adu_covered");
    record(L, `${id}: E-083 covered ADU draws identical to the official run`, !!(a && b) && equal(a!, b!).pass, a && b ? equal(a, b).detail : "covered draws missing");
  }
  if (need(L, "repeat run", ["f5x_repeat_hearing_0p7_middle"])) same(L, "same seed gives identical results (hearing 0.7, run twice)", "f5_hearing_0p7_middle", "f5x_repeat_hearing_0p7_middle", ["missing_middle_benchmark", "adu_benchmark"]);
}

// ------------------------------------------------------------------------------------------------ F setbacks, max_stories
{
  const L = "setbacks";
  for (const b of ["hb2186", "sb1346"]) {
    const ids = [`official_${b}`, `f5_setbacks_bill_4ft_${b}`, `f5_setbacks_none_${b}`];
    for (const id of ids.slice(1)) { generic(L, id, ["adu_all_types", "adu_benchmark"]); same(L, `${id}: other scenarios unchanged`, id, `official_${b}`, ["missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]); }
    for (const n of ["adu_all_types", "adu_benchmark"]) chain(L, `${b}: local <= bill 4 ft <= none, ${n} (county, year, draw)`, ids, n, "le");
    const ref = ids.map((id) => run(id).lever_settings?.california_reference_room_share);
    record(L, `${b}: California's reference room share equal in every setting`, ref.every((x) => x !== undefined && x === ref[0]), ref.join(", "));
    for (const id of ids.slice(1)) { const c = scen(run(id), "adu_benchmark")!.setbacks?.checks; record(L, `${id}: room share x g never above 1`, c?.room_share_times_g_at_most_1 === true, String(c?.room_share_times_g_at_most_1)); }
  }
  const M = "max_stories";
  for (const b of ["middle", "hb2185"]) {
    const off = b === "middle" ? "official_current" : "official_hb2185";
    const ids = [`f5_max_stories_1_${b}`, `f5_max_stories_2_${b}`, off, `f5_max_stories_4_${b}`];
    for (const id of [ids[0]!, ids[1]!, ids[3]!]) { generic(M, id, ["missing_middle_benchmark"]); same(M, `${id}: ADU, TOD, parking and fees unchanged`, id, off, ["adu_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]); }
    chain(M, `${b}: missing-middle homes non-decreasing in stories 1 <= 2 <= 3 <= 4 (county, year, draw; mandatory)`, ids, "missing_middle_benchmark", "le");
    const ms = scen(run(`f5_max_stories_4_${b}`), "missing_middle_benchmark")!.max_stories;
    record(M, `${b}: taller form's cost factor above 1 and share of projects using the height in [0, 1]`, ms?.taller_form_cost_factor?.p10 >= 1 && Object.values(ms?.share_of_projects_using_the_extra_height_by_density_class ?? {}).every((q: any) => q.p10 >= 0 && q.p90 <= 1), JSON.stringify(ms?.taller_form_cost_factor));
    for (const n of [1, 2, 4]) {
      const c = scen(run(`f5_max_stories_${n}_${b}`), "missing_middle_benchmark")!.max_stories?.checks ?? {};
      for (const k of ["taller_form_cost_factor_exact", "homes_per_project_at_most_max_units", "homes_per_project_non_decreasing_1_to_4"]) record(M, `f5_max_stories_${n}_${b}: ${k}`, c[k] === true, String(c[k]));
    }
    const ms2 = scen(run(`f5_max_stories_2_${b}`), "missing_middle_benchmark")!.max_stories;
    record(M, `${b}: no cost factor or share at 3 stories or fewer`, !ms2?.taller_form_cost_factor, "");
  }
  if (need(M, "3 stories with the 602(d) tiers", ["f5x_max_stories_3_hb2185", "official_hb2185"])) same(M, "602(d) tiers: 3 stories (official) equals the tiers alone", "f5x_max_stories_3_hb2185", "official_hb2185", OTHERS_ALL);
  if (need(M, "repeat run", ["f5x_repeat_max_stories_4_middle"])) same(M, "same seed gives identical results (4 stories, run twice)", "f5_max_stories_4_middle", "f5x_repeat_max_stories_4_middle", ["missing_middle_benchmark"]);
}

// ------------------------------------------------------------------------------------------------ G parking_per_home
{
  const L = "parking_per_home";
  const p = ["official_current", "f5_parking_cap_0p5_parking", "f5_parking_cap_1_parking", "f5_parking_cap_2_parking"];
  const h = ["official_hb2185", "f5_parking_cap_0p5_hb2185", "f5_parking_cap_1_hb2185", "f5_parking_cap_2_hb2185"];
  for (const id of p.slice(1)) { generic(L, id, ["parking_benchmark"]); same(L, `${id}: other scenarios unchanged`, id, "official_current", others(["parking_benchmark"])); }
  for (const id of h.slice(1)) { generic(L, id, ["missing_middle_benchmark"]); same(L, `${id}: other scenarios unchanged`, id, "official_hb2185", others(["missing_middle_benchmark", "parking_benchmark"])); }
  const z = allZero(cube("f5_parking_cap_2_parking", "parking_benchmark")!);
  record(L, "cap 2 gives 0 parking homes in every county, year and draw", z.pass, z.detail);
  if (need(L, "minimums-kept run", ["f5x_hb2185_required_tiers"])) same(L, "cap 2 on the HB 2185 market-parking run equals the minimums-kept run (602(d) reading)", "f5_parking_cap_2_hb2185", "f5x_hb2185_required_tiers", ["missing_middle_benchmark"]);
  chain(L, "parking homes non-increasing in the cap 0 >= 0.5 >= 1 >= 2 (county, year, draw)", p, "parking_benchmark", "ge");
  chain(L, "HB 2185 missing middle non-increasing in the cap (county, year, draw)", h, "missing_middle_benchmark", "ge");
  const sp = p.map((id) => { const s = scen(run(id), "parking_benchmark")!; return { id, built: s.spaces_built_anyway_per_home, req: s.spaces_required_per_home }; });
  const rises = sp.every((x, i) => i === 0 || x.built.p50 >= sp[i - 1]!.built.p50 - 1e-9) && JSON.stringify(sp[3]!.built) === JSON.stringify(sp[3]!.req);
  record(L, "spaces built anyway rise with the cap and reach the requirement at 2", rises, sp.map((x) => `${x.id} ${x.built.p50}`).join("; "));
  const lab = [...p, ...h].every((id) => scen(run(id), "parking_benchmark")!.evidence_label === "disagrees with published evidence: see limits") && h.every((id) => scen(run(id), "missing_middle_benchmark")!.evidence_label);
  record(L, "the disagrees-with-evidence label on the parking benchmark and the market-parking runs", lab, "");
}

// ------------------------------------------------------------------------------------------------ H adu_per_lot, owner_occupancy
{
  const L = "adu_per_lot / owner_occupancy";
  for (const b of ["hb2186", "sb1346"]) {
    const off = `official_${b}`;
    for (const id of [`f5_adu_per_lot_0_${b}`, `f5_adu_per_lot_2_${b}`, `f5_owner_may_require_${b}`]) { generic(L, id, ["adu_all_types", "adu_benchmark"]); same(L, `${id}: non-ADU scenarios unchanged`, id, off, ["missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]); }
    for (const n of ["adu_all_types", "adu_benchmark"]) {
      const z = allZero(cube(`f5_adu_per_lot_0_${b}`, n)!); record(L, `${b}: setting 0 gives 0 ADUs, ${n}`, z.pass, z.detail);
      const two = order(cube(`f5_adu_per_lot_2_${b}`, n)!, cube(off, n)!, "ge"); record(L, `${b}: setting 2 >= setting 1, ${n}`, two.pass, two.detail);
      const ow = order(cube(`f5_owner_may_require_${b}`, n)!, cube(off, n)!, "le"); record(L, `${b}: towns may require <= barred, ${n}`, ow.pass, ow.detail);
    }
    const p2 = run(`f5_adu_per_lot_2_${b}`).adu_all_types_scenario.parts_standalone, p1 = run(off).adu_all_types_scenario.parts_standalone;
    const conv = Object.keys(p1).filter((k) => /conversion/.test(k));
    record(L, `${b}: conversions at setting 2 equal setting 1's (they cannot repeat on a lot)`, conv.length > 0 && conv.every((k) => JSON.stringify(p1[k]) === JSON.stringify(p2[k])), conv.map((k) => `${k} ${JSON.stringify(p2[k])}`).join("; "));
  }
  for (const b of ["hb2186", "sb1346"]) {
    const c = run(`f5_adu_per_lot_2_${b}`).adu_all_types_scenario ? scen(run(`f5_adu_per_lot_2_${b}`), "adu_benchmark")!.adu_rules?.checks : undefined;
    for (const k of ["detached_and_attached_at_most_2_x_lots_with_room", "conversions_at_most_eligible_lots"]) record(L, `${b}: ${k}`, c?.[k] === true, String(c?.[k]));
    const law = (id: string) => scen(run(id), "adu_benchmark")!.current_law_alone_five_year;
    record(L, `${b}: setting 0 keeps current-law ADUs at setting 1's`, JSON.stringify(law(`f5_adu_per_lot_0_${b}`)) === JSON.stringify(law(`official_${b}`)), `${JSON.stringify(law(`f5_adu_per_lot_0_${b}`))} vs ${JSON.stringify(law(`official_${b}`))}`);
  }
  if (need(L, "second-unit rate 0", ["f5x_adu2_rate0_hb2186"])) same(L, "setting 2 with second-unit rate 0 equals setting 1", "f5x_adu2_rate0_hb2186", "official_hb2186", ["adu_all_types", "adu_benchmark"]);
  if (need(L, "California share 1", ["f5x_adu2_ca1_hb2186"])) same(L, "setting 2 with California's second-unit share 1 equals setting 1", "f5x_adu2_ca1_hb2186", "official_hb2186", ["adu_all_types", "adu_benchmark"]);
  if (need(L, "adopting share 0", ["f5x_owner_adopt0_hb2186"])) same(L, "may require with adopting share 0 equals barred", "f5x_owner_adopt0_hb2186", "official_hb2186", ["adu_all_types", "adu_benchmark"]);
}

// ------------------------------------------------------------------------------------------------ fee_amount
{
  const L = "fee_amount";
  const ids = ["f5_fee_amount_0", "f5_fee_amount_10000", "f5_fee_amount_25000", "f5_fee_amount_37500", "official_current", "f5_fee_amount_62500", "f5_fee_amount_75000", "f5_fee_amount_87500", "f5_fee_amount_100000"];
  for (const id of ids) if (id !== "official_current") { generic(L, id, ["fee_benchmark"]); same(L, `${id}: other scenarios unchanged`, id, "official_current", others(["fee_benchmark"])); }
  const z = allZero(cube("f5_fee_amount_0", "fee_benchmark")!); record(L, "$0 gives zero increment", z.pass, z.detail);
  // Published comparison K1 (short run) at each grid setting: the implied output response per 1% cost cut, under the
  // rule (central: the run's central-input value; band: P10 to P90 over the draws). $0 has no cut, so nothing to compare.
  for (const id of ids.filter((x) => x !== "f5_fee_amount_0")) {
    const f = scen(run(id), "fee_benchmark")!;
    const band = f.implied_output_response_per_1pct_cost_cut, central = f.central_input_diagnostics?.implied_output_response_per_1pct_cost_cut;
    if (!band || central === undefined) { record(L, `${id}: K1 inputs present`, false, "no implied response in the run"); continue; }
    const c = comparison(central, [band.p10, band.p90], K1);
    comparisons.push({ key: "K1", lever: L, run: id, quantity: "% more homes per 1% cut in development cost", central, p10: band.p10, p50: band.p50, p90: band.p90, ...c });
  }
  const k1 = comparisons.filter((c) => c.key === "K1");
  record(L, "published comparison K1 at each grid setting (rule recorded; sets the lever's evidence label)", true, k1.map((c) => `${c.run} ${c.pass ? "passes" : "fails"}: central ${c.central}, band ${c.p10} to ${c.p90}${c.pass ? "" : ` (${c.reasons.join("; ")})`}`).join(" | "));
  chain(L, "non-decreasing in the fee level at the official cut share (county, year, draw)", ids, "fee_benchmark", "le");
}

// ------------------------------------------------------------------------------------------------ emulator thresholds
// Held-out settings: the straight line between the two nearest stored settings against the full run. Statewide: P10,
// P50 and P90 within one tenth of the statewide P10 to P90 width; counties: P50 within one fifth of the county's width
// where the county's P90 exceeds 10 homes.
const emulator: Json[] = [];
function emu(lever: string, scenario: string, lo: [string, number], hi: [string, number], held: [string, number]) {
  const q = (id: string) => total(run(id), scenario);
  const t = (held[1] - lo[1]) / (hi[1] - lo[1]);
  const est = (["p10", "p50", "p90"] as const).map((k) => q(lo[0])[k] + (q(hi[0])[k] - q(lo[0])[k]) * t);
  const full = q(held[0]);
  const width = full.p90 - full.p10;
  const stateErr = (["p10", "p50", "p90"] as const).map((k, i) => Math.abs(est[i]! - full[k]));
  const statePass = stateErr.every((e) => e <= 0.1 * width + 1e-9);
  const cs = (id: string) => Object.fromEntries((scen(run(id), scenario)!.counties as Json[]).map((c) => [c.geoid, c.five_year_total as Q]));
  const L0 = cs(lo[0]), H0 = cs(hi[0]), F0 = cs(held[0]);
  const countyFails = Object.entries(F0).filter(([g, f]) => f.p90 > 10 && Math.abs(L0[g]!.p50 + (H0[g]!.p50 - L0[g]!.p50) * t - f.p50) > 0.2 * (f.p90 - f.p10) + 1e-9).map(([g]) => g);
  emulator.push({ lever, scenario, held_out: held[0], value: held[1], between: [lo[0], hi[0]], state_full: full, state_estimate: est.map((x) => Math.round(x)), state_abs_error: stateErr.map((x) => Math.round(x)), state_threshold: Math.round(0.1 * width), state_pass: statePass, counties_failing: countyFails, pass: statePass && !countyFails.length });
}
for (const [base, n] of [["middle", "missing_middle_benchmark"], ["hb2185", "missing_middle_benchmark"], ["middle", "adu_benchmark"], ["sb1346_detached", "adu_benchmark"]] as const) {
  emu("relief_odds", n, [`f5_hearing_0p5_${base}`, 0.5], [`f5_hearing_0p7_${base}`, 0.7], [`f5_hearing_0p6_${base}`, 0.6]);
  emu("relief_odds", n, [`f5_hearing_0p8_${base}`, 0.8], [`f5_hearing_0p95_${base}`, 0.95], [`f5_hearing_0p875_${base}`, 0.875]);
  emu("design_premium", n, [`f5_local_review_0p02_${base}`, 0.02], [`f5_local_review_0p05_${base}`, 0.05], [`f5_local_review_0p035_${base}`, 0.035]);
}
for (const [b, n] of [["current", "missing_middle_benchmark"], ["hb2186", "adu_all_types"], ["sb1346", "adu_all_types"], ["hb2185", "missing_middle_benchmark"], ["hb2185sw", "missing_middle_benchmark"]] as const) for (const m of ["no_floor", "floor"]) {
  emu("opt_out_share", n, [b === "current" ? "official_current" : b === "hb2185sw" ? "f5_reach_statewide_hb2185" : `official_${b}`, 0], [`f5_opt_${m}_0p25_s1_${b}`, 0.25], [`f5_opt_${m}_0p125_s1_${b}`, 0.125]);
  emu("opt_out_share", n, [`f5_opt_${m}_0p25_s1_${b}`, 0.25], [`f5_opt_${m}_0p5_s1_${b}`, 0.5], [`f5_opt_${m}_0p375_s1_${b}`, 0.375]);
}
emu("fee_amount", "fee_benchmark", ["f5_fee_amount_25000", 25000], ["official_current", 50000], ["f5_fee_amount_37500", 37500]);
emu("fee_amount", "fee_benchmark", ["official_current", 50000], ["f5_fee_amount_75000", 75000], ["f5_fee_amount_62500", 62500]);
emu("fee_amount", "fee_benchmark", ["f5_fee_amount_75000", 75000], ["f5_fee_amount_100000", 100000], ["f5_fee_amount_87500", 87500]);
for (const lv of ["relief_odds", "design_premium", "fee_amount", "opt_out_share"]) {
  const rows = emulator.filter((e) => e.lever === lv);
  record(lv, "emulator thresholds at every held-out setting (record; a failure means full runs only, no straight line)", rows.every((e) => e.pass), rows.filter((e) => !e.pass).map((e) => `${e.held_out}: state error ${e.state_abs_error.join("/")} vs ${e.state_threshold}, ${e.counties_failing.length} counties`).join("; "));
}

// ------------------------------------------------------------------------------------------------ lever table
const table: Json[] = [];
const row = (lever: string, setting: string, id: string, scenario: string) => { if (has(id) && scen(run(id), scenario)) table.push({ lever, setting, run: id, scenario, statewide_five_year: total(run(id), scenario) }); };
for (const b of ["hb2186", "sb1346"]) { row("adu_per_lot", `0 (${b})`, `f5_adu_per_lot_0_${b}`, "adu_all_types"); row("adu_per_lot", `1 official (${b})`, `official_${b}`, "adu_all_types"); row("adu_per_lot", `2 (${b})`, `f5_adu_per_lot_2_${b}`, "adu_all_types"); }
for (const b of ["hb2186", "sb1346"]) { row("owner_occupancy", `barred official (${b})`, `official_${b}`, "adu_all_types"); row("owner_occupancy", `towns may require (${b})`, `f5_owner_may_require_${b}`, "adu_all_types"); }
for (const b of ["hb2186", "sb1346"]) { row("setbacks", `local official (${b})`, `official_${b}`, "adu_all_types"); row("setbacks", `4 ft (${b})`, `f5_setbacks_bill_4ft_${b}`, "adu_all_types"); row("setbacks", `none (${b})`, `f5_setbacks_none_${b}`, "adu_all_types"); }
for (const [b, off] of [["middle", "official_current"], ["hb2185", "official_hb2185"]]) for (const n of [1, 2, 3, 4]) row("max_stories", `${n}${n === 3 ? " official" : ""} (${b})`, n === 3 ? off! : `f5_max_stories_${n}_${b}`, "missing_middle_benchmark");
for (const n of [3000, 5000, 10000]) row("min_lot_size", `${n} sq ft`, `f5_min_lot_size_${n}`, "lot_size_cap_scenario");
for (const n of [4, 5, 6]) table.push({ lever: "single_stair", setting: `${n} stories`, run: `f5_single_stair_${n}`, scenario: "single_stair_scenario", statewide_five_year: run(`f5_single_stair_${n}`).single_stair_scenario.increment_vs_baseline.five_year_total });
for (const n of [3000, 5000, 10000]) { const t = table.find((x) => x.run === `f5_min_lot_size_${n}`); if (!t) table.push({ lever: "min_lot_size", setting: `${n} sq ft`, run: `f5_min_lot_size_${n}`, scenario: "lot_size_cap_scenario", statewide_five_year: run(`f5_min_lot_size_${n}`).lot_size_cap_scenario.increment_vs_baseline.five_year_total }); }
for (const c of ["0 official", "0p5", "1", "2"]) { row("parking_per_home", `${c.replace("p", ".")} (parking)`, c.startsWith("0 ") ? "official_current" : `f5_parking_cap_${c}_parking`, "parking_benchmark"); row("parking_per_home", `${c.replace("p", ".")} (HB 2185)`, c.startsWith("0 ") ? "official_hb2185" : `f5_parking_cap_${c}_hb2185`, "missing_middle_benchmark"); }
for (const x of [0, 10000, 25000, 37500, 50000, 62500, 75000, 87500, 100000]) row("fee_amount", `$${x.toLocaleString("en-US")}${x === 50000 ? " official" : ""}`, x === 50000 ? "official_current" : `f5_fee_amount_${x}`, "fee_benchmark");
for (const [b, names] of [["current", ["missing_middle_benchmark", "parking_benchmark", "fee_benchmark", "adu_benchmark"]], ["hb2186", ["adu_all_types"]], ["sb1346", ["adu_all_types"]], ["hb2185", ["missing_middle_benchmark"]]] as const) for (const n of names) for (const s of ["statewide", "5000", "10000", "20000"]) row("reach_population", `${s} (${b}, ${n})`, s === "statewide" ? (b === "current" ? "official_current" : b === "hb2185" ? "f5_reach_statewide_hb2185" : `official_${b}`) : `f5_reach_${s}_${b}`, n);
row("reach_population", "hb2185 tiers official (district share 0)", "official_hb2185", "missing_middle_benchmark"); row("reach_population", "hb2185 tiers (district share 0.5, sensitivity)", "f5x_reach_hb2185_ds0p5_hb2185", "missing_middle_benchmark");
for (const x of ["rail", "10", "15", "20", "30"]) row("tod_frequency", x === "15" ? "15 minutes official" : x === "rail" ? "rail only" : `${x} minutes`, x === "15" ? "official_current" : `f5_tod_stops_${x}`, "tod_benchmark");
for (const [base, off, n] of [["middle", "official_current", "missing_middle_benchmark"], ["hb2185", "official_hb2185", "missing_middle_benchmark"], ["middle", "official_current", "adu_benchmark"], ["sb1346_detached", "official_sb1346", "adu_benchmark"]] as const) {
  row("by_right", `by right official (${base})`, off, n);
  for (const o of ["0p5", "0p6", "0p7", "0p8", "0p875", "0p95"]) row("by_right", `hearing, odds ${o.replace("p", ".")} (${base})`, `f5_hearing_${o}_${base}`, n);
  row("design_standards", `objective official (${base})`, off, n);
  for (const x of ["0", "0p02", "0p035", "0p05", "0p08"]) row("design_standards", `local review, premium ${x.replace("p", ".")} (${base})`, `f5_local_review_${x}_${base}`, n);
}

for (const [b, n] of [["current", "missing_middle_benchmark"], ["hb2186", "adu_all_types"], ["sb1346", "adu_all_types"], ["hb2185", "missing_middle_benchmark"], ["hb2185sw", "missing_middle_benchmark"]] as const) for (const m of ["no_floor", "floor"]) for (const x of ["0p25", "0p5", "0p7"]) {
  const ids = [1, 2, 3].map((sd) => `f5_opt_${m}_${x}_s${sd}_${b}`);
  if (ids.every(has)) table.push({ lever: "opt_out", setting: `${m.replace("_", " ")}, share ${x.replace("p", ".")} (${b}, ${n})`, run: ids[0], scenario: n, statewide_five_year: total(run(ids[0]!), n), seed_p50s: ids.map((id) => total(run(id), n).p50) });
}
const failed = results.filter((r) => !r.pass);
const out = { decision: "D-387", comparisons, what: "full-run checks of the F5 levers, written before the lever results were read; a failure is reported, never tuned", runs: RUNS, checks: results.length, failed: failed.length, failures: failed, results, emulator, lever_table: table };
mkdirSync(dirname(values.out!), { recursive: true });
writeFileSync(values.out!, JSON.stringify(out, null, 1) + "\n");
console.log(`d387 checks: ${results.length} checks, ${failed.length} failed`);
for (const f of failed) console.log(`FAIL [${f.lever}] ${f.check}: ${f.detail}`);
