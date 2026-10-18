/**
 * Parameter draws for the Monte Carlo.
 *
 * What:   One array of values per parameter, one value per simulated future,
 *         sampled from the distributions in assumptions/*.yaml.
 * Why:    Paired draws (CLAUDE.md §4.5): draw d of every scenario uses the
 *         same parameter values and the same baseline future, so differences
 *         between scenarios come from the policy, not from luck.
 * Method: each parameter gets its own random stream derived from the run seed
 *         and the parameter id, so adding a parameter never changes the draws
 *         of the others.
 */

import { param, type AssumptionFile } from "./assumptions.ts";
import { makeRng, sample } from "./rng.ts";

export type Draws = Map<string, Float64Array>;

/** FNV-1a hash of a string, for per-parameter random streams. */
function hash(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return h >>> 0;
}

/** Seed of a named random stream (E-128 county release terms): the run seed XOR the FNV-1a hash of the key, as each parameter's stream. */
export function streamSeed(seed: number, key: string): number {
  return (seed ^ hash(key)) >>> 0;
}

export function drawParameters(files: AssumptionFile[], ids: string[], draws: number, seed: number): Draws {
  const out: Draws = new Map();
  for (const id of ids) {
    const file = files.find((f) => f.parameters.some((p) => p.id === id));
    if (!file) throw new Error(`assumption '${id}' not found`);
    const p = param(file, id);
    const rng = makeRng((seed ^ hash(id)) >>> 0);
    const arr = new Float64Array(draws);
    for (let d = 0; d < draws; d++) arr[d] = sample(p.distribution, p.value, rng);
    out.set(id, arr);
  }
  return out;
}

/**
 * A copy of `draws` that records which parameters are read (speed: the tornado only re-runs a scenario for
 * parameters it reads; any other parameter would swing it by exactly 0).
 */
export function tracing(draws: Draws): { draws: Draws; read: Set<string> } {
  const read = new Set<string>();
  class Traced extends Map<string, Float64Array> {
    override get(id: string) { read.add(id); return super.get(id); }
  }
  return { draws: new Traced(draws), read };
}

export function get(draws: Draws, id: string): Float64Array {
  const a = draws.get(id);
  if (!a) throw new Error(`no draws for '${id}'`);
  return a;
}
