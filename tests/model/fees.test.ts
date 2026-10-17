/** Pooled-then-local fees per new home (E-101, D-138): coverage weights, partial floors, the no-rows state prior. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { countyFeeDraws, feeCoverage, feePrior, hasDocumentedFees, type FeePool } from "../../model/index.ts";

const prior = { mean_log: Math.log(8000), sd_log: 0.6 };
const pool: FeePool = {
  experiment: "E-101",
  level_prior: {
    "42": { urban: prior, suburban: prior, rural: prior },
    other: { urban: { mean_log: Math.log(8000), sd_log: 0.9 }, suburban: prior, rural: prior },
  },
  local: {
    "42001": { state: "42", class: "urban", covered_share: 1, towns: [{ unit: "A", share: 1, total: 2000, partial: false }] },
    "42003": { state: "42", class: "urban", covered_share: 0.25, towns: [{ unit: "B", share: 0.25, total: 4000, partial: false }] },
    "42005": { state: "42", class: "urban", covered_share: 0.5, towns: [{ unit: "C", share: 0.5, total: 20000, partial: true }] },
  },
};
const z = Float64Array.from([-1.5, -0.5, 0, 0.5, 1.5]);

test("a county fully covered by complete town totals takes them as recorded", () => {
  assert.ok(countyFeeDraws(pool, "42001", "42", "urban", z).every((x) => Math.abs(x - 2000) < 1e-9));
});

test("a partly covered county mixes its towns and the prior by the share of homes covered", () => {
  const r = countyFeeDraws(pool, "42003", "42", "urban", z);
  z.forEach((zz, d) => assert.ok(Math.abs(r[d]! - (0.25 * 4000 + 0.75 * Math.exp(prior.mean_log + prior.sd_log * zz))) < 1e-6));
  assert.equal(feeCoverage(pool, "42003"), 0.25);
});

test("a partial town total is never below its recorded floor, and rises with z", () => {
  const r = countyFeeDraws(pool, "42005", "42", "urban", z);
  const p = countyFeeDraws(pool, "99999", "42", "urban", z);
  for (let d = 0; d < z.length; d++) {
    assert.ok(r[d]! - 0.5 * p[d]! >= 0.5 * 20000 - 1e-6);
    if (d) assert.ok(r[d]! >= r[d - 1]!);
  }
});

test("a state with no fee rows borrows the pooled class prior ('other'); documented fees only where towns are recorded", () => {
  assert.equal(feePrior(pool, "33", "urban").sd_log, 0.9);
  const r = countyFeeDraws(pool, "33011", "33", "urban", Float64Array.of(0));
  assert.ok(Math.abs(r[0]! - 8000) < 1e-6);
  assert.equal(hasDocumentedFees(pool, "42"), true);
  assert.equal(hasDocumentedFees(pool, "33"), false);
});

test("the committed pooled file has a prior for every class, for 'other', and shares that never exceed 1", () => {
  const f = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool & { experiment: string };
  assert.equal(f.experiment, "E-101");
  for (const st of Object.keys(f.level_prior)) for (const k of ["urban", "suburban", "rural"] as const) assert.ok(f.level_prior[st]![k].sd_log > 0);
  assert.ok(f.level_prior.other);
  for (const c of Object.values(f.local)) assert.ok(c.towns.reduce((t, x) => t + x.share, 0) <= 1 + 1e-9);
});

test("a partial floor far above the prior returns at least the floor (clipped tail)", () => {
  const far: FeePool = { ...pool, local: { "42009": { state: "42", class: "urban", covered_share: 1, towns: [{ unit: "D", share: 1, total: 5e6, partial: true }] } } };
  const r = countyFeeDraws(far, "42009", "42", "urban", Float64Array.from([-3, 0, 3]));
  assert.ok(r.every((x) => x >= 5e6 - 1e-6 && Number.isFinite(x)));
});

test("shares summing above 1 are scaled down at run time", () => {
  const over: FeePool = { ...pool, local: { "42011": { state: "42", class: "urban", covered_share: 1, towns: [{ unit: "E", share: 0.6, total: 1000, partial: false }, { unit: "F", share: 0.6, total: 3000, partial: false }] } } };
  assert.ok(Math.abs(countyFeeDraws(over, "42011", "42", "urban", Float64Array.of(0))[0]! - 2000) < 1e-9);
});

test("the committed file documents fees in Pennsylvania and Texas, not New Hampshire", () => {
  const f = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  assert.equal(hasDocumentedFees(f, "42"), true);
  assert.equal(hasDocumentedFees(f, "48"), true);
  assert.equal(hasDocumentedFees(f, "33"), false);
});
