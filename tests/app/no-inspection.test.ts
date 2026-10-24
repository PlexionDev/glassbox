// D-157: the app's fixture and demo bundles must not hold a no-inspection state; the Vite build runs this check.
import { FIXTURE_RULE } from "../fixtures/no-inspection-fixture.ts";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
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

test("the committed app bundles hold no no-inspection state", () => {
  assert.deepEqual(checkBundles(join(ROOT, "app", "public"), states), []);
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
