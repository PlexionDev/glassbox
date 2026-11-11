/**
 * Eligible lots — single-family detached lots per county, how many have room
 * to build, and a confidence label.
 *
 * What:   Per county and draw: (1) single-family detached lots on the ACS
 *         basis (so rates borrowed from sibling places, measured per ACS home,
 *         apply), and (2) the share of those lots of at least ~5,000 sq ft —
 *         room for a detached ADU or a small 2–6-home building.
 * Why:    Most counties lack usable parcels; the national estimates must carry
 *         their tested error (validation/eligible_lots_validation.json, D-042, D-046).
 * Method: high   — the county's own parcel count, converted to the ACS basis
 *                  by the validated ratio k.
 *         medium — rural and suburban counties: ACS detached homes × exp(e), e
 *                  drawn from that density class's validation errors
 *                  (leave-one-out on training counties + the held-out test set);
 *                  with state pooling (E-119), e = the state's pooled shift +
 *                  a between-state normal term + a within-state error.
 *         low    — urban counties (few validation counties, New York City
 *                  boroughs missed by 30–40%), rowhouse-dominant counties
 *                  (attached ≥ 50% of single-unit homes) and dense cores
 *                  (detached < 10% of homes): wide ranges.
 *         Lot room: the county's own parcel lot areas where usable; otherwise a
 *         logistic model on housing density and the share of homes built
 *         before 1940, with that class's validation errors added.
 */

import { makeRng, randInt, sample } from "./rng.ts";

export type Confidence = "high" | "medium" | "low";
export type DensityClass = "rural" | "suburban" | "urban";

export interface EligibilityInput {
  acsDetached: number;
  /** All homes (ACS B25001). */
  housingUnits: number;
  /** Attached share of single-unit homes (ACS). */
  attachedShare: number;
  /** Homes per square mile of land. */
  density: number;
  /** Share of homes built before 1940 (ACS B25034). */
  pre1940: number;
  /** Single-family detached parcels counted from the county's own parcel data, if usable. */
  parcelCount?: number;
  /** Share of those parcels with lots ≥ ~5,000 sq ft, from the county's own lot areas, if usable. */
  parcelRoomShare?: number;
}

export interface EligibilitySettings {
  /** Validated ratio of parcels to ACS detached homes in ordinary counties, by density class (D-057). */
  kByClass: Record<DensityClass, number>;
  /** Density-class boundaries, homes per sq mi: rural < suburban < urban. */
  suburbanFrom: number;
  urbanFrom: number;
  /** Validation errors (log of actual ÷ estimate) by density class. */
  lotErrorsByClass: Record<DensityClass, number[]>;
  attachedDominantThreshold: number;
  denseCoreSfdShare: number;
  /** Factor range (relative to ordinary counties) for rowhouse-dominant and dense-core counties. */
  specialCaseFactor: { min: number; max: number };
  /** Lot-room model: logit(share ≥ ~5,000 sq ft) = b0 + b1·ln(density) + b2·pre1940. */
  roomCoefficients: [number, number, number];
  /** Validation errors in share points, by density class. */
  roomErrorsByClass: Record<DensityClass, number[]>;
  /** E-119 (D-153, D-136): when set, a national estimate's log error is shift + sqrt(variance)·z + w — the run
   *  state's partially pooled shift and its remaining variance (a state with no validation county: shift 0 and the
   *  between-state variance), z standard normal, w from the class's within-state errors — instead of lotErrorsByClass. */
  statePooling?: { shift: number; variance: number; withinErrorsByClass: Record<DensityClass, number[]>;
    /** One standard-normal draw per draw index, shared by every county of the run state (the shift is common to a
     *  state's counties, so it must not average out of state totals; E-119 amendment). Drawn per county if absent. */
    z?: Float64Array };
}

export interface EligibleLots {
  draws: Float64Array;
  /** Share of lots with room (~5,000 sq ft or more), per draw. */
  roomShare: Float64Array;
  confidence: Confidence;
  densityClass: DensityClass;
  basis: string;
}

export function densityClass(density: number, s: Pick<EligibilitySettings, "suburbanFrom" | "urbanFrom">): DensityClass {
  return density >= s.urbanFrom ? "urban" : density >= s.suburbanFrom ? "suburban" : "rural";
}

/** Thresholds for county types by homes per square mile (E-036 range widths); equal to eligibility.yaml's
 *  density_suburban_from / density_urban_from (a test holds them together). */
export const COUNTY_TYPE_THRESHOLDS = { suburbanFrom: 75, urbanFrom: 750 } as const;

/**
 * County type for baseline range widths (E-036): the one rule shared by production runs, as-of runs and the
 * retrocast refit back-test (D-072), so the same homes and land always give the same type. No land ⇒ density 0.
 * `strict`: a county with no row is an error (as-of builds give every permit geography a row); otherwise rural.
 */
export function countyTypeLookup(rows: Iterable<{ geoid: string; housingUnits: number; landSqmi: number }>, strict = false): (geoid: string) => DensityClass {
  const m = new Map<string, DensityClass>();
  for (const r of rows) m.set(r.geoid, densityClass(r.landSqmi > 0 ? r.housingUnits / r.landSqmi : 0, COUNTY_TYPE_THRESHOLDS));
  return (g) => {
    const t = m.get(g);
    if (t) return t;
    if (strict) throw new Error(`county ${g}: no homes-and-land row for its type`);
    return "rural";
  };
}

/**
 * Housing density where a county's median home sits (E-019): tracts sorted by homes per square mile of land,
 * the density of the tract at which cumulative homes reach half the county's. Describes what a typical owner
 * or builder faces, unlike county-wide density, which large counties with empty land pull down.
 */
export function medianHomeDensity(tracts: { housingUnits: number; landSqmi: number }[]): number | undefined {
  const ts = tracts.filter((t) => t.housingUnits > 0 && t.landSqmi > 0).map((t) => ({ hu: t.housingUnits, d: t.housingUnits / t.landSqmi })).sort((a, b) => a.d - b.d);
  const total = ts.reduce((s, t) => s + t.hu, 0);
  let cum = 0;
  for (const t of ts) { cum += t.hu; if (cum >= total / 2) return t.d; }
  return undefined;
}

/** Central lot-room share from the validated model (no error). */
export function roomShareCentral(density: number, pre1940: number, b: [number, number, number]): number {
  const z = b[0] + b[1] * Math.log(Math.max(density, 1e-6)) + b[2] * pre1940;
  return 1 / (1 + Math.exp(-z));
}

/**
 * D-382 (F4 setbacks lever): the lot-room share per draw times g = S(T(setting)) / S(T(official)) from
 * model/src/lotFit.ts setbackRoomFactorDraws, capped at 1. A factor, not a refit: the room model and its truth counties
 * are untouched, and at the official setting (g = 1 in every draw) the result equals the input in every draw. A new
 * array; the input is not changed (the reference room share is never passed here).
 */
export function roomShareWithSetbacks(room: Float64Array, g: Float64Array): Float64Array {
  if (g.length !== room.length) throw new Error("setbacks: one factor per room-share draw");
  return room.map((r, d) => (g[d] === 1 ? r : Math.min(1, r * g[d]!)));
}

export function eligibleLots(inp: EligibilityInput, s: EligibilitySettings, draws: number, seed: number): EligibleLots {
  const cls = densityClass(inp.density, s);
  const rng = makeRng(seed);
  const lots = new Float64Array(draws);
  const room = new Float64Array(draws);
  const roomCentral = roomShareCentral(inp.density, inp.pre1940, s.roomCoefficients);
  const roomErrs = s.roomErrorsByClass[cls];
  for (let d = 0; d < draws; d++) {
    if (inp.parcelRoomShare !== undefined) {
      room[d] = inp.parcelRoomShare; // measured from the county's own parcels
      continue;
    }
    const e = roomErrs.length ? roomErrs[randInt(rng, roomErrs.length)]! : 0;
    room[d] = Math.min(1, Math.max(0, roomCentral + e));
  }
  const special = inp.attachedShare >= s.attachedDominantThreshold || inp.acsDetached / Math.max(inp.housingUnits, 1) < s.denseCoreSfdShare;
  if (inp.parcelCount !== undefined && inp.parcelCount >= 0) {
    lots.fill(inp.parcelCount / s.kByClass[cls]);
    return { draws: lots, roomShare: room, confidence: special || cls === "urban" ? "medium" : "high", densityClass: cls, basis: "parcel count" };
  }
  if (special) {
    const { min, max } = s.specialCaseFactor;
    for (let d = 0; d < draws; d++) lots[d] = inp.acsDetached * (min + (max - min) * rng());
    return { draws: lots, roomShare: room, confidence: "low", densityClass: cls, basis: "national estimate (rowhouse-dominant or dense core)" };
  }
  const sp = s.statePooling;
  const errs = sp ? sp.withinErrorsByClass[cls] : s.lotErrorsByClass[cls];
  if (!errs.length) throw new Error(`no validation errors for ${cls} counties`);
  if (sp) {
    const sd = Math.sqrt(Math.max(0, sp.variance));
    for (let d = 0; d < draws; d++) {
      const w = errs[randInt(rng, errs.length)]!;
      const z = sp.z ? sp.z[d]! : sample({ type: "normal", mean: 0, sd: 1 }, 0, rng);
      lots[d] = inp.acsDetached * Math.exp(sp.shift + sd * z + w);
    }
  } else for (let d = 0; d < draws; d++) lots[d] = inp.acsDetached * Math.exp(errs[randInt(rng, errs.length)]!);
  return { draws: lots, roomShare: room, confidence: cls === "urban" ? "low" : "medium", densityClass: cls, basis: "national estimate" };
}

export interface ZoningRow {
  geoid: string;
  share: number;
  low: number;
  high: number;
}

export interface ZoningShare {
  draws: Float64Array;
  basis: "own zoning layer" | "borrowed from sibling places";
  /** high: own layer; low: borrowed (tested hide-one errors are large, D-057). */
  confidence: "high" | "low";
}

/**
 * Share of single-family lots in zones that allow only one home per lot
 * (missing-middle scenario, D-045). A county with its own open zoning layer
 * draws within its classification bounds; any other county draws a random
 * sibling county's value (within that sibling's bounds), so the borrowed
 * range carries the siblings' real spread — the leave-one-out test missed
 * the least restrictive counties by up to 0.21.
 */
export function zoningShare(geoid: string, siblings: ZoningRow[], draws: number, seed: number, borrowErrors: number[] = []): ZoningShare {
  if (siblings.length === 0) throw new Error("zoningShare needs at least one sibling county");
  const rng = makeRng(seed);
  const out = new Float64Array(draws);
  const own = siblings.find((s) => s.geoid === geoid);
  if (own) {
    for (let d = 0; d < draws; d++) out[d] = own.low + (own.high - own.low) * rng();
    return { draws: out, basis: "own zoning layer", confidence: "high" };
  }
  // Borrowed (D-057): the siblings' median plus an observed hide-one error (actual − borrowed estimate),
  // so the range is as wide as borrowing has actually missed; without errors, a random sibling as before.
  const shares = siblings.map((s) => s.share).sort((a, b) => a - b);
  const median = shares.length % 2 ? shares[(shares.length - 1) / 2]! : (shares[shares.length / 2 - 1]! + shares[shares.length / 2]!) / 2;
  for (let d = 0; d < draws; d++) {
    if (borrowErrors.length) out[d] = Math.min(1, Math.max(0, median + borrowErrors[randInt(rng, borrowErrors.length)]!));
    else { const s = siblings[randInt(rng, siblings.length)]!; out[d] = s.low + (s.high - s.low) * rng(); }
  }
  return { draws: out, basis: "borrowed from sibling places", confidence: "low" };
}
