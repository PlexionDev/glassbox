// Search lane (round 5 judges): town and county names find their districts in every state and DC, not only in
// Pennsylvania; DC is on the front page list; the local data count is a badge; the "likely high" label keeps its words with
// the rest one tap away on a phone; the SB 1346 Philadelphia card reads in plain words with the other reading's figures.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { matchPlaces, parsePlaces } from "../../app/src/components/hero/findPlaces.ts";
import { zeroReason } from "../../app/src/components/hero/zeroReason.ts";
import { aduLikelyHigh, splitLabel } from "../../app/lib/resultLabels.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const json = (p: string) => JSON.parse(read(p));
const places = (st: string) => parsePlaces(json(`app/public/bundles/${st}/places.json`));
const districtIds = (st: string, chamber: "house" | "senate") =>
  new Set((json(`app/public/bundles/${st}/districts/districts.json`) as { district: string; chamber: string }[]).filter((d) => d.chamber === chamber).map((d) => d.district));

test("Columbus finds the Ohio House districts that hold its residents, the city first", () => {
  const oh = places("oh");
  const hits = matchPlaces("Columbus", oh.counties, oh.munis, oh.countyDistricts);
  assert.equal(hits[0]!.name, "Columbus city", "the city itself leads, before Columbus Grove village");
  assert.equal(hits[0]!.countyName, "Franklin County");
  const house = districtIds("oh", "house");
  assert.ok(hits[0]!.house.length >= 10, "Columbus spans many House districts");
  for (const d of hits[0]!.house) assert.ok(house.has(d), `House district ${d} is one of Ohio's`);
  assert.ok(hits[0]!.senate.length > 0);
  for (const q of ["Cleveland", "Franklin"]) assert.ok(matchPlaces(q, oh.counties, oh.munis, oh.countyDistricts).length > 0, `${q} finds a place`);
});

test("Cuyahoga finds its county and the House and Senate districts that cover it", () => {
  const oh = places("oh");
  const county = matchPlaces("cuyahoga", oh.counties, oh.munis, oh.countyDistricts).find((h) => h.kind === "county")!;
  assert.equal(county.name, "Cuyahoga County");
  assert.ok(county.house.length >= 10 && county.senate.length >= 3);
  const cleveland = matchPlaces("Cleveland", oh.counties, oh.munis, oh.countyDistricts).find((h) => h.name === "Cleveland city")!;
  for (const d of cleveland.house) assert.ok(county.house.includes(d), "a county lists every district of its towns");
});

test("every state and DC has place names and county names, with district codes the state's own; Pennsylvania keeps its index; Montana has none", () => {
  const cfg = json("app/bundles.config.json") as { states: { abbr: string }[] };
  const states = cfg.states.map((s) => s.abbr).filter((s) => s !== "PA");
  assert.ok(states.includes("DC") && states.length === 49);
  for (const ab of states) {
    const st = ab.toLowerCase();
    const p = places(st);
    assert.ok(p.munis.length > 0, `${ab} has place names`);
    assert.ok(p.counties.length > 0, `${ab} has county names`);
    if (ab === "DC") continue; // the District has no state legislative districts on the map
    for (const ch of ["house", "senate"] as const) {
      const ids = districtIds(st, ch);
      const seen = new Set([...p.munis.flatMap((m) => m[ch]), ...[...p.countyDistricts.values()].flatMap((c) => c[ch])]);
      assert.deepEqual([...seen].filter((d) => !ids.has(d)), [], `${ab} ${ch}: every listed district exists`);
      assert.deepEqual([...ids].filter((d) => !seen.has(d)), [], `${ab} ${ch}: every district is found by some place`);
    }
  }
  assert.ok(existsSync(join(ROOT, "app/public/bundles/pa/funnel_geo/index.json")));
  assert.equal(existsSync(join(ROOT, "app/public/bundles/pa/places.json")), false);
  assert.equal(existsSync(join(ROOT, "app/public/bundles/mt")), false, "Montana stays held back");
  assert.match(read("pipeline/district_places.py"), /"30": "Montana is held back"/);
});

test("the front door and the workspace search places in every state", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /json\("places\.json"\)\.then\(\(x\) => live && setStatePlaces/);
  assert.match(fd, /countyDistricts: otherPlaces\.countyDistricts/);
  const sp = read("app/src/components/workspace/ScopePanel.tsx");
  assert.match(sp, /json\("places\.json"\)\.then\(parsePlaces\)/);
  assert.match(sp, /const county = h\.kind === "municipality" && h\.countyName \? `, \$\{h\.countyName\}` : "";/);
  assert.match(sp, /const kindLabel = `\$\{p\.kindLabel\} covering \$\{h\.name\}\$\{county\}`;/);
  assert.match(sp, /extra\.push\(\{ \.\.\.p, kindLabel \}\)/);
  assert.match(read("app/src/components/hero/HeroDialogs.tsx"), /matchPlaces\(q, places\.counties, places\.munis, places\.countyDistricts\)/);
});

test("front page: DC is in the state list, the local data count is a badge, the Pennsylvania-only note is out of the header", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /const withPages = rows\.filter\(\(r\) => r\.hasPages\);/);
  assert.doesNotMatch(fd, /abbr !== "DC" && r\.hasPages/);
  assert.doesNotMatch(fd, /\(data grade \$\{/, "the grade is not in the option text");
  assert.match(fd, /row\?\.grade && sel !== "US" && <span className="hero-grade-badge" data-grade=\{row\.grade\.grade\}>Local data \{localTypes\(row\.grade\)\}<\/span>/);
  assert.match(fd, /<StateOptions rows=\{withPages\} national \/>/);
  const header = fd.slice(fd.indexOf('className="hero-topbar hero-card"'), fd.indexOf("{flat ? ("));
  assert.ok(header.length > 0);
  assert.doesNotMatch(header, /UploadAvailability|uploadNote/, "the note is not in the header");
  assert.match(fd, /\{uploadNote\}<\/>\}/);
  assert.match(fd, /hero\.style\.setProperty\("--hero-top"/);
  assert.match(read("app/src/theme/hero.css"), /\.hero-panel \{ position: absolute; z-index: 8; top: var\(--hero-top, 106px\);/);
  assert.doesNotMatch(fd, /levelLabel\.label\.replace\(\/s\$\/, ""\)/, "no COUNTIE");
});

test("the likely-high label: its first sentence leads, the rest is one tap away, the words unchanged", () => {
  for (const l of [{ ratio: "0.69", low: "0.5", high: "2.0", cite: "x" }, null]) {
    const text = aduLikelyHigh(l);
    const [lead, rest] = splitLabel(text);
    assert.match(lead, /^Likely high: in the held-back ADU test, actual permits came in /);
    assert.ok(lead.endsWith("."), "the lead is a whole sentence");
    assert.equal(`${lead} ${rest}`, text, "the same words, nothing added or dropped");
    assert.ok(rest.startsWith("No reform case forecast"));
  }
  const rl = read("app/src/components/ResultLabel.tsx");
  assert.match(rl, />\{open \? "Hide" : "Why\?"\}<\/button>/);
  assert.match(rl, /aria-expanded=\{open\}/);
  const css = read("app/src/theme/known-facts.css");
  assert.match(css, /@media \(max-width: 640px\) \{\n  \.result-label-why \{ display: inline; \}\n  \.result-label\[data-open="false"\] \.result-label-rest \{ display: none; \}/);
  assert.match(css, /@media print \{\n  \.result-label-why \{ display: none; \}\n  \.result-label \.result-label-rest \{ display: inline; \}/);
});

test("SB 1346, Philadelphia County: plain words, Philadelphia named, the other reading's own figures", () => {
  const o = json("app/public/bundles/pa/funnel_geo/county/42101.json").bills.sb1346.settings.official;
  const line = zeroReason(o, "SB 1346", "42101")!;
  assert.doesNotMatch(line, /run reading|other reading reached|city of the first class:/);
  assert.match(line, /^Why 0: under Glassbox's reading, SB 1346 does not reach Philadelphia \(a city of the first class\), so it counts no homes here\. Whether the bill reaches it is a question for counsel\./);
  assert.match(line, /If counsel reads it the other way, about 32,400 lots here would be eligible \(between 8,100 and 57,000\), and about 22,600 of them have room for an added home \(between 1,300 and 50,800\)\./);
  assert.match(line, /The published run does not estimate how many additional homes would be permitted within five years under that reading\.$/);
  assert.match(read("app/src/components/hero/ZeroReason.tsx"), /zeroReason\(o, billName, level === "counties" \? id : undefined\)/);
});
