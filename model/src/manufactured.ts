/**
 * Manufactured and modular housing (P1 lever 5; E-087, D-123). Off by default.
 *
 * What:   Homes added per county and reported year by four statute variants (validation/statute_register.json,
 *         corrections applied; narrower reading where the text is unclear):
 *           road301   federal law (Pub. L. 119-101 Sec. 301): the HUD-code definition reads "with or without a permanent
 *                     chassis"; homes without one wait for HUD standards under the new 42 U.S.C. 5403(a)(7);
 *           va_hb655  Virginia's zoning parity (Va. Code 15.2-2290(B) as amended 2026): manufactured homes converted to
 *                     real property, on individual lots, treated no more restrictively than site-built single-family
 *                     homes in the same district; historic districts carved out; design standards only if they apply
 *                     to every residential structure;
 *           id_h800   Idaho Code 67-6509A as amended by H 800: single-dwelling-unit homes on lots where single-family
 *                     homes are allowed (this siting rule predates H 800; H 800's lower minimum sizes, multidwelling
 *                     homes in multifamily zones and clear-and-objective standards are not modeled); historic districts
 *                     carved out; local placement standards (foundation, roof pitch up to 3:12, siding, garage parity)
 *                     still allowed;
 *           ut_sb168  Utah's statewide modular code (SB 168, 2024): ICC/MBI 1200 and 1205 in the state code, a state
 *                     framework for modular manufacturers, decals and third-party inspection; zoning still applies.
 *         Run outside VA, ID and UT, the parity and modular variants are what-ifs; road301 is federal law everywhere.
 * Why:    Mechanisms M1 (where homes are allowed) and M2 (cost), on existing inputs (levers/manufactured_housing.yaml,
 *         levers/modular_building_code.yaml):
 *         Parity (va_hb655, id_h800). The county's cost floor F and structure price S come from the value-gap lens
 *           (valueGap.ts; same draws). A manufactured home of the same floor area costs S × k, with k = the Census
 *           manufactured / site-built price per square foot (land excluded) + site work the survey price leaves out
 *           (+ Idaho's placement standards); the lot, fees and carry are unchanged. Its value is the site-built value
 *           × (1 − discount). Pencil ratio R = (1 − discount) × F ÷ (F − S (1 − k)). M2: the share of new 1-unit homes
 *           that pencil shifts by R (σ), as the fee benchmark does for a cost cut; uplift = P(R) ÷ P − 1 (0 if R ≤ 1).
 *           M1: only on single-family lots that bar manufactured homes today (barred share by density class), outside
 *           historic districts, × the share of the newly penciling homes buyers, lenders and appraisers take up as
 *           manufactured homes (by density class). Homes = baseline 1-unit permits × that reach × uplift × ramp ×
 *           absorption × reach.
 *         Chassis (road301). The saving per home is judgment (no public measure found); cost ratio = H ÷ (H − saving),
 *           H the survey's average manufactured-home price; uplift as above on the state's manufactured-home
 *           placements per year (E-090: the placements line's draws, i.e. 2021-2025 mean shipments × the region's
 *           placements ÷ shipments × the state-split error, held flat; shipments if no draws are given) split by each
 *           county's share of the state's mobile homes, × the
 *           share of shipments that take the chassis-free option (adoption, judgment) × a buyer-response factor
 *           (judgment: the builders' pencil response stands in for buyers'; E-089); nothing before HUD's standards
 *           (delay), then ramped; × absorption.
 *         Modular (ut_sb168). A cost saving share on the structure, S ÷ F of the floor; uplift on baseline 1-unit
 *           permits × the modular share of new single-family homes (Census CHARS, by region), ramped, × absorption ×
 *           reach.
 *         The response is NOT conditioned on the value gap (that "wedge-conditional response" is deferred): the gap
 *         enters only through each county's S ÷ F, and the gap with a manufactured home is reported as a lens.
 * Method: Manufactured homes (parity and chassis channels) are NOT in building-permit counts (Census BPS excludes
 *         them; they are counted as shipments and placements by the Manufactured Housing Survey); modular homes are.
 *         Results are added homes of each kind, not BPS permits, and are labelled so.
 * Invariants (tested): outputs ≥ 0; no barred lots, no take-up, no saving or no chassis adoption ⇒ no homes; a larger
 *         value discount never raises homes; Idaho's placement standards never raise homes above Virginia's terms;
 *         R ≤ F ÷ F_m; chassis adoption and the buyer factor below 1 never raise homes.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { pencilAfterCostRatio, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { range, type Range } from "./stats.ts";

export type ManufacturedVariant = "road301" | "va_hb655" | "id_h800" | "ut_sb168";
export type ManufacturedChannel = "chassis" | "parity" | "modular";

export interface ManufacturedTerms {
  label: string;
  register: string[];
  channel: ManufacturedChannel;
  /** True: federal law in force in every state (not a what-if). */
  federalLaw: boolean;
  /** Parity only: the variant allows local placement standards that apply to manufactured homes alone (Idaho). */
  designStandards: boolean;
  /** What the homes are, for the reader: manufactured homes are outside building-permit counts; modular homes are in them. */
  measure: "manufactured homes (shipments / placements; not in Census building-permit counts)" | "modular homes (in Census building-permit counts)";
}

const MH = "manufactured homes (shipments / placements; not in Census building-permit counts)" as const;

export const MANUFACTURED_VARIANTS: Record<ManufacturedVariant, ManufacturedTerms> = {
  road301: {
    label: "21st Century ROAD to Housing Act (Pub. L. 119-101, law 2026-07-11) Sec. 301: HUD-code homes 'with or without a permanent chassis'; chassis-free homes wait for HUD standards (42 U.S.C. 5403(a)(7))",
    register: ["US-PL119-101-2026"], channel: "chassis", federalLaw: true, designStandards: false, measure: MH,
  },
  va_hb655: {
    label: "Virginia HB 655 / SB 346 (2026, Va. Code 15.2-2290(B)): manufactured homes converted to real property, on individual lots, no more restricted than site-built single-family homes in the same district; historic districts carved out; design standards only if uniform for all homes",
    register: ["VA-HB655-2026"], channel: "parity", federalLaw: false, designStandards: false, measure: MH,
  },
  id_h800: {
    label: "Idaho Code 67-6509A as amended by H 800 (2026): single-dwelling manufactured homes on lots where single-family homes are allowed (a rule that predates H 800; H 800's lower minimum sizes and clear-and-objective standards are not modeled); historic districts carved out; local placement standards (foundation, roof pitch up to 3:12, siding, garage parity) allowed",
    register: ["ID-H800-2026"], channel: "parity", federalLaw: false, designStandards: true, measure: MH,
  },
  ut_sb168: {
    label: "Utah SB 168 (2024): statewide modular building code (ICC/MBI 1200 and 1205), a state framework for modular manufacturers, decals and third-party inspection; zoning still applies",
    register: ["UT-SB168-2024"], channel: "modular", federalLaw: false, designStandards: false, measure: "modular homes (in Census building-permit counts)",
  },
};

/** The chassis delay counts years after the start of this calendar year (the first reported year of production runs). */
export const CHASSIS_CLOCK_START = 2027;

/** Census regions: the Northeast's modular share of new single-family homes differs from the rest of the country. */
export const NORTHEAST_FIPS = new Set(["09", "23", "25", "33", "34", "36", "42", "44", "50"]);

/** Per county and draw, from the value-gap lens: cost floor F, structure price S and value ceiling V (USD per home). */
export interface ManufacturedCountyCost { costFloor: Float64Array; structure: Float64Array; valueCeiling: Float64Array }

/** ramp() that is 0 before the start (t ≤ 0) and full after rampYears. */
export const delayedRamp = (t: number, rampYears: number) => (t <= 0 ? 0 : rampYears <= 0 ? 1 : Math.min(1, t / rampYears));

/** Pencil uplift for a value-over-cost ratio R: P(R) ÷ P − 1, never negative. */
export function pencilUplift(p0: number, ratio: number, sigma: number): number {
  if (!(p0 > 0) || !(ratio > 1)) return 0;
  return Math.max(0, pencilAfterCostRatio(p0, ratio, sigma) / p0 - 1);
}

export function runManufactured(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order (all structure types; 1-unit = × (1 − shareMultiUnit)). */
  baselineCountyYear: Float64Array[][];
  /** Value-gap lens per county (same order and draws). */
  cost: ManufacturedCountyCost[];
  variant: ManufacturedVariant;
  /** Override of the variant's terms (tests); default MANUFACTURED_VARIANTS[variant]. */
  terms?: ManufacturedTerms;
  stateFips: string;
  /** Mean annual manufactured-home shipments to the state (validation/manufactured_shipments.json); chassis channel
   *  base when chassisBasePerYear is not given. */
  stateShipmentsPerYear: number;
  /** E-090: per draw, the state's manufactured-home placements per year (the placements line's draws); the chassis
   *  channel's base when given. */
  chassisBasePerYear?: ArrayLike<number>;
  /** Each county's share of the state's mobile homes (ACS B25024), same order; chassis channel. */
  mobileHomeShare: number[];
  years: number[];
  draws: number;
  /** Production draws plus the lever's own parameters (assumptions/levers/manufactured_housing.yaml). */
  params: Draws;
}): ScenarioResult & {
  terms: ManufacturedTerms;
  /** Per county: pencil ratio R (parity), the chassis or modular cost ratio, and the uplift. */
  ratio: Range[]; uplift: Range[]; upliftDraws: Float64Array[];
  /** Parity lens: the value gap with a manufactured home (F_m − V × (1 − discount)), per county and draw. */
  gapWithManufactured: Float64Array[]; costFloorManufactured: Float64Array[];
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? MANUFACTURED_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown manufactured-housing variant '${args.variant}'`);
  if (args.baselineCountyYear.length !== counties.length || args.cost.length !== counties.length) throw new Error("manufactured: one baseline and one cost entry per county");
  if (terms.channel === "chassis" && args.mobileHomeShare.length !== counties.length) throw new Error("manufactured: one mobile-home share per county");
  if (args.chassisBasePerYear && args.chassisBasePerYear.length !== D) throw new Error("manufactured: one chassis base per draw");
  const g = (id: string) => get(params, id);
  const p0 = g("share_penciling_now"), sigma = g("yield_dispersion"), rampY = g("mh_ramp_years");
  const cls = (c: CountyContext) => {
    if (!c.densityClass) throw new Error(`manufactured: no density class for ${c.name}`);
    return c.densityClass;
  };
  const ratio = counties.map(() => new Float64Array(D));
  const uplift = counties.map(() => new Float64Array(D));
  const gapMh = counties.map(() => new Float64Array(D));
  const floorMh = counties.map(() => new Float64Array(D));
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    const k = args.cost[i]!;
    for (let d = 0; d < D; d++) {
      const F = k.costFloor[d]!, S = k.structure[d]!, V = k.valueCeiling[d]!;
      let reach = 0, start = 0, base = 0;
      if (terms.channel === "parity") {
        const kk = g("mh_cost_ratio_per_sqft")[d]! + g("mh_site_cost_share")[d]! + (terms.designStandards ? g("mh_design_standard_share")[d]! : 0);
        const disc = g("mh_value_discount")[d]!;
        const Fm = F - S * (1 - kk);
        floorMh[i]![d] = Fm;
        gapMh[i]![d] = Fm - V * (1 - disc);
        ratio[i]![d] = F > 0 && Fm > 0 ? ((1 - disc) * F) / Fm : 0;
        reach = g(`mh_barred_share_${cls(c)}`)[d]! * (1 - g("mh_historic_share")[d]!) * g(`mh_take_share_${cls(c)}`)[d]! * (c.reformReach?.units ?? 1); // a permit base, as the fee and clock levers
        base = 1 - c.shareMultiUnit; // × baseline permits
      } else if (terms.channel === "chassis") {
        const H = g("mh_home_price_usd")[d]!, s = Math.max(0, g("mh_chassis_saving_usd")[d]!);
        ratio[i]![d] = H > s && s > 0 ? H / (H - s) : 1;
        // E-089: only shipments that take the chassis-free option get the saving (adoption), and buyers' response is
        // the builders' pencil response × a factor (both judgment, in [0, 1]).
        const adopt = Math.min(1, Math.max(0, g("mh_chassis_adoption_share")[d]!)), buyer = Math.min(1, Math.max(0, g("mh_buyer_response_factor")[d]!));
        reach = Math.min(1, Math.max(0, args.mobileHomeShare[i]!)) * adopt * buyer;
        start = g("mh_chassis_delay_years")[d]!;
      } else {
        const save = Math.max(0, g("mod_code_saving_share")[d]!) * (F > 0 ? S / F : 0);
        ratio[i]![d] = save < 1 ? 1 / (1 - save) : 1;
        reach = g(NORTHEAST_FIPS.has(args.stateFips) ? "mod_share_1unit_northeast" : "mod_share_1unit_other")[d]! * (c.reformReach?.units ?? 1);
        base = 1 - c.shareMultiUnit;
      }
      uplift[i]![d] = pencilUplift(p0[d]!, ratio[i]![d]!, sigma[d]!);
      const absorb = c.absorptionDraws?.[d] ?? 1;
      for (let h = 0; h < years.length; h++) {
        const level = terms.channel === "chassis" ? (args.chassisBasePerYear ? Math.max(0, args.chassisBasePerYear[d]!) : args.stateShipmentsPerYear) : args.baselineCountyYear[i]![h]![d]! * base;
        yd[h]![d] = Math.max(0, level * reach * uplift[i]![d]! * delayedRamp(years[h]! - CHASSIS_CLOCK_START + 1 - start, rampY[d]!) * absorb);
      }
    }
    return yd;
  });
  const notes = [`${terms.label}; register ${terms.register.join(", ")}; ${terms.measure}`];
  return {
    ...summarize(`manufactured_${args.variant}`, years, counties, countyYear, D, notes),
    terms, ratio: ratio.map(range), uplift: uplift.map(range), upliftDraws: uplift, gapWithManufactured: gapMh, costFloorManufactured: floorMh,
  };
}
