/**
 * Group E (D-385): frozen cases that tests/model/approval-process.test.ts checks bit for bit. The digests in
 * FROZEN_DIGESTS were taken on origin/f5/build (620a9152, after D-375) before any group E change, so a change to
 * approvalClock.ts, proforma.ts or scenario.ts that moves any existing approval-clock variant (ks_sb418,
 * ks_sb418_hb2088 and ks_hb2088 among them), any pro forma or any adoption or cost-change increment at official
 * settings fails the test.
 */
import { createHash } from "node:crypto";
import {
  APPROVAL_CLOCK_VARIANTS, adoptionIncrement, clockEffect, costChangeIncrement, makeRng, proForma, runApprovalClock,
  type ApprovalClockVariant, type CountyContext, type Draws,
} from "../../model/index.ts";

const D = 32;
const YEARS = [2027, 2028, 2029, 2030, 2031];
const T10 = 0.043;

export function digest(arrs: ArrayLike<number>[]): string {
  const h = createHash("sha256");
  for (const a of arrs) h.update(Buffer.from(Float64Array.from(a).buffer));
  return h.digest("hex");
}

/** Seeded draws over the approval-clock parameters' own ranges (assumptions/levers/approval_clocks.yaml and the core). */
export function clockParams(seed = 385): Draws {
  const rng = makeRng(seed);
  const u = (lo: number, hi: number) => Float64Array.from({ length: D }, () => lo + (hi - lo) * rng());
  const ranges: Record<string, [number, number]> = {
    ac_permit_months_now: [1, 6], ac_permit_months_log_sd: [0.75, 2], ac_site_permit_months_now: [1, 4], ac_third_party_review_months: [0.3, 1.2],
    ac_time_cut_deemed: [0.5, 1], ac_time_cut_third_party: [0.2, 0.8], ac_time_cut_fee_refund: [0, 0.4], ac_certainty_deemed: [0.4, 0.9],
    ac_certainty_third_party: [0.2, 0.6], ac_certainty_fee_refund: [0, 0.3], ac_permit_risk_share: [0, 0.15], ac_share_under_3000_sqft: [0.6, 0.9],
    ac_az_scope_share_urban: [0.4, 0.8], ac_az_scope_share_suburban: [0.2, 0.5], ac_az_scope_share_rural: [0, 0.1], ac_ks_opt_in_share: [0, 0.4],
    ac_ga_site_permit_share: [0.3, 0.8], ac_ks_by_right_excluded_share: [0.2, 0.9], ac_ks_deemed_permit_stage_share: [0, 1],
    risk_premium_small_builder: [0.03, 0.04], construction_rate_spread: [0.02, 0.04], land_share_of_cost: [0.1, 0.3],
    vg_predevelopment_share_of_direct: [0.05, 0.15], share_penciling_now: [0.3, 0.6], yield_dispersion: [0.35, 1], fee_response_ramp_years: [1, 3],
  };
  return new Map(Object.entries(ranges).map(([k, [lo, hi]]) => [k, u(lo, hi)]));
}

export function clockCounties(): CountyContext[] {
  const rng = makeRng(2088);
  return (["urban", "suburban", "rural"] as const).map((densityClass, i) => ({
    geoid: `2000${i + 1}`, name: `County ${i + 1}`, sfDetached: 50000 + 10000 * i, medianGrossRent: 1000 + 100 * i, costScaler: 1, valuationPerUnit: 0,
    medianValue: 200000 + 30000 * i, valuationMultiPerUnit: 0, shareMultiUnit: 0.1 + 0.1 * i, densityClass,
    absorptionDraws: Float64Array.from({ length: D }, () => 0.5 + 0.5 * rng()), reformReach: { units: 0.8 + 0.05 * i, lots: 1 } as CountyContext["reformReach"],
  }));
}

export function clockBaseline(n: number): Float64Array[][] {
  const rng = makeRng(418);
  return Array.from({ length: n }, () => YEARS.map(() => Float64Array.from({ length: D }, () => 500 + 1500 * rng())));
}

/** Every new-home variant through runApprovalClock, and every variant's clockEffect (pa_sb1346's ADU path included). */
export function approvalClockCase(variant: ApprovalClockVariant): string {
  const p = clockParams(), terms = APPROVAL_CLOCK_VARIANTS[variant];
  const e = clockEffect(terms, p, T10, D);
  const arrs: ArrayLike<number>[] = [e.monthsNow, e.clockMonths, e.excess, e.saved, e.costRatio, e.aduCostRatio, e.premiumCut, e.returnRatio];
  if (terms.coverage !== "adu") {
    const c = clockCounties();
    const r = runApprovalClock({ counties: c, baselineCountyYear: clockBaseline(c.length), variant, years: YEARS, draws: D, params: p, treasury10y: T10 });
    arrs.push(r.stateTotalDraws, ...r.countyYearDraws!.flat(), ...r.upliftDraws);
    if (r.ownStateTotalDraws) arrs.push(r.ownStateTotalDraws);
    for (const f of r.fallbacks ?? []) arrs.push(f.stateTotalDraws, f.effect.saved, f.effect.costRatio, f.effect.returnRatio);
    if (r.priorLawStateTotalDraws) arrs.push(r.priorLawStateTotalDraws);
  }
  return digest(arrs);
}

/** 400 seeded pro formas over wide inputs (both investor types, land or none, per-unit or per-sq-ft cost, tax, insurance). */
export function proFormaCase(): string {
  const rng = makeRng(1346);
  const out: number[] = [];
  for (let i = 0; i < 400; i++) {
    const r = proForma(
      { id: "x", unitsPerProject: 1 + Math.floor(6 * rng()), netNewUnits: 1, sqftPerUnit: 500 + 1000 * rng(), parkingSpaces: Math.floor(3 * rng()), needsLand: rng() < 0.5, investor: rng() < 0.5 ? "small_local" : "institutional" },
      { rentPerUnitMonthly: 600 + 2000 * rng(), hardCostPerSqft: 120 + 300 * rng(), ...(rng() < 0.3 ? { hardCostPerUnit: 150000 + 200000 * rng() } : {}), landCostPerProject: 20000 + 200000 * rng() },
      { softCostShare: 0.1 + 0.2 * rng(), feesPerUnit: 50000 * rng(), costPerParkingSpace: 5000 + 30000 * rng(), opexAndVacancyShare: 0.25 + 0.2 * rng(), ...(rng() < 0.5 ? { extraInsurancePerUnit: 2000 * rng() } : {}), ...(rng() < 0.5 ? { propertyTaxExcess: 0.02 * rng() - 0.005 } : {}) },
      { treasury10y: 0.03 + 0.02 * rng(), riskPremium: 0.02 + 0.03 * rng(), constructionRate: 0.06 + 0.04 * rng(), constructionMonths: 6 + 18 * rng(), yieldDispersion: 0.2 + rng() },
    );
    out.push(r.hardCost, r.parkingCost, r.softCost, r.fees, r.land, r.financing, r.totalCost, r.noi, r.yieldOnCost, r.requiredReturn, r.pPencil);
  }
  return digest([out]);
}

/** 400 seeded adoption increments and cost-change increments. */
export function scenarioCase(): string {
  const rng = makeRng(2186);
  const out: number[] = [];
  for (let i = 0; i < 400; i++) {
    out.push(...adoptionIncrement({
      eligibleLots: 100000 * rng(), pPencil: rng(), matureAnnualUptake: 0.05 * rng(), rampYears: 4 * rng(), demandAbsorption: rng(), capacityLimiter: rng(),
      substitutionShare: 0.5 * rng(), netNewUnits: 1 + 3 * rng(),
    }, 5));
    const pb = rng();
    out.push(...costChangeIncrement({ baselineUnits: [1000 * rng(), 1000 * rng(), 1000 * rng()], pPencilBefore: pb < 0.1 ? 0 : pb, pPencilAfter: rng(), rampYears: 3 * rng(), demandAbsorption: rng() }));
  }
  return digest([out]);
}

export const FROZEN_VARIANTS: ApprovalClockVariant[] = ["wy_hb2", "az_sb1353", "ks_sb418", "ks_hb2088", "ks_sb418_hb2088", "ga_sb447", "pa_sb1346"];

/** Taken on origin/f5/build 620a9152 before any group E change (scratch run of the functions above). */
export const FROZEN_DIGESTS: Record<string, string> = {
  wy_hb2: "54b406d6d2a95e80990ef4a278ac63239c0575e000b3eaa798461e419c492be6",
  az_sb1353: "157a501d97492f83fc64d96dd702e003faacb836436249f58aaf47a5c125fa7c",
  ks_sb418: "d29671d61a4cf8440e428421edc0fa4c6d69e7cbd9258dde93a69e0a7ce509f0",
  ks_hb2088: "9692bb0b46fe1b77da8e7871116bb6dda858483bda69b3dbb73d604e0ad587ec",
  ks_sb418_hb2088: "335ab0c2be43c067192a4907d7792fc96f30687a2fb994e1bc1c4ca5eb2d2cb9",
  ga_sb447: "460f9dc9de79037be701eaef30bfef48bab4e9723355e72fbd06ffd33433fd71",
  pa_sb1346: "b2c4fe108b09fd4d0c60a1c739f6769118be76505e4ad8f4810a20f71839d69a",
  proForma: "2aefa73b3bcfba5e19f394be35a480b172a9e7ab1c5ad946da4289724669766b",
  scenario: "30c75bba04691d84d7ec0871d177ca6c38922bb1f6927e9f4470403011552972",
};
