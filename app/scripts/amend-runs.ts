/**
 * The amendment bench's runs: the stored lever-grid runs each bench version resolves to (lib/amend.ts AMEND_TERMS on
 * each bill's official settings, through lib/levers.ts resolveLevers), remade on the same flags with their per-draw
 * outputs written beside the run file, so two versions can be compared draw by draw:
 *   - GLASSBOX_SCENARIO_DRAWS=1: each scenario's county, year and draw values (scenario_draws_42/);
 *   - GLASSBOX_DISTRICT_DRAWS=<scenario>: each House and Senate district's five-year draws (district_draws_42.json).
 * Both are read-only sinks (cli/run.ts): no figure or run ID changes, which app/scripts/build-amend.ts checks against
 * the lever file before it uses a run.
 * Run:  node app/scripts/amend-runs.ts [--jobs 2] [--outputs outputs] [--only id,...] [--list]
 *       writes outputs/amend/<grid id>/ (git-ignored).
 */
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { AMEND_BILLS, AMEND_TERMS, versionRun } from "../lib/amend.ts";
import { joinLevers, type LeversFile } from "../lib/levers.ts";
import { ALL_RUNS, COMMON, ROOT } from "./lever-grid.ts";

const BUNDLE = join(ROOT, "app", "public", "bundles", "pa");
export function readLevers(): LeversFile {
  const head = JSON.parse(readFileSync(join(BUNDLE, "levers.json"), "utf8")) as LeversFile & { block_files?: string[] };
  return joinLevers(head, (head.block_files ?? []).map((p) => JSON.parse(readFileSync(join(BUNDLE, p), "utf8"))));
}
/** Every grid run the bench reads, with the scenario whose district draws it needs. */
export function benchRuns(lv: LeversFile): { id: string; scenario: string }[] {
  const out = new Map<string, string>();
  const all = { runs: Object.fromEntries(Object.keys(lv.runs).map((k) => [k, { run_id: lv.runs[k]!.run_id, command: "", scenario: "" }])) };
  for (const b of AMEND_BILLS) {
    out.set(`official_${b.policy}`, b.scenario);
    for (const t of AMEND_TERMS[b.policy]) {
      const v = versionRun(lv, all, b.policy, t.user);
      if (!v.run) throw new Error(`amend runs: ${b.number} term ${t.id} has no stored run (${v.reason})`);
      out.set(v.run, b.scenario);
    }
  }
  return [...out].map(([id, scenario]) => ({ id, scenario }));
}
export const amendDir = (outputs: string, id: string) => join(outputs, "amend", id);

async function main() {
  const { values } = parseArgs({ options: { jobs: { type: "string", default: "2" }, outputs: { type: "string", default: join(ROOT, "outputs") }, only: { type: "string" }, list: { type: "boolean", default: false }, force: { type: "boolean", default: false } } });
  const runs = benchRuns(readLevers());
  if (values.list) { for (const r of runs) console.log(r.id, r.scenario); return; }
  const only = values.only ? new Set(values.only.split(",")) : null;
  const todo = runs.filter((r) => (!only || only.has(r.id)) && (values.force || !existsSync(join(amendDir(values.outputs!, r.id), "district_draws_42.json"))));
  let next = 0;
  const worker = async () => {
    while (next < todo.length) {
      const r = todo[next++]!;
      const g = ALL_RUNS.find((x) => x.id === r.id);
      if (!g) throw new Error(`amend runs: ${r.id} is not a lever-grid run`);
      const t0 = Date.now();
      const code = await new Promise<number>((res) => {
        const p = spawn(process.execPath, ["cli/run.ts", ...COMMON, ...g.flags, "--out-dir", amendDir(values.outputs!, r.id)], { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"],
          env: { ...process.env, GLASSBOX_GRID_KEY: r.id, GLASSBOX_SCENARIO_DRAWS: "1", GLASSBOX_DISTRICT_DRAWS: r.scenario } });
        p.on("close", (c) => res(c ?? 1));
      });
      console.log(`${r.id}: ${code === 0 ? "done" : `failed (${code})`} in ${Math.round((Date.now() - t0) / 1000)} s`);
      if (code !== 0) process.exitCode = 1;
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Number(values.jobs)) }, worker));
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
