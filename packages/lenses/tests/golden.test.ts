/**
 * The model's golden outputs are byte-identical with the lenses package present or absent (LENSES-MOTOR-BUILD.md §4.4).
 *
 * Two copies of the repo's tracked files are made in a temporary folder, one with packages/lenses and one without;
 * `node cli/golden.ts --mode fixtures` (the offline golden check of `make golden-ci`) runs in each. Both must match the
 * committed goldens for every state, and the canonical run files they write must be byte-identical between the two
 * copies once the run ID and the reproduce block (which differ on every run) are set aside, as cli/golden.ts does, at full precision.
 * The same fixture PA run then shows every run field the threshold register names is one a full run publishes.
 * Fixture mode covers PA, NH and RI only (no masked state). Skipped when the model, git or the repo's Python
 * environment is not present (e.g. the package copied alone).
 */

import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadRegister, present } from "../src/thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const VENV = join(ROOT, ".venv");
const ready = existsSync(join(ROOT, "cli/golden.ts")) && existsSync(join(ROOT, ".git")) && existsSync(VENV) && existsSync(join(ROOT, "node_modules"));

/** The run file without what cli/golden.ts leaves out of its hash (cli/golden-lib.ts DROP: the run ID and the reproduce
 *  block, which holds paths and fetch times); every other byte, at full precision, must match. */
function canonicalBytes(path: string): string {
  const drop = new Set(["run_id", "reproduce"]);
  const strip = (v: unknown): unknown => Array.isArray(v) ? v.map(strip) : v && typeof v === "object"
    ? Object.fromEntries(Object.entries(v as Record<string, unknown>).filter(([k]) => !drop.has(k)).map(([k, x]) => [k, strip(x)])) : v;
  return JSON.stringify(strip(JSON.parse(readFileSync(path, "utf8"))));
}

test("model goldens are byte-identical with the lenses package present or absent", { skip: !ready && "model, git, node_modules or .venv not present", timeout: 600_000 }, () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-golden-"));
  try {
    const files = execFileSync("git", ["ls-files", "-z", "--cached", "--others", "--exclude-standard"], { cwd: ROOT, encoding: "utf8" }).split("\0").filter(Boolean);
    const results: Record<string, { stdout: string; runs: Record<string, string> }> = {};
    for (const variant of ["with", "without"] as const) {
      const copy = join(dir, variant);
      for (const f of files) {
        if (variant === "without" && (f === "packages/lenses" || f.startsWith("packages/lenses/"))) continue;
        const src = join(ROOT, f);
        if (!existsSync(src)) continue; // deleted in the working tree but still in the index
        mkdirSync(dirname(join(copy, f)), { recursive: true });
        cpSync(src, join(copy, f), { dereference: true });
      }
      assert.equal(existsSync(join(copy, "packages/lenses")), variant === "with");
      // Read-only dependencies: the repo's node_modules (linked) and its Python environment (by path, offline).
      symlinkSync(join(ROOT, "node_modules"), join(copy, "node_modules"), "dir");
      const env = { ...process.env, UV_PROJECT_ENVIRONMENT: VENV, UV_OFFLINE: "1", UV_NO_SYNC: "1" };
      const stdout = execFileSync(process.execPath, ["cli/golden.ts", "--mode", "fixtures"], { cwd: copy, encoding: "utf8", env, stdio: ["ignore", "pipe", "pipe"] });
      const out = join(copy, "outputs/golden/fixtures");
      const runs = Object.fromEntries(readdirSync(out).filter((f) => /^run_\d{2}\.json$/.test(f)).sort().map((f) => [f, canonicalBytes(join(out, f))]));
      results[variant] = { stdout, runs };
    }
    for (const variant of ["with", "without"]) {
      const lines = results[variant]!.stdout.split("\n").filter((l) => /^\d{2}: /.test(l));
      assert.equal(lines.length, 3, `${variant}: expected three states in fixture mode:\n${results[variant]!.stdout}`);
      for (const l of lines) assert.match(l, /^\d{2}: match; report-only blocks: match/, `${variant}: ${l}`);
    }
    assert.deepEqual(Object.keys(results["with"]!.runs), Object.keys(results["without"]!.runs));
    // The register's run inputs are fields a real full run publishes (PA fixture run, written just now in the copy).
    const run42 = JSON.parse(readFileSync(join(dir, "with/outputs/golden/fixtures/run_42.json"), "utf8"));
    const reg = loadRegister();
    for (const inp of [...reg.lenses.flatMap((l) => l.checks.flatMap((c) => c.inputs)), ...reg.rollup.inputs].filter((i) => i.startsWith("run:")))
      assert.ok(present(run42, inp.slice(4).split("/").filter(Boolean)), `${inp} is not in a full PA run file`);
    for (const f of Object.keys(results["with"]!.runs)) assert.ok(results["with"]!.runs[f] === results["without"]!.runs[f], `${f} differs with the lenses package present`);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
