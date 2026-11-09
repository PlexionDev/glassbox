/**
 * D-367 (review M4b): a real run on the committed offline samples is byte-identical with and without --ledger-dump, so
 * the dump cannot move a figure or a run ID; and the dump it writes holds every economy. Runs offline: the fixture
 * tables are built from data/sample by the pipeline's fixture mode (as make golden-ci does), then two short runs.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const root = mkdtempSync(join(tmpdir(), "ledger-dump-fixture-"));
test.after(() => rmSync(root, { recursive: true, force: true }));

test("a fixture run is byte-identical with and without --ledger-dump, and the dump holds every economy", { timeout: 300_000 }, () => {
  const data = spawnSync("uv", ["run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", join(root, "data")], { encoding: "utf8" });
  assert.equal(data.status, 0, data.stderr);
  // both bills' flags in one run, so the dump writes ADU types, missing middle, parking and baseline
  const flags = ["cli/run.ts", "--state", "42", "--draws", "200", "--sensitivity", "skip", "--economy", "typical", "--adu-headline", "all_types",
    "--set", "middle_max_units=4", "--middle-parking", "market", "--data-dir", join(root, "data", "processed")];
  const off = spawnSync(process.execPath, [...flags, "--out-dir", join(root, "off")], { encoding: "utf8" });
  assert.equal(off.status, 0, off.stderr);
  const on = spawnSync(process.execPath, [...flags, "--out-dir", join(root, "on"), "--ledger-dump", join(root, "dump")], { encoding: "utf8" });
  assert.equal(on.status, 0, on.stderr);
  const a = readFileSync(join(root, "off", "run_42.json")), b = readFileSync(join(root, "on", "run_42.json"));
  assert.ok(a.equals(b), "run file differs with --ledger-dump");
  for (const f of ["geo", "typical", "expansion", "downturn"]) assert.ok(existsSync(join(root, "dump", `${f}.json`)) && existsSync(join(root, "dump", `${f}.bin`)), f);
  const typical = JSON.parse(readFileSync(join(root, "dump", "typical.json"), "utf8")) as { adu_parts: unknown[]; index: Record<string, unknown> };
  assert.ok(typical.adu_parts.length >= 2 && "middle_rate/0" in typical.index && "parking/0/0" in typical.index);
  // and the dump needs an economy, so it can never be written by a run that lacks one
  const noEcon = spawnSync(process.execPath, [...flags.filter((x, i) => x !== "--economy" && flags[i - 1] !== "--economy"), "--out-dir", join(root, "x"), "--ledger-dump", join(root, "dump2")], { encoding: "utf8" });
  assert.notEqual(noEcon.status, 0);
  assert.match(noEcon.stderr, /--ledger-dump needs --economy/);
});
