// D-433: the national map (/national/, app/lib/national.ts, app/src/components/NationalMap.tsx). Every figure it shows is
// the committed run file's own value (R14: path, JSON Pointer and SHA-256 recorded in bundles/hero.json, re-read here),
// the colour classes are fixed, the shapes are plain SVG paths (no WebGL), and the page is in the navigation and the build.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import type { HeroBundle } from "../../app/lib/hero.ts";
import { FREEZE } from "../../app/lib/freeze.ts";
import { NATIONAL_BREAKS, NATIONAL_CLASSES, SMALL_AREA, STATES_WITH_PAGES, albers, classOf, nationalRows, rangeWords, statePaths, yearsWords } from "../../app/lib/national.ts";
import { hasCode } from "../../app/lib/plain.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const RUN_IDS = (JSON.parse(readFileSync(join(ROOT, "validation/run_ids.json"), "utf8")) as { runs: Record<string, { run_id: string }> }).runs;
const APP = join(ROOT, "app");
const hero = JSON.parse(readFileSync(join(APP, "public", "bundles", "hero.json"), "utf8")) as HeroBundle & { freeze_tag: string; model_code_sha256: string };
const geo = JSON.parse(readFileSync(join(APP, "public", "hero", "geo.json"), "utf8")) as { land: { features: { properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }[] } };
const ptr = (doc: unknown, p: string) => p.split("/").slice(1).reduce<unknown>((o, k) => (o as Record<string, unknown>)[k.replace(/~1/g, "/").replace(/~0/g, "~")], doc);

test("every state's figure equals its committed run file at the recorded pointer, and the file's SHA-256 matches", () => {
  const rows = nationalRows(hero);
  // every state and DC except Montana, which is sealed and carries no figure (front lane)
  assert.equal(rows.length, 50);
  assert.equal(new Set(rows.map((r) => r.abbr)).size, 50);
  assert.ok(!rows.some((r) => r.abbr === "MT"));
  for (const r of rows) {
    const buf = readFileSync(join(ROOT, r.path));
    assert.equal(createHash("sha256").update(buf).digest("hex"), r.sha256, `${r.abbr}: ${r.path} SHA-256`);
    const run = JSON.parse(buf.toString("utf8")) as { run_id: string };
    // lane oneid: a committed copy keeps its own ID in the file; the row names the run whose figures it holds (validation/run_ids.json)
    assert.equal(run.run_id, r.copyRunId ?? r.runId, `${r.abbr}: run ID`);
    if (r.copyRunId) assert.equal(RUN_IDS[r.copyRunId]?.run_id, r.runId, `${r.abbr}: committed copy of run ${r.runId}`);
    const q = ptr(run, r.pointer) as { p10: number; p50: number; p90: number };
    assert.deepEqual([r.p10, r.p50, r.p90], [q.p10, q.p50, q.p90], `${r.abbr}: figures`);
    assert.ok(r.p10 <= r.p50 && r.p50 <= r.p90, r.abbr);
    assert.equal(r.cls, classOf(r.p50));
  }
  // alphabetical by name: the table, the State list and the keyboard all follow it
  assert.deepEqual(rows.map((r) => r.name), [...rows.map((r) => r.name)].sort((a, b) => a.localeCompare(b)));
  assert.deepEqual(rows.filter((r) => r.hasPages).map((r) => r.abbr).sort(), [...STATES_WITH_PAGES].sort());
});

test("the figures file is on the current model version", () => {
  assert.equal(hero.freeze_tag, FREEZE.tag);
  assert.equal(hero.model_code_sha256, FREEZE.model);
  assert.equal(yearsWords(hero.forecast_years), "2027 to 2031");
});

test("fixed colour classes: five classes, fixed breaks, plain labels", () => {
  assert.deepEqual([...NATIONAL_BREAKS], [25_000, 50_000, 100_000, 250_000]);
  assert.deepEqual(NATIONAL_CLASSES.map((c) => c.label), ["Under 25,000", "25,000 to 49,999", "50,000 to 99,999", "100,000 to 249,999", "250,000 or more"]);
  assert.deepEqual([0, 24_999, 25_000, 49_999, 50_000, 99_999, 100_000, 249_999, 250_000, 5_000_000].map(classOf), [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]);
  for (const c of NATIONAL_CLASSES) { assert.doesNotMatch(c.label, /[–—]/); assert.ok(!hasCode(c.label)); }
  // the app's range wording, and a zero reads 0
  assert.equal(rangeWords({ p10: 120694, p50: 138620, p90: 169533 }), "121,000 to 170,000 (median 139,000)");
  assert.equal(rangeWords({ p10: 0, p50: 0, p90: 0 }), "0 to 0 (median 0)");
});

test("state shapes: 51 SVG paths inside the drawing, north up, Washington DC kept as a tappable marker", () => {
  const s = statePaths(geo.land.features, 960, 600);
  assert.equal(s.length, 51);
  for (const x of s) {
    assert.match(x.d, /^M[\d.]+,[\d.]+L/, x.abbr);
    for (const m of x.d.matchAll(/(-?[\d.]+),(-?[\d.]+)/g)) { const px = Number(m[1]), py = Number(m[2]); assert.ok(px >= 0 && px <= 960 && py >= 0 && py <= 600, `${x.abbr} ${px},${py}`); }
  }
  const at = (a: string) => s.find((x) => x.abbr === a)!;
  assert.ok(at("MN").cy < at("TX").cy, "north is up");
  assert.ok(at("CA").cx < at("PA").cx, "west is left");
  assert.ok(at("DC").area < SMALL_AREA, "DC gets a marker (NationalMap draws one below SMALL_AREA)");
  assert.deepEqual(s.filter((x) => x.area < SMALL_AREA).map((x) => x.abbr), ["DC"]);
  const [x0, y0] = albers(-96, 37.5); assert.ok(Math.abs(x0) < 1e-9 && Math.abs(y0) < 1e-9, "projection centre");
});

test("the page: plain SVG (no WebGL), keyboard and tap readings, a table with every source, in the navigation and the build", () => {
  const c = readFileSync(join(APP, "src", "components", "NationalMap.tsx"), "utf8");
  assert.doesNotMatch(c, /from "(?:maplibre-gl|three|deck\.gl|@deck\.gl\/[\w-]+)"|import\("maplibre-gl"\)|getContext\("webgl/, "no WebGL dependency");
  for (const k of ['role="option"', "aria-selected", "tabIndex", "onKeyDown", "ArrowRight", "Home", "End", "onClick", "<table", "<caption>", 'scope="col"', 'scope="row"', "data-path", "data-run", "r.path", "r.pointer", "r.runId", "nat-legend", 'aria-live="polite"'])
    assert.ok(c.includes(k), `NationalMap.tsx: ${k}`);
  assert.ok(readFileSync(join(APP, "src", "entries", "national.tsx"), "utf8").includes("<Shell>"), "the freeze footer and navigation come from Shell");
  assert.match(readFileSync(join(APP, "src", "components", "siteLinks.ts"), "utf8"), /\["national\/", "National map"\]/); // D-436: the menu list moved out of Shell.tsx
  assert.match(readFileSync(join(APP, "vite.config.ts"), "utf8"), /national: resolve\(root, "national\/index\.html"\)/);
  assert.doesNotMatch(readFileSync(join(APP, "vite.config.ts"), "utf8"), /hero-prototype\/index\.html/, "the 3D motion study stays out of the build");
  assert.match(readFileSync(join(ROOT, "tools", "f5_live_check.ts"), "utf8"), /"\/national\/"/, "the live check opens the page");
  assert.doesNotMatch(c, /<tr[^>]*aria-selected/, "aria-selected only on the map's options, never on a plain table row");
  const css = readFileSync(join(APP, "src", "theme", "national.css"), "utf8");
  assert.match(css, /@media \(max-width: 54rem\) \{ \.nat-grid \{ grid-template-columns: minmax\(0, 1fr\)/, "phone layout (D-561: the redesign's single-column breakpoint)");
  assert.match(css, /nat-outline-focus/, "visible focus on the map");
});
