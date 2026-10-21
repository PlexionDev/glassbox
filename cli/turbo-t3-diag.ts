/**
 * Turbocharger T3 diagnosis (D-240; Paul 2026-10-21): the four items Paul named, on development data only
 * (docs/TURBO-T3-DIAGNOSIS.md): origin data (years up to each origin) and the four tuning retrocasts. No T3 back-test
 * error on a scored window is computed; validation/turbo/t3_results.json is not read. Uses T3's code as registered.
 * Output: validation/turbo/t3_diagnosis.json.  Usage: node cli/turbo-t3-diag.ts
 */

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
const PRE = JSON.parse(readFileSync("validation/turbo/t3_prereg.json", "utf8")) as {
  national: { origins: number[]; data_dir: string }; draws: number; seed: number; pass_through_test: { origins: number[] }; retrocasts_fit_keys: string[] };
const DRAWS = PRE.draws, SEED = PRE.seed, LAND_FILE = "data/frozen/fhfa_land/fhfa_land_county.parquet";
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
const T3DIR = "outputs/turbo/t3";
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
function runCounty(U: Unit, P: NonNullable<ReturnType<typeof prepCounty>>, c: Unit["T1"]["counties"][number], kf: (d: DrawInputs) => number, years: number[],
                   gridPts: { s: number; l: number }[], stats: { ownerFloored: number; notConverged: number }) {
  const T0 = U.T1.T0, base = U.T1.draws;
  const dsAt = (T: number) => base.map((d) => ({ ...d, k: kf(d), treasury: T, treasury0: T0 }));
  const originDs = dsAt(T0);
  const cells0 = P.cellsAt(originDs), own0 = P.ownerAt(originDs);
  const yearCells = years.map((y) => { const ds = dsAt(treasury.get(y)!); return { cells: P.cellsAt(ds), owner: P.ownerAt(ds) }; });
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

// =====================================================================================================================
// Diagnosis (development data only)
// =====================================================================================================================
const fittedT3 = JSON.parse(readFileSync("outputs/turbo/t3/fitted.json", "utf8")) as Record<string, { s: number; l: number }>; // T3's fit: training windows ending by each origin
const r3 = (x: number) => +x.toFixed(3);
const out: Record<string, unknown> = { what: "T3 diagnosis on development data (docs/TURBO-T3-DIAGNOSIS.md)" };

// 1 and 3. Anchors and the thin-type rule, at every origin (origin data only)
const anchor: Record<string, unknown> = {};
let n = 0; const thin = { u1: 0, u2: 0, u34: 0 }, ownZeroTargetPos = { u2: 0, u34: 0 }, ownZero = { u2: 0, u34: 0 };
let sumOwn34 = 0, sumTgt34 = 0, sumOwn14 = 0;
const logRatio34: number[] = [];
for (const o of ORIGINS) for (const st of await statesOf(o)) {
  const U = await prepUnit(dirOf(o), st, o);
  for (const c of U.T1.counties) {
    if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) continue; n++;
    for (const t of SCORED_TYPES) if (P.pre[t] < THIN) thin[t]++;
    for (const t of ["u2", "u34"] as const) if (P.pre[t] === 0) { ownZero[t]++; if (P.targets[t] > 0) ownZeroTargetPos[t]++; }
    sumOwn34 += P.pre.u34 / 3; sumTgt34 += P.targets.u34; sumOwn14 += P.pre.t14 / 3;
    if (P.pre.u34 < THIN) logRatio34.push(Math.log((P.targets.u34 * 3 + 1) / (P.pre.u34 + 1)));
  }
}
anchor.county_origins = n;
anchor.share_thin_by_type = { u1: r3(thin.u1 / n), u2: r3(thin.u2 / n), u34: r3(thin.u34 / n) };
anchor.own_history_zero = { u2: r3(ownZero.u2 / n), u34: r3(ownZero.u34 / n) };
anchor.own_zero_but_target_positive = { u2: r3(ownZeroTargetPos.u2 / Math.max(1, ownZero.u2)), u34: r3(ownZeroTargetPos.u34 / Math.max(1, ownZero.u34)) };
anchor.thin_u34_median_log_ratio_target_to_own = r3(median(logRatio34));
anchor.aggregate_u34_target_vs_own = { own_per_year: Math.round(sumOwn34), target_per_year: Math.round(sumTgt34), share_of_1_4_own: r3(sumOwn34 / sumOwn14), share_of_1_4_target: r3(sumTgt34 / sumOwn14) };
out.anchors_and_thin_rule = anchor;

// 1. Were the anchors applied? Origin 2019: calibrated origin units vs targets, every county (T3's fitted scales)
{
  const o = 2019; let within = 0, m = 0; const stats = { ownerFloored: 0, notConverged: 0 };
  for (const st of await statesOf(o)) {
    const U = await prepUnit(dirOf(o), st, o); const f = fittedT3[`${st}|${o}`]!;
    for (const c of U.T1.counties) {
      if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) continue; m++;
      const [g] = runCounty(U, P, c, (d) => d.k, [], [{ s: f.s, l: f.l }], stats);
      const tgt = P.targets.u1 + P.targets.u2 + P.targets.u34;
      if (Math.abs(median([...g!.orig]) / Math.max(tgt, 0.15) - 1) < 0.01) within++;
    }
  }
  out.anchors_applied_origin_2019 = { counties: m, share_origin_within_1pct_of_target: r3(within / m), ...stats, draws_per_county: DRAWS };
}

// 4. Rate response: the layer's change in 1-4 units for +1 point on the 10-year Treasury at origin 2019, vs history
{
  const o = 2019; const sem: number[] = [], semNoOwner: number[] = []; let A0 = 0, A1 = 0, O0 = 0, O1 = 0;
  for (const st of await statesOf(o)) {
    const U = await prepUnit(dirOf(o), st, o); const f = fittedT3[`${st}|${o}`]!;
    const T0 = U.T1.T0;
    for (const c of U.T1.counties) {
      if (locked.has(c.geoid)) continue; const P = prepCounty(U, c); if (!P) continue;
      const ds0 = U.T1.draws, ds1 = U.T1.draws.map((d) => ({ ...d, treasury: T0 + 0.01, treasury0: T0 }));
      const c0 = P.cellsAt(ds0), c1 = P.cellsAt(ds1), w0 = P.ownerAt(ds0), w1 = P.ownerAt(ds1);
      const x0: number[] = [], x1: number[] = [], y0: number[] = [], y1: number[] = [];
      for (let d = 0; d < DRAWS; d++) {
        const lam = P.lam(f.l, d);
        const { cal } = calibrateWithOwner(c0[d]!, P.targets, w0[d]!, f.s, lam, ALLOWED);
        const u0 = unitsByType(c0[d]!, cal.alpha, ALLOWED, f.s, lam), u1 = unitsByType(c1[d]!, cal.alpha, ALLOWED, f.s, lam);
        const ch0 = u0.u1 + u0.u2 + u0.u34, ch1 = u1.u1 + u1.u2 + u1.u34;
        const ow0 = Math.min(w0[d]!, u0.vacantFree), ow1 = Math.min(w1[d]!, u1.vacantFree);
        x0.push(ch0 + ow0); x1.push(ch1 + ow1); y0.push(ch0); y1.push(ch1);
      }
      const a0 = median(x0), a1 = median(x1);
      if (a0 > 0) sem.push(Math.log(a1 / a0));
      if (median(y0) > 0) semNoOwner.push(Math.log(median(y1) / median(y0)));
      A0 += a0; A1 += a1; O0 += a0 - median(y0); O1 += a1 - median(y1);
    }
  }
  // history: national 1-4 permits (non-masked, sealed out, locked out), annual log change vs the change in the 10-year Treasury, 2001-2011
  const nat = new Map<number, number>(); for (const r of allPermits) if (r.year <= 2011) nat.set(r.year, (nat.get(r.year) ?? 0) + u14(r));
  const xs: number[] = [], ys: number[] = [];
  for (let y = 2001; y <= 2011; y++) { xs.push(100 * (treasury.get(y)! - treasury.get(y - 1)!)); ys.push(Math.log(nat.get(y)! / nat.get(y - 1)!)); }
  const mx = xs.reduce((a, b) => a + b, 0) / xs.length, my = ys.reduce((a, b) => a + b, 0) / ys.length;
  const slope = xs.reduce((a, x, i) => a + (x - mx) * (ys[i]! - my), 0) / xs.reduce((a, x) => a + (x - mx) ** 2, 0);
  out.rate_response = { layer_origin_2019_plus_1pt: { median_county_log_change: r3(median(sem)), aggregate_log_change: r3(Math.log(A1 / A0)), median_county_without_owner_channel: r3(median(semNoOwner)),
      owner_channel_share_of_origin_units: r3(O0 / A0), owner_channel_log_change: r3(Math.log(O1 / O0)) },
    history_2001_2011: { slope_log_change_per_point: r3(slope), years: xs.length, note: "national 1-4 unit permits; a bust-dominated window, so the slope mixes the rate effect with the cycle" } };
}

// 2. The borrowed single-family constant for legalised 2-4 units (tuning retrocasts)
{
  const res: Record<string, unknown> = {};
  const cases = [
    { id: "portland_rip_2020", folder: "data/asof/portland_rip_2020", state: "41", origin: 2019, county: "41051", place: "4159000", share: 1, years: range(2021, 2025), triplex: false, parking0: true },
    { id: "mpls_2040_2019", folder: "data/asof/mpls_2040_2019", state: "27", origin: 2018, county: "27053", place: "2743000", share: 1, years: range(2020, 2024), triplex: true, parking0: true },
    { id: "austin_home_2023", folder: "data/asof/austin_home_2023", state: "48", origin: 2022, county: "48453", place: "4805000", share: 0.9376, years: [2024, 2025], triplex: true, parking0: false },
  ];
  for (const R of cases) {
    const U = await prepUnit(R.folder, R.state, R.origin); const f = fittedT3[`${R.state}|${R.origin}`]!;
    const c = U.T1.counties.find((x) => x.geoid === R.county)!; const P = prepCounty(U, c)!;
    const place = (await read<Record<string, unknown>>(R.folder, "acs5_housing")).find((x) => String(x.geoid) === R.place)!;
    const share = num(place.units_1_detached) * R.share / P.sfLots;
    const T0 = U.T1.T0;
    const o0 = U.T1.draws.map((d) => ({ ...d, treasury: T0, treasury0: T0 })), c0 = P.cellsAt(o0), w0 = P.ownerAt(o0);
    const scale: Partial<Record<OptionId, number>> = R.triplex ? { fourplex: 0.75 } : {};
    const yc = R.years.map((y) => P.cellsAt(U.T1.draws.map((d) => ({ ...d, treasury: treasury.get(y)!, treasury0: T0, ...(R.parking0 ? { parkingPerUnit: 0 } : {}) })), scale));
    const tot = { borrowed: [] as number[], own: [] as number[] }, al = { u1: [] as number[], u2: [] as number[], u34: [] as number[] };
    for (let d = 0; d < DRAWS; d++) {
      const lam = P.lam(f.l, d);
      const { cal } = calibrateWithOwner(c0[d]!, P.targets, w0[d]!, f.s, lam, ALLOWED);
      const a = cal.alpha; al.u1.push(a.u1); al.u2.push(a.u2); al.u34.push(a.u34);
      const aR = { u1: a.u1, u2: Math.max(a.u2, a.u1), u34: Math.max(a.u34, a.u1) };
      let b = 0, w = 0;
      for (const cells of yc) { const ub = unitsByType(cells[d]!, aR, ALLOWED, f.s, lam), uo = unitsByType(cells[d]!, a, ALLOWED, f.s, lam); b += (ub.u2 + ub.u34) * share; w += (uo.u2 + uo.u34) * share; }
      tot.borrowed.push(b); tot.own.push(w);
    }
    const actual = (JSON.parse(readFileSync(`validation/retrocasts/${R.id}/score.json`, "utf8")) as { actual: number }).actual;
    res[R.id] = { actual_2_4_units: actual, layer_median_borrowed_constant: Math.round(median(tot.borrowed)), layer_median_own_constants: Math.round(median(tot.own)),
      constants_median: { u1: r3(median(al.u1)), u2: r3(median(al.u2)), u34: r3(median(al.u34)) }, county_own_2_4_permits_3yr: P.pre.u2 + P.pre.u34,
      acs_2_4_unit_homes_per_1000: r3(1000 * (num(U.acsBy.get(R.county)!.units_2) + num(U.acsBy.get(R.county)!.units_3_4)) / num(U.acsBy.get(R.county)!.housing_units)), uncapped: true };
  }
  out.borrowed_single_family_constant = res;
}
writeFileSync("validation/turbo/t3_diagnosis.json", JSON.stringify(out, null, 1) + "\n");
console.log(JSON.stringify(out, null, 1));
