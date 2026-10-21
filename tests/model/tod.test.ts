/** Station areas (TOD): distance, coverage share, and invariants. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { milesBetween, stationAreas } from "../../model/index.ts";

test("distance: one degree of latitude ≈ 69 miles", () => {
  assert.ok(Math.abs(milesBetween({ lat: 40, lon: -75 }, { lat: 41, lon: -75 }) - 69.1) < 0.2);
});

test("a small tract at a station counts fully; a far tract not at all", () => {
  const tracts = [
    { tract: "1", geoid: "A", lat: 40, lon: -75, landSqmi: 0.3, housingUnits: 1000 },
    { tract: "2", geoid: "A", lat: 40.5, lon: -75, landSqmi: 0.3, housingUnits: 1000 },
  ];
  const r = stationAreas(tracts, [{ lat: 40.001, lon: -75 }], 0.5).get("A")!;
  assert.equal(r.housingUnits, 1000);
  assert.equal(r.tracts, 1);
});

test("a large tract counts only the station circle's share", () => {
  const tracts = [{ tract: "1", geoid: "B", lat: 40, lon: -75, landSqmi: 10, housingUnits: 5000 }];
  const r = stationAreas(tracts, [{ lat: 40, lon: -75 }], 0.5).get("B")!;
  assert.ok(Math.abs(r.housingUnits - 5000 * (Math.PI * 0.25) / 10) < 1e-6);
});

test("invariants: no stops ⇒ nothing; a bigger radius never covers less; never more than the tract", () => {
  const tracts = Array.from({ length: 50 }, (_, i) => ({ tract: String(i), geoid: "C", lat: 40 + i * 0.01, lon: -75, landSqmi: 0.2 + i * 0.05, housingUnits: 500 }));
  const stops = [{ lat: 40.1, lon: -75 }, { lat: 40.3, lon: -75.01 }];
  assert.equal(stationAreas(tracts, [], 0.5).size, 0);
  const small = stationAreas(tracts, stops, 0.25).get("C")!.housingUnits;
  const big = stationAreas(tracts, stops, 0.75).get("C")!.housingUnits;
  assert.ok(big >= small && big <= 50 * 500);
});

test("D-053: tracts already at mid-rise density are left out", () => {
  const tracts = [
    { tract: "1", geoid: "C", lat: 40, lon: -75, landSqmi: 0.2, housingUnits: 4000 }, // 20,000 / sq mi
    { tract: "2", geoid: "C", lat: 40.001, lon: -75, landSqmi: 0.2, housingUnits: 1000 }, // 5,000 / sq mi
  ];
  assert.equal(stationAreas(tracts, [{ lat: 40, lon: -75 }], 0.5, 16000).get("C")!.housingUnits, 1000);
  assert.equal(stationAreas(tracts, [{ lat: 40, lon: -75 }], 0.5).get("C")!.housingUnits, 5000);
});

// D-239: frequent bus stops are a union of circles: duplicates (two feeds, stops across the street) count once, and a
// corridor of close stops never covers more than the tract.
test("frequent bus stops: union coverage, duplicates count once", () => {
  const big = [{ tract: "T", geoid: "G", lat: 40, lon: -75, landSqmi: 20, housingUnits: 10000 }];
  const one = stationAreas(big, [], 0.5, Infinity, [{ lat: 40, lon: -75 }]).get("G")!.housingUnits;
  const dup = stationAreas(big, [], 0.5, Infinity, [{ lat: 40, lon: -75 }, { lat: 40, lon: -75 }, { lat: 40.0003, lon: -75 }]).get("G")!.housingUnits;
  assert.equal(dup, one, "duplicates and stops across the street add nothing");
  const corridor = Array.from({ length: 40 }, (_, i) => ({ lat: 40, lon: -75.1 + i * 0.005 }));
  const c = stationAreas(big, [], 0.5, Infinity, corridor).get("G")!.housingUnits;
  assert.ok(c <= 10000 && c > one, "a corridor covers more than one stop and never more than the tract");
  // rail-only results are unchanged by an empty bus list
  assert.deepEqual(stationAreas(big, [{ lat: 40, lon: -75 }], 0.5), stationAreas(big, [{ lat: 40, lon: -75 }], 0.5, Infinity, []));
});
