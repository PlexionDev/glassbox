/** ADU and fee benchmarks: invariants and hand-checkable cases. */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  shiftForConditions,
  adoptionIncrement,
  drawParameters,
  median,
  pinned,
  runMissingMiddleBenchmark,
  runParkingBenchmark,
  tornado,
  varianceShares,
  pencilAfterCostRatio,
  runAduBenchmark,
  aduSharesApply,
  normalizedAduShares,
  runFeeBenchmark,
  runTodBenchmark,
  localLawShare,
  type LocalAduLaw,
  type LocalAduTown,
  type AssumptionFile,
  type CountyContext,
} from "../../model/index.ts";
import { readFileSync } from "node:fs";
import { parse } from "yaml";

const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const D = 1000;
const years = [2027, 2028, 2029, 2030, 2031];
const params = drawParameters([scen], scen.parameters.map((p) => p.id), D, 11);
// ADU county noise (E-065) is on in production since its adoption (D-089 amendment, mean-1 form). These tests check the
// benchmark's mechanics without it; the noise test below switches it on explicitly.
params.delete("adu_place_noise_sd");
params.delete("adu_place_noise_mean_one");
const noisy = new Map(params);
noisy.set("adu_place_noise_sd", new Float64Array(D).fill(0.61));
const ref = { name: "Reference", medianGrossRent: 2000 };
const county = (over: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "1", name: "C", sfDetached: 100000, medianGrossRent: 1500, costScaler: 1, valuationPerUnit: 300000,
  medianValue: 250000, valuationMultiPerUnit: 200000, shareMultiUnit: 0.3, ...over,
});
// California calibration rows (D-057): 3 ADUs per 1,000 single-family homes a year, in a place like the test county.
const RATE = 3 / 1000;
const calibration = (["rural", "suburban", "urban"] as const).map((t) => ({ densityClass: t, permits: RATE * 100000, sfDetached: 100000, medianGrossRent: 2000, medianValue: 250000, costScaler: 1, treasury10y: 0.043 }));
const adu = (counties: CountyContext[]) => runAduBenchmark({ counties, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration });

test("ADU: a county identical to its California calibration places builds at their rate (after ramp and substitution)", () => {
  const like = county({ medianGrossRent: 2000, densityClass: "suburban" });
  const r = adu([like]);
  const ramp = params.get("adu_ramp_years")!;
  const sub = params.get("adu_substitution_share")!;
  // Same pencil odds as the calibration places ⇒ uptake × P = their observed rate; run it
  // through adoptionIncrement so lot depletion is accounted for identically.
  const d = 0;
  const expected = adoptionIncrement({
    eligibleLots: 100000, pPencil: 1, matureAnnualUptake: RATE, rampYears: ramp[d]!,
    demandAbsorption: 1, capacityLimiter: 1, substitutionShare: sub[d]!, netNewUnits: 1,
  }, 5)[4]!;
  assert.ok(r.state.total.p50 > 0);
  // Check one draw precisely through a single-draw run.
  const one = new Map([...params].map(([k, v]) => [k, v.slice(0, 1)]));
  const single = runAduBenchmark({ counties: [like], reference: ref, treasury10y: 0.043, years, draws: 1, params: one, minSqft: 600, calibration });
  assert.ok(Math.abs(single.state.byYear[4]!.p50 / expected - 1) < 1e-6, `${single.state.byYear[4]!.p50} vs ${expected}`);
  assert.ok(r.state.total.p10 <= r.state.total.p50 && r.state.total.p50 <= r.state.total.p90);
});

test("ADU invariants: no single-family lots ⇒ none; lower rent never adds; higher cost never adds", () => {
  assert.equal(adu([county({ sfDetached: 0 })]).state.total.p90, 0);
  const base = adu([county()]).state.total.p50;
  assert.ok(adu([county({ medianGrossRent: 1000 })]).state.total.p50 <= base);
  assert.ok(adu([county({ costScaler: 1.5 })]).state.total.p50 <= base);
});

test("ADU: counties sum to the state draw by draw (via totals of two identical counties)", () => {
  const one = adu([county()]);
  const two = adu([county({ geoid: "1" }), county({ geoid: "2" })]);
  for (let d = 0; d < D; d++) assert.ok(Math.abs(two.stateTotalDraws[d]! - 2 * one.stateTotalDraws[d]!) < 1e-6);
});

test("ADU county noise (E-065): wider county range, median about the same, independent counties, deterministic", () => {
  // Absent parameter (production today) = no noise; a zero spread = no noise either.
  const zero = new Map(params);
  zero.set("adu_place_noise_sd", new Float64Array(D));
  const run = (p: typeof params, counties: CountyContext[]) => runAduBenchmark({ counties, reference: ref, treasury10y: 0.043, years, draws: D, params: p, minSqft: 600, calibration, seed: 5 });
  const quiet = run(params, [county()]), loud = run(noisy, [county()]);
  const w = (r: typeof quiet) => Math.log(r.state.total.p90 / r.state.total.p10);
  // D-488: independent log noise of sd 0.61 adds its own P10 to P90 width (2 x 1.2816 x 0.61) in quadrature; the old fixed
  // "+1" held only while σ's draws sat high (median 0.89), which left the no-noise width small
  assert.ok(w(loud) > 0.9 * Math.hypot(w(quiet), 2 * 1.2816 * 0.61) && w(loud) > w(quiet) + 0.5, `log width ${w(quiet)} -> ${w(loud)}`);
  assert.ok(Math.abs(Math.log(loud.state.total.p50 / quiet.state.total.p50)) < 0.15, "median about unchanged");
  // Same seed and county = same draws; another county draws its own noise.
  const off = run(zero, [county()]);
  for (let d = 0; d < D; d++) assert.equal(off.stateTotalDraws[d], quiet.stateTotalDraws[d]);
  // Mean-1 form (E-065 secondary): county median falls by about exp(−s²/2), the mean stays about the same.
  const m1 = new Map(noisy);
  m1.set("adu_place_noise_mean_one", new Float64Array(D).fill(1));
  const meanOne = run(m1, [county()]);
  assert.ok(Math.abs(Math.log(meanOne.state.total.p50 / loud.state.total.p50) + 0.61 ** 2 / 2) < 0.03, "median shifted by −s²/2");
  const again = run(noisy, [county()]);
  for (let d = 0; d < D; d++) assert.equal(again.stateTotalDraws[d], loud.stateTotalDraws[d]);
  const two = run(noisy, [county({ geoid: "1" }), county({ geoid: "2" })]);
  let differ = 0;
  for (let d = 0; d < D; d++) if (Math.abs(two.countyTotalDraws![0]![d]! - two.countyTotalDraws![1]![d]!) > 1e-9) differ++;
  assert.ok(differ > D * 0.9, "counties draw independent noise");
  // Independent county terms: the state's relative width is narrower than one county's.
  const many = run(noisy, Array.from({ length: 20 }, (_, i) => county({ geoid: String(100 + i) })));
  assert.ok(w(many) < w(loud) * 0.7, `20 counties ${w(many)} vs one ${w(loud)}`);
});

test("fee: P after a cost cut — no cut changes nothing; any cut raises P", () => {
  assert.ok(Math.abs(pencilAfterCostRatio(0.4, 1, 0.3) - 0.4) < 1e-6);
  assert.ok(pencilAfterCostRatio(0.4, 1.05, 0.3) > 0.4);
  assert.equal(pencilAfterCostRatio(0, 1.5, 0.3), 0);
});

test("fee invariants: zero cut adds nothing; bigger cut never adds less; output ≥ 0", () => {
  const baseline = [[years.map(() => Float64Array.from({ length: D }, () => 1000))].flat()];
  const run = (cutShare: number) => runFeeBenchmark({ counties: [county()], baselineCountyYear: baseline, years, draws: D, params, feeBeforePerUnit: 50000, cutShare });
  assert.equal(run(0).state.total.p90, 0);
  const half = run(0.5), full = run(1);
  assert.ok(half.state.total.p10 >= 0);
  for (let d = 0; d < D; d++) assert.ok(full.stateTotalDraws[d]! >= half.stateTotalDraws[d]! - 1e-9);
});

test("fee: no baseline homes ⇒ no increment", () => {
  const zero = [years.map(() => new Float64Array(D))];
  const r = runFeeBenchmark({ counties: [county()], baselineCountyYear: zero, years, draws: D, params, feeBeforePerUnit: 50000, cutShare: 0.5 });
  assert.equal(r.state.total.p90, 0);
});

const portland = { name: "Ref", medianGrossRent: 1500, medianValue: 400000, costScaler: 1 };
const middle = (counties: CountyContext[], p = params) =>
  runMissingMiddleBenchmark({ counties, reference: portland, treasury10y: 0.043, years, draws: D, params: p, minUnits: 2, maxUnits: 6, feesPerHome: counties.map(() => p.get("fees_per_unit_pa_now")!) });

test("missing middle: a county like the reference without the parking requirement builds at the reference rate", () => {
  const noParking = pinned(params, "parking_spaces_required_per_unit", 0);
  const sameFees = pinned(pinned(noParking, "fees_per_unit_pa_now", 24000), "fees_per_unit_portland", 24000);
  const r = middle([county({ medianGrossRent: 1500, medianValue: 400000 })], sameFees);
  // Anchor P × uptake = Portland's homes per lot; net homes = (u−1)/u of gross.
  const one = new Map([...sameFees].map(([k, v]) => [k, v.slice(0, 1)]));
  const single = runMissingMiddleBenchmark({ counties: [county({ medianGrossRent: 1500, medianValue: 400000 })], reference: portland, treasury10y: 0.043, years, draws: 1, params: one, minUnits: 2, maxUnits: 6, feesPerHome: [one.get("fees_per_unit_pa_now")!] });
  const u = Math.round(one.get("mm_units_per_project")![0]!);
  const expected = adoptionIncrement({
    eligibleLots: 100000, pPencil: one.get("mm_share_penciling_portland")![0]!,
    matureAnnualUptake: one.get("mm_portland_rate_per_1000")![0]! / 1000 / u / one.get("mm_share_penciling_portland")![0]!,
    rampYears: one.get("mm_ramp_years")![0]!, demandAbsorption: 1, capacityLimiter: 1,
    substitutionShare: one.get("mm_substitution_share")![0]!, netNewUnits: u - 1,
  }, 5)[4]!;
  assert.ok(Math.abs(single.state.byYear[4]!.p50 / expected - 1) < 1e-6, `${single.state.byYear[4]!.p50} vs ${expected}`);
  assert.ok(r.state.total.p50 > 0);
});

test("missing middle invariants: parking requirements and land prices never add homes; no lots ⇒ none", () => {
  const base = middle([county()]).state.total.p50;
  assert.equal(middle([county({ sfDetached: 0 })]).state.total.p90, 0);
  assert.ok(middle([county({ medianValue: 600000 })]).state.total.p50 <= base);
  assert.ok(middle([county()], pinned(params, "parking_spaces_required_per_unit", 0)).state.total.p50 >= base);
});

test("parking invariants: more spaces dropped or costlier spaces never add less; no multi-home share ⇒ none", () => {
  const baseline = [years.map(() => Float64Array.from({ length: D }, () => 1000))];
  const run = (p: typeof params, over: Partial<CountyContext> = {}) =>
    runParkingBenchmark({ counties: [county(over)], baselineCountyYear: baseline, years, draws: D, params: p, feesPerHome: [p.get("fees_per_unit_pa_now")!] });
  const r = run(params);
  assert.ok(r.state.total.p10 >= 0);
  assert.equal(run(params, { shareMultiUnit: 0 }).state.total.p90, 0);
  assert.equal(run(pinned(params, "parking_share_dropped", 0)).state.total.p90, 0);
  const lo = run(pinned(params, "parking_share_dropped", 0.21));
  const hi = run(pinned(params, "parking_share_dropped", 0.4));
  for (let d = 0; d < D; d++) assert.ok(hi.stateTotalDraws[d]! >= lo.stateTotalDraws[d]! - 1e-9);
  // Spaces built anyway = required × (1 − dropped), reported for the challenge.
  assert.ok(r.spacesBuiltAnywayPerUnit.p50 < r.spacesRequiredPerUnit.p50);
});

test("sensitivity: tornado finds the parameter that drives a toy result; fixed parameters are skipped", () => {
  const toy = new Map([["a", Float64Array.from({ length: 500 }, (_, i) => i)], ["b", new Float64Array(500).fill(3)], ["c", Float64Array.from({ length: 500 }, (_, i) => (i * 7) % 500)]]);
  const bars = tornado((p) => median(p.get("a")!) * 10 + median(p.get("c")!), toy, ["a", "b", "c"]);
  assert.deepEqual(bars.map((b) => b.id), ["a", "c"]);
  assert.ok(bars[0]!.swing > bars[1]!.swing);
  const out = Float64Array.from({ length: 500 }, (_, i) => 2 * i + 1);
  const v = varianceShares(toy, out, ["a", "b", "c"]);
  assert.ok(Math.abs(v.shares[0]!.share - 1) < 1e-9 && v.shares[0]!.id === "a");
});

test("ADU current law (D-052): increment + current law alone = the full benchmark; stricter local rules leave more for the benchmark", () => {
  const c = [county({ renterShareDetached: 0.2 })];
  const full = adu(c).stateTotalDraws;
  const law = (owner: number, parking: number) => ({
    label: "test law", ownerOccupancyShare: new Float64Array(D).fill(owner), ownerRuleBlocks: params.get("adu_owner_rule_blocks_share")!,
    parkingShare: new Float64Array(D).fill(parking), parkingSpaceCost: params.get("adu_surface_parking_cost")!,
  });
  const run = (owner: number, parking: number) =>
    runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, currentLaw: law(owner, parking), calibration });
  const none = run(0, 0);
  assert.equal(none.state.total.p90, 0); // a law with no remaining rules leaves nothing to add
  const some = run(0.8, 0.8);
  let alone = 0, inc = 0, all = 0;
  for (let d = 0; d < D; d++) { inc += some.stateTotalDraws[d]!; all += full[d]!; }
  alone = all - inc;
  assert.ok(inc > 0 && alone > inc, "current law alone carries most of the benchmark output");
  assert.ok(run(1, 1).state.total.p50 > some.state.total.p50);
});

test("Local ADU rules town by town (W4, D-109): the town mix reduces to the state-law formula, and unknown lots take the default", () => {
  const f = (x: number) => new Float64Array(D).fill(x);
  const law = (unknown: number, partial = 0.5): LocalAduLaw => ({ label: "towns", towns: new Map(), partialCredit: f(partial), unknownInForce: f(unknown),
    ownerRuleBlocks: params.get("adu_owner_rule_blocks_share")!, parkingSpaceCost: params.get("adu_surface_parking_cost")! });
  const town = (over: Partial<LocalAduTown> = {}): LocalAduTown => ({ weight: 0.25, status: "adopted", ownerRequired: false, parkingSpaces: 0, renterShareDetached: 0.2, ...over });
  const pf = (k: number) => 1 - 0.1 * k; // a stand-in parking factor
  // No towns: every lot takes the unknown default (0 = the old county assumption).
  assert.equal(localLawShare(undefined, law(0), 0, pf), 0);
  assert.equal(localLawShare([], law(0.3), 0, pf), 0.3);
  // One adopted town with no rules covering all lots: everything is already allowed.
  assert.equal(localLawShare([town({ weight: 1 })], law(0.3), 0, pf), 1);
  // Not adopted contributes nothing; partial takes its credit; unknown lots take the default.
  const s = localLawShare([town({ status: "not_adopted" }), town({ status: "partial" }), town()], law(0.2, 0.4), 0, pf);
  assert.ok(Math.abs(s - (0.25 * 0.4 + 0.25 + 0.25 * 0.2)) < 1e-12);
  // Modifiers: the same terms as a state law (D-052) with share 1.
  const blocks = params.get("adu_owner_rule_blocks_share")![3]!;
  const m = localLawShare([town({ weight: 1, ownerRequired: true, parkingSpaces: 2 })], law(0), 3, pf);
  assert.ok(Math.abs(m - (1 - 0.2 * blocks) * pf(2)) < 1e-12);
  assert.throws(() => localLawShare([town({ weight: 0.7 }), town({ weight: 0.7 })], law(0), 0, pf), /sum to/);
  // In the benchmark: an all-adopted county with no rules leaves nothing to add; an empty mix with default 0 is the
  // full benchmark exactly; a state law and local rules are never combined.
  const c = [county({ renterShareDetached: 0.2 })];
  const full = adu(c).stateTotalDraws;
  const run = (l: LocalAduLaw) => runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, localLaw: l, calibration });
  assert.deepEqual(run(law(0)).stateTotalDraws, full);
  const all = law(0); (all.towns as Map<string, LocalAduTown[]>).set("1", [town({ weight: 1 })]);
  assert.equal(run(all).state.total.p90, 0);
  const strict = law(0); (strict.towns as Map<string, LocalAduTown[]>).set("1", [town({ weight: 1, ownerRequired: true, parkingSpaces: 1 })]);
  const r = run(strict);
  let inc = 0, tot = 0;
  for (let d = 0; d < D; d++) { inc += r.stateTotalDraws[d]!; tot += full[d]!; }
  assert.ok(inc > 0 && inc < tot, "rules a town keeps leave part of the benchmark to add");
  assert.ok(Math.abs(r.currentLawAlone!.p50 + r.state.total.p50 - adu(c).state.total.p50) / adu(c).state.total.p50 < 0.2);
  assert.throws(() => runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, localLaw: law(0), calibration,
    currentLaw: { label: "x", ownerOccupancyShare: f(0), ownerRuleBlocks: f(0), parkingShare: f(0), parkingSpaceCost: f(0) } }), /not combined/);
});

test("TOD market factor (D-053): 1 at the anchor, lower where rents are weaker or costs higher, never above 1", () => {
  const run = (c: CountyContext) => runTodBenchmark({ counties: [c], stationAreaHomes: [10000], years, draws: D, params, anchor: { medianGrossRent: 2000, costScaler: 1 } });
  const at = run(county({ medianGrossRent: 2000, costScaler: 1 }));
  assert.ok(at.marketFactor[0]!.p10 > 0.999 && at.marketFactor[0]!.p90 <= 1);
  const weak = run(county({ medianGrossRent: 1200, costScaler: 1 }));
  assert.ok(weak.marketFactor[0]!.p50 < 1 && weak.state.total.p50 < at.state.total.p50);
  assert.ok(run(county({ medianGrossRent: 2000, costScaler: 1.3 })).state.total.p50 < at.state.total.p50);
  assert.ok(run(county({ medianGrossRent: 4000, costScaler: 1 })).marketFactor[0]!.p90 <= 1);
});

test("Fee companion (D-054): per-county fees equal to the single figure give the same result; smaller fees, smaller effect", () => {
  const c = [county()];
  const base = [years.map(() => new Float64Array(D).fill(1000))];
  const run = (fee: number | Float64Array[]) => runFeeBenchmark({ counties: c, baselineCountyYear: base, years, draws: D, params, feeBeforePerUnit: fee, cutShare: 0.5 });
  assert.equal(run([new Float64Array(D).fill(50000)]).state.total.p50, run(50000).state.total.p50);
  assert.ok(run([new Float64Array(D).fill(6000)]).state.total.p50 < run(50000).state.total.p50 / 4);
});

test("ADU uptake by county type (D-057): each type uses its own California level", () => {
  const cal = [
    { densityClass: "rural" as const, permits: 50, sfDetached: 100000, medianGrossRent: 2000, medianValue: 250000, costScaler: 1, treasury10y: 0.043 },
    { densityClass: "urban" as const, permits: 500, sfDetached: 100000, medianGrossRent: 2000, medianValue: 250000, costScaler: 1, treasury10y: 0.043 },
  ];
  const run = (t: "rural" | "urban") => runAduBenchmark({ counties: [county({ medianGrossRent: 2000, densityClass: t })], reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration: cal });
  assert.ok(run("urban").state.total.p50 > 5 * run("rural").state.total.p50);
  assert.ok(run("rural").uptakeLevels.rural!.p50 < run("rural").uptakeLevels.urban!.p50);
});

test("ADU transfer factor (D-051): applies only outside California and lowers uptake", () => {
  const c = [county({ medianGrossRent: 2000, densityClass: "suburban" })];
  const run = (outside: boolean) => runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration, outsideCalibrationState: outside });
  const inCa = run(false).state.total.p50, outside = run(true).state.total.p50;
  assert.ok(outside < inCa && outside > 0.25 * inCa, `${outside} vs ${inCa}`);
});

test("ADU uptake scales with home value (E-011): pricier counties build more, equal values change nothing", () => {
  const run = (value: number) => adu([county({ medianGrossRent: 2000, densityClass: "suburban", medianValue: value })]).state.total.p50;
  const same = run(250000), dear = run(500000), cheap = run(125000);
  assert.ok(dear > same && same > cheap, `${cheap} < ${same} < ${dear}`);
  const beta = params.get("adu_uptake_home_value_elasticity")!;
  assert.ok(dear / same > 2 ** Math.min(...beta) * 0.7); // roughly 2^β, damped only by the uptake cap and ramp
});

test("Outside California the home-value term is relative to the state (E-017): scaling every value leaves the total", () => {
  const cs = (k: number) => [county({ geoid: "a", medianGrossRent: 2000, densityClass: "suburban", medianValue: 200000 * k }),
    county({ geoid: "b", medianGrossRent: 2000, densityClass: "suburban", medianValue: 400000 * k })];
  const run = (k: number) => runAduBenchmark({ counties: cs(k), reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration, outsideCalibrationState: true });
  const a = run(1), b = run(3);
  assert.ok(Math.abs(a.state.total.p50 - b.state.total.p50) < 1e-6 * a.state.total.p50 + 1e-9, `${a.state.total.p50} vs ${b.state.total.p50}`);
  assert.ok(a.counties[1]!.total.p50 > a.counties[0]!.total.p50); // the pricier county still builds more
});

test("E-045: reference share that pencils moves with absolute rates and costs; unchanged at today's", () => {
  assert.equal(shiftForConditions(0.4, 0.043, 0, 0.035, 1, 0.6), 0.4);
  const higherRates = shiftForConditions(0.4, 0.043, 0.057, 0.035, 1, 0.6);
  const lowerRates = shiftForConditions(0.4, 0.043, -0.023, 0.035, 1, 0.6);
  const dearer = shiftForConditions(0.4, 0.043, 0, 0.035, 1.2, 0.6);
  assert.ok(higherRates < 0.4 && lowerRates > 0.4 && dearer < 0.4, `${higherRates} ${lowerRates} ${dearer}`);
});

test("ADU prior rate (D-072): a prior equal to the calibration rate gives the same result; permits are then ignored; missing type fails", () => {
  const c = [county({ medianGrossRent: 2000, densityClass: "suburban" })];
  const prior = Object.fromEntries((["rural", "suburban", "urban"] as const).map((t) => [t, new Float64Array(D).fill(RATE)]));
  const fromPermits = adu(c).state.total.p50;
  const zeroed = calibration.map((o) => ({ ...o, permits: 0 }));
  const fromPrior = runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration: zeroed, priorRate: prior }).state.total.p50;
  assert.ok(Math.abs(fromPrior / fromPermits - 1) < 1e-9, `${fromPrior} vs ${fromPermits}`);
  assert.throws(() => runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration, priorRate: { urban: prior.urban! } }), /prior rate missing/);
});

test("Scenario results keep each county's five-year draws (city-level retrocasts): they sum to the state draws", () => {
  const r = adu([county(), county({ geoid: "2", sfDetached: 50000 })]);
  const sum = r.countyTotalDraws![0]!.map((x, d) => x + r.countyTotalDraws![1]![d]!);
  for (let d = 0; d < D; d += 97) assert.ok(Math.abs(sum[d]! - r.stateTotalDraws[d]!) < 1e-6);
});

test("ADU gross permits (D-072): net increment ÷ (1 − substitution) draw by draw; per-year state draws add to the total", () => {
  const r = adu([county(), county({ geoid: "2", sfDetached: 50000 })]);
  const sub = params.get("adu_substitution_share")!;
  for (let d = 0; d < D; d += 101) {
    let net = 0, gross = 0;
    for (let h = 0; h < years.length; h++) { net += r.stateYearDraws![h]![d]!; gross += r.grossStateYearDraws[h]![d]!; }
    assert.ok(Math.abs(net - r.stateTotalDraws[d]!) < 1e-6);
    assert.ok(Math.abs(gross * (1 - sub[d]!) - net) < 1e-6);
    assert.ok(gross >= net);
    let before = 0;
    for (let h = 0; h < years.length; h++) before += r.grossBeforeAbsorptionStateYearDraws[h]![d]!;
    assert.ok(before >= gross - 1e-9); // absorption ≤ 1
  }
});

test("ADU other-types variant (E-053): fitted on its permit share and lot share, it reproduces that share of the calibration rate", () => {
  const like = county({ medianGrossRent: 2000, densityClass: "suburban" });
  const one = (x: number) => new Float64Array(D).fill(x);
  const base = adu([like]).state.total.p50;
  const share = 0.3, lots = 0.5;
  const r = runAduBenchmark({ counties: [like], reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration,
    variant: { name: "test_type", sqft: one(600), costRatio: one(1), rentRatio: one(1), lotShare: one(lots), permitShare: one(share), needsYardRoom: true } });
  assert.equal(r.scenario, "test_type");
  // Same economics: level = share ÷ lots × the benchmark's, applied to lots × the lots ⇒ share × the benchmark (less depletion).
  assert.ok(Math.abs(r.state.total.p50 / base - share) < 0.02 * share + 1e-9, `${r.state.total.p50} vs ${share * base}`);
  // Different economics (smaller, cheaper, no yard room needed) still run and are calibrated the same way.
  const cheap = runAduBenchmark({ counties: [like], reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration,
    variant: { name: "cheap", sqft: one(450), costRatio: one(0.6), rentRatio: one(0.9), lotShare: one(lots), permitShare: one(share), needsYardRoom: false } });
  assert.ok(cheap.state.total.p50 > 0);
});

test("ADU type shares (E-054): all four or none as of a past date; normalised to one whole in every draw", () => {
  assert.equal(aduSharesApply(false, []), true);
  assert.equal(aduSharesApply(true, []), false);
  assert.equal(aduSharesApply(true, ["adu_detached_share_ca", "adu_types_share_garage", "adu_types_share_interior", "adu_types_share_attached"]), true);
  assert.throws(() => aduSharesApply(true, ["adu_types_share_garage", "adu_types_share_interior", "adu_types_share_attached"]), /all of them or none/);
  assert.throws(() => aduSharesApply(true, ["adu_detached_share_ca"]), /all of them or none/);
  const p = drawParameters([scen], scen.parameters.map((q) => q.id), 500, 3);
  const n = normalizedAduShares(p);
  for (let d = 0; d < 500; d += 37) {
    const t = n.adu_detached_share_ca[d]! + n.adu_types_share_garage[d]! + n.adu_types_share_interior[d]! + n.adu_types_share_attached[d]!;
    assert.ok(Math.abs(t - 1) < 1e-12);
  }
});

test("Missing middle gross units (Minneapolis case, D-072): increment × u ÷ ((u − 1)(1 − substitution)), per county and draw", () => {
  const one = new Map([...params].map(([k, v]) => [k, v.slice(0, 1)]));
  const c = county({ medianGrossRent: 2200, medianValue: 400000, densityClass: "urban" });
  const r = runMissingMiddleBenchmark({ counties: [c], reference: { name: "Ref", medianGrossRent: 2000, medianValue: 400000 }, treasury10y: 0.043, years, draws: 1, params: one, minUnits: 2, maxUnits: 3, feesPerHome: [one.get("fees_per_unit_pa_now")!] });
  const u = Math.min(3, Math.max(2, Math.round(one.get("mm_units_per_project")![0]!)));
  const s = one.get("mm_substitution_share")![0]!;
  const net = r.countyTotalDraws![0]![0]!;
  assert.ok(Math.abs(r.grossCountyTotalDraws[0]![0]! - (net * u) / ((u - 1) * (1 - s))) < 1e-9);
  assert.ok(r.grossCountyTotalDraws[0]![0]! >= net);
  assert.ok(Math.abs(r.grossNetOfSubstitutionCountyTotalDraws[0]![0]! - (net * u) / (u - 1)) < 1e-9);
});

test("ADU county weights (D-101): weighted gross = Σ weight × county gross draw by draw; absent unless asked; results unchanged", () => {
  const cs = [county(), county({ geoid: "2", sfDetached: 50000 })];
  const plain = adu(cs);
  assert.equal(plain.grossWeightedYearDraws, undefined);
  const run = (w: [string, number][]) => runAduBenchmark({ counties: cs, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration, countyWeights: new Map(w) });
  const one = run([["1", 1]]), both = run([["1", 1], ["2", 1]]), part = run([["2", 0.25]]);
  assert.deepEqual(both.stateTotalDraws, plain.stateTotalDraws); // weights change no other output
  const a = run([["2", 1]]);
  for (let h = 0; h < years.length; h++) for (let d = 0; d < D; d += 89) {
    assert.ok(Math.abs(both.grossWeightedYearDraws![h]![d]! - plain.grossStateYearDraws[h]![d]!) < 1e-9); // all weights 1 = the state
    assert.ok(Math.abs(one.grossWeightedYearDraws![h]![d]! + a.grossWeightedYearDraws![h]![d]! - plain.grossStateYearDraws[h]![d]!) < 1e-9);
    assert.ok(Math.abs(part.grossWeightedYearDraws![h]![d]! - 0.25 * a.grossWeightedYearDraws![h]![d]!) < 1e-9);
  }
  assert.throws(() => run([["9", 0.5]]), /not in the run/);
});

test("ADU countyApproval (E-080): neutral values change nothing; a cost or premium cut never lowers ADUs; calibration levels untouched", () => {
  const c = [county({ medianGrossRent: 1500 })];
  const base = adu(c);
  const withCA = (costFactor: number, premiumCut: number) => runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, calibration,
    countyApproval: { costFactor: new Float64Array(D).fill(costFactor), premiumCut: new Float64Array(D).fill(premiumCut) } });
  const neutral = withCA(1, 0);
  assert.deepEqual(neutral.stateTotalDraws, base.stateTotalDraws);
  const cut = withCA(0.995, 0.002);
  for (let d = 0; d < D; d++) assert.ok(cut.stateTotalDraws[d]! >= base.stateTotalDraws[d]! - 1e-9);
  assert.ok(cut.state.total.p50 > base.state.total.p50);
  // The uptake levels are fitted on the California rows only: the clock leaves them as they are.
  assert.deepEqual(cut.uptakeLevels, base.uptakeLevels);
});

test("ADU covered draws (E-083): absent unless asked; = the full benchmark (increment + current law alone); a clock never lowers them", () => {
  const c = [county({ medianGrossRent: 1500, renterShareDetached: 0.2 })];
  const full = adu(c);
  assert.equal(full.coveredCountyYearDraws, undefined);
  const law = { label: "test law", ownerOccupancyShare: new Float64Array(D).fill(0.8), ownerRuleBlocks: params.get("adu_owner_rule_blocks_share")!,
    parkingShare: new Float64Array(D).fill(0.8), parkingSpaceCost: params.get("adu_surface_parking_cost")! };
  const run = (extra: { countyApproval?: { costFactor: Float64Array; premiumCut: Float64Array }; reportCovered?: boolean } = {}) =>
    runAduBenchmark({ counties: c, reference: ref, treasury10y: 0.043, years, draws: D, params, minSqft: 600, currentLaw: law, calibration, ...extra });
  const plain = run(), withCov = run({ reportCovered: true });
  assert.deepEqual(withCov.stateTotalDraws, plain.stateTotalDraws); // asking for them changes no other output
  for (let h = 0; h < years.length; h++) for (let d = 0; d < D; d += 53) {
    // Under a law the covered ADUs are the whole benchmark; the increment is the part the law does not already produce.
    assert.ok(Math.abs(withCov.coveredCountyYearDraws![0]![h]![d]! - full.countyYearDraws![0]![h]![d]!) <= 1e-9 * Math.max(1, full.countyYearDraws![0]![h]![d]!));
    assert.ok(withCov.coveredCountyYearDraws![0]![h]![d]! >= withCov.countyYearDraws![0]![h]![d]! - 1e-12);
  }
  const ca = { costFactor: new Float64Array(D).fill(0.995), premiumCut: new Float64Array(D).fill(0.002) };
  const clock = run({ countyApproval: ca, reportCovered: true });
  for (let d = 0; d < D; d++) {
    let a = 0, b = 0, na = 0, nb = 0;
    for (let h = 0; h < years.length; h++) {
      a += clock.coveredCountyYearDraws![0]![h]![d]!; b += withCov.coveredCountyYearDraws![0]![h]![d]!;
      na += clock.countyYearDraws![0]![h]![d]!; nb += withCov.countyYearDraws![0]![h]![d]!;
    }
    assert.ok(a >= b - 1e-9, "the clock never lowers the covered ADUs");
    assert.ok(a - b >= na - nb - 1e-9, "covered increment ≥ newly-allowed increment: the clock also speeds current-law ADUs");
  }
  assert.deepEqual(clock.uptakeLevels, plain.uptakeLevels); // California calibration rows untouched
});
