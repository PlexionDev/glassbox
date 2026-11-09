/**
 * The stored runs behind combined bills (D-367; win plan W7, N2): each Pennsylvania bill's own full run on the
 * production path and draw count of the lever grid (app/scripts/lever-grid.ts OFFICIAL: the live path, 5,000 draws,
 * every economy), once with the ledger dump (cli/bill-package.ts) and once without it.
 *
 * What: outputs/combos/runs/<run>/run_42.json and outputs/combos/dumps/<run>/ (with the dump), and
 *       outputs/combos/off/<run>/run_42.json (without it), for the four runs current (HB 2155's parking), hb2186, sb1346
 *       and hb2185. app/scripts/build-combos.ts combines them and checks that each pair of run files is byte-identical
 *       and carries the lever grid's official run ID, so the dump changes no figure and no run ID.
 * Run:  node app/scripts/combo-runs.ts --data-dir <data/processed> [--jobs 4] [--force]
 */
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { COMMON, OFFICIAL, ROOT } from "./lever-grid.ts";

/** Run key -> the lever grid's official run with the same flags. */
export const COMBO_RUNS: Record<string, string> = { current: "official_current", hb2186: "official_hb2186", sb1346: "official_sb1346", hb2185: "official_hb2185" };
export const flagsOf = (run: string) => OFFICIAL.find((r) => r.id === COMBO_RUNS[run])!.flags;
export const commandOf = (run: string) => `node cli/run.ts ${[...COMMON, ...flagsOf(run)].join(" ")}`;
export const runPath = (outputs: string, run: string, kind: "runs" | "off" = "runs") => join(outputs, "combos", kind, run, "run_42.json");
export const dumpDir = (outputs: string, run: string) => join(outputs, "combos", "dumps", run);

async function main() {
  const { values } = parseArgs({ options: { "data-dir": { type: "string" }, jobs: { type: "string", default: "4" }, outputs: { type: "string", default: join(ROOT, "outputs") }, force: { type: "boolean", default: false } } });
  if (!values["data-dir"]) throw new Error("--data-dir <data/processed> is required");
  const out = values.outputs!;
  const todo: { run: string; dump: boolean }[] = [];
  for (const run of Object.keys(COMBO_RUNS)) for (const dump of [true, false])
    if (values.force || !existsSync(runPath(out, run, dump ? "runs" : "off"))) todo.push({ run, dump });
  let next = 0;
  const worker = async () => {
    while (next < todo.length) {
      const t = todo[next++]!;
      const args = ["cli/run.ts", ...COMMON, ...flagsOf(t.run), "--data-dir", values["data-dir"]!, "--out-dir", join(out, "combos", t.dump ? "runs" : "off", t.run),
        ...(t.dump ? ["--ledger-dump", dumpDir(out, t.run)] : [])];
      const t0 = Date.now();
      const code = await new Promise<number>((res) => { const p = spawn(process.execPath, args, { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] }); p.on("close", (c) => res(c ?? 1)); });
      console.log(`${t.run}${t.dump ? " (with dump)" : ""}: ${code === 0 ? "done" : `failed (${code})`} in ${Math.round((Date.now() - t0) / 1000)} s`);
      if (code !== 0) process.exitCode = 1;
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Number(values.jobs)) }, worker));
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
