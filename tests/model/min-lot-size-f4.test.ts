/**
 * F4 lever min_lot_size (levers/f4/levers_f4.yaml, docs/F4-LEVER-DESIGN.md 4.4; D-373, D-380): the Pennsylvania
 * what-if caps run through runLotSizeCap with the existing lsc_ parameters. Checks: the four statute rows and their
 * results are unchanged; "none" (official) is current law; a smaller cap never gives fewer homes; splits never exceed
 * the lots at least twice the cap; homes per split lot stay within 2 to 4; binding share 0 gives no splits; the
 * disclosure, bias and comparison equal the register's.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { LOT_SHARE_IDS, LOT_SIZE_CAP_VARIANTS, MIN_LOT_SIZE_LEVER, assertNestedLotShares, drawNestedLotShares, drawParameters, sample, type AssumptionFile, minLotSizeVariant, runLotSizeCap, splitShareId, tracing, type CountyContext, type Draws, type LotSizeCapTerms, type LotSizeCapVariant, type MinLotSizeSetting } from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
const years = [2027, 2028, 2029, 2030, 2031];
// Production (non-lever) inputs the lever reads, at fixed test values.
const SHARED: Record<string, number | number[]> = {
  soft_cost_share: 0.2, opex_vacancy_share: 0.32, risk_premium_small_builder: 0.035, construction_rate_spread: 0.03, yield_dispersion: [0.35, 0.57, 1, 2],
  parking_cost_per_space: 5000, land_share_of_cost: 0.2, share_penciling_now: 0.45,
};
const toDraws = (o: Record<string, number | number[]>): Draws => new Map(Object.entries(o).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
// Test inputs (physically nested lot shares: share of lots >= 6,000 >= 10,000 >= 20,000 sq ft in every class).
const TEST: Record<string, number | number[]> = {
  lsc_split_rate_z: 0, lsc_us_median_value: 330000,
  lsc_share_penciling_split: [0.02, 0.08, 0.12, 0.2], lsc_houston_homes_per_split_lot: 2.6,
  lsc_homes_per_split_lot: 3.4, lsc_binding_share: [0.25, 0.5, 0.6, 0.75], lsc_ramp_years: [2, 3, 4, 6],
  lsc_substitution_share: 0.15, lsc_hard_cost_per_home: 240000, lsc_rent_to_median_ratio: 1.6, lsc_land_to_median_value: 1,
  lsc_share_ge_6000_rural: 0.89, lsc_share_ge_6000_suburban: 0.86, lsc_share_ge_6000_urban: 0.69, lsc_share_ge_10000_rural: 0.72, lsc_share_ge_10000_suburban: 0.65,
  lsc_share_ge_10000_urban: 0.41, lsc_share_ge_20000_rural: 0.53, lsc_share_ge_20000_suburban: 0.43, lsc_share_ge_20000_urban: 0.23,
  lsc_sewered_share_urban: 0.95, lsc_sewered_share_suburban: 0.7, lsc_sewered_share_rural: 0.2, lsc_me_growth_area_share: 0.65,
  lsc_id_city_share_urban: 0.95, lsc_id_city_share_suburban: 0.55, lsc_id_city_share_rural: 0.1,
  lsc_greenfield_share_of_1unit: 0.5, lsc_new_lot_sqft_now: [6000, 9000, 12000, 15000], lsc_lot_shrink_take: 0.35, lsc_ks_share_under_2500: 0.55,
  ...SHARED,
};
const mk = (geoid: string, densityClass: "urban" | "suburban" | "rural", medianValue: number, rent: number): CountyContext => ({
  geoid, name: geoid, sfDetached: 100000, medianGrossRent: rent, costScaler: 1, valuationPerUnit: 0, medianValue, valuationMultiPerUnit: 0, shareMultiUnit: 0.2,
  densityClass, absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]),
});
const COUNTIES = [mk("00001", "suburban", 230000, 1100), mk("00002", "urban", 410000, 1600), mk("00003", "rural", 150000, 800)];
const MU = [0.5, 3, 8, 15].map((r) => Math.log(r / 3));
const prior = (cs: CountyContext[], mu = MU, sigma = 0.4) => new Map(cs.map((x) => [x.geoid, { mu: Float64Array.from(mu), sigma: fill(sigma) }]));
const run = (variant: LotSizeCapVariant, p: Draws = toDraws(TEST), opts: { terms?: LotSizeCapTerms; cs?: CountyContext[]; mu?: number[] } = {}) => {
  const cs = opts.cs ?? COUNTIES;
  return runLotSizeCap({ counties: cs, feesPerHome: cs.map(() => fill(8000)), baselineCountyYear: cs.map(() => years.map(() => fill(1000))), variant, terms: opts.terms,
    years, draws: D, params: p, treasury10y: 0.043, placeShare: new Map([["00002", 0.4]]), splitPrior: prior(cs, opts.mu) });
};
const CAPS = [3000, 5000, 10000] as const;
const paRow = (cap: (typeof CAPS)[number]) => minLotSizeVariant(cap)!;

test("the four statute rows are unchanged in terms and, for given draws, in every result (values recorded before the Pennsylvania rows were added)", () => {
  const frozen = {
    tx_sb15: { label: "Texas SB 15-style: lots up to 3,000 sq ft on new unplatted tracts of 5+ acres zoned single-family, in cities over 150,000 in counties over 300,000", register: ["TX-SB15-2025"], split: [], subdivision: [{ capSqft: 3000, coverage: "covered_places" }], smallHomesOnly: false },
    me_ld1829: { label: "Maine LD 1829 as amended by P.L. 2026 c. 733: 5,000 sq ft on sewered lots in growth areas, 10,000 sq ft on sewered lots outside them", register: ["ME-LD1829-2025"], split: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }], subdivision: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }], smallHomesOnly: false },
    ks_sb418: { label: "Kansas SB 418 (by-right housing development act) New Sec. 3: 3,000 sq ft lots for new single-family homes under 2,500 sq ft, all political subdivisions", register: ["KS-SB418-2026"], split: [{ capSqft: 3000, coverage: "sewered" }], subdivision: [{ capSqft: 3000, coverage: "sewered" }], smallHomesOnly: true },
    id_s1352: { label: "Idaho S 1352: lots up to 1,500 sq ft in starter-home subdivisions of 4+ acres, in cities over 10,000", register: ["ID-S1352-2026"], split: [], subdivision: [{ capSqft: 1500, coverage: "id_cities" }], smallHomesOnly: false },
  };
  // State totals per draw from the code before this change (same inputs; scratch run at origin/f5/build a6e01dda).
  const before: Record<keyof typeof frozen, number[]> = {
    tx_sb15: [38.85920699493544, 37.91280144900521, 23.97597947885584, 10.154641591160019],
    me_ld1829: [54.84600610970868, 309.31326193421125, 799.8378130237938, 1398.503812404877],
    ks_sb418: [126.29716502040998, 486.4110793430986, 1286.9779356676124, 2302.879169102205],
    id_s1352: [235.53146173391343, 190.85332210917431, 112.44831188338215, 45.873518467083585],
  };
  for (const v of Object.keys(frozen) as (keyof typeof frozen)[]) {
    assert.deepEqual(LOT_SIZE_CAP_VARIANTS[v], frozen[v], v);
    assert.deepEqual(Array.from(run(v).stateTotalDraws), before[v], v);
  }
  // Only the three Pennsylvania rows were added, and none of them claims a statute.
  assert.deepEqual(Object.keys(LOT_SIZE_CAP_VARIANTS), ["tx_sb15", "me_ld1829", "ks_sb418", "id_s1352", "pa_cap_3000", "pa_cap_5000", "pa_cap_10000"]);
  for (const c of CAPS) assert.equal(LOT_SIZE_CAP_VARIANTS[paRow(c)].register.length, 0);
});

test("settings match the register; 'none' (official) runs nothing, and a cap row with no tiers adds zero homes (current law)", () => {
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; settings: { official: unknown; values: unknown[] } }[] };
  const r = reg.levers.find((l) => l.id === "min_lot_size")!;
  assert.deepEqual(MIN_LOT_SIZE_LEVER.settings, r.settings.values);
  assert.equal(MIN_LOT_SIZE_LEVER.official, r.settings.official);
  assert.equal(minLotSizeVariant("none"), null);
  assert.throws(() => minLotSizeVariant(4000 as MinLotSizeSetting));
  const nothing = run("pa_cap_3000", toDraws(TEST), { terms: { ...LOT_SIZE_CAP_VARIANTS.pa_cap_3000, split: [], subdivision: [] } });
  for (const cy of nothing.countyYearDraws!) for (const yd of cy) for (const x of yd) assert.equal(x, 0);
  // Each cap names its own row, with the cap in both channels on sewered lots and no size condition.
  for (const c of CAPS) {
    const t = LOT_SIZE_CAP_VARIANTS[paRow(c)];
    assert.deepEqual(t.split, [{ capSqft: c, coverage: "sewered" }]);
    assert.deepEqual(t.subdivision, [{ capSqft: c, coverage: "sewered" }]);
    assert.equal(t.smallHomesOnly, false);
  }
});

test("a smaller cap never gives fewer homes, in every county, year, draw and channel (test inputs and the lever file's central values)", () => {
  const y = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as { parameters: { id: string; value: number }[] };
  const central = toDraws({ ...Object.fromEntries(y.parameters.map((q) => [q.id, q.value])), ...SHARED });
  for (const p of [toDraws(TEST), central]) {
    const r = CAPS.map((c) => run(paRow(c), p));
    for (let k = 1; k < CAPS.length; k++) {
      const small = r[k - 1]!, large = r[k]!;
      for (const ch of ["split", "subdivision"] as const) for (let i = 0; i < COUNTIES.length; i++) for (let h = 0; h < years.length; h++) for (let d = 0; d < D; d++)
        assert.ok(small[ch].countyYearDraws![i]![h]![d]! >= large[ch].countyYearDraws![i]![h]![d]! - 1e-9, `${ch} ${CAPS[k - 1]} vs ${CAPS[k]} county ${i} year ${h} draw ${d}`);
      for (let d = 0; d < D; d++) assert.ok(small.stateTotalDraws[d]! >= large.stateTotalDraws[d]! - 1e-9);
      assert.ok(small.state.total.p50 > large.state.total.p50, `${CAPS[k - 1]} adds more than ${CAPS[k]} at the median`);
    }
  }
});

test("splits never exceed the lots at least twice the cap; homes per split lot stay within 2 to 4", () => {
  for (const c of CAPS) for (const uRaw of [1, 2.6, 3.4, 9]) {
    // A very high split rate empties the eligible lots, the hardest case for the bound.
    const p = toDraws({ ...TEST, lsc_homes_per_split_lot: uRaw, lsc_binding_share: 1 });
    const r = run(paRow(c), p, { mu: [9, 9, 9, 9] });
    const u = Math.min(4, Math.max(2, Math.round(uRaw)));
    COUNTIES.forEach((cty, i) => {
      for (let d = 0; d < D; d++) {
        const net = r.split.countyYearDraws![i]!.reduce((s, yd) => s + yd[d]!, 0);
        const lotsTwiceCap = cty.sfDetached * p.get(splitShareId(c, cty.densityClass!))![d]!;
        if (net === 0) continue;
        // Gross homes net of substitution over the increment = u / (u - 1): u in [2, 4] puts it in [4/3, 2].
        const ratio = r.splitGrossNetOfSubstitutionCountyTotalDraws[i]![d]! / net;
        assert.ok(Math.abs(ratio - u / (u - 1)) < 1e-9 && ratio >= 4 / 3 - 1e-12 && ratio <= 2 + 1e-12, `homes per split lot ${uRaw}`);
        const splits = net / ((u - 1) * (1 - 0.15));
        assert.ok(splits <= lotsTwiceCap * (1 + 1e-12), `cap ${c} county ${i} draw ${d}: ${splits} splits > ${lotsTwiceCap} lots`);
      }
    });
    assert.ok(r.eligibleLotsTotal.p90 <= COUNTIES.reduce((s, cty) => s + cty.sfDetached * Math.max(...p.get(splitShareId(c, cty.densityClass!))!), 0));
  }
});

test("binding share 0 gives no split homes and no eligible lots; the subdivision channel (no binding share) is unchanged", () => {
  for (const c of CAPS) {
    const zero = run(paRow(c), toDraws({ ...TEST, lsc_binding_share: 0 })), base = run(paRow(c));
    assert.equal(zero.split.state.total.p90, 0);
    assert.equal(zero.eligibleLotsTotal.p90, 0);
    assert.deepEqual(Array.from(zero.subdivision.stateTotalDraws), Array.from(base.subdivision.stateTotalDraws));
    assert.ok(base.split.state.total.p50 > 0);
  }
});

test("the rows read only existing lever and production parameters (no duplicate inputs)", () => {
  const y = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as { parameters: { id: string }[] };
  const lever = new Set(y.parameters.map((q) => q.id));
  for (const c of CAPS) {
    const t = tracing(toDraws(TEST));
    run(paRow(c), t.draws);
    for (const id of t.read) assert.ok(lever.has(id) || id in SHARED, `${id} is neither in the lever file nor a production input`);
    for (const id of t.read) if (id.startsWith("lsc_")) assert.ok(lever.has(id), id);
  }
});

test("disclosure, bias and comparison equal the register's; the Houston overlay and split-prior parameters exist and are named", () => {
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; inputs: { id: string; source: string }[]; checks: { published_comparison: string }; disclosure: { limit: string; bias: string; bias_reason: string } }[] };
  const r = reg.levers.find((l) => l.id === "min_lot_size")!;
  assert.equal(MIN_LOT_SIZE_LEVER.disclosure, r.disclosure.limit);
  assert.equal(MIN_LOT_SIZE_LEVER.bias, r.disclosure.bias);
  assert.equal(MIN_LOT_SIZE_LEVER.biasReason, r.disclosure.bias_reason);
  assert.equal(MIN_LOT_SIZE_LEVER.comparison, r.checks.published_comparison);
  assert.equal(MIN_LOT_SIZE_LEVER.houstonOverlayParameters.length, 6);
  const y = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as { parameters: { id: string }[] };
  const ids = new Set(y.parameters.map((q) => q.id));
  const source = r.inputs.find((q) => q.id === "lot_size_caps_yaml")!.source;
  for (const id of [...MIN_LOT_SIZE_LEVER.houstonOverlayParameters, ...MIN_LOT_SIZE_LEVER.splitPriorParameters]) {
    assert.ok(ids.has(id), `${id} not in the lever file`);
    assert.ok(source.includes(id), `${id} not named in the register`);
  }
  for (const id of MIN_LOT_SIZE_LEVER.splitPriorParameters) assert.ok(MIN_LOT_SIZE_LEVER.disclosure.includes(id), `${id} not in the disclosure`);
});

test("D-380 rulings: within each density class the three lot shares share one quantile per draw, so the nesting holds in every draw; classes are independent", () => {
  const file = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as AssumptionFile;
  const q = (id: string, u: number) => { const p = file.parameters.find((x) => x.id === id)!; return sample(p.distribution, p.value, () => u); };
  for (const cls of ["rural", "suburban", "urban"]) for (let k = 0; k <= 10000; k++) {
    const u = k / 10000;
    assert.ok(q(`lsc_share_ge_6000_${cls}`, u) >= q(`lsc_share_ge_10000_${cls}`, u) && q(`lsc_share_ge_10000_${cls}`, u) >= q(`lsc_share_ge_20000_${cls}`, u), `${cls} u = ${u}`);
  }
  const N = 5000;
  const a = drawNestedLotShares(file, N, 42), b = drawNestedLotShares(file, N, 42);
  assert.deepEqual([...a.keys()].sort(), [...LOT_SHARE_IDS].sort());
  for (const id of LOT_SHARE_IDS) assert.deepEqual(Array.from(a.get(id)!), Array.from(b.get(id)!));
  for (const cls of ["rural", "suburban", "urban"]) for (let d = 0; d < N; d++)
    assert.ok(a.get(`lsc_share_ge_6000_${cls}`)![d]! >= a.get(`lsc_share_ge_10000_${cls}`)![d]! && a.get(`lsc_share_ge_10000_${cls}`)![d]! >= a.get(`lsc_share_ge_20000_${cls}`)![d]!);
  assert.doesNotThrow(() => assertNestedLotShares(a));
  // One stream per class: the classes' quantiles differ (no cross-class correlation by construction).
  const cdf = (id: string, x: number) => { const p = file.parameters.find((y) => y.id === id)!.distribution as { min: number; mode: number; max: number };
    return x <= p.mode ? (x - p.min) ** 2 / ((p.max - p.min) * (p.mode - p.min)) : 1 - (p.max - x) ** 2 / ((p.max - p.min) * (p.max - p.mode)); };
  const uOf = (cls: string) => Array.from(a.get(`lsc_share_ge_6000_${cls}`)!, (x) => cdf(`lsc_share_ge_6000_${cls}`, x));
  const [ur, us, uu] = ["rural", "suburban", "urban"].map(uOf);
  const corr = (x: number[], y: number[]) => { const mx = x.reduce((p, v) => p + v, 0) / x.length, my = y.reduce((p, v) => p + v, 0) / y.length;
    let sxy = 0, sxx = 0, syy = 0; for (let d = 0; d < x.length; d++) { sxy += (x[d]! - mx) * (y[d]! - my); sxx += (x[d]! - mx) ** 2; syy += (y[d]! - my) ** 2; } return sxy / Math.sqrt(sxx * syy); };
  for (const [x, y] of [[ur, us], [ur, uu], [us, uu]] as const) assert.ok(Math.abs(corr(x!, y!)) < 0.06, "classes must not share a quantile");
});

test("D-380 ruling: each nested share's empirical quantiles match its own triangular distribution's quantiles", () => {
  const file = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as AssumptionFile;
  const N = 20000;
  const a = drawNestedLotShares(file, N, 7);
  for (const id of LOT_SHARE_IDS) {
    const p = file.parameters.find((x) => x.id === id)!;
    assert.equal(p.distribution.type, "triangular");
    const sorted = Array.from(a.get(id)!).sort((x, y) => x - y);
    for (const pr of [0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95]) {
      const want = sample(p.distribution, p.value, () => pr);
      const got = sorted[Math.floor(pr * N)]!;
      const { min, max } = p.distribution as { min: number; max: number };
      assert.ok(Math.abs(got - want) < 0.01 * (max - min), `${id} p${pr * 100}: ${got} vs ${want}`);
    }
  }
});

test("D-380 ruling: lot shares that break the nesting within a class are refused (a bad pin, or the old independent streams)", () => {
  const file = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as AssumptionFile;
  const N = 2000;
  const nested = drawNestedLotShares(file, N, 42);
  const pinned = new Map(nested); pinned.set("lsc_share_ge_10000_suburban", new Float64Array(N).fill(0.855)); // the 10,000 share's maximum
  assert.throws(() => assertNestedLotShares(pinned), /not nested for suburban/);
  assert.throws(() => run("pa_cap_5000", new Map([...toDraws(TEST), ["lsc_share_ge_20000_urban", fill(0.5)]])), /not nested for urban/);
  const independent = drawParameters([file], LOT_SHARE_IDS, N, 42);
  assert.throws(() => assertNestedLotShares(independent), /not nested/);
});

test("D-380 ruling: on the lever file's real distributions a smaller cap gives fewer homes in no draw", () => {
  const file = parse(readFileSync("assumptions/levers/lot_size_caps.yaml", "utf8")) as AssumptionFile;
  const N = 2000, seed = 42;
  const shared = new Map(Object.entries(SHARED).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from({ length: N }, (_, d) => v[d % v.length]!) : new Float64Array(N).fill(v)]));
  const nested: Draws = new Map([...drawParameters([file], file.parameters.map((x) => x.id), N, seed), ...shared, ...drawNestedLotShares(file, N, seed)]);
  const cs = COUNTIES.map((c) => ({ ...c, absorptionDraws: undefined }));
  const r = CAPS.map((c) => runLotSizeCap({ counties: cs, feesPerHome: cs.map(() => new Float64Array(N).fill(8000)), baselineCountyYear: cs.map(() => years.map(() => new Float64Array(N).fill(1000))),
    variant: paRow(c), years, draws: N, params: nested, treasury10y: 0.043, splitPrior: new Map(cs.map((x) => [x.geoid, { mu: new Float64Array(N).fill(Math.log(2)), sigma: new Float64Array(N).fill(0.8) }])) }));
  let n = 0;
  for (let k = 1; k < CAPS.length; k++) {
    for (const ch of ["split", "subdivision"] as const) for (let i = 0; i < cs.length; i++) for (let d = 0; d < N; d++)
      if (r[k - 1]![ch].countyYearDraws![i]!.reduce((s, yd) => s + yd[d]!, 0) < r[k]![ch].countyYearDraws![i]!.reduce((s, yd) => s + yd[d]!, 0) - 1e-9) n++;
    for (let d = 0; d < N; d++) if (r[k - 1]!.stateTotalDraws[d]! < r[k]!.stateTotalDraws[d]! - 1e-9) n++;
  }
  assert.equal(n, 0);
});
