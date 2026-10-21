/**
 * Turbocharger T3b runner (D-240, E-178): the second registered attempt (validation/turbo/t3b_prereg.json), designed after
 * T3's failure was seen, from the diagnosis on development data (docs/TURBO-T3-DIAGNOSIS.md). Same origins, exclusions,
 * comparisons and gates as T3 (cli/turbo-t3.ts); the changes: each county's own building-type history is its anchor (no
 * pooled shares; the owner channel held below the county's 1-unit history), a thin-comps brake on 2-4 unit products
 * (comps density from existing 2-4 unit homes and recent 2-4 unit permits), a wider spread grid, and pass-through drawn
 * over the T0 evidence range (0.5-1.0, centre 0.75) with no k test.
 * Passes (make turbo-t3b): brakefit (before registration; development data: the tuning retrocasts at T3's fitted scales)
 * → medians (per origin) → fit → draws (per origin) → score.
 * Output: validation/turbo/t3b_results.json (with the code commit and the registration's SHA-256); outputs/turbo/t3b/.
 * Usage:  node cli/turbo-t3b.ts --pass brakefit|medians|fit|draws|score|dry [--origin o]
 */

import { createHash } from "node:crypto";
import { execSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { drawParameters, get, makeRng, roomShareCentral } from "../model/index.ts";
import { isMasked, maskedStates } from "./no-inspection.ts";
import { assertAduTuningRows, loadAduLock } from "./adu-lock.ts";
import { dropSealed, isSealed, sealedRules } from "./sealed.ts";
const sealRules = sealedRules();
import { CELLS, evaluate, type Cell, type CountyInputs, type DrawInputs, type OptionId } from "../turbo/src/options.ts";
import { CHOICE_OPTIONS, capScale, growthQuantiles, type NestScales } from "../turbo/src/choice.ts";
import { loadT1Inputs, num, ownerHomesForCounty, ownerWantDraws, read, yamlFile } from "../turbo/src/t1-inputs.ts";
import { SCORED_TYPES, applyLogNoise, calibrate, clusteredMean, intervalScore80, keySeed, logError, noWorse, q7, remapK, unitsByType, type Alpha, type CellDraw, type ScoredType } from "../turbo/src/t3.ts";

const { values } = parseArgs({ options: { pass: { type: "string" }, origin: { type: "string" }, centre: { type: "string" } } });
const PREREG = "validation/turbo/t3b_prereg.json";
const PRE = JSON.parse(readFileSync(PREREG, "utf8")) as {
  national: { origins: number[]; data_dir: string }; draws: number; seed: number; retrocasts_fit_keys: string[];
  brake: { comps_full_per_1000: number | null; candidates: number[] }; owner_cap_share: number; spread_grid: number[]; nest_grid: number[] };
const DRAWS = PRE.draws, SEED = PRE.seed, LAND_FILE = "data/frozen/fhfa_land/fhfa_land_county.parquet";
const S_GRID = PRE.spread_grid, L_GRID = PRE.nest_grid, GRID = S_GRID.flatMap((s) => L_GRID.map((l) => ({ s, l })));
const DEFAULT_SCALES = { s: 0.2, l: 0.75 }; // judgment centres for state-origins with no training rows
const LAST_OUTCOME = 2025, MIN_PRIOR = 10, NOISE_PICKS = 20;
const SIZE = (prior: number) => (prior < 50 ? "under_50" : prior < 500 ? "50_499" : "500_plus");
const BAND = (perYear: number) => (perYear < 2 ? "lt2" : perYear < 20 ? "2_20" : "ge20");
const ALLOWED = (o: OptionId) => o !== "adu" && o !== "units_5_19" && o !== "units_20p"; // registered back-test choice set
const u14 = (r: Record<string, unknown>) => (num(r.units_1) || 0) + (num(r.units_2) || 0) + (num(r.units_34) || 0);
const typeVal = (r: Record<string, unknown>, t: ScoredType | "t14" | "u5p") =>
  t === "t14" ? u14(r) : num(r[t === "u1" ? "units_1" : t === "u2" ? "units_2" : t === "u34" ? "units_34" : "units_5p"]) || 0;
const median = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? q7(s, 0.5) : NaN; };


// --- shared tables: outcomes (processed BPS), locked demand counties, Treasury path
const masked = new Set(maskedStates().map((m) => m.fips));
const locked = new Set((JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> }).locked.demand ?? []);
type PRow = Record<string, unknown> & { geoid: string; year: number };
const allPermits = dropSealed((await read<Record<string, unknown>>("data/processed", "permits_county_annual"))
  .map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }) as PRow)
  .filter((r) => !masked.has(r.geoid.slice(0, 2)) && !locked.has(r.geoid) && !r.geoid.endsWith("000"))).rows; // no state remainder rows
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
const noiseBucket = new Map<string, NoiseRow[]>();
for (const r of noiseCounty) { const k = `${r.t}|${r.band}`; (noiseBucket.get(k) ?? noiseBucket.set(k, []).get(k)!).push(r); }
const centred = (xs: number[]) => { const s = xs.sort((a, b) => a - b); const m = s.length ? q7(s, 0.5) : 0; return s.map((x) => x - m); };
const poolCache = new Map<string, number[]>();
function countyNoise(state: string, origin: number, t: ScoredType | "t14", band: string): number[] {
  const k = `${state}|${origin}|${t}|${band}`;
  if (!poolCache.has(k)) poolCache.set(k, centred((noiseBucket.get(`${t}|${band}`) ?? []).filter((r) => r.state !== state && r.o + 3 <= origin).map((r) => r.e)));
  return poolCache.get(k)!;
}
function stateNoise(state: string, origin: number, t: ScoredType | "t14"): number[] {
  const k = `S|${state}|${origin}|${t}`;
  if (!poolCache.has(k)) poolCache.set(k, centred(noiseState.filter((r) => r.state !== state && r.o + 3 <= origin && r.t === t).map((r) => r.e)));
  return poolCache.get(k)!;
}

// --- one unit (folder, state): inputs, lots, margins by year, per-county outputs

async function prepUnit(folder: string, state: string, origin: number) {
  const landScale = (g: string) => { const h = hpi.get(g); const a = h?.get(origin), b = h?.get(2023); return a && b ? a / b : NaN; };
  const stateLandScale = median([...hpi.keys()].filter((g) => g.startsWith(state)).map(landScale));
  const T1 = await loadT1Inputs({ state, draws: DRAWS, seed: SEED, shift: 0, dataDir: folder, landFile: LAND_FILE, excludeFromState: locked,
    landScale: (g) => { const x = landScale(g); return Number.isFinite(x) ? x : stateLandScale; } });
  if (T1.lastYear !== origin) throw new Error(`${folder}: last permit year ${T1.lastYear}, registered origin ${origin}`);
  if (folder.startsWith(PRE.national.data_dir)) { const v = new Set(T1.acs.map((a) => Number(a.vintage))); if (v.size !== 1 || !v.has(origin - 1)) throw new Error(`${folder}: ACS vintage ${[...v]} is not ${origin - 1}`); }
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
  for (const t of SCORED_TYPES) targets[t] = pre[t] / 3; // T3b: each county's own history, no pooled shares (diagnosis item 1, 3)
  void pool; void poolTot;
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
  // thin-comps brake (T3b): comps density = existing 2-4 unit homes (ACS) + recent 2-4 unit permits (o-2..o), per 1,000 homes
  const comps = 1000 * (num(a.units_2) + num(a.units_3_4) + pre.u2 + pre.u34) / num(a.housing_units);
  return { pre, targets, cellsAt, ownerAt, cap, lam, single, sfLots, comps };
}

/** Calibrate with the owner channel limited to vacant lots offered and not built on (T2): owner homes are subtracted
 *  from the 1-unit target; if the fitted vacant do-nothing lots are fewer, the limit is applied and the fit repeated. */
function calibrateWithOwner(cells: CellDraw[], targets: Alpha, owner: number, s: number, lam: NestScales, allowed: (o: OptionId) => boolean) {
  let own = owner;
  let cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  let fixedPoint = false;
  for (let it = 0; it < 20; it++) { // fixed point: own = min(owner, vacant lots left at the fitted constants)
    const lim = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree);
    if (Math.abs(lim - own) <= 1e-4 * Math.max(1, own)) { fixedPoint = true; break; }
    own = lim;
    cal = calibrate(cells, { ...targets, u1: targets.u1 - own }, allowed, s, lam);
  }
  own = Math.min(owner, unitsByType(cells, cal.alpha, allowed, s, lam).vacantFree); // counted as the horizon counts it
  return { cal: { ...cal, converged: cal.converged && fixedPoint }, own };
}


// =====================================================================================================================
// Passes (registered run order; make turbo-t3): medians (per origin, parallel) → fit → draws (per origin, parallel) →
// ktest → [draws at the chosen centre, if it moved] → score. Intermediate files live in outputs/turbo/t3/ (git-ignored).
// =====================================================================================================================
const T3DIR = "outputs/turbo/t3b";
mkdirSync(T3DIR, { recursive: true });
const ORIGINS = PRE.national.origins;
const dirOf = (o: number) => `${PRE.national.data_dir}/origin_${o}`;
const yearsOf = (o: number, h: number) => range(o + 1, Math.min(o + h, LAST_OUTCOME));
async function statesOf(o: number): Promise<string[]> {
  const a = await read<{ geoid: string }>(dirOf(o), "acs5_housing");
  const st = [...new Set(a.map((x) => String(x.geoid)).filter((g) => g.length === 5).map((g) => g.slice(0, 2)))].filter((s) => !masked.has(s)).sort();
  for (const s of st) if (isMasked(s)) throw new Error(`masked state ${s} (D-157)`);
  return st;
}
/** Per county and draw: calibrated constants at origin, then type units for each year (owner limit, caps). */
const brakeW = (comps: number, full: number | null) => (full === null ? 1 : Math.min(1, Math.max(0, comps) / full));
/** T3b: 2-4 unit margins move with rates by only w of their change (thin comps damp the response). */
function damp(h: CellDraw[], o: CellDraw[], w: number): CellDraw[] {
  if (w >= 1) return h;
  return h.map((cell, ci) => ({ ...cell, margins: cell.margins.map((m, i) => {
    const op = CHOICE_OPTIONS[i]; const m0 = o[ci]!.margins[i];
    return (op === "duplex" || op === "fourplex") && m !== null && m0 !== null && m0 !== undefined ? m0 + w * (m - m0) : m; }) }));
}
function runCounty(U: Unit, P: NonNullable<ReturnType<typeof prepCounty>>, c: Unit["T1"]["counties"][number], kf: (d: DrawInputs) => number, years: number[],
                   gridPts: { s: number; l: number }[], stats: { ownerFloored: number; notConverged: number }) {
  const w = brakeW(P.comps, PRE.brake.comps_full_per_1000);
  const T0 = U.T1.T0, base = U.T1.draws;
  const dsAt = (T: number) => base.map((d) => ({ ...d, k: kf(d), treasury: T, treasury0: T0 }));
  const originDs = dsAt(T0);
  const cells0 = P.cellsAt(originDs), ownRaw = P.ownerAt(originDs);
  // T3b: the owner channel is held below the county's 1-unit history (a per-draw county factor, kept through the horizon)
  const oScale = Float64Array.from(ownRaw, (x) => (x > PRE.owner_cap_share * P.targets.u1 && x > 0 ? (PRE.owner_cap_share * P.targets.u1) / x : 1));
  const own0 = Float64Array.from(ownRaw, (x, d) => x * oScale[d]!);
  const yearCells = years.map((y) => { const ds = dsAt(treasury.get(y)!); const cs = P.cellsAt(ds); return { cells: cs.map((cd, d) => damp(cd, cells0[d]!, w)), owner: Float64Array.from(P.ownerAt(ds), (x, d) => x * oScale[d]!) }; });
  return gridPts.map(({ s, l }) => {
    const perYear = years.map(() => SCORED_TYPES.map(() => new Float32Array(DRAWS)));
    const orig = new Float32Array(DRAWS);
    for (let d = 0; d < DRAWS; d++) {
      const lam = P.lam(l, d);
      const { cal, own } = calibrateWithOwner(cells0[d]!, P.targets, own0[d]!, s, lam, ALLOWED);
      if (P.targets.u1 - own <= 0.05) stats.ownerFloored++;
      if (!cal.converged) stats.notConverged++;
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
    return { perYear, orig };
  });
}
const sum3of = (perYear: Float32Array[][], ti: number) => Float32Array.from({ length: DRAWS }, (_, d) => { let s = 0; for (let yi = 0; yi < Math.min(3, perYear.length); yi++) s += perYear[yi]![ti]![d]!; return s; });

// ---------- forecast quantiles (registered): noise on log(y + 1), applied as (x + 1) e^e − 1; per-row seeded streams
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
function wis(y: number, q: Q): number { // D-207: K = 2 (80% and 50% ranges) and the median, on log(units + 1)
  const L = (x: number) => Math.log(x + 1), ly = L(y);
  const is = (lo: number, hi: number, al: number) => L(hi) - L(lo) + (ly < L(lo) ? (2 / al) * (L(lo) - ly) : 0) + (ly > L(hi) ? (2 / al) * (ly - L(hi)) : 0);
  return (0.5 * Math.abs(ly - L(q.p50)) + 0.1 * is(q.p10, q.p90, 0.2) + 0.25 * is(q.p25, q.p75, 0.5)) / 2.5;
}
// ---------- retrocasts (tuning cases): one case at given nest scales and brake; used by brakefit (development data) and score
const RETRO = [
  { id: "portland_rip_2020", folder: "data/asof/portland_rip_2020", state: "41", origin: 2019, county: "41051", place: "4159000", share: 1, years: range(2021, 2025), kind: "2_4", raise: true, triplex: false, parking0: true },
  { id: "mpls_2040_2019", folder: "data/asof/mpls_2040_2019", state: "27", origin: 2018, county: "27053", place: "2743000", share: 1, years: range(2020, 2024), kind: "2_4", raise: true, triplex: true, parking0: true },
  { id: "austin_home_2023", folder: "data/asof/austin_home_2023", state: "48", origin: 2022, county: "48453", place: "4805000", share: 0.9376, years: [2024, 2025], kind: "2_4", raise: true, triplex: true, parking0: false },
  { id: "ca_adu_2017", folder: "data/asof/ca_adu_2017", state: "06", origin: 2015, county: null, place: null, share: 1, years: [2018, 2019], kind: "adu", adu: true },
] as const;
async function retroOne(R: (typeof RETRO)[number], fit: { s: number; l: number }, full: number | null) {
  const U = await prepUnit(R.folder, R.state, R.origin);
  const T0 = U.T1.T0;
  // California ADUs: the D-051 hold-out counties and the D-082 final-test county-years are never read (cli/adu-lock.ts)
  const aduLock = loadAduLock(), aduHeld = new Set(aduLock.counties);
  const nameOf = new Map((await read<{ geoid: string; county_name: string }>(R.folder, "county_land_area")).map((r) => [String(r.geoid), String(r.county_name).replace(/ County$/, "")]));
  const placeRows = R.place ? (await read<Record<string, unknown>>(R.folder, "acs5_housing")).filter((x) => String(x.geoid) === R.place) : [];
  const total = new Float64Array(DRAWS);
  let countyPre = 0, citySf = 0, countySf = 0, caCounties = 0, caSfKept = 0, caSfAll = 0, lastComps = NaN;
  const caKept = new Set<string>();
  for (const c of U.T1.counties) {
    if (R.county && c.geoid !== R.county) continue;
    if (!R.county) caSfAll += num(U.acsBy.get(c.geoid)?.units_1_detached);
    if (locked.has(c.geoid)) continue;
    if (!R.county && aduHeld.has(nameOf.get(c.geoid) ?? "")) continue;
    const P = prepCounty(U, c); if (!P) continue;
    if (!R.county) { caCounties++; caSfKept += P.sfLots; caKept.add(c.geoid); }
    lastComps = P.comps;
    const share = R.place ? (num(placeRows[0]?.units_1_detached) * R.share) / P.sfLots : 1;
    citySf = R.place ? num(placeRows[0]?.units_1_detached) * R.share : 0; countySf = P.sfLots;
    countyPre += R.kind === "2_4" ? P.pre.u2 + P.pre.u34 : P.pre.u1;
    const allowCL = (o: OptionId) => ALLOWED(o) && !("lotSplit" in R && o === "lot_split");
    const allowRF = (o: OptionId) => ALLOWED(o) || ("adu" in R && o === "adu");
    const dsAt = (T: number, reform: boolean) => U.T1.draws.map((d) => ({ ...d, treasury: T, treasury0: T0, ...(reform && "parking0" in R && R.parking0 ? { parkingPerUnit: 0 } : {}) }));
    const o0 = dsAt(T0, false), cells0 = P.cellsAt(o0), ownRaw = P.ownerAt(o0);
    const oScale = Float64Array.from(ownRaw, (x) => (x > PRE.owner_cap_share * P.targets.u1 && x > 0 ? (PRE.owner_cap_share * P.targets.u1) / x : 1));
    const own0 = Float64Array.from(ownRaw, (x, d) => x * oScale[d]!);
    const w = brakeW(P.comps, full);
    const scale: Partial<Record<OptionId, number>> = "triplex" in R && R.triplex ? { fourplex: 0.75 } : {};
    const yc = R.years.map((y) => { const ds = dsAt(treasury.get(y)!, true); return { cells: P.cellsAt(ds, scale), owner: Float64Array.from(P.ownerAt(ds), (x, d) => x * oScale[d]!) }; });
    for (let d = 0; d < DRAWS; d++) {
      const lam = P.lam(fit.l, d);
      const { cal } = calibrateWithOwner(cells0[d]!, P.targets, own0[d]!, fit.s, lam, allowCL);
      if (!R.county) void w;
      const al = cal.alpha;
      // T3b brake: a legalised 2-4 product moves toward the 1-unit constant only by the comps weight w (diagnosis item 2)
      const aR = "raise" in R && R.raise ? { u1: al.u1, u2: al.u2 + w * Math.max(0, al.u1 - al.u2), u34: al.u34 + w * Math.max(0, al.u1 - al.u34) } : al;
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
    actual = assertAduTuningRows(hcd, "turbo-t3b CA ADU retrocast", aduLock).reduce((a, r) => a + Number(r.adu_permits), 0);
    const f = caSfKept / caSfAll;
    cur = { p10: cur.p10 * f, p50: cur.p50 * f, p90: cur.p90 * f };
  } else actual = (JSON.parse(readFileSync(`validation/retrocasts/${R.id}/score.json`, "utf8")) as { actual: number }).actual;
  const isL = intervalScore80(actual, L.p10, L.p90), isC = intervalScore80(actual, cur.p10, cur.p90);
  const r0 = (x: number) => Math.round(x);
  return { layer_80: { p10: r0(L.p10), p50: r0(L.p50), p90: r0(L.p90) }, current_model_80: cur, actual,
    log_error_layer: +logError(actual, L.p50).toFixed(3), log_error_current: +logError(actual, cur.p50).toFixed(3),
    interval_score_layer: +isL.toFixed(3), interval_score_current: +isC.toFixed(3), layer_within_5pct_margin: isL <= 1.05 * isC,
    city_share_of_county_sf: R.place ? +(citySf / countySf).toFixed(4) : null, nest_scales: { s: fit.s, lambda: fit.l },
    brake: { comps_full_per_1000: full, county_comps_per_1000: R.county ? +lastComps.toFixed(1) : null },
    ...(R.kind === "adu" ? { counties_scored: caCounties, share_of_state_sf_scored: +(caSfKept / caSfAll).toFixed(4) } : {}) };
}




const PASS = values.pass ?? "dry";

// ---------- pass: dry (code check before registration; one state, origin calibration only, no outcome compared)
if (PASS === "dry") {
  const o = values.origin ? Number(values.origin) : ORIGINS.at(-1)!, U = await prepUnit(dirOf(o), "33", o);
  const stats = { ownerFloored: 0, notConverged: 0 };
  let first: { origin14_median: number; target14: number } | null = null, n = 0;
  for (const c of U.T1.counties) {
    if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) continue; n++;
    const [g] = runCounty(U, P, c, (d) => d.k, [], [{ s: 0.2, l: 0.75 }], stats);
    first ??= { origin14_median: median([...g!.orig]), target14: P.targets.u1 + P.targets.u2 + P.targets.u34 };
  }
  console.log(JSON.stringify({ origin: o, counties: n, ...stats, first }));
  process.exit(0);
}

// ---------- pass: brakefit (before registration; development data only): the brake's one parameter, the comps density
// (per 1,000 homes) at which a legalised 2-4 product takes the full 1-unit constant, chosen on the three 2-4 unit tuning
// retrocasts at T3's fitted nest scales (outputs/turbo/t3/fitted.json): the candidate with the smallest mean |log error|
if (PASS === "brakefit") {
  const f3 = JSON.parse(readFileSync("outputs/turbo/t3/fitted.json", "utf8")) as Record<string, { s: number; l: number }>;
  const cand: Record<string, unknown> = {}; let best = { full: null as number | null, err: Infinity };
  for (const full of [...PRE.brake.candidates, null]) {
    const errs: number[] = []; const per: Record<string, number> = {};
    for (const R of RETRO.filter((x) => x.kind === "2_4")) {
      const r = await retroOne(R, f3[`${R.state}|${R.origin}`]!, full) as { log_error_layer: number };
      errs.push(Math.abs(r.log_error_layer)); per[R.id] = r.log_error_layer;
    }
    const e = errs.reduce((a, b) => a + b, 0) / errs.length;
    cand[String(full)] = { mean_abs_log_error: +e.toFixed(3), ...per };
    if (e < best.err) best = { full, err: e };
  }
  writeFileSync(`${T3DIR}/brake.json`, JSON.stringify({ chosen_comps_full_per_1000: best.full, candidates: cand }, null, 1) + "\n");
  console.log(JSON.stringify({ chosen: best.full, candidates: cand }));
  process.exit(0);
}

// ---------- pass: medians (origin o): the nine grid points' median three-year type sums, for the nest-scale fit
if (PASS === "medians") {
  const o = Number(values.origin);
  if (!ORIGINS.includes(o)) throw new Error(`--origin must be one of ${ORIGINS.join(", ")}`);
  const out: { state: string; geoid: string; origin: number; med: number[][] }[] = [];
  const stats = { ownerFloored: 0, notConverged: 0 };
  for (const st of await statesOf(o)) {
    const U = await prepUnit(dirOf(o), st, o);
    for (const c of U.T1.counties) {
      if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) continue;
      const res = runCounty(U, P, c, (d) => d.k, yearsOf(o, 3), GRID, stats);
      out.push({ state: st, geoid: c.geoid, origin: o, med: res.map((g) => SCORED_TYPES.map((_, ti) => +median([...sum3of(g.perYear, ti)]).toFixed(4))) });
    }
  }
  writeFileSync(`${T3DIR}/medians_${o}.json`, JSON.stringify({ origin: o, draws: DRAWS, ...stats, rows: out }) + "\n");
  console.log(`  medians ${o}: ${out.length} counties`);
  process.exit(0);
}

// ---------- pass: fit — nest scales per state and origin, leave-one-state-out, training windows ending by the origin
const actualSum = (g: string, o: number, t: ScoredType | "t14") => sumYears(g, yearsOf(o, 3), t);
if (PASS === "fit") {
  const med = ORIGINS.flatMap((o) => (JSON.parse(readFileSync(`${T3DIR}/medians_${o}.json`, "utf8")) as { rows: { state: string; geoid: string; origin: number; med: number[][] }[] }).rows);
  const withY = med.map((r) => ({ ...r, y: SCORED_TYPES.map((t) => actualSum(r.geoid, r.origin, t)) }));
  const keys = new Set([...med.map((r) => `${r.state}|${r.origin}`), ...PRE.retrocasts_fit_keys]);
  const fitted: Record<string, { gi: number; s: number; l: number; training_rows: number; training_mean_abs_log_error: number | null }> = {};
  for (const key of keys) {
    const [st, oS] = key.split("|"); const o = Number(oS);
    const train = withY.filter((r) => r.state !== st && r.origin + 3 <= o);
    let best = { gi: GRID.findIndex((x) => x.s === DEFAULT_SCALES.s && x.l === DEFAULT_SCALES.l), err: Infinity, n: 0 };
    if (train.length) GRID.forEach((_, gi) => {
      let e = 0, n = 0;
      for (const r of train) SCORED_TYPES.forEach((_, ti) => { const y = r.y[ti]; if (y === null || y === undefined) return; e += Math.abs(logError(y, r.med[gi]![ti]!)); n++; });
      if (n && e / n < best.err) best = { gi, err: e / n, n };
    });
    fitted[key] = { gi: best.gi, s: GRID[best.gi]!.s, l: GRID[best.gi]!.l, training_rows: best.n, training_mean_abs_log_error: Number.isFinite(best.err) ? +best.err.toFixed(4) : null };
  }
  writeFileSync(`${T3DIR}/fitted.json`, JSON.stringify(fitted, null, 1) + "\n");
  console.log(`  fit: ${Object.keys(fitted).length} state-origins`);
  process.exit(0);
}
const fitted = JSON.parse(readFileSync(`${T3DIR}/fitted.json`, "utf8")) as Record<string, { gi: number; s: number; l: number; training_rows: number; training_mean_abs_log_error: number | null }>;

// ---------- pass: draws (origin o, centre c): at the fitted nest scales, every draw; k arms on the k-test origins
// Layout per county (Float32, DRAWS each): sum3 u1, u2, u34 | per-year 1-4 totals × 5 (NaN past the data) | origin 1-4
const SLOTS = 3 + 5 + 1;
const drawsFile = (o: number, c: number) => `${T3DIR}/draws_${o}_${c}`;
if (PASS === "draws") {
  const o = Number(values.origin), centre = 0.75; // T3b: k drawn over the T0 evidence range, no k test
  if (!ORIGINS.includes(o)) throw new Error(`--origin must be one of ${ORIGINS.join(", ")}`);
  const meta: { state: string; geoid: string; origin: number; cls: string; single: number; pre: Record<string, number>; years: number[] }[] = [];
  const chunks: Float32Array[] = [];
  const stats = { ownerFloored: 0, notConverged: 0 };
  let skipped = 0;
  for (const st of await statesOf(o)) {
    const U = await prepUnit(dirOf(o), st, o);
    const f = fitted[`${st}|${o}`]!;
    for (const c of U.T1.counties) {
      if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) { skipped++; continue; }
      const years = yearsOf(o, 5);
      const buf = new Float32Array(SLOTS * DRAWS).fill(NaN);
      const [g] = runCounty(U, P, c, (d) => remapK(d.k, centre), years, [{ s: f.s, l: f.l }], stats);
      SCORED_TYPES.forEach((_, ti) => buf.set(sum3of(g!.perYear, ti), ti * DRAWS));
      years.forEach((_, yi) => buf.set(Float32Array.from({ length: DRAWS }, (_, d) => g!.perYear[yi]![0]![d]! + g!.perYear[yi]![1]![d]! + g!.perYear[yi]![2]![d]!), (3 + yi) * DRAWS));
      buf.set(g!.orig, 8 * DRAWS);
      meta.push({ state: st, geoid: c.geoid, origin: o, cls: c.cls, single: P.single, pre: P.pre, years });
      chunks.push(buf);
    }
  }
  const all = new Float32Array(chunks.length * SLOTS * DRAWS);
  chunks.forEach((b, i) => all.set(b, i * SLOTS * DRAWS));
  writeFileSync(`${drawsFile(o, centre)}.bin`, Buffer.from(all.buffer));
  writeFileSync(`${drawsFile(o, centre)}.json`, JSON.stringify({ origin: o, centre, draws: DRAWS, slots: SLOTS, skipped_no_anchor: skipped, ...stats, counties: meta }) + "\n");
  console.log(`  draws ${o} (centre ${centre}): ${meta.length} counties, ${skipped} without anchor`);
  process.exit(0);
}

// ---------- shared by ktest and score: load the stored draws
interface Stored { state: string; geoid: string; origin: number; cls: string; single: number; pre: Record<ScoredType | "t14", number>; years: number[]; buf: Float32Array }
function loadDraws(centre: number): { rows: Stored[]; stats: { ownerFloored: number; notConverged: number; skipped: number } } {
  const rows: Stored[] = []; const stats = { ownerFloored: 0, notConverged: 0, skipped: 0 };
  for (const o of ORIGINS) {
    const m = JSON.parse(readFileSync(`${drawsFile(o, centre)}.json`, "utf8")) as { draws: number; slots: number; k_arms: boolean; counties: Omit<Stored, "buf">[]; ownerFloored: number; notConverged: number; skipped_no_anchor: number };
    if (m.draws !== DRAWS || m.slots !== SLOTS) throw new Error(`draws file ${o}: ${m.draws} draws, ${m.slots} slots; expected ${DRAWS}, ${SLOTS}`);
    const b = readFileSync(`${drawsFile(o, centre)}.bin`);
    if (b.byteLength !== m.counties.length * SLOTS * DRAWS * 4) throw new Error(`draws file ${o}: ${b.byteLength} bytes, expected ${m.counties.length * SLOTS * DRAWS * 4}`);
    const all = new Float32Array(b.buffer, b.byteOffset, b.byteLength / 4);
    m.counties.forEach((c, i) => rows.push({ ...c, buf: all.subarray(i * SLOTS * DRAWS, (i + 1) * SLOTS * DRAWS) }));
    stats.ownerFloored += m.ownerFloored; stats.notConverged += m.notConverged; stats.skipped += m.skipped_no_anchor;
  }
  return { rows, stats };
}
const slot = (c: Stored, s: number) => c.buf.subarray(s * DRAWS, (s + 1) * DRAWS);
const sum3 = (c: Stored, ti: number, arm?: number) => { if (arm !== undefined) throw new Error("T3b has no k arms"); return slot(c, ti); };
const sum14 = (c: Stored, arm?: number) => { const a = sum3(c, 0, arm), b = sum3(c, 1, arm), e = sum3(c, 2, arm); return Float64Array.from(a, (x, i) => x + b[i]! + e[i]!); };
const actual3 = (c: Stored, t: ScoredType | "t14") => (c.years.length >= 3 ? sumYears(c.geoid, c.years.slice(0, 3), t) : null);


type Scored = { state: string; geoid: string; origin: number; t: string; y: number; L: Q; P: Q; cls?: string; band?: string };
function scoreRows(cs: Stored[], arm?: number, withTotal = false): Scored[] {
  const rows: Scored[] = [];
  for (const c of cs) {
    for (const [ti, t] of SCORED_TYPES.entries()) {
      const y = actual3(c, t); if (y === null) continue;
      const band = BAND(c.pre[t] / 3), nz = countyNoise(c.state, c.origin, t, band);
      rows.push({ state: c.state, geoid: c.geoid, origin: c.origin, t, y, cls: c.cls, band, L: layerQ(sum3(c, ti, arm), nz, `${c.geoid}|${c.origin}|${t}`), P: persistQ(c.pre[t], nz) });
    }
    if (withTotal) { // the 1-4 total (reported, not in the pooled gates)
      const y = actual3(c, "t14"); if (y === null) continue;
      const band = BAND(c.pre.t14 / 3), nz = countyNoise(c.state, c.origin, "t14", band);
      rows.push({ state: c.state, geoid: c.geoid, origin: c.origin, t: "t14", y, cls: c.cls, band, L: layerQ(sum14(c, arm), nz, `${c.geoid}|${c.origin}|t14`), P: persistQ(c.pre.t14, nz) });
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
  const biasL = Math.abs(mean(eL)), biasP = Math.abs(mean(eP));
  const bSE = noWorse(eL.map((x) => Math.sign(mean(eL)) * x), eP.map((x) => Math.sign(mean(eP)) * x), cl, 0.02, false);
  const covL = mean(cL), covP = mean(cP), cm = level === "county" ? 0.02 : 0.03;
  const covGap = Math.abs(covL - 0.8) - Math.abs(covP - 0.8);
  const covSE = noWorse(cL.map((x) => Math.sign(0.8 - covL) * -x), cP.map((x) => Math.sign(0.8 - covP) * -x), cl, cm, false).se;
  const r4 = (x: number) => +x.toFixed(4);
  const w = rows.every((r) => Number.isFinite(r.L.p25)) ? { layer: r4(mean(rows.map((r) => wis(r.y, r.L)))), comparator: r4(mean(rows.map((r) => wis(r.y, r.P)))) } : null;
  return {
    rows: rows.length, states: new Set(cl).size,
    interval_score_80: { layer: r4(mean(isL)), comparator: r4(mean(isP)), delta: r4(isGate.delta), se: r4(isGate.se), margin: r4(isGate.limit), pass_d211: isGate.pass, pass_d191_one_se: isGate.delta <= isGate.se },
    bias_mean_log_error: { layer: r4(mean(eL)), comparator: r4(mean(eP)), abs_delta: r4(biasL - biasP), margin: 0.02, se: r4(bSE.se), pass_d211: biasL - biasP <= 0.02 && Number.isFinite(bSE.se) && !(biasL - biasP > 2 * bSE.se), pass_d191_one_se: biasL - biasP <= bSE.se },
    coverage_80: { layer: r4(covL), comparator: r4(covP), gap_delta: r4(covGap), margin: cm, se: r4(covSE), pass_d211: covGap <= cm && Number.isFinite(covSE) && !(covGap > 2 * covSE), pass_d191_one_se: covGap <= covSE },
    wis_reported: w, clusters: isGate.clusters,
  };
}
const allPass = (g: ReturnType<typeof gates>) => g.interval_score_80.pass_d211 && g.bias_mean_log_error.pass_d211 && g.coverage_80.pass_d211;
function stateRows(rows: Scored[], cs: Stored[], arm?: number): Scored[] {
  const byKey = new Map<string, Scored[]>();
  for (const r of rows) { const k = `${r.state}|${r.origin}|${r.t}`; (byKey.get(k) ?? byKey.set(k, []).get(k)!).push(r); }
  const csBy = new Map(cs.map((c) => [`${c.geoid}|${c.origin}`, c]));
  const out: Scored[] = [];
  for (const [k, rs] of byKey) {
    const [st, oS, t] = k.split("|"); const o = Number(oS); const ti = SCORED_TYPES.indexOf(t as ScoredType);
    const dsum = new Float64Array(DRAWS); let p = 0;
    for (const r of rs) { const c = csBy.get(`${r.geoid}|${o}`)!; const s3 = ti >= 0 ? sum3(c, ti, arm) : sum14(c, arm); for (let d = 0; d < DRAWS; d++) dsum[d]! += s3[d]!; p += c.pre[t as ScoredType]; }
    const nz = stateNoise(st!, o, t as ScoredType);
    out.push({ state: st!, geoid: st!, origin: o, t: t!, y: rs.reduce((a, r) => a + r.y, 0), L: layerQ(dsum, nz, `S|${k}`), P: persistQ(p, nz) });
  }
  return out;
}

// ---------- pass: score
if (PASS !== "score") throw new Error(`unknown --pass ${PASS}`);
const centre = 0.75;
const kres = { centre, rule: "T3b: k drawn triangular(0.5, 0.75, 1.0), the T0 evidence range (P5); no k test" };
const { rows: all, stats } = loadDraws(centre);
const t0 = Date.now();

// primary mix back-test
const primWithTotal = scoreRows(all, undefined, true);
const prim = primWithTotal.filter((r) => r.t !== "t14"), primTotal = primWithTotal.filter((r) => r.t === "t14");
const primState = stateRows(prim, all);
const stableRows = new Set((JSON.parse(readFileSync(`${T3DIR}/stable_rows.json`, "utf8")) as { keys: string[] }).keys);
const mm = prim.filter((r) => r.t !== "u1"), mmState = primState.filter((r) => r.t !== "u1");
const by = <K extends string>(rows: Scored[], f: (r: Scored) => K) => { const m: Record<string, Scored[]> = {}; for (const r of rows) (m[f(r)] ??= []).push(r); return m; };
const gatesBy = (rows: Scored[], f: (r: Scored) => string) => Object.fromEntries(Object.entries(by(rows, f)).sort().map(([k, rs]) => [k, gates(rs, { is: 0.01 }, "county")]));
const primary = {
  county_pooled: gates(prim, { is: 0.01 }, "county"), state_pooled: gates(primState, { is: 0.03 }, "state"),
  missing_middle_county: gates(mm, { is: 0.01 }, "county"), missing_middle_state: gates(mmState, { is: 0.03 }, "state"),
  total_1_4_county_reported: gates(primTotal, { is: 0.01 }, "county"),
  stable_reporters_county_reported: gates(prim.filter((r) => stableRows.has(`${r.geoid}|${r.origin}`)), { is: 0.01 }, "county"),
  by_type_county: gatesBy(prim, (r) => r.t),
  by_county_type_county: gatesBy(prim, (r) => r.cls!),
  by_size_band_county: gatesBy(prim, (r) => r.band!),
  by_origin_county: gatesBy(prim, (r) => String(r.origin)),
  by_type_state: Object.fromEntries(SCORED_TYPES.map((t) => [t, gates(primState.filter((r) => r.t === t), { is: 0.03 }, "state")])),
};
const primaryPass = allPass(primary.county_pooled) && allPass(primary.state_pooled);
const shareErr = (() => {
  const g = new Map<string, Record<string, Scored>>();
  for (const r of prim) { const k = `${r.geoid}|${r.origin}`; const m = g.get(k) ?? {}; m[r.t] = r; g.set(k, m); }
  let eL = 0, eP = 0, n = 0;
  for (const m of g.values()) { if (!m.u1 || !m.u2 || !m.u34) continue; const y = m.u1.y + m.u2.y + m.u34.y; if (!(y > 0)) continue;
    const sh = (m.u2.y + m.u34.y) / y, l = m.u1.L.p50 + m.u2.L.p50 + m.u34.L.p50, p = m.u1.P.p50 + m.u2.P.p50 + m.u34.P.p50;
    eL += Math.abs((l > 0 ? (m.u2.L.p50 + m.u34.L.p50) / l : 0) - sh); eP += Math.abs((p > 0 ? (m.u2.P.p50 + m.u34.P.p50) / p : 0) - sh); n++; }
  return { county_origins: n, layer: +(eL / n).toFixed(4), persistence: +(eP / n).toFixed(4) };
})();

// levels rate-response arm vs the current model (outputs/g0/bt_rows.json)
const bt = (JSON.parse(readFileSync("outputs/g0/bt_rows.json", "utf8")) as { rows: { o: number; g: string; a: number; m: number; p10: number; p90: number }[] }).rows;
const ratio = new Map<string, number>();
for (const c of all) {
  if (c.years.length < 5) continue;
  const o14 = slot(c, 8), r = new Float64Array(DRAWS);
  for (let d = 0; d < DRAWS; d++) { let s = 0; for (let yi = 0; yi < 5; yi++) s += slot(c, 3 + yi)[d]!; r[d] = o14[d]! > 0 ? s / (5 * o14[d]!) : 1; }
  ratio.set(`${c.geoid}|${c.origin}`, median([...r]));
}
const l1rows: Scored[] = [];
for (const r of bt) {
  const g = String(r.g).padStart(5, "0"), k = `${g}|${r.o}`;
  if (!ratio.has(k) || masked.has(g.slice(0, 2)) || locked.has(g)) continue;
  if (range(r.o + 1, r.o + 5).some((y) => isSealed(g, y, sealRules))) continue; // no window touching a sealed county-year
  const x = ratio.get(k)!;
  l1rows.push({ state: g.slice(0, 2), geoid: g, origin: r.o, t: "total", y: r.a, L: { p10: r.p10 * x, p25: NaN, p50: r.m * x, p75: NaN, p90: r.p90 * x }, P: { p10: r.p10, p25: NaN, p50: r.m, p75: NaN, p90: r.p90 } });
}
const l1State = Object.entries(by(l1rows, (r) => `${r.state}|${r.origin}`)).map(([, rs]) => {
  const s = (f: (r: Scored) => number) => rs.reduce((a, r) => a + f(r), 0);
  return { state: rs[0]!.state, geoid: rs[0]!.state, origin: rs[0]!.origin, t: "total", y: s((r) => r.y),
    L: { p10: s((r) => r.L.p10), p25: NaN, p50: s((r) => r.L.p50), p75: NaN, p90: s((r) => r.L.p90) }, P: { p10: s((r) => r.P.p10), p25: NaN, p50: s((r) => r.P.p50), p75: NaN, p90: s((r) => r.P.p90) } };
});
const levels = { county: l1rows.length ? gates(l1rows, { is: 0.01 }, "county") : null, state: l1State.length ? gates(l1State, { is: 0.03 }, "state") : null,
  by_origin_county: gatesBy(l1rows, (r) => String(r.origin)),
  notes: ["state level sums the county quantiles (too wide for both arms alike)", "no WIS: the current model's rows keep p10, p50 and p90 only", "r applies to the whole total, 5+ units included"],
  ratio_median: +median([...ratio.values()]).toFixed(4) };

// rate check 2021 → 2023 (origin 2019, every scored state)
const stable = new Set((JSON.parse(readFileSync(`${T3DIR}/stable_2019_2023.json`, "utf8")) as { geoids: string[] }).geoids);
const builder = JSON.parse(readFileSync("validation/builder_rule.json", "utf8")) as { factor_by_start_year: Record<string, number> };
if (builder.factor_by_start_year["2019"] === undefined) throw new Error("builder_rule.json: no factor for start year 2019");
const stTot = new Map<string, Map<number, number>>();
for (const r of allPermits) { const s = r.geoid.slice(0, 2); const m = stTot.get(s) ?? new Map(); m.set(r.year, (m.get(r.year) ?? 0) + u14(r)); stTot.set(s, m); }
const rateStates: Record<string, unknown> = {};
let insideN = 0, isLsum = 0, isBsum = 0, nStates = 0;
for (const st of [...new Set(all.filter((c) => c.origin === 2019).map((c) => c.state))].sort()) {
  const cs = all.filter((c) => c.origin === 2019 && c.state === st && stable.has(c.geoid) && sumYears(c.geoid, [2021], "t14") !== null && sumYears(c.geoid, [2023], "t14") !== null);
  if (!cs.length) continue;
  const y21 = cs.reduce((a, c) => a + sumYears(c.geoid, [2021], "t14")!, 0), y23 = cs.reduce((a, c) => a + sumYears(c.geoid, [2023], "t14")!, 0);
  const obs = Math.log((y23 + 1) / (y21 + 1));
  const lch = new Float64Array(DRAWS);
  for (let d = 0; d < DRAWS; d++) { let a21 = 0, a23 = 0; for (const c of cs) { a21 += slot(c, 3 + c.years.indexOf(2021))[d]!; a23 += slot(c, 3 + c.years.indexOf(2023))[d]!; } lch[d] = Math.log((a23 + 1) / (a21 + 1)); }
  const nz: number[] = [];
  for (const [s2, m] of stTot) { if (s2 === st) continue; for (let yy = 2000; yy + 2 <= 2019; yy++) { const a0 = m.get(yy), a2 = m.get(yy + 2); if (a0 !== undefined && a2 !== undefined) nz.push(Math.log((a2 + 1) / (a0 + 1))); } }
  const nzc = centred(nz);
  const rr = makeRng(keySeed(`rate|${st}`));
  const xs: number[] = []; for (let d = 0; d < DRAWS; d++) for (let j = 0; j < NOISE_PICKS; j++) xs.push(lch[d]! + nzc[Math.floor(rr() * nzc.length)]!);
  xs.sort((a, b) => a - b);
  const lq = { p10: q7(xs, 0.1), p90: q7(xs, 0.9) }, bq = { p10: q7(nzc, 0.1), p90: q7(nzc, 0.9) }; // builder rule: change 0 from origin 2019
  const isr = (x: number, q: { p10: number; p90: number }) => q.p90 - q.p10 + (x < q.p10 ? 10 * (q.p10 - x) : 0) + (x > q.p90 ? 10 * (x - q.p90) : 0);
  const ins = obs >= lq.p10 && obs <= lq.p90;
  insideN += ins ? 1 : 0; isLsum += isr(obs, lq); isBsum += isr(obs, bq); nStates++;
  rateStates[st] = { stable_counties: cs.length, observed_log_change: +obs.toFixed(4), layer_80: [+lq.p10.toFixed(4), +lq.p90.toFixed(4)], layer_median_draw: +median([...lch]).toFixed(4),
    builder_80: [+bq.p10.toFixed(4), +bq.p90.toFixed(4)], inside_layer_80: ins, interval_score_layer: +isr(obs, lq).toFixed(4), interval_score_builder: +isr(obs, bq).toFixed(4) };
}
const rateCheck = { states_scored: nStates, states: rateStates, inside_share: +(insideN / Math.max(1, nStates)).toFixed(3), mean_is_layer: +(isLsum / Math.max(1, nStates)).toFixed(4),
  mean_is_builder: +(isBsum / Math.max(1, nStates)).toFixed(4), pass: nStates > 0 && insideN / nStates >= 0.7 && isLsum < isBsum, five_plus_share: "not tested: outside this layer (declared deviation)" };

// no apartments on single-family streets
const fiveDiff: number[] = [];
for (const c of all) {
  if (!(c.single >= 0.8) || c.years.length < 3) continue;
  const tot = sumYears(c.geoid, c.years.slice(0, 3), "t14"), five = sumYears(c.geoid, c.years.slice(0, 3), "u5p");
  if (tot === null || five === null || !(tot + five > 0)) continue;
  fiveDiff.push(0 - five / (tot + five)); // the layer's 5+ share is 0: unitsByType throws if a 5+ option ever gets a share
}
const fd = fiveDiff.sort((a, b) => a - b);
const noApartments = { counties: fd.length, layer_5plus_share: 0, median_excess_points: fd.length ? +(100 * q7(fd, 0.5)).toFixed(2) : null, p90_excess_points: fd.length ? +(100 * q7(fd, 0.9)).toFixed(2) : null,
  pass: !fd.length || (q7(fd, 0.5) <= 0.02 && q7(fd, 0.9) <= 0.05), unit_test: "tests/model/turbo-choice.test.ts and tests/model/turbo-t3.test.ts; unitsByType throws on any 5+ share" };

// --- 7. retrocasts (tuning cases, informational)
const retrocasts: Record<string, unknown> = {};
for (const R of RETRO) {
  const fit = fitted[`${R.state}|${R.origin}`];
  if (!fit) throw new Error(`retrocast ${R.id}: no fitted nest scales`);
  retrocasts[R.id] = await retroOne(R, fit, PRE.brake.comps_full_per_1000);
  console.log(`  retrocast ${R.id}: ${JSON.stringify(retrocasts[R.id])}`);
}

const results = { experiment: "E-178", decision: "D-240", prereg: PREREG, prereg_sha256: createHash("sha256").update(readFileSync(PREREG)).digest("hex"),
  code_commit: execSync("git rev-parse HEAD", { encoding: "utf8" }).trim(), second_look: "T3b: the second look at T3, designed after T3's failure was seen (docs/TURBO-T3-DIAGNOSIS.md)", draws: DRAWS, seed: SEED, origins: ORIGINS,
  county_origins: all.length, states: new Set(all.map((c) => c.state)).size,
  calibration: { county_origins_without_anchor: stats.skipped, owner_floored_draw_share: +(stats.ownerFloored / (all.length * DRAWS)).toFixed(4), not_converged_draw_share: +(stats.notConverged / (all.length * DRAWS)).toFixed(4) },
  fitted_nest_scales: fitted, pass_through: kres, primary, primary_pass_d211: primaryPass, missing_middle_share_error: shareErr,
  levels_rate_response: levels, rate_check: rateCheck, no_apartments: noApartments, retrocasts,
  notes: ["California ADU actual: the sum of HCD's county table over the scored counties, which can differ from a statewide total", "masked states are not run (D-157)"] };
writeFileSync(`${T3DIR}/rows.json`, JSON.stringify({ primary: prim, primary_state: primState, levels: l1rows }) + "\n");
writeFileSync("validation/turbo/t3b_results.json", JSON.stringify(results, null, 1) + "\n");
console.log(JSON.stringify({ centre, primary_pass_d211: primaryPass, rate_check_pass: rateCheck.pass, no_apartments: noApartments.pass }));
console.log(`score done in ${((Date.now() - t0) / 1000).toFixed(0)} s -> validation/turbo/t3b_results.json`);
