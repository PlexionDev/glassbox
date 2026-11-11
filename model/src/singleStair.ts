/**
 * Single-stair buildings (P1 lever 4; E-086, D-122). Off by default.
 *
 * What:   Homes added when a state lets small apartment buildings above three stories have one stairway, per county and
 *         reported year, for six statute variants (validation/statute_register.json, all "verified"): MT SB 213 (2025,
 *         statewide, 6 stories), NH SB 282 (2025, statewide, 4 floors, conditions left to the state building code review
 *         board), CO HB25-1273 (2025, mandate for municipalities of 100,000+ with an accredited fire service, 5 stories,
 *         Type I, II or IV construction), and the local options TN SB 2834 (2024), TX SB 2835 (2025) and ID H 706 (2026).
 *         The federal ROAD Act (Sec. 102) only directs HUD guidelines and preempts nothing: not encoded.
 *         F4 lever single_stair (D-373, D-379): three Pennsylvania what-if rows, pa_whatif_4, pa_whatif_5 and pa_whatif_6
 *         (statewide, any construction type, story limit 4, 5 or 6), the lever's settings 4, 5 and 6; "off" (official,
 *         today's three stories under the IBC) runs nothing. Pennsylvania has no single-stair bill in the library, so
 *         these rows carry no register id; same mechanism and parameters as the statute rows, no new mechanism.
 * Why:    Mechanism M2 (levers/single_stair.yaml): a second stair and the corridor joining the two cost a share of
 *         construction in a 4-6 story building on a small lot; and M1: small lots too narrow for two remote stairs can
 *         take a taller building.
 * Method: The flow the rule can reach, per county, year and draw:
 *           small  = baseline homes × share in 2+ unit buildings × share of those in small apartment buildings
 *                    (10-29 homes, Census SOC) × coverage (statewide 1; local option adoption share; CO: large-city share
 *                    by density class × share built in Type I, II or IV construction)
 *         Channel A, cost (M2), on the part built at 4-6 stories within the variant's story limit:
 *           cost cut   = stair-and-corridor saving (share of construction) × (1 − land share)   (soft costs scale with
 *                        construction, as in the parking benchmark)
 *           uplift     = P(after) ÷ P(before) − 1, P(after) = pencilAfterCostRatio(share_penciling_now, 1 ÷ (1 − cost
 *                        cut), σ)
 *           A          = small × midrise share × story reach × uplift
 *         Channel B, small lots (M1): extra homes on lots too small for a two-stair building, a judgment share of the
 *         small-building flow at a 6-story limit, scaled by the floors the limit adds above today's three:
 *           B          = small × small-lot gain × (max stories − 3) ÷ 3
 *         homes = (A + B) × ramp(ss_ramp_years) × demand absorption × reform reach.
 * Invariants (tested): outputs ≥ 0; no coverage, or no saving and no small-lot gain ⇒ no homes; a higher story limit
 *         never lowers homes; the cost cut never exceeds the saving share; the uplift is ≥ 0.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { pencilAfterCostRatio, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export type SingleStairStatuteVariant = "mt_sb213" | "nh_sb282" | "co_hb1273" | "tn_sb2834" | "tx_sb2835" | "id_h706";
/** Pennsylvania what-if rows of the F4 lever (D-373, D-379): no statute, a statewide story limit of 4, 5 or 6. */
export type SingleStairPaVariant = "pa_whatif_4" | "pa_whatif_5" | "pa_whatif_6";
export type SingleStairVariant = SingleStairStatuteVariant | SingleStairPaVariant;
/** Who a variant reaches: every county (a state building code rule), towns that opt in, or CO's large cities. */
export type SingleStairCoverage = "statewide" | "local_option" | "co_large_cities";

export interface SingleStairTerms {
  label: string;
  register: string[];
  /** Most stories (floors above grade plane) a single-stair building may have under the statute. */
  maxStories: 4 | 5 | 6;
  coverage: SingleStairCoverage;
  /** True: only Type I, II or IV construction qualifies (CO), so only that share of projects can use it. */
  noncombustibleOnly: boolean;
}

/** Stories a single stair is already allowed to serve under the IBC (R-2, ≤ 4 units per story, sprinklered). */
export const IBC_SINGLE_EXIT_STORIES = 3;

export const SINGLE_STAIR_VARIANTS: Record<SingleStairVariant, SingleStairTerms> = {
  mt_sb213: {
    label: "Montana SB 213 (2025, MCA 50-60-203(10)): the state building code shall permit R-2 buildings of up to 6 stories above grade plane with one stairway, no more than 4 units per floor, sprinklered; statewide",
    register: ["MT-SB213-2025"], maxStories: 6, coverage: "statewide", noncombustibleOnly: false,
  },
  nh_sb282: {
    label: "New Hampshire SB 282 (2025, RSA 155-A:2, XII): residential buildings up to 4 floors above grade plane may have one stairway, under conditions set by the state building code review board; statewide",
    register: ["NH-SB282-2025"], maxStories: 4, coverage: "statewide", noncombustibleOnly: false,
  },
  co_hb1273: {
    label: "Colorado HB25-1273 (2025, C.R.S. 31-15-605): municipalities of 100,000+ served by an accredited fire department must allow one exit for up to 5 stories (occupiable roof included), 4 units per story, 4,000 sq ft floors (6,000 with a wider stair), Type I, II or IV construction, by 2027-12-01",
    register: ["CO-HB25-1273-2025"], maxStories: 5, coverage: "co_large_cities", noncombustibleOnly: true,
  },
  tn_sb2834: {
    label: "Tennessee SB 2834 (2024, Pub. Ch. 820, TCA 68-120-101(a)(11)): R-2 single-exit buildings, 4 units per floor, 20 ft to the stair, 125 ft travel; LOCAL OPTION (in force where a local government adopts it); read as 5 stories (the lead-in says 'less than six', item (i) 'not more than six': the narrower reading)",
    register: ["TN-SB2834-2024"], maxStories: 5, coverage: "local_option", noncombustibleOnly: false,
  },
  tx_sb2835: {
    label: "Texas SB 2835 (2025, Loc. Gov't Code 214.301): a municipality MAY authorize single-stair apartment buildings of up to 6 stories, 4 units per floor, sprinklered stair, 125 ft travel; LOCAL OPTION (municipalities, not counties)",
    register: ["TX-SB2835-2025"], maxStories: 6, coverage: "local_option", noncombustibleOnly: false,
  },
  id_h706: {
    label: "Idaho H 706 (2026, Idaho Code 39-4109C): local governments MAY allow R-2 single-stair buildings of up to 6 stories (5 with an occupiable roof), 4 units and 6,000 sq ft per floor, NFPA 13 sprinklers; LOCAL OPTION",
    register: ["ID-H0706-2026"], maxStories: 6, coverage: "local_option", noncombustibleOnly: false,
  },
  pa_whatif_4: {
    label: "Pennsylvania what-if, single stair up to 4 stories (F4 lever, D-379): Pennsylvania has no single-stair bill in the library; small apartment buildings of up to 4 stories above grade plane with one stairway, statewide, any construction type",
    register: [], maxStories: 4, coverage: "statewide", noncombustibleOnly: false,
  },
  pa_whatif_5: {
    label: "Pennsylvania what-if, single stair up to 5 stories (F4 lever, D-379): Pennsylvania has no single-stair bill in the library; small apartment buildings of up to 5 stories above grade plane with one stairway, statewide, any construction type",
    register: [], maxStories: 5, coverage: "statewide", noncombustibleOnly: false,
  },
  pa_whatif_6: {
    label: "Pennsylvania what-if, single stair up to 6 stories (F4 lever, D-379): Pennsylvania has no single-stair bill in the library; small apartment buildings of up to 6 stories above grade plane with one stairway, statewide, any construction type",
    register: [], maxStories: 6, coverage: "statewide", noncombustibleOnly: false,
  },
};

/** The six enacted-statute rows (E-086, D-122), in their published order; published runs list only these as other variants. */
export const SINGLE_STAIR_STATUTE_VARIANTS: readonly SingleStairStatuteVariant[] = ["mt_sb213", "nh_sb282", "co_hb1273", "tn_sb2834", "tx_sb2835", "id_h706"];

/** F4 lever single_stair settings (levers/f4/levers_f4.yaml): "off" is official (three stories, no run); 4, 5, 6 pick a row. */
export type SingleStairLeverSetting = "off" | 4 | 5 | 6;
export const SINGLE_STAIR_LEVER_SETTINGS: readonly SingleStairLeverSetting[] = ["off", 4, 5, 6];
export const SINGLE_STAIR_LEVER_OFFICIAL: SingleStairLeverSetting = "off";

/** The Pennsylvania row a lever setting runs, or null for "off" (current law: no single-stair increment). */
export function singleStairLeverVariant(setting: SingleStairLeverSetting): SingleStairPaVariant | null {
  switch (setting) {
    case "off": return null;
    case 4: return "pa_whatif_4";
    case 5: return "pa_whatif_5";
    case 6: return "pa_whatif_6";
    default: throw new Error(`single-stair lever setting '${String(setting)}': off, 4, 5 or 6`);
  }
}

/** On-screen disclosure for the lever (levers/f4/levers_f4.yaml single_stair.disclosure.limit; bias unknown). */
export const SINGLE_STAIR_LEVER_DISCLOSURE =
  "Pennsylvania has no single-stair bill in the library; the setting is a what-if. The headline is the cost channel only (D-126); the small-lot channel is shown apart as a possible additional effect with limited evidence.";

/** Share of the 4-6 story single-stair flow a story limit reaches: 4 → s4, 5 → s4 + s5, 6 → 1 (s4 + s5 ≤ 1). */
export function storyReach(maxStories: number, s4: number, s5: number): number {
  const a = Math.max(0, s4), b = Math.max(0, s5);
  if (maxStories <= IBC_SINGLE_EXIT_STORIES) return 0;
  if (maxStories < 5) return Math.min(1, a);
  if (maxStories < 6) return Math.min(1, a + b);
  return 1;
}

/** Floors a story limit adds above today's three, relative to a 6-story limit (channel B). */
export function addedFloorsFactor(maxStories: number): number {
  return Math.min(1, Math.max(0, (maxStories - IBC_SINGLE_EXIT_STORIES) / (6 - IBC_SINGLE_EXIT_STORIES)));
}

/** Share of a county's small-apartment flow a variant reaches, per draw. */
export function singleStairCoverage(terms: SingleStairTerms, c: CountyContext, params: Draws, d: number): number {
  const g = (id: string) => get(params, id)[d]!;
  let cov: number;
  switch (terms.coverage) {
    case "statewide": cov = 1; break;
    case "local_option": cov = g("ss_local_option_adoption_share"); break;
    case "co_large_cities": {
      if (!c.densityClass) throw new Error(`single stair: no density class for ${c.name}`);
      cov = g(`ss_co_scope_share_${c.densityClass}`);
      break;
    }
  }
  if (terms.noncombustibleOnly) cov *= g("ss_noncombustible_share");
  return Math.min(1, Math.max(0, cov));
}

export interface SingleStairEffect {
  /** Cut in total development cost (share), and the pencil uplift (P after ÷ P before − 1), per draw. */
  costCut: Float64Array; uplift: Float64Array;
}

/** The cost channel per draw (M2): the saving as a share of total development cost, and the uplift it gives. */
export function singleStairEffect(params: Draws, D: number): SingleStairEffect {
  const saving = get(params, "ss_cost_saving_share"), land = get(params, "land_share_of_cost");
  const p0 = get(params, "share_penciling_now"), sigma = get(params, "yield_dispersion");
  const e: SingleStairEffect = { costCut: new Float64Array(D), uplift: new Float64Array(D) };
  for (let d = 0; d < D; d++) {
    const cut = Math.min(Math.max(0, saving[d]!), 1) * Math.min(1, Math.max(0, 1 - land[d]!));
    e.costCut[d] = cut;
    const after = cut < 1 ? pencilAfterCostRatio(p0[d]!, 1 / (1 - cut), sigma[d]!) : 1;
    e.uplift[d] = p0[d]! > 0 ? Math.max(0, after / p0[d]! - 1) : 0;
  }
  return e;
}

/** Homes added by a single-stair statute (both channels), per county and reported year. */
export function runSingleStair(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order (all structure types; 2+ unit = × shareMultiUnit). */
  baselineCountyYear: Float64Array[][];
  variant: SingleStairVariant;
  /** Override of the variant's terms (tests and the CLI's story-limit check); default SINGLE_STAIR_VARIANTS[variant]. */
  terms?: SingleStairTerms;
  years: number[];
  draws: number;
  /** Production draws plus the lever's own parameters (assumptions/levers/single_stair.yaml). */
  params: Draws;
}): ScenarioResult & {
  effect: SingleStairEffect; coverage: Range[];
  costChannel: ScenarioResult; smallLotChannel: ScenarioResult;
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? SINGLE_STAIR_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown single-stair variant '${args.variant}'`);
  if (args.baselineCountyYear.length !== counties.length) throw new Error("baselineCountyYear: one entry per county");
  const eff = singleStairEffect(params, D);
  const small = get(params, "ss_small_building_share"), mid = get(params, "ss_midrise_share");
  const s4 = get(params, "ss_share_4_stories"), s5 = get(params, "ss_share_5_stories");
  const lotGain = get(params, "ss_small_lot_gain"), rampY = get(params, "ss_ramp_years");
  const floors = addedFloorsFactor(terms.maxStories);
  const cover = counties.map(() => new Float64Array(D));
  const chA = counties.map(() => years.map(() => new Float64Array(D)));
  const chB = counties.map(() => years.map(() => new Float64Array(D)));
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      const cov = singleStairCoverage(terms, c, params, d);
      cover[i]![d] = cov;
      const reach = storyReach(terms.maxStories, s4[d]!, s5[d]!);
      const share = c.shareMultiUnit * Math.min(1, Math.max(0, small[d]!)) * cov;
      const aPer = share * Math.min(1, Math.max(0, mid[d]!)) * reach * eff.uplift[d]!;
      const bPer = share * Math.max(0, lotGain[d]!) * floors;
      for (let h = 0; h < years.length; h++) {
        const scale = args.baselineCountyYear[i]![h]![d]! * ramp(h + 1, rampY[d]!) * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
        chA[i]![h]![d] = aPer * scale;
        chB[i]![h]![d] = bPer * scale;
        yd[h]![d] = chA[i]![h]![d]! + chB[i]![h]![d]!;
      }
    }
    return yd;
  });
  const notes = [`${terms.label}; register ${terms.register.length ? terms.register.join(", ") : "none (what-if, no statute)"}`];
  return {
    ...summarize(`single_stair_${args.variant}`, years, counties, countyYear, D, notes),
    effect: eff, coverage: cover.map(range),
    costChannel: summarize(`single_stair_${args.variant}_cost`, years, counties, chA, D),
    smallLotChannel: summarize(`single_stair_${args.variant}_small_lots`, years, counties, chB, D),
  };
}
