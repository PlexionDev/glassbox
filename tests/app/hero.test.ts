// Hero prototype (docs/HERO-PROTOTYPE.md, app/lib/hero.ts): every figure it shows is read from the committed freeze-3
// outputs, the D-287 note is shown exactly as committed, nothing is drawn where the outputs have no figure, and the
// hero's own on-screen text has no en or em dashes and no banned words (R19).
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { areaSet, heroAnswer, housingType, labelPoint, levelMax, plain, type RunCountyFile } from "../../app/lib/hero.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const a: AnswersFile = parseAnswers(JSON.parse(readFileSync(join(PA, "answers.json"), "utf8")));
const run = JSON.parse(readFileSync(join(ROOT, "docs", "generated", "runs", "pa_hb2185.json"), "utf8")) as RunCountyFile;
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

test("HB 2185 counties come from its committed run file only when it is the bundle's result", () => {
  const s = areaSet(a, choice("hb2185"), "typical", "counties", null, run, names);
  assert.equal(s.figures.size, 67);
  assert.equal(s.gap, null);
  const allegheny = s.figures.get("42003")!;
  assert.deepEqual(allegheny.q, run.scenarios.find((x) => x.scenario === "missing_middle_benchmark")!.counties!.find((k) => k.geoid === "42003")!.five_year_total);
  const tampered = structuredClone(run);
  tampered.scenarios.find((x) => x.scenario === "missing_middle_benchmark")!.increment_vs_baseline!.five_year_total.p50 += 1;
  assert.equal(areaSet(a, choice("hb2185"), "typical", "counties", null, tampered, names).figures.size, choice("hb2185").top_counties.length);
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

test("geometry: counties and states only (no parcel layer), label points inside Pennsylvania", () => {
  assert.equal(geo.counties.features.length, 67);
  assert.equal(geo.land.features.length, 51);
  assert.equal(geo.source.license, "Public domain (U.S. Government work, 17 U.S.C. 105)");
  const p = labelPoint(geo.land.features.find((f: { properties: { abbr: string } }) => f.properties.abbr === "PA").geometry);
  assert.ok(p.lon > -80.52 && p.lon < -74.69 && p.lat > 39.72 && p.lat < 42.27);
});

test("hero source: no en or em dashes, no banned words, no parcel layer", () => {
  const dir = join(ROOT, "app", "src", "components", "hero");
  const files = [...readdirSync(dir).map((f) => join(dir, f)), join(ROOT, "app", "lib", "hero.ts"), join(ROOT, "app", "hero-prototype", "index.html")];
  for (const f of files) {
    const s = readFileSync(f, "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
    assert.doesNotMatch(s, /\b(predict\w*|engine\w*|algorithm\w*|smart\w*|proprietary|guarantee\w*|magic\w*|black[- ]box)\b/i, f);
    assert.doesNotMatch(s, /parcels?\b/i, f);
  }
});
