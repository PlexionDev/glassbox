/**
 * The freeze-5 regeneration's byte-for-byte record of every run it made (D-405; the grid record's method,
 * tools/f5_grid_record.ts, applied to every other run).
 *
 * What:   --record: for every run file the regeneration makes outside the lever grid (the brief runs and the lever pin
 *         panel, the app runs of every configured state, the combined-bills runs with and without the ledger dump, the
 *         hero baselines' runs where kept), its path, the reproduce command it carries, the model code hash it carries
 *         and its SHA-256; refuses when the runs carry more than one model code hash, or a hash other than this
 *         checkout's (model/src). Writes validation/freeze5/run_record.json with the grid record's hash and commit.
 *         --check-only: every recorded file present and equal to its recorded SHA-256 (fails, never skips).
 * Why:    The run files are git-ignored, so every published figure can be trusted only if each run behind it can be
 *         made again byte for byte at one model code.
 * Usage:  node tools/f5_regen_record.ts --record
 *         node tools/f5_regen_record.ts --check-only
 */
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { modelHash, RECORD as GRID_RECORD, type GridRecord } from "./f5_grid_record.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REGEN_RECORD = join(ROOT, "validation/freeze5/run_record.json");
/** Where the regeneration writes its runs (relative to the repository root). */
export const RUN_DIRS = ["outputs/briefs/runs", "outputs/app-runs", "outputs/combos/runs", "outputs/combos/off", "outputs/hero_baselines", "outputs/funnel_geo/runs"];
const sha = (p: string) => createHash("sha256").update(readFileSync(p)).digest("hex");

function runFiles(dir: string): string[] {
  const out: string[] = [];
  const walk = (d: string) => {
    if (!existsSync(d)) return;
    for (const n of readdirSync(d).sort()) {
      const p = join(d, n);
      if (statSync(p).isDirectory()) walk(p);
      else if (/^run_\d{2}\.json$/.test(n) || /^lever_pins_\d{2}\.json$/.test(n)) out.push(p);
    }
  };
  walk(join(ROOT, dir));
  return out;
}

export interface RunRecord { what: string; decision: string; model_code_sha256: string; commit: string; grid_record_sha256: string;
  runs: { path: string; command: string | null; run_id: string | null; model_code_sha256: string | null; sha256: string }[] }

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { values } = parseArgs({ options: { record: { type: "boolean" }, "check-only": { type: "boolean" } } });
  if (values.record) {
    const mh = modelHash();
    const grid = JSON.parse(readFileSync(GRID_RECORD, "utf8")) as GridRecord;
    if (grid.model_code_sha256 !== mh) throw new Error(`the grid record's model code ${grid.model_code_sha256} is not this checkout's ${mh}`);
    const runs = RUN_DIRS.flatMap(runFiles).map((p) => {
      const doc = JSON.parse(readFileSync(p, "utf8")) as { run_id?: string; reproduce?: { command?: string; model_code_sha256?: string }; model_code_sha256?: string };
      return { path: relative(ROOT, p), command: doc.reproduce?.command ?? null, run_id: doc.run_id ?? null, model_code_sha256: doc.reproduce?.model_code_sha256 ?? doc.model_code_sha256 ?? null, sha256: sha(p) };
    });
    const hashes = [...new Set(runs.map((r) => r.model_code_sha256).filter((x): x is string => !!x))];
    if (hashes.length !== 1 || hashes[0] !== mh) throw new Error(`the runs carry model code ${hashes.join(", ")}; this checkout's is ${mh}`);
    const commit = spawnSync("git", ["-C", ROOT, "rev-parse", "HEAD"], { encoding: "utf8" }).stdout.trim();
    const rec: RunRecord = { what: "every run the freeze-5 regeneration made outside the lever grid (brief runs and the lever pin panel, app runs of every configured state, combined-bills runs with and without the ledger dump), each with its reproduce command and the SHA-256 of its run file, at one model code hash; the lever grid has its own record (validation/d387/grid_record.json)",
      decision: "D-405", model_code_sha256: mh, commit, grid_record_sha256: sha(GRID_RECORD), runs };
    mkdirSync(dirname(REGEN_RECORD), { recursive: true });
    writeFileSync(REGEN_RECORD, JSON.stringify(rec, null, 1) + "\n");
    console.log(`regeneration record: ${runs.length} run files, model code ${mh}`);
  } else if (values["check-only"]) {
    const rec = JSON.parse(readFileSync(REGEN_RECORD, "utf8")) as RunRecord;
    const bad = rec.runs.filter((r) => !existsSync(join(ROOT, r.path)) || sha(join(ROOT, r.path)) !== r.sha256).map((r) => r.path);
    console.log(bad.length ? `regeneration check: ${bad.length} of ${rec.runs.length} fail: ${bad.slice(0, 10).join("; ")}` : `regeneration check: ${rec.runs.length} run files equal their record`);
    if (bad.length) process.exit(1);
  } else throw new Error("--record or --check-only");
}
