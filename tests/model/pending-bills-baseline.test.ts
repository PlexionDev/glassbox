/**
 * D-438: pending bills never enter the current-law baseline. A current-law run on the committed offline samples gives the
 * same figures (every block of the run file; only the run's identity may differ) when no pending bill definition is
 * present and when an extra one is added, as in the repository as it stands.
 *
 * How bills reach a run: a bill is a set of command-line flags (bills/definitions/<bill>.json, overlay.command), applied
 * only when a bill run passes them. The one thing cli/ reads from bills/definitions on every run is the district
 * allocation basis (cli/district-increments.ts basisPlaces: the places any bill run excludes, D-229), a geographic split
 * rule for scenario increments; the "without" case keeps that list as a stub file with no bill in it (the E-181 split
 * file requires it). bills/pending (other states' pending bills, D-372) is read by no run. Offline: the fixture tables are
 * built from data/sample by the pipeline's fixture mode, then three short runs, each from its own copy of the tree
 * (symbolic links to the repository, with bills/ rebuilt).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const ROOT = join(import.meta.dirname, "..", "..");
const root = mkdtempSync(join(tmpdir(), "pending-bills-baseline-"));
test.after(() => rmSync(root, { recursive: true, force: true }));

/** A copy of the tree whose bills/ keeps everything but definitions/ and pending/, which `defs` replaces. */
function tree(name: string, defs: Record<string, unknown>): string {
  const dir = join(root, name);
  mkdirSync(join(dir, "bills", "definitions"), { recursive: true });
  for (const f of readdirSync(ROOT)) if (f !== "bills" && f !== ".git") symlinkSync(join(ROOT, f), join(dir, f));
  for (const f of readdirSync(join(ROOT, "bills"))) if (f !== "definitions" && f !== "pending") symlinkSync(join(ROOT, "bills", f), join(dir, "bills", f));
  for (const [f, v] of Object.entries(defs)) writeFileSync(join(dir, "bills", "definitions", f), JSON.stringify(v));
  return dir;
}

test("source: cli/ and model/ read bills/ only for the district allocation basis", () => {
  const files = [...readdirSync(join(ROOT, "cli")).map((f) => `cli/${f}`), ...readdirSync(join(ROOT, "model", "src")).map((f) => `model/src/${f}`)]
    .filter((f) => f.endsWith(".ts"));
  const readers = files.filter((f) => {
    const code = readFileSync(join(ROOT, f), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
    return /["'`]bills\//.test(code);
  });
  assert.deepEqual(readers.sort(), ["cli/district-increments.ts", "cli/run.ts"]);
  const run = readFileSync(join(ROOT, "cli", "run.ts"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
  assert.deepEqual([...run.matchAll(/["'`]bills\/[^"'`]*/g)].map((m) => m[0]), ['"bills/definitions'], "cli/run.ts: only the live cache key hashes the folder");
  assert.match(readFileSync(join(ROOT, "cli", "district-increments.ts"), "utf8"), /export function basisPlaces\(stateFips: string, defsDir = "bills\/definitions"\)/);
});

test("a current-law run's figures are identical without any pending bill definition and with an extra one", { timeout: 300_000 }, () => {
  const data = spawnSync("uv", ["run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", join(root, "data")], { cwd: ROOT, encoding: "utf8" });
  assert.equal(data.status, 0, data.stderr);
  const real = Object.fromEntries(readdirSync(join(ROOT, "bills", "definitions")).filter((f) => f.endsWith(".json"))
    .map((f) => [f, JSON.parse(readFileSync(join(ROOT, "bills", "definitions", f), "utf8")) as unknown]));
  const basis = [...new Set(Object.values(real).flatMap((d) => [...JSON.stringify(d).matchAll(/--state 42 [^"]*?--exclude-places ([0-9:,]+)/g)].map((m) => m[1]!)))];
  assert.ok(basis.length >= 1, "a Pennsylvania bill run excludes places (the allocation basis)");
  const extra = { bill: "PA test bill (not real)", status: "pending", overlay: { scenario: "middle", set: { middle_max_units: 6 },
    command: "node cli/run.ts --state 42 --set middle_max_units=6 --middle-parking market --adu-headline all_types" } };
  const cases = {
    repository: ROOT,
    without: tree("without", { "basis.json": { allocation_basis_only: basis.map((b) => `--state 42 --exclude-places ${b}`) } }),
    extra: tree("extra", { ...real, "zz_test_pending_bill.json": extra }),
  };
  const out: Record<string, Record<string, unknown>> = {};
  for (const [name, cwd] of Object.entries(cases)) {
    const r = spawnSync(process.execPath, [join(cwd, "cli", "run.ts"), "--state", "42", "--draws", "200", "--sensitivity", "skip", "--economy", "typical",
      "--data-dir", join(root, "data", "processed"), "--out-dir", join(root, name)], { cwd, encoding: "utf8" });
    assert.equal(r.status, 0, `${name}: ${r.stderr}`);
    const run = JSON.parse(readFileSync(join(root, name, "run_42.json"), "utf8")) as Record<string, unknown>;
    assert.ok(run.baseline && run.scenarios, `${name}: a full run`);
    delete run.run_id; delete run.reproduce;
    out[name] = run;
  }
  assert.deepEqual(out.without, out.repository, "no pending bill definition: same figures");
  assert.deepEqual(out.extra, out.repository, "an extra pending bill definition: same figures");
});
