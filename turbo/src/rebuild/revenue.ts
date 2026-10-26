/**
 * Builder economics rebuild, NEXT VERSION (R1 §1 fix 3): new-unit rents and prices, not existing-stock ones. Not read
 * by production.
 *
 * What:   The new-construction premium of a county: the median of the newest year-built band (ACS B25111 for gross rent,
 *         B25107 for value) extrapolated to age zero with the county's own gradient across its newest bands, as a ratio
 *         to the all-stock median. Only a falling gradient is extrapolated, so the age-zero figure is never below the
 *         newest band's. Log premiums are shrunk toward the state by precision (empirical Bayes, standard errors from the
 *         published margins of error); a county with no newest-band estimate gets the state premium, never a gap.
 *         2-4 unit products multiply the county premium by a state product adjustment: the PUMS median rent of new
 *         2-4 unit buildings over that of all new homes, shrunk toward 1 by records (pipeline/builder_econ_inputs.py;
 *         new 2-4 unit records are too few for the PUMA ratios R1 names, so the place comes from B25111).
 * Dollars: every revenue and cost carries a dollar-year label; moveDollars() converts with an index (BLS CPI rent of
 *         primary residence for rents, FHFA HPI for values), and assertSameYear() stops the build on a mismatch.
 */

export interface Band { label: string; age: number; median: number | null; moe?: number | null }

/** Midpoint age of a year-built band at a release: (last survey year − 2) − band midpoint, at least 0.5 years. */
export function bandAge(releaseYear: number, from: number, to: number | null): number {
  const mid = (from + (to ?? releaseYear)) / 2;
  return Math.max(0.5, releaseYear - 2 - mid);
}

/** Age-zero median from the newest bands (newest first). Uses up to the three newest bands with a value; the newest
 *  band itself must have a value (otherwise null: the caller falls back to the state). */
export function ageZero(bands: readonly Band[]): { value: number; newest: number; slope: number } | null {
  const b = bands.slice(0, 3);
  if (!b.length || !(b[0]!.median! > 0)) return null;
  const pts = b.filter((x) => x.median !== null && x.median! > 0).map((x) => ({ a: x.age, y: Math.log(x.median!) }));
  let slope = 0;
  if (pts.length >= 2) {
    const ma = pts.reduce((t, p) => t + p.a, 0) / pts.length, my = pts.reduce((t, p) => t + p.y, 0) / pts.length;
    const sxx = pts.reduce((t, p) => t + (p.a - ma) ** 2, 0);
    slope = sxx > 0 ? pts.reduce((t, p) => t + (p.a - ma) * (p.y - my), 0) / sxx : 0;
  }
  const newest = b[0]!.median!;
  return { value: slope < 0 ? newest * Math.exp(-slope * b[0]!.age) : newest, newest, slope };
}

/** Standard error of a log median from its published 90% margin of error. */
export const seLog = (median: number, moe: number | null | undefined) => (moe != null && moe > 0 && median > 0 ? moe / 1.645 / median : NaN);

export interface Shrunk { geoid: string; logPremium: number; weight: number; source: "county" | "state" }

/** Empirical Bayes shrinkage of county log premiums toward the precision-weighted state mean. τ² by moments:
 *  max(0, variance of the estimates − mean sampling variance). Counties with no estimate get the state mean. */
export function shrink(rows: { geoid: string; x: number | null; se: number }[]): { counties: Shrunk[]; stateMean: number; tau2: number } {
  const ok = rows.filter((r) => r.x !== null && Number.isFinite(r.x) && Number.isFinite(r.se) && r.se > 0);
  if (!ok.length) throw new Error("no county premium estimate in the state: cannot shrink");
  const w0 = ok.map((r) => 1 / (r.se * r.se));
  const m0 = ok.reduce((t, r, i) => t + w0[i]! * r.x!, 0) / w0.reduce((t, v) => t + v, 0);
  const v = ok.length > 1 ? ok.reduce((t, r) => t + (r.x! - m0) ** 2, 0) / (ok.length - 1) : 0;
  const tau2 = Math.max(0, v - ok.reduce((t, r) => t + r.se * r.se, 0) / ok.length);
  const w = ok.map((r) => 1 / (r.se * r.se + tau2));
  const stateMean = ok.reduce((t, r, i) => t + w[i]! * r.x!, 0) / w.reduce((t, x) => t + x, 0);
  const counties = rows.map((r): Shrunk => {
    if (r.x === null || !Number.isFinite(r.x) || !Number.isFinite(r.se) || !(r.se > 0)) return { geoid: r.geoid, logPremium: stateMean, weight: 0, source: "state" };
    const k = tau2 / (tau2 + r.se * r.se);
    return { geoid: r.geoid, logPremium: k * r.x + (1 - k) * stateMean, weight: k, source: "county" };
  });
  return { counties, stateMean, tau2 };
}

export interface Dollars { amount: number; year: number }

export function assertSameYear(a: Dollars, b: Dollars, what: string): void {
  if (a.year !== b.year) throw new Error(`${what}: dollar years differ (${a.year} vs ${b.year}); move one with moveDollars() first (R1 fix 3)`);
}

/** Move an amount between dollar years with an annual index (year → level). Missing years stop the build. */
export function moveDollars(x: Dollars, toYear: number, index: ReadonlyMap<number, number>): Dollars {
  if (x.year === toYear) return x;
  const a = index.get(x.year), b = index.get(toYear);
  if (!(a! > 0 && b! > 0)) throw new Error(`no index level for ${x.year} or ${toYear}`);
  return { amount: (x.amount * b!) / a!, year: toYear };
}
