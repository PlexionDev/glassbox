/**
 * E-191 (D-346): the candidate arm of the missing-middle uptake refit, OFF by default (E-191 is not registered: its
 * development gate returned STOP; docs/E191-DESIGN.md).
 *
 * What:   `--e191-mm-rate <r>` replaces production's mm_portland_rate_per_1000 (triangular 1 / 2 / 4, mode 2) by the
 *         same shape at mode r: triangular r/2 / r / 2r. Nothing else changes: the anchor share, the ramp, the start
 *         level and every other setting stay production's (guard G-B: one change per arm). The run is stamped
 *         "E-191 candidate arm, not production" in reproduce.settings, so pipeline/override_settings.py refuses it for
 *         publishing, briefs and the existing retrocast scorer; only the E-191 code reads it. The flag enters the
 *         reproduce command and the run ID.
 * Why:    every scored missing-middle case ran high (E-074, D-281); E-191 estimates the rate on the three tuning cases
 *         and would check it once on a sealed case only if registered (docs/E191-DESIGN.md). Production never passes the flag.
 * Inputs: the loaded assumption files; the flag's value.
 * Output: the files with the one parameter replaced; the settings stamp.
 */

import type { Settings } from "./override-settings.ts";

export const E191_LABEL = "E-191 candidate arm, not production";
export const E191_PARAM = "mm_portland_rate_per_1000";
/** The estimation grid's ends (docs/E191-DESIGN.md section 4): a rate outside them is refused. */
export const E191_MIN = 0.05;
export const E191_MAX = 4;

export type E191Settings = {
  status: typeof E191_LABEL;
  experiment: "E-191";
  decision: "D-346";
  mm_portland_rate_per_1000: { type: "triangular"; min: number; mode: number; max: number };
  case_facts?: string[];
};

/** The flag's rate, or undefined when the flag is absent. */
export function parseE191Rate(x: string | undefined): number | undefined {
  if (x === undefined) return undefined;
  const r = Number(x);
  if (!/^\d+(\.\d+)?$/.test(x) || !Number.isFinite(r) || r < E191_MIN || r > E191_MAX) {
    throw new Error(`--e191-mm-rate ${x}: a rate in homes per 1,000 lots a year, from ${E191_MIN} to ${E191_MAX} (the E-191 grid)`);
  }
  return r;
}

/** Production's shape (min = mode / 2, max = 2 x mode) at mode r. */
export function e191Distribution(r: number): E191Settings["mm_portland_rate_per_1000"] {
  return { type: "triangular", min: r / 2, mode: r, max: 2 * r };
}

type Param = { id: string; value: number; distribution?: unknown };
type File<P extends Param> = { version: string; parameters: P[] };

/** Replace the one parameter in the loaded files (in place). Refuses if production does not hold it as the expected
 *  triangular with min = mode / 2 and max = 2 x mode (the shape the candidate keeps). */
export function applyE191<P extends Param>(files: File<P>[], r: number): void {
  const hits = files.flatMap((f) => f.parameters.filter((q) => q.id === E191_PARAM).map((q) => ({ f, q })));
  if (hits.length !== 1) throw new Error(`--e191-mm-rate: expected one ${E191_PARAM} in the assumptions, found ${hits.length}`);
  const { f, q } = hits[0]!;
  const d = q.distribution as { type?: string; min?: number; mode?: number; max?: number } | undefined;
  if (!d || d.type !== "triangular" || d.min !== (d.mode ?? NaN) / 2 || d.max !== 2 * (d.mode ?? NaN)) {
    throw new Error(`--e191-mm-rate: ${E191_PARAM} is not production's triangular mode/2, mode, 2 x mode (an overlay changed it?)`);
  }
  f.parameters = f.parameters.map((y) => (y.id === E191_PARAM ? ({ ...y, value: r, distribution: e191Distribution(r) } as P) : y));
}

/** The settings stamp of a candidate run. The run must otherwise be on production settings (case facts allowed). */
export function e191Settings(base: Settings, r: number): E191Settings {
  if (base.status !== "production") throw new Error(`--e191-mm-rate: the candidate arm runs on production settings only; this run is ${JSON.stringify(base.status)}`);
  return { status: E191_LABEL, experiment: "E-191", decision: "D-346", mm_portland_rate_per_1000: e191Distribution(r), ...(base.case_facts ? { case_facts: base.case_facts } : {}) };
}
