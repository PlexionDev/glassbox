/** Statewide minimum-lot-size caps (E-079): closed form, coverage, directions, non-negativity, statute terms. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LOT_SIZE_CAP_VARIANTS, ramp, runLotSizeCap, splitPencilFactor, splitShareId, splitValueYield, type CountyContext, type Draws, type LotSizeCapVariant } from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    lsc_split_rate_per_1000_houston: [0.5, 3, 8, 15], lsc_share_penciling_split: [0.02, 0.08, 0.12, 0.2], lsc_houston_homes_per_split_lot: 2.6,
    lsc_homes_per_split_lot: 2.6 /* same rounding as Houston's: M2 factor 1 */, lsc_binding_share: [0.25, 0.5, 0.6, 0.75], lsc_ramp_years: [2, 3, 4, 6],
    lsc_substitution_share: 0.15, lsc_hard_cost_per_home: 240000, lsc_rent_to_median_ratio: 1.6, lsc_land_to_median_value: 1, lsc_fees_per_home: 8000,
    lsc_share_ge_6000_rural: 0.89, lsc_share_ge_6000_suburban: 0.86, lsc_share_ge_6000_urban: 0.69, lsc_share_ge_10000_rural: 0.72, lsc_share_ge_10000_suburban: 0.65,
    lsc_share_ge_10000_urban: 0.41, lsc_share_ge_20000_rural: 0.53, lsc_share_ge_20000_suburban: 0.43, lsc_share_ge_20000_urban: 0.23,
    lsc_sewered_share_urban: 0.95, lsc_sewered_share_suburban: 0.7, lsc_sewered_share_rural: 0.2, lsc_me_growth_area_share: 0.65,
    lsc_id_city_share_urban: 0.95, lsc_id_city_share_suburban: 0.55, lsc_id_city_share_rural: 0.1,
    lsc_greenfield_share_of_1unit: 0.5, lsc_new_lot_sqft_now: [6000, 9000, 12000, 15000], lsc_lot_shrink_take: 0.35, lsc_ks_share_under_2500: 0.55,
    soft_cost_share: 0.2, opex_vacancy_share: 0.32, risk_premium_small_builder: 0.035, construction_rate_spread: 0.03, yield_dispersion: [0.35, 0.57, 1, 2],
    parking_cost_per_space: 5000, land_share_of_cost: 0.2, share_penciling_now: 0.45, ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const county = (extra: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "48001", name: "Test", sfDetached: 100000, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.2, densityClass: "suburban", absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const years = [2027, 2028, 2029, 2030, 2031];
const baseline = (n: number, perYear = 1000) => Array.from({ length: n }, () => years.map(() => fill(perYear)));
const run = (variant: LotSizeCapVariant, c: CountyContext[], p = params(), placeShare?: Map<string, number>) =>
  runLotSizeCap({ counties: c, baselineCountyYear: baseline(c.length), variant, years, draws: D, params: p, treasury10y: 0.043, placeShare });

test("split channel closed form (KS): each county its own reference, same homes per lot as Houston ⇒ the rate passes through", () => {
  const p = params();
  const c = county();
  const r = run("ks_sb418", [c], p);
  for (let d = 0; d < D; d++) {
    const u = 3; // 2.6 rounds to 3
    const share = 0.7 * 0.86 * p.get("lsc_binding_share")![d]!;
    let remaining = 100000 * share;
    for (let h = 0; h < years.length; h++) {
      const projects = remaining * c.absorptionDraws![d]! * (p.get("lsc_split_rate_per_1000_houston")![d]! / 1000 / u) * ramp(h + 1, p.get("lsc_ramp_years")![d]!);
      remaining -= projects;
      const want = projects * (u - 1) * (1 - 0.15);
      const got = r.split.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * want, `draw ${d} year ${h}: ${got} vs ${want}`);
    }
    assert.ok(Math.abs(r.m2FactorDraws[0]![d]! - 1) < 1e-12);
  }
});

test("no coverage ⇒ no homes: TX with no covered city, KS with no sewer, Idaho in a county with no city over 10,000", () => {
  assert.equal(run("tx_sb15", [county()]).state.total.p90, 0);
  assert.equal(run("tx_sb15", [county()], params(), new Map([["00002", 1]])).state.total.p90, 0);
  assert.ok(run("tx_sb15", [county()], params(), new Map([["48001", 0.3]])).state.total.p50 > 0);
  assert.equal(run("ks_sb418", [county()], params({ lsc_sewered_share_suburban: 0 })).state.total.p90, 0);
  assert.equal(run("id_s1352", [county({ densityClass: "rural" })], params({ lsc_id_city_share_rural: 0 })).state.total.p90, 0);
});

test("outputs never negative, for every variant and county type", () => {
  const cs = [county(), county({ geoid: "00002", densityClass: "urban", medianValue: 0 }), county({ geoid: "00003", densityClass: "rural", medianGrossRent: 500 })];
  for (const v of Object.keys(LOT_SIZE_CAP_VARIANTS) as LotSizeCapVariant[]) {
    const r = run(v, cs, params(), new Map([["48001", 0.5]]));
    for (const cy of r.countyYearDraws!) for (const yd of cy) for (const x of yd) assert.ok(x >= 0 && Number.isFinite(x));
  }
});

test("M2: more homes per split lot than Houston's raises the split factor and the homes; fewer lowers them", () => {
  const same = run("ks_sb418", [county()]);
  const more = run("ks_sb418", [county()], params({ lsc_homes_per_split_lot: 3.4, lsc_houston_homes_per_split_lot: 2.2 }));
  const fewer = run("ks_sb418", [county()], params({ lsc_homes_per_split_lot: 2.2, lsc_houston_homes_per_split_lot: 3.4 }));
  for (let d = 0; d < D; d++) {
    assert.ok(more.m2FactorDraws[0]![d]! > 1 && fewer.m2FactorDraws[0]![d]! < 1);
    assert.ok(more.split.stateTotalDraws[d]! > same.split.stateTotalDraws[d]!);
  }
});

test("new subdivisions: a smaller cap never lowers homes; a cap at or above today's new lot adds none", () => {
  const t = LOT_SIZE_CAP_VARIANTS.ks_sb418;
  const at = (cap: number) => runLotSizeCap({ counties: [county()], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, split: [], subdivision: [{ capSqft: cap, coverage: "sewered" }] },
    years, draws: D, params: params(), treasury10y: 0.043 }).subdivision.stateTotalDraws;
  const caps = [1500, 3000, 5000, 9000, 20000];
  for (let i = 1; i < caps.length; i++) for (let d = 0; d < D; d++) assert.ok(at(caps[i - 1]!)[d]! >= at(caps[i]!)[d]! - 1e-12);
  assert.equal(Math.max(...at(20000)), 0);
});

test("the Kansas size condition only lowers the subdivision channel", () => {
  const t = LOT_SIZE_CAP_VARIANTS.ks_sb418;
  const r = (small: boolean) => runLotSizeCap({ counties: [county()], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, smallHomesOnly: small }, years, draws: D, params: params(), treasury10y: 0.043 });
  for (let d = 0; d < D; d++) {
    assert.ok(r(true).subdivision.stateTotalDraws[d]! <= r(false).subdivision.stateTotalDraws[d]!);
    assert.equal(r(true).split.stateTotalDraws[d], r(false).split.stateTotalDraws[d]);
  }
});

test("variants encode the statute register's verified or corrected facts only (UT HB 184 not encoded)", () => {
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; overall_verdict: string }[] };
  const verdict = new Map(reg.statutes.map((s) => [s.id, s.overall_verdict]));
  for (const v of Object.values(LOT_SIZE_CAP_VARIANTS)) for (const id of v.register) assert.ok(["verified", "corrected"].includes(verdict.get(id)!), id);
  assert.ok(!Object.values(LOT_SIZE_CAP_VARIANTS).some((v) => v.register.includes("UT-HB184-2026")));
  const me = LOT_SIZE_CAP_VARIANTS.me_ld1829;
  assert.deepEqual(me.split.map((t) => [t.capSqft, t.coverage]), [[5000, "sewered_growth"], [10000, "sewered_outside_growth"]]); // P.L. 2026 c. 733
  assert.ok(LOT_SIZE_CAP_VARIANTS.ks_sb418.smallHomesOnly);
  assert.equal(LOT_SIZE_CAP_VARIANTS.tx_sb15.split.length, 0); // new unplatted tracts of 5+ acres only
  assert.equal(LOT_SIZE_CAP_VARIANTS.id_s1352.split.length, 0); // starter-home subdivisions of 4+ acres only
  assert.equal(splitShareId(3000, "urban"), "lsc_share_ge_6000_urban");
});

test("split closed form with more homes per lot than Houston (uV = 3, uH = 2): projects per lot = rateH ÷ uH × M2 factor", () => {
  const p = params({ lsc_homes_per_split_lot: 3, lsc_houston_homes_per_split_lot: 2 });
  const c = county();
  const r = run("ks_sb418", [c], p);
  for (let d = 0; d < D; d++) {
    const m2 = r.m2FactorDraws[0]![d]!;
    assert.ok(m2 > 1);
    let remaining = 100000 * 0.7 * 0.86 * p.get("lsc_binding_share")![d]!;
    for (let h = 0; h < years.length; h++) {
      const projects = remaining * c.absorptionDraws![d]! * (p.get("lsc_split_rate_per_1000_houston")![d]! / 1000 / 2) * m2 * ramp(h + 1, p.get("lsc_ramp_years")![d]!);
      remaining -= projects;
      const want = projects * (3 - 1) * (1 - 0.15);
      const got = r.split.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * want, `draw ${d} year ${h}: ${got} vs ${want}`);
    }
  }
});

test("each county is its own reference: hazards and a different cost scaler change nothing", () => {
  const z = new Float64Array(D);
  const hazard = { costMultiplier: { adu: z, middle: fill(1.3), midrise: z, own: fill(1.2) }, insurancePerHome: { adu: z, middle: fill(900), midrise: z } };
  const p = params({ lsc_homes_per_split_lot: 3, lsc_houston_homes_per_split_lot: 2 });
  const a = run("me_ld1829", [county()], p), b = run("me_ld1829", [county({ hazard, costScaler: 1.4 })], p);
  for (let d = 0; d < D; d++) assert.equal(a.stateTotalDraws[d], b.stateTotalDraws[d]);
});

test("new-subdivision closed form: baseline 1-unit × share × coverage × (pencil after ÷ before − 1) × ramp × absorption", async () => {
  const { pencilAfterCostRatio } = await import("../../model/index.ts");
  const p = params();
  const c = county();
  const t = LOT_SIZE_CAP_VARIANTS.ks_sb418;
  const r = runLotSizeCap({ counties: [c], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, split: [], smallHomesOnly: false }, years, draws: D, params: p, treasury10y: 0.043 });
  for (let d = 0; d < D; d++) {
    const saving = 0.2 * 0.35 * Math.max(0, 1 - 3000 / p.get("lsc_new_lot_sqft_now")![d]!);
    const uplift = pencilAfterCostRatio(0.45, 1 / (1 - saving), p.get("yield_dispersion")![d]!) / 0.45 - 1;
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * 0.8 * 0.5 * 0.7 * uplift * ramp(h + 1, p.get("lsc_ramp_years")![d]!) * c.absorptionDraws![d]!;
      const got = r.subdivision.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * want, `draw ${d} year ${h}: ${got} vs ${want}`);
    }
  }
});

// ---------------------------------------------------------------- E-096: value-based split pencil test
const vgParams = (over: Record<string, number | number[]> = {}) => params({ vg_bps_share_of_structure_price: 0.88, lsc_demolition_per_split: 15000, lsc_subdivision_cost_per_split: 10000,
  lsc_split_factor_cap: 1000, lsc_soc_avg_sqft_northeast: 2700, lsc_soc_avg_sqft_midwest: 2340, lsc_soc_avg_sqft_south: 2480, lsc_soc_avg_sqft_west: 2420, lsc_split_home_sqft: 2480, lsc_bps_share_northeast: 0.63, ...over });
const CA_VAL = 300000; // valuation per home at costScaler 1
const runRef = (c: CountyContext[], ref: { medianValue: number; valuationPerHome: number }, p = vgParams()) =>
  runLotSizeCap({ counties: c, baselineCountyYear: baseline(c.length), variant: "ks_sb418", years, draws: D, params: p, treasury10y: 0.043,
    splitReference: { name: "ref", ...ref }, caValuationPerHome: CA_VAL });

test("E-096 splitValueYield closed form and splitPencilFactor = 1 at the reference", () => {
  const y = splitValueYield(200000, 250000, 3, 1, 8000, 15000, 10000);
  assert.ok(Math.abs(y - (3 * 200000) / (200000 + 15000 + 10000 + 3 * 258000)) < 1e-12);
  assert.equal(splitPencilFactor(y, y, 0.08, 0.57), 1);
  assert.equal(splitValueYield(0, 250000, 3, 1, 8000, 15000, 10000), 0);
});

test("E-096: a county identical to the reference (values, cost, homes per lot) gives the no-reference result exactly", () => {
  const c = county();
  const ref = { medianValue: c.medianValue, valuationPerHome: c.costScaler * CA_VAL };
  const a = runRef([c], ref), b = run("ks_sb418", [c], vgParams());
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(a.splitPencilFactorDraws![0]![d]! - 1) < 1e-12);
    assert.ok(Math.abs(a.split.stateTotalDraws[d]! - b.split.stateTotalDraws[d]!) <= 1e-9 * b.split.stateTotalDraws[d]!);
  }
});

test("E-096: higher home values (same costs) raise the split pencil factor and the splits; lower values lower them", () => {
  const ref = { medianValue: 230000, valuationPerHome: CA_VAL };
  const lo = runRef([county({ medianValue: 150000 })], ref), mid = runRef([county()], ref), hi = runRef([county({ medianValue: 400000 })], ref);
  for (let d = 0; d < D; d++) {
    assert.ok(lo.splitPencilFactorDraws![0]![d]! < 1 && hi.splitPencilFactorDraws![0]![d]! > 1);
    assert.ok(lo.split.stateTotalDraws[d]! < mid.split.stateTotalDraws[d]! && mid.split.stateTotalDraws[d]! < hi.split.stateTotalDraws[d]!);
  }
});

test("E-096: higher build cost in the county (costScaler) lowers the splits; never negative", () => {
  const ref = { medianValue: 230000, valuationPerHome: CA_VAL };
  const cheap = runRef([county({ costScaler: 0.8 })], ref), dear = runRef([county({ costScaler: 1.3 })], ref);
  for (let d = 0; d < D; d++) assert.ok(dear.split.stateTotalDraws[d]! < cheap.split.stateTotalDraws[d]! && dear.split.stateTotalDraws[d]! >= 0);
});

test("E-098: the split pencil factor never exceeds its cap, and a lower Northeast BPS share raises the build cost", () => {
  const ref = { medianValue: 230000, valuationPerHome: CA_VAL };
  const rich = runRef([county({ medianValue: 2000000 })], ref, vgParams({ lsc_split_factor_cap: 2.6 }));
  for (let d = 0; d < D; d++) assert.ok(rich.splitPencilFactorDraws![0]![d]! <= 2.6 + 1e-12);
  const south = runRef([county()], ref), ne = runRef([county({ geoid: "42001" })], ref, vgParams({ lsc_soc_avg_sqft_northeast: 2480 }));
  for (let d = 0; d < D; d++) assert.ok(ne.split.stateTotalDraws[d]! < south.split.stateTotalDraws[d]!);
});
