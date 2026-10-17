/** Office-to-residential conversion (E-091): closed forms, mixture shape, programme ordering, budget, zero stock, register. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  COST_GRID, OFFICE_CONVERSION_VARIANTS, PA_OFFICE_MARKETS, buildingCostGrid, pooledRange, runOfficeConversion, triangularQuantile,
  validateAssumptions, type AssumptionFile, type Draws, type OfficeConversionVariant,
} from "../../model/index.ts";

const D = 3;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    oc_cost_body_min: 150, oc_cost_body_mode: [185, 200, 215], oc_cost_body_max: 300, oc_cost_deep_min: 250, oc_cost_deep_mode: 300, oc_cost_deep_max: 400,
    oc_deep_floor_share: [0.1, 0.2, 0.35], oc_acq_psf_pittsburgh: [95, 110, 125], oc_acq_psf_philadelphia: [31, 54, 77],
    oc_rent_psf_year_pittsburgh: [17, 20, 23], oc_rent_psf_year_philadelphia: [27.8, 31, 34.8], oc_efficiency: [0.55, 0.7, 0.85],
    oc_unit_net_sqft: [875, 900, 1000], oc_conversion_premium: [0, 0.01, 0.02], oc_carry_share: [0.05, 0.08, 0.12],
    oc_stock_gsf_pittsburgh: [1e6, 2e6, 4e6], oc_stock_gsf_philadelphia: [2e6, 3.4e6, 6e6], oc_pace_per_year: [0.04, 0.08, 0.12],
    oc_grant_cap_usd: [45139, 50692, 53456], oc_budget_usd: 16475000, opex_vacancy_share: [0.25, 0.32, 0.4], risk_premium_small_builder: [0.03, 0.035, 0.04],
    ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const years = [2027, 2028, 2029, 2030, 2031];
const markets = (absorb = 1) => PA_OFFICE_MARKETS.map((m) => ({ ...m, absorption: fill(absorb) }));
const run = (v: OfficeConversionVariant, p = params(), treasury = 0.043, absorb = 1) => runOfficeConversion({ markets: markets(absorb), variant: v, treasury10y: treasury, years, draws: D, params: p });

test("cost mixture: grid weights sum to 1; triangular quantiles hit min, mode and max; the tail raises the median", () => {
  assert.equal(triangularQuantile(0, 150, 200, 300), 150);
  assert.equal(triangularQuantile(1, 150, 200, 300), 300);
  assert.ok(Math.abs(triangularQuantile(1 / 3, 150, 200, 300) - 200) < 1e-9); // CDF at the mode = (200 − 150) ÷ 150
  const g0 = buildingCostGrid([150, 200, 300], [250, 300, 400], 0), g = buildingCostGrid([150, 200, 300], [250, 300, 400], 0.2);
  assert.equal(g.cost.length, 2 * COST_GRID);
  assert.ok(Math.abs(g.weight.reduce((t, x) => t + x, 0) - 1) < 1e-12);
  const med = (x: ReturnType<typeof buildingCostGrid>) => pooledRange([x.cost], [x.weight]).p50;
  assert.ok(med(g) > med(g0));
  assert.ok(med(g0) > 205 && med(g0) < 215, `body median ${med(g0)}`); // 300 − √(0.5 × 150 × 100) ≈ 213.4
  assert.ok(Math.max(...g.cost) <= 400 && Math.min(...g.cost) >= 150);
});

test("closed form: one-point cost grid reproduces the gap per home and the pencil test", () => {
  // Body and tail collapsed to 200 USD: every building costs (acq + 200) × (1 + carry).
  const p = params({ oc_cost_body_min: 200, oc_cost_body_mode: 200, oc_cost_body_max: 200.000001, oc_cost_deep_min: 200, oc_cost_deep_mode: 200, oc_cost_deep_max: 200.000001,
    oc_acq_psf_pittsburgh: 100, oc_rent_psf_year_pittsburgh: 20, oc_efficiency: 0.7, oc_unit_net_sqft: 875, oc_conversion_premium: 0.01, oc_carry_share: 0.1,
    opex_vacancy_share: 0.3, risk_premium_small_builder: 0.035 });
  const r = run("full_gap", p, 0.045);
  const V = (20 * 0.7 * 0.7) / (0.045 + 0.035 + 0.01);
  const gap = ((100 + 200) * 1.1 - V) * (875 / 0.7);
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!;
  assert.ok(Math.abs(pgh.valuePerGsf[0]! - V) < 1e-9);
  assert.ok(Math.abs(pgh.gapPerHome[0]![0]! - gap) < 1e-3);
  assert.equal(pgh.marketShare[0], 0);
  assert.ok(Math.abs(pgh.addedShare[0]! - 1) < 1e-12);
  // Subsidy per added home in Pittsburgh = its gap (every building identical).
  assert.ok(Math.abs(pgh.spend[0]! / pgh.addedHomes[0]! - gap) < 1e-3);
  // Homes = stock ÷ gross sq ft per home × five-year pace share (0.04 × 5 = 0.2) × absorption 1.
  assert.ok(Math.abs(pgh.addedHomes[0]! - (1e6 / (875 / 0.7)) * 0.2) < 1e-6);
});

test("ordering: market ≤ programme ≤ full gap; market variant adds nothing; budget spend within budget; cap subsidy within cap", () => {
  const all = Object.fromEntries((Object.keys(OFFICE_CONVERSION_VARIANTS) as OfficeConversionVariant[]).map((v) => [v, run(v)])) as Record<OfficeConversionVariant, ReturnType<typeof run>>;
  for (let d = 0; d < D; d++) {
    for (const v of Object.keys(all) as OfficeConversionVariant[]) assert.ok(Math.abs(all[v].market.stateTotalDraws[d]! - all.market.market.stateTotalDraws[d]!) < 1e-9);
    assert.equal(all.market.added.stateTotalDraws[d], 0);
    assert.equal(all.market.spendDraws[d], 0);
    assert.ok(all.cap_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
    assert.ok(all.budget_pdcp.added.stateTotalDraws[d]! <= all.full_gap.added.stateTotalDraws[d]! + 1e-9);
    assert.ok(all.budget_pdcp.spendDraws[d]! <= 16475000 + 1e-3);
    const s = all.cap_pdcp.subsidyPerAddedHomeDraws[d]!;
    assert.ok(!Number.isFinite(s) || s <= params().get("oc_grant_cap_usd")![d]! + 1e-6);
    for (const v of Object.keys(all) as OfficeConversionVariant[]) for (const k of ["market", "added"] as const) assert.ok(all[v][k].stateTotalDraws[d]! >= 0);
  }
  // A budget large enough to close every gap gives the full-gap result.
  const big = run("budget_pdcp", params({ oc_budget_usd: 1e13 })), full = all.full_gap;
  for (let d = 0; d < D; d++) assert.ok(Math.abs(big.added.stateTotalDraws[d]! - full.added.stateTotalDraws[d]!) < 1e-6 * Math.max(1, full.added.stateTotalDraws[d]!));
  // The budget funds the smallest gaps first: its subsidy per added home is never above the full-gap one.
  for (let d = 0; d < D; d++) {
    const b = all.budget_pdcp.subsidyPerAddedHomeDraws[d]!, f = full.subsidyPerAddedHomeDraws[d]!;
    if (Number.isFinite(b) && Number.isFinite(f)) assert.ok(b <= f + 1e-6);
  }
});

test("directions: no stock gives no homes; dearer conversion gives no more market homes and no lower subsidy per home; higher rent gives no fewer market homes", () => {
  const none = run("full_gap", params({ oc_stock_gsf_pittsburgh: 0, oc_stock_gsf_philadelphia: 0 }));
  for (let d = 0; d < D; d++) { assert.equal(none.market.stateTotalDraws[d], 0); assert.equal(none.added.stateTotalDraws[d], 0); assert.equal(none.spendDraws[d], 0); }
  const base = run("full_gap"), rich = run("full_gap", params({ oc_rent_psf_year_pittsburgh: 60, oc_rent_psf_year_philadelphia: 60 }));
  const dear = run("full_gap", params({ oc_cost_body_min: 200, oc_cost_body_mode: [235, 250, 265], oc_cost_body_max: 350, oc_cost_deep_min: 300, oc_cost_deep_mode: 350, oc_cost_deep_max: 450 }));
  for (let d = 0; d < D; d++) {
    assert.ok(dear.market.stateTotalDraws[d]! <= base.market.stateTotalDraws[d]! + 1e-9);
    assert.ok(rich.market.stateTotalDraws[d]! >= base.market.stateTotalDraws[d]! - 1e-9);
    const a = base.subsidyPerAddedHomeDraws[d]!, b = dear.subsidyPerAddedHomeDraws[d]!;
    // Conditional invariant: holds where no building pencils on its own (true for every base draw here).
    if (base.markets.every((m) => m.marketShare[d] === 0) && Number.isFinite(a) && Number.isFinite(b)) assert.ok(b >= a - 1e-6);
  }
  // With rent this high some buildings pencil on their own.
  assert.ok(rich.market.state.total.p50 > 0);
  // Absorption scales homes and spend proportionally (subsidy per home unchanged).
  const half = run("full_gap", params(), 0.043, 0.5);
  for (let d = 0; d < D; d++) {
    assert.ok(Math.abs(half.added.stateTotalDraws[d]! - 0.5 * base.added.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(half.subsidyPerAddedHomeDraws[d]! - base.subsidyPerAddedHomeDraws[d]!) < 1e-6);
  }
});

test("pace: cumulative share capped at the stock", () => {
  const r = run("full_gap", params({ oc_pace_per_year: 0.5 }));
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!;
  // 0.5 a year over five years: the whole stock by year 2; homes ≤ the stock's homes × share added.
  for (let d = 0; d < D; d++) assert.ok(pgh.addedHomes[d]! <= pgh.stockHomes[d]! * pgh.addedShare[d]! + 1e-9);
});

test("parameter file validates, covers every parameter the code reads, and the programme variants rest on verified or corrected register entries", () => {
  const file = parse(readFileSync("assumptions/levers/office_conversion.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(file, "office_conversion.yaml"), []);
  for (const id of params().keys()) {
    if (["opex_vacancy_share", "risk_premium_small_builder"].includes(id)) continue;
    assert.ok(file.parameters.some((q) => q.id === id), `${id} missing from the parameter file`);
  }
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; overall_verdict: string }[] };
  for (const [k, t] of Object.entries(OFFICE_CONVERSION_VARIANTS)) for (const id of t.register) {
    const e = reg.statutes.find((x) => x.id === id);
    assert.ok(e, `${k}: ${id} not in the register`);
    assert.ok(["verified", "corrected"].includes(e.overall_verdict), `${k}: ${id} is ${e.overall_verdict}`);
  }
  // D-105: the state's 22 million USD (mixed-use projects) is not used as the conversion budget.
  const budget = file.parameters.find((q) => q.id === "oc_budget_usd")!;
  assert.equal(budget.value, 16475000);
  assert.match(budget.citation, /NOT used/);
});

test("budget: smallest gaps first across markets, fully spent when gaps exceed it, marginal point part-funded; pace shares sum to min(1, pace × years)", () => {
  // Philadelphia cheap (low acquisition, high rent), Pittsburgh dear: a small budget goes to Philadelphia only.
  const p = params({ oc_acq_psf_philadelphia: 31, oc_rent_psf_year_philadelphia: 34.8, oc_acq_psf_pittsburgh: 125, oc_rent_psf_year_pittsburgh: 17, oc_budget_usd: 2e6 });
  const r = run("budget_pdcp", p);
  const pgh = r.markets.find((m) => m.key === "pittsburgh")!, phl = r.markets.find((m) => m.key === "philadelphia")!;
  for (let d = 0; d < D; d++) {
    assert.equal(pgh.addedHomes[d], 0);
    assert.ok(phl.addedHomes[d]! > 0);
    assert.ok(Math.abs(r.spendDraws[d]! - 2e6) < 1e-3, `budget fully spent: ${r.spendDraws[d]}`);
    // Partial funding: homes added are fewer than the funded share would give at whole grid points only if part-funded.
    assert.ok(phl.addedShare[d]! > 0 && phl.addedShare[d]! < 1);
  }
  // Pace: the five years' homes equal stock × min(1, pace × 5) × share.
  const f = run("full_gap", params({ oc_pace_per_year: 0.3 }));
  for (const m of f.markets) for (let d = 0; d < D; d++) assert.ok(Math.abs(m.addedHomes[d]! - m.stockHomes[d]! * 1 * m.addedShare[d]!) < 1e-6);
  const yearSum = f.added.countyYearDraws![0]!.reduce((t, yd) => t + yd[0]!, 0);
  assert.ok(Math.abs(yearSum - f.markets[0]!.addedHomes[0]!) < 1e-6);
  // pooledRange: weighted median of {1, 2, 3} with weights {0.2, 0.2, 0.6} is 3.
  assert.equal(pooledRange([Float64Array.from([1, 2, 3])], [Float64Array.from([0.2, 0.2, 0.6])]).p50, 3);
});
