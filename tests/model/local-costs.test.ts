/** E-136 (D-176): pooled effective property-tax rates, the tax term in the pro forma, and the insurance trend. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  drawParameters,
  extraInsurancePerHome,
  makeRng,
  poolTaxRates,
  proForma,
  stateTrend,
  statePremiums,
  taxCapitalisationFactor,
  trendDraws,
  type AssumptionFile,
  type HazardProfile,
  type InsuranceTrend,
  type TaxRow,
} from "../../model/index.ts";

const S = { k0: 2, tau2Floor: 0.0025, topCode: 10001 };
const row = (geoid: string, rate: number, relSe: number, cls: TaxRow["cls"] = "rural", value = 200000): TaxRow => ({
  geoid, cls, taxes: rate * value, taxesMoe: rate * value * relSe * 1.645, value, valueMoe: 0,
});

test("a county with a precise estimate keeps its own rate; a noisy one moves toward its cell", () => {
  const rng = makeRng(5);
  const rows: TaxRow[] = [];
  for (let i = 0; i < 40; i++) rows.push(row(`42${String(i).padStart(3, "0")}`, 0.015 * Math.exp(0.2 * (rng() - 0.5)), 0.02));
  rows.push(row("42900", 0.03, 0.01)); // precise, far from the cell
  rows.push(row("42901", 0.03, 0.8)); // noisy, equally far
  const pool = poolTaxRates(rows, S);
  const precise = pool.rates.get("42900")!, noisy = pool.rates.get("42901")!;
  assert.ok(precise.weight > 0.9 && Math.abs(precise.rate - 0.03) < 0.002);
  assert.ok(noisy.weight < 0.2 && noisy.rate < 0.02 && noisy.rate > noisy.prior);
  assert.ok(pool.tau2 >= S.tau2Floor);
});

test("missing taxes take the prior; a top-coded county never falls below its prior; own estimate never sets its own prior", () => {
  const rows: TaxRow[] = [row("33001", 0.02, 0.05), row("33003", 0.022, 0.05), row("33005", 0.018, 0.05),
    { geoid: "33007", cls: "rural", taxes: null, taxesMoe: null, value: 250000, valueMoe: 1000 },
    { geoid: "33009", cls: "rural", taxes: 10001, taxesMoe: null, value: 2_000_000, valueMoe: 1000 }];
  const pool = poolTaxRates(rows, S);
  const miss = pool.rates.get("33007")!, top = pool.rates.get("33009")!;
  assert.equal(miss.weight, 0);
  assert.equal(miss.own, null);
  assert.ok(Math.abs(miss.rate - miss.prior) < 1e-12);
  assert.ok(top.topCoded && top.rate >= top.prior - 1e-12);
  // Leave-one-out prior: moving a county's own rate leaves its prior unchanged.
  const moved = poolTaxRates(rows.map((r) => (r.geoid === "33001" ? row("33001", 0.05, 0.05) : r)), S);
  assert.ok(Math.abs(moved.rates.get("33001")!.prior - pool.rates.get("33001")!.prior) < 1e-12);
});

test("a state with one county borrows from the nation", () => {
  const rows = [row("11001", 0.006, 0.02, "urban"), row("42001", 0.015, 0.02), row("42003", 0.016, 0.02), row("33001", 0.02, 0.02)];
  const p = poolTaxRates(rows, S).rates.get("11001")!;
  assert.ok(p.prior > 0.012 && p.prior < 0.02);
});

test("tax factor: 1 at no difference, lower for higher local tax, never above 1/0.25", () => {
  assert.equal(taxCapitalisationFactor(0, 0.07), 1);
  assert.ok(taxCapitalisationFactor(0.01, 0.07) < 1 && taxCapitalisationFactor(-0.005, 0.07) > 1);
  assert.ok(taxCapitalisationFactor(0.02, 0.07) < taxCapitalisationFactor(0.01, 0.07));
  assert.ok(Math.abs(taxCapitalisationFactor(0.01, 0.07) - 0.07 / 0.08) < 1e-12);
  assert.ok(taxCapitalisationFactor(-1, 0.07) <= 4);
});

test("pro forma invariants with a local tax: higher tax never raises P_pencil; higher Treasury never raises it", () => {
  const rng = makeRng(11);
  const u = (lo: number, hi: number) => lo + (hi - lo) * rng();
  for (let i = 0; i < 2000; i++) {
    const p = { id: "x", unitsPerProject: 1 + Math.floor(u(0, 6)), netNewUnits: 1, sqftPerUnit: u(400, 1500), parkingSpaces: 0, needsLand: rng() < 0.5, investor: "small_local" as const };
    const m = { rentPerUnitMonthly: u(600, 3000), hardCostPerSqft: u(120, 400), landCostPerProject: u(0, 300000) };
    const tax = u(-0.008, 0.025);
    const c = { softCostShare: u(0.1, 0.4), feesPerUnit: u(0, 80000), costPerParkingSpace: 0, opexAndVacancyShare: u(0.2, 0.45), propertyTaxExcess: tax };
    const f = { treasury10y: u(0.01, 0.07), riskPremium: u(0.01, 0.05), constructionRate: u(0.05, 0.12), constructionMonths: u(6, 24), yieldDispersion: u(0.1, 0.5) };
    const base = proForma(p, m, c, f).pPencil;
    assert.ok(proForma(p, m, { ...c, propertyTaxExcess: tax + 0.005 }, f).pPencil <= base + 1e-12);
    assert.ok(proForma(p, m, c, { ...f, treasury10y: f.treasury10y + 0.01 }).pPencil <= base + 1e-12);
  }
  const p = { id: "x", unitsPerProject: 1, netNewUnits: 1, sqftPerUnit: 600, parkingSpaces: 0, needsLand: false, investor: "small_local" as const };
  const m = { rentPerUnitMonthly: 1500, hardCostPerSqft: 300, landCostPerProject: 0 };
  const c = { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: 0, opexAndVacancyShare: 0.3 };
  const f = { treasury10y: 0.04, riskPremium: 0.035, constructionRate: 0.06, constructionMonths: 9, yieldDispersion: 0.3 };
  assert.equal(proForma(p, m, c, f).noi, proForma(p, m, { ...c, propertyTaxExcess: 0 }, f).noi); // default unchanged
  assert.ok(Math.abs(proForma(p, m, { ...c, propertyTaxExcess: 0.01 }, f).noi - proForma(p, m, c, f).noi * (0.075 / 0.085)) < 1e-9);
});

const trend: InsuranceTrend = { from_year: 2022, to_year: 2024, national: { mean: 0.15, sd: 0.01 }, states: { "42": { mean: 0.1, sd: 0.02 }, "12": { mean: 0.3, sd: 0.03 } } };

test("insurance trend: state cell or the national cell; growth = exp(mean + sd z)", () => {
  assert.deepEqual(stateTrend(trend, "42"), trend.states["42"]);
  assert.deepEqual(stateTrend(trend, "33"), trend.national);
  const g = trendDraws(trend.states["12"]!, Float64Array.of(0, 1));
  assert.ok(Math.abs(g[0]! - Math.exp(0.3)) < 1e-12 && Math.abs(g[1]! - Math.exp(0.33)) < 1e-12);
});

test("state premium fallback is the owner-weighted mean of the state's counties", () => {
  const m = statePremiums([{ geoid: "42001", premium: 1000, weight: 1 }, { geoid: "42003", premium: 2000, weight: 3 }, { geoid: "00000", premium: 9999, weight: 9 }, { geoid: "33001", premium: null, weight: 1 }]);
  assert.equal(m.get("42"), 1750);
  assert.equal(m.has("33"), false);
});

test("hazard insurance with the trend: a state growing faster than the nation raises the local difference; no trend = 2022", () => {
  const file = parse(readFileSync("assumptions/hazards.yaml", "utf8")) as AssumptionFile;
  const p = drawParameters([file], file.parameters.map((x) => x.id), 50, 3);
  const h: HazardProfile = { geoid: "12001", wind: "none", aShare: 0, vShare: 0, seismic: "none", snow: "none", climateZone: 2, wildfire: "none", wildfireExposedShare: 0, premiumIndex: 1, flood: {}, notes: [] };
  assert.equal(extraInsurancePerHome(h, "adu", p, 0).total, 0); // at the national premium, no trend
  const fast = extraInsurancePerHome({ ...h, premiumTrend: { state: trend.states["12"]!, national: trend.national } }, "adu", p, 0).total;
  const slow = extraInsurancePerHome({ ...h, geoid: "42001", premiumTrend: { state: trend.states["42"]!, national: trend.national } }, "adu", p, 0).total;
  assert.ok(fast > 0 && slow < 0);
  assert.equal(extraInsurancePerHome({ ...h, premiumTrend: { state: trend.national, national: trend.national } }, "adu", p, 0).total, 0);
});
