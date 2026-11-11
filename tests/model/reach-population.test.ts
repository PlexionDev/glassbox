/**
 * Lever reach_population (D-373 section 4.9, D-381): municipalities reached by population, by HB 2185 section 602(d)
 * or by chosen counties, from the frozen Census table (data/frozen/census_cousub_reach). Each check states what a
 * wrong result would look like.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  HB2185_TIERS,
  hb2185MaxHomes,
  municipality,
  reachExclusions,
  reformReach,
  wholeMunicipalities,
  type CountyHomes,
  type ExcludedPlace,
  type MunicipalPart,
  type Reach,
} from "../../model/index.ts";

const csv = (path: string) => {
  const [head, ...rows] = readFileSync(path, "utf8").trim().split("\n");
  const cols = head!.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i]!, v])));
};
const parts: MunicipalPart[] = csv("data/frozen/census_cousub_reach/cousub_reach_pa.csv").map((r) => ({
  geoid: r.geoid!, pop2020: Number(r.pop_2020), landSqM: Number(r.aland_m2), sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all),
}));
const countyRows = csv("data/frozen/census_cousub_reach/cousub_reach_county_pa.csv");
const counties: CountyHomes = new Map(countyRows.map((r) => [r.county!, { sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all) }]));
const COUNTIES = [...counties.keys()];

// The published SB 1346 runs' exclusion (bills/definitions/sb1346.json: 4260000:42101,4261000:42003) with the ACS
// place counts the CLI reads (the same numbers tests/model/exclusions.test.ts uses).
const SB1346: ExcludedPlace[] = [
  { place: "4260000", county: "42101", placeSfDetached: 63292, countySfDetached: 63292, placeHousingUnits: 748270, countyHousingUnits: 748270 },
  { place: "4261000", county: "42003", placeSfDetached: 70572, countySfDetached: 373731, placeHousingUnits: 161908, countyHousingUnits: 606827 },
];
const reachOf = (m: Map<string, Reach>, c: string) => m.get(c) ?? { lots: 1, units: 1, places: [] };

test("frozen table: 2,572 county parts, 2,560 municipalities, 12 in more than one county; HB 2185 thresholds match the bill", () => {
  assert.equal(parts.length, 2572);
  const whole = wholeMunicipalities(parts);
  assert.equal(whole.size, 2560);
  assert.equal([...whole.values()].filter((m) => m.parts > 1).length, 12);
  const bill = JSON.parse(readFileSync("bills/definitions/hb2185.json", "utf8")) as { clauses: { id: string; values?: Record<string, number> }[] };
  const v = Object.assign({}, ...bill.clauses.filter((p) => p.id.startsWith("threshold_")).map((p) => p.values));
  assert.deepEqual(HB2185_TIERS.map(([h, p, d]) => [h, p, d]), [
    [2, v.duplex_min_population, v.duplex_min_density_per_sq_mi],
    [3, v.triplex_min_population, v.triplex_min_density_per_sq_mi],
    [4, v.quadplex_min_population, v.quadplex_min_density_per_sq_mi],
  ]);
});

test("municipal homes and population sum to the county totals (a dropped or doubled part fails)", () => {
  for (const c of countyRows) {
    const mine = parts.filter((p) => p.geoid.startsWith(c.county!));
    assert.equal(mine.reduce((s, p) => s + p.sfDetached, 0), Number(c.sf_detached), c.county!);
    assert.equal(mine.reduce((s, p) => s + p.housingUnits, 0), Number(c.homes_all), c.county!);
    assert.equal(mine.reduce((s, p) => s + p.pop2020, 0), Number(c.pop_2020), c.county!);
  }
});

test("official 'statewide' excludes nothing, and the published Philadelphia and Pittsburgh exclusion is reproduced by county subdivision codes", () => {
  assert.deepEqual(reachExclusions(parts, counties, "statewide"), []);
  assert.deepEqual(reachExclusions(parts, counties, "statewide", ["4260000", "4261000"]), []);
  // In Pennsylvania a city's place code is its county subdivision code; the ACS counts are the same, so the reach is identical.
  const byPart = reformReach(["4210160000", "4200361000"].map((g) => {
    const p = parts.find((x) => x.geoid === g)!, c = counties.get(g.slice(0, 5))!;
    assert.equal(municipality(g), g === "4210160000" ? "4260000" : "4261000");
    return { place: g, county: g.slice(0, 5), placeSfDetached: p.sfDetached, countySfDetached: c.sfDetached, placeHousingUnits: p.housingUnits, countyHousingUnits: c.housingUnits };
  }));
  const byPlace = reformReach(SB1346);
  for (const c of ["42101", "42003"]) {
    assert.ok(Object.is(byPart.get(c)!.lots, byPlace.get(c)!.lots), c);
    assert.ok(Object.is(byPart.get(c)!.units, byPlace.get(c)!.units), c);
  }
  // Summing the excluded counts before the one division leaves the one-place-per-county arithmetic unchanged, bit for bit.
  assert.ok(Object.is(byPlace.get("42003")!.lots, Math.max(0, 1 - Math.min(1, 70572 / 373731))));
  assert.ok(Object.is(byPlace.get("42003")!.units, Math.max(0, 1 - Math.min(1, 161908 / 606827))));
  assert.deepEqual(byPlace.get("42101"), { lots: 0, units: 0, places: ["4260000"] });
});

test("reach is non-increasing in the population threshold, nests the SB 1346 exclusion, and a threshold above the largest municipality gives zero", () => {
  const largest = Math.max(...[...wholeMunicipalities(parts).values()].map((m) => m.pop2020));
  const grid = [0, 1000, 2500, 5000, 10000, 20000, 50000, 100000, largest, largest + 1];
  for (const withSb of [false, true]) {
    let prev: Map<string, Reach> | undefined;
    for (const t of grid) {
      const ex = reachExclusions(parts, counties, { minPopulation: t }, withSb ? ["4260000", "4261000"] : []);
      const r = reformReach([...(withSb ? SB1346 : []), ...ex]);
      for (const c of COUNTIES) {
        const now = reachOf(r, c);
        assert.ok(now.lots >= 0 && now.lots <= 1 && now.units >= 0 && now.units <= 1, `${c} at ${t}`);
        if (prev) {
          const was = reachOf(prev, c);
          assert.ok(now.lots <= was.lots + 1e-15 && now.units <= was.units + 1e-15, `${c} rose at threshold ${t}`);
        }
        if (withSb) {
          const sb = reachOf(reformReach(SB1346), c);
          assert.ok(now.lots <= sb.lots + 1e-15 && now.units <= sb.units + 1e-15, `${c} above the SB 1346 reach at ${t}`);
        }
      }
      prev = r;
    }
    const zero = reformReach([...(withSb ? SB1346 : []), ...reachExclusions(parts, counties, { minPopulation: largest + 1 }, withSb ? ["4260000", "4261000"] : [])]);
    for (const c of COUNTIES) assert.deepEqual([zero.get(c)!.lots, zero.get(c)!.units], [0, 0], c);
    // At 0 every municipality is reached: nothing beyond the place exclusion.
    assert.deepEqual(reachExclusions(parts, counties, { minPopulation: 0 }), []);
  }
});

test("602(d) is applied to whole municipalities: county parts are summed before the population and density tests", () => {
  const tiers = hb2185MaxHomes(parts);
  // Trafford borough: 90 residents in its Allegheny part (367 per sq mi, a duplex-only part on its own), 3,317 in
  // the whole borough (over 500 per sq mi): quadplexes apply in both parts. Emlenton (3 residents in its Clarion part).
  assert.equal(tiers.get("4277272"), 4);
  assert.equal(tiers.get("4223568"), 4);
  const quad = reachExclusions(parts, counties, { hb2185Homes: 4 });
  for (const g of ["4212977272", "4200377272", "4203123568", "4212123568"]) assert.ok(!quad.some((e) => e.place === g), g);
  // Synthetic: two parts each under 5,000 residents and under 300 per sq mi, together 5,000: reached for duplexes.
  const sqmi = 2589988.110336;
  const two: MunicipalPart[] = [
    { geoid: "4200100001", pop2020: 2500, landSqM: 20 * sqmi, sfDetached: 10, housingUnits: 12 },
    { geoid: "4200300001", pop2020: 2500, landSqM: 20 * sqmi, sfDetached: 10, housingUnits: 12 },
  ];
  const cc: CountyHomes = new Map([["42001", { sfDetached: 100, housingUnits: 120 }], ["42003", { sfDetached: 100, housingUnits: 120 }]]);
  assert.equal(hb2185MaxHomes(two).get("4200001"), 2);
  assert.deepEqual(reachExclusions(two, cc, { hb2185Homes: 2 }), []);
  assert.equal(reachExclusions(two, cc, { minPopulation: 5001 }).length, 2);
  // Density "exceeds": exactly 300 per sq mi with under 5,000 residents does not qualify.
  const at300: MunicipalPart[] = [{ geoid: "4200100002", pop2020: 3000, landSqM: 10 * sqmi, sfDetached: 10, housingUnits: 12 }];
  assert.equal(hb2185MaxHomes(at300).get("4200002"), 0);
});

test("HB 2185 tiers nest (quadplex reach <= triplex <= duplex), and the district-reading share only adds lots, up to the excluded share", () => {
  const at = (homes: 2 | 3 | 4, s = 0) => reformReach(reachExclusions(parts, counties, { hb2185Homes: homes, districtShare: s }));
  const [d, t, q] = [at(2), at(3), at(4)];
  for (const c of COUNTIES) {
    assert.ok(reachOf(q, c).lots <= reachOf(t, c).lots + 1e-15 && reachOf(t, c).lots <= reachOf(d, c).lots + 1e-15, c);
    const s0 = reachOf(at(2, 0), c).lots, s25 = reachOf(at(2, 0.25), c).lots, s50 = reachOf(at(2, 0.5), c).lots;
    assert.ok(s0 <= s25 && s25 <= s50, c);
    assert.ok(Math.abs((1 - s50) - 0.5 * (1 - s0)) < 1e-12, `${c}: half of the excluded lots reached at 0.5`);
  }
  assert.deepEqual(reachExclusions(parts, counties, { hb2185Homes: 2, districtShare: 0 }), reachExclusions(parts, counties, { hb2185Homes: 2 }));
  assert.throws(() => reachExclusions(parts, counties, { hb2185Homes: 2, districtShare: 1.5 }));
});

test("chosen counties: unchosen counties drop to zero, chosen ones are untouched", () => {
  const r = reformReach(reachExclusions(parts, counties, { counties: ["42003", "42101"] }));
  for (const c of COUNTIES) assert.deepEqual([reachOf(r, c).lots, reachOf(r, c).units], c === "42003" || c === "42101" ? [1, 1] : [0, 0], c);
});

test("bad input is refused: a part code outside its county, a part listed twice, differing county totals", () => {
  const p = { placeSfDetached: 1, countySfDetached: 10, placeHousingUnits: 1, countyHousingUnits: 10 };
  assert.throws(() => reformReach([{ ...p, place: "4200361000", county: "42005" }]));
  assert.throws(() => reformReach([{ ...p, place: "4200361000", county: "42003" }, { ...p, place: "4200361000", county: "42003" }]), /listed twice/);
  assert.throws(() => reformReach([{ ...p, place: "4200361000", county: "42003" }, { ...p, place: "4200302928", county: "42003", countySfDetached: 11 }]), /different county totals/);
  assert.throws(() => wholeMunicipalities([...parts, parts[0]!]), /listed twice/);
});

test("alreadyExcluded must name a Pennsylvania county-subdivision municipality; anything else is refused", () => {
  assert.doesNotThrow(() => reachExclusions(parts, counties, { minPopulation: 5000 }, ["4260000", "4261000"]));
  for (const bad of ["4299999", "3651000", "426100", "4200361000"]) {
    assert.throws(() => reachExclusions(parts, counties, { minPopulation: 5000 }, [bad]), /not a municipality/, bad);
  }
});
