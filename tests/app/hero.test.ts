// Hero prototype (docs/HERO-PROTOTYPE.md, app/lib/hero.ts): every figure it shows is read from the committed freeze-3
// outputs, the D-287 note is shown exactly as committed, nothing is drawn where the outputs have no figure, and the
// hero's own on-screen text has no en or em dashes and no banned words (R19).
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { areaSet, heroAnswer, housingType, labelPoint, levelMax, plain, type HeroBundle } from "../../app/lib/hero.ts";
import { buildHero, pointer } from "../../app/scripts/build-hero-bundles.ts";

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
    assert.equal(h.median, `${q.p50.toLocaleString("en-US")} homes`);
    assert.equal(h.low, q.p10.toLocaleString("en-US"));
    assert.equal(h.high, q.p90.toLocaleString("en-US"));
    assert.match(h.compared, /^Compared with current law · 2027 to 2031$/);
    for (const t of [h.context, h.lead, h.tail, h.compared, h.economy, h.driver ?? "", ...h.caveats]) assert.doesNotMatch(t, /[–—]/, t);
  }
  assert.equal(heroAnswer(a, choice("hb2186"), "typical")!.median, "7,098 homes");
});

test("D-287: the sensitivity note is beside HB 2185 exactly as committed; the ADU bills show their own caveat", () => {
  const c = choice("hb2185");
  assert.ok(c.sensitivity_note?.startsWith("Sensitivity (D-287)"));
  assert.ok(heroAnswer(a, c, "typical")!.caveats.includes(c.sensitivity_note!));
  const adu = heroAnswer(a, choice("hb2186"), "typical")!;
  assert.equal(adu.caveats.length, 1);
  assert.equal(adu.caveats[0], plain(choice("hb2186").limits[0]!));
});

test("hero bundle: every number equals the committed run file value at its JSON Pointer (as R14 does for the briefs)", () => {
  let n = 0;
  for (const bl of run.baselines) {
    const q = pointer(runFile(bl.file), bl.pointer) as { p10: number; p50: number; p90: number };
    assert.deepEqual([bl.p10, bl.p50, bl.p90], [q.p10, q.p50, q.p90], bl.abbr); n += 3;
  }
  for (const bill of Object.values(run.counties.PA!)) for (const e of ["typical", "expansion", "downturn"] as const) {
    const k = bill[e];
    if (!k) continue;
    const doc = runFile(k.file);
    for (const r of k.rows) { const q = pointer(doc, r.pointer) as { p10: number; p50: number; p90: number }; assert.deepEqual([r.p10, r.p50, r.p90], [q.p10, q.p50, q.p90], r.pointer); n += 3; }
  }
  assert.ok(n > 400);
  assert.deepEqual(JSON.parse(JSON.stringify(buildHero())), run, "hero.json is what the builder writes from the committed files (rebuild: node app/scripts/build-hero-bundles.ts)");
});

test("hero bundle: blanks where the run files carry nothing; baselines only where a run file is committed", () => {
  assert.deepEqual(run.baselines.map((b) => b.abbr).sort(), ["NH", "PA"]);
  assert.equal(run.baselines.length + run.baselines_missing.length, 51);
  assert.equal(run.counties.PA!.hb2186!.typical, null);
  assert.equal(run.counties.PA!.sb1346!.typical, null);
  assert.equal(run.counties.PA!.hb2185!.typical!.rows.length, 67);
  assert.equal(run.counties.PA!.hb2185!.downturn, null);
  const s = areaSet(a, choice("hb2185"), "typical", "counties", null, run, names);
  assert.equal(s.figures.size, 67);
  assert.equal(s.gap, null);
  assert.equal(areaSet(a, choice("hb2185"), "expansion", "counties", null, run, names).figures.size, 67);
  assert.equal(areaSet(a, choice("hb2185"), "downturn", "counties", null, run, names).figures.size, 0);
});

test("ADU bills: every district from the district bundle, counties only where the outputs have them, nothing under downturn", async () => {
  const b = await bundle();
  const house = areaSet(a, choice("hb2186"), "typical", "house", b, run, names);
  assert.equal(house.figures.size, 203);
  assert.equal(areaSet(a, choice("sb1346"), "typical", "senate", b, run, names).figures.size, 50);
  assert.ok([...areaSet(a, choice("sb1346"), "typical", "senate", b, run, names).figures.values()].some((f) => !f.reached && f.q === null));
  const counties = areaSet(a, choice("hb2186"), "typical", "counties", b, run, names);
  assert.equal(counties.figures.size, choice("hb2186").top_counties.length);
  assert.ok(counties.gap);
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
  const files = [...readdirSync(dir).map((f) => join(dir, f)), join(ROOT, "app", "lib", "hero.ts"), join(ROOT, "app", "scripts", "build-hero-bundles.ts"), join(ROOT, "app", "hero-prototype", "index.html")];
  for (const f of files) {
    const s = readFileSync(f, "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /\b(predict\w*|engine\w*|algorithm\w*|smart\w*|proprietary|guarantee\w*|magic\w*|black[- ]box)\b/i, f);
    assert.doesNotMatch(s, /parcels?\b/i, f);
  }
});
