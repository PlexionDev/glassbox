/**
 * Builder economics rebuild, NEXT VERSION, freeze-5 changes (docs/F5-FUNNEL-PLAN.md section 2.2; lane P; E-193).
 * Not read by production or freeze-3; nothing outside turbo/src/rebuild/ imports it (isolation test). The one module
 * permitted to import it after a recorded pass is app/scripts/pencils-stage.ts (E-193 registration scoring.after_pass).
 *
 * What:   The changes of plan 2.2, each with its reason (terms in turbo/assumptions/rebuild_r2r3_v2.yaml):
 *           C8  rule1(): D-314 rule 1, no rent aging on the yield basis. The hurdle H is a yield that already prices a
 *               held building's life, so ageing the new-unit rent (D-311) charged age twice. A held unit keeps its
 *               age-zero rent: the gradient and the all-stock floor are both set to 0.
 *           C9  ownerShareByBuildings() and mixInputsV2(): D-314 rule 2, the owner-occupant share counts buildings
 *               (one owner unit per owner-occupied 2-4 building), with no second qualifying factor on top of the FHA
 *               gates that evaluate() already applies.
 *           C10 leverCostTerms() and applyLeverCosts(): the lever cost hook, a pure function of lever settings. At the
 *               official settings it returns null and applyLeverCosts() returns the same objects, so every number is
 *               identical bit for bit (tested).
 *           stage: pencilShare(): S, the mix-weighted share of lots on which the best 2-4 unit option's margin over
 *               its hurdle is positive for the builder types present (types under rb_realistic_type_share of the
 *               mix of the option's size class are not counted), averaged over draws (plan 2.2 item 5). Pencils lots
 *               = Fits lots x S; labelled "at today's costs and rents" and never applied at a later horizon (G-D).
 *         Rules 3 and 4 of D-314 are not applied (no published source fetched through the guard): listed as limits.
 *         The stage does not feed Likely built (plan 2.2 item 6).
 * Levers (C10), each term with its reason:
 *   E by_right / design_standards: the extra approval months of approvalProcessEffect() lengthen the schedule (time is
 *     priced by the IRR against H, R2 fix 1), and its premiumAdd (approval uncertainty) is added to the type's hurdle
 *     premium; its costRatio (interest carried over the extra months) is NOT applied, because the rebuilt basis charges
 *     no interest line (fix 1: financing once, inside H). Reviewed lots (share reviewShare) also carry the design
 *     cost premium on hard cost. S is then the review-share mix of S on plain and reviewed lots.
 *   G parking_per_home: spaces built per home = parkingSpacesBuilt(R, s, cap) (model/src/parkingCap.ts); null = no
 *     cap in force (today's requirement R, the layer's official term).
 *   B single_stair and F max_stories: storyCostFactor() is 1 at 3 stories or fewer by its definition, and the layer's
 *     2-4 unit options are buildings of at most 3 stories, so neither changes a 2-4 option at any setting (tested).
 *   fees: fee_scale multiplies the county fee per unit (1 official).
 */

import { approvalProcessEffect, get, type ByRightSetting, type DesignStandardsSetting, type Draws } from "../../../model/index.ts";
import { parkingSpacesBuilt } from "../../../model/src/parkingCap.ts";
import { storyCostFactor } from "../../../model/src/lotFit.ts";
import { CELLS, type Cell } from "../options.ts";
import { BPS_CLASS, IS_2_4, TYPE_OPTIONS, evaluate, landSurplus, lotMarketPrice, type BuilderType, type RCounty, type RDraw, type ROption } from "./layer.ts";
import type { MixInputs } from "./mix.ts";

// ---------------------------------------------------------------------------------------------- C8, rule 1

/** D-314 rule 1: no rent aging on the yield basis. Returns `c` itself when nothing ages already. */
export function rule1(c: RCounty): RCounty {
  if (c.ageGradient === 0 && c.rentFloor.u2 === 0 && c.rentFloor.u34 === 0 && c.rentFloor.u5p === 0) return c;
  return { ...c, ageGradient: 0, rentFloor: { u2: 0, u34: 0, u5p: 0 } };
}

// ---------------------------------------------------------------------------------------------- C9, rule 2

/** Homes per building of the 2-4 unit stock from ACS B25024 homes in 2-unit and 3-4 unit buildings. */
export function homesPer2to4Building(units2: number, units34: number, homesPer34: number): number | null {
  if (!(units2 >= 0 && units34 >= 0) || units2 + units34 <= 0) return null;
  if (!(homesPer34 >= 3 && homesPer34 <= 4)) throw new Error(`homes per 3-4 unit building must lie in [3, 4] (got ${homesPer34})`);
  return (units2 + units34) / (units2 / 2 + units34 / homesPer34);
}

/** D-314 rule 2: owner-occupied share of 2-4 unit BUILDINGS = owner-occupied share of their homes x homes per building
 *  (one owner unit per owner-occupied building), at most 1. */
export function ownerShareByBuildings(ownerUnitShare: number, homesPerBuilding: number): number {
  if (!(ownerUnitShare >= 0)) return 0;
  return Math.min(1, ownerUnitShare * homesPerBuilding);
}

/** Mix inputs under rule 2: the building share, and no second qualifying factor (the FHA gates already apply). */
export function mixInputsV2(x: Omit<MixInputs, "ownerOccupied2_4Share" | "qualifyingShare"> & { ownerBuildingShare: number }): MixInputs {
  const { ownerBuildingShare, ...rest } = x;
  return { ...rest, ownerOccupied2_4Share: ownerBuildingShare, qualifyingShare: 1 };
}

// ---------------------------------------------------------------------------------------------- C10, lever cost hook

export type SingleStairSetting = "off" | 4 | 5 | 6;
export interface LeverSettings {
  by_right?: ByRightSetting;
  design_standards?: DesignStandardsSetting;
  /** User setting of design_standards: hard-cost premium on reviewed lots (default the register's central 0.02). */
  design_cost_premium?: number;
  /** Cap on required parking spaces per home; null or absent = no cap in force (today's requirement). */
  parking_per_home?: number | null;
  single_stair?: SingleStairSetting;
  max_stories?: number;
  fee_scale?: number;
}
export const OFFICIAL_LEVERS: Readonly<Required<LeverSettings>> = Object.freeze({
  by_right: "by_right", design_standards: "objective", design_cost_premium: 0.02, parking_per_home: null, single_stair: "off", max_stories: 3, fee_scale: 1,
});

/** One draw of the lever cost terms on one group of lots. */
export interface LeverCostDraw { extraMonths: number; premiumAdd: number; hardFactor: number; parkingPerUnit: number | null; feeScale: number }
/** Per draw: terms on plain lots, on reviewed lots, and the reviewed share of lots. */
export interface LeverCostTerms { plain: LeverCostDraw[]; reviewed: LeverCostDraw[]; reviewShare: Float64Array }

export function isOfficial(s: LeverSettings): boolean {
  return (s.by_right ?? "by_right") === "by_right" && (s.design_standards ?? "objective") === "objective" && (s.parking_per_home ?? null) === null
    && (s.fee_scale ?? 1) === 1 && (s.single_stair ?? "off") === "off" && (s.max_stories ?? 3) === 3;
}

/** The hard-cost factor the F and B levers put on a building of `stories` stories (1 at 3 stories or fewer). */
export const storyFactor = (stories: number, s: LeverSettings, premiumAbove3: number, secondStairShare: number) =>
  storyCostFactor(stories, s.single_stair === undefined || s.single_stair === "off" ? null : s.single_stair, premiumAbove3, secondStairShare, 1);

/** The 2-4 unit options of the layer are buildings of at most 3 stories (T1 prototypes; register lot_fit). */
export const STORIES_2_4 = 3;

/**
 * Lever cost terms per draw (pure). null at the official settings: nothing to apply, every number unchanged.
 * `params` holds the production draws with assumptions/levers/approval_process.yaml and approval_clocks.yaml;
 * `parkingRequired` and `parkingShareDropped` are the draws of parking_spaces_required_per_unit and parking_share_dropped.
 */
export function leverCostTerms(s: LeverSettings, ctx: { params: Draws; treasury10y: number; draws: number; parkingRequired?: ArrayLike<number>; parkingShareDropped?: ArrayLike<number> }): LeverCostTerms | null {
  if (isOfficial(s)) return null;
  const D = ctx.draws;
  const e = approvalProcessEffect({ byRight: s.by_right ?? "by_right", design: s.design_standards ?? "objective", params: ctx.params, treasury10y: ctx.treasury10y, draws: D,
    designCostPremium: s.design_cost_premium });
  const cap = s.parking_per_home ?? null;
  if (cap !== null && (ctx.parkingRequired === undefined || ctx.parkingShareDropped === undefined)) throw new Error("parking_per_home: the parking draws are needed");
  const fee = s.fee_scale ?? 1;
  if (!(fee >= 0)) throw new Error(`fee_scale must be >= 0 (got ${fee})`);
  // F and B: 1 for the layer's 2-4 unit buildings at every setting (storyCostFactor at 3 stories or fewer)
  const sf = storyFactor(STORIES_2_4, s, 0, 0);
  const at = (p: { extraMonths: Float64Array; premiumAdd: Float64Array }, d: number, review: boolean): LeverCostDraw => ({
    extraMonths: p.extraMonths[d]!, premiumAdd: p.premiumAdd[d]!,
    hardFactor: sf * (review && e.designCostPremium !== undefined ? 1 + e.designCostPremium : 1),
    parkingPerUnit: cap === null ? null : parkingSpacesBuilt(ctx.parkingRequired![d]!, ctx.parkingShareDropped![d]!, cap), feeScale: fee });
  const plain = Array.from({ length: D }, (_, d) => at(e.plain, d, false));
  const reviewed = Array.from({ length: D }, (_, d) => at(e.reviewed, d, true));
  return { plain, reviewed, reviewShare: e.reviewShare ? Float64Array.from(e.reviewShare) : new Float64Array(D) };
}

/** Apply one draw's lever terms; null returns the same objects (official settings: bit for bit). */
export function applyLeverCosts(c: RCounty, d: RDraw, t: LeverCostDraw | null): { c: RCounty; d: RDraw } {
  if (t === null) return { c, d };
  const c2 = t.feeScale === 1 ? c : { ...c, feePerUnit: c.feePerUnit * t.feeScale };
  const premium = t.premiumAdd === 0 ? d.premium : { sf_sale: d.premium.sf_sale + t.premiumAdd, u2_4: d.premium.u2_4 + t.premiumAdd, u5_19: d.premium.u5_19 + t.premiumAdd };
  const d2: RDraw = { ...d, approvalMonths: d.approvalMonths + t.extraMonths, premium, hardVsValuation: d.hardVsValuation * t.hardFactor,
    pOwnerOccupant: d.pOwnerOccupant + t.premiumAdd, pPatient: d.pPatient + t.premiumAdd, pNonprofit: d.pNonprofit + t.premiumAdd,
    parkingPerUnit: t.parkingPerUnit === null ? d.parkingPerUnit : t.parkingPerUnit };
  return { c: c2, d: d2 };
}

// ---------------------------------------------------------------------------------------------- the stage

export type Size24 = "2" | "3-4";
export interface StageInputs {
  c: RCounty;
  /** Weight of each lot cell (aligned with CELLS); need not sum to 1. */
  cellWeights: readonly number[];
  mix: Record<Size24, Record<BuilderType, number>>;
  types: readonly BuilderType[];
  minShare: number;
}

/** Switches for the component audit (G-E) and the arms; all false/absent is the rebuilt layer. */
/** C4 off: the existing landowner pays the market price of the lot (no opportunity-cost case); with sigmaL 0 set by the caller. */
export interface StageOptions { only?: (o: ROption) => boolean; landownerPaysMarket?: boolean }

/** S for one draw: sum over cells of the cell's weight share x sum over realistic types that clear (best 2-4 option of
 *  the type with a positive margin) of the type's mix share in the best option's size class. */
export function pencilShareDraw(si: StageInputs, d: RDraw, opt: StageOptions = {}): number {
  const wsum = si.cellWeights.reduce((s, x) => s + x, 0);
  if (!(wsum > 0)) return 0;
  let S = 0;
  CELLS.forEach((cell: Cell, ci) => {
    const w = si.cellWeights[ci]! / wsum;
    if (!(w > 0)) return;
    const ctx = { surplus: landSurplus(cell, si.c, d) };
    for (const t of si.types) {
      let best: { m: number; size: Size24 } | null = null;
      const lo = opt.landownerPaysMarket && t === "existing_landowner" ? { landOverride: lotMarketPrice(cell, si.c, d, ctx.surplus) } : {};
      for (const o of TYPE_OPTIONS[t]) {
        if (!IS_2_4(o) || (opt.only && !opt.only(o))) continue;
        const size = BPS_CLASS[o] as Size24;
        if (si.mix[size][t] < si.minShare) continue;
        const r = evaluate(o, cell, t, si.c, d, ctx, lo);
        if (r.m !== null && (best === null || r.m > best.m)) best = { m: r.m, size };
      }
      if (best !== null && best.m > 0) S += w * si.mix[best.size][t];
    }
  });
  return Math.min(1, Math.max(0, S));
}

/** S averaged over draws, with lever terms (null = official). Reviewed lots enter at their share. */
export function pencilShare(si: StageInputs, draws: readonly RDraw[], levers: LeverCostTerms | null = null, opt: StageOptions = {}): { mean: number; perDraw: Float64Array } {
  const per = Float64Array.from(draws, (d, i) => {
    if (levers === null) return pencilShareDraw(si, d, opt);
    const r = levers.reviewShare[i]!;
    const p = applyLeverCosts(si.c, d, levers.plain[i]!);
    const plain = pencilShareDraw({ ...si, c: p.c }, p.d, opt);
    if (!(r > 0)) return plain;
    const q = applyLeverCosts(si.c, d, levers.reviewed[i]!);
    return (1 - r) * plain + r * pencilShareDraw({ ...si, c: q.c }, q.d, opt);
  });
  return { mean: per.reduce((s, x) => s + x, 0) / Math.max(1, per.length), perDraw: per };
}

/** Pencils lots and homes from Fits (plan 2.2 item 5): lots = Fits lots x S, homes = Pencils lots x homes per lot. */
export function pencilsStage(fitsLots: number, S: number, homesPerLot: number): { lots: number; homes: number; label: string } {
  if (!(S >= 0 && S <= 1)) throw new Error(`S must lie in [0, 1] (got ${S})`);
  const lots = fitsLots * S;
  return { lots, homes: lots * homesPerLot, label: "at today's costs and rents" };
}

/** Read a draw of every lever-independent cost parameter from `params` (the shared helper of tools/pencils_check.ts). */
export const drawOf = (params: Draws, id: string, i: number) => get(params, id)[i]!;
