/**
 * G1 short-horizon dynamic baseline: forward simulator prototype (D-209, E-155; docs/G1-DESIGN.md). Design stage only.
 *
 * What:   Pure functions for the G1 design: damped transitions national -> state (quarterly) -> county (annual shares
 *         of the state), partial pooling, forward simulation with common random numbers, and state and district
 *         totals summed within each draw. Nothing here is fitted to or scored on real data; tests/model/g1-sim.test.ts
 *         and cli/g1-feasibility.ts run it on synthetic data only.
 * Why:    Paul's G1 specification (2026-10-19): a hierarchical national -> state -> county model of permit transitions,
 *         simulated forward five years, with current signals damped over the horizon and county responses partially
 *         pooled (D-136). Kept outside model/src so production run IDs and golden outputs do not change until G1 is
 *         pre-registered, scored and adopted.
 * Inputs: G1Params (estimated later from outputs/g1/*.parquet, origin-safe; synthetic in tests), a seed, draw count.
 * Output: per draw, annual state and county totals for calendar years A0+1 .. A0+years (A0 = the origin's last complete
 *         annual year; year index 0 is the bridge year: its observed quarters plus simulated ones), optional districts.
 * Method: national quarterly log growth g_N(t) = m + phi_N (g_N(t-1) - m) - kappa (y_N(t-1) - anchor) + e_N (damped
 *         momentum, optional slow level reversion; design defaults m = 0, kappa = 0);
 *         state growth g_s = alpha_s + lambda_s g_N + u_s, u_s = phi_s u_s(t-1) + e_s (default alpha_s = 0);
 *         state annual total = sum of its quarters (seasonal factors applied) x exp(calib_s), the origin-safe ratio of
 *         annual-file totals to quarterly sums; county annual log shares z_i = sbar_i + rho (z_i - sbar_i) +
 *         (beta_i - 1)(G_s - gbar_s) + eta_i, plus gammaYtd x the county's year-to-date signal in the bridge year
 *         (default rho = 1: no pull toward a long-run share), turned into shares by a softmax within the state on the
 *         log(units + 1) basis (the +1 taken back off each county, floored at 0, then rescaled), so counties sum to
 *         the state exactly in every draw. Shocks: a block bootstrap of whole historical calendar
 *         years (quarters Q1..Q4 in order), the same historical year for the nation, every state and every county in a
 *         draw; block starts depend only on (seed, draw, block) (common random numbers). A unit missing a residual
 *         for the drawn year (sealed or absent years) takes its own residual from another of its available years,
 *         chosen by (seed, draw, year, unit). Partial pooling: precision-weighted shrinkage with the between-unit
 *         variance by the method of moments (DerSimonian and Laird 1986). Damping: the effect of the origin's momentum
 *         at step h is phi^h (Gardner and McKenzie 1985).
 */

/** Counter-based uniform in [0, 1): depends only on its integer arguments (common random numbers). */
export function crnUniform(seed: number, a: number, b: number, c = 0): number {
  let h = (seed ^ Math.imul(a + 0x9e3779b9, 0x85ebca6b) ^ Math.imul(b + 0x7f4a7c15, 0xc2b2ae35) ^ Math.imul(c + 0x165667b1, 0x27d4eb2f)) >>> 0;
  h = Math.imul(h ^ (h >>> 16), 0x7feb352d) >>> 0;
  h = Math.imul(h ^ (h >>> 15), 0x846ca68b) >>> 0;
  h = (h ^ (h >>> 16)) >>> 0;
  return h / 4294967296;
}

/** Stable integer from a unit id (FNV-1a), so a unit's substitute draws do not depend on its position in a list. */
export function hashId(id: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 0x01000193) >>> 0;
  return h;
}

/** Influence of the origin's signal at step h under exponential damping (h = 1 is the first forecast step). */
export function dampingWeight(phi: number, h: number): number {
  return phi ** h;
}

export interface PoolResult {
  pooled: number[];
  weights: number[]; // weight on each unit's own estimate
  mean: number;
  tau2: number; // between-unit variance
}

/** Partial pooling (D-136): each estimate moves toward the precision-weighted group mean in proportion to its noise.
 *  tau2 by the DerSimonian-Laird method of moments, floored at 0. */
export function partialPool(est: number[], se2: number[]): PoolResult {
  const k = est.length;
  if (k === 0) return { pooled: [], weights: [], mean: NaN, tau2: 0 };
  const w = se2.map((v) => 1 / Math.max(v, 1e-12));
  const sw = w.reduce((a, b) => a + b, 0);
  const fixed = est.reduce((a, e, i) => a + w[i]! * e, 0) / sw;
  const q = est.reduce((a, e, i) => a + w[i]! * (e - fixed) ** 2, 0);
  const c = sw - w.reduce((a, b) => a + b * b, 0) / sw;
  const tau2 = k > 1 && c > 0 ? Math.max(0, (q - (k - 1)) / c) : 0;
  const wr = se2.map((v) => 1 / (Math.max(v, 1e-12) + tau2));
  const mean = est.reduce((a, e, i) => a + wr[i]! * e, 0) / wr.reduce((a, b) => a + b, 0);
  const weights = se2.map((v) => (tau2 === 0 ? 0 : tau2 / (tau2 + v)));
  return { pooled: est.map((e, i) => weights[i]! * e + (1 - weights[i]!) * mean), weights, mean, tau2 };
}

export interface CountyParams {
  geoid: string;
  sbar: number; // long-run log share of the state (used only when rho < 1)
  z0: number; // log share in the origin year A0
  beta: number; // response to the state's annual growth (pooled)
  ytd: number; // same-months year-to-date log growth of the bridge year over A0, coverage-weighted (0 if none)
  eta: number[]; // annual residual pool, one entry per historical year (NaN = missing)
}

export interface StateParams {
  id: string;
  alpha: number; // quarterly drift relative to the national path (default 0)
  lambda: number; // loading on national growth (pooled)
  phi: number; // persistence of the state's own deviation (pooled)
  u0: number; // state deviation at the last observed quarter (the current signal)
  y0: number; // seasonally adjusted log quarterly units at the last observed quarter
  seasonal: [number, number, number, number]; // quarter-of-year log factors
  calib: number; // log ratio of annual-file totals to quarterly sums (origin-safe, pooled)
  a0: number; // log annual-file total of the origin year A0
  observed: number[]; // units in the bridge year's observed quarters (quarterly-series basis), length = observedQuarters
  e: number[]; // quarterly residual pool, 4 per historical year (NaN = missing)
  counties: CountyParams[];
  rho: number; // county share persistence (default 1)
  gbar: number; // mean annual state log growth over the training window
  gammaYtd: number; // weight of the county year-to-date signal in the bridge year (pooled)
}

export type Phase = "expansion" | "bust" | "other";

export interface G1Params {
  years: number; // historical years in the residual pools
  phase: Phase[]; // phase label of each historical year (scenario mode only)
  national: { m: number; phi: number; kappa: number; anchor: number; y0: number; g0: number; e: number[] };
  states: StateParams[];
}

export type EconomyMode = "typical" | "expansion" | "downturn";

export interface SimOptions {
  seed: number;
  draws: number;
  years: number; // output calendar years, from the bridge year A0+1
  observedQuarters: 0 | 1 | 2 | 3; // quarters of the bridge year already published at the origin
  blockYears: number; // block bootstrap length in historical years
  economy: EconomyMode;
  districts?: { id: string; weights: Record<string, number> }[]; // county geoid -> share of the county in the district
}

export interface SimResult {
  stateAnnual: Map<string, Float64Array[]>; // state -> per output year, draws
  countyAnnual: Map<string, Float64Array[]>;
  districtAnnual: Map<string, Float64Array[]>;
  periods: Int32Array; // draws x years: historical year used for each output calendar year
}

function checkParams(p: G1Params, o: SimOptions): void {
  const bad = (m: string) => { throw new Error(`G1 params: ${m}`); };
  if (p.phase.length !== p.years) bad(`phase has ${p.phase.length} entries, years ${p.years}`);
  if (p.national.e.length !== 4 * p.years) bad("national pool is not 4 x years");
  for (const s of p.states) {
    if (s.e.length !== 4 * p.years) bad(`state ${s.id} pool is not 4 x years`);
    if (s.observed.length !== o.observedQuarters) bad(`state ${s.id} has ${s.observed.length} observed quarters, expected ${o.observedQuarters}`);
    for (const c of s.counties) if (c.eta.length !== p.years) bad(`county ${c.geoid} pool is not one per year`);
  }
}

/** Historical year for every (draw, output year). "typical": blocks of blockYears consecutive historical years, each
 *  block start uniform over every possible start (economic uncertainty integrated over the training years).
 *  "expansion" / "downturn" (scenario mode, D-169): the path starts in a year of that phase and then follows the
 *  historical sequence (so a downturn includes its recovery); past the end of the pool, typical blocks continue. */
export function periodYears(p: G1Params, o: SimOptions): Int32Array {
  const out = new Int32Array(o.draws * o.years);
  const L = Math.max(1, Math.min(o.blockYears, p.years));
  const nStarts = p.years - L + 1;
  const want: Phase | null = o.economy === "expansion" ? "expansion" : o.economy === "downturn" ? "bust" : null;
  const phaseStarts = want === null ? [] : p.phase.flatMap((ph, k) => (ph === want ? [k] : []));
  if (want !== null && phaseStarts.length === 0) throw new Error(`no ${o.economy} years in the pool`);
  for (let d = 0; d < o.draws; d++) {
    let y = 0;
    if (want !== null) {
      const k0 = phaseStarts[Math.floor(crnUniform(o.seed, d, 0, 2) * phaseStarts.length)]!;
      for (; y < o.years && k0 + y < p.years; y++) out[d * o.years + y] = k0 + y;
    }
    const y0 = y;
    for (; y < o.years; y++) {
      const block = Math.floor((y - y0) / L);
      const k0 = Math.floor(crnUniform(o.seed, d, block, 1) * nStarts);
      out[d * o.years + y] = k0 + ((y - y0) % L);
    }
  }
  return out;
}

/** A unit's residual at pool index k (stride 1 for annual pools, 4 for quarterly pools). A missing (NaN) entry takes
 *  the unit's own residual from one substitute historical year, chosen once per (seed, draw, output year, unit) among
 *  the unit's complete years, at the same quarter position, so a substituted year stays whole (Q1..Q4 in order).
 *  An index outside the pool throws. */
function residual(pool: number[], fullYears: number[], stride: 1 | 4, k: number, seed: number, d: number, outYear: number, unit: number): number {
  const v = pool[k];
  if (v === undefined) throw new Error(`residual index ${k} outside its pool (${pool.length})`);
  if (!Number.isNaN(v)) return v;
  if (fullYears.length === 0) throw new Error("unit has no complete residual year");
  const yr = fullYears[Math.floor(crnUniform(seed, d, outYear, unit) * fullYears.length)]!;
  return pool[stride * yr + (k % stride)]!;
}

/** Historical years whose residuals are all present (every quarter, for a quarterly pool). */
const fullYearsOf = (pool: number[], stride: 1 | 4) =>
  Array.from({ length: pool.length / stride }, (_, y) => y).filter((y) => pool.slice(stride * y, stride * y + stride).every((v) => !Number.isNaN(v)));

/** One national transition: damped momentum around m, optional slow reversion toward the anchor, plus a shock. */
export function nationalGrowth(N: G1Params["national"], gPrev: number, yPrev: number, shock: number): number {
  return N.m + N.phi * (gPrev - N.m) - N.kappa * (yPrev - N.anchor) + shock;
}

/** Forward simulation, calendar-pinned: output year i is A0+1+i; year 0 holds the observed quarters. */
export function simulate(p: G1Params, o: SimOptions): SimResult {
  checkParams(p, o);
  const periods = periodYears(p, o);
  const steps = 4 * o.years - o.observedQuarters;
  const stateAnnual = new Map<string, Float64Array[]>();
  const countyAnnual = new Map<string, Float64Array[]>();
  for (const s of p.states) {
    stateAnnual.set(s.id, Array.from({ length: o.years }, () => new Float64Array(o.draws)));
    for (const c of s.counties) countyAnnual.set(c.geoid, Array.from({ length: o.years }, () => new Float64Array(o.draws)));
  }
  const N = p.national;
  const nAvail = fullYearsOf(N.e, 4), nHash = hashId("national");
  const sAvail = p.states.map((s) => fullYearsOf(s.e, 4)), sHash = p.states.map((s) => hashId(s.id));
  const cAvail = p.states.map((s) => s.counties.map((c) => fullYearsOf(c.eta, 1)));
  const cHash = p.states.map((s) => s.counties.map((c) => hashId(c.geoid)));
  const gN = new Float64Array(steps);
  const hq = (d: number, t: number) => { // historical quarter index for forecast step t
    const cal = o.observedQuarters + t; // quarters since the start of the bridge year
    return 4 * periods[d * o.years + Math.floor(cal / 4)]! + (cal % 4);
  };
  for (let d = 0; d < o.draws; d++) {
    // Every state is driven by the full national path; lambda_s is fitted on the national series excluding the state
    // (docs/G1-DESIGN.md section 3), so a state's own shock enters twice, bounded by its share of the national total.
    let g = N.g0, y = N.y0;
    for (let t = 0; t < steps; t++) {
      g = nationalGrowth(N, g, y, residual(N.e, nAvail, 4, hq(d, t), o.seed, d, Math.floor((o.observedQuarters + t) / 4), nHash));
      y += g;
      gN[t] = g;
    }
    p.states.forEach((s, si) => {
      const annual = new Float64Array(o.years);
      for (let q = 0; q < o.observedQuarters; q++) annual[0] = annual[0]! + s.observed[q]!;
      let u = s.u0, ys = s.y0;
      for (let t = 0; t < steps; t++) {
        u = s.phi * u + residual(s.e, sAvail[si]!, 4, hq(d, t), o.seed, d, Math.floor((o.observedQuarters + t) / 4), sHash[si]!);
        ys += s.alpha + s.lambda * gN[t]! + u;
        const cal = o.observedQuarters + t;
        const yi = Math.floor(cal / 4);
        annual[yi] = annual[yi]! + Math.exp(ys + s.seasonal[cal % 4]!);
      }
      for (let yi = 0; yi < o.years; yi++) annual[yi] = annual[yi]! * Math.exp(s.calib); // annual-file basis
      const sa = stateAnnual.get(s.id)!;
      for (let yi = 0; yi < o.years; yi++) sa[yi]![d] = annual[yi]!;
      // Counties: one share step per calendar year from A0, the bridge year first (where the year-to-date signal
      // enters); softmax within the state, so the counties sum to the state in this draw.
      const cs = s.counties, nc = cs.length, ca = cAvail[si]!, ch = cHash[si]!;
      const z = new Float64Array(nc), ex = new Float64Array(nc);
      for (let i = 0; i < nc; i++) z[i] = cs[i]!.z0;
      const outs = cs.map((c) => countyAnnual.get(c.geoid)!);
      let prev = s.a0;
      for (let yi = 0; yi < o.years; yi++) {
        const cur = Math.log(annual[yi]!);
        const gs = cur - prev;
        prev = cur;
        const hy = periods[d * o.years + yi]!;
        let mx = -Infinity;
        for (let i = 0; i < nc; i++) {
          const c = cs[i]!;
          const eta = residual(c.eta, ca[i]!, 1, hy, o.seed, d, yi, ch[i]!);
          z[i] = c.sbar + s.rho * (z[i]! - c.sbar) + (c.beta - 1) * (gs - s.gbar) + eta + (yi === 0 ? s.gammaYtd * c.ytd : 0);
          if (z[i]! > mx) mx = z[i]!;
        }
        // Shares are of log(units + 1): allocate S + n in that space, take the 1 back off each county (floored at 0)
        // and rescale, so a zero-permit county is not handed one home a year and the counties still sum to the state.
        let sum = 0;
        for (let i = 0; i < nc; i++) { ex[i] = Math.exp(z[i]! - mx); sum += ex[i]!; }
        const tot = annual[yi]! + nc;
        let pos = 0;
        for (let i = 0; i < nc; i++) { ex[i] = Math.max(0, (tot * ex[i]!) / sum - 1); pos += ex[i]!; }
        const scale = pos > 0 ? annual[yi]! / pos : 0;
        for (let i = 0; i < nc; i++) outs[i]![yi]![d] = pos > 0 ? ex[i]! * scale : annual[yi]! / nc;
      }
    });
  }
  const districtAnnual = new Map<string, Float64Array[]>();
  for (const dist of o.districts ?? []) {
    const arr = Array.from({ length: o.years }, () => new Float64Array(o.draws));
    for (const [geoid, w] of Object.entries(dist.weights)) {
      const c = countyAnnual.get(geoid);
      if (!c) throw new Error(`district ${dist.id}: county ${geoid} not simulated`);
      for (let yi = 0; yi < o.years; yi++) {
        const a = arr[yi]!, cy = c[yi]!;
        for (let d = 0; d < o.draws; d++) a[d] = a[d]! + w * cy[d]!;
      }
    }
    districtAnnual.set(dist.id, arr);
  }
  return { stateAnnual, countyAnnual, districtAnnual, periods };
}

/** Origin safety: rows usable at an origin are those available on or before it. Throws on a row with no
 *  availability date, and on a usable row whose period ends after the origin (no target observed after the origin). */
export function originSafe<T extends { available?: string | null; periodEnd: string }>(rows: T[], origin: string): T[] {
  for (const r of rows) if (!r.available) throw new Error(`row ending ${r.periodEnd} has no availability date`);
  const out = rows.filter((r) => r.available! <= origin);
  for (const r of out) if (r.periodEnd > origin) throw new Error(`row ending ${r.periodEnd} is after origin ${origin}`);
  return out;
}

/** Damping rate by multi-step loss: the phi on a grid minimising the mean absolute error of cumulative h-step
 *  log-level forecasts over the given origins (all h in 1..H), for an AR(1) in growth around mean m. Ties go to the
 *  smaller phi. With real data it runs on training origins inside each back-test fold. */
export function estimatePhi(growth: number[], m: number, origins: number[], H: number, grid: number[]): number {
  let best = grid[0]!, bestLoss = Infinity;
  for (const phi of grid) {
    let loss = 0, n = 0;
    for (const o of origins) {
      if (o + H >= growth.length || o < 1) continue;
      let cumF = 0, cumA = 0, gf = growth[o]!;
      for (let h = 1; h <= H; h++) {
        gf = m + phi * (gf - m);
        cumF += gf;
        cumA += growth[o + h]!;
        loss += Math.abs(cumF - cumA);
        n++;
      }
    }
    if (n && loss / n < bestLoss - 1e-12) { bestLoss = loss / n; best = phi; }
  }
  return best;
}

/** Standard error of estimatePhi by a moving-block bootstrap over origins (blocks of `block` consecutive origins,
 *  B resamples, counter-based draws): the SE that partial pooling of phi across states needs (se^2 in partialPool). */
export function phiBootstrapSe(growth: number[], m: number, origins: number[], H: number, grid: number[], B: number, block: number, seed: number): number {
  const valid = origins.filter((o) => o >= 1 && o + H < growth.length);
  const nb = Math.ceil(valid.length / block), starts = valid.length - block + 1;
  if (starts < 1) throw new Error("too few origins for the bootstrap");
  const est: number[] = [];
  for (let b = 0; b < B; b++) {
    const res: number[] = [];
    for (let j = 0; j < nb; j++) {
      const s0 = Math.floor(crnUniform(seed, b, j, 3) * starts);
      for (let i = 0; i < block; i++) res.push(valid[s0 + i]!);
    }
    est.push(estimatePhi(growth, m, res, H, grid));
  }
  const mu = est.reduce((a, v) => a + v, 0) / B;
  return Math.sqrt(est.reduce((a, v) => a + (v - mu) ** 2, 0) / (B - 1));
}
