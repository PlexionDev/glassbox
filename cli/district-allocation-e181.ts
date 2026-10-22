/**
 * E-181 (P2.7, D-269) scorer, simulation step. For each task (a county, a five-year window, a building type) it simulates
 * the candidate (cli/district-split-e181.ts residualSplit, the code the district results would use) and the benchmark
 * (E-177's adopted split: a part gets none with the fitted hurdle probability, a Dirichlet over the parts that get some,
 * the fixed shares when every part draws zero; two components in the D-229 basis counties, Allegheny and Philadelphia,
 * each with its mass fixed), SIMS times each, and writes the 0.1, 0.25, 0.5, 0.75 and 0.9 quantiles of each tested part's
 * homes (linear interpolation of the sorted draws, the eval contract's rule).
 *
 * Input (pipeline/district_allocation_e181.py): {sims, seed, grids, tasks: [{key, N, m, grid, p, zl: [a, b], kp,
 * comps: [[part indices]] | null, test: [part indices], ln?: [mu, sigma, r]}]}. Actual outcomes are not in the input.
 * Test (i): N is the actual county total. Test (ii) (reported only): ln gives the county total per simulation,
 * r x (exp(mu + sigma z) - 1), one draw shared by both methods.
 * Output: {key: {cand: [[5 quantiles] per tested part], bench: [...]}}.
 * Usage: node cli/district-allocation-e181.ts <tasks.json> <out.json>
 */

import { readFileSync, writeFileSync } from "node:fs";
import { makeRng, streamSeed, type Rng } from "../model/index.ts";
import { BANDS, componentSplit, gamma, type Grid } from "./district-split-e181.ts";

export interface Task {
  key: string; N: number; m: number[]; grid: string; p: number[]; zl: [number, number]; kp: number;
  comps: number[][] | null; test: number[]; ln?: [number, number, number];
}

const LEVELS = [0.1, 0.25, 0.5, 0.75, 0.9];

export function quantiles(draws: Float64Array): number[] {
  const s = Float64Array.from(draws).sort();
  const n = s.length;
  return LEVELS.map((p) => { const h = (n - 1) * p, lo = Math.floor(h), hi = Math.min(lo + 1, n - 1); return s[lo]! + (h - lo) * (s[hi]! - s[lo]!); });
}

/** Components: the whole county, or (D-229 basis counties) the outside and inside groups, each with its mass fixed at
 *  its share of the weights w. */
export function groups(t: Task, w: number[]): { idx: number[]; mass: number }[] {
  const all = w.reduce((a, x) => a + x, 0);
  const comps = t.comps && t.comps.length ? t.comps : [w.map((_, j) => j)];
  return comps.map((idx) => ({ idx, mass: idx.reduce((a, j) => a + w[j]!, 0) / all }));
}

/** Candidate: one draw of the county total N over the parts, component by component (componentSplit, the function the
 *  district results call); one uniform per part, drawn in component order. */
export function candidateDraw(t: Task, N: number, grids: Record<string, Grid>, rng: Rng): number[] {
  const gs = Array.from({ length: BANDS }, (_, b) => grids[`${t.grid}|${b}`]!);
  const comps = groups(t, t.m);
  const u = new Array<number>(t.m.length).fill(0);
  for (const g of comps) for (const j of g.idx) u[j] = rng();
  return componentSplit(N, t.m, comps, gs, u);
}

/** Benchmark: E-177 (pipeline/district_allocation.py _simulate_county and _sim_components), shares x N. */
export function benchmarkDraw(t: Task, N: number, rng: Rng): number[] {
  const out = new Array<number>(t.p.length).fill(0);
  for (const g of groups(t, t.p)) {
    if (g.idx.length === 1) { out[g.idx[0]!] = g.mass * N; continue; }
    const ps = g.idx.map((j) => t.p[j]! / g.mass);
    const cu = g.mass * N;
    const on = ps.map((p) => rng() >= 1 / (1 + Math.exp(-(t.zl[0] + t.zl[1] * Math.log(Math.max(p * cu, 1e-6))))));
    let share = ps;
    if (on.some(Boolean)) {
      const ppos = ps.reduce((a, p, i) => a + (on[i] ? p : 0), 0);
      const gg = ps.map((p, i) => (on[i] ? gamma(Math.max((t.kp * p) / ppos, 1e-9), rng) : 0));
      const s = gg.reduce((a, x) => a + x, 0);
      if (s > 0) share = gg.map((x) => x / s);
    }
    g.idx.forEach((j, i) => { out[j] = g.mass * share[i]! * N; });
  }
  return out;
}

export function simulate(t: Task, sims: number, seed: number, grids: Record<string, Grid>): { cand: number[][]; bench: number[][] } {
  const rc = makeRng(streamSeed(seed, `e181:cand:${t.key}`)), rb = makeRng(streamSeed(seed, `e181:bench:${t.key}`));
  const rn = makeRng(streamSeed(seed, `e181:N:${t.key}`));
  const dc = t.test.map(() => new Float64Array(sims)), db = t.test.map(() => new Float64Array(sims));
  for (let s = 0; s < sims; s++) {
    let N = t.N;
    if (t.ln) {
      const z = Math.sqrt(-2 * Math.log(1 - rn())) * Math.cos(2 * Math.PI * rn());
      N = Math.max(0, t.ln[2] * (Math.exp(t.ln[0] + t.ln[1] * z) - 1));
    }
    const c = candidateDraw(t, N, grids, rc), b = benchmarkDraw(t, N, rb);
    t.test.forEach((j, i) => { dc[i]![s] = c[j]!; db[i]![s] = b[j]!; });
  }
  return { cand: dc.map(quantiles), bench: db.map(quantiles) };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const [inp, outp] = process.argv.slice(2);
  if (!inp || !outp) throw new Error("usage: node cli/district-allocation-e181.ts <tasks.json> <out.json>");
  const { sims, seed, tasks, grids } = JSON.parse(readFileSync(inp, "utf8")) as { sims: number; seed: number; tasks: Task[]; grids: Record<string, Grid> };
  const out: Record<string, unknown> = {};
  for (const t of tasks) out[t.key] = simulate(t, sims, seed, grids);
  writeFileSync(outp, JSON.stringify(out));
}
