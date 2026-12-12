// D-157: the app's fixture and demo bundles must not hold a no-inspection state; the Vite build runs this check.
import { FIXTURE_RULE } from "../fixtures/no-inspection-fixture.ts";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { assertNoMaskedBundles, checkBundles, loadMaskedStates } from "../../app/scripts/no-inspection-check.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const RULE = FIXTURE_RULE; // D-284: the live rule is lifted; the check is tested on the fixture rule
const states = loadMaskedStates(RULE);

function bundle(files: Record<string, unknown>): string {
  const dir = mkdtempSync(join(tmpdir(), "bundle-"));
  for (const [rel, doc] of Object.entries(files)) {
    const p = join(dir, rel);
    mkdirSync(join(p, ".."), { recursive: true });
    writeFileSync(p, typeof doc === "string" ? doc : JSON.stringify(doc));
  }
  return dir;
}

// D-284 lifted the no-inspection rule for Washington, North Carolina and Michigan (Montana stays sealed); the national
// view already names them. Coordinator rulings (D-442, 2026-11-27): their legislators' names and their bill status
// records are not permit outcomes, so the members files of those three states, and those three states' entries in the
// bill watch file, are exempt here; nothing for Montana, and no other file for these states.
const MEMBERS_EXEMPT = ["bundles/members/wa.json", "bundles/members/nc.json", "bundles/members/mi.json"];
const WATCH_FILE = "bundles/bill_watch.json";
const WATCH_EXEMPT_STATES = ["MI", "NC", "WA"];
/** The bill watch file with the exempt states' entries removed: what the guard must find clean. */
function watchWithoutExempt(): string {
  const w = JSON.parse(readFileSync(join(ROOT, "app", "public", WATCH_FILE), "utf8")) as { states: Record<string, unknown> };
  for (const s of WATCH_EXEMPT_STATES) delete w.states[s];
  return bundle({ [WATCH_FILE]: w });
}
// D-284 lifted the rule for these three and D-460 (states lane) puts them on the site; Montana stays guarded (D-374).
const LIFTED = ["WA", "NC", "MI"];
test("the committed app bundles hold no no-inspection state", () => {
  assert.ok(states.some((s) => s.abbr === "MT") && !LIFTED.includes("MT"));
  const found = checkBundles(join(ROOT, "app", "public"), states.filter((s) => !LIFTED.includes(s.abbr)));
  assert.deepEqual(found.filter((m) => !MEMBERS_EXEMPT.some((f) => m.startsWith(`${f}:`)) && !m.startsWith(`${WATCH_FILE}:`)), []);
  // the bill watch file passes once its exempt entries are taken out, so only those entries are exempt
  assert.deepEqual(checkBundles(watchWithoutExempt(), states), []);
});

test("the bill watch exemption covers the Michigan, North Carolina and Washington entries only, never Montana", () => {
  const w = JSON.parse(readFileSync(join(ROOT, "app", "public", WATCH_FILE), "utf8")) as { states: Record<string, unknown> };
  assert.ok(!("MT" in w.states), "no Montana entry in the bill watch file");
  assert.deepEqual([...WATCH_EXEMPT_STATES].sort(), ["MI", "NC", "WA"]);
  // a Montana entry would still be refused after the exempt entries are removed
  const withMt = { states: { ...w.states, MT: { name: "Montana", state: "MT" } } };
  for (const s of WATCH_EXEMPT_STATES) delete (withMt.states as Record<string, unknown>)[s];
  assert.ok(checkBundles(bundle({ [WATCH_FILE]: withMt }), states).length > 0, "a Montana entry is refused");
});

test("the members exemption covers three members files only, never Montana", () => {
  assert.deepEqual(MEMBERS_EXEMPT.map((f) => f.split("/").pop()).sort(), ["mi.json", "nc.json", "wa.json"]);
  assert.ok(MEMBERS_EXEMPT.every((f) => f.startsWith("bundles/members/")));
  assert.ok(!existsSync(join(ROOT, "app", "public", "bundles", "members", "mt.json")), "no Montana members file");
  // a members file for Montana, or any other file for an exempt state, is still refused
  const dir = bundle({ "bundles/members/mt.json": { state: "MT", members: [] }, "bundles/other/wa.json": { state: "Washington" } });
  const bad = checkBundles(dir, states).filter((m) => !MEMBERS_EXEMPT.some((f) => m.startsWith(`${f}:`)));
  assert.ok(bad.some((m) => m.startsWith("bundles/members/mt.json")) && bad.some((m) => m.startsWith("bundles/other/wa.json")), bad.join("; "));
});

test("a bundle for each masked state is refused (manifest FIPS, state name, county ids, file names)", () => {
  for (const s of states) {
    assert.ok(checkBundles(bundle({ "demo/manifest.json": { state: "Demo", state_fips: s.fips } }), states).length > 0, `${s.fips} fips`);
    assert.ok(checkBundles(bundle({ "demo/manifest.json": { state: s.name, state_fips: "00" } }), states).length > 0, `${s.name} name`);
    assert.ok(checkBundles(bundle({ "demo/crosswalk.json": [{ geoid: `${s.fips}063`, share: 1 }] }), states).length > 0, `${s.fips} county`);
    assert.ok(checkBundles(bundle({ [`demo/run_${s.fips}.json`]: {} }), states).length > 0, `${s.fips} file name`);
    assert.ok(checkBundles(bundle({ "demo/manifest.json": { state_fips: Number(s.fips) } }), states).length > 0, `${s.fips} numeric fips`);
    assert.ok(checkBundles(bundle({ "demo/manifest.json": { state: s.fips } }), states).length > 0, `${s.fips} in "state"`);
    assert.ok(checkBundles(bundle({ "demo/counties.csv": `geoid,share\n${s.fips}063,1\n` }), states).length > 0, `${s.fips} csv`);
    assert.ok(checkBundles(bundle({ "demo/shapes.geojson": { features: [{ properties: { STATEFP: s.fips } }] } }), states).length > 0, `${s.fips} geojson`);
    assert.ok(checkBundles(bundle({ "demo/data.js": `export const d = { state_fips: "${s.fips}" };` }), states).length > 0, `${s.fips} js`);
  }
});

test("clean bundles in every format pass (no false alarm on 4-digit ids or other states)", () => {
  const dir = bundle({ "demo/manifest.json": { state: "Pennsylvania", state_fips: 42, district: "5301" },
    "demo/counties.csv": "geoid,share\n42003,1\n", "demo/data.js": "export const d = { state_fips: \"42\", n: 53 };" });
  assert.deepEqual(checkBundles(dir, states), []);
});

test("the build check throws without quoting values, and passes a clean bundle", () => {
  const dir = bundle({ "demo/manifest.json": { state: "Washington", state_fips: "53", total: 917253 } });
  assert.throws(() => assertNoMaskedBundles(dir, RULE), (e: Error) => /D-157/.test(e.message) && !e.message.includes("917253"));
  assert.doesNotThrow(() => assertNoMaskedBundles(bundle({ "demo/manifest.json": { state: "Pennsylvania", state_fips: "42" } }), RULE));
});

test("the Vite build runs the check", () => {
  const cfg = readFileSync(join(ROOT, "app", "vite.config.ts"), "utf8");
  assert.match(cfg, /plugins: \[noInspection\(\)/);
  assert.match(cfg, /buildStart\(\) \{[^\n]*\n\s*assertNoMaskedBundles/);
  assert.doesNotMatch(cfg.slice(cfg.indexOf("function noInspection")), /^\s*apply: "build",\s*\n\s*buildStart/m);
});
