/**
 * All states (LENSES-MOTOR-BUILD.md V8): every state and DC is listed; a no-inspection state (D-157) is withheld before
 * its run is read (a file that cannot be parsed sits at its path and is never opened); each computed lens notes its
 * coverage (basis, checks with an input out of those that apply).
 */

import { strict as assert } from "node:assert";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { allStates } from "../src/cli.ts";
import { MASKED_STATES, STATE_ABBR } from "../src/inputs.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CFG = JSON.parse(readFileSync(join(PKG, "results.json"), "utf8"));

test("every state and DC listed; masked states withheld unread; coverage noted per lens", () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-all-"));
  try {
    mkdirSync(join(dir, "42"));
    writeFileSync(join(dir, "42", "run_42.json"), readFileSync(join(PKG, "fixtures/run/synthetic_run_42.json")));
    for (const f of MASKED_STATES) { mkdirSync(join(dir, f)); writeFileSync(join(dir, f, `run_${f}.json`), "not json"); }
    const rows = allStates(dir, dir, CFG);
    assert.equal(rows.length, Object.keys(STATE_ABBR).length);
    assert.equal(rows.length, 51);
    for (const f of MASKED_STATES) assert.equal(rows.find((r) => r.state_fips === f)!.status, "withheld until the no-inspection rule lifts (D-157)");
    const pa = rows.find((r) => r.state_fips === "42")!;
    assert.equal(pa.status, "computed");
    if (pa.status !== "computed") return;
    assert.equal(pa.results.length, 5);
    for (const r of pa.results) for (const l of r.strip) assert.ok(l.coverage.with_input <= l.coverage.applicable && ["full", "limited", "interim basis"].includes(l.basis), `${r.id} ${l.lens}`);
    assert.equal(pa.results[0]!.strip[0]!.basis, "limited", "no law output in this root: Rules limited");
    assert.equal(rows.find((r) => r.state_fips === "33")!.status, "no run");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
