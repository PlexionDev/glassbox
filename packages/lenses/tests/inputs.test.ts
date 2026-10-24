/**
 * Inputs (LENSES-MOTOR-BUILD.md §4.2–4.3, §5): published outputs read through schemas, partial inputs labeled
 * ("interim basis", "limited"), masked states pass/fail only, and the package running alone.
 */

import "./masked-fixture.ts"; // D-284: masking machinery tested on the fixture list
import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INTERIM_NOTE, LIMITED_NOTE, loadInputs, MASKED_NOTE, MASKED_STATES, SCHEMAS } from "../src/inputs.ts";
import { validate } from "../src/jsonschema.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const RUN = join(PKG, "fixtures/run/synthetic_run_42.json");
const REACH = join(PKG, "fixtures/law/reach.json");
const LOOP = join(PKG, "fixtures/law/loopholes.json");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));

function tmpJson(doc: unknown): { path: string; done: () => void } {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-"));
  const path = join(dir, "doc.json");
  writeFileSync(path, JSON.stringify(doc));
  return { path, done: () => rmSync(dir, { recursive: true, force: true }) };
}

test("full inputs: run and law outputs read, hashed and recorded; Money and Builder on interim basis", () => {
  const { record, run, law } = loadInputs({ run: RUN, lawReach: REACH, lawLoopholes: LOOP, root: PKG });
  assert.deepEqual(validate(SCHEMAS.inputs, record), []);
  assert.equal(record.view, "full");
  assert.deepEqual(record.basis, { rules: "full", site: "full", market: "full", money: "interim basis", builder: "interim basis" });
  assert.deepEqual(record.notes, [INTERIM_NOTE]);
  assert.equal(record.sources.run.path, "fixtures/run/synthetic_run_42.json");
  assert.match(record.sources.law_reach!.sha256, /^[0-9a-f]{64}$/);
  assert.equal(record.sources.turbo, null);
  assert.equal(record.run_id, "0123456789ab");
  assert.ok(run && law.reach && law.loopholes && law.durability === null);
});

test("partial inputs: no law output for the state -> Rules 'limited'", () => {
  const { record, law } = loadInputs({ run: RUN, root: PKG });
  assert.equal(record.basis.rules, "limited");
  assert.deepEqual(record.notes, [LIMITED_NOTE, INTERIM_NOTE]);
  assert.ok(!law.reach && !law.loopholes);
  assert.equal(loadInputs({ run: RUN, lawLoopholes: LOOP, root: PKG }).record.basis.rules, "full", "loophole findings alone are law data");
  assert.equal(loadInputs({ run: RUN, lawDurability: join(PKG, "../../docs/generated/runs/pa_durability.json"), root: PKG }).record.basis.rules, "limited", "the durability comparison alone has no reach or findings");
});

test("law -> lenses: a starter-bill loophole output (findings under targets) is read as law data", () => {
  const LI = [{ jurisdiction: "PA", snapshot_date: "2026-01-01" }];
  const t = tmpJson({ law_package_version: "0.0.0", snapshot_date: "2026-01-01", law_inputs: LI, targets: [{ name: "Starter bill: synthetic", findings: [{ category: "fees", status: "closed" }] }],
    estimates: [{ bill: "Starter bill: synthetic", category: "slow_review", p50: 1, pending: ["synthetic_input"] }] });
  try {
    assert.equal(loadInputs({ run: RUN, lawLoopholes: t.path, root: PKG }).record.basis.rules, "full");
  } finally { t.done(); }
  const none = tmpJson({ law_package_version: "0.0.0", snapshot_date: "2026-01-01", law_inputs: LI });
  try {
    assert.throws(() => loadInputs({ run: RUN, lawLoopholes: none.path, root: PKG }), /at least one alternative/, "neither findings nor targets");
  } finally { none.done(); }
});

test("a law-package output for another state is refused, never labeled full", () => {
  const reach = readJson(REACH);
  reach.law_inputs = [{ jurisdiction: "NH", snapshot_date: "2026-01-01" }];
  const t = tmpJson(reach);
  try {
    assert.throws(() => loadInputs({ run: RUN, lawReach: t.path, root: PKG }), /is for NH, not the run's state PA/);
  } finally { t.done(); }
});

test("the input-record schema itself keeps masked and unmasked records apart", () => {
  const { record } = loadInputs({ run: RUN, root: PKG });
  assert.deepEqual(validate(SCHEMAS.inputs, record), []);
  assert.ok(validate(SCHEMAS.inputs, { ...record, view: "pass_fail_only" }).length > 0, "unmasked record with the masked view");
  assert.ok(validate(SCHEMAS.inputs, { ...record, masked: true, view: "pass_fail_only" }).length > 0, "masked record carrying run_id");
  const { run_id: _r, model_code_sha256: _m, ...bare } = record;
  assert.ok(validate(SCHEMAS.inputs, bare).length > 0, "unmasked record without run_id");
});

test("masked states (D-157): no value read, pass/fail only, record schema-valid", () => {
  const base = readJson(RUN);
  for (const fips of MASKED_STATES) {
    const t = tmpJson({ ...base, state_fips: fips, reproduce: { ...base.reproduce, command: `node cli/run.ts --state ${fips}` } });
    try {
      const { record, run, law } = loadInputs({ run: t.path, lawReach: REACH, lawLoopholes: LOOP, root: PKG });
      assert.equal(run, null);
      assert.deepEqual(law, { reach: null, loopholes: null, durability: null });
      assert.equal(record.view, "pass_fail_only");
      assert.ok(record.masked && !("run_id" in record) && !("model_code_sha256" in record));
      assert.deepEqual(record.notes, [MASKED_NOTE]);
      assert.deepEqual(validate(SCHEMAS.inputs, record), []);
      assert.ok(!JSON.stringify(record).includes("450000"), "no result value in the record");
    } finally { t.done(); }
  }
  // Recognised from the bytes before parsing: a masked file that is not even valid JSON past its state code is not parsed.
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-"));
  try {
    const f = join(dir, "run.json");
    writeFileSync(f, `{"run_id": "0123456789ab", "state_fips": "${MASKED_STATES[0]}", "baseline": NOT JSON`);
    assert.equal(loadInputs({ run: f, root: PKG }).record.view, "pass_fail_only");
    // A masked code after a nested unmasked one is still caught before parsing (the file is not valid JSON).
    writeFileSync(f, `{"run_id": "0123456789ab", "x": {"state_fips": "42"}, "state_fips": "${MASKED_STATES[1]}", NOT JSON`);
    assert.equal(loadInputs({ run: f, root: PKG }).record.state_fips, MASKED_STATES[1]);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("documents that do not match their schema are refused", () => {
  const base = readJson(RUN);
  const refused = (doc: unknown, what: "run" | "reach" | "loop", rx: RegExp) => {
    const t = tmpJson(doc);
    try {
      assert.throws(() => loadInputs(what === "run" ? { run: t.path, root: PKG } : what === "reach" ? { run: RUN, lawReach: t.path, root: PKG } : { run: RUN, lawLoopholes: t.path, root: PKG }), rx);
    } finally { t.done(); }
  };
  refused({ ...base, run_id: "x" }, "run", /run-file\.schema\.json/);
  refused({ ...base, state_fips: "PA" }, "run", /FIPS/);
  refused({ ...base, value_gap: { counties: [{ geoid: "42001", gap_per_home: { p50: "big" } }] } }, "run", /run-file/);
  const reach = readJson(REACH);
  reach.results[0].reach.rows[0].covered = "maybe";
  refused(reach, "reach", /law-reach/);
  const loop = readJson(LOOP);
  loop.findings["Synthetic Bill 1"][0].status = "ajar";
  refused(loop, "loop", /law-loopholes/);
});

test("standalone: the package copied alone checks its register and reads a run", () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-alone-"));
  try {
    const copy = join(dir, "lenses");
    cpSync(PKG, copy, { recursive: true, dereference: true });
    const run = (...args: string[]) => execFileSync(process.execPath, [join(copy, "src/cli.ts"), ...args], { cwd: dir, encoding: "utf8" });
    assert.match(run("thresholds-check"), /PASS/);
    assert.match(run("status", "--root", dir), /model: not present; law package: not present; turbocharger: not adopted/);
    const rec = JSON.parse(run("inputs", "--run", join(copy, "fixtures/run/synthetic_run_42.json"), "--root", dir));
    assert.equal(rec.basis.rules, "limited");
    assert.equal(rec.basis.money, "interim basis");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
