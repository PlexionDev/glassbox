/**
 * Lot fit for the F4 levers setbacks and max_stories (D-373 register, docs/F4-LEVER-DESIGN.md sections 4.3 and 4.5;
 * built under D-382). One function for every setting, the official one included; effects are reported as
 * f(setting) / f(official), so at the official setting every figure is unchanged.
 *
 * What:   (1) setbacks: T(setting), the smallest lot that holds the existing house and a detached ADU, and the factor
 *             g = S(T(setting)) / S(T(official)) on the fitted lot-room share, where S(T) is the share of lots of at
 *             least T sq ft in the training-split lot bins of the county's density class
 *             (validation/lot_size_cap_bins.json bin_shares_mean, copied into assumptions/levers/lot_fit.yaml).
 *         (2) max_stories: f(stories) = mean over the class's lot-area bins of the homes that fit on a lot,
 *             min(homes per lot, floor(stories x buildable footprint / gross floor area per home)), and the ratio
 *             f(setting) / f(official) that the run applies to homes per project.
 *         (3) storyCostFactor: 1 + s x (fourth-story premium + second-stair share) above 3 stories, s the share of
 *             projects that gain homes from the extra height (storyCostShare), the stair skipped when the single_stair
 *             setting covers that height; homesPerProject caps u x k at the building's largest size. In the run
 *             the taller form carries the full premium and stair (share 1) and chooseStoryForm keeps the better of it
 *             and the 3-story form, so a height permission never lowers homes; storyCostShare is reported only.
 * Why:    HB 2186 6305(6) and SB 1346 603.2(h) cap ADU side and rear setbacks at 4 ft; the cap only opens a lot where
 *         an ADU setback is the binding dimension. Height limits decide how many homes a lot holds.
 * Method: Geometry as written in the register. Lot: a rectangle of width w and depth r w. House: a rectangle of
 *         footprint H, depth over width q (width sqrt(H / q), depth q sqrt(H / q)), front setback F, side setbacks
 *         s_h. ADU: a square of footprint A in the rear yard, separation e behind the house, rear setback r_a, side
 *         setback s_a on both sides. The lot fits when w >= sqrt(H / q) + 2 s_h, w >= sqrt(A) + 2 s_a and
 *         r w >= F + q sqrt(H / q) + e + sqrt(A) + r_a; T = r w_min^2. The bills' cap touches only s_a and r_a.
 *         Within a bin, lot areas are assumed log-uniform (as pipeline/lot_size_cap_bins.py assumes; labelled assumed
 *         and assumption-driven). Buildable footprint for a 2 to 6 home building = min(coverage x lot area, the
 *         rectangle inside the front setback F, the side setbacks s_h and the principal building's own rear setback,
 *         f4_local_principal_rear_setback_ft, not the ADU's); no bill changes these, so f does not move with the
 *         setbacks lever's ADU settings.
 * Draws (D-384): every new F4 input with a range is drawn from a two-piece uniform, half the mass between low and
 *         central and half between central and high, so its frozen central value is the median of its draws.
 *         Until model/src/rng.ts has that type (group H), lot_fit.yaml records it as `two_piece_uniform: {low, high}`
 *         beside a fixed distribution, and drawLotFitParameters (below) draws it; drawParameters would hold it fixed.
 * Invariants (tested): g = 1 at the official setting; the bill setting gives g = 1 exactly at central values (house
 *         width binds); smaller ADU setbacks never lower g; homes per project non-decreasing in stories and never
 *         above homes per lot; floor area <= stories x lot area x coverage; storyCostFactor(3) = 1; s in [0, 1].
 * Pure: no I/O. Inputs come from assumptions/levers/lot_fit.yaml through drawLotFitParameters (and
 * ss_cost_saving_share from assumptions/levers/single_stair.yaml through drawParameters).
 */

import { get, streamSeed, type Draws } from "./params.ts";
import { makeRng, sample } from "./rng.ts";
import type { AssumptionFile } from "./assumptions.ts";
import type { DensityClass } from "./eligibility.ts";

export const SQFT_PER_ACRE = 43_560;

/** Bin keys and edges in acres, as pipeline/lot_size_cap_bins.py BINS (the lowest lower edge at 1,000 sq ft). */
export const LOT_BINS_ACRES: readonly (readonly [string, number, number])[] = [
  ["lt_0115", 1_000 / SQFT_PER_ACRE, 0.115],
  ["b0115_025", 0.115, 0.25],
  ["b025_1", 0.25, 1.0],
  ["b1_10", 1.0, 10.0],
  ["ge_10", 10.0, 100.0],
];

/**
 * D-384 two-piece uniform: u in [0, 1) maps to low + 2u (central - low) below the median and to
 * central + (2u - 1)(high - central) above it, so half the draws fall on each side of central (its median).
 * A local helper until model/src/rng.ts carries the type (group H); the integrator unifies the two.
 */
export function twoPieceUniform(u: number, low: number, central: number, high: number): number {
  if (!(low <= central && central <= high)) throw new Error("two-piece uniform needs low <= central <= high");
  return u < 0.5 ? low + 2 * u * (central - low) : central + (2 * u - 1) * (high - central);
}

type LotFitParameter = AssumptionFile["parameters"][number] & { two_piece_uniform?: { low: number; high: number } };

/**
 * Draws for every lot_fit.yaml parameter, on the same per-id streams as drawParameters (seed XOR the id's hash): a
 * parameter with `two_piece_uniform` is drawn from it around its value; any other from its distribution.
 */
export function drawLotFitParameters(file: AssumptionFile, draws: number, seed: number): Draws {
  const out: Draws = new Map();
  for (const p of file.parameters as LotFitParameter[]) {
    const rng = makeRng(streamSeed(seed, p.id));
    const arr = new Float64Array(draws);
    const t = p.two_piece_uniform;
    for (let d = 0; d < draws; d++) arr[d] = t ? twoPieceUniform(rng(), t.low, p.value, t.high) : sample(p.distribution, p.value, rng);
    out.set(p.id, arr);
  }
  return out;
}

/** Lots (counts or shares) per bin key. */
export type LotBins = Record<string, number>;

/** How lot areas spread inside a bin: log-uniform (the register's assumed shape) or uniform (a sensitivity). */
export type WithinBinShape = "log-uniform" | "uniform";

/** Share of lots with area >= sqft; mirrors pipeline/lot_size_cap_bins.py share_at_least for the log-uniform shape. */
export function shareAtLeast(bins: LotBins, sqft: number, shape: WithinBinShape = "log-uniform"): number {
  const a = sqft / SQFT_PER_ACRE;
  let known = 0, above = 0;
  for (const [k, lo, hi] of LOT_BINS_ACRES) {
    const n = bins[k] ?? 0;
    known += n;
    if (a <= lo) above += n;
    else if (a < hi) above += shape === "uniform" ? (n * (hi - a)) / (hi - lo) : (n * (Math.log(hi) - Math.log(a))) / (Math.log(hi) - Math.log(lo));
  }
  if (!(known > 0)) throw new Error("lot fit: lot bins hold no lots");
  return above / known;
}

/** The class's mean bin shares, from lf_bin_share_<class>_<bin> (one value per draw; fixed parameters). */
export function binsForClass(params: Draws, cls: DensityClass, d: number): LotBins {
  const out: LotBins = {};
  for (const [k] of LOT_BINS_ACRES) out[k] = get(params, `lf_bin_share_${cls}_${k}`)[d]!;
  return out;
}

// --------------------------------------------------------------------------------------------- setbacks

export const SETBACK_SETTINGS = ["local rules", "4 ft side and rear for ADUs (HB 2186, SB 1346)", "no side or rear setback for the ADU"] as const;
export type SetbackSetting = (typeof SETBACK_SETTINGS)[number];
export const OFFICIAL_SETBACKS: SetbackSetting = "local rules";

export interface LotGeometry {
  /** House footprint H, sq ft. */
  houseFootprint: number;
  /** House depth over width q. */
  houseAspect: number;
  /** ADU footprint A, sq ft (a square). */
  aduFootprint: number;
  /** Front setback F, ft. */
  frontSetback: number;
  /** Local side setback, ft: the house's s_h, and the ADU's s_a under local rules. */
  localSideSetback: number;
  /** Local rear setback for an accessory building, ft: the ADU's r_a under local rules. */
  localRearSetback: number;
  /** The bills' largest ADU side and rear setback, ft. */
  billSetbackCap: number;
  /** Lot depth over width r. */
  lotDepthToWidth: number;
  /** Separation e between the house and the ADU, ft. */
  separation: number;
}

/** The ADU's side and rear setbacks under a setting. The cap only lowers a local setback, never raises it. */
export function aduSetbacks(setting: SetbackSetting, g: LotGeometry): { side: number; rear: number } {
  if (setting === "local rules") return { side: g.localSideSetback, rear: g.localRearSetback };
  if (setting === "no side or rear setback for the ADU") return { side: 0, rear: 0 };
  if (setting === "4 ft side and rear for ADUs (HB 2186, SB 1346)") return { side: Math.min(g.localSideSetback, g.billSetbackCap), rear: Math.min(g.localRearSetback, g.billSetbackCap) };
  throw new Error(`lot fit: unknown setbacks setting '${setting as string}'`);
}

export type Binding = "house width" | "ADU width" | "depth";

/** T(setting): the smallest lot (sq ft) that holds the house and a detached ADU, its width and the binding dimension. */
export function smallestLotForAdu(setting: SetbackSetting, g: LotGeometry): { sqft: number; widthFt: number; binding: Binding } {
  const { side, rear } = aduSetbacks(setting, g);
  const houseW = Math.sqrt(g.houseFootprint / g.houseAspect);
  const houseD = g.houseAspect * houseW;
  const aduSide = Math.sqrt(g.aduFootprint);
  const widths: [Binding, number][] = [
    ["house width", houseW + 2 * g.localSideSetback],
    ["ADU width", aduSide + 2 * side],
    ["depth", (g.frontSetback + houseD + g.separation + aduSide + rear) / g.lotDepthToWidth],
  ];
  let [binding, w] = widths[0]!;
  for (const [b, x] of widths) if (x > w) [binding, w] = [b, x];
  return { sqft: g.lotDepthToWidth * w * w, widthFt: w, binding };
}

/** g = S(T(setting)) / S(T(official)); exactly 1 when both settings give the same smallest lot. */
export function setbackRoomFactor(bins: LotBins, setting: SetbackSetting, g: LotGeometry, shape: WithinBinShape = "log-uniform"): number {
  const tSet = smallestLotForAdu(setting, g).sqft;
  const tOff = smallestLotForAdu(OFFICIAL_SETBACKS, g).sqft;
  if (tSet === tOff) return 1;
  const sOff = shareAtLeast(bins, tOff, shape);
  if (!(sOff > 0)) throw new Error("lot fit: no lot holds the house and an ADU under local rules");
  return shareAtLeast(bins, tSet, shape) / sOff;
}

/** The geometry for draw d from lot_fit.yaml's f4_ parameters. */
export function geometryAt(params: Draws, d: number): LotGeometry {
  const v = (id: string) => get(params, id)[d]!;
  return {
    houseFootprint: v("f4_house_footprint_sqft"), houseAspect: v("f4_house_aspect_ratio"), aduFootprint: v("f4_adu_footprint_sqft"),
    frontSetback: v("f4_front_setback_ft"), localSideSetback: v("f4_local_side_setback_ft"), localRearSetback: v("f4_local_rear_setback_ft"),
    billSetbackCap: v("f4_bill_setback_cap_ft"), lotDepthToWidth: v("f4_lot_depth_to_width"), separation: v("f4_building_separation_ft"),
  };
}

/** g per draw for one density class: the factor eligibility.ts roomShareWithSetbacks applies to the room share. */
export function setbackRoomFactorDraws(params: Draws, cls: DensityClass, setting: SetbackSetting, draws: number, shape: WithinBinShape = "log-uniform"): Float64Array {
  const out = new Float64Array(draws);
  for (let d = 0; d < draws; d++) out[d] = setting === OFFICIAL_SETBACKS ? 1 : setbackRoomFactor(binsForClass(params, cls, d), setting, geometryAt(params, d), shape);
  return out;
}

// --------------------------------------------------------------------------------------------- max_stories

export const OFFICIAL_STORIES = 3;
export const STORY_SETTINGS = [1, 2, 3, 4] as const;

export interface BuildingFit {
  /** Homes per lot a project may hold (the run's homes per project, 2 to 6). */
  homesPerLot: number;
  /** Gross floor area per home, sq ft (SOC basis: exterior dimensions, common areas included; no circulation add-on). */
  grossSqftPerHome: number;
  /** Largest share of the lot a building may cover. */
  coverage: number;
  /** Front setback F, side setbacks s_h and the principal building's rear setback, ft; no bill changes these. */
  frontSetback: number;
  sideSetback: number;
  rearSetback: number;
  /** Lot depth over width r. */
  lotDepthToWidth: number;
}

/** Homes that fit on one lot of lotSqft at a story limit, with the footprint and floor area they use. */
export function homesOnLot(lotSqft: number, stories: number, b: BuildingFit): { homes: number; footprint: number; floorArea: number } {
  const w = Math.sqrt(lotSqft / b.lotDepthToWidth);
  const envelope = Math.max(0, w - 2 * b.sideSetback) * Math.max(0, b.lotDepthToWidth * w - b.frontSetback - b.rearSetback);
  const footprint = Math.min(b.coverage * lotSqft, envelope);
  const homes = Math.max(0, Math.min(b.homesPerLot, Math.floor((stories * footprint) / b.grossSqftPerHome)));
  return { homes, footprint, floorArea: homes * b.grossSqftPerHome };
}

/** f(stories): mean homes that fit per lot over the class's bins, log-uniform inside each bin (midpoints of a log grid). */
export function homesThatFit(bins: LotBins, stories: number, b: BuildingFit, steps = 400): number {
  let num = 0, den = 0;
  for (const [k, lo, hi] of LOT_BINS_ACRES) {
    const n = bins[k] ?? 0;
    if (!n) continue;
    for (let i = 0; i < steps; i++) {
      const a = Math.exp(Math.log(lo) + ((i + 0.5) * (Math.log(hi) - Math.log(lo))) / steps) * SQFT_PER_ACRE;
      num += (n / steps) * homesOnLot(a, stories, b).homes;
      den += n / steps;
    }
  }
  if (!(den > 0)) throw new Error("lot fit: lot bins hold no lots");
  return num / den;
}

/** f(setting) / f(official); exactly 1 at the official story limit (and 1 when nothing fits at the official limit). */
export function storiesFactor(bins: LotBins, stories: number, b: BuildingFit, official = OFFICIAL_STORIES): number {
  if (stories === official) return 1;
  const fOff = homesThatFit(bins, official, b);
  return fOff > 0 ? homesThatFit(bins, stories, b) / fOff : 1;
}

/** The building fit for draw d: homes per lot from the run, the rest from lot_fit.yaml. */
export function buildingFitAt(params: Draws, d: number, homesPerLot: number): BuildingFit {
  const v = (id: string) => get(params, id)[d]!;
  return {
    homesPerLot, grossSqftPerHome: v("f4_gross_sqft_per_home"), coverage: v("f4_max_building_coverage"),
    frontSetback: v("f4_front_setback_ft"), sideSetback: v("f4_local_side_setback_ft"), rearSetback: v("f4_local_principal_rear_setback_ft"),
    lotDepthToWidth: v("f4_lot_depth_to_width"),
  };
}

/** f(setting) / f(official) per draw for one density class; homesPerLot[d] is the run's homes per project. */
export function storiesFactorDraws(params: Draws, cls: DensityClass, stories: number, homesPerLot: ArrayLike<number>, draws: number): Float64Array {
  const out = new Float64Array(draws);
  for (let d = 0; d < draws; d++) out[d] = stories === OFFICIAL_STORIES ? 1 : storiesFactor(binsForClass(params, cls, d), stories, buildingFitAt(params, d, homesPerLot[d]!));
  return out;
}

/**
 * Homes per project the run uses under a story limit (coordinator ruling F2): u x k, capped at the building's largest
 * size (the benchmark's maxUnits), so a taller limit never makes a building larger than the scenario allows.
 */
export function homesPerProject(u: number, k: number, maxUnits: number): number {
  return Math.min(u * k, maxUnits);
}

/**
 * s, the share of projects that use a height above 3 stories (coordinator ruling F1: a height permission is optional,
 * so only projects that gain homes from it pay for it): over the class's lots (log-uniform inside each bin), among lots
 * that hold a 2 to 6 home project at the setting (at least 2 homes), the lot-weighted share where the setting fits more
 * homes than 3 stories. 0 at 3 stories or fewer.
 */
export function storyCostShare(bins: LotBins, stories: number, b: BuildingFit, steps = 400): number {
  if (stories <= OFFICIAL_STORIES) return 0;
  let num = 0, den = 0;
  for (const [k, lo, hi] of LOT_BINS_ACRES) {
    const n = bins[k] ?? 0;
    if (!n) continue;
    for (let i = 0; i < steps; i++) {
      const a = Math.exp(Math.log(lo) + ((i + 0.5) * (Math.log(hi) - Math.log(lo))) / steps) * SQFT_PER_ACRE;
      const tall = homesOnLot(a, stories, b).homes;
      if (tall < 2) continue;
      den += n / steps;
      if (tall > homesOnLot(a, OFFICIAL_STORIES, b).homes) num += n / steps;
    }
  }
  return den > 0 ? num / den : 0;
}

/** s per draw for one density class (homesPerLot[d] is the run's homes per project). */
export function storyCostShareDraws(params: Draws, cls: DensityClass, stories: number, homesPerLot: ArrayLike<number>, draws: number): Float64Array {
  const out = new Float64Array(draws);
  if (stories <= OFFICIAL_STORIES) return out;
  for (let d = 0; d < draws; d++) out[d] = storyCostShare(binsForClass(params, cls, d), stories, buildingFitAt(params, d, homesPerLot[d]!));
  return out;
}

/** One building form for a project: the share of projects that pencil and the homes each holds. */
export interface StoryForm {
  pencil: number;
  homesPerProject: number;
}

/**
 * Coordinator ruling (D-382): a height permission is optional, so it never lowers homes. Above 3 stories the builder
 * takes the better of the 3-story form (official cost, k = 1) and the taller form (full premium and stair, k for that
 * height, capped): the higher share that pencils, with that form's homes per project (a tie goes to the taller form,
 * which holds at least as many homes). At 3 stories or fewer the limit is a restriction, not an option: the setting's
 * own form is used. Output, pencil x (homes - 1), is then non-decreasing in stories (tested).
 */
export function chooseStoryForm(stories: number, official: StoryForm, atSetting: StoryForm): StoryForm & { usesHeight: boolean } {
  if (stories <= OFFICIAL_STORIES) return { ...atSetting, usesHeight: false };
  return atSetting.pencil >= official.pencil && atSetting.homesPerProject >= official.homesPerProject
    ? { ...atSetting, usesHeight: true }
    : { ...official, usesHeight: false };
}

/**
 * Hard-cost factor for the story limit: 1 at 3 stories or fewer; above 3, 1 + s x (fourth-story structural premium +
 * second-stair and corridor share), s from storyCostShare, the stair skipped when the single_stair setting (stories
 * allowed with one stair, null = off) covers that height. The stair share is Pew's share of construction cost, applied
 * to hard (construction) cost, the same basis as singleStair.ts (docs/f5-wiring/F.md).
 */
export function storyCostFactor(stories: number, singleStairStories: number | null, premiumAbove3: number, secondStairShare: number, share: number): number {
  if (stories <= OFFICIAL_STORIES) return 1;
  const stairCovered = singleStairStories !== null && singleStairStories >= stories;
  return 1 + share * (premiumAbove3 + (stairCovered ? 0 : secondStairShare));
}
