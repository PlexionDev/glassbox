/**
 * Builder economics rebuild, NEXT VERSION (R1 §1 fix 6 and §2.3): the builder-type mix by place and building size.
 * Not read by production.
 *
 * What:   mix_{b,p,s} for size class s in {2, 3-4, 5+}: raw type weights from county or regional open data published
 *         before the origin (pipeline/builder_econ_inputs.py), shrunk to the state where the source is a county sample,
 *         with the professional developer as the residual, normalised to sum to 1. A place takes its county's mix: no
 *         input is a count or presence of 2-4 construction at the place (R1 §6 risk 5).
 *           owner-occupant  = owner-occupied share of 2-4 unit homes built in the newest decade (ACS B25127, shrunk)
 *                             x the share of households that qualify at the place's duplex cost (0 for 5+);
 *           existing owner  = the region's contractor-built share of single-family starts (SOC) x transfer ratio;
 *           self-performing = the region's owner-built share (SOC) x the county's nonemployer residential builders per
 *                             home relative to the state (Nonemployer Statistics NAICS 2361);
 *           patient holder  = national share of 2-4 unit rental properties owned by individuals and held over 10 years
 *                             (RHFS), the same in every place (judgment that it does not vary within a region);
 *           nonprofit       = the county's LIHTC homes in 2-4 unit projects placed in service in the prior decade over its
 *                             2-4 unit homes built in that decade (ACS B25127); 0 where no LIHTC record (never imputed);
 *           developer       = 1 minus the others.
 * Replaces: the single owner rate and its two extra gates (binary value-beats-cost and the vacant-lot cap), P1 fix 3.
 */

import type { BuilderType } from "./layer.ts";

export type SizeClass = "2" | "3-4" | "5+";
export interface MixInputs {
  ownerOccupied2_4Share: number; qualifyingShare: number;
  contractorBuiltShare: number; transferRatio: number;
  ownerBuiltShare: number; nonemployerRatio: number;
  patientShare: number; lihtcShare: number;
}

export function mixFor(size: SizeClass, x: MixInputs): Record<BuilderType, number> {
  const clamp = (v: number) => (Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0);
  const raw: Record<BuilderType, number> = {
    owner_occupant: size === "5+" ? 0 : clamp(x.ownerOccupied2_4Share * x.qualifyingShare),
    existing_landowner: clamp(x.contractorBuiltShare * x.transferRatio),
    self_performing: clamp(x.ownerBuiltShare * x.nonemployerRatio),
    patient_holder: size === "5+" ? 0 : clamp(x.patientShare),
    nonprofit: x.lihtcShare > 0 ? clamp(x.lihtcShare) : 0,
    professional_developer: 0,
  };
  const others = raw.owner_occupant + raw.existing_landowner + raw.self_performing + raw.patient_holder + raw.nonprofit;
  if (others <= 1) return { ...raw, professional_developer: 1 - others };
  const k = 1 / others; // the others alone exceed 1: normalise them, the developer gets 0
  return { owner_occupant: raw.owner_occupant * k, existing_landowner: raw.existing_landowner * k, self_performing: raw.self_performing * k,
    patient_holder: raw.patient_holder * k, nonprofit: raw.nonprofit * k, professional_developer: 0 };
}

/** Shrink a county share toward the state's: (n x county + n0 x state) / (n + n0). */
export const shrinkShare = (county: number | null, n: number, state: number, n0: number) =>
  county === null || !Number.isFinite(county) || !(n > 0) ? state : (n * county + n0 * state) / (n + n0);

/** P1 fix 3 (D-244): the owner channel applied under the gates it was calibrated with, households x able share x rate,
 *  with no binary value-beats-cost gate and no vacant-lot cap, so the raw and gated counts agree. */
export function ownerChannelSmooth(households: number, ableShare: number, ratePerAbleHousehold: number): { raw: number; gated: number } {
  const raw = households * ableShare * ratePerAbleHousehold;
  return { raw, gated: raw };
}

/** Realistic types in a place: mix share at least `min` (0.05, registered). */
export const realisticTypes = (mix: Record<BuilderType, number>, min: number) =>
  (Object.entries(mix) as [BuilderType, number][]).filter(([, v]) => v >= min).map(([k]) => k);
