/** Manufactured and modular housing (E-087): closed forms, zero reach, directions, delayed start, register verdicts. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isWithdrawn, WITHDRAWN_VARIANTS } from "../../cli/withdrawn-variants.ts";
import { parse } from "yaml";
import {
  MANUFACTURED_VARIANTS, delayedRamp, pencilAfterCostRatio, pencilUplift, runManufactured, validateAssumptions,
  type AssumptionFile, type CountyContext, type Draws, type ManufacturedVariant,
} from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    mh_cost_ratio_per_sqft: [0.476, 0.5, 0.51, 0.524], mh_site_cost_share: [0.1, 0.2, 0.25, 0.35], mh_design_standard_share: [0, 0.03, 0.05, 0.1],
    mh_value_discount: [0.05, 0.15, 0.2, 0.3], mh_barred_share_rural: 0.2, mh_barred_share_suburban: 0.5, mh_barred_share_urban: 0.5, mh_historic_share: 0.03,
    mh_take_share_rural: 0.5, mh_take_share_suburban: 0.25, mh_take_share_urban: 0.1, mh_ramp_years: [2, 3, 3, 5],
    mh_chassis_saving_usd: [0, 5000, 7000, 10000], mh_chassis_delay_years: [1, 2, 2.5, 4], mh_home_price_usd: 124300,
    mh_chassis_adoption_share: [0.05, 0.2, 0.4, 0.6], mh_buyer_response_factor: [0.25, 0.6, 0.8, 1],
    mod_share_1unit_northeast: 0.04, mod_share_1unit_other: 0.01, mod_code_saving_share: [0, 0.02, 0.03, 0.05],
    share_penciling_now: 0.45, yield_dispersion: [0.29, 0.57, 1, 2], ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const county = (extra: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "42001", name: "Test", sfDetached: 100000, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.2, densityClass: "suburban", absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const cost = () => ({ costFloor: fill(400000), structure: fill(280000), valueCeiling: fill(380000) });
const years = [2027, 2028, 2029, 2030, 2031];
const baseline = (n: number, perYear = 1000) => Array.from({ length: n }, () => years.map(() => fill(perYear)));
const run = (variant: ManufacturedVariant, c: CountyContext[] = [county()], p = params(), shares = c.map(() => 1 / c.length), stateFips = "42") =>
  runManufactured({ counties: c, baselineCountyYear: baseline(c.length), cost: c.map(cost), variant, stateFips, stateShipmentsPerYear: 1800, mobileHomeShare: shares, years, draws: D, params: p });

test("delayed ramp: zero before the start, linear, then full", () => {
  assert.equal(delayedRamp(-1.5, 3), 0);
  assert.equal(delayedRamp(0, 3), 0);
  assert.equal(delayedRamp(1.5, 3), 0.5);
  assert.equal(delayedRamp(7, 3), 1);
  assert.equal(pencilUplift(0.45, 1, 0.5), 0);
  assert.equal(pencilUplift(0.45, 0.9, 0.5), 0);
  assert.ok(pencilUplift(0.45, 1.1, 0.5) > 0);
});

test("parity closed form (VA): baseline × 1-unit share × barred × (1 − historic) × take-up × uplift × ramp × absorption", () => {
  const p = params(), c = county();
  const r = run("va_hb655", [c], p);
  const g = (id: string, d: number) => p.get(id)![d]!;
  for (let d = 0; d < D; d++) {
    const k = g("mh_cost_ratio_per_sqft", d) + g("mh_site_cost_share", d);
    const Fm = 400000 - 280000 * (1 - k), R = ((1 - g("mh_value_discount", d)) * 400000) / Fm;
    const up = R > 1 ? pencilAfterCostRatio(0.45, R, g("yield_dispersion", d)) / 0.45 - 1 : 0;
    assert.ok(Math.abs(r.gapWithManufactured[0]![d]! - (Fm - 380000 * (1 - g("mh_value_discount", d)))) < 1e-6);
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * 0.8 * 0.5 * 0.97 * 0.25 * up * Math.min(1, (h + 1) / g("mh_ramp_years", d)) * c.absorptionDraws![d]!;
      assert.ok(Math.abs(r.countyYearDraws![0]![h]![d]! - want) < 1e-9, `d${d} h${h}: ${r.countyYearDraws![0]![h]![d]} vs ${want}`);
    }
  }
  assert.ok(r.state.total.p50 > 0);
});

test("zero reach gives zero homes in every channel; outputs never negative", () => {
  const zeroBarred = params({ mh_barred_share_rural: 0, mh_barred_share_suburban: 0, mh_barred_share_urban: 0 });
  for (const v of ["va_hb655", "id_h800"] as const) assert.ok(run(v, [county()], zeroBarred).stateTotalDraws.every((x) => x === 0));
  assert.ok(run("va_hb655", [county()], params({ mh_take_share_suburban: 0 })).stateTotalDraws.every((x) => x === 0));
  assert.ok(run("road301", [county()], params({ mh_chassis_saving_usd: 0 })).stateTotalDraws.every((x) => x === 0));
  assert.ok(run("ut_sb168", [county()], params({ mod_code_saving_share: 0 })).stateTotalDraws.every((x) => x === 0));
  // A manufactured home that costs as much as a site-built one adds nothing.
  assert.ok(run("va_hb655", [county()], params({ mh_cost_ratio_per_sqft: 0.9, mh_site_cost_share: 0.1 })).stateTotalDraws.every((x) => x === 0));
  for (const v of Object.keys(MANUFACTURED_VARIANTS) as ManufacturedVariant[]) {
    assert.ok(run(v).countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0))), v);
  }
});

test("directions: a larger value discount never raises homes; Idaho's placement standards never beat Virginia's terms", () => {
  const p = params(), q = params({ mh_value_discount: [0.15, 0.25, 0.3, 0.4] });
  const a = run("va_hb655", [county()], p), b = run("va_hb655", [county()], q);
  for (let d = 0; d < D; d++) assert.ok(b.stateTotalDraws[d]! <= a.stateTotalDraws[d]! + 1e-12);
  const id = run("id_h800", [county()], p);
  for (let d = 0; d < D; d++) assert.ok(id.stateTotalDraws[d]! <= a.stateTotalDraws[d]! + 1e-12);
  // Density class enters through barred share × take-up only (rural 0.2 × 0.5 = 0.1, suburban 0.5 × 0.25 = 0.125).
  const rural = run("va_hb655", [county({ densityClass: "rural" })], p);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(rural.stateTotalDraws[d]! - a.stateTotalDraws[d]! * (0.1 / 0.125)) < 1e-9);
});

test("chassis (federal Sec. 301): shipments × county share × adoption × buyer factor × uplift, nothing before HUD's standards", () => {
  const p = params(), c = [county({ geoid: "42001" }), county({ geoid: "42003", densityClass: "rural" })];
  const r = run("road301", c, p, [0.25, 0.75]);
  const g = (id: string, d: number) => p.get(id)![d]!;
  for (let d = 0; d < D; d++) {
    const s = g("mh_chassis_saving_usd", d), up = s > 0 ? pencilAfterCostRatio(0.45, 124300 / (124300 - s), g("yield_dispersion", d)) / 0.45 - 1 : 0;
    for (let h = 0; h < years.length; h++) {
      const t = h + 1 - g("mh_chassis_delay_years", d);
      const ramp = t <= 0 ? 0 : Math.min(1, t / g("mh_ramp_years", d));
      for (let i = 0; i < 2; i++) {
        const want = 1800 * [0.25, 0.75][i]! * g("mh_chassis_adoption_share", d) * g("mh_buyer_response_factor", d) * up * ramp * c[i]!.absorptionDraws![d]!;
        assert.ok(Math.abs(r.countyYearDraws![i]![h]![d]! - want) < 1e-9);
      }
      if (t <= 0) assert.equal(r.stateYearDraws![h]![d], 0);
    }
  }
});

test("modular (UT SB 168): region share; zoning untouched (no barred-share input)", () => {
  const p = params();
  const ne = run("ut_sb168", [county()], p, [1], "42"), other = run("ut_sb168", [county()], p, [1], "16");
  for (let d = 0; d < D; d++) assert.ok(Math.abs(ne.stateTotalDraws[d]! - 4 * other.stateTotalDraws[d]!) < 1e-9);
  const zeroBarred = params({ mh_barred_share_rural: 0, mh_barred_share_suburban: 0, mh_barred_share_urban: 0 });
  assert.deepEqual(Array.from(run("ut_sb168", [county()], zeroBarred).stateTotalDraws), Array.from(ne.stateTotalDraws));
});

test("statute terms: register ids exist with verdict verified or corrected; parameter file validates", () => {
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; claims: { verdict: string }[] }[] };
  const verdicts = new Map(reg.statutes.map((x) => [x.id, new Set(x.claims.map((c) => c.verdict))]));
  for (const [k, t] of Object.entries(MANUFACTURED_VARIANTS)) {
    for (const id of t.register) {
      // D-444: a withdrawn variant's register entry is gone (its text came from a refused page) and the variant is not run
      if (isWithdrawn("manufactured", k)) { assert.ok(!verdicts.has(id) && WITHDRAWN_VARIANTS.manufactured!.register.includes(id), `${k}: ${id}`); continue; }
      const v = verdicts.get(id);
      assert.ok(v, `${k}: ${id} not in the register`);
      assert.ok([...v].every((x) => x === "verified" || x === "corrected"), `${k}: ${id} verdicts ${[...v]}`);
    }
  }
  assert.equal(MANUFACTURED_VARIANTS.road301.federalLaw, true);
  assert.equal(MANUFACTURED_VARIANTS.id_h800.designStandards, true);
  assert.equal(MANUFACTURED_VARIANTS.va_hb655.designStandards, false);
  const file = parse(readFileSync("assumptions/levers/manufactured_housing.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(file, "manufactured_housing.yaml"), []);
  for (const id of Object.keys(Object.fromEntries(params()))) {
    if (["share_penciling_now", "yield_dispersion"].includes(id)) continue;
    assert.ok(file.parameters.some((q) => q.id === id), `${id} missing from the parameter file`);
  }
  const ship = JSON.parse(readFileSync("validation/manufactured_shipments.json", "utf8")) as { states: Record<string, { mean_2021_2025: number }> };
  assert.ok(ship.states["42"]!.mean_2021_2025 > 1000 && ship.states["33"]!.mean_2021_2025 > 100);
});

test("parity ratio never exceeds the cost ratio F ÷ F_m; Idaho closed form adds its placement standards to k", () => {
  const p = params();
  const va = run("va_hb655", [county()], p), id = run("id_h800", [county()], p);
  const g = (k: string, d: number) => p.get(k)![d]!;
  for (let d = 0; d < D; d++) {
    assert.ok(va.ratio[0]!.p90 <= 400000 / va.costFloorManufactured[0]!.reduce((a, b) => Math.min(a, b), Infinity) + 1e-12);
    const k = g("mh_cost_ratio_per_sqft", d) + g("mh_site_cost_share", d) + g("mh_design_standard_share", d);
    const Fm = 400000 - 280000 * (1 - k);
    assert.ok(Math.abs(id.costFloorManufactured[0]![d]! - Fm) < 1e-6);
    assert.ok((1 - g("mh_value_discount", d)) * 400000 / Fm <= 400000 / Fm);
  }
});

test("modular closed form: baseline × 1-unit share × modular share × uplift(saving × S/F) × ramp × absorption × reach", () => {
  const p = params(), c = county({ reformReach: { lots: 0.5, units: 0.7 } });
  const r = run("ut_sb168", [c], p, [1], "42");
  const g = (k: string, d: number) => p.get(k)![d]!;
  for (let d = 0; d < D; d++) {
    const save = g("mod_code_saving_share", d) * (280000 / 400000);
    const up = save > 0 ? pencilAfterCostRatio(0.45, 1 / (1 - save), g("yield_dispersion", d)) / 0.45 - 1 : 0;
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * 0.8 * 0.04 * 0.7 * up * Math.min(1, (h + 1) / g("mh_ramp_years", d)) * c.absorptionDraws![d]!;
      assert.ok(Math.abs(r.countyYearDraws![0]![h]![d]! - want) < 1e-9);
    }
  }
  // Parity scales its permit base by reach.units too (as the fee and clock levers).
  const full = run("va_hb655", [county()], p), part = run("va_hb655", [c], p);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(part.stateTotalDraws[d]! - 0.7 * full.stateTotalDraws[d]!) < 1e-9);
});

test("chassis delay counts calendar years from 2027, not the position in the year list", () => {
  const p = params({ mh_chassis_delay_years: 2, mh_ramp_years: 1, mh_chassis_saving_usd: 5000 });
  const late = runManufactured({ counties: [county()], baselineCountyYear: [[2029, 2030].map(() => fill(1000))], cost: [cost()], variant: "road301", stateFips: "42",
    stateShipmentsPerYear: 1800, mobileHomeShare: [1], years: [2029, 2030], draws: D, params: p });
  // 2029 is the third year after the start of 2027: past a 2-year delay, so homes already arrive in the first listed year.
  assert.ok(late.stateYearDraws![0]!.every((x) => x > 0));
  const early = run("road301", [county()], p, [1]);
  assert.ok(early.stateYearDraws![0]!.every((x) => x === 0) && early.stateYearDraws![1]!.every((x) => x === 0));
});

test("chassis adoption and buyer factor (E-089): none adopting gives no homes; factors below 1 never raise homes; linear in each", () => {
  const c = [county()];
  assert.ok(run("road301", c, params({ mh_chassis_adoption_share: 0 }), [1]).stateTotalDraws.every((x) => x === 0));
  assert.ok(run("road301", c, params({ mh_buyer_response_factor: 0 }), [1]).stateTotalDraws.every((x) => x === 0));
  const full = run("road301", c, params({ mh_chassis_adoption_share: 1, mh_buyer_response_factor: 1 }), [1]);
  const half = run("road301", c, params({ mh_chassis_adoption_share: 0.5, mh_buyer_response_factor: 1 }), [1]);
  const base = run("road301", c, params(), [1]);
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(half.stateTotalDraws[d]! - 0.5 * full.stateTotalDraws[d]!) < 1e-9);
    assert.ok(base.stateTotalDraws[d]! <= full.stateTotalDraws[d]! + 1e-9);
  }
  // Out-of-range draws are clamped to [0, 1].
  const over = run("road301", c, params({ mh_chassis_adoption_share: 1.5, mh_buyer_response_factor: 2 }), [1]);
  assert.deepEqual(Array.from(over.stateTotalDraws), Array.from(full.stateTotalDraws));
});

test("chassis base (E-090): per-draw placements replace shipments; equal base gives equal homes; linear; length checked", () => {
  const c = [county()];
  const go = (b?: number[]) => runManufactured({ counties: c, baselineCountyYear: baseline(1), cost: [cost()], variant: "road301", stateFips: "42",
    stateShipmentsPerYear: 1800, ...(b ? { chassisBasePerYear: Float64Array.from(b) } : {}), mobileHomeShare: [1], years, draws: D, params: params() });
  const ship = go(), same = go([1800, 1800, 1800, 1800]), placed = go([1800 * 0.77, 1800 * 0.9, 1800, 1800 * 0.6]), none = go([0, 0, 0, 0]);
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(same.stateTotalDraws[d]! - ship.stateTotalDraws[d]!) < 1e-9);
    assert.ok(Math.abs(placed.stateTotalDraws[d]! - ship.stateTotalDraws[d]! * [0.77, 0.9, 1, 0.6][d]!) < 1e-6);
    assert.equal(none.stateTotalDraws[d], 0);
  }
  assert.throws(() => go([1800]), /one chassis base per draw/);
});
