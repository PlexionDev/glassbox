/**
 * F4 levers by_right and design_standards (D-385; docs/F4-LEVER-DESIGN.md 4.12 and 4.13): every existing approval-clock
 * variant, pro forma and adoption increment identical bit for bit at official settings (digests taken before the
 * change); the neutral settings give the official figures exactly; directions in every county, year and draw; the
 * approval-clock bounds; the lever file against the register; the D-384 two-piece uniform.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  APPROVAL_PROCESS_EVIDENCE_LABEL, APPROVAL_PROCESS_PARAMS, approvalProcessAduBill, BY_RIGHT_OFFICIAL, DESIGN_COST_PREMIUM_SETTING, DESIGN_STANDARDS_OFFICIAL,
  RELIEF_APPROVAL_ODDS_SETTING, adoptionIncrement, approvalCarry, approvalProcessAdoption, approvalProcessEffect, drawParameters,
  makeRng, proForma, sample, validateAssumptions,
  type AdoptionInputs, type ApprovalProcessEffect, type AssumptionFile, type ByRightSetting, type DesignStandardsSetting, type Draws,
} from "../../model/index.ts";
import { FROZEN_DIGESTS, FROZEN_VARIANTS, approvalClockCase, clockParams, proFormaCase, scenarioCase } from "./approval-process-frozen.ts";

const T10 = 0.043;
const D = 32; // clockParams draws
const YEARS = 5;
const file = parse(readFileSync(APPROVAL_PROCESS_PARAMS, "utf8")) as AssumptionFile & { settings: Record<string, { official: string; values: string[]; user_settings: { id: string; central: number; range: number[] }[] }>; evidence_label: string };

/** The lever file's draws through the shared sampler (D-384 two_piece_uniform in model/src/rng.ts; D-386). */
const drawLever = (n: number, seed: number): Draws => drawParameters([file], file.parameters.map((q) => q.id), n, seed);

/** Production-like draws: the approval-clock and core parameters (seeded, over their ranges) plus the lever file's own draws. */
function leverParams(over: Record<string, number> = {}, seed = 7): Draws {
  const p = clockParams();
  for (const [k, v] of drawLever(D, seed)) p.set(k, v);
  for (const [k, v] of Object.entries(over)) p.set(k, new Float64Array(D).fill(v));
  return p;
}

/** Seeded counties: rent, cost, uptake and the rest, for a missing-middle-like (land bought) and an ADU-like prototype. */
const COUNTIES = (() => {
  const rng = makeRng(2185);
  return Array.from({ length: 12 }, (_, i) => ({
    rent: 700 + 1800 * rng(), costSqft: 150 + 250 * rng(), land: 20000 + 150000 * rng(), lots: 5000 + 60000 * rng(),
    // Yearly take-up shares at the benchmarks' own scale (mature uptake a few percent; absorption below 1).
    uptake: 0.002 + 0.06 * rng(), absorption: 0.4 + 0.6 * rng(), subst: 0.3 * rng(), ramp: 1 + 3 * rng(), needsLand: i % 2 === 0,
  }));
})();
type County = (typeof COUNTIES)[number];

/** P_pencil for one county and draw, with an optional delay (cost factor, premium add) and design premium. */
function pencil(c: County, p: Draws, d: number, delay?: { costRatio: number; aduCostRatio: number; premiumAdd: number }, designPremium?: number): number {
  const prem = p.get("risk_premium_small_builder")![d]!, spread = p.get("construction_rate_spread")![d]!;
  return proForma(
    { id: "t", unitsPerProject: c.needsLand ? 4 : 1, netNewUnits: c.needsLand ? 3 : 1, sqftPerUnit: c.needsLand ? 1100 : 600, parkingSpaces: 0, needsLand: c.needsLand, investor: "small_local" },
    { rentPerUnitMonthly: c.rent, hardCostPerSqft: c.costSqft, landCostPerProject: c.land },
    { softCostShare: 0.2, feesPerUnit: 5000, costPerParkingSpace: 0, opexAndVacancyShare: 0.35,
      ...(designPremium !== undefined ? { designCostPremium: designPremium } : {}),
      ...(delay ? { approvalCostFactor: c.needsLand ? delay.costRatio : delay.aduCostRatio } : {}) },
    { treasury10y: T10, riskPremium: delay ? prem + delay.premiumAdd : prem, constructionRate: T10 + spread, constructionMonths: 12, yieldDispersion: 0.5 },
  ).pPencil;
}

/** Homes [county][draw][year] under the two levers, wired as docs/f5-wiring/E.md states (official: the published path). */
function homes(e: ApprovalProcessEffect, p: Draws): number[][][] {
  return COUNTIES.map((c) => Array.from({ length: D }, (_, d) => {
    const base: AdoptionInputs = { eligibleLots: c.lots, pPencil: pencil(c, p, d), matureAnnualUptake: c.uptake, rampYears: c.ramp, demandAbsorption: c.absorption, capacityLimiter: 1, substitutionShare: c.subst, netNewUnits: c.needsLand ? 3 : 1 };
    const at = (x: typeof e.plain, k: number) => ({ costRatio: x.costRatio[k]!, aduCostRatio: x.aduCostRatio[k]!, premiumAdd: x.premiumAdd[k]! });
    const inp = approvalProcessAdoption(base, e, d, {
      plain: e.official ? base.pPencil : pencil(c, p, d, at(e.plain, d)),
      reviewed: e.official ? base.pPencil : pencil(c, p, d, at(e.reviewed, d), e.designCostPremium),
    });
    return adoptionIncrement(inp, YEARS);
  }));
}
const run = (byRight: ByRightSetting, design: DesignStandardsSetting, p: Draws, opts: { approvalOdds?: number; designCostPremium?: number } = {}) =>
  homes(approvalProcessEffect({ byRight, design, params: p, treasury10y: T10, draws: D, ...opts }), p);
const official = (p: Draws) => COUNTIES.map((c) => Array.from({ length: D }, (_, d) => adoptionIncrement({ eligibleLots: c.lots, pPencil: pencil(c, p, d), matureAnnualUptake: c.uptake, rampYears: c.ramp, demandAbsorption: c.absorption, capacityLimiter: 1, substitutionShare: c.subst, netNewUnits: c.needsLand ? 3 : 1 }, YEARS)));
function leq(a: number[][][], b: number[][][], what: string, strictSomewhere = true): void {
  let strict = false;
  a.forEach((cd, i) => cd.forEach((yd, d) => yd.forEach((x, h) => {
    assert.ok(x >= 0, `${what}: negative homes`);
    assert.ok(x <= b[i]![d]![h]! + 1e-9 * Math.max(1, b[i]![d]![h]!), `${what}: county ${i} draw ${d} year ${h}: ${x} > ${b[i]![d]![h]!}`);
    if (x < b[i]![d]![h]! - 1e-9) strict = true;
  })));
  if (strictSomewhere) assert.ok(strict, `${what}: no county, year or draw moved (the lever does nothing)`);
}

test("official settings: every existing approval-clock variant, pro forma and adoption increment identical bit for bit (digests before D-385)", () => {
  for (const v of FROZEN_VARIANTS) assert.equal(approvalClockCase(v), FROZEN_DIGESTS[v], `approval clock ${v} moved`);
  assert.equal(proFormaCase(), FROZEN_DIGESTS.proForma, "proForma moved");
  assert.equal(scenarioCase(), FROZEN_DIGESTS.scenario, "adoptionIncrement or costChangeIncrement moved");
});

test("official settings: approvalProcessEffect is official and returns the published adoption inputs unchanged", () => {
  const p = leverParams();
  // Both official: returns before reading any parameter (an empty parameter map is enough).
  const e = approvalProcessEffect({ byRight: BY_RIGHT_OFFICIAL, design: DESIGN_STANDARDS_OFFICIAL, params: new Map(), treasury10y: T10, draws: D });
  assert.equal(e.official, true);
  assert.equal(e.approvalOdds, undefined);
  assert.equal(e.deterrence, undefined);
  assert.throws(() => approvalProcessEffect({ byRight: "hearing", design: DESIGN_STANDARDS_OFFICIAL, params: new Map(), treasury10y: T10, draws: D }), /no draws/);
  assert.equal(e.reviewShare, undefined);
  const base: AdoptionInputs = { eligibleLots: 100, pPencil: 0.4, matureAnnualUptake: 0.02, rampYears: 2, demandAbsorption: 0.8, capacityLimiter: 1, substitutionShare: 0.1, netNewUnits: 1 };
  assert.equal(approvalProcessAdoption(base, e, 0, { plain: 0.1, reviewed: 0.1 }), base);
  assert.deepEqual(run("by_right", "objective", p), official(p));
});

test("by_right: odds 1, extra months 0 and deterrence 0 give the by-right figures exactly (with either design setting)", () => {
  const p = leverParams({ f4_relief_extra_months: 0, f4_relief_deterrence: 0 });
  assert.deepEqual(run("hearing", "objective", p, { approvalOdds: 1 }), official(p));
  assert.deepEqual(run("hearing", "local_review", p, { approvalOdds: 1 }), run("by_right", "local_review", p));
});

test("design_standards: premium 0 and time share 0 give the objective figures exactly (with either by_right setting)", () => {
  const p = leverParams({ f4_design_time_share: 0 });
  assert.deepEqual(run("by_right", "local_review", p, { designCostPremium: 0 }), official(p));
  assert.deepEqual(run("hearing", "local_review", p, { designCostPremium: 0 }), run("hearing", "objective", p));
});

test("by_right: hearing <= by right in every county, year and draw, at every user odds on the register grid", () => {
  const p = leverParams();
  for (const odds of [0.5, 0.6, 0.7, 0.8, 0.875, 0.95]) {
    leq(run("hearing", "objective", p, { approvalOdds: odds }), official(p), `hearing at odds ${odds}`);
    leq(run("hearing", "local_review", p, { approvalOdds: odds }), run("by_right", "local_review", p), `hearing with local review at odds ${odds}`);
  }
  // Odds alone (no months, no deterrence) and months alone (odds 1) each lower the result.
  leq(run("hearing", "objective", leverParams({ f4_relief_extra_months: 0, f4_relief_deterrence: 0 }), { approvalOdds: 0.7 }), official(p), "odds only");
  const pm = leverParams({ f4_relief_deterrence: 0 });
  leq(run("hearing", "objective", pm, { approvalOdds: 1 }), official(pm), "months only");
  // Lower odds never raise the result.
  leq(run("hearing", "objective", p, { approvalOdds: 0.5 }), run("hearing", "objective", p, { approvalOdds: 0.95 }), "odds 0.5 vs 0.95");
});

test("design_standards: local review <= objective everywhere, and non-increasing in the premium", () => {
  const p = leverParams();
  const grid = [0, 0.02, 0.035, 0.05, 0.08];
  for (const br of ["by_right", "hearing"] as const) {
    const obj = run(br, "objective", p);
    let prev = obj;
    for (const prem of grid) {
      const cur = run(br, "local_review", p, { designCostPremium: prem });
      // By right, review months alone already lower it at premium 0; under a hearing premium 0 changes nothing.
      leq(cur, obj, `${br} local review at premium ${prem}`, br === "by_right" || prem > 0);
      leq(cur, prev, `${br} premium ${prem} vs the previous grid point`, prem > 0);
      prev = cur;
    }
  }
});

test("local review: the correction equals the reviewed and unreviewed lots run apart", () => {
  const inp: AdoptionInputs = { eligibleLots: 50000, pPencil: 0.45, matureAnnualUptake: 0.05, rampYears: 2.5, demandAbsorption: 0.7, capacityLimiter: 1, substitutionShare: 0.15, netNewUnits: 3, approvalOdds: 0.8, deterrence: 0.2 };
  const r = 0.3, pr = 0.31;
  const both = adoptionIncrement({ ...inp, localReview: { lotShare: r, pPencil: pr } }, 5);
  const plain = adoptionIncrement({ ...inp, eligibleLots: inp.eligibleLots * (1 - r) }, 5);
  const reviewed = adoptionIncrement({ ...inp, eligibleLots: inp.eligibleLots * r, pPencil: pr }, 5);
  both.forEach((x, t) => assert.ok(Math.abs(x - (plain[t]! + reviewed[t]!)) <= 1e-9 * x, `year ${t}`));
  assert.ok(both.reduce((a, b) => a + b) < adoptionIncrement(inp, 5).reduce((a, b) => a + b));
  assert.throws(() => adoptionIncrement({ ...inp, approvalOdds: 1.2 }, 5), /approvalOdds/);
  assert.throws(() => adoptionIncrement({ ...inp, deterrence: -0.1 }, 5), /deterrence/);
  assert.throws(() => adoptionIncrement({ ...inp, localReview: { lotShare: -0.1, pPencil: 0.3 } }, 5), /lotShare/);
});

test("approval-clock bounds hold: cost ratio >= 1, premium add in [0, premium x permit-risk share], closed form", () => {
  const p = leverParams();
  for (const [br, ds] of [["hearing", "objective"], ["by_right", "local_review"], ["hearing", "local_review"]] as const) {
    const e = approvalProcessEffect({ byRight: br, design: ds, params: p, treasury10y: T10, draws: D });
    for (const x of [e.plain, e.reviewed]) {
      for (let d = 0; d < D; d++) {
        const prem = p.get("risk_premium_small_builder")![d]!, rs = p.get("ac_permit_risk_share")![d]!;
        assert.ok(x.costRatio[d]! >= 1 && x.aduCostRatio[d]! >= 1, "cost ratio below 1");
        assert.ok(x.premiumAdd[d]! >= 0 && x.premiumAdd[d]! <= prem * rs + 1e-15, "premium add above the timing part");
        assert.ok(x.costRatio[d]! >= x.aduCostRatio[d]!, "new homes carry land as well");
      }
    }
  }
  // Closed form at one draw: hearing, X months on every lot.
  const e = approvalProcessEffect({ byRight: "hearing", design: "objective", params: p, treasury10y: T10, draws: D });
  const g = (id: string) => p.get(id)![3]!;
  const M = g("ac_permit_months_now"), X = g("f4_relief_extra_months"), r = T10 + g("construction_rate_spread");
  const Xp = X * (1 - g("f4_design_time_share")); // a hearing without case-by-case review
  assert.equal(e.plain.extraMonths[3], Xp);
  assert.ok(Math.abs(e.plain.costRatio[3]! - (1 + approvalCarry(M + Xp, g("land_share_of_cost"), g("vg_predevelopment_share_of_direct"), r)) / (1 + approvalCarry(M, g("land_share_of_cost"), g("vg_predevelopment_share_of_direct"), r))) < 1e-15);
  assert.ok(Math.abs(e.plain.premiumAdd[3]! - g("risk_premium_small_builder") * g("ac_permit_risk_share") * Xp / (M + Xp)) < 1e-15);
  assert.ok(Math.abs(e.plain.aduCostRatio[3]! - (1 + approvalCarry(M + X * (1 - g("f4_design_time_share")), 0, g("vg_predevelopment_share_of_direct"), r)) / (1 + approvalCarry(M, 0, g("vg_predevelopment_share_of_direct"), r))) < 1e-15, "ADU cost ratio: land 0");
  assert.equal(e.approvalOdds, 0.8);
  assert.equal(e.deterrence![3], g("f4_relief_deterrence"));
  // By right with review: reviewed lots wait time share x X; plain lots wait nothing.
  const er = approvalProcessEffect({ byRight: "by_right", design: "local_review", params: p, treasury10y: T10, draws: D });
  assert.equal(er.plain.extraMonths[3], 0);
  assert.ok(Math.abs(er.reviewed.extraMonths[3]! - g("f4_design_time_share") * X) < 1e-15);
  assert.equal(er.designCostPremium, DESIGN_COST_PREMIUM_SETTING.central);
  assert.throws(() => approvalProcessEffect({ byRight: "hearing", design: "objective", params: p, treasury10y: T10, draws: D, approvalOdds: 1.1 }), /odds/);
  assert.throws(() => approvalProcessEffect({ byRight: "hearing" as ByRightSetting, design: "strict" as DesignStandardsSetting, params: p, treasury10y: T10, draws: D }), /unknown/);
});

test("lever file: validates, its inputs equal the register's centrals and ranges, settings and label as ruled", () => {
  assert.deepEqual(validateAssumptions(file, "approval_process.yaml"), []);
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; inputs: { id: string; central: number; range: number[]; label_assumption_driven?: boolean }[] }[] };
  const ids = new Set(file.parameters.map((q) => q.id));
  for (const lv of reg.levers.filter((l) => l.id === "by_right" || l.id === "design_standards")) {
    for (const inp of lv.inputs) {
      if (inp.id === "ac_permit_risk_share") { assert.ok(!ids.has(inp.id), "ac_permit_risk_share must not be repeated (ruling M2)"); continue; }
      const q = file.parameters.find((x) => x.id === inp.id);
      assert.ok(q, `${inp.id} missing from the lever file`);
      assert.equal(q.value, inp.central, inp.id);
      const dist = q.distribution as unknown as { type: string; min?: number; median?: number; max?: number };
      if (dist.type === "fixed") {
        const us = Object.values(file.settings).flatMap((s) => s.user_settings).find((u) => u.id === inp.id);
        assert.ok(us, `${inp.id} is fixed but not a user setting`);
        assert.deepEqual(us.range, inp.range);
        assert.equal(us.central, inp.central);
      } else {
        assert.equal(dist.type, "two_piece_uniform", `${inp.id}: D-384 distribution`);
        assert.deepEqual([dist.min, dist.median, dist.max], [inp.range[0], inp.central, inp.range[1]], inp.id);
      }
      assert.equal(inp.label_assumption_driven, true, `${inp.id}: register flags it assumption-driven`);
    }
  }
  assert.equal(file.parameters.length, 6);
  assert.equal(file.settings.by_right!.official, BY_RIGHT_OFFICIAL);
  assert.equal(file.settings.design_standards!.official, DESIGN_STANDARDS_OFFICIAL);
  assert.deepEqual(file.settings.by_right!.user_settings[0], { id: RELIEF_APPROVAL_ODDS_SETTING.id, central: RELIEF_APPROVAL_ODDS_SETTING.central, range: [...RELIEF_APPROVAL_ODDS_SETTING.range] });
  assert.deepEqual(file.settings.design_standards!.user_settings[0], { id: DESIGN_COST_PREMIUM_SETTING.id, central: DESIGN_COST_PREMIUM_SETTING.central, range: [...DESIGN_COST_PREMIUM_SETTING.range] });
  assert.equal(file.evidence_label, APPROVAL_PROCESS_EVIDENCE_LABEL);
  assert.equal(APPROVAL_PROCESS_EVIDENCE_LABEL, "assumption-driven: shows direction, not size");
  // The validator catches a central that is not the median.
  const bad = { ...file, parameters: file.parameters.map((q) => (q.id === "f4_relief_extra_months" ? { ...q, value: 4 } : q)) };
  assert.ok(validateAssumptions(bad, "approval_process.yaml").some((m) => m.includes("must equal the two-piece uniform's median")));
});

test("D-384 two-piece uniform: the definition, draws' median at the central, range kept, one stream per parameter", () => {
  // The definition: u below 0.5 maps onto [min, median], from 0.5 onto [median, max].
  const fixedU = (u: number) => () => u;
  const tp = { type: "two_piece_uniform", min: 1, median: 3, max: 9 } as const;
  assert.equal(sample(tp, 3, fixedU(0)), 1);
  assert.equal(sample(tp, 3, fixedU(0.25)), 2);
  assert.equal(sample(tp, 3, fixedU(0.5)), 3);
  assert.equal(sample(tp, 3, fixedU(0.75)), 6);
  const N = 20001;
  const big = drawLever(N, 385);
  for (const q of file.parameters) {
    const a = Float64Array.from(big.get(q.id)!).sort();
    const dist = q.distribution as unknown as { type: string; min: number; max: number };
    if (dist.type === "fixed") { assert.ok(a.every((x) => x === q.value)); continue; }
    const med = a[(N - 1) / 2]!, width = dist.max - dist.min;
    assert.ok(Math.abs(med - q.value) < 0.02 * width, `${q.id}: draws' median ${med} vs central ${q.value}`);
    assert.ok(a[0]! >= dist.min && a[N - 1]! <= dist.max, `${q.id}: outside its range`);
  }
  // Same seed, same draws; another seed, other draws.
  assert.deepEqual(drawLever(50, 1), drawLever(50, 1));
  assert.notDeepEqual(drawLever(50, 1).get("f4_relief_extra_months"), drawLever(50, 2).get("f4_relief_extra_months"));
});

test("hearing with local review: reviewed lots wait the plain lots' months plus the design split, at the drawn time shares", () => {
  const p = leverParams();
  const ts = p.get("f4_design_time_share")!, X = p.get("f4_relief_extra_months")!;
  assert.ok(ts.some((x) => x > 0.05), "drawn time shares, not 0");
  const e = approvalProcessEffect({ byRight: "hearing", design: "local_review", params: p, treasury10y: T10, draws: D });
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(e.reviewed.extraMonths[d]! - X[d]!) < 1e-12, "reviewed lots wait X under a hearing (no double count)");
    assert.ok(Math.abs(e.plain.extraMonths[d]! - X[d]! * (1 - ts[d]!)) < 1e-12, "plain lots wait X x (1 - ts) under a hearing");
    assert.ok(Math.abs(e.reviewed.extraMonths[d]! - (e.plain.extraMonths[d]! + ts[d]! * X[d]!)) < 1e-12, "reviewed = plain + ts x X");
  }
  const eo = approvalProcessEffect({ byRight: "hearing", design: "objective", params: p, treasury10y: T10, draws: D });
  assert.deepEqual(eo.plain.extraMonths, e.plain.extraMonths, "objective standards: every lot waits X x (1 - ts)");
  // At the drawn time shares the reviewed lots lose more (premium 0): local review below objective somewhere, never above.
  leq(run("hearing", "local_review", p, { designCostPremium: 0 }), run("hearing", "objective", p), "hearing, review months only");
  // Where the split is 0 the two settings are equal exactly.
  const p0 = leverParams({ f4_design_time_share: 0 });
  assert.deepEqual(run("hearing", "local_review", p0, { designCostPremium: 0 }), run("hearing", "objective", p0));
});

test("deterrence removes lots for good; approval odds act on the yearly rate", () => {
  const base: AdoptionInputs = { eligibleLots: 40000, pPencil: 0.5, matureAnnualUptake: 0.08, rampYears: 1, demandAbsorption: 0.9, capacityLimiter: 1, substitutionShare: 0.1, netNewUnits: 1 };
  const sum = (a: number[]) => a.reduce((x, y) => x + y, 0);
  // Deterrence d is exactly the run on (1 - d) of the lots.
  assert.deepEqual(adoptionIncrement({ ...base, deterrence: 0.25 }, 5), adoptionIncrement({ ...base, eligibleLots: 30000 }, 5));
  // Odds a scale the yearly rate: year 1 by a, later years by less (denied owners apply again from a larger pool).
  const a = 0.6, byOdds = adoptionIncrement({ ...base, approvalOdds: a }, 5), br = adoptionIncrement(base, 5);
  assert.ok(Math.abs(byOdds[0]! - a * br[0]!) < 1e-9);
  for (let t = 1; t < 5; t++) assert.ok(byOdds[t]! / br[t]! > a, `year ${t + 1}: re-application keeps the pool larger`);
  assert.ok(sum(byOdds) < sum(br));
});

test("ADU bills: current law held at by right, the whole loss charged to the bill, floored at 0", () => {
  const br = [100, 200, 300], lever = [70, 150, 240];
  const r = approvalProcessAduBill(br, lever, 0.4);
  assert.deepEqual(r.lawAlone, [40, 80, 120]);
  assert.deepEqual(r.covered, br);
  r.bill.forEach((x, t) => assert.ok(Math.abs(x - (br[t]! * 0.6 - (br[t]! - lever[t]!))) < 1e-12));
  // Bill + current law + loss = by right; current law never moves with the lever.
  r.bill.forEach((x, t) => assert.ok(Math.abs(x + r.lawAlone[t]! + (br[t]! - lever[t]!) - br[t]!) < 1e-9));
  assert.deepEqual(approvalProcessAduBill(br, [10, 20, 30], 0.4).lawAlone, r.lawAlone);
  assert.deepEqual(approvalProcessAduBill(br, [10, 20, 30], 0.4).bill, [0, 0, 0], "floored at 0");
  // No loss: the published split (increment x (1 - lawShare)), bit for bit.
  assert.deepEqual(approvalProcessAduBill(br, br, 0.4).bill, br.map((x) => x * (1 - 0.4)));
  // Through the lever: hearing increments under the by-right ones keep current law fixed and the bill non-negative.
  const p = leverParams();
  const h = run("hearing", "local_review", p), o = official(p);
  h.forEach((cd, i) => cd.forEach((yd, d) => {
    const s = approvalProcessAduBill(o[i]![d]!, yd, 0.3);
    assert.deepEqual(s.covered, o[i]![d]!, "covered is the by-right increment");
    s.bill.forEach((x, t) => assert.ok(x >= 0 && x <= o[i]![d]![t]! * 0.7 + 1e-9));
    assert.deepEqual(s.lawAlone, o[i]![d]!.map((x) => x * 0.3));
  }));
});
