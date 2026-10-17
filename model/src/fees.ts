/**
 * Fees per new home by county: a pooled prior by density class, shifted toward local fee evidence (E-101, D-138).
 *
 * What:   Each county's total development, connection and permit fees for one new single-family home, per draw:
 *           fee = Σ_towns share_j × fee_j + (1 − Σ share_j) × exp(m + S z)
 *         where the towns are the county's municipalities with recorded fees (share_j = the town's share of the
 *         county's single-family detached homes), fee_j is the recorded total (complete) or a draw from the prior above
 *         the recorded floor (partial), and (m, S) is the prior of a municipality's log fee for the county's state and
 *         density class (assumptions/fees_pooled.json, fitted by pipeline/fee_pool.py). A state with no fee rows takes
 *         the pooled class prior with the between-state spread added. z is one standard normal per class and draw
 *         (fees_pool_z_<class>), shared by every county of that class.
 * Why:    One mechanism everywhere (D-136): no state branch; places differ only through their evidence.
 */

import { normalCdf, normalInv } from "./normal.ts";

export type FeeClass = "urban" | "suburban" | "rural";
export const FEE_CLASSES: readonly FeeClass[] = ["urban", "suburban", "rural"];

export interface FeeTown { unit: string; share: number; total: number; partial: boolean }
export interface FeePool {
  experiment: string;
  level_prior: Record<string, Record<FeeClass, { mean_log: number; sd_log: number }>>;
  local: Record<string, { state: string; class: FeeClass; covered_share: number; towns: FeeTown[] }>;
}

/** The prior (mean and sd of log fee) for a municipality in this state and class; "other" when the state has no rows. */
export function feePrior(pool: FeePool, stateFips: string, cls: FeeClass): { mean_log: number; sd_log: number } {
  const p = (pool.level_prior[stateFips] ?? pool.level_prior.other)?.[cls];
  if (!p || !(p.sd_log > 0)) throw new Error(`fees_pooled.json: no prior for state ${stateFips}, class ${cls}`);
  return p;
}

/** True when some town in this state has a recorded (documented) fee total. */
export function hasDocumentedFees(pool: FeePool, stateFips: string): boolean {
  return Object.values(pool.local).some((c) => c.state === stateFips && c.towns.length > 0);
}

/** Share of a county's single-family detached homes in towns with recorded fees (0 when none). */
export function feeCoverage(pool: FeePool, geoid: string): number {
  return Math.min(1, pool.local[geoid]?.covered_share ?? 0);
}

/**
 * Fee per new home for one county, per draw. `z` is the class's standard normal draw (length = draws). A partial town
 * total L is drawn from the prior above L at the same quantile: exp(m + S Φ⁻¹(p_L + (1 − p_L) Φ(z))), p_L = Φ((ln L − m)/S).
 */
export function countyFeeDraws(pool: FeePool, geoid: string, stateFips: string, cls: FeeClass, z: Float64Array): Float64Array {
  const { mean_log: m, sd_log: S } = feePrior(pool, stateFips, cls);
  const towns = pool.local[geoid]?.towns ?? [];
  const total = towns.reduce((t, x) => t + x.share, 0);
  const scale = total > 1 ? 1 / total : 1; // shares never sum above 1 (the pipeline scales them; rounding can leave 1.0001)
  const covered = total * scale;
  const out = new Float64Array(z.length);
  for (let d = 0; d < z.length; d++) {
    let fee = (1 - covered) * Math.exp(m + S * z[d]!);
    for (const t of towns) {
      const share = t.share * scale;
      if (!t.partial) { fee += share * t.total; continue; }
      const pL = normalCdf((Math.log(t.total) - m) / S);
      const q = Math.min(1 - 1e-12, pL + (1 - pL) * normalCdf(z[d]!));
      fee += share * Math.max(t.total, Math.exp(m + S * normalInv(q)));
    }
    out[d] = fee;
  }
  return out;
}
