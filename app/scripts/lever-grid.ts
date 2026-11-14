/**
 * The lever grid (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 7 and 12, Phase F): the stored full-model runs behind the
 * workspace's live levers, and the settings each one is run at.
 *
 * What: every run is the Phase G live path (`node cli/run.ts --state 42 --live`, D-317) at the production draw count
 *       (`--draws 5000`, so a run at the official settings reproduces the published run's figures exactly; checked in
 *       app/scripts/build-levers.ts) with one bill's flags and the lever settings as `--set` pins or flags. No model
 *       code, assumption file or published run changes: a lever run is a new run on the frozen model.
 *       GRID: the settings run as full runs; HELD_OUT: settings run only to measure how far the in-between estimate
 *       (straight-line interpolation between the two nearest full runs) is from a full run at that setting.
 * Run:  node app/scripts/lever-grid.ts --data-dir <data/processed> [--jobs 4] [--only <id,...>]
 *       writes outputs/levers/<id>/run_42.json (git-ignored); app/scripts/build-levers.ts extracts them.
 */
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
/** Flags every lever run carries (the bundle's run flags plus the live path at the production draw count). */
export const COMMON = ["--state", "42", "--live", "--draws", "5000", "--economy", "typical"];
/** Each published bundle run's own flags (app/bundles.config.json), the base a lever run starts from. */
export const BASES: Record<string, string[]> = {
  current: [],
  hb2186: ["--adu-headline", "all_types"],
  // freeze-5: HB 2185's official run is its own section 602(d) reading (the tiers by town size; D-381, docs/f5-wiring/D.md)
  hb2185: ["--set", "middle_max_units=4", "--reach-population", "hb2185", "--middle-parking", "market"], // bills/definitions/hb2185.json order
};
/** HB 2185's homes and parking applied in every municipality (its reach set to statewide): a what-if, no longer the
 *  bill's own reading (freeze-5). */
export const HB2185_STATEWIDE = ["--set", "middle_max_units=4", "--middle-parking", "market"];
export const EXCLUDE_PHL_PGH = ["--exclude-places", "4260000:42101,4261000:42003"];
export const CLOCK_SB1346 = ["--approval-clock", "pa_sb1346"];

export interface GridRun { id: string; flags: string[]; heldOut?: boolean }
const mm = (units: number, market: boolean): GridRun => ({
  id: `mm_u${units}_${market ? "market" : "required"}`,
  flags: ["--set", `middle_max_units=${units}`, ...(market ? ["--middle-parking", "market"] : [])],
});
const fee = (s: number, heldOut = false): GridRun => ({ id: `fee_cut_${Math.round(s * 100)}`, flags: ["--set", `fee_cut_share=${s}`], heldOut });
const tod = (r: number, heldOut = false): GridRun => ({ id: `tod_r${Math.round(r * 100)}`, flags: ["--set", `tod_radius_miles=${r}`], heldOut });
const adu = (sq: number, heldOut = false): GridRun => ({ id: `adu_min_${sq}`, flags: [...BASES.hb2186!, "--set", `adu_min_size_sqft=${sq}`], heldOut });

/** The official settings of each bundle run, reproduced on the live path (must equal the published figures). */
export const OFFICIAL: GridRun[] = [
  { id: "official_current", flags: BASES.current! },
  { id: "official_hb2186", flags: BASES.hb2186! },
  { id: "official_sb1346", flags: [...EXCLUDE_PHL_PGH, ...CLOCK_SB1346, ...BASES.hb2186!] },
  { id: "official_hb2185", flags: BASES.hb2185! },
];
export const GRID: GridRun[] = [
  ...OFFICIAL,
  // homes allowed per lot (2 to 6) x parking minimums for those homes (required or not); 6/required is the missing-middle
  // benchmark (official_current), 4/not required is HB 2185 (official_hb2185)
  ...[2, 3, 4, 5].map((u) => mm(u, false)),
  ...[2, 3, 5, 6].map((u) => mm(u, true)),
  // size of the fee cut (the benchmark cuts 50%, official_current)
  ...[0.1, 0.25, 0.75, 1].map((s) => fee(s)),
  // distance from a major transit stop (0.5 mile, official_current)
  ...[0.25, 0.75].map((r) => tod(r)),
  // smallest ADU allowed (600 sq ft, official_hb2186)
  ...[400, 800, 1000].map((s) => adu(s)),
  // where an ADU bill applies x the 14-day deemed approval: the combination neither bill has. (The clock with
  // Philadelphia and Pittsburgh covered is refused by cli/run.ts: the clause amends the MPC, which does not reach them.)
  { id: "adu_reach_out_noclock", flags: [...EXCLUDE_PHL_PGH, ...BASES.hb2186!] },
];
export const HELD_OUT: GridRun[] = [
  ...[0.4, 0.6, 0.9].map((s) => fee(s, true)),
  ...[0.35, 0.65].map((r) => tod(r, true)),
  ...[500, 900].map((s) => adu(s, true)),
];

// ---------------------------------------------------------------- F5 levers (D-387; docs/f5-wiring/*.md)
// One full run per discrete setting (register emulator rule: no straight line between them), on the bundle run each
// lever acts on; the official setting of every lever is the existing official run. Continuous settings (fee amount,
// hearing odds, design premium) add held-out runs for the emulator thresholds.
/** ADU bills with every ADU type (the published bundle runs). */
export const ADU_BILLS: Record<"hb2186" | "sb1346", string[]> = { hb2186: BASES.hb2186!, sb1346: [...EXCLUDE_PHL_PGH, ...CLOCK_SB1346, ...BASES.hb2186!] };
/** The same bills on the detached ADU benchmark only: by_right and design_standards are refused on the shared all-types
 *  lot ledger (it carries no odds, deterrence or review split; D-385), so they run on the detached benchmark. */
export const ADU_DETACHED: Record<"hb2186" | "sb1346", string[]> = { hb2186: [], sb1346: [...EXCLUDE_PHL_PGH, ...CLOCK_SB1346] };
/** Missing-middle entries: the contest benchmark (current-law run) and HB 2185. */
export const MM_BASES: Record<"middle" | "hb2185", string[]> = { middle: BASES.current!, hb2185: BASES.hb2185! };
const tag = (x: number | string) => String(x).replace(".", "p").replace("-", "_");
/** D-388: the bundle runs an opt-out acts on (every scenario that reads reach). */
// freeze-5 (D-396 Minor 1): HB 2185's opt-out on its own 602(d) reading (hb2185), and on the statewide what-if (hb2185sw)
const OPT_BASES = [{ base: "current", flags: BASES.current! }, { base: "hb2186", flags: BASES.hb2186! }, { base: "sb1346", flags: [...EXCLUDE_PHL_PGH, ...CLOCK_SB1346, ...BASES.hb2186!] }, { base: "hb2185", flags: BASES.hb2185! }, { base: "hb2185sw", flags: HB2185_STATEWIDE }];
const bills = ["hb2186", "sb1346"] as const, mms = ["middle", "hb2185"] as const;
// The detached HB 2186 base has no flags of its own, so its runs are the middle runs (which carry every ADU and missing-
// middle scenario); only SB 1346's detached base (its exclusions and clock) needs runs of its own.
const process4 = [{ base: "sb1346_detached", flags: ADU_DETACHED.sb1346 }, ...mms.map((b) => ({ base: b, flags: MM_BASES[b] }))];
export const F5_GRID: GridRun[] = [
  ...bills.flatMap((b) => [0, 2].map((n) => ({ id: `f5_adu_per_lot_${n}_${b}`, flags: [...ADU_BILLS[b], "--adu-per-lot", String(n)] }))),
  ...bills.map((b) => ({ id: `f5_owner_may_require_${b}`, flags: [...ADU_BILLS[b], "--owner-occupancy", "may-require"] })),
  ...bills.flatMap((b) => ["bill-4ft", "none"].map((x) => ({ id: `f5_setbacks_${tag(x)}_${b}`, flags: [...ADU_BILLS[b], "--setbacks", x] }))),
  ...mms.flatMap((b) => [1, 2, 4].map((n) => ({ id: `f5_max_stories_${n}_${b}`, flags: [...MM_BASES[b], "--max-stories", String(n)] }))),
  ...[0.5, 1, 2].flatMap((c) => [{ id: `f5_parking_cap_${tag(c)}_parking`, flags: ["--parking-cap", String(c)] }, { id: `f5_parking_cap_${tag(c)}_hb2185`, flags: [...BASES.hb2185!, "--parking-cap", String(c)] }]),
  ...process4.flatMap(({ base, flags }) => [0.5, 0.7, 0.8, 0.95].map((o) => ({ id: `f5_hearing_${tag(o)}_${base}`, flags: [...flags, "--by-right", "hearing", "--relief-odds", String(o)] }))),
  ...process4.flatMap(({ base, flags }) => [0, 0.02, 0.05, 0.08].map((x) => ({ id: `f5_local_review_${tag(x)}_${base}`, flags: [...flags, "--design-standards", "local_review", "--design-premium", String(x)] }))),
  ...(["current", "hb2186", "sb1346", "hb2185"] as const).flatMap((b) => [5000, 10000, 20000].map((n) => ({ id: `f5_reach_${n}_${b}`, flags: [...(b === "hb2186" ? ADU_BILLS.hb2186 : b === "sb1346" ? ADU_BILLS.sb1346 : b === "hb2185" ? HB2185_STATEWIDE : BASES.current!), "--reach-population", String(n)] }))),
  // freeze-5: the 602(d) reading is HB 2185's official run, so the stored reach setting is "statewide" (every municipality)
  { id: "f5_reach_statewide_hb2185", flags: HB2185_STATEWIDE },
  ...[3000, 5000, 10000].map((n) => ({ id: `f5_min_lot_size_${n}`, flags: ["--lot-size-cap", `pa_cap_${n}`] })),
  ...[4, 5, 6].map((n) => ({ id: `f5_single_stair_${n}`, flags: ["--single-stair", `pa_whatif_${n}`] })),
  ...["rail", "10", "20", "30"].map((x) => ({ id: `f5_tod_stops_${x}`, flags: ["--tod-stops", x] })),
  ...[0, 10000, 25000, 75000, 100000].map((x) => ({ id: `f5_fee_amount_${x}`, flags: ["--set", `fee_baseline_per_unit_usd=${x}`] })),
  // D-388 opt_out: full runs at every stored share, with and without a floor, each at the three selection seeds
  // (required: their spread is shown beside the result); share 0 is no opt-out (checked). D-396 M2: 0.125 and 0.375
  // are stored shares too (the slider snaps to the stored shares; no straight line), so they run at all three seeds.
  ...OPT_BASES.flatMap(({ base, flags }) => (["no-floor", "floor"] as const).flatMap((m) => [0.125, 0.25, 0.375, 0.5, 0.7].flatMap((x) => [1, 2, 3].map((sd) => ({
    id: `f5_opt_${tag(m)}_${tag(x)}_s${sd}_${base}`, flags: [...flags, "--opt-out", m, "--opt-out-share", String(x), "--opt-out-seed", String(sd)] }))))),
];
export const F5_HELD_OUT: GridRun[] = [
  ...process4.flatMap(({ base, flags }) => [0.6, 0.875].map((o) => ({ id: `f5_hearing_${tag(o)}_${base}`, flags: [...flags, "--by-right", "hearing", "--relief-odds", String(o)], heldOut: true }))),
  ...process4.map(({ base, flags }) => ({ id: `f5_local_review_0p035_${base}`, flags: [...flags, "--design-standards", "local_review", "--design-premium", "0.035"], heldOut: true })),
  ...[37500, 62500, 87500].map((x) => ({ id: `f5_fee_amount_${x}`, flags: ["--set", `fee_baseline_per_unit_usd=${x}`], heldOut: true })),
];
/** D-387 check-only runs (tools/d387-checks.ts): not settings the app offers, so not in levers.json. */
export const CHECK_RUNS: GridRun[] = [
  { id: "f5x_reach_hb2185_ds0p5_hb2185", flags: [...BASES.hb2185!, "--reach-district-share", "0.5"] },
  { id: "f5x_reach_counties_example_current", flags: ["--reach-population", "counties:42003,42101"] },
  { id: "f5x_lsc_binding0", flags: ["--lot-size-cap", "pa_cap_5000", "--set", "lsc_binding_share=0"] },
  { id: "f5x_reach_2000000_current", flags: ["--reach-population", "2000000"] },
  { id: "f5x_reach_10000_sb1346", flags: [...ADU_BILLS.sb1346, "--reach-population", "10000"] },
  { id: "f5x_hearing_neutral_middle", flags: ["--by-right", "hearing", "--relief-odds", "1", "--set", "f4_relief_extra_months=0", "--set", "f4_relief_deterrence=0"] },
  { id: "f5x_hearing_neutral_hb2185", flags: [...BASES.hb2185!, "--by-right", "hearing", "--relief-odds", "1", "--set", "f4_relief_extra_months=0", "--set", "f4_relief_deterrence=0"] },
  { id: "f5x_review_neutral_middle", flags: ["--design-standards", "local_review", "--design-premium", "0", "--set", "f4_design_time_share=0"] },
  { id: "f5x_review_neutral_hb2185", flags: [...BASES.hb2185!, "--design-standards", "local_review", "--design-premium", "0", "--set", "f4_design_time_share=0"] },
  { id: "f5x_adu2_rate0_hb2186", flags: [...ADU_BILLS.hb2186, "--adu-per-lot", "2", "--set", "f4_second_adu_relative_rate=0"] },
  { id: "f5x_adu2_ca1_hb2186", flags: [...ADU_BILLS.hb2186, "--adu-per-lot", "2", "--set", "f4_ca_second_unit_share=1"] },
  { id: "f5x_owner_adopt0_hb2186", flags: [...ADU_BILLS.hb2186, "--owner-occupancy", "may-require", "--set", "f4_owner_rule_adopting_share=0"] },
  { id: "f5x_repeat_max_stories_4_middle", flags: ["--max-stories", "4"] },
  { id: "f5x_repeat_hearing_0p7_middle", flags: ["--by-right", "hearing", "--relief-odds", "0.7"] },
  { id: "f5x_repeat_tod_stops_30", flags: ["--tod-stops", "30"] },
  // D-388 checks: share 0 equals no opt-out; share 1 without a floor gives 0; the weight and floor sensitivities; the
  // opt-out with a population reach
  { id: "f5x_opt_floor_0_current", flags: ["--opt-out", "floor", "--opt-out-share", "0"] },
  { id: "f5x_opt_no_floor_1_current", flags: ["--opt-out", "no-floor", "--opt-out-share", "1"] },
  { id: "f5x_opt_weight1_current", flags: ["--opt-out", "floor", "--opt-out-weight", "1"] },
  { id: "f5x_opt_weight4_current", flags: ["--opt-out", "floor", "--opt-out-weight", "4"] },
  { id: "f5x_opt_floor0_current", flags: ["--opt-out", "floor", "--floor-credit", "0"] },
  { id: "f5x_opt_floor0p5_current", flags: ["--opt-out", "floor", "--floor-credit", "0.5"] },
  { id: "f5x_opt_reach10000_current", flags: ["--reach-population", "10000", "--opt-out", "floor"] },
  { id: "f5x_official_0_flags_current", flags: ["--parking-cap", "0.0", "--max-stories", "3", "--by-right", "by_right", "--tod-stops", "15"] },
  // freeze-5 (D-396 Minor 1): an opt-out share of 0 on HB 2185's 602(d) reading equals the reading alone; and the story
  // setting 3 with the tiers equals the tiers alone (--max-stories is allowed with the tiers from freeze-5)
  { id: "f5x_opt_floor_0_hb2185", flags: [...BASES.hb2185!, "--opt-out", "floor", "--opt-out-share", "0"] },
  { id: "f5x_max_stories_3_hb2185", flags: [...BASES.hb2185!, "--max-stories", "3"] },
  // the parking cap of 2 on HB 2185 equals keeping the minimums, checked on the 602(d) reading
  { id: "f5x_hb2185_required_tiers", flags: ["--set", "middle_max_units=4", "--reach-population", "hb2185"] },
];
export const ALL_RUNS = [...GRID, ...HELD_OUT, ...F5_GRID, ...F5_HELD_OUT];
/** Every run the grid script can make: the app's runs and the check-only runs. */
export const RUNNABLE = [...ALL_RUNS, ...CHECK_RUNS];
export const runFile = (outputs: string, id: string) => join(outputs, "levers", id, "run_42.json");
export const commandOf = (r: GridRun) => `node cli/run.ts ${[...COMMON, ...r.flags].join(" ")}`;

async function main() {
  const { values } = parseArgs({ options: { "data-dir": { type: "string" }, jobs: { type: "string", default: "4" }, only: { type: "string" }, prefix: { type: "string" }, outputs: { type: "string", default: join(ROOT, "outputs") }, force: { type: "boolean", default: false },
    // D-387: also write each run's per-draw scenario values (cli/run.ts GLASSBOX_SCENARIO_DRAWS) for the lever checks.
    "scenario-draws": { type: "boolean", default: false },
    // D-387 (lane U/F): also write each run's eligible-lot and lot-room draws (cli/run.ts GLASSBOX_ELIGIBILITY_DUMP).
    eligibility: { type: "boolean", default: false },
    // D-387 (lane U/F): --ledger-dump on every stored run that allows it (no F5 lever flag; cli/run.ts refuses the rest).
    ledger: { type: "boolean", default: false } } });
  if (!values["data-dir"]) throw new Error("--data-dir <data/processed> is required");
  const only = values.only ? new Set(values.only.split(",")) : null;
  const todo = RUNNABLE.filter((r) => (!only || only.has(r.id)) && (!values.prefix || r.id.startsWith(values.prefix)) && (values.force || !existsSync(runFile(values.outputs!, r.id))));
  const jobs = Math.max(1, Number(values.jobs));
  let next = 0;
  const worker = async () => {
    while (next < todo.length) {
      const r = todo[next++]!;
      const out = dirname(runFile(values.outputs!, r.id));
      const ledgerOk = values.ledger && !r.id.startsWith("f5");
      const args = ["cli/run.ts", ...COMMON, ...r.flags, "--data-dir", values["data-dir"]!, "--out-dir", out, ...(ledgerOk ? ["--ledger-dump", join(out, "ledger")] : [])];
      const t0 = Date.now();
      const code = await new Promise<number>((res) => { const p = spawn(process.execPath, args, { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"], env: { ...process.env, GLASSBOX_GRID_KEY: r.id, ...(values["scenario-draws"] ? { GLASSBOX_SCENARIO_DRAWS: "1" } : {}), ...(values.eligibility ? { GLASSBOX_ELIGIBILITY_DUMP: join(out, "eligibility_42.json") } : {}) } }); p.on("close", (c) => res(c ?? 1)); });
      console.log(`${r.id}: ${code === 0 ? "done" : `failed (${code})`} in ${Math.round((Date.now() - t0) / 1000)} s`);
      if (code !== 0) process.exitCode = 1;
    }
  };
  await Promise.all(Array.from({ length: jobs }, worker));
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
