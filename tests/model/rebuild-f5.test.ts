// Builder economics rebuild, freeze-5 changes (docs/F5-FUNNEL-PLAN.md section 2.2; E-193 guard G-B change gates C8, C9,
// C10 and the stage): one test group per change, each proving the corrected behaviour.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { drawParameters } from "../../model/index.ts";
import { storyCostFactor } from "../../model/src/lotFit.ts";
import { parkingSpacesBuilt } from "../../model/src/parkingCap.ts";
import { holdFlows, schedule } from "../../turbo/src/rebuild/basis.ts";
import * as layer from "../../turbo/src/rebuild/layer.ts";
import { BUILDER_TYPES, R_OPTIONS, TYPE_OPTIONS, evaluate, type BuilderType, type RCounty, type RDraw } from "../../turbo/src/rebuild/layer.ts";
import { mixFor } from "../../turbo/src/rebuild/mix.ts";
import { CELLS, type Cell } from "../../turbo/src/options.ts";
import { yamlFile } from "../../turbo/src/t1-inputs.ts";
import {
  OFFICIAL_LEVERS, STORIES_2_4, applyLeverCosts, homesPer2to4Building, isOfficial, leverCostTerms, mixInputsV2, ownerShareByBuildings, pencilShare,
  pencilShareDraw, pencilsStage, rule1, storyFactor, type StageInputs,
} from "../../turbo/src/rebuild/v2.ts";

const c: RCounty = { geoid: "99001", state: "42", dollarYear: 2024, medianValue: 250000, medianRent: 1200, ptaxRate: 0.015,
  hardPerUnit: { u1: 300000, u2: 160000, u34: 150000, u5p: 120000 }, landPerSqft: 4, roomLotSqft: 9000, feePerUnit: 6000, incomeMedian: 80000, incomeP80: 140000,
  rentPremium: { u2: 1.5, u34: 1.45, u5p: 1.4 }, valuePremium: { sf: 1.8, attached: 1.75 },
  loanLimit: { u2: 800000, u3: 950000, u4: 1100000 }, fhaDownShare: 0.035, ageGradient: -0.013, rentFloor: { u2: 0.97, u34: 1, u5p: 1 }, gcShare: 0.15, buildingCodeFrom: 3 };
const d: RDraw = { treasury: 0.0429, treasury0: 0.0429, k: 0.75, softCostShare: 0.215, opexShare: 0.32, ptaxReference: 0.0105, parkingPerUnit: 1.5,
  parkingCostPerSpace: 10000, approvalMonths: 2.5, months: { sf: 9, u2_4: 12, u5_19: 18, sale: 3 }, premium: { sf_sale: 0.045, u2_4: 0.0475, u5_19: 0.0525 },
  demolition: 25000, oldHomePriceRatio: 0.8, smallLotSqft: 4000, hardVsValuation: 1, ownerMortgageSpread: 0.02, ownerPaymentToIncome: 0.28, constructionSpread: 0.03,
  rentDraw: 1, valueDraw: 1, sigmaL: 0.5, sellingCost: 0.06, holdYears: 10, pOwnerOccupant: 0.02, rentalCredit: 0.75, rentGrowth: 0, selfPerformFactor: 1, pPatient: 0.03,
  patientHoldYears: 25, pNonprofit: 0.005, nonprofitDscr: 1.15, lihtcPvShare: 0.7, creditPrice: 0.85, commercialLtv: 0.8, commercialDscr: 1.25,
  ibcStep: 0.05, sprinklerPerUnit: 6000, accessibility4p: 0.005 };
const vacantRoom: Cell = { lot: "room", existing: "vacant" };
const mixIn = { contractorBuiltShare: 0.24, transferRatio: 0.75, ownerBuiltShare: 0.1, nonemployerRatio: 1, patientShare: 0.4, lihtcShare: 0 };
const stage = (cc: RCounty = rule1(c)): StageInputs => {
  const mi = mixInputsV2({ ...mixIn, ownerBuildingShare: ownerShareByBuildings(0.2, homesPer2to4Building(400, 300, 3.5)!) });
  return { c: cc, cellWeights: CELLS.map(() => 1), mix: { "2": mixFor("2", mi), "3-4": mixFor("3-4", mi) }, types: BUILDER_TYPES, minShare: 0.05 };
};

// ---------------------------------------------------------------- C8: D-314 rule 1, no rent aging on the yield basis
test("C8a: rule 1 holds the age-zero rent for the whole hold (monthly NOI constant, reversion at the same NOI)", () => {
  const r = evaluate("duplex_rent", vacantRoom, "patient_holder", rule1(c), d, { surplus: 0 });
  const s = schedule(d.approvalMonths, d.months.u2_4, d.months.sale), start = s.approval + s.construction;
  const monthly = r.flows.slice(start + 1, start + Math.round(d.patientHoldYears * 12));
  assert.ok(monthly.every((x) => x === monthly[0]), "the held rent moved");
  assert.equal(r.lines.rent_per_unit_month_at_10_years, r.lines.rent_per_unit_month);
  const ref = holdFlows({ land: r.lines.land_purchase!, demolition: 0, spend: r.lines.total_capital! - r.lines.land_purchase! }, s, r.lines.noi_year!, d.patientHoldYears, 0, r.H);
  assert.deepEqual(r.flows, ref);
});

test("C8b: with rule 1 the rental margin is never below the aged one (age is no longer charged twice), and rule 1 is idempotent", () => {
  for (const t of BUILDER_TYPES) for (const o of TYPE_OPTIONS[t]) if (o.endsWith("_rent")) {
    const aged = evaluate(o, vacantRoom, t, c, d, { surplus: 0 }), flat = evaluate(o, vacantRoom, t, rule1(c), d, { surplus: 0 });
    if (aged.m !== null && flat.m !== null) assert.ok(flat.m >= aged.m - 1e-12, `${t} ${o}`);
  }
  const once = rule1(c);
  assert.equal(rule1(once), once);
  assert.equal(once.ageGradient, 0);
  assert.deepEqual(once.rentFloor, { u2: 0, u34: 0, u5p: 0 });
});

// ---------------------------------------------------------------- C9: D-314 rule 2, owner share by buildings
test("C9a: homes per 2-4 unit building from B25024 (2-unit and 3-4 unit homes), known answers and bounds", () => {
  assert.equal(homesPer2to4Building(200, 0, 3.5), 2);
  assert.equal(homesPer2to4Building(0, 350, 3.5), 3.5);
  assert.ok(Math.abs(homesPer2to4Building(400, 350, 3.5)! - 750 / 300) < 1e-12);
  assert.equal(homesPer2to4Building(0, 0, 3.5), null);
  assert.throws(() => homesPer2to4Building(1, 1, 5));
});

test("C9b: the building share is the unit share times homes per building, capped at 1; no second qualifying factor", () => {
  assert.ok(Math.abs(ownerShareByBuildings(0.2, 2.5) - 0.5) < 1e-12);
  assert.equal(ownerShareByBuildings(0.6, 2.5), 1);
  assert.equal(ownerShareByBuildings(-1, 2.5), 0);
  const mi = mixInputsV2({ ...mixIn, patientShare: 0.1, ownerBuildingShare: 0.5 });
  assert.equal(mi.qualifyingShare, 1);
  assert.equal(mixFor("2", mi).owner_occupant, 0.5);
  // the old rule (units x qualifying share) is never larger than the building share for the same inputs
  assert.ok(mixFor("2", { ...mi, ownerOccupied2_4Share: 0.2, qualifyingShare: 0.4 }).owner_occupant <= mixFor("2", mi).owner_occupant);
});

// ---------------------------------------------------------------- C10: the lever cost hook
const SHARED = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml", "assumptions/levers/approval_process.yaml"].map(yamlFile);
const ids = SHARED.flatMap((f) => f.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id));
const D = 8, P = drawParameters(SHARED, ids, D, 20261020);
const ctx10 = { params: P, treasury10y: 0.0429, draws: D, parkingRequired: Float64Array.from({ length: D }, () => 1.5), parkingShareDropped: Float64Array.from({ length: D }, () => 0.3) };

test("C10a: at the official settings the hook returns null and applyLeverCosts returns the same objects", () => {
  assert.equal(isOfficial({}), true);
  assert.equal(isOfficial(OFFICIAL_LEVERS), true);
  assert.equal(leverCostTerms({}, ctx10), null);
  assert.equal(leverCostTerms(OFFICIAL_LEVERS, ctx10), null);
  const r = applyLeverCosts(c, d, null);
  assert.equal(r.c, c);
  assert.equal(r.d, d);
});

test("C10b: official settings leave every option's flows, R, H and margin identical bit for bit, and S identical", () => {
  const t = leverCostTerms(OFFICIAL_LEVERS, ctx10);
  for (const ty of BUILDER_TYPES) for (const o of R_OPTIONS) for (const cell of CELLS) {
    const a = evaluate(o, cell, ty, c, d, { surplus: 1000 });
    const x = applyLeverCosts(c, d, t === null ? null : t.plain[0]!);
    const b = evaluate(o, cell, ty, x.c, x.d, { surplus: 1000 });
    assert.deepEqual(b.flows, a.flows);
    assert.ok(Object.is(b.R, a.R) && Object.is(b.H, a.H) && Object.is(b.m, a.m), `${ty} ${o}`);
  }
  const s = stage(), draws = [d, { ...d, rentDraw: 1.1 }];
  const a = pencilShare(s, draws, null), b = pencilShare(s, draws, leverCostTerms(OFFICIAL_LEVERS, ctx10));
  assert.ok(a.perDraw.every((v, i) => Object.is(v, b.perDraw[i])));
});

test("C10c: a hearing adds approval months and an approval premium (never an interest line); S does not rise", () => {
  const t = leverCostTerms({ by_right: "hearing" }, ctx10)!;
  assert.ok(t.plain.every((x) => x.extraMonths > 0 && x.premiumAdd >= 0 && x.hardFactor === 1 && x.parkingPerUnit === null && x.feeScale === 1));
  const x = applyLeverCosts(c, d, t.plain[0]!);
  assert.equal(x.d.approvalMonths, d.approvalMonths + t.plain[0]!.extraMonths);
  const r = evaluate("duplex_rent", vacantRoom, "professional_developer", x.c, x.d, { surplus: 0 });
  assert.ok(!Object.keys(r.lines).some((k) => /interest|carry|financing/.test(k)));
  const s = stage(), draws = Array.from({ length: D }, () => d);
  assert.ok(pencilShare(s, draws, t).mean <= pencilShare(s, draws, null).mean + 1e-12);
});

test("C10d: local design review puts its premium on reviewed lots only; parking cap and fee scale act as stated", () => {
  const t = leverCostTerms({ design_standards: "local_review", design_cost_premium: 0.04 }, ctx10)!;
  assert.ok(t.plain.every((x) => x.hardFactor === 1));
  assert.ok(t.reviewed.every((x) => Math.abs(x.hardFactor - 1.04) < 1e-12));
  assert.ok(t.reviewShare.every((r) => r >= 0 && r <= 1));
  const p = leverCostTerms({ parking_per_home: 0 }, ctx10)!;
  assert.ok(p.plain.every((x) => x.parkingPerUnit === parkingSpacesBuilt(1.5, 0.3, 0)));
  const f = leverCostTerms({ fee_scale: 0.5 }, ctx10)!;
  assert.equal(applyLeverCosts(c, d, f.plain[0]!).c.feePerUnit, c.feePerUnit * 0.5);
  assert.throws(() => leverCostTerms({ fee_scale: -1 }, ctx10));
});

test("C10e: max_stories and single_stair do not change a 2-4 unit option at any setting (storyCostFactor is 1 at 3 stories)", () => {
  for (const ss of ["off", 4, 5, 6] as const) for (const st of [1, 2, 3, 4]) {
    assert.equal(storyFactor(STORIES_2_4, { single_stair: ss, max_stories: st }, 0.1, 0.05), 1);
    const t = leverCostTerms({ single_stair: ss, max_stories: st, fee_scale: 1 }, ctx10);
    if (t) assert.ok(t.plain.every((x) => x.hardFactor === 1 && x.extraMonths === 0));
  }
  assert.ok(storyCostFactor(4, null, 0.1, 0.05, 1) > 1); // the factor itself does bind above 3 stories
});

// ---------------------------------------------------------------- the stage S
test("stage a: S lies in [0, 1], is 0 with no lots, and Pencils lots = Fits lots x S", () => {
  const s = stage();
  const v = pencilShareDraw(s, d);
  assert.ok(v >= 0 && v <= 1);
  assert.equal(pencilShareDraw({ ...s, cellWeights: CELLS.map(() => 0) }, d), 0);
  const p = pencilsStage(1000, 0.25, 2);
  assert.deepEqual(p, { lots: 250, homes: 500, label: "at today's costs and rents" });
  assert.throws(() => pencilsStage(1, 1.5, 1));
});

test("stage b: S counts only realistic types (mix share at least the minimum), and rises with rents and values", () => {
  const s = stage();
  const none = { ...s, minShare: 1.01 };
  assert.equal(pencilShareDraw(none, d), 0);
  const lo = pencilShareDraw({ ...s, c: rule1({ ...c, medianRent: 300, medianValue: 60000 }) }, d), hi = pencilShareDraw({ ...s, c: rule1({ ...c, medianRent: 4000, medianValue: 900000 }) }, d);
  assert.ok(lo <= pencilShareDraw(s, d) + 1e-12 && pencilShareDraw(s, d) <= hi + 1e-12);
  assert.equal(lo, 0);
  assert.ok(hi > 0);
});

test("stage c: S equals the hand sum over cells and types of the type share where the type's best 2-4 option clears", () => {
  const s = stage(), wsum = s.cellWeights.reduce((a, b) => a + b, 0);
  let want = 0;
  const { landSurplus, IS_2_4, BPS_CLASS } = layer;
  CELLS.forEach((cell, ci) => {
    const ctx = { surplus: landSurplus(cell, s.c, d) };
    for (const t of BUILDER_TYPES) {
      let best: { m: number; size: "2" | "3-4" } | null = null;
      for (const o of TYPE_OPTIONS[t]) {
        if (!IS_2_4(o)) continue;
        const size = BPS_CLASS[o] as "2" | "3-4";
        if (s.mix[size][t as BuilderType] < s.minShare) continue;
        const r = evaluate(o, cell, t, s.c, d, ctx);
        if (r.m !== null && (best === null || r.m > best.m)) best = { m: r.m, size };
      }
      if (best && best.m > 0) want += (s.cellWeights[ci]! / wsum) * s.mix[best.size][t];
    }
  });
  assert.ok(Math.abs(pencilShareDraw(s, d) - Math.min(1, want)) < 1e-12);
});

test("terms: the frozen v2 file keeps every R2 and R3 term of the old file and marks every judgment for guard G-D", () => {
  const old = yamlFile("turbo/assumptions/rebuild_r2r3.yaml"), v2 = yamlFile("turbo/assumptions/rebuild_r2r3_v2.yaml");
  for (const p of old.parameters) assert.deepEqual(v2.parameters.find((q) => q.id === p.id)?.distribution, p.distribution, p.id);
  const text = readFileSync("turbo/assumptions/rebuild_r2r3_v2.yaml", "utf8");
  for (const p of v2.parameters) if (p.evidence === "judgment") assert.match(text, new RegExp(`id: ${p.id}\\n(?:    .*\\n)*?    g_d_source: reasoned_with_sensitivity`), p.id);
  assert.equal(v2.parameters.find((p) => p.id === "rb2_rule1_no_rent_aging")!.value, 1);
  assert.equal(v2.parameters.find((p) => p.id === "rb2_rule2_owner_by_buildings")!.value, 1);
  assert.equal(v2.parameters.find((p) => p.id === "rb_rent_growth")!.value, 0);
});
