/**
 * All-jurisdictions health check (LAW-MOTOR-BUILD.md L8; D-198): offline, from stored snapshots; it fails when a
 * jurisdiction has no snapshot, and passes on the acquired corpus (when one is stored).
 */

import { strict as assert } from "node:assert";
import { existsSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { health } from "../src/cli.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const CFG_PATH = join(ROOT, "pipeline/law/jurisdictions.json");
const CFG = existsSync(CFG_PATH) ? JSON.parse(readFileSync(CFG_PATH, "utf8")) : null;  // absent in a standalone copy of the package

test("config: 50 states and DC, each with an adapter; every limited one explained", { skip: !CFG && "no pipeline/law beside the package" }, () => {
  assert.equal(CFG.jurisdictions.length, 51);
  for (const j of CFG.jurisdictions) {
    assert.ok(["pa", "nh", "generic", "limited"].includes(j.adapter), j.abbr);
    if (j.adapter === "limited") assert.ok(j.limited.reason.length > 40, j.abbr);
  }
});

test("health check fails when snapshots are missing", { skip: !CFG && "no pipeline/law beside the package" }, () => {
  const empty = mkdtempSync(join(tmpdir(), "glassbox-law-health-"));
  const log = console.log, err = console.error; const out: string[] = [];
  console.log = (s: string) => out.push(s); console.error = (s: string) => out.push(s);
  try { assert.equal(health(empty, CFG_PATH), 1); } finally { console.log = log; console.error = err; }
  assert.ok(out.join("\n").includes("FAIL AL: no stored snapshot"));
});

test("health check passes on the acquired corpus", { skip: !existsSync(join(ROOT, "data/law/wy/latest.json")) && "corpus not acquired (make law-data)" }, () => {
  const log = console.log; const out: string[] = []; console.log = (s: string) => out.push(s);
  try { assert.equal(health(ROOT), 0, out.join("\n")); } finally { console.log = log; }
});
