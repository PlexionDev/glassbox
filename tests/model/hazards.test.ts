/** Hazard construction costs and insurance (D-055): combination rules and invariants. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters, extraInsurancePerHome, hazardAddOns, hazardCostMultiplier, validateAssumptions, type AssumptionFile, type HazardProfile } from "../../model/index.ts";

const file = parse(readFileSync("assumptions/hazards.yaml", "utf8")) as AssumptionFile;
const D = 200;
const p = drawParameters([file], file.parameters.map((x) => x.id), D, 3);
const none: HazardProfile = { geoid: "x", wind: "none", aShare: 0, vShare: 0, seismic: "none", snow: "none", climateZone: 4, wildfire: "none", wildfireExposedShare: 0, premiumIndex: 1, flood: {}, notes: [] };

test("hazards.yaml is valid and every value sits in its range", () => {
  assert.deepEqual(validateAssumptions(file, "hazards.yaml"), []);
});

test("no hazard ⇒ no add-on, multiplier 1, no extra insurance", () => {
  for (const proto of ["adu", "middle", "midrise"] as const) {
    assert.equal(hazardAddOns(none, proto, p, 0).total, 0);
    assert.equal(extraInsurancePerHome(none, proto, p, 0).total, 0);
  }
  assert.equal(hazardCostMultiplier(0, 0, p, 0), 1);
  assert.equal(hazardCostMultiplier(0.05, 0.05, p, 0), 1);
});

test("structural premium is the larger of wind and seismic, not the sum", () => {
  for (let d = 0; d < D; d++) {
    const w = hazardAddOns({ ...none, wind: "debris" }, "middle", p, d).total;
    const s = hazardAddOns({ ...none, seismic: "D" }, "middle", p, d).total;
    const both = hazardAddOns({ ...none, wind: "debris", seismic: "D" }, "middle", p, d).total;
    assert.ok(Math.abs(both - Math.max(w, s)) < 1e-12);
  }
});

test("monotone: more flood-zone land never lowers cost or insurance; HVHZ ≥ debris region", () => {
  for (let d = 0; d < D; d++) {
    for (const proto of ["adu", "middle", "midrise"] as const) {
      const lo = { ...none, aShare: 0.05 }, hi = { ...none, aShare: 0.2, vShare: 0.02 };
      assert.ok(hazardAddOns(hi, proto, p, d).total >= hazardAddOns(lo, proto, p, d).total);
      assert.ok(extraInsurancePerHome(hi, proto, p, d, 4).total >= extraInsurancePerHome(lo, proto, p, d, 4).total);
      assert.ok(hazardAddOns({ ...none, wind: "hvhz" }, proto, p, d).total >= hazardAddOns({ ...none, wind: "debris" }, proto, p, d).total - 0.02);
    }
  }
});

test("only the part of local hazard cost not already in valuations is added", () => {
  const m = hazardCostMultiplier(0.06, 0, p, 0);
  const s = p.get("hz_cost_in_valuation_share")![0]!;
  assert.ok(Math.abs(m - 1.06 ** (1 - s)) < 1e-12 && m > 1 && m < 1.06);
  assert.ok(hazardCostMultiplier(0, 0.03, p, 0) < 1); // cheaper than the reference place
});

test("a cheaper-than-average insurance market lowers operating cost", () => {
  assert.ok(extraInsurancePerHome({ ...none, premiumIndex: 0.7 }, "adu", p, 0).total < 0);
  assert.ok(extraInsurancePerHome({ ...none, premiumIndex: 2 }, "midrise", p, 0).total < extraInsurancePerHome({ ...none, premiumIndex: 2 }, "middle", p, 0).total);
});

test("wildfire add-on scales with the share of homes directly exposed; high ≥ moderate", () => {
  for (let d = 0; d < D; d++) {
    const half = hazardAddOns({ ...none, wildfire: "high", wildfireExposedShare: 0.5 }, "adu", p, d).total;
    const full = hazardAddOns({ ...none, wildfire: "high", wildfireExposedShare: 1 }, "adu", p, d).total;
    assert.ok(Math.abs(full - 2 * half) < 1e-12);
    assert.ok(full >= hazardAddOns({ ...none, wildfire: "moderate", wildfireExposedShare: 1 }, "adu", p, d).total - 0.025);
  }
});

test("Alaska special wind region: wide range from no premium up to the HVHZ maximum", () => {
  for (const proto of ["adu", "middle", "midrise"] as const) {
    const s = Array.from({ length: D }, (_, d) => hazardAddOns({ ...none, wind: "special" }, proto, p, d).total);
    const hv = Array.from({ length: D }, (_, d) => hazardAddOns({ ...none, wind: "hvhz" }, proto, p, d).total);
    assert.ok(Math.min(...s) >= 0 && Math.max(...s) <= Math.max(...hv) + 0.03);
    assert.ok(Math.max(...s) - Math.min(...s) > 0.03); // wide
  }
  const l = hazardAddOns({ ...none, wind: "special" }, "adu", p, 0, true).lines[0]!;
  assert.equal(l.tier, "special wind region, local determination");
});

test("freeze-5 partial flood map: shares are taken over the county's land (mapped share x coverage), add-on and insurance alike", () => {
  const mapped = { ...none, aShare: 0.895 }, partial = { ...mapped, floodMapCoverage: 0.021897 }, same = { ...none, aShare: 0.895 * 0.021897 };
  for (let d = 0; d < D; d++) for (const proto of ["adu", "middle", "midrise"] as const) {
    assert.ok(Math.abs(hazardAddOns(partial, proto, p, d).total - hazardAddOns(same, proto, p, d).total) < 1e-12);
    assert.ok(Math.abs(extraInsurancePerHome(partial, proto, p, d, 4).flood - extraInsurancePerHome(same, proto, p, d, 4).flood) < 1e-9);
    assert.ok(hazardAddOns(partial, proto, p, d).total <= hazardAddOns(mapped, proto, p, d).total);
  }
  assert.equal(hazardAddOns({ ...mapped, floodMapCoverage: 1 }, "middle", p, 0).total, hazardAddOns(mapped, "middle", p, 0).total);
});
