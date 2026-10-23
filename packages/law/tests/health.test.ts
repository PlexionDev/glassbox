/**
 * All-jurisdictions health check (LAW-MOTOR-BUILD.md L8; D-198): offline, from stored snapshots; it fails when a
 * jurisdiction has no snapshot, and passes on the acquired corpus (when one is stored).
 */

import { strict as assert } from "node:assert";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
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

test("health check reports a stale snapshot after a failed or newer acquisition attempt", { skip: !existsSync(join(ROOT, "data/law/wy/latest.json")) && "corpus not acquired (make law-data)" }, () => {
  const tmp = mkdtempSync(join(tmpdir(), "glassbox-law-stale-"));
  cpSync(join(ROOT, "data/law"), join(tmp, "data/law"), { recursive: true, dereference: true });  // a copy, never a link into the stored corpus
  mkdirSync(join(tmp, "data/law/_review"), { recursive: true });
  const statusPath = join(tmp, "data/law/_review/acquire_status.json");
  const st = existsSync(statusPath) ? JSON.parse(readFileSync(statusPath, "utf8")) : { jurisdictions: {} };
  st.jurisdictions.WY = { attempt_date: "2099-01-01", ok: false, detail: "acquire failed: HTTP 503" };
  writeFileSync(statusPath, JSON.stringify(st));
  const log = console.log, err = console.error; const out: string[] = [];
  console.log = (x: string) => out.push(x); console.error = (x: string) => out.push(x);
  try { assert.equal(health(tmp, CFG_PATH), 1); } finally { console.log = log; console.error = err; }
  const wyDate = JSON.parse(readFileSync(join(ROOT, "data/law/wy/latest.json"), "utf8")).snapshot_date;  // the stored date, not a constant
  assert.ok(out.join("\n").includes(`FAIL WY: stored snapshot ${wyDate} is stale`));
});

test("health check reports a demotion (changed robots or terms on re-pull) with its reason", { skip: !existsSync(join(ROOT, "data/law/wy/latest.json")) && "corpus not acquired (make law-data)" }, () => {
  const tmp = mkdtempSync(join(tmpdir(), "glassbox-law-demoted-"));
  cpSync(join(ROOT, "data/law"), join(tmp, "data/law"), { recursive: true, dereference: true });  // a copy, never a link into the stored corpus
  const latest = JSON.parse(readFileSync(join(tmp, "data/law/wy/latest.json"), "utf8"));  // the stored snapshot, whatever its date
  const prev = JSON.parse(readFileSync(join(tmp, "data/law/wy", latest.snapshot), "utf8"));
  const items = Object.fromEntries(Object.keys(prev.coverage.items).map((k) => [k, { status: "limited", note: "demoted on 2099-01-01: robots.txt of wyoleg.gov changed since review" }]));
  const demoted = { ...prev, snapshot_date: "2099-01-01", records: Object.fromEntries(Object.keys(prev.records).map((k) => [k, []])),
    coverage: { tier: "limited", items, demoted: { date: "2099-01-01", from_tier: "partial", previous_snapshot: latest.snapshot_date, reason: "robots.txt of wyoleg.gov changed since review" } } };
  mkdirSync(join(tmp, "data/law/wy/2099-01-01"), { recursive: true });
  writeFileSync(join(tmp, "data/law/wy/2099-01-01/snapshot.json"), JSON.stringify(demoted));
  writeFileSync(join(tmp, "data/law/wy/latest.json"), JSON.stringify({ snapshot_date: "2099-01-01", snapshot: "2099-01-01/snapshot.json" }));
  const st = join(tmp, "data/law/_review/acquire_status.json");
  if (existsSync(st)) { const s = JSON.parse(readFileSync(st, "utf8")); delete s.jurisdictions.WY; writeFileSync(st, JSON.stringify(s)); }
  const log = console.log, err = console.error; const out: string[] = [];
  console.log = (x: string) => out.push(x); console.error = (x: string) => out.push(x);
  try { assert.equal(health(tmp, CFG_PATH), 0, out.join("\n")); } finally { console.log = log; console.error = err; }
  assert.ok(out.join("\n").includes("DEMOTED WY: demoted on 2099-01-01 from partial: robots.txt of wyoleg.gov changed since review"));
});

test("a source the guard refused at acquisition is shown as not acquired, not as a failure (D-270)", { skip: !CFG && "no pipeline/law beside the package" }, () => {
  const tmp = mkdtempSync(join(tmpdir(), "glassbox-law-refused-"));
  mkdirSync(join(tmp, "data/law/_review"), { recursive: true });
  writeFileSync(join(tmp, "data/law/_review/acquire_status.json"), JSON.stringify({ jurisdictions: {
    AL: { attempt_date: "2026-10-23", ok: false, detail: "not acquired: AccessRefused: crawl delay", refused_by_guard: "AccessRefused: crawl delay" },
    AK: { attempt_date: "2026-10-23", ok: false, detail: "acquire failed: HTTP 503" } } }));
  const log = console.log, err = console.error; const out: string[] = [];
  console.log = (s: string) => out.push(s); console.error = (s: string) => out.push(s);
  try { health(tmp, CFG_PATH); } finally { console.log = log; console.error = err; }
  const text = out.join("\n");
  assert.ok(text.includes("NOT ACQUIRED AL: not acquired: refused by the source guard (AccessRefused: crawl delay, 2026-10-23)"), text.slice(0, 400));
  assert.ok(!text.includes("FAIL AL:"));
  assert.ok(text.includes("FAIL AK: no stored snapshot"));  // a failure that is not a refusal still fails
});
