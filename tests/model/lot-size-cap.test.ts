/** Statewide minimum-lot-size caps (E-079): closed form, coverage, directions, non-negativity, statute terms. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isWithdrawn, WITHDRAWN_VARIANTS } from "../../cli/withdrawn-variants.ts";
import { LOT_SIZE_CAP_VARIANTS, ramp, runLotSizeCap, splitShareId, type CountyContext, type Draws, type LotSizeCapVariant } from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    lsc_split_rate_per_1000_houston: [0.5, 3, 8, 15], // the homes rate the tests expect; the code reads the E-099 pooled inputs below
    // E-099 pooled rate reproducing those homes rates at Houston's homes per split (2.6 rounds to 3): splits = rate / 3, sigma 0.
    lsc_pool_mu_lower: [0.5, 3, 8, 15].map((r) => Math.log(r / 3)), lsc_pool_sigma_lower: 0,
    lsc_split_rate_z: 0, lsc_us_median_value: 330000,
    lsc_share_penciling_split: [0.02, 0.08, 0.12, 0.2], lsc_houston_homes_per_split_lot: 2.6,
    lsc_homes_per_split_lot: 2.6 /* same rounding as Houston's: M2 factor 1 */, lsc_binding_share: [0.25, 0.5, 0.6, 0.75], lsc_ramp_years: [2, 3, 4, 6],
    lsc_substitution_share: 0.15, lsc_hard_cost_per_home: 240000, lsc_rent_to_median_ratio: 1.6, lsc_land_to_median_value: 1,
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
  geoid: "00001", name: "Test", sfDetached: 100000, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.2, densityClass: "suburban", absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const years = [2027, 2028, 2029, 2030, 2031];
const baseline = (n: number, perYear = 1000) => Array.from({ length: n }, () => years.map(() => fill(perYear)));
// E-102: the lever takes a per-county prior; the tests give every county the test map's lsc_pool_mu_lower / _sigma_lower.
const priorOf = (p: Draws, c: CountyContext[]) => new Map(c.map((x) => [x.geoid, { mu: p.get("lsc_pool_mu_lower")!, sigma: p.get("lsc_pool_sigma_lower")! }]));
const run = (variant: LotSizeCapVariant, c: CountyContext[], p = params(), placeShare?: Map<string, number>) =>
  runLotSizeCap({ counties: c, feesPerHome: c.map(() => fill(8000)), baselineCountyYear: baseline(c.length), variant, years, draws: D, params: p, treasury10y: 0.043, placeShare, splitPrior: priorOf(p, c) });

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
  assert.ok(run("tx_sb15", [county()], params(), new Map([["00001", 0.3]])).state.total.p50 > 0);
  assert.equal(run("ks_sb418", [county()], params({ lsc_sewered_share_suburban: 0 })).state.total.p90, 0);
  assert.equal(run("id_s1352", [county({ densityClass: "rural" })], params({ lsc_id_city_share_rural: 0 })).state.total.p90, 0);
});

test("outputs never negative, for every variant and county type", () => {
  const cs = [county(), county({ geoid: "00002", densityClass: "urban", medianValue: 0 }), county({ geoid: "00003", densityClass: "rural", medianGrossRent: 500 })];
  for (const v of Object.keys(LOT_SIZE_CAP_VARIANTS) as LotSizeCapVariant[]) {
    const r = run(v, cs, params(), new Map([["00001", 0.5]]));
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
  const at = (cap: number) => runLotSizeCap({ counties: [county()], feesPerHome: [fill(8000)], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, split: [], subdivision: [{ capSqft: cap, coverage: "sewered" }] },
    years, draws: D, params: params(), treasury10y: 0.043, splitPrior: priorOf(params(), [county()]) }).subdivision.stateTotalDraws;
  const caps = [1500, 3000, 5000, 9000, 20000];
  for (let i = 1; i < caps.length; i++) for (let d = 0; d < D; d++) assert.ok(at(caps[i - 1]!)[d]! >= at(caps[i]!)[d]! - 1e-12);
  assert.equal(Math.max(...at(20000)), 0);
});

test("the Kansas size condition only lowers the subdivision channel", () => {
  const t = LOT_SIZE_CAP_VARIANTS.ks_sb418;
  const r = (small: boolean) => runLotSizeCap({ counties: [county()], feesPerHome: [fill(8000)], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, smallHomesOnly: small }, years, draws: D, params: params(), treasury10y: 0.043, splitPrior: priorOf(params(), [county()]) });
  for (let d = 0; d < D; d++) {
    assert.ok(r(true).subdivision.stateTotalDraws[d]! <= r(false).subdivision.stateTotalDraws[d]!);
    assert.equal(r(true).split.stateTotalDraws[d], r(false).split.stateTotalDraws[d]);
  }
});

test("variants encode the statute register's verified or corrected facts only (UT HB 184 not encoded)", () => {
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; overall_verdict: string }[] };
  const verdict = new Map(reg.statutes.map((s) => [s.id, s.overall_verdict]));
  // D-444: a withdrawn variant's register entry is gone (its text came from a refused page) and the variant is not run
  for (const [k, v] of Object.entries(LOT_SIZE_CAP_VARIANTS)) for (const id of v.register) {
    if (isWithdrawn("lot-size-cap", k)) assert.ok(!verdict.has(id) && WITHDRAWN_VARIANTS["lot-size-cap"]!.register.includes(id), id);
    else assert.ok(["verified", "corrected"].includes(verdict.get(id)!), id);
  }
  assert.ok(!Object.values(LOT_SIZE_CAP_VARIANTS).some((v) => v.register.includes("UT-HB184-2026")));
  const me = LOT_SIZE_CAP_VARIANTS.me_ld1829;
  assert.deepEqual(me.split.map((t) => [t.capSqft, t.coverage]), [[5000, "sewered_growth"], [10000, "sewered_outside_growth"]]); // P.L. 2026 c. 733
  assert.ok(LOT_SIZE_CAP_VARIANTS.ks_sb418.smallHomesOnly);
  assert.equal(LOT_SIZE_CAP_VARIANTS.tx_sb15.split.length, 0); // new unplatted tracts of 5+ acres only
  assert.equal(LOT_SIZE_CAP_VARIANTS.id_s1352.split.length, 0); // starter-home subdivisions of 4+ acres only
  assert.equal(splitShareId(3000, "urban"), "lsc_share_ge_6000_urban");
});

test("split closed form with more homes per lot than Houston (uV = 3, uH = 2): projects per lot = rateH ÷ uH × M2 factor", () => {
  const p = params({ lsc_homes_per_split_lot: 3, lsc_houston_homes_per_split_lot: 2, lsc_pool_mu_lower: [0.5, 3, 8, 15].map((r) => Math.log(r / 2)) });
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

test("each county is its own reference: a local property tax (E-136) changes nothing", () => {
  const p = params({ lsc_homes_per_split_lot: 3, lsc_houston_homes_per_split_lot: 2, lsc_pool_mu_lower: [0.5, 3, 8, 15].map((r) => Math.log(r / 2)) });
  const a = run("me_ld1829", [county()], p), b = run("me_ld1829", [county({ propertyTaxExcess: 0.012 })], p);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(a.stateTotalDraws[d]! - b.stateTotalDraws[d]!) < 1e-9 * Math.max(1, a.stateTotalDraws[d]!));
});

test("each county is its own reference: hazards and a different cost scaler change nothing", () => {
  const z = new Float64Array(D);
  const hazard = { costMultiplier: { adu: z, middle: fill(1.3), midrise: z, own: fill(1.2) }, insurancePerHome: { adu: z, middle: fill(900), midrise: z } };
  const p = params({ lsc_homes_per_split_lot: 3, lsc_houston_homes_per_split_lot: 2, lsc_pool_mu_lower: [0.5, 3, 8, 15].map((r) => Math.log(r / 2)) });
  const a = run("me_ld1829", [county()], p), b = run("me_ld1829", [county({ hazard, costScaler: 1.4 })], p);
  for (let d = 0; d < D; d++) assert.equal(a.stateTotalDraws[d], b.stateTotalDraws[d]);
});

test("new-subdivision closed form: baseline 1-unit × share × coverage × (pencil after ÷ before − 1) × ramp × absorption", async () => {
  const { pencilAfterCostRatio } = await import("../../model/index.ts");
  const p = params();
  const c = county();
  const t = LOT_SIZE_CAP_VARIANTS.ks_sb418;
  const r = runLotSizeCap({ counties: [c], feesPerHome: [fill(8000)], baselineCountyYear: baseline(1), variant: "ks_sb418", terms: { ...t, split: [], smallHomesOnly: false }, years, draws: D, params: p, treasury10y: 0.043, splitPrior: priorOf(p, [c]) });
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

test("E-102/E-103: the similarity prior reproduces the evidence file; closer places weigh more; z moves every county together", async () => {
  const { similarityPrior } = await import("../../model/index.ts");
  const ev = JSON.parse(readFileSync("validation/split_rate_evidence.json", "utf8"));
  const anaheim = ev.places.find((x: { name: string }) => x.name === "Anaheim city");
  const pr = similarityPrior(ev.places, anaheim, ev.settings, "Anaheim city");
  assert.ok(Math.abs(pr.meanPer1000 - anaheim.prior_excluding_self.mean_per_1000) < 1e-9 * anaheim.prior_excluding_self.mean_per_1000);
  assert.ok(Math.abs(pr.sigma - anaheim.prior_excluding_self.lognormal.sigma_ln) < 1e-9);
  assert.ok(Math.abs(pr.mu - anaheim.prior_excluding_self.lognormal.mu_ln_per_1000) < 1e-9);
  // two places: a target at place A's features borrows mostly from A
  const places = [{ name: "A", y: 10, E: 10000, log_value_ratio: 0, log_density: 7, shrunk_rate_per_lot_year: 0.001 }, { name: "B", y: 100, E: 10000, log_value_ratio: 1, log_density: 8, shrunk_rate_per_lot_year: 0.01 }];
  const st = { weights: { log_value_ratio: 0.5, log_density: 0.5 }, scales: { log_value_ratio: 0.5, log_density: 0.5 }, bandwidth: 0.5 };
  const nearA = similarityPrior(places, { log_value_ratio: 0, log_density: 7 }, st), nearB = similarityPrior(places, { log_value_ratio: 1, log_density: 8 }, st);
  assert.ok(nearA.medianPer1000 < Math.sqrt(10) && nearB.medianPer1000 > Math.sqrt(10));
  // dominance: shares sum to 1 and the nearer place weighs more
  assert.ok(Math.abs([...nearA.shares.values()].reduce((a, b) => a + b, 0) - 1) < 1e-12 && nearA.shares.get("A")! > nearA.shares.get("B")!);
  const up = run("ks_sb418", [county()], params({ lsc_split_rate_z: 1, lsc_pool_sigma_lower: 0.5 }));
  const base = run("ks_sb418", [county()], params({ lsc_split_rate_z: 0, lsc_pool_sigma_lower: 0.5 }));
  for (let d = 0; d < D; d++) assert.ok(up.split.stateTotalDraws[d]! > base.split.stateTotalDraws[d]!);
});

test("E-099/E-102: z is shared: two counties with different priors move together with z", () => {
  const p0 = params({ lsc_split_rate_z: 0, lsc_pool_sigma_lower: 0.5 });
  const p1 = params({ lsc_split_rate_z: 1, lsc_pool_sigma_lower: 0.5 });
  const cs = [county({ medianValue: 200000 }), county({ geoid: "48003", medianValue: 700000 })];
  const a = run("ks_sb418", cs, p0), b = run("ks_sb418", cs, p1);
  for (let d = 0; d < D; d++) for (let i = 0; i < 2; i++) {
    const ra = a.split.counties[i]!.total.p50, rb = b.split.counties[i]!.total.p50;
    assert.ok(rb > ra);
  }
});

test("E-102: the lever's similarity weights and bandwidth equal the evidence file's (Python and TS stay in step)", async () => {
  const { parse } = await import("yaml");
  const y = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as { parameters: { id: string; value: number }[] };
  const v = (id: string) => y.parameters.find((q) => q.id === id)!.value;
  const ev = JSON.parse(readFileSync("validation/split_rate_evidence.json", "utf8"));
  assert.equal(v("lsc_sim_weight_value"), ev.settings.weights.log_value_ratio);
  assert.equal(v("lsc_sim_weight_density"), ev.settings.weights.log_density);
  assert.equal(v("lsc_sim_weight_land"), ev.settings.weights.log_land_price);
  assert.equal(v("lsc_sim_bandwidth"), ev.settings.bandwidth);
});

test("E-103: TS weight shares equal the evidence file's for every place", async () => {
  const { similarityPrior } = await import("../../model/index.ts");
  const ev = JSON.parse(readFileSync("validation/split_rate_evidence.json", "utf8"));
  for (const p of ev.places) {
    const pr = similarityPrior(ev.places, p, ev.settings, p.name);
    for (const [n, w] of Object.entries(p.prior_excluding_self.weight_shares as Record<string, number>)) assert.ok(Math.abs(pr.shares.get(n)! - w) < 1e-12, `${p.name} / ${n}`);
    assert.ok(!pr.shares.has(p.name));
  }
});
