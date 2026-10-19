/**
 * G1 back-test (D-209, E-155): fits G1 at each origin with only the data public by its information date, simulates
 * five target years, and writes county and state rows in the champion back-test's row shape for the E-155 scorer
 * (pipeline/g1_score.py). Registered specification: validation/g1/e155_prereg.json; design: docs/G1-DESIGN.md.
 *
 * What:   For each origin o (A0 = o, the last year with a public annual file) and each state outside the masked
 *         (ever-sealed) states:
 *           seasonal factors (median quarter-of-year log deviation; partially pooled toward the other states);
 *           national growth g_N, damping phi_N by multi-step loss (H = 20 quarters); residuals e_N;
 *           lambda_s by least absolute deviations of g_s on the national-excluding-own growth (through the origin,
 *           alpha = 0), with a block-bootstrap SE, pooled toward the other states; state deviation u_s, phi_s by
 *           multi-step loss with a bootstrap SE, pooled; residuals e_s;
 *           calib_s = median log(annual county-table state total / sum of quarters), pooled;
 *           county shares: beta_i - 1 = OLS slope of the annual share change on the state's growth (15-year window,
 *           intercept estimated and dropped), pooled within state x county type (>= 10 counties) else toward the
 *           other states' counties of that type; centred so the share-weighted mean beta is 1; residual pools 1991-A0.
 *         Registered defaults: m = alpha = kappa = 0, rho = 1, gamma (county year-to-date signal) = 0, block length
 *         2 years, no width factor, typical economy. Locked-family counties: never fitted or scored; pooled beta,
 *         zero residuals, their origin share only (so the state sums). Simulation: cli/g1-sim.ts simulate, one call per
 *         state with the same seed (the national path is shared through common random numbers).
 * Geometry: champion = information date 1 June o+1, targets o+1..o+5; production = 1 October o+1, targets o+2..o+6.
 * Inputs: outputs/g1/g1_inputs.json (pipeline/g1_data.py export); data/processed/{acs5_housing,county_land_area}.parquet
 *         (county types, as cli/baseline-backtest.ts); the champion's state rows (--champion-state) for the county
 *         sets summed into each state row.
 * Output: --out JSON: county rows {o, g, s, t, a, q (p05-p95 of the five-year total), y (per target year p10/p25/p50/
 *         p75/p90)}, state rows {o, s, a, q}, fitted values by origin and state (no masked state is processed).
 * Usage:  node cli/g1-backtest.ts --geometry champion|production --origins 2005,...,2020 --champion-state <file>
 *           --out outputs/g1/g1_<geometry>.json [--draws 1000]
 */
import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { countyTypeLookup, quantiles, sortedQuantile } from "../model/index.ts";
import { estimatePhi, partialPool, phiBootstrapSe, simulate, type CountyParams, type G1Params, type StateParams } from "./g1-sim.ts";

const { values } = parseArgs({ options: {
  geometry: { type: "string", default: "champion" },
  origins: { type: "string", default: "2005,2006,2007,2008,2009,2010,2011,2012,2013,2014,2015,2016,2017,2018,2019,2020" },
  draws: { type: "string", default: "1000" },
  "champion-state": { type: "string" },
  inputs: { type: "string", default: "outputs/g1/g1_inputs.json" },
  out: { type: "string" },
  boot: { type: "string", default: "50" },
} });

const H_Q = 20, BLOCK_Q = 8, BLOCK_YEARS = 2, FIT_WINDOW = 15, FIRST_POOL_YEAR = 1988, MIN_CELL = 10, SEASONAL_YEARS = 10, START_YEARS = 3;
const GRID = Array.from({ length: 100 }, (_, i) => i / 100);
const PROD = values.geometry === "production";
if (!["champion", "production"].includes(values.geometry!)) throw new Error("--geometry champion|production");
const DRAWS = Number(values.draws), BOOT = Number(values.boot);

type QRow = [number, number, number, string]; // year, quarter, units, available
interface Inputs { national: QRow[]; states: Record<string, QRow[]>; counties: Record<string, { state: string; locked: boolean; units: Record<string, number> }> }

const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)]! + (s[Math.ceil((s.length - 1) / 2)]! - s[Math.floor((s.length - 1) / 2)]!) / 2 : NaN; };
const mad = (xs: number[]) => { const m = median(xs); return 1.4826 * median(xs.map((x) => Math.abs(x - m))); };
const r4 = (x: number) => Math.round(x * 1e4) / 1e4;

/** Weighted median of ratios: the least-absolute-deviation slope through the origin of y on x. */
function ladSlope(y: number[], x: number[]): number {
  const pts = y.map((v, i) => ({ r: v / x[i]!, w: Math.abs(x[i]!) })).filter((p) => p.w > 1e-12 && Number.isFinite(p.r)).sort((a, b) => a.r - b.r);
  const tot = pts.reduce((a, p) => a + p.w, 0);
  let acc = 0;
  for (const p of pts) { acc += p.w; if (acc >= tot / 2) return p.r; }
  return 1;
}

/** Shrink a held-out unit's estimate toward the other units (pooling hyperparameters fitted without it, D-136). */
function shrinkHeldOut(own: number, ownSe2: number, others: number[], othersSe2: number[]): number {
  const ok = others.map((v, i) => [v, othersSe2[i]!] as const).filter(([v, s]) => Number.isFinite(v) && Number.isFinite(s));
  if (ok.length < 2) return Number.isFinite(own) ? own : 1;
  const r = partialPool(ok.map((p) => p[0]), ok.map((p) => p[1]));
  if (!Number.isFinite(own) || !Number.isFinite(ownSe2)) return r.mean;
  const w = r.tau2 === 0 ? 0 : r.tau2 / (r.tau2 + ownSe2);
  return w * own + (1 - w) * r.mean;
}

interface Series { key: number[]; u: number[] } // key = 4 * year + (quarter - 1), consecutive
function usable(rows: QRow[], info: string): Map<number, number> {
  const m = new Map<number, number>();
  for (const [y, q, u, av] of rows) {
    if (!av) throw new Error(`quarter ${y}Q${q} has no availability date`);
    if (av <= info) m.set(4 * y + q - 1, u);
  }
  return m;
}

/** Quarter-of-year log deviations from each complete training year's mean (est and se^2 per quarter). */
function seasonalRaw(m: Map<number, number>, lastYear: number): { est: number[]; se2: number[] } {
  const d: number[][] = [[], [], [], []];
  for (let y = Math.max(FIRST_POOL_YEAR, lastYear - SEASONAL_YEARS + 1); y <= lastYear; y++) {
    const v = [0, 1, 2, 3].map((q) => m.get(4 * y + q));
    if (v.some((x) => x === undefined)) continue;
    const l = v.map((x) => Math.log(x! + 1)), mu = l.reduce((a, b) => a + b, 0) / 4;
    l.forEach((x, q) => d[q]!.push(x - mu));
  }
  return { est: d.map(median), se2: d.map((xs) => (mad(xs) ** 2 * Math.PI) / (2 * Math.max(1, xs.length))) };
}

function adjustedLog(m: Map<number, number>, seas: number[], keys: number[]): number[] {
  return keys.map((k) => Math.log(m.get(k)! + 1) - seas[k % 4]!);
}

/** Block bootstrap SE of the LAD slope (blocks of BLOCK_Q consecutive quarters). */
function ladSe(y: number[], x: number[], seed: number): number {
  const n = y.length, starts = n - BLOCK_Q + 1, est: number[] = [];
  if (starts < 2) return Infinity;
  let s = seed >>> 0;
  const rnd = () => { s = (Math.imul(s ^ (s >>> 15), 0x2c1b3c6d) + 0x9e3779b9) >>> 0; return s / 4294967296; };
  for (let b = 0; b < BOOT; b++) {
    const yy: number[] = [], xx: number[] = [];
    while (yy.length < n) { const s0 = Math.floor(rnd() * starts); for (let i = 0; i < BLOCK_Q; i++) { yy.push(y[s0 + i]!); xx.push(x[s0 + i]!); } }
    est.push(ladSlope(yy, xx));
  }
  const mu = est.reduce((a, v) => a + v, 0) / est.length;
  return Math.sqrt(est.reduce((a, v) => a + (v - mu) ** 2, 0) / (est.length - 1));
}

async function readParquet<T>(file: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(file), columns })) as T[];
}

async function main(): Promise<void> {
  const inp = JSON.parse(readFileSync(values.inputs!, "utf8")) as Inputs;
  const champ = values["champion-state"] ? (JSON.parse(readFileSync(values["champion-state"], "utf8")) as { rows: { o: number; s: string; a: number; g: string[] }[] }).rows : [];
  const champSet = new Map(champ.map((r) => [`${r.o}|${r.s}`, r]));
  const acs = new Map((await readParquet<{ geoid: string; housing_units: number | null }>("data/processed/acs5_housing.parquet", ["geoid", "housing_units"])).map((r) => [r.geoid, r.housing_units ?? 0]));
  const land = new Map((await readParquet<{ geoid: string; land_sqmi: number }>("data/processed/county_land_area.parquet", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const cls = countyTypeLookup([...new Set([...acs.keys(), ...land.keys()])].map((g) => ({ geoid: g, housingUnits: acs.get(g) ?? 0, landSqmi: land.get(g) ?? 0 })));
  const states = Object.keys(inp.states).sort();
  const countyRows: unknown[] = [], stateRows: unknown[] = [], fits: unknown[] = [];
  for (const o of values.origins!.split(",").map(Number)) {
    const info = PROD ? `${o + 1}-10-01` : `${o + 1}-06-01`;
    const target = PROD ? [1, 2, 3, 4, 5] : [0, 1, 2, 3, 4]; // output-year indices (0 = the bridge year o+1)
    const annualOk = (y: number) => `${y + 1}-06-01` <= info;
    const nat = usable(inp.national, info);
    const sMaps = new Map(states.map((s) => [s, usable(inp.states[s]!, info)]));
    // Complete training years (every quarter of the nation and every state public) and the bridge year's quarters.
    const complete = (m: Map<number, number>, y: number) => [0, 1, 2, 3].every((q) => m.has(4 * y + q));
    let lastY = o;
    while (!(complete(nat, lastY) && states.every((s) => complete(sMaps.get(s)!, lastY)))) lastY--;
    if (lastY !== o) throw new Error(`origin ${o}: year ${o} quarters not all public by ${info}`);
    let obs = 0;
    while (obs < 3 && nat.has(4 * (o + 1) + obs) && states.every((s) => sMaps.get(s)!.has(4 * (o + 1) + obs))) obs++;
    const keysTo = (endKey: number) => Array.from({ length: endKey - 4 * FIRST_POOL_YEAR + 1 }, (_, i) => 4 * FIRST_POOL_YEAR + i);
    const lastKey = 4 * (o + 1) + obs - 1; // last public quarter
    const keys = keysTo(lastKey);
    const years = o - FIRST_POOL_YEAR + 1; // pool years FIRST_POOL_YEAR..o
    // Seasonal factors: raw per unit, pooled toward the other states; the nation uses its own.
    const sRaw = new Map(states.map((s) => [s, seasonalRaw(sMaps.get(s)!, o)]));
    const nRaw = seasonalRaw(nat, o);
    const centre = (v: number[]) => { const mu = v.reduce((a, b) => a + b, 0) / 4; return v.map((x) => x - mu); };
    const nSeas = centre(nRaw.est);
    const gOf = (lv: number[]) => lv.map((v, i) => (i === 0 ? NaN : v - lv[i - 1]!));
    const xN = adjustedLog(nat, nSeas, keys), gN = gOf(xN);
    const gNfit = gN.slice(1);
    const phiN = estimatePhi(gNfit, 0, gNfit.map((_, i) => i), H_Q, GRID);
    const eN = gN.map((g, i) => (i < 2 ? NaN : g - phiN * gN[i - 1]!));
    const meanF = (xs: number[]) => { const f = xs.filter((v) => Number.isFinite(v)); return f.reduce((a, b) => a + b, 0) / f.length; };
    // Residuals centred to mean zero (no drift carried: m = alpha = 0 and the recent level held, D-068).
    const eNc = (() => { const m0 = meanF(eN); return eN.map((v) => v - m0); })();
    // Per-state raw estimates (the pooling for each state uses the others).
    type Raw = { seas: number[]; lam: number; lamSe2: number; phi: number; phiSe2: number; calib: number; calibSe2: number; xS: number[]; gS: number[]; gEx: number[] };
    const raw = new Map<string, Raw>();
    const stateTotals = new Map<string, Map<number, number>>(); // county-table state sums
    for (const [g, c] of Object.entries(inp.counties)) {
      const m = stateTotals.get(c.state) ?? stateTotals.set(c.state, new Map()).get(c.state)!;
      for (const [y, u] of Object.entries(c.units)) if (annualOk(Number(y))) m.set(Number(y), (m.get(Number(y)) ?? 0) + u);
      void g;
    }
    for (const s of states) {
      const sm = sMaps.get(s)!;
      const seas = centre(sRaw.get(s)!.est.map((e, q) => shrinkHeldOut(e, sRaw.get(s)!.se2[q]!, states.filter((x) => x !== s).map((x) => sRaw.get(x)!.est[q]!), states.filter((x) => x !== s).map((x) => sRaw.get(x)!.se2[q]!))));
      const xS = adjustedLog(sm, seas, keys), gS = gOf(xS);
      const ex = new Map(keys.map((k) => [k, nat.get(k)! - sm.get(k)!]));
      const exRaw = seasonalRaw(ex, o);
      const gEx = gOf(adjustedLog(ex, centre(exRaw.est), keys));
      const yy = gS.slice(1), xx = gEx.slice(1);
      const lam = ladSlope(yy, xx), lamSe = ladSe(yy, xx, 155 + Number(s) * 31 + o);
      const u = yy.map((v, i) => v - lam * xx[i]!);
      const phi = estimatePhi(u, 0, u.map((_, i) => i), H_Q, GRID);
      const phiSe = phiBootstrapSe(u, 0, u.map((_, i) => i), H_Q, GRID, BOOT, BLOCK_Q, 155 + Number(s) * 7 + o);
      const st = stateTotals.get(s)!;
      const cr: number[] = [];
      for (let y = FIRST_POOL_YEAR; y <= o; y++) {
        if (!annualOk(y) || !complete(sm, y) || !st.has(y)) continue;
        const qs = [0, 1, 2, 3].reduce((a, q) => a + sm.get(4 * y + q)!, 0);
        if (qs > 0 && st.get(y)! > 0) cr.push(Math.log(st.get(y)! / qs));
      }
      raw.set(s, { seas, lam, lamSe2: lamSe ** 2, phi, phiSe2: phiSe ** 2, calib: median(cr), calibSe2: (mad(cr) ** 2 * Math.PI) / (2 * Math.max(1, cr.length)), xS, gS, gEx });
    }
    // County share responses: raw estimates for every county of the kept states (locked-family counties never fitted).
    const typeOf = new Map<string, string>();
    const bRaw = new Map<string, { b: number; se2: number; eta: Map<number, number> }>();
    for (const [g, c] of Object.entries(inp.counties)) {
      typeOf.set(g, cls(g));
      if (c.locked) continue;
      const S = stateTotals.get(c.state)!;
      const z = (y: number) => (c.units[String(y)] !== undefined && S.has(y) && annualOk(y) ? Math.log(c.units[String(y)]! + 1) - Math.log(S.get(y)! + 1) : NaN);
      const G = (y: number) => (S.has(y) && S.has(y - 1) ? Math.log(S.get(y)!) - Math.log(S.get(y - 1)!) : NaN);
      const win = Array.from({ length: FIT_WINDOW }, (_, i) => o - FIT_WINDOW + 1 + i).filter((y) => Number.isFinite(z(y)) && Number.isFinite(z(y - 1)) && Number.isFinite(G(y)));
      if (win.length < 5) continue;
      const gbar = win.reduce((a, y) => a + G(y), 0) / win.length;
      const X = win.map((y) => G(y) - gbar), Y = win.map((y) => z(y) - z(y - 1));
      const mx = X.reduce((a, b) => a + b, 0) / X.length, my = Y.reduce((a, b) => a + b, 0) / Y.length;
      const sxx = X.reduce((a, x) => a + (x - mx) ** 2, 0);
      if (sxx <= 1e-12) continue;
      const b = X.reduce((a, x, i) => a + (x - mx) * (Y[i]! - my), 0) / sxx, a0 = my - b * mx;
      const res = Y.map((y, i) => y - a0 - b * X[i]!);
      const se2 = res.reduce((a, r) => a + r * r, 0) / Math.max(1, res.length - 2) / sxx;
      const eta = new Map<number, number>();
      for (let y = 1991; y <= o; y++) if (Number.isFinite(z(y)) && Number.isFinite(z(y - 1)) && Number.isFinite(G(y))) eta.set(y, z(y) - z(y - 1) - a0 - b * (G(y) - gbar));
      const em = [...eta.values()].reduce((a, b) => a + b, 0) / Math.max(1, eta.size); // mean zero: no share drift (rho = 1)
      for (const [y, v] of eta) eta.set(y, v - em);
      bRaw.set(g, { b, se2, eta });
    }
    const seed = 155000 + o;
    for (const s of states) {
      const others = states.filter((x) => x !== s), R = raw.get(s)!;
      const lam = shrinkHeldOut(R.lam, R.lamSe2, others.map((x) => raw.get(x)!.lam), others.map((x) => raw.get(x)!.lamSe2));
      const phi = Math.min(0.99, Math.max(0, shrinkHeldOut(R.phi, R.phiSe2, others.map((x) => raw.get(x)!.phi), others.map((x) => raw.get(x)!.phiSe2))));
      const calib = shrinkHeldOut(R.calib, R.calibSe2, others.map((x) => raw.get(x)!.calib), others.map((x) => raw.get(x)!.calibSe2));
      // State residuals with the pooled lambda and phi, centred to median zero.
      const u = R.gS.map((v, i) => (i === 0 ? NaN : v - lam * R.gEx[i]!));
      const eS = u.map((v, i) => (i < 2 ? NaN : v - phi * u[i - 1]!));
      const em = meanF(eS);
      const pool = (e: number[]) => Array.from({ length: 4 * years }, (_, k) => { const v = e[k]; return v === undefined || !Number.isFinite(v) ? NaN : v; });
      const ePool = pool(eS.map((v) => v - em));
      // Counties of the state present in A0.
      const S = stateTotals.get(s)!;
      const cs = Object.entries(inp.counties).filter(([, c]) => c.state === s && c.units[String(o)] !== undefined);
      const typeMean = (t: string, excludeState: string) => {
        const ests = [...bRaw.entries()].filter(([g]) => inp.counties[g]!.state !== excludeState && typeOf.get(g) === t);
        return ests.length >= 2 ? partialPool(ests.map(([, v]) => v.b), ests.map(([, v]) => v.se2)) : null;
      };
      const tm = new Map(["rural", "suburban", "urban"].map((t) => [t, typeMean(t, s)]));
      const counties: CountyParams[] = cs.map(([g, c]) => {
        const t = typeOf.get(g)!, own = c.locked ? undefined : bRaw.get(g);
        const cell = cs.filter(([g2, c2]) => !c2.locked && bRaw.has(g2) && typeOf.get(g2) === t);
        let b: number;
        const nt = tm.get(t);
        if (cell.length >= MIN_CELL) {
          const r = partialPool(cell.map(([g2]) => bRaw.get(g2)!.b), cell.map(([g2]) => bRaw.get(g2)!.se2));
          b = own ? (r.tau2 === 0 ? r.mean : (r.tau2 / (r.tau2 + own.se2)) * own.b + (own.se2 / (r.tau2 + own.se2)) * r.mean) : r.mean;
        } else if (nt) {
          b = own ? (nt.tau2 === 0 ? nt.mean : (nt.tau2 / (nt.tau2 + own.se2)) * own.b + (own.se2 / (nt.tau2 + own.se2)) * nt.mean) : nt.mean;
        } else b = 0;
        const eta = Array.from({ length: years }, (_, k) => {
          if (c.locked) return 0; // locked-family county: no own residuals (never fitted)
          const v = own?.eta.get(FIRST_POOL_YEAR + k);
          return v === undefined ? NaN : v;
        });
        if (eta.every((v) => Number.isNaN(v))) eta.fill(0);
        // Start share: the last START_YEARS years' mean units over the state's (start_level_years, as the champion).
        const yrs3 = Array.from({ length: START_YEARS }, (_, i) => o - i).filter((y) => S.has(y));
        const cMean = yrs3.reduce((a, y) => a + (c.units[String(y)] ?? 0), 0) / yrs3.length;
        const sMean = yrs3.reduce((a, y) => a + S.get(y)!, 0) / yrs3.length;
        return { geoid: g, sbar: 0, z0: Math.log(cMean + 1) - Math.log(sMean + 1), beta: 1 + b, ytd: 0, eta };
      });
      // Centre: share-weighted mean response 1 within the state.
      const wts = counties.map((c) => Math.exp(c.z0)), wsum = wts.reduce((a, b) => a + b, 0);
      const bm = counties.reduce((a, c, i) => a + wts[i]! * (c.beta - 1), 0) / wsum;
      for (const c of counties) c.beta -= bm;
      const sGrowth = [...Array(FIT_WINDOW).keys()].map((i) => o - FIT_WINDOW + 1 + i).filter((y) => S.has(y) && S.has(y - 1)).map((y) => Math.log(S.get(y)!) - Math.log(S.get(y - 1)!));
      const lastIdx = R.xS.length - 1;
      // Start level (registered before scoring after a forecast-only check): the level whose four seasonal quarters
      // sum to the last four public quarters, so the recent level is held (D-068) and one quarter's noise is not.
      const smS = sMaps.get(s)!;
      const last4 = [0, 1, 2, 3].reduce((a, i) => a + smS.get(lastKey - i)!, 0);
      const y0 = Math.log(Math.max(1, last4)) - Math.log(R.seas.reduce((a, f) => a + Math.exp(f), 0));
      const sp: StateParams = {
        id: s, alpha: 0, lambda: lam, phi, u0: u[lastIdx]!, y0, seasonal: R.seas as [number, number, number, number], calib,
        a0: Math.log(S.get(o)!), observed: Array.from({ length: obs }, (_, q) => sMaps.get(s)!.get(4 * (o + 1) + q)!), e: ePool, counties,
        rho: 1, gbar: sGrowth.reduce((a, b) => a + b, 0) / Math.max(1, sGrowth.length), gammaYtd: 0,
      };
      const params: G1Params = { years, phase: Array(years).fill("other"), national: { m: 0, phi: phiN, kappa: 0, anchor: 0, y0: 0, g0: gN[gN.length - 1]!, e: pool(eNc) }, states: [sp] };
      const res = simulate(params, { seed, draws: DRAWS, years: 6, observedQuarters: obs as 0 | 1 | 2 | 3, blockYears: BLOCK_YEARS, economy: "typical" });
      fits.push({ o, s, phi_N: r4(phiN), lambda: r4(lam), phi: r4(phi), calib: r4(calib), observed_quarters: obs, counties: counties.length });
      const totals = new Map<string, Float64Array>();
      for (const c of counties) {
        const ya = res.countyAnnual.get(c.geoid)!;
        const tot = new Float64Array(DRAWS);
        for (const h of target) { const yh = ya[h]!; for (let d = 0; d < DRAWS; d++) tot[d] = tot[d]! + yh[d]!; }
        totals.set(c.geoid, tot);
        if (inp.counties[c.geoid]!.locked) continue; // never scored
        const yrs = target.map((h) => o + 1 + h);
        const act = yrs.map((y) => inp.counties[c.geoid]!.units[String(y)]);
        if (act.some((x) => x === undefined)) continue;
        const qy = target.map((h) => { const srt = Float64Array.from(ya[h]!).sort(); return Object.fromEntries([0.1, 0.25, 0.5, 0.75, 0.9].map((p) => [`p${Math.round(p * 100)}`, r4(sortedQuantile(srt, p))])); });
        countyRows.push({ o, g: c.geoid, s, t: typeOf.get(c.geoid), a: act.reduce((x: number, y) => x + (y ?? 0), 0), ya: act, q: Object.fromEntries(Object.entries(quantiles(tot)).map(([k, v]) => [k, r4(v)])), y: qy });
      }
      const cr = champSet.get(`${o}|${s}`);
      if (cr && cr.g.every((g) => totals.has(g))) {
        const sd = new Float64Array(DRAWS);
        for (const g of cr.g) { const t = totals.get(g)!; for (let d = 0; d < DRAWS; d++) sd[d] = sd[d]! + t[d]!; }
        stateRows.push({ o, s, a: cr.a, n: cr.g.length, q: Object.fromEntries(Object.entries(quantiles(sd)).map(([k, v]) => [k, r4(v)])) });
      } else if (cr) stateRows.push({ o, s, unpaired: true });
    }
  }
  writeFileSync(values.out!, JSON.stringify({ description: "G1 back-test rows (cli/g1-backtest.ts; D-209, E-155). Masked states not processed (D-157).", geometry: values.geometry, draws: DRAWS, county_rows: countyRows, state_rows: stateRows, fits }) + "\n");
  console.log(`G1 ${values.geometry}: ${countyRows.length} county rows, ${stateRows.length} state rows`);
}

await main();
