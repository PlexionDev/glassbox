/** E-100 (D-137): partially pooled ADU transfer factor and California county shrinkage. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  drawParameters,
  admissibleCells,
  logMoments,
  pooledAduTransfer,
  runAduBenchmark,
  transferDraws,
  type AduTransferCell,
  type AssumptionFile,
  type CountyContext,
} from "../../model/index.ts";

const prior = logMoments({ type: "triangular", min: 0.25, mode: 0.65, max: 1.2 }, 0.65);
const cell = (state: string, type: string, places: number, ratio: number, observed = 500): AduTransferCell => ({ state, type, places, observed, estimated: observed / ratio, lastYear: 2023 });

test("logMoments: a fixed value has no spread; a triangle's log mean lies inside its log range", () => {
  const f = logMoments({ type: "fixed" }, 0.65);
  assert.ok(Math.abs(f.mean - Math.log(0.65)) < 1e-12 && f.variance < 1e-12);
  assert.ok(prior.mean > Math.log(0.25) && prior.mean < Math.log(1.2) && prior.variance > 0);
});

test("E-100: with no evidence anywhere every state keeps exactly the flat factor, draw by draw", () => {
  const p = pooledAduTransfer("42", "urban", [], prior, 0.5, 0.61);
  assert.equal(p.weight, 0);
  assert.ok(Math.abs(p.mean - prior.mean) < 1e-12 && Math.abs(p.sd - Math.sqrt(prior.variance)) < 1e-12);
  const flat = Float64Array.from([0.3, 0.65, 1.1]);
  const t = transferDraws(p, flat, prior);
  for (let d = 0; d < flat.length; d++) assert.ok(Math.abs(t[d]! - flat[d]!) < 1e-12);
});

test("E-100: a state's weight on its own cell rises with its places; borrowers sit between prior and evidence", () => {
  const few = pooledAduTransfer("41", "urban", [cell("41", "urban", 2, 0.3)], prior, 0.5, 0.61);
  const many = pooledAduTransfer("41", "urban", [cell("41", "urban", 40, 0.3)], prior, 0.5, 0.61);
  assert.ok(few.weight > 0 && few.weight < many.weight && many.weight < 1);
  assert.ok(many.mean < few.mean && few.mean < prior.mean, "more evidence moves further toward the cell's ratio");
  assert.ok(many.sd < few.sd && few.sd < Math.sqrt(prior.variance));
  const borrower = pooledAduTransfer("42", "urban", [cell("41", "urban", 40, 0.3)], prior, 0.5, 0.61);
  assert.equal(borrower.source, "borrowed");
  assert.ok(borrower.mean < prior.mean && borrower.mean > Math.log(0.3), "a borrower moves only part of the way");
  assert.ok(borrower.sd > many.sd, "a borrower keeps its own state spread");
  // Similarity is by county type: evidence of the other type is not borrowed.
  const other = pooledAduTransfer("42", "not urban", [cell("41", "urban", 40, 0.3)], prior, 0.5, 0.61);
  assert.ok(Math.abs(other.mean - prior.mean) < 1e-12);
  // Type share 0: nothing is shared across states, so a borrower keeps the prior.
  assert.ok(Math.abs(pooledAduTransfer("42", "urban", [cell("41", "urban", 40, 0.3)], prior, 0, 0.61).mean - prior.mean) < 1e-12);
  assert.throws(() => pooledAduTransfer("41", "urban", [cell("41", "urban", 4, 0.3), cell("41", "urban", 4, 0.3)], prior, 0.5, 0.61), /more than one cell/);
});

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 400;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 11);
const ref = { name: "Reference", medianGrossRent: 2000 };
const county = (geoid: string): CountyContext => ({ geoid, name: geoid, sfDetached: 100000, medianGrossRent: 2000, costScaler: 1, valuationPerUnit: 300000,
  medianValue: 250000, valuationMultiPerUnit: 200000, shareMultiUnit: 0.3, uptakeClass: "urban" });
const row = (geoid: string | undefined, permits: number) => ({ densityClass: "urban" as const, uptakeType: "urban", permits, sfDetached: 100000, medianGrossRent: 2000, medianValue: 250000, costScaler: 1, treasury10y: 0.043, ...(geoid ? { geoid } : {}) });
const run = (cal: ReturnType<typeof row>[], extra: Record<string, unknown> = {}) => runAduBenchmark({ counties: [county("a"), county("b"), county("c")], reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration: cal, seed: 5, ...extra });

test("E-100: California counties shrink toward their own rows; a county without rows (a hold-out) stays pooled", () => {
  const pooled = run([row(undefined, 100), row(undefined, 500)]);
  const own = run([row("a", 100), row("b", 500)]);
  // Same pooled level either way.
  assert.ok(Math.abs(own.uptakeLevels.urban!.p50 - pooled.uptakeLevels.urban!.p50) < 1e-12);
  const [pa, pb, pc] = pooled.counties.map((c) => c.total.p50), [oa, ob, oc] = own.counties.map((c) => c.total.p50);
  assert.ok(oa! < pa! && ob! > pb!, "the low-permit county falls, the high-permit county rises");
  assert.ok(ob! / oa! > 2 && ob! / oa! < 5, `the counties move part of the way from 1:1 toward their own 1:5 ratio (${ob! / oa!})`);
  // Without year-to-year variance (τ = 0, the registered form) counts this large are nearly their own ratio.
  const noTau = new Map(params); noTau.delete("adu_county_year_noise_sd");
  const t0 = run([row("a", 100), row("b", 500)], { params: noTau }).counties.map((c) => c.total.p50);
  assert.ok(Math.abs(t0[1]! / t0[0]! - 5) < 0.6, `τ = 0: near 1:5 (${t0[1]! / t0[0]!})`);
  assert.ok(Math.abs(oc! - pc!) < 1e-9, "county c has no rows: unchanged");
  // Its noise keeps only the remaining variance s²(1 − w) + τ²: county a's range is narrower than county c's.
  const width = (r: { p10: number; p90: number }) => Math.log(r.p90 / r.p10);
  assert.ok(width(own.counties[0]!.total) < 0.9 * width(own.counties[2]!.total));
  // Prior rates (as-of refits) never shrink.
  const prior = { urban: new Float64Array(D).fill(0.003) };
  const a = run([row("a", 0), row("b", 0)], { priorRate: prior }), b = run([row(undefined, 0), row(undefined, 0)], { priorRate: prior });
  assert.deepEqual(a.counties.map((c) => c.total.p50), b.counties.map((c) => c.total.p50));
});

test("E-100: transferByType sets the factor per county type outside California; required outside only", () => {
  const cal = [row(undefined, 300)];
  const flat = run(cal, { outsideCalibrationState: true });
  const same = run(cal, { outsideCalibrationState: true, transferByType: { urban: params.get("adu_transfer_factor_outside_ca")! } });
  assert.deepEqual(same.stateTotalDraws, flat.stateTotalDraws);
  const half = run(cal, { outsideCalibrationState: true, transferByType: { urban: params.get("adu_transfer_factor_outside_ca")!.map((x) => x / 2) } });
  assert.ok(half.state.total.p50 < flat.state.total.p50);
  assert.throws(() => run(cal, { transferByType: { urban: new Float64Array(D).fill(1) } }), /outside the calibration state/);
});

test("E-100 review: closed-form two-state posterior (joint normal), sigma0 = 0, zero-count cells, as-of cells", () => {
  // Two evidence states of one type; the joint normal posterior solved by hand (type mean T, state deviations).
  const phi = 0.5, s = 0.61, v0 = prior.variance, tv = phi * v0, sv = (1 - phi) * v0;
  const A = cell("41", "urban", 28, 0.276, 1201), B = cell("33", "urban", 2, 0.452, 33);
  const r = (c: AduTransferCell) => Math.log((c.observed + 0.5) / (c.estimated + 0.5)), u = (c: AduTransferCell) => s ** 2 / c.places + 1 / (c.observed + 0.5);
  // Borrower: T | data with each cell's variance sv + u; then + sv.
  const prec = 1 / tv + 1 / (sv + u(A)) + 1 / (sv + u(B)), mT = (prior.mean / tv + r(A) / (sv + u(A)) + r(B) / (sv + u(B))) / prec;
  const borrower = pooledAduTransfer("42", "urban", [A, B], prior, phi, s);
  assert.ok(Math.abs(borrower.mean - mT) < 1e-12 && Math.abs(borrower.sd - Math.sqrt(1 / prec + sv)) < 1e-12);
  // Evidence state A: prior from T | B, plus sv; combined with its own cell.
  const precB = 1 / tv + 1 / (sv + u(B)), mB = (prior.mean / tv + r(B) / (sv + u(B))) / precB, pv = 1 / precB + sv;
  const a = pooledAduTransfer("41", "urban", [A, B], prior, phi, s), w = pv / (pv + u(A));
  assert.ok(Math.abs(a.mean - (w * r(A) + (1 - w) * mB)) < 1e-12 && Math.abs(a.sd - Math.sqrt(w * u(A))) < 1e-12 && Math.abs(a.weight - w) < 1e-12);
  // A fixed prior (sigma0 = 0): evidence is ignored, draws are exp(mu0).
  const fixed = logMoments({ type: "fixed" }, 0.65), f = pooledAduTransfer("41", "urban", [A], fixed, phi, s);
  assert.ok(Math.abs(f.mean - Math.log(0.65)) < 1e-9 && f.weight === 0, `${f.mean} ${f.weight}`);
  assert.ok(Math.abs(transferDraws(f, Float64Array.from([0.65]), fixed)[0]! - 0.65) < 1e-9);
  // A cell with no ADUs is usable (0.5 added), and pulls down.
  const zero = pooledAduTransfer("41", "urban", [{ ...A, observed: 0 }], prior, phi, s);
  assert.ok(Number.isFinite(zero.mean) && zero.mean < prior.mean);
  // A state with a cell of one type borrows for the other type.
  assert.equal(pooledAduTransfer("41", "not urban", [A], prior, phi, s).source, "borrowed");
  // As-of runs use no cell.
  assert.deepEqual(admissibleCells([A, B], true), []);
  assert.deepEqual(admissibleCells([A, B], false), [A, B]);
});

test("E-100 review: a county type missing from transferByType throws instead of falling back", () => {
  assert.throws(() => run([row(undefined, 300)], { outsideCalibrationState: true, transferByType: { "not urban": new Float64Array(D).fill(1) } }), /no pooled transfer factor/);
});
