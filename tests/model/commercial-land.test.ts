/** Housing by right on commercial land (E-078): closed form, zero base, directions, non-negativity. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { approvalCarry, cumulativeRamp, ramp, runCommercialByRight, type CommercialVariant, type CountyContext, type Draws } from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    cbr_fl_units_started: 9400, cbr_fl_years_observed: 2.75, cbr_fl_commercial_parcels: 339670, cbr_ramp_years: [2, 3, 4, 5],
    cbr_anchor_pencil_share: [0.35, 0.5, 0.6, 0.65], cbr_substitution_share: 0.25, cbr_setaside_rent_ratio: [0.8, 0.9, 0.95, 1],
    cbr_months_by_right: [1, 2, 3, 4], vg_approval_months_sf: [2, 5, 8, 3] /* draw 3: shorter than by right (floored) */, land_share_of_cost: 0.2, vg_predevelopment_share_of_direct: 0.1,
    construction_rate_spread: 0.03, opex_vacancy_share: 0.32, yield_dispersion: [0.35, 0.57, 1, 2], risk_premium_small_builder: 0.035, ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const county = (rent: number, costScaler = 1, extra: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "00001", name: "Test", sfDetached: 0, medianGrossRent: rent, costScaler, valuationPerUnit: 0, medianValue: 0,
  valuationMultiPerUnit: 0, shareMultiUnit: 0, absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const anchor = { name: "anchor", medianGrossRent: 1600, costScaler: 1 };
const years = [2027, 2028, 2029, 2030, 2031];
const run = (variant: CommercialVariant, c: CountyContext[], parcels: Float64Array[], p = params()) =>
  runCommercialByRight({ counties: c, parcels, variant, anchor, years, draws: D, params: p, treasury10y: 0.043 });

test("cumulative ramp: full years plus a pro-rata last year", () => {
  assert.equal(cumulativeRamp(2.75, 3), 1 / 3 + 2 / 3 + 0.75);
  assert.equal(cumulativeRamp(3, 1), 3);
});

test("approval carry: zero months cost nothing; more months cost more", () => {
  assert.equal(approvalCarry(0, 0.2, 0.1, 0.07), 0);
  assert.ok(approvalCarry(12, 0.2, 0.1, 0.07) > approvalCarry(2, 0.2, 0.1, 0.07));
});

test("closed form: county = anchor under Florida's own terms ⇒ parcels × rate × ramp × absorption × (1 − substitution)", () => {
  const p = params();
  const c = county(1600);
  const parcels = [fill(1000)];
  const r = run("fl", [c], parcels, p);
  for (let d = 0; d < D; d++) {
    const rate = 9400 / cumulativeRamp(2.75, p.get("cbr_ramp_years")![d]!) / 339670;
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * rate * ramp(h + 1, p.get("cbr_ramp_years")![d]!) * c.absorptionDraws![d]! * 0.75;
      const got = r.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * want, `draw ${d} year ${h}: ${got} vs ${want}`);
    }
  }
});

test("no commercial parcels ⇒ no homes; outputs never negative", () => {
  for (const v of ["tx", "fl", "sb6"] as const) {
    const r = run(v, [county(1600), county(400, 2)], [fill(0), fill(500)]);
    assert.equal(r.counties[0]!.total.p90, 0);
    for (const cy of r.countyYearDraws!) for (const yd of cy) for (const x of yd) assert.ok(x >= 0);
  }
});

test("a set-aside or discretionary approval never adds homes (tx ≥ fl, tx ≥ sb6, draw by draw)", () => {
  for (const rent of [600, 1000, 1600, 3000]) {
    const c = [county(rent, 0.9)], parcels = [fill(2000)];
    const tx = run("tx", c, parcels).stateTotalDraws, fl = run("fl", c, parcels).stateTotalDraws, sb6 = run("sb6", c, parcels).stateTotalDraws;
    for (let d = 0; d < D; d++) {
      assert.ok(tx[d]! >= fl[d]! - 1e-9, `rent ${rent} draw ${d}: tx < fl`);
      assert.ok(tx[d]! >= sb6[d]! - 1e-9, `rent ${rent} draw ${d}: tx < sb6`);
    }
  }
});

test("a higher county rent never lowers the increment; a higher cost never raises it", () => {
  const parcels = [fill(2000)];
  let prev = -1;
  for (const rent of [500, 800, 1100, 1400, 1700]) {
    const t = run("tx", [county(rent)], parcels).state.total.p50;
    assert.ok(t >= prev - 1e-9);
    prev = t;
  }
  assert.ok(run("tx", [county(1000, 1.3)], parcels).state.total.p50 <= run("tx", [county(1000, 1)], parcels).state.total.p50 + 1e-9);
});

test("anchor guards: a hazard multiplier ≤ 0 or a zero rent is refused", () => {
  const args = { counties: [county(1600)], parcels: [fill(100)], variant: "tx" as const, years, draws: D, params: params(), treasury10y: 0.043 };
  assert.throws(() => runCommercialByRight({ ...args, anchor: { ...anchor, hazardCostMultiplier: fill(0) } }), /hazard cost multiplier/);
  assert.throws(() => runCommercialByRight({ ...args, anchor: { ...anchor, medianGrossRent: 0 } }), /rent and cost scaler/);
});

test("market factor is capped at 1: a much stronger county gets exactly the borrowed rate (tx = fl when rent ratio is 1)", () => {
  const p = params({ cbr_setaside_rent_ratio: 1 });
  const strong = [county(6000, 0.5)], parcels = [fill(1000)];
  const tx = run("tx", strong, parcels, p), fl = run("fl", strong, parcels, p);
  for (let d = 0; d < D; d++) assert.equal(tx.stateTotalDraws[d], fl.stateTotalDraws[d]);
  assert.equal(tx.marketFactor[0]!.p10, 1);
});
