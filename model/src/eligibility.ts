/**
 * Eligible lots — single-family detached lots per county, with a confidence label.
 *
 * What:   Per county and draw, the number of single-family detached lots,
 *         expressed on the same basis as ACS single-family detached homes (so
 *         rates borrowed from sibling places, measured per ACS home, apply).
 * Why:    Most counties lack usable parcels; the national method must carry
 *         its tested error (validation/eligible_lots_validation.json, D-042).
 * Method: high   — the county's own parcel count (validation/eligible_lots_truth.json),
 *                  converted to the ACS basis by the validated ratio k.
 *         medium — ACS detached homes × exp(e), e drawn from the leave-one-out
 *                  errors of the validation (the method's real track record).
 *         low    — where attached homes are ≥ 50% of single-unit homes, ACS
 *                  over-reports "detached" (Philadelphia: parcels = 0.43 × ACS),
 *                  so the factor is drawn across that whole range.
 */

import { makeRng, randInt } from "./rng.ts";

export type Confidence = "high" | "medium" | "low";

export interface EligibilityInput {
  acsDetached: number;
  /** Attached share of single-unit homes (ACS). */
  attachedShare: number;
  /** Single-family detached parcels counted from the county's own parcel data, if usable. */
  parcelCount?: number;
}

export interface EligibilitySettings {
  /** Validated ratio of parcels to ACS detached homes in ordinary counties. */
  k: number;
  /** Leave-one-out log errors from the validation (actual ÷ estimate). */
  looLogErrors: number[];
  attachedDominantThreshold: number;
  /** Factor range (relative to ordinary counties) for attached-dominant counties. */
  attachedDominantFactor: { min: number; max: number };
}

export interface EligibleLots {
  draws: Float64Array;
  confidence: Confidence;
  basis: "parcel count" | "national estimate" | "national estimate (rowhouse-dominant)";
}

export function eligibleLots(inp: EligibilityInput, s: EligibilitySettings, draws: number, seed: number): EligibleLots {
  const out = new Float64Array(draws);
  if (inp.parcelCount !== undefined && inp.parcelCount >= 0) {
    out.fill(inp.parcelCount / s.k);
    return { draws: out, confidence: "high", basis: "parcel count" };
  }
  const rng = makeRng(seed);
  if (inp.attachedShare >= s.attachedDominantThreshold) {
    const { min, max } = s.attachedDominantFactor;
    for (let d = 0; d < draws; d++) out[d] = inp.acsDetached * (min + (max - min) * rng());
    return { draws: out, confidence: "low", basis: "national estimate (rowhouse-dominant)" };
  }
  if (s.looLogErrors.length === 0) throw new Error("eligibility settings need validation errors");
  for (let d = 0; d < draws; d++) out[d] = inp.acsDetached * Math.exp(s.looLogErrors[randInt(rng, s.looLogErrors.length)]!);
  return { draws: out, confidence: "medium", basis: "national estimate" };
}
