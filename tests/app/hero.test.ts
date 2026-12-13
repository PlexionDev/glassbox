// The 3D map intro (D-437, at /3d-map/ since D-453; docs/HERO-PROTOTYPE.md, app/lib/hero.ts): every figure it shows is read from the committed freeze-3
// outputs, the D-287 note is shown exactly as committed, nothing is drawn where the outputs have no figure, and the
// hero's own on-screen text has no en or em dashes and no banned words (R19).
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { areaSet, heroAnswer, housingType, labelPoint, levelMax, plain, type HeroBundle } from "../../app/lib/hero.ts";
import { buildHero } from "../../app/scripts/build-hero-bundles.ts";
import { formatCount } from "../../app/lib/stats.ts"; // D-537: home counts shown to people are rounded

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const a: AnswersFile = parseAnswers(JSON.parse(readFileSync(join(PA, "answers.json"), "utf8")));
const run = JSON.parse(readFileSync(join(ROOT, "app", "public", "bundles", "hero.json"), "utf8")) as HeroBundle;
const runFile = (rel: string) => JSON.parse(readFileSync(join(ROOT, rel), "utf8"));
const geo = JSON.parse(readFileSync(join(ROOT, "app", "public", "hero", "geo.json"), "utf8"));
const names = new Map<string, string>(geo.counties.features.map((f: { properties: { geoid: string; name: string } }) => [f.properties.geoid, f.properties.name]));
const choice = (id: string) => a.choices.find((c) => c.id === id)!;
const bundle = () => loadBundle({ json: async (p: string) => JSON.parse(readFileSync(join(PA, "districts", p), "utf8")) });

test("plain() removes en and em dashes", () => {
  assert.equal(plain("2027–2031"), "2027 to 2031");
  assert.equal(plain("Bottleneck: Rules — No decision deadline."), "Bottleneck: Rules, No decision deadline.");
});

test("the answer card reads the bundle's figures for each bill and economy", () => {
  for (const id of ["hb2186", "sb1346", "hb2185"]) for (const e of ["typical", "expansion", "downturn"] as const) {
    const c = choice(id), q = c.conditions[e]!.five_year, h = heroAnswer(a, c, e)!;
    assert.equal(h.median, `${formatCount(q.p50)} homes`);
    assert.equal(h.low, formatCount(q.p10));
    assert.equal(h.high, formatCount(q.p90));
    assert.match(h.compared, /^Compared with current law · 2027 to 2031$/);
    for (const t of [h.context, h.lead, h.tail, h.compared, h.economy, h.driver ?? "", ...h.caveats]) assert.doesNotMatch(t, /[–—]/, t);
  }
  assert.equal(heroAnswer(a, choice("hb2186"), "typical")!.median, "7,500 homes"); // D-537: shown rounded (7,501 in the run); D-488: σ drawn around its fitted value (was 8,232); model version 6 (D-452: D-440's ADU change; 8,248 from D-406, Westmoreland's flood share; 8,234 from D-363, 8,296 from D-342, 7,153 from D-334, 7,084 from D-292)
});

test("D-287: the sensitivity note is beside HB 2185 as committed, its record code removed on screen; the ADU bills show their own caveat", () => {
  const c = choice("hb2185");
  assert.ok(c.sensitivity_note?.startsWith("Sensitivity (D-287)"));
  // D-486: it sits in the "Other ways to estimate this" block, named, not among the caveats
  const h = heroAnswer(a, c, "typical")!;
  assert.ok(!h.caveats.some((x) => x.startsWith("Sensitivity")));
  const shown = h.other!.items.find((x) => x.what === "Census-basis uptake rate")!.text;
  assert.equal(shown, plain(c.sensitivity_note!));
  assert.doesNotMatch(shown, /\b[DE]-\d{2,3}\b/);
  // the note's words are all there: only the code and its brackets go
  assert.equal(shown.replace(/\W+/g, ""), c.sensitivity_note!.replace(/\(D-287\)/, "").replace(/\W+/g, ""));
  const adu = heroAnswer(a, choice("hb2186"), "typical")!;
  // D-336: the ranges label is the first caveat of every answer, before the bill's own
  assert.equal(adu.caveats.length, a.ranges ? 2 : 1);
  assert.equal(adu.caveats[a.ranges ? 1 : 0], plain(choice("hb2186").limits[0]!));
  if (a.ranges) assert.equal(adu.caveats[0], a.ranges.sum_note ? `${a.ranges.label} ${a.ranges.sum_note}` : a.ranges.label);
});

test("hero extract: compact records with run IDs and hashes; bill runs are the committed bundle's own runs", () => {
  // 50 states and DC less Montana, which is sealed (front lane, states core lane's request)
  assert.equal(run.baselines.length, 50);
  assert.ok(!run.baselines.some((b) => b.abbr === "MT"));
  assert.deepEqual(run.baselines_missing, []);
  for (const b of run.baselines) { assert.ok(b.p10 <= b.p50 && b.p50 <= b.p90, b.abbr); assert.equal(run.runs[b.run]!.draws, existsSync(join(ROOT, "docs", "generated", "runs", `${b.abbr.toLowerCase()}.json`)) ? 5000 : 1000); assert.match(run.runs[b.run]!.sha256, /^[0-9a-f]{64}$/); }
  assert.equal(run.baselines.find((b) => b.abbr === "PA")!.p50, a.context.baseline_five_year.p50);
  for (const id of ["hb2186", "sb1346", "hb2185"]) {
    const k = run.counties.PA![id]!.typical!;
    assert.equal(k.rows.length, 67);
    const c = choice(id), r = run.runs[k.run]!;
    assert.equal(r.run_id, a.runs[c.run]!.run_id);
    assert.equal(r.sha256, a.runs[c.run]!.run_json_sha256);
    for (const t of c.top_counties) assert.deepEqual(k.rows.filter((x) => x.name === t.name).map((x) => [x.p10, x.p50, x.p90]), [[t.five_year.p10, t.five_year.p50, t.five_year.p90]]);
    assert.equal(run.counties.PA![id]!.downturn, null);
  }
  const ext = runFile("docs/generated/runs/pa_hb2185.json");
  const ec = ext.scenarios.find((x: { scenario: string }) => x.scenario === "missing_middle_benchmark").counties;
  assert.deepEqual(run.counties.PA!.hb2185!.typical!.rows.map((r) => [r.geoid, r.p50]), ec.map((k: { geoid: string; five_year_total: { p50: number } }) => [k.geoid, k.five_year_total.p50]));
});

test("hero extract equals what the builder writes from the freeze-3 run files (when GLASSBOX_FREEZE3_OUTPUTS is set)", { skip: process.env.GLASSBOX_FREEZE3_OUTPUTS ? false : "freeze-3 run files not pointed to (GLASSBOX_FREEZE3_OUTPUTS)" }, async () => {
  assert.deepEqual(JSON.parse(JSON.stringify(await buildHero(process.env.GLASSBOX_FREEZE3_OUTPUTS!))), run);
});

test("county areas: all 67 for each bill under typical (and expansion where the run says it is the same); none under downturn", () => {
  for (const id of ["hb2186", "sb1346", "hb2185"]) {
    const s = areaSet(a, choice(id), "typical", "counties", null, run, names);
    assert.equal(s.figures.size, 67, id);
    assert.equal(s.gap, null);
    assert.equal(areaSet(a, choice(id), "expansion", "counties", null, run, names).figures.size, 67);
    assert.equal(areaSet(a, choice(id), "downturn", "counties", null, run, names).figures.size, 0);
  }
});

test("ADU bills: every district from the district bundle, counties only where the outputs have them, nothing under downturn", async () => {
  const b = await bundle();
  const house = areaSet(a, choice("hb2186"), "typical", "house", b, run, names);
  assert.equal(house.figures.size, 203);
  assert.equal(areaSet(a, choice("sb1346"), "typical", "senate", b, run, names).figures.size, 50);
  assert.ok([...areaSet(a, choice("sb1346"), "typical", "senate", b, run, names).figures.values()].some((f) => !f.reached && f.q === null));
  assert.equal(areaSet(a, choice("hb2186"), "expansion", "house", b, run, names).figures.size, 203); // same_as_typical
  const down = areaSet(a, choice("hb2186"), "downturn", "house", b, run, names);
  assert.equal(down.figures.size, 0);
  assert.ok(down.gap);
  assert.equal(areaSet(a, choice("hb2185"), "typical", "house", b, run, names).figures.size, 0);
  assert.ok(levelMax([house]) > 0);
});

test("housing types are only those the outputs split", () => {
  assert.equal(housingType(choice("hb2186")), "accessory");
  assert.equal(housingType(choice("sb1346")), "accessory");
  assert.equal(housingType(choice("hb2185")), "middle");
});

test("geometry: Census 1:500,000 states, counties and districts only (no parcel layer); terrain images are local", () => {
  assert.equal(geo.counties.features.length, 67);
  assert.equal(geo.land.features.length, 51);
  assert.equal(geo.districts.house.features.length, 203);
  assert.equal(geo.districts.senate.features.length, 50);
  assert.equal(geo.license, "Public domain (U.S. Government work, 17 U.S.C. 105)");
  assert.ok(geo.sources.every((s: { file: string }) => /^cb_2024_.*_500k\.zip$/.test(s.file)));
  assert.deepEqual(Object.keys(geo).filter((k) => /parcel/i.test(k)), []);
  const t = JSON.parse(readFileSync(join(ROOT, "app", "public", "hero", "terrain", "terrain.json"), "utf8"));
  for (const v of Object.values(t.views) as { landcover: { file: string; bytes: number }; relief: { file: string; bytes: number } }[])
    for (const img of [v.landcover, v.relief]) assert.ok(img.bytes < 2_500_000 && readFileSync(join(ROOT, "app", "public", "hero", "terrain", img.file)).length === img.bytes, img.file);
  const p = labelPoint(geo.land.features.find((f: { properties: { abbr: string } }) => f.properties.abbr === "PA").geometry);
  assert.ok(p.lon > -80.52 && p.lon < -74.69 && p.lat > 39.72 && p.lat < 42.27);
});

test("hero source: no en or em dashes, no banned words, no parcel layer", () => {
  const dir = join(ROOT, "app", "src", "components", "hero");
  const files = [...readdirSync(dir).map((f) => join(dir, f)), join(ROOT, "app", "lib", "hero.ts"), join(ROOT, "app", "scripts", "build-hero-bundles.ts"), join(ROOT, "app", "index.html"), join(ROOT, "app", "guided", "index.html"), join(ROOT, "app", "3d-map", "index.html")];
  for (const f of files) {
    const s = readFileSync(f, "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /\b(predict\w*|engine\w*|algorithm\w*|smart\w*|proprietary|guarantee\w*|magic\w*|black[- ]box)\b/i, f);
    assert.doesNotMatch(s, /parcels?\b/i, f);
  }
});
