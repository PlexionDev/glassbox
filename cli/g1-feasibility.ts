/**
 * G1 feasibility on synthetic data only (D-209, E-155; docs/G1-DESIGN.md section 9).
 *
 * What:   Builds synthetic G1 parameters (no real permit value is read), runs the simulator at production size, and
 *         records: counties sum to the state within each draw; partial pooling recovers known county responses better
 *         than raw estimates; the damping-rate estimator's spread at the specified horizon (H = 20 quarters) on
 *         realistic series lengths (68 and 148 quarters); pooling of state damping rates with bootstrap SEs; and the
 *         wall-clock time of the simulation and of the per-fold estimation.
 * Why:    Task 4 of G1: show the design runs, and how noisy its estimators are, before any real fit is pre-registered.
 * Output: validation/g1/feasibility.json (with --write), else the summary on stdout.
 * Usage:  node cli/g1-feasibility.ts [--write] [--draws 5000]
 */
import { writeFileSync } from "node:fs";
import { crnUniform, estimatePhi, partialPool, phiBootstrapSe, simulate, type G1Params, type Phase, type SimOptions } from "./g1-sim.ts";

export const gauss = (seed: number, a: number, b: number, c = 0) => {
  const u1 = Math.max(crnUniform(seed, a, b, 2 * c + 11), 1e-12), u2 = crnUniform(seed, a, b, 2 * c + 12);
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
};

/** Synthetic parameters: nStates states with nCounties counties each, 37 historical years (148 quarters), the bridge
 *  year's first `observed` quarters known. trueBeta: the county responses the pooling test should recover. */
export function syntheticParams(nStates: number, nCounties: number, seed = 11, observed: 0 | 1 | 2 | 3 = 1): { params: G1Params; trueBeta: number[][] } {
  const years = 37, quarters = years * 4;
  const phase: Phase[] = Array.from({ length: years }, (_, y) => (y >= 17 && y < 22 ? "bust" : y >= 22 && y < 32 ? "expansion" : "other"));
  const trueBeta: number[][] = [];
  const states = Array.from({ length: nStates }, (_, s) => {
    const tb: number[] = [];
    const counties = Array.from({ length: nCounties }, (_, i) => {
      const beta = 1 + 0.3 * gauss(seed, s, i, 1);
      tb.push(beta);
      const sbar = -Math.log(nCounties) + 0.8 * gauss(seed, s, i, 2);
      return { geoid: `${String(s).padStart(2, "0")}${String(i).padStart(3, "0")}`, sbar, z0: sbar + 0.1 * gauss(seed, s, i, 3), beta,
               ytd: 0.1 * gauss(seed, s, i, 4), eta: Array.from({ length: years }, (_, y) => 0.15 * gauss(seed, s, i, 100 + y)) };
    });
    trueBeta.push(tb);
    const y0 = Math.log(2000 + 400 * s);
    const seasonal: [number, number, number, number] = [-0.15, 0.1, 0.1, -0.05];
    return { id: String(s).padStart(2, "0"), alpha: 0, lambda: 1 + 0.2 * gauss(seed, s, 999, 4), phi: 0.6, u0: 0.02 * gauss(seed, s, 999, 5),
             y0, seasonal, calib: 0.02, a0: y0 + Math.log(4),
             observed: Array.from({ length: observed }, (_, q) => Math.exp(y0 + seasonal[q]!)),
             e: Array.from({ length: quarters }, (_, k) => 0.05 * gauss(seed, s, 5000 + k, 6)), counties, rho: 1, gbar: 0, gammaYtd: 0.5 };
  });
  const params: G1Params = {
    years, phase,
    national: { m: 0, phi: 0.5, kappa: 0, anchor: 0, y0: 0, g0: 0.03,
                e: Array.from({ length: quarters }, (_, k) => 0.04 * gauss(seed, 777, k, 7) + (phase[Math.floor(k / 4)] === "bust" ? -0.06 : phase[Math.floor(k / 4)] === "expansion" ? 0.015 : 0)) },
    states,
  };
  return { params, trueBeta };
}

export const OPTIONS: SimOptions = { seed: 2026, draws: 1000, years: 6, observedQuarters: 1, blockYears: 2, economy: "typical" };

/** AR(1) growth with persistence phi, length n, from a seed. */
export function arSeries(phi: number, n: number, seed: number, a: number): number[] {
  const g: number[] = [0];
  for (let t = 1; t < n; t++) g.push(phi * g[t - 1]! + 0.05 * gauss(seed, a, t, 0));
  return g;
}

const GRID = Array.from({ length: 100 }, (_, i) => i / 100);
const q = (x: number[], p: number) => [...x].sort((a, b) => a - b)[Math.floor(p * (x.length - 1))]!;
const r3 = (x: number) => Math.round(x * 1000) / 1000;

function main(): void {
  const args = process.argv.slice(2);
  const draws = args.includes("--draws") ? Number(args[args.indexOf("--draws") + 1]) : 5000;
  // Production size: 51 states, about 3,140 counties (62 per state); bridge year plus five reported years.
  const { params } = syntheticParams(51, 62);
  const opts: SimOptions = { ...OPTIONS, draws };
  const t0 = performance.now();
  const res = simulate(params, opts);
  const seconds = (performance.now() - t0) / 1000;
  let maxRel = 0;
  for (const s of params.states) {
    const st = res.stateAnnual.get(s.id)!;
    for (let yi = 0; yi < st.length; yi++) for (let d = 0; d < draws; d++) {
      let sum = 0;
      for (const c of s.counties) sum += res.countyAnnual.get(c.geoid)![yi]![d]!;
      maxRel = Math.max(maxRel, Math.abs(sum - st[yi]![d]!) / st[yi]![d]!);
    }
  }
  // County response pooling: noisy estimates of known responses (heteroskedastic noise), raw vs pooled error.
  const { trueBeta } = syntheticParams(1, 400, 5);
  const tb = trueBeta[0]!;
  const se2 = tb.map((_, i) => (0.05 + 0.6 * crnUniform(9, i, 0)) ** 2);
  const est = tb.map((b, i) => b + Math.sqrt(se2[i]!) * gauss(9, i, 1));
  const pool = partialPool(est, se2);
  const mse = (x: number[], t: number[]) => x.reduce((a, v, i) => a + (v - t[i]!) ** 2, 0) / x.length;
  // Damping estimator as specified (H = 20 quarters, every origin with a full 20-quarter target), true phi = 0.6.
  const spread = (n: number) => {
    const ests = Array.from({ length: 200 }, (_, r) => {
      const g = arSeries(0.6, n, 31, r);
      return estimatePhi(g, 0, Array.from({ length: n }, (_, i) => i), 20, GRID);
    });
    return { quarters: n, replications: 200, p10: q(ests, 0.1), p50: q(ests, 0.5), p90: q(ests, 0.9) };
  };
  // State damping rates pooled across 51 states: true phi_s = 0.6 + 0.08 z, 148 quarters each, bootstrap SEs
  // (blocks of 8 origins, B = 50); timed as the per-fold estimation cost.
  const t1 = performance.now();
  const truePhi = Array.from({ length: 51 }, (_, s) => Math.min(0.95, Math.max(0.05, 0.6 + 0.08 * gauss(41, s, 0))));
  const phiHat: number[] = [], phiSe2: number[] = [];
  truePhi.forEach((ph, s) => {
    const g = arSeries(ph, 148, 43, s);
    const origins = Array.from({ length: 148 }, (_, i) => i);
    phiHat.push(estimatePhi(g, 0, origins, 20, GRID));
    phiSe2.push(phiBootstrapSe(g, 0, origins, 20, GRID, 50, 8, 47 + s) ** 2);
  });
  const phiPool = partialPool(phiHat, phiSe2);
  const foldSeconds = (performance.now() - t1) / 1000;
  const out = {
    description: "G1 feasibility on synthetic data only (cli/g1-feasibility.ts; D-209, E-155). No real permit value read; nothing fitted or scored on real data.",
    size: { states: 51, counties: 51 * 62, draws, output_years: opts.years, observed_quarters: opts.observedQuarters },
    simulate_seconds: r3(seconds),
    max_relative_gap_counties_vs_state: maxRel,
    county_response_pooling: { units: tb.length, tau2_true: 0.09, tau2_hat: r3(pool.tau2), mse_raw: r3(mse(est, tb)), mse_pooled: r3(mse(pool.pooled, tb)) },
    damping_estimator_spread_true_0_6_H20: [spread(68), spread(148)],
    state_damping_pooling: { states: 51, quarters: 148, true_sd: 0.08, tau2_hat: r3(phiPool.tau2), mse_raw: r3(mse(phiHat, truePhi)), mse_pooled: r3(mse(phiPool.pooled, truePhi)),
                             median_bootstrap_se: r3(Math.sqrt(q(phiSe2, 0.5))), seconds: r3(foldSeconds) },
    node: process.version,
  };
  console.log(JSON.stringify(out, null, 1));
  if (args.includes("--write")) writeFileSync("validation/g1/feasibility.json", JSON.stringify(out, null, 1) + "\n");
}

if (import.meta.url === `file://${process.argv[1]}`) main();
