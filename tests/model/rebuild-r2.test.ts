// Builder economics rebuild R2 (docs/BUILDER-ECONOMICS-R1.md §1): one test group per fix, proving the corrected
// behaviour, plus the R3 builder-type terms (§2) and the isolation of the next-version module from production.
import { strict as assert } from "node:assert";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { makeRng, sample, normalInv } from "../../model/index.ts";
import { BASIS, hurdle, irr, margin, saleFlows, schedule } from "../../turbo/src/rebuild/basis.ts";
import { cdf, corr, ks2, loadOnFactor, marketFactor } from "../../turbo/src/rebuild/market.ts";
import { ageZero, assertSameYear, bandAge, moveDollars, shrink } from "../../turbo/src/rebuild/revenue.ts";
import { BUILDER_TYPES, R_OPTIONS, TYPE_OPTIONS, UNITS, codeLineOf, evaluate, financingLineOf, hardCost, landSurplus, lotMarketPrice, type RCounty, type RDraw } from "../../turbo/src/rebuild/layer.ts";
import { mixFor, ownerChannelSmooth, realisticTypes, shrinkShare, type MixInputs } from "../../turbo/src/rebuild/mix.ts";
import type { Cell } from "../../turbo/src/options.ts";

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
const ctx = { surplus: 0 };

// ---------------------------------------------------------------- fix 1: one return basis, financing charged once
test("fix 1a: known-answer IRR to 1e-6 (10% a year: 100 out, 110 back after 12 months)", () => {
  const f = Array(13).fill(0); f[0] = -100; f[12] = 110;
  assert.ok(Math.abs(irr(f)! - 0.1) < 1e-6);
  const g = [-1000, ...Array(23).fill(0), 1000 * 1.08 ** 2]; // 8% a year over two years
  assert.ok(Math.abs(irr(g)! - 0.08) < 1e-6);
});

test("fix 1b: financing terms never change R (only gates move): loan rate, spreads, loan-to-value and coverage", () => {
  for (const t of BUILDER_TYPES) for (const o of TYPE_OPTIONS[t]) for (const cell of [vacantRoom, { lot: "small", existing: "occupied_later" } as Cell]) {
    const a = evaluate(o, cell, t, c, d, ctx);
    for (const dd of [{ ...d, ownerMortgageSpread: 0.05 }, { ...d, constructionSpread: 0.08 }, { ...d, commercialLtv: 0.5, commercialDscr: 1.0 }]) {
      const b = evaluate(o, cell, t, c, dd, ctx);
      if (a.feasible && b.feasible) assert.equal(a.R, b.R, `${t} ${o}: R moved with a financing term`);
      assert.equal(a.H, b.H, `${t} ${o}: H moved with a financing term`);
    }
    if (a.feasible) assert.ok(!Object.keys(a.lines).some((k) => /interest|carry|financing/.test(k)), `${t} ${o}: an interest line is charged`);
  }
});

test("fix 1c: P1 trace regression, Allegheny new single-family home at the central draw: R = 9.0%/yr, m = +0.02 (was 3.0%, -1.07)", () => {
  // docs/P1-TRACE-AUDIT.md §2: land $40,474 at month 0; hard $336,277 + soft $72,300 + fees $5,146 over months 3-11; sale $483,200 at month 15
  const f = saleFlows({ land: 40474, demolition: 0, spend: 336277 + 72300 + 5146 }, schedule(2.5, 9, 3), 483200);
  const R = irr(f)!, H = hurdle(0.045, { treasury: 0.0429, treasury0: 0.0429, k: 0.75 });
  assert.equal(Math.round(R * 1000) / 1000, 0.09);
  assert.equal(Math.round(H * 10000) / 10000, 0.0879);
  assert.equal(Math.round(margin(R, H)! * 100) / 100, 0.02);
});

test("fix 1d: every option of every type is on the same basis, so no option ranks against another on a different one", () => {
  for (const t of BUILDER_TYPES) for (const o of R_OPTIONS) assert.equal(evaluate(o, vacantRoom, t, c, d, ctx).basis, BASIS);
});

// ---------------------------------------------------------------- fix 2: correlated costs and revenues
const tri = { type: "triangular", min: 0.85, mode: 1, max: 1.15 } as const;
const tri2 = { type: "triangular", min: 0.9, mode: 1, max: 1.15 } as const;
const drawsOf = (dist: typeof tri | typeof tri2, seed: number, n: number) => { const r = makeRng(seed); return Float64Array.from({ length: n }, () => sample(dist, 1, r)); };
const scores = (x: Float64Array, dist: typeof tri | typeof tri2) => Float64Array.from(x, (v) => normalInv(Math.min(1 - 1e-12, Math.max(1e-12, cdf(dist, 1, v)))));

test("fix 2a: 20,000 draws: the normal-score correlation of two loaded inputs is within 0.02 of sqrt(rho_x rho_y)", () => {
  const n = 20000, z = marketFactor(n, 20261025);
  for (const [ra, rb] of [[0.5, 0.5], [0.25, 0.75], [0.6, 0.3]] as const) {
    const a = loadOnFactor(drawsOf(tri, 1, n), tri, 1, z, ra), b = loadOnFactor(drawsOf(tri2, 2, n), tri2, 1, z, rb);
    assert.ok(Math.abs(corr(scores(a, tri), scores(b, tri2)) - Math.sqrt(ra * rb)) < 0.02);
  }
});

test("fix 2b: each marginal is unchanged (two-sample KS p > 0.01 against the rho = 0 draws)", () => {
  const n = 20000, z = marketFactor(n, 7), x = drawsOf(tri, 3, n);
  for (const rho of [0.25, 0.5, 0.75]) assert.ok(ks2(loadOnFactor(x, tri, 1, z, rho), drawsOf(tri, 99, n)).p > 0.01);
});

test("fix 2c: rho = 0 reproduces today's draws bit for bit at the same seed", () => {
  const x = drawsOf(tri, 5, 400);
  assert.equal(loadOnFactor(x, tri, 1, marketFactor(400, 1), 0), x);
});

test("fix 2d: fourplex: corr(log NOI, log cost) rises toward the target when rent and hard cost load on the factor", () => {
  const n = 2000, z = marketFactor(n, 11), rent = drawsOf(tri2, 12, n), hard = drawsOf(tri, 13, n);
  const run = (rho: number) => {
    const rr = loadOnFactor(rent, tri2, 1, z, rho), hh = loadOnFactor(hard, tri, 1, z, rho);
    const noi: number[] = [], cost: number[] = [];
    for (let i = 0; i < n; i++) { const r = evaluate("fourplex_rent", vacantRoom, "professional_developer", c, { ...d, rentDraw: rr[i]!, hardVsValuation: hh[i]! }, ctx); noi.push(Math.log(r.lines.noi_year!)); cost.push(Math.log(r.lines.total_capital!)); }
    return corr(noi, cost);
  };
  const r0 = run(0), r5 = run(0.5);
  assert.ok(r5 > r0 + 0.3, `corr ${r0} -> ${r5}`);
});

// ---------------------------------------------------------------- fix 3: new-unit rents and prices
test("fix 3a: synthetic year-built bands: the age-zero rent is at least the newest band's and matches a hand calculation", () => {
  const bands = [{ label: "2020+", age: bandAge(2024, 2020, null), median: 1500 }, { label: "2010-2019", age: bandAge(2024, 2010, 2019), median: 1300 }, { label: "2000-2009", age: bandAge(2024, 2000, 2009), median: 1100 }];
  assert.deepEqual(bands.map((b) => b.age), [0.5, 7.5, 17.5]);
  const z = ageZero(bands)!;
  // hand: slope of ln(1500, 1300, 1100) on (0.5, 7.5, 17.5)
  const xs = [0.5, 7.5, 17.5], ys = [1500, 1300, 1100].map(Math.log), mx = 25.5 / 3, my = ys.reduce((a, b) => a + b) / 3;
  const slope = xs.reduce((t, x, i) => t + (x - mx) * (ys[i]! - my), 0) / xs.reduce((t, x) => t + (x - mx) ** 2, 0);
  assert.ok(Math.abs(z.value - 1500 * Math.exp(-slope * 0.5)) < 1e-9 && z.value >= 1500);
  assert.equal(ageZero([{ label: "a", age: 0.5, median: 1500 }, { label: "b", age: 7.5, median: 1600 }])!.value, 1500, "a rising gradient is not extrapolated");
});

test("fix 3b: rent and cost carry the same dollar year, or the build stops", () => {
  assert.throws(() => assertSameYear({ amount: 1, year: 2021 }, { amount: 1, year: 2024 }, "rent vs cost"));
  const cpi = new Map([[2021, 100], [2024, 115]]);
  assert.deepEqual(moveDollars({ amount: 1000, year: 2021 }, 2024, cpi), { amount: 1150, year: 2024 });
  assert.throws(() => moveDollars({ amount: 1, year: 2019 }, 2024, cpi));
});

test("fix 3c: a county with no newest-band estimate gets the state premium, never a missing value", () => {
  const s = shrink([{ geoid: "1", x: Math.log(1.3), se: 0.05 }, { geoid: "2", x: Math.log(1.1), se: 0.05 }, { geoid: "3", x: null, se: NaN }]);
  assert.equal(s.counties[2]!.source, "state");
  assert.equal(s.counties[2]!.logPremium, s.stateMean);
  assert.equal(ageZero([{ label: "2020+", age: 0.5, median: null }, { label: "2010-2019", age: 7.5, median: 1300 }]), null);
});

test("fix 3d: 2-4 rent moves off the all-stock median to the new-unit premium", () => {
  const r = evaluate("fourplex_rent", vacantRoom, "professional_developer", c, d, ctx);
  assert.equal(r.lines.rent_per_unit_month, c.medianRent * c.rentPremium.u34);
  assert.notEqual(r.lines.rent_per_unit_month, c.medianRent);
});

// ---------------------------------------------------------------- fix 4: land by case
test("fix 4a: the same vacant lot at u = 4 costs at least as much as at u = 1; equal when sigma_L = 0", () => {
  const hi = { ...c, medianRent: 2200 }; // rents at which a multi-unit use out-earns a single-family home on this lot
  const s = landSurplus(vacantRoom, hi, d);
  assert.ok(s > 0);
  assert.ok(lotMarketPrice(vacantRoom, hi, d, s) > lotMarketPrice(vacantRoom, hi, d, 0));
  assert.equal(landSurplus(vacantRoom, { ...c, medianRent: 300, valuePremium: { sf: 1.8, attached: 0.5 } }, d), 0, "no surplus: priced as single-family land");
  assert.equal(lotMarketPrice(vacantRoom, c, { ...d, sigmaL: 0 }, s), lotMarketPrice(vacantRoom, c, d, 0));
  assert.equal(lotMarketPrice(vacantRoom, c, d, 0), c.landPerSqft * c.roomLotSqft, "u = 1 is single-family land");
});

test("fix 4b: the existing owner has no purchase line; opportunity cost = market value x (1 - selling cost)", () => {
  for (const cell of [vacantRoom, { lot: "room", existing: "occupied_pre1950" } as Cell]) {
    const s = landSurplus(cell, c, d);
    const r = evaluate("duplex_rent", cell, "existing_landowner", c, d, { surplus: s });
    assert.equal(r.lines.land_purchase, undefined);
    assert.ok(Math.abs(r.lines.land_opportunity_cost! - lotMarketPrice(cell, c, d, s) * (1 - d.sellingCost)) < 1e-6);
    assert.ok(!Object.keys(r.lines).some((k) => /carry|closing|acquisition/.test(k)));
  }
});

test("fix 4c: an occupied lot's price rises with lot size", () => {
  const small = lotMarketPrice({ lot: "small", existing: "occupied_later" }, c, d, 0), room = lotMarketPrice({ lot: "room", existing: "occupied_later" }, c, d, 0);
  assert.ok(room > small);
  assert.ok(lotMarketPrice({ lot: "room", existing: "occupied_later" }, c, { ...d }, 0) < lotMarketPrice({ lot: "room", existing: "occupied_later" }, { ...c, roomLotSqft: 12000 }, d, 0));
});

test("fix 4d: teardown accounting matches T1 (improved value x 0.8 before 1950, plus demolition) on a small lot", () => {
  const r = evaluate("duplex_rent", { lot: "small", existing: "occupied_pre1950" }, "professional_developer", c, d, ctx);
  assert.equal(r.lines.land_purchase, c.medianValue * d.oldHomePriceRatio);
  assert.equal(r.lines.demolition, d.demolition);
});

// ---------------------------------------------------------------- fix 5: owner-occupant and for-sale paths
test("fix 5a: a 3-4 unit owner-occupant case is infeasible when PITI exceeds net self-sufficiency rental income", () => {
  const ok = evaluate("fourplex_rent", vacantRoom, "owner_occupant", { ...c, medianRent: 1700 }, d, ctx);
  assert.ok(ok.feasible, ok.why ?? "");
  const lowRent = evaluate("fourplex_rent", vacantRoom, "owner_occupant", { ...c, medianRent: 400 }, d, ctx);
  assert.equal(lowRent.feasible, false);
  assert.match(lowRent.why ?? "", /self-sufficiency/);
  assert.ok(evaluate("duplex_rent", vacantRoom, "owner_occupant", { ...c, medianRent: 400 }, d, ctx).why?.match(/self-sufficiency/) == null, "2 units: no self-sufficiency test");
});

test("fix 5b: a loan above the county limit for its unit count is infeasible", () => {
  const r = evaluate("duplex_rent", vacantRoom, "owner_occupant", { ...c, loanLimit: { u2: 100000, u3: 950000, u4: 1100000 } }, d, ctx);
  assert.equal(r.feasible, false);
  assert.match(r.why!, /limit/);
});

test("fix 5c: the owner's own unit counts as imputed rent at the new-unit rent, so it enters R", () => {
  const oo = evaluate("duplex_rent", vacantRoom, "owner_occupant", c, d, ctx), dev = evaluate("duplex_rent", vacantRoom, "professional_developer", c, d, ctx);
  assert.equal(oo.lines.noi_year, dev.lines.noi_year, "both units earn the new-unit rent");
  assert.ok(Math.abs(oo.lines.noi_year! - (2 * oo.lines.rent_per_unit_month! * 12 * (1 - d.opexShare) - (c.ptaxRate - d.ptaxReference) * (oo.lines.total_capital! - oo.lines.demolition!))) < 1e-6);
  assert.ok(oo.H < dev.H);
});

test("fix 5d: 5+ unit options never get the owner-occupant type or a residential mortgage", () => {
  const r = evaluate("u5_19_rent", vacantRoom, "owner_occupant", c, d, ctx);
  assert.equal(r.feasible, false);
  assert.equal(financingLineOf("u5_19_rent"), "commercial");
  assert.equal(mixFor("5+", { ownerOccupied2_4Share: 0.6, qualifyingShare: 0.5, contractorBuiltShare: 0.2, transferRatio: 0.75, ownerBuiltShare: 0.1, nonemployerRatio: 1, patientShare: 0.3, lihtcShare: 0 }).owner_occupant, 0);
});

test("fix 5e: the triplex is its own option, derived from the duplex valuation with the 3-unit code steps", () => {
  assert.equal(codeLineOf("triplex_rent", c), "building_code");
  assert.equal(codeLineOf("duplex_rent", c), "residential_code");
  assert.equal(codeLineOf("townhouse_sale", c), "residential_code", "townhouses stay under the residential code");
  const h = hardCost("triplex_rent", c, d);
  assert.equal(h.codeStep, c.hardPerUnit.u2 * d.ibcStep + d.sprinklerPerUnit);
  assert.equal(hardCost("fourplex_rent", c, d).codeStep, 0, "BPS 3-4 valuation is not stepped twice");
  assert.ok(R_OPTIONS.includes("triplex_rent") && R_OPTIONS.includes("duplex_sale") && R_OPTIONS.includes("townhouse_sale"));
});

// ---------------------------------------------------------------- fix 6: builder-type mix by place and size
const mi: MixInputs = { ownerOccupied2_4Share: 0.3, qualifyingShare: 0.4, contractorBuiltShare: 0.34, transferRatio: 0.75, ownerBuiltShare: 0.09, nonemployerRatio: 1.2, patientShare: 0.25, lihtcShare: 0 };
test("fix 6a: the mix sums to 1 for each size class", () => {
  for (const s of ["2", "3-4", "5+"] as const) assert.ok(Math.abs(Object.values(mixFor(s, mi)).reduce((a, b) => a + b) - 1) < 1e-12);
  const big = mixFor("2", { ...mi, ownerOccupied2_4Share: 1, qualifyingShare: 1, contractorBuiltShare: 1, transferRatio: 1 });
  assert.ok(Math.abs(Object.values(big).reduce((a, b) => a + b) - 1) < 1e-12 && big.professional_developer === 0);
});
test("fix 6b: owner-occupant share is 0 for 5+", () => assert.equal(mixFor("5+", mi).owner_occupant, 0));
test("fix 6c: nonprofit share is 0 where no LIHTC record exists (never imputed)", () => {
  assert.equal(mixFor("2", mi).nonprofit, 0);
  assert.ok(mixFor("2", { ...mi, lihtcShare: 0.02 }).nonprofit > 0);
});
test("fix 6d: no double gate: the owner channel's raw and gated counts agree", () => {
  const x = ownerChannelSmooth(10000, 0.3, 0.004662);
  assert.equal(x.raw, x.gated);
  assert.equal(shrinkShare(0.5, 200, 0.3, 200), 0.4);
  assert.equal(shrinkShare(null, 0, 0.3, 200), 0.3);
  assert.deepEqual(realisticTypes(mixFor("2", mi), 0.05).includes("professional_developer"), true);
});

// ---------------------------------------------------------------- R3: builder types and the two lines
test("R3: each type's own terms (self-performing cost, patient growth and horizon, nonprofit equity, owner hurdle)", () => {
  const dev = evaluate("duplex_rent", vacantRoom, "professional_developer", c, d, ctx);
  const sp = evaluate("duplex_rent", vacantRoom, "self_performing", c, d, ctx);
  assert.ok(Math.abs(sp.lines.hard_cost! - dev.lines.hard_cost! * (1 - c.gcShare)) < 1e-6);
  const pat = evaluate("duplex_rent", vacantRoom, "patient_holder", c, d, ctx);
  assert.ok(pat.flows.length > dev.flows.length && pat.H < dev.H, "longer hold and a lower yield premium, no growth (D-311)");
  const np = evaluate("duplex_rent", vacantRoom, "nonprofit", { ...c, medianRent: 2500 }, d, ctx);
  assert.ok(np.lines.lihtc_equity! > 0);
  assert.equal(evaluate("duplex_rent", vacantRoom, "owner_occupant", c, d, ctx).H, d.treasury + d.pOwnerOccupant);
  for (const t of BUILDER_TYPES) assert.ok(TYPE_OPTIONS[t].length > 0);
});

test("R3: the financing line: 4 units residential with no commercial gate; 5+ commercial with the 80% / 1.25 gate", () => {
  assert.equal(financingLineOf("fourplex_rent"), "residential");
  const r = evaluate("u5_19_rent", vacantRoom, "professional_developer", c, d, ctx);
  assert.ok(r.lines.commercial_debt_service! > 0);
  assert.equal(evaluate("fourplex_rent", vacantRoom, "professional_developer", c, d, ctx).lines.commercial_debt_service, undefined);
  assert.equal(UNITS.u5_19_rent > 4, true);
});

// ---------------------------------------------------------------- D-311: yield basis, aging, labelled share
test("D-311 basis: no type counts rent growth on its yield-basis hurdle (rb_rent_growth fixed at 0)", async () => {
  const { parse } = await import("yaml");
  const p = (parse(readFileSync("turbo/assumptions/rebuild_r2r3.yaml", "utf8")) as { parameters: { id: string; value: number; distribution: { type: string } }[] }).parameters.find((x) => x.id === "rb_rent_growth")!;
  assert.equal(p.value, 0);
  assert.equal(p.distribution.type, "fixed");
  const flat = { ...c, ageGradient: 0 };
  for (const t of BUILDER_TYPES) for (const o of TYPE_OPTIONS[t]) {
    if (!o.endsWith("_rent")) continue;
    const r = evaluate(o, vacantRoom, t, flat, d, ctx);
    if (!r.feasible) continue;
    const start = schedule(d.approvalMonths, o === "u5_19_rent" ? d.months.u5_19 : d.months.u2_4, 0);
    const first = r.flows[start.approval + start.construction + 1]!, later = r.flows[r.flows.length - 2]!;
    assert.ok(Math.abs(first - later) < 1e-6, `${t} ${o}: NOI grows on a yield-basis hurdle`);
  }
});

test("D-311 aging: the new-unit premium ages along the gradient down to the product's all-stock rent, never below", () => {
  const r = evaluate("duplex_rent", vacantRoom, "professional_developer", c, d, ctx);
  const start = schedule(d.approvalMonths, d.months.u2_4, 0), s0 = start.approval + start.construction;
  const m1 = r.flows[s0 + 1]!, m60 = r.flows[s0 + 61]!;
  assert.ok(m60 < m1, "rent falls with age");
  const rent0 = c.medianRent * c.rentPremium.u2, floor = c.medianRent * c.rentFloor.u2;
  assert.ok(Math.abs(r.lines.rent_per_unit_month_at_10_years! - Math.max(floor, rent0 * Math.exp(c.ageGradient * 10))) < 1e-9);
  const old = evaluate("duplex_rent", vacantRoom, "patient_holder", { ...c, ageGradient: -0.5 }, d, ctx);
  const tail = old.flows[old.flows.length - 2]!;
  const taxExcess = (c.ptaxRate - d.ptaxReference) * (old.lines.total_capital! - old.lines.demolition!);
  assert.ok(Math.abs(tail - (2 * floor * 12 * (1 - d.opexShare) - taxExcess) / 12) < 1e-6, "floored at the all-stock rent");
  const none = evaluate("duplex_rent", vacantRoom, "professional_developer", { ...c, ageGradient: 0.05 }, d, ctx);
  assert.ok(Math.abs(none.flows[s0 + 1]! - none.flows[s0 + 61]!) < 1e-6, "a rising gradient is not used");
});

test("D-311 share: the patient-holder share is labelled judgment with its range, after the sourced search", () => {
  const x = JSON.parse(readFileSync("validation/builder_econ/r2_inputs.json", "utf8"));
  for (const k of ["pa_2025", "mpls_2018", "austin_2022"]) {
    const c0 = x.cases[k];
    assert.match(c0.rhfs.label, /^judgment/);
    assert.ok(c0.rhfs.range.min > 0 && c0.rhfs.range.min < c0.rhfs.range.mode && c0.rhfs.range.mode === c0.rhfs.range.max && c0.rhfs.range.max === c0.rhfs.share);
    assert.ok(c0.patient_share_search.searched.length >= 3 && /\(ii\)/.test(c0.patient_share_search.result));
    assert.match(c0.us_city_average_cpi_rent_growth.series, /U\.S\. city average/);
    assert.ok(c0.rent_age_gradient <= 0);
  }
});

// ---------------------------------------------------------------- isolation: production and freeze-3 never read the rebuild
test("the next-version module is read by no production, freeze or T1-T4 file", () => {
  const files: string[] = [];
  const walk = (dir: string) => { for (const f of readdirSync(dir)) { const p = join(dir, f); if (statSync(p).isDirectory()) { if (f !== "rebuild" && f !== "node_modules") walk(p); } else if (p.endsWith(".ts")) files.push(p); } };
  for (const d0 of ["model", "cli", "app/lib", "turbo/src"]) walk(d0);
  for (const f of files) assert.ok(!/rebuild\//.test(readFileSync(f, "utf8")), `${f} imports the rebuild module`);
});
