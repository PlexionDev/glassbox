// TURBO-BUILD §6 (T4): gap tables and the fourplex waterfall use T1 economics and T2 zoning categories only, the
// contributions sum to the gap, and nothing in production, the briefs or the app reads them.
import "../fixtures/no-inspection-fixture.ts"; // D-284: masking machinery tested on the fixture rule
import { strict as assert } from "node:assert";
import { readdirSync, readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { CELLS, evaluate, type Cell, type CountyInputs, type DrawInputs } from "../../turbo/src/options.ts";
import { BY_RIGHT_EVERYWHERE, CAUSES, LEVERS, NOT_FORBIDDEN, fourplexWaterfall, gapAfter, gapRows, winner } from "../../turbo/src/gap.ts";

const c: CountyInputs = { geoid: "99001", medianValue: 250000, newHomeValue: 450000, medianRent: 1300, ptaxRate: 0.015,
  hardPerUnit: { u1: 300000, u2: 170000, u34: 160000, u5p: 120000 }, hardPerSqft1: 180, landPerSqft: 4, roomLotSqft: 9000, feePerUnit: 6000, incomeMedian: 80000, incomeP80: 140000 };
const d: DrawInputs = { treasury: 0.045, treasury0: 0.045, k: 0.75, constructionSpread: 0.03, softCostShare: 0.2, opexShare: 0.32, ptaxReference: 0.0105,
  parkingPerUnit: 1.5, parkingCostPerSpace: 15000, aduRentRatio: 0.85, aduSqft: 600, aduMonths: 9, approvalMonths: 3,
  premium: { sf_sale: 0.04, sf_rent: 0.05, adu: 0.045, u2_4: 0.06, u5_19: 0.05, u20p: 0.045, rehab: 0.04 },
  months: { sf: 9, u2_4: 12, u5_19: 18, u20p: 24, rehab: 4, sale: 3 }, rentRatio2_4: 1, rentRatio5p: 1.1, newSfValueRatio: 1.3, splitValueRatio: 0.85,
  demolition: 25000, oldHomePriceRatio: 0.8, lots5_19: 3, lots20p: 6, assemblyPremium: 1.3, elevatorPerUnit: 15000, rehabCost: 60000, rehabUplift: 1.2, smallLotSqft: 4000, hardVsValuation: 1, ownerMortgageSpread: 0.018, ownerDownShare: 0.1, ownerPaymentToIncome: 0.28, rentRatioSf: 1.4, contractorOpShare: 0.15 };
const p = { parkingShareDropped: 0.3, approvalTimeCut: 0.8 };
const cell: Cell = { lot: "room", existing: "occupied_later" };

test("winners: 5+ units are never in a single-family lot's set; the by-right set is keep, rehab and a new house", () => {
  assert.ok(!NOT_FORBIDDEN.includes("units_5_19") && !NOT_FORBIDDEN.includes("units_20p"));
  assert.deepEqual([...BY_RIGHT_EVERYWHERE].sort(), ["do_nothing", "new_sf", "new_sf_rent", "rehab"]);
  for (const k of CELLS) {
    const rows = gapRows(k, c, d);
    const w = winner(rows, NOT_FORBIDDEN);
    for (const r of rows) if (NOT_FORBIDDEN.includes(r.option) && r.m !== null) assert.ok(r.m <= w.m);
    assert.ok(winner(rows, BY_RIGHT_EVERYWHERE).m >= 0, "do nothing (m = 0) is always in the by-right set");
  }
});

test("the gap table's margins are T1's own (no choice shares, spread or nest scale)", () => {
  for (const r of gapRows(cell, c, d)) assert.equal(r.m, evaluate(r.option, cell, c, d).m);
});

test("waterfall: contributions sum to the gap in each cell; approval risk adds nothing; the gap matches the lever-free gap", () => {
  for (const k of CELLS) {
    const w = fourplexWaterfall(k, c, d)!;
    assert.ok(w, `${k.lot}_${k.existing}`);
    const sum = CAUSES.reduce((a, x) => a + w.contributions[x], 0);
    assert.ok(Math.abs(sum - w.gap) < 1e-12);
    assert.equal(w.contributions.approval_risk, 0);
    assert.notEqual(w.alternative, "fourplex");
    assert.ok(Math.abs(gapAfter([], k, c, d, p)! - w.gap) < 1e-12);
  }
});

test("waterfall causes move the fourplex the expected way: parking and per-home fees cost it return", () => {
  const w = fourplexWaterfall(cell, c, d)!;
  assert.ok(w.contributions.parking > 0);
  assert.ok(w.contributions.per_unit_fees > 0);
  assert.ok(w.contributions.exit_premium > 0, "the 2-4 premium (0.06) is above a single-family rental's (0.05)");
  assert.ok(w.contributions.code_cost_jump < 0, "here the 3-4 unit cost per home is below a duplex's, so the step is negative");
});

test("levers apply to every option; waiving fees narrows the fourplex's gap when it does not raise the alternative", () => {
  const base = fourplexWaterfall(cell, c, d)!.gap;
  assert.equal(fourplexWaterfall(cell, c, d)!.alternative, "do_nothing");
  assert.ok(gapAfter(["fees_waived"], cell, c, d, p)! < base);
  assert.ok(gapAfter(["parking_minimums_removed"], cell, c, d, p)! < base);
  assert.ok(Number.isFinite(gapAfter(LEVERS, cell, c, d, p)!));
});

test("the T4 runner refuses a masked state before reading data", () => {
  const r = spawnSync("node", ["cli/turbo-t4.ts", "--state", "53"], { encoding: "utf8" });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /no-inspection rule/);
});

test("T4 is not read by production, the briefs or the app (the developer-choice layer is shelved, E-178)", () => {
  const walk = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? (e.name === "node_modules" ? [] : walk(`${dir}/${e.name}`)) : [`${dir}/${e.name}`]));
  for (const f of [...walk("model"), ...walk("app"), "cli/run.ts", "pipeline/briefs.py"].filter((f) => /\.(ts|tsx|py)$/.test(f))) {
    assert.ok(!/turbo-t4|t4_slice|turbo\/src\/gap/.test(readFileSync(f, "utf8")), f);
  }
});
