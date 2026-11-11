/**
 * Rebuild the stored lever runs the lens bundle reads, and check each against levers.json (D-397, coordinator ruling 5).
 *
 * What:   For every run in app/public/bundles/pa/levers.json, runs its recorded command (with --data-dir and --out-dir,
 *         as app/scripts/lever-grid.ts does) in a checkout whose model/src hashes to the levers.json model_code_sha256,
 *         and compares the SHA-256 of the run file with levers.json. Writes packages/lenses/lever-runs-record.json
 *         (each run: recorded and rebuilt SHA-256, match). Exit 1 on any mismatch or failed run.
 *         --check-only: no run; checks the runs already in --runs (default outputs/levers, else outputs/lenses/levers)
 *         and fails (never skips) when any is absent: the release check for the lens bundle.
 * Why:    The lens bundle anchors its figures to these runs; they are git-ignored, so the build must be able to make
 *         them again byte for byte.
 * Usage:  node packages/lenses/tools/lever-runs.ts --repo <checkout at the model code> --out <dir> [--jobs 4]
 *         node packages/lenses/tools/lever-runs.ts --check-only [--runs <dir>]
 *         The checkout needs data/processed and the sensitivity cache its runs name (outputs/cache/sensitivity_42_*.json).
 */

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const sha = (p: string) => createHash("sha256").update(readFileSync(p)).digest("hex");

/** The 16-hex model code hash cli/run.ts records: SHA-256 over model/src/*.ts in name order. */
export function modelHash(repo: string): string {
  const h = createHash("sha256");
  for (const f of readdirSync(join(repo, "model/src")).filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(join(repo, "model/src", f)));
  return h.digest("hex").slice(0, 16);
}

/** The recorded command split into arguments after `node`, with the data and output folders lever-grid.ts adds. */
export function argsFor(command: string, dataDir: string, out: string): string[] {
  const parts = command.trim().split(/\s+/);
  if (parts[0] !== "node" || parts[1] !== "cli/run.ts") throw new Error(`unexpected command: ${command}`);
  return [...parts.slice(1), "--data-dir", dataDir, "--out-dir", out];
}

export function checkRuns(levers: { runs: Record<string, { sha256: string }> }, dir: string): string[] {
  const bad: string[] = [];
  for (const [id, r] of Object.entries(levers.runs)) {
    const f = join(dir, id, "run_42.json");
    if (!existsSync(f)) bad.push(`${id}: absent (${f})`);
    else if (sha(f) !== r.sha256) bad.push(`${id}: SHA-256 differs from levers.json`);
  }
  return bad;
}

async function main(): Promise<number> {
  const { values } = parseArgs({ options: { repo: { type: "string" }, out: { type: "string" }, jobs: { type: "string" }, "check-only": { type: "boolean" }, runs: { type: "string" } } });
  const levers = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/levers.json"), "utf8"));
  if (values["check-only"]) {
    const dir = resolve(values.runs ?? [join(ROOT, "outputs/levers"), join(ROOT, "outputs/lenses/levers")].find((d) => existsSync(d)) ?? join(ROOT, "outputs/levers"));
    const bad = checkRuns(levers, dir);
    for (const b of bad) console.error(`FAIL ${b}`);
    console.log(bad.length ? `lever runs: ${bad.length} of ${Object.keys(levers.runs).length} absent or changed in ${dir}` : `lever runs: all ${Object.keys(levers.runs).length} present in ${dir} and match levers.json`);
    return bad.length ? 1 : 0;
  }
  if (!values.repo || !values.out) { console.error("usage: lever-runs.ts --repo <checkout> --out <dir> [--jobs n] | --check-only [--runs <dir>]"); return 2; }
  const repo = resolve(values.repo), out = resolve(values.out);
  const mh = modelHash(repo);
  if (mh !== levers.model_code_sha256) { console.error(`${repo}: model code ${mh} is not the stored runs' ${levers.model_code_sha256}; check out that commit`); return 1; }
  const ids = Object.keys(levers.runs);
  const rows: Record<string, unknown>[] = [];
  let next = 0;
  const one = async (): Promise<void> => {
    while (next < ids.length) {
      const id = ids[next++]!;
      const r = levers.runs[id];
      const dir = join(out, id);
      mkdirSync(dir, { recursive: true });
      const t0 = Date.now();
      const code = await new Promise<number>((res) => { const p = spawn(process.execPath, argsFor(r.command, "data/processed", dir), { cwd: repo, stdio: ["ignore", "ignore", "inherit"] }); p.on("close", (c) => res(c ?? 1)); });
      const f = join(dir, "run_42.json");
      const got = code === 0 && existsSync(f) ? sha(f) : null;
      rows.push({ id, command: r.command, recorded_sha256: r.sha256, rebuilt_sha256: got, match: got === r.sha256, seconds: Math.round((Date.now() - t0) / 1000) });
      console.log(`${id}: ${got === r.sha256 ? "reproduced" : got ? "DIFFERENT" : `failed (exit ${code})`}`);
    }
  };
  await Promise.all(Array.from({ length: Number(values.jobs ?? 4) }, one));
  rows.sort((a, b) => ids.indexOf(a["id"] as string) - ids.indexOf(b["id"] as string));
  const ok = rows.every((r) => r["match"]);
  writeFileSync(join(PKG, "lever-runs-record.json"), JSON.stringify({ kind: "glassbox.lens_lever_runs", model_code_sha256: mh, levers_json_sha256: sha(join(ROOT, "app/public/bundles/pa/levers.json")),
    data_dir: "data/processed", all_reproduced: ok, runs: rows }, null, 1) + "\n");
  console.log(ok ? `lever runs: all ${rows.length} reproduced byte for byte` : `lever runs: ${rows.filter((r) => !r["match"]).length} of ${rows.length} not reproduced`);
  return ok ? 0 : 1;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) main().then((c) => { process.exitCode = c; });
