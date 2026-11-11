/**
 * Parking per home: a cap on the spaces a town may require per home (F4 lever parking_per_home; D-373, D-383).
 * Off unless the integrator passes a cap; the official setting (cap 0) reproduces today's parking runs exactly.
 *
 * What:   Spaces saved per home, and spaces built per home, when local minimums are capped at c spaces per home,
 *         for one draw of the existing parking inputs (assumptions/scenarios.yaml): R = parking_spaces_required_per_unit
 *         (today's typical requirement, judgment, K3 consistent), s = parking_share_dropped (Hess and Rehler 2021;
 *         Gabbe, Pierce and Clowers 2020; K3). The settings and their official value are in
 *         assumptions/levers/parking_cap.yaml.
 * Why:    Builders keep R (1 − s) spaces without any minimum (D-026). A cap c binds only where it is below today's
 *         requirement, and saves only the spaces between the requirement and the larger of the cap and builders' own
 *         choice:
 *           spaces saved = clamp(R − max(c, R (1 − s)), 0, R s)
 *           spaces built = R − spaces saved = max(min(c, R), R (1 − s))
 *         c = 0 is HB 2155 § 511 ("may not require a minimum number"): saved = R s, today's parking benchmark, and
 *         built = R (1 − s), the HB 2185 market-parking run (D-093). c ≥ R is current law: nothing saved.
 * Method: The saving is returned as a share of R so the parking benchmark can scale its capped parking cost by it.
 *         Wherever the cap is at or below builders' own choice (c ≤ R (1 − s), which includes c = 0), the share is s
 *         itself and spaces built is the same expression the benchmarks use today, so the official setting gives
 *         figures identical in value, bit for bit, not just within rounding.
 * Invariants (tested): saved in [0, R s]; c = 0 gives s and R (1 − s) exactly; c ≥ R gives zero; saved is
 *         non-increasing and built non-decreasing in c; saved + built = R.
 */

/** Settings of the lever, spaces per home (assumptions/levers/parking_cap.yaml; D-373). */
export const PARKING_CAP_SETTINGS = [0, 0.5, 1, 2] as const;
/** The official setting: no minimum (HB 2155 § 511; the contest's parking scenario). */
export const PARKING_CAP_OFFICIAL = 0;

function check(required: number, shareDropped: number, cap: number): void {
  if (!(required >= 0) || !Number.isFinite(required)) throw new Error(`parking cap: spaces required must be a finite number >= 0 (got ${required})`);
  if (!(shareDropped >= 0 && shareDropped <= 1)) throw new Error(`parking cap: share dropped must lie in [0, 1] (got ${shareDropped})`);
  if (!(cap >= 0)) throw new Error(`parking cap: the cap must be >= 0 spaces per home (got ${cap}); Infinity means no cap`);
}

/**
 * Spaces saved per home as a share of today's requirement R: s where the cap is at or below builders' own choice,
 * (R − c) ÷ R between that and R, 0 at or above R (for R > 0). Equals spaces saved ÷ R for R > 0.
 */
export function parkingSavedShare(required: number, shareDropped: number, cap: number): number {
  check(required, shareDropped, cap);
  // Builders' own choice first, so cap 0 returns s itself even when R is 0 (nothing is saved then either way).
  if (cap <= required * (1 - shareDropped)) return shareDropped;
  if (cap >= required) return 0;
  return Math.min(shareDropped, Math.max(0, (required - cap) / required));
}

/** Spaces saved per home: clamp(R − max(c, R (1 − s)), 0, R s). */
export function parkingSpacesSaved(required: number, shareDropped: number, cap: number): number {
  return required * parkingSavedShare(required, shareDropped, cap);
}

/**
 * Spaces built per home under the cap: max(min(c, R), R (1 − s)). At c ≤ R (1 − s) this is R × (1 − s), the
 * expression the benchmarks use for market parking today.
 */
export function parkingSpacesBuilt(required: number, shareDropped: number, cap: number): number {
  check(required, shareDropped, cap);
  const market = required * (1 - shareDropped);
  if (cap <= market) return market;
  return Math.min(cap, required);
}
