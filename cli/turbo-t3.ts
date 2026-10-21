/**
 * Turbocharger T3 runner (D-240, E-174): the validation registered in validation/turbo/t3_prereg.json, in its order:
 * nest-scale fit (leave-one-state-out, origin-safe), the pass-through test, the primary building-type mix back-test with
 * D-211 gates against persistence, the levels rate-response arm against the current model, the 2021→2023 rate check
 * against the builder rule, the no-apartments check, and four tuning retrocasts against the current model (Houston dropped: its county is locked).
 * Nothing here is read by production. Masked states are refused; sealed county-years, the locked demand counties and
 * the sealed cases are never read into a fit or score.
 * Output: validation/turbo/t3_results.json (summary, no masked state) and outputs/turbo/t3/rows.json (rows, git-ignored).
 * Usage:  node cli/turbo-t3.ts [--draws 100] [--only fit]   (needs outputs/turbo/t3/stable_2019_2023.json: tools/turbo_t3_stable.py)
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { drawParameters, get, makeRng, roomShareCentral } from "../model/index.ts";
import { isMasked, maskedStates } from "./no-inspection.ts";
import { assertAduTuningRows, loadAduLock } from "./adu-lock.ts";
import { dropSealed } from "./sealed.ts";
import { CELLS, evaluate, type Cell, type CountyInputs, type DrawInputs, type OptionId } from "../turbo/src/options.ts";
import { CHOICE_OPTIONS, capScale, growthQuantiles, type NestScales } from "../turbo/src/choice.ts";
import { loadT1Inputs, num, ownerHomesForCounty, ownerWantDraws, read, yamlFile } from "../turbo/src/t1-inputs.ts";
import { SCORED_TYPES, applyLogNoise, calibrate, clusteredMean, intervalScore80, keySeed, logError, noWorse, q7, remapK, unitsByType, type Alpha, type CellDraw, type ScoredType } from "../turbo/src/t3.ts";

const { values } = parseArgs({ options: { draws: { type: "string", default: "100" }, only: { type: "string" }, dry: { type: "boolean", default: false } } });
const PRE = JSON.parse(readFileSync("validation/turbo/t3_prereg.json", "utf8")) as {
  units: { folder: string; origin: number; states: string[] }[]; seed: number; pass_through_test: { origins: number[] } };
const DRAWS = Number(values.draws), SEED = PRE.seed, LAND_FILE = "data/frozen/fhfa_land/fhfa_land_county.parquet";
const S_GRID = [0.1, 0.2, 0.4], L_GRID = [0.5, 0.75, 1.0], GRID = S_GRID.flatMap((s) => L_GRID.map((l) => ({ s, l })));
const K_ARMS = [0.5, 0.75, 1.0];
const LAST_OUTCOME = 2025, MIN_PRIOR = 10, THIN = 20, NOISE_PICKS = 20;
const SIZE = (prior: number) => (prior < 50 ? "under_50" : prior < 500 ? "50_499" : "500_plus");
const BAND = (perYear: number) => (perYear < 2 ? "lt2" : perYear < 20 ? "2_20" : "ge20");
const ALLOWED = (o: OptionId) => o !== "adu" && o !== "units_5_19" && o !== "units_20p"; // registered back-test choice set
const u14 = (r: Record<string, unknown>) => (num(r.units_1) || 0) + (num(r.units_2) || 0) + (num(r.units_34) || 0);
const typeVal = (r: Record<string, unknown>, t: ScoredType | "t14" | "u5p") =>
  t === "t14" ? u14(r) : num(r[t === "u1" ? "units_1" : t === "u2" ? "units_2" : t === "u34" ? "units_34" : "units_5p"]) || 0;
const median = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? q7(s, 0.5) : NaN; };

for (const u of PRE.units) for (const st of u.states) if (isMasked(st)) throw new Error(`unit ${u.folder}: masked state ${st} (D-157)`);

// --- shared tables: outcomes (processed BPS), locked demand counties, Treasury path
const masked = new Set(maskedStates().map((m) => m.fips));
const locked = new Set((JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> }).locked.demand ?? []);
type PRow = Record<string, unknown> & { geoid: string; year: number };
const allPermits = dropSealed((await read<Record<string, unknown>>("data/processed", "permits_county_annual"))
  .map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }) as PRow)
  .filter((r) => !masked.has(r.geoid.slice(0, 2)) && !locked.has(r.geoid))).rows;
const byCounty = new Map<string, Map<number, PRow>>();
for (const r of allPermits) { if (!byCounty.has(r.geoid)) byCounty.set(r.geoid, new Map()); byCounty.get(r.geoid)!.set(r.year, r); }
const sumYears = (g: string, ys: number[], t: ScoredType | "t14" | "u5p"): number | null => {
  const m = byCounty.get(g); if (!m) return null;
  let s = 0; for (const y of ys) { const r = m.get(y); if (!r) return null; s += typeVal(r, t); } return s;
};
const treasury = new Map((await read<{ year: number; ust_10y_pct: number; partial_year: boolean }>("data/processed", "treasury_yields_annual"))
  .filter((r) => !r.partial_year).map((r) => [Number(r.year), Number(r.ust_10y_pct) / 100]));
const hpi = new Map<string, Map<number, number>>();
for (const r of await read<{ geoid: string; year: number; hpi: number | null }>("data/processed", "hpi_county_annual")) {
  if (r.hpi == null) continue; const g = String(r.geoid); if (!hpi.has(g)) hpi.set(g, new Map()); hpi.get(g)!.set(Number(r.year), Number(r.hpi));
}
const range = (a: number, b: number) => Array.from({ length: Math.max(0, b - a + 1) }, (_, i) => a + i);

// --- persistence noise pools (registered): centred log errors of 3 × mean(o'-2..o') vs the o'+1..o'+3 sum
type NoiseRow = { state: string; o: number; t: ScoredType | "t14"; band: string; e: number };
const noiseCounty: NoiseRow[] = [], noiseState: { state: string; o: number; t: ScoredType | "t14"; e: number }[] = [];
for (let o = 2002; o + 3 <= LAST_OUTCOME; o++) {
  const st = new Map<string, Record<string, { p: number; a: number }>>();
  for (const g of byCounty.keys()) for (const t of [...SCORED_TYPES, "t14"] as const) {
    const pre = sumYears(g, range(o - 2, o), t), post = sumYears(g, range(o + 1, o + 3), t);
    if (pre === null || post === null) continue;
    noiseCounty.push({ state: g.slice(0, 2), o, t, band: BAND(pre / 3), e: logError(post, pre) });
    const s = st.get(g.slice(0, 2)) ?? {}; s[t] ??= { p: 0, a: 0 }; s[t]!.p += pre; s[t]!.a += post; st.set(g.slice(0, 2), s);
  }
  for (const [s, v] of st) for (const [t, x] of Object.entries(v)) noiseState.push({ state: s, o, t: t as ScoredType, e: logError(x.a, x.p) });
}
const centred = (xs: number[]) => { const s = xs.sort((a, b) => a - b); const m = s.length ? q7(s, 0.5) : 0; return s.map((x) => x - m); };
const poolCache = new Map<string, number[]>();
function countyNoise(state: string, origin: number, t: ScoredType | "t14", band: string): number[] {
  const k = `${state}|${origin}|${t}|${band}`;
  if (!poolCache.has(k)) poolCache.set(k, centred(noiseCounty.filter((r) => r.state !== state && r.o + 3 <= origin && r.t === t && r.band === band).map((r) => r.e)));
  return poolCache.get(k)!;
}
function stateNoise(state: string, origin: number, t: ScoredType | "t14"): number[] {
  const k = `S|${state}|${origin}|${t}`;
  if (!poolCache.has(k)) poolCache.set(k, centred(noiseState.filter((r) => r.state !== state && r.o + 3 <= origin && r.t === t).map((r) => r.e)));
  return poolCache.get(k)!;
}

// --- one unit (folder, state): inputs, lots, margins by year, per-county outputs
interface CountyOut {
  state: string; geoid: string; origin: number; cls: string; singleUnitShare: number; targets: Alpha; pre: Record<ScoredType | "t14", number>;
  ownerFloored: number; notConverged: number;
  /** [grid][year][type] → draws (types u1, u2, u34), years o+1.. */
  grid: Float32Array[][][]; origin14: Float32Array[]; years: number[];
  karm?: Record<string, Float32Array[][][]>; // k → [grid][year][type]
}

async function prepUnit(folder: string, state: string, origin: number) {
  const landScale = (g: string) => { const h = hpi.get(g); const a = h?.get(origin), b = h?.get(2023); return a && b ? a / b : NaN; };
  const stateLandScale = median([...hpi.keys()].filter((g) => g.startsWith(state)).map(landScale));
  const T1 = await loadT1Inputs({ state, draws: DRAWS, seed: SEED, shift: 0, dataDir: folder, landFile: LAND_FILE, excludeFromState: locked,
    landScale: (g) => { const x = landScale(g); return Number.isFinite(x) ? x : stateLandScale; } });
  if (T1.lastYear !== origin) throw new Error(`${folder}: last permit year ${T1.lastYear}, registered origin ${origin}`);
  const t2 = yamlFile("turbo/assumptions/t2_judgment.yaml");
  const P2 = drawParameters([t2], t2.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id), DRAWS, SEED + 2);
  const fixed2 = (id: string) => t2.parameters.find((p) => p.id === id)!.value;
  const lotRoom = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const growth = growthQuantiles(allPermits.filter((r) => r.year >= 2000 && r.year <= origin).map((r) => ({ geoid: r.geoid, year: r.year, u: u14(r) })), SIZE, fixed2("t2_capacity_percentile"), MIN_PRIOR);
  const pooled: Record<string, Record<ScoredType, number>> = {};
  for (const c of T1.counties) { if (locked.has(c.geoid)) continue; const p = (pooled[c.cls] ??= { u1: 0, u2: 0, u34: 0 }); for (const r of T1.recent.filter((x) => x.geoid === c.geoid)) for (const t of SCORED_TYPES) p[t] += typeVal(r, t); }
  return { T1, state, origin, subR: get(P2, "t2_subnest_lambda_ratio"), tauO: get(P2, "t2_turnover_occupied"), tauV: get(P2, "t2_turnover_vacant"), vRatio: get(P2, "t2_vacant_lots_per_sf_lot"),
    Lt: get(P2, "t2_latent_demand_tight"), Ll: get(P2, "t2_latent_demand_loose"), tight: fixed2("t2_tight_vacancy_rate"), rc: [...lotRoom, 0, 0].slice(0, 3) as [number, number, number],
    want: ownerWantDraws(T1.g, state), growth, pooled, acsBy: new Map(T1.acs.map((a) => [String(a.geoid), a])) };
}
type Unit = Awaited<ReturnType<typeof prepUnit>>;

/** A county's anchor, lots, caps and margin builders (null: no anchor). */
function prepCounty(U: Unit, c: Unit["T1"]["counties"][number]) {
  const a = U.acsBy.get(c.geoid)!;
  const sfLots = num(a.units_1_detached), yb = num(a.year_built_total);
  if (!(sfLots > 0) || !(yb > 0)) return null;
  const cr = U.T1.recent.filter((r) => r.geoid === c.geoid);
  if (cr.length !== 3) return null; // a sealed or missing origin year: no anchor
  const pre = { u1: 0, u2: 0, u34: 0, t14: 0 };
  for (const r of cr) { for (const t of SCORED_TYPES) pre[t] += typeVal(r, t); pre.t14 += u14(r); }
  const mean14 = pre.t14 / 3;
  const pool = U.pooled[c.cls]!, poolTot = pool.u1 + pool.u2 + pool.u34;
  const targets: Alpha = { u1: 0, u2: 0, u34: 0 };
  for (const t of SCORED_TYPES) targets[t] = pre[t] >= THIN || !(poolTot > 0) ? pre[t] / 3 : mean14 * pool[t] / poolTot;
  const pre1940 = num(a.built_1939_earlier) / yb;
  const b4049 = num(a.built_1940_1949);
  const pre1950 = Number.isFinite(b4049) ? (num(a.built_1939_earlier) + b4049) / yb : pre1940; // registered fallback
  const room = roomShareCentral(num(a.housing_units) / (U.T1.area.get(c.geoid) ?? NaN), pre1940, U.rc);
  const vac = (num(a.vacant_for_rent) + num(a.vacant_for_sale)) / (num(a.occupied) + num(a.vacant_for_rent) + num(a.vacant_for_sale));
  const L = vac < U.tight ? U.Lt : U.Ll;
  const prior = u14(cr.find((r) => r.year === U.origin)!);
  const capacity = Math.max(prior, MIN_PRIOR) * (1 + U.growth[SIZE(Math.max(prior, MIN_PRIOR))]!.q);
  const lotsOf = (cell: Cell, d: number) => (cell.lot === "room" ? room : 1 - room) * (cell.existing === "vacant" ? sfLots * U.vRatio[d]!
    : sfLots * (cell.existing === "occupied_pre1950" ? pre1950 : 1 - pre1950));
  const decide = CELLS.map((cell) => Float64Array.from({ length: DRAWS }, (_, d) => lotsOf(cell, d) * (cell.existing === "vacant" ? U.tauV[d]! : U.tauO[d]!)));
  const cin = (d: number) => ({ ...c.base, feePerUnit: c.fee[d]! }) as CountyInputs;
  const cellsAt = (ds: DrawInputs[], unitScale: Partial<Record<OptionId, number>> = {}): CellDraw[][] => ds.map((dd, d) => CELLS.map((cell, ci) => {
    const rs = CHOICE_OPTIONS.map((o) => evaluate(o, cell, cin(d), dd));
    return { deciding: decide[ci]![d]!, vacant: cell.existing === "vacant", margins: rs.map((r) => (r.feasible ? r.m : null)), units: rs.map((r, i) => r.units * (unitScale[CHOICE_OPTIONS[i]!] ?? 1)) };
  }));
  const ownerAt = (ds: DrawInputs[]) => ownerHomesForCounty(c, ds, U.want).homes;
  const cap = (d: number) => Math.min(mean14 * L[d]!, capacity);
  const lam = (l: number, d: number): NestScales => ({ keep: l, build: l, build_1_4: l * U.subR[d]!, build_5p: l * U.subR[d]! });
  const single = (num(a.units_1_detached) + num(a.units_1_attached)) / num(a.units_in_structure_total);
  return { pre, targets, cellsAt, ownerAt, cap, lam, single, sfLots };
}

/** Calibrate with the owner channel limited to vacant lots offered and not built on (T2): owner homes are subtracted
 *  from the 1-unit target; if the fitted vacant do-nothing lots are fewer, the limit is applied and the fit repeated. */
function calibrateWithOwner(cells: CellDraw[], targets: Alpha, owner: number, s: number, lam: NestScales, allowed: (o: OptionId) => boolean) {
  let own = owner;
  let cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  for (let it = 0; it < 20; it++) { // fixed point: own = min(owner, vacant lots left at the fitted constants)
    const lim = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree);
    if (Math.abs(lim - own) <= 1e-4 * Math.max(1, own)) break;
    own = lim;
    cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  }
  own = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree); // counted as the horizon counts it
  return { cal, own };
}

async function runUnit(folder: string, state: string, origin: number, centre: number, kArms: boolean): Promise<CountyOut[]> {
  const U = await prepUnit(folder, state, origin);
  const T0 = U.T1.T0, base = U.T1.draws;
  const years = range(origin + 1, Math.min(origin + 5, LAST_OUTCOME));
  const out: CountyOut[] = [];
  for (const c of U.T1.counties) {
    if (locked.has(c.geoid)) continue;
    const P = prepCounty(U, c);
    if (!P) { skipped.push(`${c.geoid}|${origin}`); continue; }
    const kSets: Record<string, (d: DrawInputs) => number> = { drawn: (d) => remapK(d.k, centre) };
    if (kArms) for (const k of K_ARMS) kSets[String(k)] = () => k;
    const res: CountyOut = { state, geoid: c.geoid, origin, cls: c.cls, singleUnitShare: P.single, targets: P.targets, pre: P.pre, ownerFloored: 0, notConverged: 0, grid: [], origin14: [], years };
    for (const [kname, kf] of Object.entries(kSets)) {
      const dsAt = (T: number) => base.map((d) => ({ ...d, k: kf(d), treasury: T, treasury0: T0 }));
      const originDs = dsAt(T0);
      const cells0 = P.cellsAt(originDs), own0 = P.ownerAt(originDs);
      const yearCells = years.map((y) => { const ds = dsAt(treasury.get(y)!); return { cells: P.cellsAt(ds), owner: P.ownerAt(ds) }; });
      const gridOut: Float32Array[][][] = [], o14: Float32Array[] = [];
      for (const { s, l } of GRID) {
        const perYear = years.map(() => SCORED_TYPES.map(() => new Float32Array(DRAWS)));
        const orig = new Float32Array(DRAWS);
        for (let d = 0; d < DRAWS; d++) {
          const lam = P.lam(l, d);
          const { cal, own } = calibrateWithOwner(cells0[d]!, P.targets, own0[d]!, s, lam, ALLOWED);
          if (P.targets.u1 - own <= 0.05 && kname === "drawn") res.ownerFloored++;
          if (!cal.converged && kname === "drawn") res.notConverged++;
          const u0 = unitsByType(cells0[d]!, cal.alpha, ALLOWED, s, lam);
          const t0 = u0.u1 + own + u0.u2 + u0.u34;
          orig[d] = t0 * capScale(t0, P.cap(d)); // capped as the horizon years are
          years.forEach((_, yi) => {
            const yc = yearCells[yi]!;
            const u = unitsByType(yc.cells[d]!, cal.alpha, ALLOWED, s, lam);
            const v = { u1: u.u1 + Math.min(yc.owner[d]!, u.vacantFree), u2: u.u2, u34: u.u34 };
            const k = capScale(v.u1 + v.u2 + v.u34, P.cap(d));
            SCORED_TYPES.forEach((t, ti) => { perYear[yi]![ti]![d] = v[t] * k; });
          });
        }
        gridOut.push(perYear); o14.push(orig);
      }
      if (kname === "drawn") { res.grid = gridOut; res.origin14 = o14; } else (res.karm ??= {})[kname] = gridOut;
    }
    out.push(res);
  }
  return out;
}

const skipped: string[] = []; // counties with no anchor (no single-family homes, or a sealed or missing origin year)
// --- run every unit
const t0 = Date.now();
if (values.dry) { // code check before registration: one small unit, origin calibration only, no outcome compared
  const rows = await runUnit("data/asof/nh_adu_2017", "33", 2015, 0.75, true);
  console.log(JSON.stringify({ counties: rows.length, owner_floored: rows.reduce((a, c) => a + c.ownerFloored, 0), not_converged: rows.reduce((a, c) => a + c.notConverged, 0),
    years: rows[0]?.years, origin_vs_target_first_county: rows[0] ? { origin14_median: median([...rows[0].origin14[4]!]), target14: rows[0].targets.u1 + rows[0].targets.u2 + rows[0].targets.u34 } : null }));
  process.exit(0);
}
const kOrigins = new Set(PRE.pass_through_test.origins);
let all: CountyOut[] = [];
for (const u of PRE.units) for (const st of u.states) {
  const rows = await runUnit(u.folder, st, u.origin, 0.75, kOrigins.has(u.origin));
  all = all.concat(rows);
  console.log(`  ${u.folder} ${st} o=${u.origin}: ${rows.length} counties (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
}

// --- helpers on stored draws
const sum3 = (c: CountyOut, gi: number, ti: number, arm?: string): Float64Array => {
  const src = arm ? c.karm![arm]![gi]! : c.grid[gi]!;
  const n = Math.min(3, c.years.length);
  return Float64Array.from({ length: DRAWS }, (_, d) => { let s = 0; for (let yi = 0; yi < n; yi++) s += src[yi]![ti]![d]!; return s; });
};
const sum14 = (c: CountyOut, gi: number, arm?: string) => { const a = sum3(c, gi, 0, arm), b = sum3(c, gi, 1, arm), e = sum3(c, gi, 2, arm); return a.map((x, i) => x + b[i]! + e[i]!); };
const actual3 = (c: CountyOut, t: ScoredType | "t14") => (c.years.length >= 3 ? sumYears(c.geoid, c.years.slice(0, 3), t) : null);

// --- 1. nest-scale fit, leave-one-state-out and origin-safe
const fitted = new Map<string, { gi: number; s: number; l: number; training_rows: number }>();
for (const key of new Set(all.map((c) => `${c.state}|${c.origin}`))) {
  const [st, oS] = key.split("|"); const o = Number(oS);
  const train = all.filter((c) => c.state !== st && c.origin + 3 <= o);
  if (!train.length) { fitted.set(key, { gi: GRID.findIndex((x) => x.s === 0.2 && x.l === 0.75), s: 0.2, l: 0.75, training_rows: 0 }); continue; }
  let best = { gi: -1, err: Infinity, n: 0 };
  GRID.forEach((_, gi) => {
    let e = 0, n = 0;
    for (const c of train) SCORED_TYPES.forEach((t, ti) => { const y = actual3(c, t); if (y === null) return; e += Math.abs(logError(y, median([...sum3(c, gi, ti)]))); n++; });
    if (n && e / n < best.err) best = { gi, err: e / n, n };
  });
  fitted.set(key, { gi: best.gi, s: GRID[best.gi]!.s, l: GRID[best.gi]!.l, training_rows: best.n });
}
const gOf = (c: CountyOut) => fitted.get(`${c.state}|${c.origin}`)!.gi;

// --- forecast quantiles (registered, amended before scoring): noise defined on log(y + 1) is applied as (x + 1) e^e − 1;
// each row draws its noise picks from its own seeded stream (common random numbers across arms)
type Q = { p10: number; p25: number; p50: number; p75: number; p90: number };
const qOf = (xs: number[]): Q => { xs.sort((a, b) => a - b); return { p10: q7(xs, 0.1), p25: q7(xs, 0.25), p50: q7(xs, 0.5), p75: q7(xs, 0.75), p90: q7(xs, 0.9) }; };
function layerQ(drawsArr: ArrayLike<number>, noise: number[], key: string): Q {
  if (!noise.length) return qOf(Array.from(drawsArr));
  const r = makeRng(keySeed(key));
  const xs: number[] = [];
  for (let d = 0; d < drawsArr.length; d++) for (let j = 0; j < NOISE_PICKS; j++) xs.push(applyLogNoise(drawsArr[d]!, noise[Math.floor(r() * noise.length)]!));
  return qOf(xs);
}
const persistQ = (p: number, noise: number[]): Q => noise.length
  ? { p10: applyLogNoise(p, q7(noise, 0.1)), p25: applyLogNoise(p, q7(noise, 0.25)), p50: p, p75: applyLogNoise(p, q7(noise, 0.75)), p90: applyLogNoise(p, q7(noise, 0.9)) }
  : { p10: p, p25: p, p50: p, p75: p, p90: p };
/** WIS (D-207; Bracher et al. 2021), K = 2 (80% and 50% ranges) and the median, on log(units + 1). */
function wis(y: number, q: Q): number {
  const L = (x: number) => Math.log(x + 1), ly = L(y);
  const is = (lo: number, hi: number, al: number) => L(hi) - L(lo) + (ly < L(lo) ? (2 / al) * (L(lo) - ly) : 0) + (ly > L(hi) ? (2 / al) * (ly - L(hi)) : 0);
  return (0.5 * Math.abs(ly - L(q.p50)) + 0.1 * is(q.p10, q.p90, 0.2) + 0.25 * is(q.p25, q.p75, 0.5)) / 2.5;
}

type Scored = { state: string; geoid: string; origin: number; t: string; y: number; L: Q; P: Q };
function scoreRows(cs: CountyOut[], gi: (c: CountyOut) => number, arm?: string, withTotal = false): Scored[] {
  const rows: Scored[] = [];
  for (const c of cs) {
    for (const [ti, t] of SCORED_TYPES.entries()) {
      const y = actual3(c, t); if (y === null) continue;
      const nz = countyNoise(c.state, c.origin, t, BAND(c.pre[t] / 3));
      rows.push({ state: c.state, geoid: c.geoid, origin: c.origin, t, y, L: layerQ(sum3(c, gi(c), ti, arm), nz, `${c.geoid}|${c.origin}|${t}`), P: persistQ(c.pre[t], nz) });
    }
    if (withTotal) { // the 1-4 total (reported, not in the pooled gates)
      const y = actual3(c, "t14"); if (y === null) continue;
      const nz = countyNoise(c.state, c.origin, "t14", BAND(c.pre.t14 / 3));
      rows.push({ state: c.state, geoid: c.geoid, origin: c.origin, t: "t14", y, L: layerQ(sum14(c, gi(c), arm), nz, `${c.geoid}|${c.origin}|t14`), P: persistQ(c.pre.t14, nz) });
    }
  }
  return rows;
}
const inside = (y: number, q: { p10: number; p90: number }) => (y >= q.p10 && y <= q.p90 ? 1 : 0);
function gates(rows: Scored[], margins: { is: number }, level: "county" | "state") {
  const cl = rows.map((r) => r.state);
  const isL = rows.map((r) => intervalScore80(r.y, r.L.p10, r.L.p90)), isP = rows.map((r) => intervalScore80(r.y, r.P.p10, r.P.p90));
  const eL = rows.map((r) => logError(r.y, r.L.p50)), eP = rows.map((r) => logError(r.y, r.P.p50));
  const cL = rows.map((r) => inside(r.y, r.L)), cP = rows.map((r) => inside(r.y, r.P));
  const mean = (x: number[]) => x.reduce((a, b) => a + b, 0) / Math.max(1, x.length);
  const isGate = noWorse(isL, isP, cl, margins.is, true);
  // bias: |mean signed error|, paired SE from the signed errors' difference
  const biasL = Math.abs(mean(eL)), biasP = Math.abs(mean(eP));
  const bSE = noWorse(eL.map((x) => Math.sign(mean(eL)) * x), eP.map((x) => Math.sign(mean(eP)) * x), cl, 0.02, false);
  const covL = mean(cL), covP = mean(cP), cm = level === "county" ? 0.02 : 0.03;
  const covGap = Math.abs(covL - 0.8) - Math.abs(covP - 0.8);
  const covSE = noWorse(cL.map((x) => Math.sign(0.8 - covL) * -x), cP.map((x) => Math.sign(0.8 - covP) * -x), cl, cm, false).se;
  const r4 = (x: number) => +x.toFixed(4);
  return {
    rows: rows.length, states: new Set(cl).size,
    interval_score_80: { layer: r4(mean(isL)), comparator: r4(mean(isP)), delta: r4(isGate.delta), se: r4(isGate.se), margin: r4(isGate.limit), pass_d211: isGate.pass, pass_d191_one_se: isGate.delta <= isGate.se },
    bias_mean_log_error: { layer: r4(mean(eL)), comparator: r4(mean(eP)), abs_delta: r4(biasL - biasP), margin: 0.02, se: r4(bSE.se), pass_d211: biasL - biasP <= 0.02 && Number.isFinite(bSE.se) && !(biasL - biasP > 2 * bSE.se), pass_d191_one_se: biasL - biasP <= bSE.se },
    coverage_80: { layer: r4(covL), comparator: r4(covP), gap_delta: r4(covGap), margin: cm, se: r4(covSE), pass_d211: covGap <= cm && Number.isFinite(covSE) && !(covGap > 2 * covSE), pass_d191_one_se: covGap <= covSE },
    wis_reported: { layer: r4(mean(rows.map((r) => wis(r.y, r.L)))), comparator: r4(mean(rows.map((r) => wis(r.y, r.P)))) },
    clusters: isGate.clusters,
  };
}
const allPass = (g: ReturnType<typeof gates>) => g.interval_score_80.pass_d211 && g.bias_mean_log_error.pass_d211 && g.coverage_80.pass_d211;
function stateRows(rows: Scored[], cs: CountyOut[], gi: (c: CountyOut) => number, arm?: string): Scored[] {
  const out: Scored[] = [];
  const keys = new Set(rows.map((r) => `${r.state}|${r.origin}|${r.t}`));
  for (const k of keys) {
    const [st, oS, t] = k.split("|"); const o = Number(oS); const ti = SCORED_TYPES.indexOf(t as ScoredType);
    const rs = rows.filter((r) => r.state === st && r.origin === o && r.t === t);
    const ids = new Set(rs.map((r) => r.geoid));
    const members = cs.filter((c) => c.state === st && c.origin === o && ids.has(c.geoid));
    const dsum = new Float64Array(DRAWS); let p = 0;
    for (const c of members) { const s3 = sum3(c, gi(c), ti, arm); for (let d = 0; d < DRAWS; d++) dsum[d]! += s3[d]!; p += c.pre[t as ScoredType]; }
    const y = rs.reduce((a, r) => a + r.y, 0);
    const nz = stateNoise(st!, o, t as ScoredType);
    out.push({ state: st!, geoid: st!, origin: o, t: t!, y, L: layerQ(dsum, nz, `S|${st}|${o}|${t}`), P: persistQ(p, nz) });
  }
  return out;
}

if (values.only === "fit") { console.log(JSON.stringify(Object.fromEntries(fitted))); process.exit(0); }

// --- 2. pass-through test (origins with outcome windows ending by 2021)
const kRowsAll = (arm: string) => scoreRows(all.filter((c) => kOrigins.has(c.origin)), gOf, arm);
const kBase = kRowsAll("0.75");
const kRes: Record<string, unknown> = {};
const beats: Record<string, boolean> = {};
for (const arm of ["0.5", "1"]) {
  const r = kRowsAll(arm);
  const a = r.map((x) => intervalScore80(x.y, x.L.p10, x.L.p90)), b = kBase.map((x) => intervalScore80(x.y, x.L.p10, x.L.p90));
  const d = a.map((x, i) => x - b[i]!);
  const { mean, se } = clusteredMean(d, r.map((x) => x.state));
  const baseMean = b.reduce((p, q) => p + q, 0) / b.length;
  beats[arm] = -mean > 0.01 * baseMean && -mean > 2 * se;
  kRes[`k_${arm}`] = { interval_score_80: +(a.reduce((p, q) => p + q, 0) / a.length).toFixed(4), vs_0_75: +baseMean.toFixed(4), delta: +mean.toFixed(4), se: +se.toFixed(4), beats_0_75: beats[arm] };
}
const centre = beats["0.5"] && !beats["1"] ? 0.625 : beats["1"] && !beats["0.5"] ? 0.875 : 0.75;
kRes.rows = kBase.length; kRes.chosen_centre = centre;
console.log(`  k test: ${JSON.stringify(kRes)}`);
if (centre !== 0.75) {
  console.log("  centre moved: recomputing with the new centre");
  all = [];
  for (const u of PRE.units) for (const st of u.states) all = all.concat(await runUnit(u.folder, st, u.origin, centre, false));
}

// --- 3. primary mix back-test
const primWithTotal = scoreRows(all, gOf, undefined, true);
const prim = primWithTotal.filter((r) => r.t !== "t14"), primTotal = primWithTotal.filter((r) => r.t === "t14");
const stableRows = new Set((JSON.parse(readFileSync("outputs/turbo/t3/stable_rows.json", "utf8")) as { keys: string[] }).keys); // geoid|origin, E-155 windows o-2..o+3
const primState = stateRows(prim, all, gOf);
const mm = prim.filter((r) => r.t !== "u1"), mmState = primState.filter((r) => r.t !== "u1");
const primary = {
  county_pooled: gates(prim, { is: 0.01 }, "county"), state_pooled: gates(primState, { is: 0.03 }, "state"),
  missing_middle_county: gates(mm, { is: 0.01 }, "county"), missing_middle_state: gates(mmState, { is: 0.03 }, "state"),
  by_type_county: Object.fromEntries(SCORED_TYPES.map((t) => [t, gates(prim.filter((r) => r.t === t), { is: 0.01 }, "county")])),
  total_1_4_county_reported: gates(primTotal, { is: 0.01 }, "county"),
  stable_reporters_county_reported: gates(prim.filter((r) => stableRows.has(`${r.geoid}|${r.origin}`)), { is: 0.01 }, "county"),
  by_origin_county: Object.fromEntries([...new Set(prim.map((r) => r.origin))].map((o) => [o, gates(prim.filter((r) => r.origin === o), { is: 0.01 }, "county")])),
};
const primaryPass = allPass(primary.county_pooled) && allPass(primary.state_pooled);
const shareErr = (() => { // mean absolute error of the 2 + 3-4 unit share of 1-4 units (reporting)
  const by = new Map<string, Record<string, Scored>>();
  for (const r of prim) { const k = `${r.geoid}|${r.origin}`; const m = by.get(k) ?? {}; m[r.t] = r; by.set(k, m); }
  let eL = 0, eP = 0, n = 0;
  for (const m of by.values()) { if (!m.u1 || !m.u2 || !m.u34) continue; const y = m.u1.y + m.u2.y + m.u34.y; if (!(y > 0)) continue;
    const sh = (m.u2.y + m.u34.y) / y, l = m.u1.L.p50 + m.u2.L.p50 + m.u34.L.p50, p = m.u1.P.p50 + m.u2.P.p50 + m.u34.P.p50;
    eL += Math.abs((l > 0 ? (m.u2.L.p50 + m.u34.L.p50) / l : 0) - sh); eP += Math.abs((p > 0 ? (m.u2.P.p50 + m.u34.P.p50) / p : 0) - sh); n++; }
  return { county_origins: n, layer: +(eL / n).toFixed(4), persistence: +(eP / n).toFixed(4) };
})();

// --- 4. levels rate-response arm vs the current model (outputs/g0/bt_rows.json)
const bt = (JSON.parse(readFileSync("outputs/g0/bt_rows.json", "utf8")) as { rows: { o: number; g: string; a: number; m: number; p10: number; p90: number }[] }).rows;
const ratio = new Map<string, number>();
for (const c of all) {
  if (c.years.length < 5) continue;
  const gi = gOf(c), src = c.grid[gi]!, r = new Float64Array(DRAWS);
  for (let d = 0; d < DRAWS; d++) { let s = 0; for (let yi = 0; yi < 5; yi++) for (let ti = 0; ti < 3; ti++) s += src[yi]![ti]![d]!; r[d] = c.origin14[gi]![d]! > 0 ? s / (5 * c.origin14[gi]![d]!) : 1; }
  ratio.set(`${c.geoid}|${c.origin}`, median([...r]));
}
const l1rows: Scored[] = [];
for (const r of bt) {
  const g = String(r.g).padStart(5, "0"), k = `${g}|${r.o}`;
  if (!ratio.has(k) || masked.has(g.slice(0, 2)) || locked.has(g)) continue;
  const x = ratio.get(k)!;
  l1rows.push({ state: g.slice(0, 2), geoid: g, origin: r.o, t: "total", y: r.a, L: { p10: r.p10 * x, p25: NaN, p50: r.m * x, p75: NaN, p90: r.p90 * x }, P: { p10: r.p10, p25: NaN, p50: r.m, p75: NaN, p90: r.p90 } }); // bt_rows keep p10/p50/p90 only: no WIS
}
const l1State = [...new Set(l1rows.map((r) => `${r.state}|${r.origin}`))].map((k) => {
  const rs = l1rows.filter((r) => `${r.state}|${r.origin}` === k);
  const s = (f: (r: Scored) => number) => rs.reduce((a, r) => a + f(r), 0);
  return { state: rs[0]!.state, geoid: rs[0]!.state, origin: rs[0]!.origin, t: "total", y: s((r) => r.y),
    L: { p10: s((r) => r.L.p10), p25: NaN, p50: s((r) => r.L.p50), p75: NaN, p90: s((r) => r.L.p90) }, P: { p10: s((r) => r.P.p10), p25: NaN, p50: s((r) => r.P.p50), p75: NaN, p90: s((r) => r.P.p90) } };
});
const levels = { county: l1rows.length ? gates(l1rows, { is: 0.01 }, "county") : null, state: l1State.length ? gates(l1State, { is: 0.03 }, "state") : null,
  note: "state level sums the county quantiles (a conservative, too-wide state range for both arms alike)", ratio_median: +median([...ratio.values()]).toFixed(4) };

// --- 5. rate check 2021 → 2023 (origin 2019 unit)
const stable = new Set((JSON.parse(readFileSync("outputs/turbo/t3/stable_2019_2023.json", "utf8")) as { geoids: string[] }).geoids);
const builder = JSON.parse(readFileSync("validation/builder_rule.json", "utf8")) as { factor_by_start_year: Record<string, number> };
const rateStates: Record<string, unknown> = {};
let insideN = 0, isLsum = 0, isBsum = 0, nStates = 0;
for (const st of ["06", "24", "41"]) {
  const cs = all.filter((c) => c.origin === 2019 && c.state === st && stable.has(c.geoid) && sumYears(c.geoid, [2021], "t14") !== null && sumYears(c.geoid, [2023], "t14") !== null);
  if (!cs.length) continue;
  const y21 = cs.reduce((a, c) => a + sumYears(c.geoid, [2021], "t14")!, 0), y23 = cs.reduce((a, c) => a + sumYears(c.geoid, [2023], "t14")!, 0);
  const obs = Math.log((y23 + 1) / (y21 + 1));
  const lch = new Float64Array(DRAWS);
  for (let d = 0; d < DRAWS; d++) { let a21 = 0, a23 = 0; for (const c of cs) { const src = c.grid[gOf(c)]!; const i21 = c.years.indexOf(2021), i23 = c.years.indexOf(2023);
    for (let ti = 0; ti < 3; ti++) { a21 += src[i21]![ti]![d]!; a23 += src[i23]![ti]![d]!; } } lch[d] = Math.log((a23 + 1) / (a21 + 1)); }
  const nz: number[] = [];
  { const ss = new Map<string, Map<number, number>>(); for (const r of allPermits) { if (r.geoid.slice(0, 2) === st) continue; const m = ss.get(r.geoid.slice(0, 2)) ?? new Map(); m.set(r.year, (m.get(r.year) ?? 0) + u14(r)); ss.set(r.geoid.slice(0, 2), m); }
    for (const m of ss.values()) for (let yy = 2000; yy + 2 <= 2019; yy++) { const a0 = m.get(yy), a2 = m.get(yy + 2); if (a0 !== undefined && a2 !== undefined) nz.push(Math.log((a2 + 1) / (a0 + 1))); } }
  const nzc = centred(nz);
  const rr = makeRng(keySeed(`rate|${st}`));
  const xs: number[] = []; for (let d = 0; d < DRAWS; d++) for (let j = 0; j < NOISE_PICKS; j++) xs.push(lch[d]! + nzc[Math.floor(rr() * nzc.length)]!);
  xs.sort((a, b) => a - b);
  // amended before scoring: from origin 2019 the builder rule holds one level (last year × its factor) for every year, so
  // its 2021→2023 change is 0; the factor for 2019 must exist
  if (builder.factor_by_start_year["2019"] === undefined) throw new Error("builder_rule.json: no factor for start year 2019");
  const lq = { p10: q7(xs, 0.1), p90: q7(xs, 0.9) }, bc = 0, bq = { p10: bc + q7(nzc, 0.1), p90: bc + q7(nzc, 0.9) };
  const isr = (x: number, q: { p10: number; p90: number }) => q.p90 - q.p10 + (x < q.p10 ? 10 * (q.p10 - x) : 0) + (x > q.p90 ? 10 * (x - q.p90) : 0);
  const ins = obs >= lq.p10 && obs <= lq.p90;
  insideN += ins ? 1 : 0; isLsum += isr(obs, lq); isBsum += isr(obs, bq); nStates++;
  rateStates[st] = { stable_counties: cs.length, observed_log_change: +obs.toFixed(4), layer_80: [+lq.p10.toFixed(4), +lq.p90.toFixed(4)], layer_median_draw: +median([...lch]).toFixed(4),
    builder_80: [+bq.p10.toFixed(4), +bq.p90.toFixed(4)], inside_layer_80: ins, interval_score_layer: +isr(obs, lq).toFixed(4), interval_score_builder: +isr(obs, bq).toFixed(4) };
}
const rateCheck = { states: rateStates, inside_share: +(insideN / Math.max(1, nStates)).toFixed(3), mean_is_layer: +(isLsum / Math.max(1, nStates)).toFixed(4), mean_is_builder: +(isBsum / Math.max(1, nStates)).toFixed(4),
  pass: nStates > 0 && insideN / nStates >= 0.7 && isLsum < isBsum, five_plus_share: "not tested: outside this layer (declared deviation)" };

// --- 6. no apartments on single-family streets
const fiveDiff: number[] = [];
for (const c of all) {
  if (!(c.singleUnitShare >= 0.8) || c.years.length < 3) continue;
  const tot = sumYears(c.geoid, c.years.slice(0, 3), "t14"), five = sumYears(c.geoid, c.years.slice(0, 3), "u5p");
  if (tot === null || five === null || !(tot + five > 0)) continue;
  fiveDiff.push(0 - five / (tot + five)); // the layer places no 5+ units on single-family lots (asserted in T2 and by construction here)
}
const fd = fiveDiff.sort((a, b) => a - b);
const noApartments = { counties: fd.length, layer_5plus_share: 0, median_excess_points: fd.length ? +(100 * q7(fd, 0.5)).toFixed(2) : null, p90_excess_points: fd.length ? +(100 * q7(fd, 0.9)).toFixed(2) : null,
  pass: !fd.length || (q7(fd, 0.5) <= 0.02 && q7(fd, 0.9) <= 0.05), unit_test: "tests/model/turbo-choice.test.ts; 5+ options are never in the back-test choice set" };

// --- 7. retrocasts (tuning cases, informational), against the current model's registered ranges
const RETRO = [
  { id: "portland_rip_2020", folder: "data/asof/portland_rip_2020", state: "41", origin: 2019, county: "41051", place: "4159000", share: 1, years: range(2021, 2025), kind: "2_4", raise: true, triplex: false, parking0: true },
  { id: "mpls_2040_2019", folder: "data/asof/mpls_2040_2019", state: "27", origin: 2018, county: "27053", place: "2743000", share: 1, years: range(2020, 2024), kind: "2_4", raise: true, triplex: true, parking0: true },
  { id: "austin_home_2023", folder: "data/asof/austin_home_2023", state: "48", origin: 2022, county: "48453", place: "4805000", share: 0.9376, years: [2024, 2025], kind: "2_4", raise: true, triplex: true, parking0: false },
  { id: "ca_adu_2017", folder: "data/asof/ca_adu_2017", state: "06", origin: 2015, county: null, place: null, share: 1, years: [2018, 2019], kind: "adu", adu: true },
] as const;
const retrocasts: Record<string, unknown> = {};
for (const R of RETRO) {
  const U = await prepUnit(R.folder, R.state, R.origin);
  const fit = fitted.get(`${R.state}|${R.origin}`)!;
  const T0 = U.T1.T0;
  // California ADUs: the D-051 hold-out counties and the D-082 final-test county-years are never read (cli/adu-lock.ts)
  const aduLock = loadAduLock(), aduHeld = new Set(aduLock.counties);
  const nameOf = new Map((await read<{ geoid: string; county_name: string }>(R.folder, "county_land_area")).map((r) => [String(r.geoid), String(r.county_name).replace(/ County$/, "")]));
  const placeRows = R.place ? (await read<Record<string, unknown>>(R.folder, "acs5_housing")).filter((x) => String(x.geoid) === R.place) : [];
  const total = new Float64Array(DRAWS);
  let countyPre = 0, citySf = 0, countySf = 0, caCounties = 0, caSfKept = 0, caSfAll = 0;
  const caKept = new Set<string>();
  for (const c of U.T1.counties) {
    if (R.county && c.geoid !== R.county) continue;
    if (!R.county) caSfAll += num(U.acsBy.get(c.geoid)?.units_1_detached);
    if (locked.has(c.geoid)) continue;
    if (!R.county && aduHeld.has(nameOf.get(c.geoid) ?? "")) continue;
    const P = prepCounty(U, c); if (!P) continue;
    if (!R.county) { caCounties++; caSfKept += P.sfLots; caKept.add(c.geoid); }
    const share = R.place ? (num(placeRows[0]?.units_1_detached) * R.share) / P.sfLots : 1;
    citySf = R.place ? num(placeRows[0]?.units_1_detached) * R.share : 0; countySf = P.sfLots;
    countyPre += R.kind === "2_4" ? P.pre.u2 + P.pre.u34 : P.pre.u1;
    const allowCL = (o: OptionId) => ALLOWED(o) && !("lotSplit" in R && o === "lot_split");
    const allowRF = (o: OptionId) => ALLOWED(o) || ("adu" in R && o === "adu");
    const dsAt = (T: number, reform: boolean) => U.T1.draws.map((d) => ({ ...d, k: remapK(d.k, centre), treasury: T, treasury0: T0, ...(reform && "parking0" in R && R.parking0 ? { parkingPerUnit: 0 } : {}) }));
    const o0 = dsAt(T0, false), cells0 = P.cellsAt(o0), own0 = P.ownerAt(o0);
    const scale: Partial<Record<OptionId, number>> = "triplex" in R && R.triplex ? { fourplex: 0.75 } : {};
    const yc = R.years.map((y) => { const ds = dsAt(treasury.get(y)!, true); return { cells: P.cellsAt(ds, scale), owner: P.ownerAt(ds) }; });
    for (let d = 0; d < DRAWS; d++) {
      const lam = P.lam(fit.l, d);
      const { cal } = calibrateWithOwner(cells0[d]!, P.targets, own0[d]!, fit.s, lam, allowCL);
      const al = cal.alpha;
      const aR = "raise" in R && R.raise ? { u1: al.u1, u2: Math.max(al.u2, al.u1), u34: Math.max(al.u34, al.u1) } : al;
      const extra = "adu" in R ? { adu: al.u1 } : {};
      for (const y of yc) {
        const u = unitsByType(y.cells[d]!, aR, allowRF, fit.s, lam, extra);
        const v = { u1: u.u1 + Math.min(y.owner[d]!, u.vacantFree), u2: u.u2, u34: u.u34, adu: u.adu };
        const k = capScale(v.u1 + v.u2 + v.u34 + v.adu, P.cap(d));
        total[d]! += k * (R.kind === "2_4" ? (v.u2 + v.u34) * share : (R.kind as string) === "1" ? v.u1 * share : v.adu);
      }
    }
  }
  if (!(R.kind === "adu" ? caCounties > 0 : countySf > 0)) throw new Error(`retrocast ${R.id}: no county scored`);
  const nz = R.kind === "adu" ? [] : countyNoise(R.state, R.origin, R.kind === "2_4" ? "u34" : "u1" as ScoredType, BAND(countyPre / 3));
  const L = layerQ(total, nz, `retro|${R.id}`);
  let cur = (JSON.parse(readFileSync(`validation/retrocasts/${R.id}/quantiles.json`, "utf8")) as { forecast: { registered_80pct: { p10: number; p50: number; p90: number } } }).forecast.registered_80pct;
  let actual: number;
  if (R.kind === "adu") { // amended before scoring: the counties the layer scores (not locked, anchored), from HCD's county table; the
    // current model's statewide range scaled by those counties' share of California single-family detached homes (ACS 2015)
    const keptNames = new Set([...caKept].map((g) => nameOf.get(g)!.toLowerCase()));
    const hcd = (await read<{ county_name: string; year: number; adu_permits: number }>("data/processed", "ca_adu_county_year"))
      .filter((r) => (R.years as readonly number[]).includes(Number(r.year)) && keptNames.has(String(r.county_name).replace(/ County$/, "").toLowerCase()));
    actual = assertAduTuningRows(hcd, "turbo-t3 CA ADU retrocast", aduLock).reduce((a, r) => a + Number(r.adu_permits), 0);
    const f = caSfKept / caSfAll;
    cur = { p10: cur.p10 * f, p50: cur.p50 * f, p90: cur.p90 * f };
  } else actual = (JSON.parse(readFileSync(`validation/retrocasts/${R.id}/score.json`, "utf8")) as { actual: number }).actual;
  const isL = intervalScore80(actual, L.p10, L.p90), isC = intervalScore80(actual, cur.p10, cur.p90);
  const r0 = (x: number) => Math.round(x);
  retrocasts[R.id] = { layer_80: { p10: r0(L.p10), p50: r0(L.p50), p90: r0(L.p90) }, current_model_80: cur, actual,
    log_error_layer: +logError(actual, L.p50).toFixed(3), log_error_current: +logError(actual, cur.p50).toFixed(3),
    interval_score_layer: +isL.toFixed(3), interval_score_current: +isC.toFixed(3), layer_within_5pct_margin: isL <= 1.05 * isC,
    city_share_of_county_sf: R.place ? +(citySf / countySf).toFixed(4) : null, nest_scales: { s: fit.s, lambda: fit.l },
    ...(R.kind === "adu" ? { counties_scored: caCounties, share_of_state_sf_scored: +(caSfKept / caSfAll).toFixed(4) } : {}) };
  console.log(`  retrocast ${R.id}: ${JSON.stringify(retrocasts[R.id])}`);
}

const results = { experiment: "E-174", decision: "D-240", prereg: "validation/turbo/t3_prereg.json", draws: DRAWS, seed: SEED,
  units: PRE.units.map((u) => ({ ...u, counties: all.filter((c) => c.origin === u.origin && u.states.includes(c.state)).length })),
  calibration: { county_origins: all.length, county_origins_without_anchor: skipped.length, owner_floored_draw_share: +(all.reduce((a, c) => a + c.ownerFloored, 0) / (all.length * DRAWS * GRID.length)).toFixed(4),
    not_converged_draw_share: +(all.reduce((a, c) => a + c.notConverged, 0) / (all.length * DRAWS * GRID.length)).toFixed(4) },
  fitted_nest_scales: Object.fromEntries([...fitted].map(([k, v]) => [k, { s: v.s, lambda: v.l, training_rows: v.training_rows }])),
  pass_through: kRes, primary, primary_pass_d211: primaryPass, missing_middle_share_error: shareErr,
  levels_rate_response: levels, rate_check: rateCheck, no_apartments: noApartments, retrocasts };
mkdirSync("outputs/turbo/t3", { recursive: true });
writeFileSync("outputs/turbo/t3/rows.json", JSON.stringify({ primary: prim, primary_state: primState, levels: l1rows }) + "\n");
writeFileSync("validation/turbo/t3_results.json", JSON.stringify(results, null, 1) + "\n");
console.log(JSON.stringify({ fitted: results.fitted_nest_scales, pass_through: kRes, primary_pass_d211: primaryPass, rate_check_pass: rateCheck.pass, no_apartments: noApartments.pass }, null, 1));
console.log(`done in ${((Date.now() - t0) / 1000).toFixed(0)} s -> validation/turbo/t3_results.json`);
