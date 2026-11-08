/** Office-to-residential conversion (E-091, E-092, E-097): closed forms, mixture, programme order, budget, layers, register, capacity, unit mix. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  COST_GRID, HUD_SIZE_FACTOR, LAYER_TERMS, bedroomLimitRatio, unitMixLimitRatio, OFFICE_CONVERSION_VARIANTS, OFFICE_LAYERS, OFFICE_LAYER_REGISTER, PA_OFFICE_MARKETS, annuity, buildingCostGrid, layerValues,
  parseOfficeLayers, pooledRange, runOfficeConversion, triangularQuantile, validateAssumptions,
  type AssumptionFile, type Draws, type OfficeConversionVariant, type OfficeFundedPace, type OfficeLayer, type OfficeRentLimits,
} from "../../model/index.ts";

const D = 3;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    oc_cost_body_min: 150, oc_cost_body_mode: [185, 200, 215], oc_cost_body_max: 300, oc_cost_deep_min: 250, oc_cost_deep_mode: 300, oc_cost_deep_max: 400,
    oc_deep_floor_share: [0.1, 0.2, 0.35], oc_gsf_per_home: [950, 1100, 1250], oc_acq_psf_pittsburgh: [45, 70, 95], oc_acq_psf_philadelphia: [45, 70, 95],
    oc_rent_month_pittsburgh: [1581, 2214, 2457], oc_rent_month_philadelphia: [1770, 2348, 2753], oc_conversion_premium: [0, 0.01, 0.02], oc_carry_share: [0.05, 0.08, 0.12],
    oc_stock_base_gsf_pittsburgh: 5350000, oc_stock_share_pittsburgh: [0.2, 0.35, 0.6], oc_stock_base_gsf_philadelphia: 30000000, oc_stock_share_philadelphia: [0.05, 0.1, 0.2],
    oc_pace_per_year: [0.04, 0.08, 0.12], oc_historic_share_pittsburgh: [0.3, 0.5, 0.7], oc_historic_share_philadelphia: [0.3, 0.5, 0.7],
    oc_qre_share: [0.8, 0.875, 0.95], oc_fed_htc_price: [0.8, 0.875, 0.95], oc_pa_htc_price: [0.7, 0.8, 0.9], oc_homes_per_project: [65, 140, 225],
    oc_lihtc_price: [0.8, 0.875, 0.95], oc_lihtc_basis_boost: [1, 1.15, 1.3], oc_rent_limit60_pittsburgh: 1491, oc_rent_limit50_pittsburgh: 1242.5,
    oc_rent_limit60_philadelphia: 1657.5, oc_rent_limit50_philadelphia: 1381.25, oc_lerta_mills: [26.35, 26.8, 27.31], oc_lerta_assessment_ratio: [0.6, 0.8, 1],
    oc_grant_cap_usd: [45139, 50692, 53456], oc_budget_usd: 16475000, oc_programme_homes_per_year: [108, 121, 217],
    oc_mix_studio: [0.1, 0.2, 0.3], oc_mix_2br: [0.2, 0.3, 0.4], oc_mix_3br: [0, 0.05, 0.1], opex_vacancy_share: [0.25, 0.32, 0.4], risk_premium_small_builder: [0.03, 0.035, 0.04],
    ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const years = [2027, 2028, 2029, 2030, 2031];
const markets = (absorb = 1) => PA_OFFICE_MARKETS.map((m) => ({ ...m, absorption: fill(absorb) }));
// The E-091/E-092 tests run under E-092's rules (funded buildings take the pace slice; two-bedroom limits); E-097's
// defaults are tested below with `run97`.
const run = (v: OfficeConversionVariant, p = params(), layers: OfficeLayer[] = [], treasury = 0.043, absorb = 1, fundedPace: OfficeFundedPace = "pace", rentLimits: OfficeRentLimits = "two_bedroom") =>
  runOfficeConversion({ markets: markets(absorb), variant: v, layers, treasury10y: treasury, years, draws: D, params: p, fundedPace, rentLimits });
const run97 = (v: OfficeConversionVariant, p = params(), layers: OfficeLayer[] = [], absorb = 1) =>
  runOfficeConversion({ markets: markets(absorb), variant: v, layers, treasury10y: 0.043, years, draws: D, params: p });
const one = { oc_cost_body_min: 200, oc_cost_body_mode: 200, oc_cost_body_max: 200.000001, oc_cost_deep_min: 200, oc_cost_deep_mode: 200, oc_cost_deep_max: 200.000001 };

test("cost mixture: grid weights sum to 1; triangular quantiles hit min, mode and max; the tail raises the median", () => {
  assert.equal(triangularQuantile(0, 150, 200, 300), 150);
  assert.equal(triangularQuantile(1, 150, 200, 300), 300);
  assert.ok(Math.abs(triangularQuantile(1 / 3, 150, 200, 300) - 200) < 1e-9);
  const g0 = buildingCostGrid([150, 200, 300], [250, 300, 400], 0), g = buildingCostGrid([150, 200, 300], [250, 300, 400], 0.2);
  assert.equal(g.cost.length, 2 * COST_GRID);
  assert.ok(Math.abs(g.weight.reduce((t, x) => t + x, 0) - 1) < 1e-12);
  const med = (x: ReturnType<typeof buildingCostGrid>) => pooledRange([x.cost], [x.weight]).p50;
  assert.ok(med(g) > med(g0));
  assert.ok(med(g0) > 205 && med(g0) < 215);
  const r = pooledRange([g.cost], [g.weight]);
  assert.ok(Math.abs(r.p90 - 313) < 2 && Math.abs(r.p50 - 225) < 2, JSON.stringify(r)); // as the parameter file states
  assert.equal(pooledRange([Float64Array.from([1, 2, 3])], [Float64Array.from([0.2, 0.2, 0.6])]).p50, 3);
});

test("closed form without layers: value per home, gap per home, homes and grant per added home", () => {
  const p = params({ ...one, oc_acq_psf_pittsburgh: 70, oc_rent_month_pittsburgh: 2000, oc_gsf_per_home: 1100, oc_conversion_premium: 0.01, oc_carry_share: 0.1,
    opex_vacancy_share: 0.3, risk_premium_small_builder: 0.035 });
  const r = run("full_gap", p, [], 0.045);
  const V = (2000 * 12 * 0.7) / (0.045 + 0.035 + 0.01);
  const gap = (70 + 200) * 1.1 * 1100 - V;
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!;
  assert.ok(Math.abs(pgh.valuePerHome[0]! - V) < 1e-6);
  assert.ok(Math.abs(pgh.gapBefore[0]![0]! - gap) < 1e-3);
  assert.equal(pgh.marketShare[0], 0);
  assert.ok(Math.abs(pgh.addedShare[0]! - 1) < 1e-12);
  assert.ok(Math.abs(pgh.spend[0]! / pgh.addedHomes[0]! - gap) < 1e-3);
  assert.ok(Math.abs(pgh.addedHomes[0]! - (5350000 * 0.2 / 1100) * 0.2) < 1e-6); // stock share 0.2, pace 0.04 × 5
});

test("layers: closed forms for each layer; none raises a gap; LIHTC and LERTA taken only when they help", () => {
  const base = { layers: [] as OfficeLayer[], historic: true, convCostPerHome: 220000, acqPerHome: 77000, valuePerHome: 200000, rent: 2200, limit60: 1491, limit50: 1242.5,
    opex: 0.32, r: 0.088, lertaApplies: true, qreShare: 0.9, fedPrice: 0.9, paPrice: 0.8, homesPerProject: 100, lihtcPrice: 0.9, lihtcBoost: 1.3, mills: 26.8, assessRatio: 0.8 };
  const cap = (m: number) => (m * 12 * 0.68) / 0.088;
  const fed = layerValues({ ...base, layers: ["fed_htc"] });
  assert.ok(Math.abs(fed.publicCost.fed_htc - (0.2 * 0.9 * 220000 / 5) * annuity(0.088, 5)) < 1e-6 && Math.abs(fed.net.fed_htc - 0.9 * 0.2 * 0.9 * 220000) < 1e-6);
  assert.equal(layerValues({ ...base, layers: ["fed_htc"], historic: false }).net.fed_htc, 0);
  const pa = layerValues({ ...base, layers: ["pa_htc"] });
  assert.ok(Math.abs(pa.publicCost.pa_htc - Math.min(0.25 * 0.9 * 220000, 500000 / 100)) < 1e-6); // the per-taxpayer cap binds
  const li = layerValues({ ...base, layers: ["lihtc"] });
  const face = 0.04 * 10 * 220000 * 0.4 * 1.3, loss = cap(0.4 * (2200 - 1491));
  assert.ok(Math.abs(li.net.lihtc - (face * 0.9 - loss)) < 1e-6 && Math.abs(li.publicCost.lihtc - (face / 10) * annuity(0.088, 10)) < 1e-6);
  // At very high rent the set-aside costs more than the credit: not taken.
  assert.equal(layerValues({ ...base, layers: ["lihtc"], rent: 6000 }).net.lihtc, 0);
  const le = layerValues({ ...base, layers: ["lerta"] });
  const annual = Math.min(0.0268 * (200000 - 77000) * 0.8, 750000 / 100);
  assert.ok(Math.abs(le.publicCost.lerta - annual * annuity(0.088, 10)) < 1e-6);
  assert.ok(Math.abs(le.net.lerta - (annual * annuity(0.088, 10) - cap(0.1 * (2200 - 1242.5)))) < 1e-6);
  assert.equal(layerValues({ ...base, layers: ["lerta"], lertaApplies: false }).net.lerta, 0);
  // With LIHTC taken, LERTA's set-aside loses only the step from the 60% to the 50% limit.
  const both = layerValues({ ...base, layers: ["lihtc", "lerta"] });
  assert.ok(Math.abs(both.net.lerta - (annual * annuity(0.088, 10) - cap(0.1 * (1491 - 1242.5)))) < 1e-6);
  for (const v of [fed, pa, li, le, both]) for (const l of OFFICE_LAYERS) assert.ok(v.net[l] >= 0 && v.publicCost[l] >= 0);
  // In the run: every layer set leaves every gap at or below its value without layers.
  const r = run("full_gap", params(), [...OFFICE_LAYERS]);
  for (const m of r.markets) m.gapAfter.forEach((a, d) => a.forEach((x, k) => assert.ok(x <= m.gapBefore[d]![k]! + 1e-6)));
  // Philadelphia takes no LERTA.
  const phl = run("full_gap", params(), ["lerta"]).markets.find((m) => m.key === "philadelphia")!;
  phl.gapAfter.forEach((a, d) => a.forEach((x, k) => assert.equal(x, phl.gapBefore[d]![k])));
});

test("ordering: programme ≤ full gap; market variant adds nothing; budget spend within budget and smallest gaps first; cap within cap", () => {
  for (const layers of [[], [...OFFICE_LAYERS]] as OfficeLayer[][]) {
    const all = Object.fromEntries((Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).map((v) => [v, run(v, params(), layers)])) as Record<OfficeConversionVariant, ReturnType<typeof run>>;
    for (let d = 0; d < D; d++) {
      for (const v of Object.keys(all) as OfficeConversionVariant[]) {
        assert.ok(Math.abs(all[v].market.stateTotalDraws[d]! - all.market.market.stateTotalDraws[d]!) < 1e-9);
        assert.ok(Math.abs(all[v].layered.stateTotalDraws[d]! - all.market.layered.stateTotalDraws[d]!) < 1e-9);
        for (const k of ["market", "layered", "added"] as const) assert.ok(all[v][k].stateTotalDraws[d]! >= 0);
      }
      assert.equal(all.market.added.stateTotalDraws[d], 0);
      assert.equal(all.market.spendDraws[d], 0);
      assert.ok(all.cap_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
      assert.ok(all.budget_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
      assert.ok(all.budget_pdcp.spendDraws[d]! <= 16475000 + 1e-3);
      const s = all.cap_pdcp.subsidyPerAddedHomeDraws[d]!;
      assert.ok(!Number.isFinite(s) || s <= params().get("oc_grant_cap_usd")![d]! + 1e-6);
      const b = all.budget_pdcp.subsidyPerAddedHomeDraws[d]!, f = all.full_gap.subsidyPerAddedHomeDraws[d]!;
      if (Number.isFinite(b) && Number.isFinite(f)) assert.ok(b <= f + 1e-6);
    }
  }
  const big = run("budget_pdcp", params({ oc_budget_usd: 1e13 })), full = run("full_gap");
  for (let d = 0; d < D; d++) assert.ok(Math.abs(big.added.stateTotalDraws[d]! - full.added.stateTotalDraws[d]!) < 1e-6 * Math.max(1, full.added.stateTotalDraws[d]!));
  // Philadelphia cheap, Pittsburgh dear: a small budget goes to Philadelphia only, is fully spent, and part-funds its marginal point.
  const r = run("budget_pdcp", params({ oc_acq_psf_philadelphia: 45, oc_rent_month_philadelphia: 2753, oc_acq_psf_pittsburgh: 95, oc_rent_month_pittsburgh: 1581, oc_budget_usd: 2e6, oc_gsf_per_home: 1100, oc_carry_share: 0.08, opex_vacancy_share: 0.32, risk_premium_small_builder: 0.035, oc_conversion_premium: 0.01, oc_pace_per_year: 0.08, oc_deep_floor_share: 0.2, oc_cost_body_mode: 200, oc_stock_share_philadelphia: 0.1 }));
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!, phl = r.markets.find((m) => m.key === "philadelphia")!;
  for (let d = 0; d < D; d++) {
    assert.equal(pgh.addedHomes[d], 0);
    assert.ok(Math.abs(r.spendDraws[d]! - 2e6) < 1e-3);
    assert.ok(phl.addedShare[d]! > 0 && phl.addedShare[d]! < 1);
  }
});

test("directions: no stock gives no homes; dearer conversion gives no more market homes; higher rent gives no fewer; absorption scales homes and spend", () => {
  const none = run("full_gap", params({ oc_stock_share_pittsburgh: 0, oc_stock_share_philadelphia: 0 }), [...OFFICE_LAYERS]);
  for (let d = 0; d < D; d++) for (const k of ["market", "layered", "added"] as const) assert.equal(none[k].stateTotalDraws[d], 0);
  const base = run("full_gap"), rich = run("full_gap", params({ oc_rent_month_pittsburgh: 5000, oc_rent_month_philadelphia: 5000 }));
  const dear = run("full_gap", params({ oc_cost_body_min: 200, oc_cost_body_mode: [235, 250, 265], oc_cost_body_max: 350, oc_cost_deep_min: 300, oc_cost_deep_mode: 350, oc_cost_deep_max: 450 }));
  for (let d = 0; d < D; d++) {
    assert.ok(dear.market.stateTotalDraws[d]! <= base.market.stateTotalDraws[d]! + 1e-9);
    assert.ok(rich.market.stateTotalDraws[d]! >= base.market.stateTotalDraws[d]! - 1e-9);
  }
  assert.ok(rich.market.state.total.p50 > 0);
  const half = run("full_gap", params(), [], 0.043, 0.5);
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(half.added.stateTotalDraws[d]! - 0.5 * base.added.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(half.subsidyPerAddedHomeDraws[d]! - base.subsidyPerAddedHomeDraws[d]!) < 1e-6);
  }
  // Pace: five years' homes = stock × min(1, pace × 5) × share; year rows sum to the total.
  const f = run("full_gap", params({ oc_pace_per_year: 0.3 }));
  for (const m of f.markets) for (let d = 0; d < D; d++) assert.ok(Math.abs(m.addedHomes[d]! - m.stockHomes[d]! * m.addedShare[d]!) < 1e-6);
  assert.ok(Math.abs(f.added.countyYearDraws![0]!.reduce((t, yd) => t + yd[0]!, 0) - f.markets[0]!.addedHomes[0]!) < 1e-6);
});

test("layers parse; parameter file validates and covers the code; every register id is verified or corrected; no Hamilton figure remains", () => {
  assert.deepEqual(parseOfficeLayers(undefined), []);
  assert.deepEqual(parseOfficeLayers("all"), OFFICE_LAYERS);
  assert.deepEqual(parseOfficeLayers("lerta,fed_htc"), ["fed_htc", "lerta"]);
  assert.throws(() => parseOfficeLayers("bogus"));
  const file = parse(readFileSync("assumptions/levers/office_conversion.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(file, "office_conversion.yaml"), []);
  // D-342: Center City Philadelphia is withdrawn (cli/run.ts OC_WITHDRAWN), so its parameters are gone from the file;
  // the synthetic Philadelphia values above still exercise the two-market code paths.
  for (const id of params().keys()) {
    if (["opex_vacancy_share", "risk_premium_small_builder"].includes(id)) continue;
    if (id.endsWith("_philadelphia")) { assert.ok(!file.parameters.some((q) => q.id === id), `${id} should be removed (D-342)`); continue; }
    assert.ok(file.parameters.some((q) => q.id === id), `${id} missing from the parameter file`);
  }
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; overall_verdict: string }[] };
  const ids = [...Object.values(OFFICE_CONVERSION_VARIANTS).flatMap((t) => t.register), ...Object.values(OFFICE_LAYER_REGISTER)];
  for (const id of ids) {
    const e = reg.statutes.find((x) => x.id === id);
    assert.ok(e, `${id} not in the register`);
    assert.ok(["verified", "corrected"].includes(e.overall_verdict), `${id} is ${e.overall_verdict}`);
  }
  assert.equal(LAYER_TERMS.fedHtcRate, 0.2);
  assert.equal(LAYER_TERMS.paHtcStatewidePerYear, 20_000_000);
  const budget = file.parameters.find((q) => q.id === "oc_budget_usd")!;
  assert.equal(budget.value, 16475000);
  assert.match(budget.citation, /NOT used/);
  // D-128: the Hamilton Project paper is the method only; none of its figures (or ids built on them) remains.
  const text = readFileSync("assumptions/levers/office_conversion.yaml", "utf8");
  for (const gone of ["oc_efficiency", "oc_unit_net_sqft", "3.4 million", "2.9 USD", "255,000", "77 USD", "875 sq ft", "0.70"]) assert.ok(!text.includes(gone), gone);
});

test("layered homes stay out of programme homes and spend; public cost is the present value at the public rate; budget works on post-layer gaps", () => {
  // One-point cost grid, every building historic: gap before > 0, federal credit closes it, so homes are 'layered'.
  const p = params({ ...one, oc_acq_psf_pittsburgh: 70, oc_rent_month_pittsburgh: 2350, oc_gsf_per_home: 1000, oc_carry_share: 0.05, opex_vacancy_share: 0.3,
    risk_premium_small_builder: 0.03, oc_conversion_premium: 0, oc_historic_share_pittsburgh: 1, oc_qre_share: 0.9, oc_fed_htc_price: 0.9 });
  const V = (2350 * 12 * 0.7) / (0.043 + 0.03), before = (70 + 200) * 1.05 * 1000 - V, credit = 0.2 * 0.9 * 200 * 1000;
  assert.ok(before > 0 && before - credit * 0.9 <= 0, `${before} ${credit}`);
  const r = run("full_gap", p, ["fed_htc"]);
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!;
  assert.ok(Math.abs(pgh.layeredShare[0]! - 1) < 1e-12 && pgh.addedShare[0] === 0 && pgh.spend[0] === 0);
  assert.ok(pgh.layeredHomes[0]! > 0 && pgh.addedHomes[0] === 0);
  const pv = (credit / 5) * annuity(0.043, 5);
  assert.ok(Math.abs(pgh.layerCost[0]! / pgh.layeredHomes[0]! - pv) < 1e-3, `${pgh.layerCost[0]! / pgh.layeredHomes[0]!} vs ${pv}`);
  // publicCostPerHome = (spend + layer cost) ÷ (layered + added) homes, statewide.
  const needed = r.markets.reduce((t, m) => t + m.layeredHomes[0]! + m.addedHomes[0]!, 0);
  assert.ok(Math.abs(r.publicCostPerHomeDraws[0]! - (r.spendDraws[0]! + r.layerCostDraws[0]!) / needed) < 1e-6);
  // Budget on post-layer gaps: with all layers the same budget funds at least as many homes.
  const b0 = run("budget_pdcp"), b1 = run("budget_pdcp", params(), [...OFFICE_LAYERS]);
  for (let d = 0; d < D; d++) assert.ok(b1.added.stateTotalDraws[d]! + b1.layered.stateTotalDraws[d]! >= b0.added.stateTotalDraws[d]! - 1e-6);
  // LERTA cap binds with few homes per project's opposite: many homes per project spread the cap thin.
  const base = { layers: ["lerta"] as OfficeLayer[], historic: false, convCostPerHome: 220000, acqPerHome: 0, valuePerHome: 400000, rent: 1300, limit60: 1491, limit50: 1242.5,
    opex: 0.32, r: 0.088, lertaApplies: true, qreShare: 0.9, fedPrice: 0.9, paPrice: 0.8, homesPerProject: 1000, lihtcPrice: 0.9, lihtcBoost: 1, mills: 26.8, assessRatio: 1, publicRate: 0.043 };
  const capped = layerValues(base);
  assert.ok(Math.abs(capped.publicCost.lerta - (750000 / 1000) * annuity(0.043, 10)) < 1e-6); // 750 a home a year < 0.0268 × 400,000
});

test("E-097 unit mix: bedroom limit ratios follow 42(g)(2)(C) occupancy and HUD's size factors; the mix lowers the limits and never raises a gap's layer value", () => {
  assert.equal(HUD_SIZE_FACTOR[4], 1);
  assert.ok(Math.abs(bedroomLimitRatio(0) - 0.7 / 0.9) < 1e-12);
  assert.ok(Math.abs(bedroomLimitRatio(1) - 0.75 / 0.9) < 1e-12);
  assert.equal(bedroomLimitRatio(2), 1);
  assert.ok(Math.abs(bedroomLimitRatio(3) - 1.04 / 0.9) < 1e-12);
  assert.equal(unitMixLimitRatio(0, 1, 0), 1);
  // Pittsburgh 60%: studio 1,159.67, 1-bedroom 1,242.50, 3-bedroom 1,722.93 a month from the 3-person 1,491.
  assert.ok(Math.abs(1491 * bedroomLimitRatio(1) - 1242.5) < 1e-9);
  const centre = unitMixLimitRatio(0.2, 0.3, 0.05);
  assert.ok(Math.abs(centre - (0.2 * 0.7 + 0.45 * 0.75 + 0.3 * 0.9 + 0.05 * 1.04) / 0.9) < 1e-12 && centre < 1);
  // Lower limits mean more rent lost on set-asides: with LIHTC and LERTA, gaps after layers are no lower than with two-bedroom limits.
  const two = run("full_gap", params(), ["lihtc", "lerta"]), mix = run("full_gap", params(), ["lihtc", "lerta"], 0.043, 1, "pace", "unit_mix");
  for (const [i, m] of mix.markets.entries()) m.gapAfter.forEach((a, d) => a.forEach((x, k) => { assert.ok(x >= two.markets[i]!.gapAfter[d]![k]! - 1e-6); assert.ok(x <= m.gapBefore[d]![k]! + 1e-6); }));
  for (const m of mix.markets) for (let d = 0; d < D; d++) assert.ok(m.limitRatio[d]! < 1 && m.limitRatio[d]! > 0.75);
  // With no layers the mix changes nothing.
  const a = run("full_gap"), b = run("full_gap", params(), [], 0.043, 1, "pace", "unit_mix");
  for (let d = 0; d < D; d++) assert.equal(a.added.stateTotalDraws[d], b.added.stateTotalDraws[d]);
});

test("E-097 pace bypass: funded homes come from the whole stock, smallest gap first, within capacity, budget and stock; the unfunded market keeps the pace", () => {
  for (const layers of [[], [...OFFICE_LAYERS]] as OfficeLayer[][]) {
    const all = Object.fromEntries((Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).map((v) => [v, run97(v, params(), layers)])) as Record<OfficeConversionVariant, ReturnType<typeof run97>>;
    const legacy = run("full_gap", params(), layers, 0.043, 1, "pace", "unit_mix");
    for (let d = 0; d < D; d++) {
      for (const v of Object.keys(all) as OfficeConversionVariant[]) {
        // Market and layered homes keep E-092's pace slice in every variant.
        assert.ok(Math.abs(all[v].market.stateTotalDraws[d]! - legacy.market.stateTotalDraws[d]!) < 1e-9);
        assert.ok(Math.abs(all[v].layered.stateTotalDraws[d]! - legacy.layered.stateTotalDraws[d]!) < 1e-9);
        for (const m of all[v].markets) {
          assert.ok(m.addedHomes[d]! <= m.capacityHomes[d]! + 1e-6, `${v} ${m.key} ${m.addedHomes[d]} > ${m.capacityHomes[d]}`);
          assert.ok(m.addedHomes[d]! + m.marketHomes[d]! + m.layeredHomes[d]! <= m.stockHomes[d]! + 1e-6);
        }
      }
      assert.equal(all.market.added.stateTotalDraws[d], 0);
      assert.ok(all.market.markets.every((m) => m.capacityHomes[d] === Infinity));
      assert.ok(all.cap_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
      assert.ok(all.budget_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
      assert.ok(all.budget_pdcp.spendDraws[d]! <= 16475000 * (1 + 1e-12));
      const s = all.cap_pdcp.subsidyPerAddedHomeDraws[d]!;
      assert.ok(!Number.isFinite(s) || s <= params().get("oc_grant_cap_usd")![d]! + 1e-6);
      // Capacity per downtown = homes a year × years.
      for (const m of all.full_gap.markets) assert.ok(Math.abs(m.capacityHomes[d]! - params().get("oc_programme_homes_per_year")![d]! * years.length) < 1e-9);
    }
  }
  // A one-point grid that never pencils: full_gap funds min(capacity, whole stock × absorption), spread evenly over the years.
  const p = params({ ...one, oc_rent_month_pittsburgh: 1581, oc_rent_month_philadelphia: 1770 });
  const big = run97("full_gap", params({ ...one, oc_rent_month_pittsburgh: 1581, oc_rent_month_philadelphia: 1770, oc_programme_homes_per_year: 1e9 }), [], 0.5);
  const capd = run97("full_gap", p, [], 0.5);
  for (let d = 0; d < D; d++) {
    for (const [i, m] of big.markets.entries()) {
      assert.ok(Math.abs(m.addedHomes[d]! - 0.5 * m.stockHomes[d]!) < 1e-6 * m.stockHomes[d]!); // the whole stock, not the pace slice
      const c = capd.markets[i]!;
      assert.ok(Math.abs(c.addedHomes[d]! - Math.min(c.capacityHomes[d]!, 0.5 * c.stockHomes[d]!)) < 1e-6 * c.stockHomes[d]!);
    }
    const rows = capd.added.countyYearDraws![0]!.map((yd) => yd[d]!);
    rows.forEach((x) => assert.ok(Math.abs(x - capd.markets[0]!.addedHomes[d]! / years.length) < 1e-9));
  }
  // Smallest gap first under capacity: the capped programme's grant per home is at most the unlimited one's.
  const lim = run97("full_gap", params({ oc_programme_homes_per_year: 1e9 })), cap1 = run97("full_gap");
  for (let d = 0; d < D; d++) {
    const a = cap1.subsidyPerAddedHomeDraws[d]!, b = lim.subsidyPerAddedHomeDraws[d]!;
    if (Number.isFinite(a) && Number.isFinite(b)) assert.ok(a <= b + 1e-6);
  }
  // A budget the bypass lets reach cheaper buildings funds at least as many homes as under the pace slice when capacity does not bind.
  const bb = run97("budget_pdcp", params({ oc_programme_homes_per_year: 1e9 })), bp = run("budget_pdcp", params(), [], 0.043, 1, "pace", "unit_mix");
  for (let d = 0; d < D; d++) assert.ok(bb.added.stateTotalDraws[d]! >= bp.added.stateTotalDraws[d]! - 1e-6);
  // Review of E-097: the layers' public cost on homes that pencil without a grant does not depend on the variant or the
  // bypass: a programme that funds nothing has the market variant's layer cost and public money per home.
  for (const lay of [[...OFFICE_LAYERS], ["fed_htc", "pa_htc"]] as OfficeLayer[][]) {
    const pen = params({ oc_rent_month_pittsburgh: 6000, oc_rent_month_philadelphia: 6000, oc_grant_cap_usd: 0 });
    const mk = run97("market", pen, lay), none = run97("cap_pdcp", pen, lay), legacyMk = run("market", pen, lay, 0.043, 1, "pace", "unit_mix");
    for (let d = 0; d < D; d++) {
      assert.ok(mk.layerCostDraws[d]! > 0, `${lay} ${d} ${mk.layerCostDraws[d]} mkt ${mk.market.stateTotalDraws[d]} lay ${mk.layered.stateTotalDraws[d]}`);
      assert.ok(Math.abs(none.layerCostDraws[d]! - mk.layerCostDraws[d]!) < 1e-6 * mk.layerCostDraws[d]!);
      assert.ok(Math.abs(mk.layerCostDraws[d]! - legacyMk.layerCostDraws[d]!) < 1e-6 * mk.layerCostDraws[d]!);
      const a = none.publicCostPerHomeDraws[d]!, b = mk.publicCostPerHomeDraws[d]!;
      assert.ok((Number.isNaN(a) && Number.isNaN(b)) || Math.abs(a - b) < 1e-6 * Math.abs(b));
    }
  }
  assert.throws(() => runOfficeConversion({ markets: markets(), variant: "full_gap", treasury10y: 0.043, years, draws: D, params: params(), fundedPace: "x" as OfficeFundedPace }));
});
