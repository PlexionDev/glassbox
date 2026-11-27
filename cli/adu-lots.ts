/**
 * ADU bills: attached one-family lots, the half-the-house size limit and the conversion hazard scope (D-440, E-199).
 *
 * What:   (1) Attached one-family lots (rowhouses and twins, ACS B25024 one-unit attached) as a second lot pool for a
 *         bill that reaches them (HB 2186: "a residential building"; SB 1346 reaches single-family detached lots only).
 *         On an attached lot the ADU types physically possible are: an interior conversion where the home has a
 *         basement, a garage conversion where it has a garage, and an attached (rear) addition or a detached ADU only
 *         where the lot is 1/8 acre or more. Each share is the American Housing Survey's for attached homes in the
 *         county's AHS geography (assumptions/adu_lot_stock.json); the conversions keep the detached lots' convertible
 *         fraction (the variant's eligible share over the AHS detached share with the feature, same geography).
 *         (2) The size limit both bills let a municipality set: a cap no lower than share × the house's net floor area
 *         or a fixed floor, whichever is less (HB 2186 § 6305(2): 50% or 850 sq ft, or a whole basement or attic floor;
 *         SB 1346 § 603.2(f): 50% or 1,250 sq ft). Where the priced unit is larger than the lowest cap the bill allows
 *         on that house, a municipality that ties its cap to the house may rule it out; those lots are taken out of
 *         that type in the share of municipalities that do so (assumptions/version6/adu_bill_lots.yaml). Smaller units
 *         on those lots are not priced.
 *         (3) Hazard add-ons for garage and interior conversions (conversionHazardParams): no new structure or roof is
 *         built, so the wind, seismic and snow-load add-ons are left out (here and at the reference place); flood,
 *         cold-climate (the converted space meets the energy code) and wildfire (new openings and vents) are kept.
 * Why:    Model and Assumptions limit 38 (D-175): the bills were run on detached lots only, without house sizes, and the
 *         ADU-types variant reused the detached unit's hazard multipliers unexamined.
 * Where:  These act on the inputs and outputs of the unchanged model functions (runAduBenchmark's county contexts,
 *         its ledger inputs, hazardAddOns' parameters); cli/run.ts wires them, and the run ID hashes this file.
 * Pure functions: no I/O; the CLI reads the files and passes the numbers in.
 */

import type { AduLedgerInputs, Draws } from "../model/index.ts";

export type HomeKind = "detached" | "attached";

/** One AHS geography and kind: floor-area band shares (they sum to 1) and feature shares. */
export interface HomeStock {
  bandsSqft: readonly (readonly [number, number])[];
  bandShares: readonly number[];
  basement: number;
  garage: number;
  lotGeEighthAcre: number;
}

/** Share of homes with floor area below x sq ft: the band shares, linear within a band. */
export function shareBelow(s: HomeStock, x: number): number {
  if (s.bandsSqft.length !== s.bandShares.length) throw new Error("home stock: one share per floor-area band");
  const tot = s.bandShares.reduce((a, b) => a + b, 0);
  if (!(tot > 0)) throw new Error("home stock: band shares sum to zero");
  let below = 0;
  s.bandsSqft.forEach(([lo, hi], k) => {
    const w = s.bandShares[k]! / tot;
    if (x >= hi) below += w;
    else if (x > lo) below += (w * (x - lo)) / (hi - lo);
  });
  return Math.min(1, Math.max(0, below));
}

export interface SizeCapRule {
  /** The lowest cap a municipality may set, as a share of the house's net floor area ... */
  shareOfHouse: number;
  /** ... or this many sq ft, whichever is less. */
  capFloorSqft: number;
  /** ADU types that may take the bill's basement-or-attic exemption (HB 2186: a cap may not be below "the entire floor
   *  plate of a basement or attic"). Only the share of such conversions in a basement is exempt, read as the AHS share of
   *  homes with a basement (D-440 correction, E-199); attics cannot be separated in the AHS, so attic conversions take the
   *  cap (understates slightly), and main-floor conversions and junior ADUs take it too. */
  basementOrAtticExemptTypes: readonly string[];
  citation: string;
}

export const ADU_SIZE_CAPS: Record<"hb2186" | "sb1346", SizeCapRule> = {
  hb2186: { shareOfHouse: 0.5, capFloorSqft: 850, basementOrAtticExemptTypes: ["interior_conversion_or_junior_adu"], citation: "HB 2186 § 6305(2), p3 l24 to 28" },
  sb1346: { shareOfHouse: 0.5, capFloorSqft: 1250, basementOrAtticExemptTypes: [], citation: "SB 1346 § 603.2(f), p4 l30 to p5 l3" },
};

/**
 * Share of houses on which a municipality may cap an ADU of `unitSqft` below that size: those where the lowest cap
 * the bill allows, min(share × floor area, cap floor), is under the unit; for a type that may take a basement-or-attic
 * exemption, times the share not in a basement (1 − the homes' basement share).
 */
export function capBindsShare(s: HomeStock, unitSqft: number, rule: SizeCapRule, type: string): number {
  const notExempt = rule.basementOrAtticExemptTypes.includes(type) ? 1 - Math.min(1, Math.max(0, s.basement)) : 1;
  if (unitSqft > rule.capFloorSqft) return notExempt;
  return notExempt * shareBelow(s, unitSqft / rule.shareOfHouse);
}

/** Share of a type's lots kept under the limit: 1 − (share of municipalities that tie the cap to the house) × binds. */
export function sizeCapKeep(binds: number, townShare: number): number {
  if (!(binds >= 0 && binds <= 1) || !(townShare >= 0 && townShare <= 1)) throw new Error("size cap: shares must lie in 0 to 1");
  return 1 - townShare * binds;
}

/** What each ADU type may use on an attached lot, for one county and draw. */
export interface AttachedLotShares {
  interior: number;
  garage: number;
  /** Lots of 1/8 acre or more: attached additions and detached ADUs. */
  room: number;
}

/**
 * Attached-lot shares for one geography and draw: the conversions keep the detached lots' convertible fraction
 * (eligible share ÷ the AHS detached share with the feature), applied to the attached homes with the feature.
 */
export function attachedLotShares(att: HomeStock, det: HomeStock, eligibleInterior: number, eligibleGarage: number): AttachedLotShares {
  const conv = (eligible: number, featAtt: number, featDet: number) => (featDet > 0 ? Math.min(1, featAtt * Math.min(1, eligible / featDet)) : 0);
  return { interior: conv(eligibleInterior, att.basement, det.basement), garage: conv(eligibleGarage, att.garage, det.garage), room: Math.min(1, Math.max(0, att.lotGeEighthAcre)) };
}

/** ADU hazard add-ons a conversion does not carry (assumptions/hazards.yaml ids hz_<key>_adu). */
export const CONVERSION_DROPPED_HAZARDS = ["wind_debris", "wind_hvhz", "wind_special", "seismic_d", "seismic_e", "snow_moderate", "snow_heavy"] as const;

/**
 * The draws as hazardAddOns reads them for a conversion: the dropped ADU add-ons read as zero, every other id as in `p`
 * (read through `p`, so a traced map still records what was read).
 */
export function conversionHazardParams(p: Draws): Draws {
  const dropped = new Set<string>(CONVERSION_DROPPED_HAZARDS.map((k) => `hz_${k}_adu`));
  const zeros = new Map<string, Float64Array>();
  class Conversion extends Map<string, Float64Array> {
    override get(id: string) {
      const x = p.get(id);
      if (!x || !dropped.has(id)) return x;
      let z = zeros.get(id);
      if (!z) zeros.set(id, (z = new Float64Array(x.length)));
      return z;
    }
    override has(id: string) { return p.has(id); }
  }
  return new Conversion();
}

/**
 * Ledger inputs with each county's lot share replaced, per draw (the attached pool's shares of homes where a type is
 * possible). Everything else is the run's own: the uptake level stays fitted on the detached lots' share.
 */
export function withLotShares(inputs: readonly AduLedgerInputs[], shares: readonly Float64Array[]): AduLedgerInputs[] {
  if (shares.length !== inputs.length) throw new Error("ledger lot shares: one row per county");
  return inputs.map((L, i) => {
    const sh = shares[i]!;
    if (sh.length !== L.lotShare.length) throw new Error("ledger lot shares: one value per draw");
    if (sh.some((x) => !(x >= 0 && x <= 1))) throw new Error("ledger lot shares must lie in 0 to 1");
    return { ...L, lotShare: Float64Array.from(sh) };
  });
}
