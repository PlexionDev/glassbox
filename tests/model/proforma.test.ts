/**
 * Pro forma and P_pencil: economic invariants (CLAUDE.md §4.6) checked over
 * thousands of random, seeded inputs, plus hand-checked arithmetic.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  makeRng,
  normalCdf,
  pencilProbability,
  proForma,
  type CostTerms,
  type CountyMarket,
  type FinanceTerms,
  type Prototype,
} from "../../model/index.ts";

const rng = makeRng(99);
const u = (lo: number, hi: number) => lo + (hi - lo) * rng();

function randomCase(): { p: Prototype; m: CountyMarket; c: CostTerms; f: FinanceTerms } {
  return {
    p: { id: "x", unitsPerProject: Math.ceil(u(0, 6)), netNewUnits: 1, sqftPerUnit: u(400, 1500), parkingSpaces: Math.floor(u(0, 6)), needsLand: rng() < 0.5, investor: "small_local" },
    m: { rentPerUnitMonthly: u(600, 3000), hardCostPerSqft: u(120, 400), landCostPerProject: u(0, 300000) },
    c: { softCostShare: u(0.1, 0.4), feesPerUnit: u(0, 80000), costPerParkingSpace: u(3000, 60000), opexAndVacancyShare: u(0.2, 0.45) },
    f: { treasury10y: u(0.01, 0.07), riskPremium: u(0.01, 0.05), constructionRate: u(0.05, 0.12), constructionMonths: u(6, 24), yieldDispersion: u(0.1, 0.5) },
  };
}

test("normal CDF matches known values", () => {
  assert.ok(Math.abs(normalCdf(0) - 0.5) < 1e-7);
  assert.ok(Math.abs(normalCdf(1.959964) - 0.975) < 1e-6);
  assert.ok(Math.abs(normalCdf(-1) - 0.158655) < 1e-6);
});

test("hand-checked pro forma arithmetic", () => {
  const r = proForma(
    { id: "adu", unitsPerProject: 1, netNewUnits: 1, sqftPerUnit: 600, parkingSpaces: 0, needsLand: false, investor: "small_local" },
    { rentPerUnitMonthly: 1200, hardCostPerSqft: 250, landCostPerProject: 999999 },
    { softCostShare: 0.2, feesPerUnit: 10000, costPerParkingSpace: 5000, opexAndVacancyShare: 0.3 },
    { treasury10y: 0.045, riskPremium: 0.025, constructionRate: 0.08, constructionMonths: 6, yieldDispersion: 0.25 },
  );
  // hard 150,000; soft 30,000; fees 10,000; land 0 (owner's lot); financing 0.5 × 190,000 × 0.08 × 0.5 = 3,800
  assert.equal(r.hardCost, 150000);
  assert.equal(r.land, 0);
  assert.ok(Math.abs(r.financing - 3800) < 1e-9);
  assert.ok(Math.abs(r.totalCost - 193800) < 1e-9);
  assert.ok(Math.abs(r.noi - 10080) < 1e-9); // 1,200 × 12 × 0.7
  assert.ok(Math.abs(r.requiredReturn - 0.07) < 1e-12);
  assert.ok(r.pPencil > 0 && r.pPencil < 0.5); // yield 5.2% < required 7%
});

test("P_pencil is 0.5 exactly when yield equals the required return, and within [0, 1]", () => {
  assert.ok(Math.abs(pencilProbability(0.07, 0.07, 0.3) - 0.5) < 1e-7);
  assert.equal(pencilProbability(0, 0.07, 0.3), 0);
  for (let i = 0; i < 1000; i++) {
    const { p, m, c, f } = randomCase();
    const r = proForma(p, m, c, f).pPencil;
    assert.ok(r >= 0 && r <= 1);
  }
});

test("invariant: a fee cut never lowers P_pencil", () => {
  for (let i = 0; i < 2000; i++) {
    const { p, m, c, f } = randomCase();
    const before = proForma(p, m, c, f).pPencil;
    const after = proForma(p, m, { ...c, feesPerUnit: c.feesPerUnit * u(0, 1) }, f).pPencil;
    assert.ok(after >= before - 1e-12);
  }
});

test("invariant: removing parking never lowers P_pencil", () => {
  for (let i = 0; i < 2000; i++) {
    const { p, m, c, f } = randomCase();
    const before = proForma(p, m, c, f).pPencil;
    const after = proForma({ ...p, parkingSpaces: 0 }, m, c, f).pPencil;
    assert.ok(after >= before - 1e-12);
  }
});

test("invariant: a higher Treasury yield never raises P_pencil", () => {
  for (let i = 0; i < 2000; i++) {
    const { p, m, c, f } = randomCase();
    const before = proForma(p, m, c, f).pPencil;
    const after = proForma(p, m, c, { ...f, treasury10y: f.treasury10y + u(0, 0.03) }).pPencil;
    assert.ok(after <= before + 1e-12);
  }
});

test("invariant: higher rent never lowers P_pencil; higher hard cost never raises it", () => {
  for (let i = 0; i < 2000; i++) {
    const { p, m, c, f } = randomCase();
    const base = proForma(p, m, c, f).pPencil;
    assert.ok(proForma(p, { ...m, rentPerUnitMonthly: m.rentPerUnitMonthly * u(1, 1.5) }, c, f).pPencil >= base - 1e-12);
    assert.ok(proForma(p, { ...m, hardCostPerSqft: m.hardCostPerSqft * u(1, 1.5) }, c, f).pPencil <= base + 1e-12);
  }
});

test("invalid dispersion is rejected", () => {
  const { p, m, c, f } = randomCase();
  assert.throws(() => proForma(p, m, c, { ...f, yieldDispersion: 0 }), /yieldDispersion/);
});
