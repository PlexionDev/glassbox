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
  hb2185: ["--set", "middle_max_units=4", "--middle-parking", "market"],
};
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
export const ALL_RUNS = [...GRID, ...HELD_OUT];
export const runFile = (outputs: string, id: string) => join(outputs, "levers", id, "run_42.json");
export const commandOf = (r: GridRun) => `node cli/run.ts ${[...COMMON, ...r.flags].join(" ")}`;

async function main() {
  const { values } = parseArgs({ options: { "data-dir": { type: "string" }, jobs: { type: "string", default: "4" }, only: { type: "string" }, outputs: { type: "string", default: join(ROOT, "outputs") }, force: { type: "boolean", default: false } } });
  if (!values["data-dir"]) throw new Error("--data-dir <data/processed> is required");
  const only = values.only ? new Set(values.only.split(",")) : null;
  const todo = ALL_RUNS.filter((r) => (!only || only.has(r.id)) && (values.force || !existsSync(runFile(values.outputs!, r.id))));
  const jobs = Math.max(1, Number(values.jobs));
  let next = 0;
  const worker = async () => {
    while (next < todo.length) {
      const r = todo[next++]!;
      const out = dirname(runFile(values.outputs!, r.id));
      const args = ["cli/run.ts", ...COMMON, ...r.flags, "--data-dir", values["data-dir"]!, "--out-dir", out];
      const t0 = Date.now();
      const code = await new Promise<number>((res) => { const p = spawn(process.execPath, args, { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] }); p.on("close", (c) => res(c ?? 1)); });
      console.log(`${r.id}: ${code === 0 ? "done" : `failed (${code})`} in ${Math.round((Date.now() - t0) / 1000)} s`);
      if (code !== 0) process.exitCode = 1;
    }
  };
  await Promise.all(Array.from({ length: jobs }, worker));
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
