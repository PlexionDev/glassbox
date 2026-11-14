/**
 * The F5 lever grid's byte-for-byte record (D-396; lane L item 3, the way lane L records its stored runs for the
 * lens runs).
 *
 * What:   --record --runs <dir>: writes validation/d387/grid_record.json: for every run of app/scripts/lever-grid.ts
 *         (ALL_RUNS and CHECK_RUNS) its id, the exact command, the model code hash the run file carries and the SHA-256
 *         of <dir>/levers/<id>/run_42.json, with the model code hash of this checkout (model/src) and its commit.
 *         --rebuild --out <dir> [--only <id,...>] [--jobs n]: makes the runs again with lever-grid.ts at this checkout
 *         (same flags, GLASSBOX_GRID_KEY, the per-draw dumps on) and compares each run file's SHA-256 with the record;
 *         writes the result under rebuilt in the record and exits 1 on any mismatch.
 *         --check-only [--runs <dir>] (default outputs, the grid in outputs/levers since the freeze-5 regeneration, D-405):
 *         the release check: every recorded run present and equal to
 *         its recorded SHA-256; fails, never skips, when one is absent.
 * Why:    The run files are git-ignored (12 GB with their per-draw dumps), so the F5 lever file, the full-run checks
 *         (tools/d387-checks.ts) and the lens bundle can only be trusted if the grid can be made again byte for byte.
 * Usage:  node tools/f5_grid_record.ts --record --runs <dir>
 *         node tools/f5_grid_record.ts --rebuild --out <dir> [--only a,b] [--jobs 4] [--data-dir data/processed]
 *         node tools/f5_grid_record.ts --check-only [--runs outputs]
 */
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { ALL_RUNS, CHECK_RUNS, commandOf } from "../app/scripts/lever-grid.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const RECORD = join(ROOT, "validation/d387/grid_record.json");
const sha = (p: string) => createHash("sha256").update(readFileSync(p)).digest("hex");

/** The 16-hex model code hash cli/run.ts records: SHA-256 over model/src/*.ts in name order. */
export function modelHash(repo = ROOT): string {
  const h = createHash("sha256");
  for (const f of readdirSync(join(repo, "model/src")).filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(join(repo, "model/src", f)));
  return h.digest("hex").slice(0, 16);
}

export interface GridRecord {
  what: string; decision: string; model_code_sha256: string; commit: string; data_dir: string;
  runs: { id: string; command: string; model_code_sha256: string; sha256: string }[];
  rebuilt?: { commit: string; ids: string[]; all_match: boolean; mismatches: string[] };
}

export const runFile = (dir: string, id: string) => join(dir, "levers", id, "run_42.json");

export function check(dir: string, rec: GridRecord): string[] {
  const bad: string[] = [];
  for (const r of rec.runs) {
    const p = runFile(dir, r.id);
    if (!existsSync(p)) bad.push(`${r.id}: absent`);
    else if (sha(p) !== r.sha256) bad.push(`${r.id}: SHA-256 differs from the record`);
  }
  return bad;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { values } = parseArgs({ options: { record: { type: "boolean" }, rebuild: { type: "boolean" }, "check-only": { type: "boolean" }, runs: { type: "string" }, out: { type: "string" },
    only: { type: "string" }, jobs: { type: "string", default: "4" }, "data-dir": { type: "string", default: "data/processed" } } });
  const commit = spawnSync("git", ["-C", ROOT, "rev-parse", "HEAD"], { encoding: "utf8" }).stdout.trim();
  if (values.record) {
    const dir = resolve(values.runs!);
    const runs = [...ALL_RUNS, ...CHECK_RUNS].map((r) => {
      const p = runFile(dir, r.id);
      if (!existsSync(p)) throw new Error(`${r.id}: no run file in ${dir}`);
      const doc = JSON.parse(readFileSync(p, "utf8")) as { reproduce: { model_code_sha256: string } };
      return { id: r.id, command: commandOf(r), model_code_sha256: doc.reproduce.model_code_sha256, sha256: sha(p) };
    });
    const hashes = [...new Set(runs.map((r) => r.model_code_sha256))];
    if (hashes.length !== 1) throw new Error(`the grid carries more than one model code hash: ${hashes.join(", ")}`);
    const rec: GridRecord = { what: "the F5 lever grid (app/scripts/lever-grid.ts ALL_RUNS and CHECK_RUNS) at one model code hash: each run's command and the SHA-256 of its run file; rebuilt with tools/f5_grid_record.ts --rebuild, with no Pennsylvania sensitivity panel in outputs/cache (the live path reads the cache only, and the grid was made without one; D-406)", decision: "D-396",
      model_code_sha256: hashes[0]!, commit, data_dir: values["data-dir"]!, runs };
    writeFileSync(RECORD, JSON.stringify(rec, null, 1) + "\n");
    console.log(`grid record: ${runs.length} runs, model code ${hashes[0]}`);
  } else if (values.rebuild) {
    const rec = JSON.parse(readFileSync(RECORD, "utf8")) as GridRecord;
    if (modelHash() !== rec.model_code_sha256) throw new Error(`this checkout's model code ${modelHash()} is not the record's ${rec.model_code_sha256}`);
    const ids = values.only ? values.only.split(",") : rec.runs.map((r) => r.id);
    const out = resolve(values.out!);
    const g = spawnSync(process.execPath, ["app/scripts/lever-grid.ts", "--data-dir", values["data-dir"]!, "--outputs", out, "--jobs", values.jobs!, "--scenario-draws", "--force", "--only", ids.join(",")], { cwd: ROOT, stdio: "inherit" });
    if (g.status !== 0) process.exit(1);
    const mismatches = check(out, { ...rec, runs: rec.runs.filter((r) => ids.includes(r.id)) });
    rec.rebuilt = { commit, ids, all_match: mismatches.length === 0, mismatches };
    writeFileSync(RECORD, JSON.stringify(rec, null, 1) + "\n");
    console.log(`rebuilt ${ids.length}: ${mismatches.length ? mismatches.join("; ") : "every run file equals its record"}`);
    if (mismatches.length) process.exit(1);
  } else if (values["check-only"]) {
    const rec = JSON.parse(readFileSync(RECORD, "utf8")) as GridRecord;
    const bad = check(resolve(values.runs ?? join(ROOT, "outputs")), rec);
    console.log(bad.length ? `grid check: ${bad.length} of ${rec.runs.length} fail: ${bad.slice(0, 10).join("; ")}` : `grid check: ${rec.runs.length} runs equal their record`);
    if (bad.length) process.exit(1);
  } else throw new Error("--record, --rebuild or --check-only");
}
