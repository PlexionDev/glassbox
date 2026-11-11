/**
 * Permit shot clocks, deemed approval and third-party review (P1 lever 3; E-080, D-116). Off by default.
 *
 * What:   Homes added when a state puts a deadline on a permit decision, per county and reported year, for five
 *         statute variants (validation/statute_register.json, corrections applied): deemed approval (WY HB 2), third-
 *         party review (AZ SB 1353, KS SB 418 New Sec. 2), a fee refund and mandamus (GA SB 447), and Pennsylvania's
 *         SB 1346 14-day ADU clause, a PENDING BILL run as a proposal.
 * Why:    Mechanism M4 (levers/permit_shot_clocks.yaml, levers/third_party_review.yaml): a shorter and more certain
 *         permit stage lowers the interest carried on land and predevelopment spending while a project waits, and the
 *         part of the small builder's risk premium that comes from not knowing when the permit will come.
 *         Kansas (E-084, D-121): New Sec. 1(c)(2)'s 30-day deemed approval for by-right applications, with New Sec. 2's
 *         opt-in third-party review behind it for the homes the deemed approval does not reach.
 * Method: Permit durations are log-normal with mean M (months, today) and log spread s. A clock at C months can only
 *         shorten the tail beyond it: expected excess E[(T − C)+] = M Φ(d1) − C Φ(d2), d1 = (ln(M/C) + s²/2) / s,
 *         d2 = d1 − s. Each remedy removes a share of that excess (time cut) and a share of the timing risk (certainty):
 *           months saved   = time cut × excess
 *           carry(x)       = (land share + predevelopment share × (1 − land share)) × (10-yr Treasury + spread) × x / 12
 *           cost ratio     = (1 + carry(M)) ÷ (1 + carry(M − saved))                     (before ÷ after, ≥ 1)
 *           premium cut    = risk premium × permit-risk share × certainty × excess ÷ M     (≤ the permit-risk part)
 *           return ratio   = (Treasury + premium) ÷ (Treasury + premium − premium cut)  (≥ 1)
 *         New 1-unit homes (WY, AZ, KS, GA): uplift = P(after) ÷ P(before) − 1, with P(after) = pencilAfterCostRatio
 *         (share_penciling_now, cost ratio × return ratio, σ), as the fee benchmark does for a cost cut; homes = baseline
 *         × 1-unit share × coverage × uplift × ramp(fee_response_ramp_years) × absorption × reach.
 *         A variant with further clauses (KS, E-084, D-375: `fallbacks`, an ordered list) splits each county's homes per
 *         draw: the variant's own clause reaches a share c1 with uplift u1; of the rest, the first fallback reaches c2
 *         with uplift u2; of what is still left, the next reaches c3 with u3 (reach taken as independent; a home two
 *         clauses reach takes the earlier one only): homes = baseline × 1-unit share × (c1 u1 + (1 − c1) c2 u2
 *         + (1 − c1)(1 − c2) c3 u3 + ...) × ramp × absorption × reach. Kansas's law line (ks_sb418_hb2088, D-375 review)
 *         combines "larger_uplift" instead: each clause reaches its own share independently, and a home several clauses
 *         reach is credited the largest of their uplifts (clauses sorted by uplift u(1) ≥ u(2) ≥ ...: homes = baseline ×
 *         1-unit share × Σ_k c(k) u(k) Π_{j<k} (1 − c(j)) × ramp × absorption × reach), so the line is at least each clause
 *         alone; the prior-law clause's alone total is reported beside it.
 *         ADUs (SB 1346): the ADU benchmark's own pro forma, county rows only (California's calibration rows keep their
 *         conditions), with costs × (1 + carry(M − saved)) ÷ (1 + carry(M)) on predevelopment only (owner's lot, no
 *         land bought) and the premium cut; the increment is the ADU run with the clock minus the ADU run without, over
 *         every ADU the clause covers on the reached lots (E-083: current-law ADUs included; E-080 counted only the
 *         ADUs the bill newly allows).
 *         F4 by_right and design_standards (D-385; docs/F4-LEVER-DESIGN.md 4.12 and 4.13; assumptions/levers/
 *         approval_process.yaml): the same terms run in reverse, see approvalProcessEffect below.
 * Invariants (tested): outputs ≥ 0; with a fallback, no reach by the own clause gives the fallback clause alone; no coverage or a zero time cut and certainty ⇒ no homes; a later clock never
 *         raises homes; months saved ≤ excess ≤ M; premium cut ≤ premium × permit-risk share.
 */

import type { Draws } from "./params.ts";
import { drawParameters, get, streamSeed } from "./params.ts";
import { makeRng, type Rng } from "./rng.ts";
import { validateAssumptions, type AssumptionFile } from "./assumptions.ts";
import type { AdoptionInputs } from "./scenario.ts";
import { normalCdf } from "./normal.ts";
import { pencilAfterCostRatio, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { approvalCarry } from "./commercialLand.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export type ApprovalClockVariant = "wy_hb2" | "az_sb1353" | "ks_sb418" | "ks_hb2088" | "ks_sb418_hb2088" | "ga_sb447" | "pa_sb1346";
export type ClockRemedy = "deemed_approval" | "third_party_review" | "fee_refund";
/** Who a variant reaches among new 1-unit homes (or the ADU benchmark). */
export type ClockCoverage = "under_3000_sqft" | "az_cities" | "ks_opt_in" | "ks_by_right" | "ks_single_family_permits" | "ga_site_permits" | "adu";

export interface ApprovalClockTerms {
  label: string;
  register: string[];
  /** True for a pending bill: a proposal, not law. */
  proposal: boolean;
  remedy: ClockRemedy;
  /** The stage the clock covers: the building permit, the land-disturbance (site) permit, or the ADU permit. */
  stage: "building_permit" | "site_permit" | "adu_permit";
  /** Statutory days to a decision (calendar days; working or business days converted at 7/5). */
  clockDays: number;
  /** True: a third party's review time (ac_third_party_review_months) is added to the clock. */
  addThirdPartyMonths: boolean;
  coverage: ClockCoverage;
  /**
   * ADU variant only (E-083, D-119): which ADUs the increment counts. "covered" = every ADU permit the clause covers on
   * the reached lots (the bill's newly allowed ADUs and those a current law already allows); "newly_allowed" = only the
   * increment over current law (E-080). Default "newly_allowed".
   */
  aduScope?: "covered" | "newly_allowed";
  /**
   * Places the clause does not govern in its own state (E-083): a run of that state must carry them as
   * --exclude-places ("<7-digit place>:<5-digit county>"); in any other state the variant is a what-if applied statewide.
   */
  ownStateExclusions?: { stateFips: string; places: string[]; reason: string };
  /** Short name of the clause, for the output's clause split (variants with a fallback). */
  clause?: string;
  /**
   * Further clauses, in order (E-084, D-121; D-375), each applied to the new 1-unit homes that the variant's own clause
   * and every earlier fallback leave: Kansas's New Sec. 2 opt-in third-party review behind New Sec. 1(c)(2)'s deemed
   * approval, and (ks_sb418_hb2088) HB 2088's 60-day deemed approval behind both. New-home clauses only; a fallback has
   * no fallbacks of its own (the list is flat), so each home takes at most one clause and the shares sum to at most 1.
   */
  fallbacks?: ApprovalClockTerms[];
  /**
   * D-375 (review): how the variant's own clause and its fallbacks combine. "ordered" (default): each fallback acts on
   * the homes the earlier clauses leave (E-084). "larger_uplift": every clause reaches its own share of homes
   * independently, and a home that several clauses reach is credited the largest uplift among them, draw by draw
   * (E[max] over independent reach: clauses sorted by uplift, clause k credited c_k × Π(1 − c_j) over the clauses with a
   * larger uplift). No home is counted twice; the total is at least each clause alone.
   */
  combine?: "ordered" | "larger_uplift";
  /** D-375 (review): this clause is the prior law the others are measured against (its alone total is reported). */
  priorLaw?: boolean;
}

/** Days per month (365.25 / 12). */
export const DAYS_PER_MONTH = 30.4375;
/** Working or business days to calendar days. */
export const WORKDAYS_TO_DAYS = 7 / 5;

const KS_SB418_SEC2: ApprovalClockTerms = {
  label: "Kansas SB 418 (2026) New Sec. 2: third-party review if a political subdivision that opts in does not act within 30 days (results within 15 days)",
  register: ["KS-SB418-2026"], proposal: false, remedy: "third_party_review", stage: "building_permit",
  clockDays: 30 + 15, addThirdPartyMonths: false, coverage: "ks_opt_in",
  clause: "New Sec. 2 opt-in third-party review (30 + 15 days)",
};
const KS_HB2088: ApprovalClockTerms = {
  label: "Kansas HB 2088 (2025, fast-track permits act): a complete building permit application for a single-family residential improvement deemed approved if no written decision within 60 days (incompleteness noticed within 15 days); statewide; phased permitting by the applicant's written choice not modelled",
  register: ["KS-HB2088-2025"], proposal: false, remedy: "deemed_approval", stage: "building_permit",
  clockDays: 60, addThirdPartyMonths: false, coverage: "ks_single_family_permits",
};

export const APPROVAL_CLOCK_VARIANTS: Record<ApprovalClockVariant, ApprovalClockTerms> = {
  wy_hb2: {
    label: "Wyoming HB 2 (2026, Fast Track Permits Act): residential building permits for 1-2 unit homes and townhouses up to 3,000 sq ft per unit deemed approved 30 days after a complete application (completeness notice within 10 business days)",
    register: ["WY-HB2-2026"], proposal: false, remedy: "deemed_approval", stage: "building_permit",
    clockDays: 30 + 10 * WORKDAYS_TO_DAYS, addThirdPartyMonths: false, coverage: "under_3000_sqft",
  },
  az_sb1353: {
    label: "Arizona SB 1353 (2025, A.R.S. 9-470.01): single-family building permits in cities of 30,000+ go to a third party the city selects after 15 working days (clock starts once subdivision construction documents are approved); no deemed approval",
    register: ["AZ-SB1353-2025"], proposal: false, remedy: "third_party_review", stage: "building_permit",
    clockDays: 15 * WORKDAYS_TO_DAYS, addThirdPartyMonths: true, coverage: "az_cities",
  },
  ks_sb418: {
    label: "Kansas SB 418 (2026): New Sec. 1(c)(2), a complete by-right application deemed approved unless denied within 30 days (60 or 90 with a subdivision plat, not credited: plat stage), statewide, by-right exclusions A-E; behind it New Sec. 2, third-party review if a political subdivision that opts in does not act within 30 days (results within 15 days)",
    register: ["KS-SB418-2026"], proposal: false, remedy: "deemed_approval", stage: "building_permit",
    clockDays: 30, addThirdPartyMonths: false, coverage: "ks_by_right",
    clause: "New Sec. 1(c)(2) deemed approval (by-right applications, 30 days)",
    // E-084 simplification kept for ks_sb418 alone (D-375 limit): New Sec. 2 is run as a 45-day review clock (30 + 15
    // days), not its statutory timing; it substitutes a reviewer and decides nothing itself.
    fallbacks: [KS_SB418_SEC2],
  },
  // D-375: HB 2088 (2025, fast-track permits act), Sec. 3(a)(1)(A) and 3(b): a complete building permit application for a
  // single-family residential improvement (Sec. 2(c)) is deemed approved if no written decision comes within 60 days;
  // statewide. Alone, a what-if of the 2025 law before SB 418; Kansas's law line is ks_sb418_hb2088.
  ks_hb2088: KS_HB2088,
  // D-375 (second review, reading of the two acts): HB 2088 (2025, prior law) gives every single-family building permit a
  // 60-day deemed approval; SB 418 adds a 30-day deemed approval for by-right applications on its share. SB 418 New Sec. 2
  // substitutes a reviewer where a subdivision opts in and decides nothing itself, so it is not a clause of this line.
  // Each clause reaches its own share independently and a home both reach is credited the larger uplift, draw by draw.
  // Which act governs a permit both reach is a question for counsel.
  ks_sb418_hb2088: {
    label: "Kansas HB 2088 (2025) and SB 418 (2026): HB 2088's 60-day deemed approval of every single-family building permit; SB 418 New Sec. 1(c)(2)'s 30-day deemed approval of by-right applications on its share; a home both reach credited the larger uplift; SB 418 New Sec. 2 (a reviewer substitution, not a decision clock) not counted",
    register: ["KS-SB418-2026", "KS-HB2088-2025"], proposal: false, remedy: "deemed_approval", stage: "building_permit",
    clockDays: 30, addThirdPartyMonths: false, coverage: "ks_by_right",
    clause: "SB 418 New Sec. 1(c)(2) deemed approval (by-right applications, 30 days)",
    combine: "larger_uplift",
    fallbacks: [{ ...KS_HB2088, clause: "HB 2088 Sec. 3(b) deemed approval (single-family building permits, 60 days; prior law)", priorLaw: true }],
  },
  ga_sb447: {
    label: "Georgia SB 447 (2026): land-disturbance permits decided within 45 days or the fee is refunded (plus mandamus); no deemed approval; the 2-business-day private-provider inspection rule is not encoded",
    register: ["GA-SB447-2026"], proposal: false, remedy: "fee_refund", stage: "site_permit",
    clockDays: 45, addThirdPartyMonths: false, coverage: "ga_site_permits",
  },
  pa_sb1346: {
    label: "PROPOSAL — Pennsylvania SB 1346 (PN 1747, pending, not law), § 603.2(b): every ADU permit application on a lot with an existing single-family detached home deemed approved 14 days after a complete application (ADUs a current law already allows included); municipalities under the Planning Code",
    register: ["PA-SB1346-2025"], proposal: true, remedy: "deemed_approval", stage: "adu_permit",
    clockDays: 14, addThirdPartyMonths: false, coverage: "adu", aduScope: "covered",
    ownStateExclusions: { stateFips: "42", places: ["4260000:42101", "4261000:42003"], reason: "§ 603.2 amends the Municipalities Planning Code: the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (bills/definitions/sb1346.json, clause jurisdiction; D-204)" },
  },
};

/** Expected months beyond a clock at C for log-normal durations with mean M and log spread s: E[(T − C)+]. */
export function expectedExcess(meanMonths: number, clockMonths: number, logSd: number): number {
  if (!(meanMonths > 0)) return 0;
  if (!(clockMonths > 0)) return meanMonths;
  if (!(logSd > 0)) return Math.max(0, meanMonths - clockMonths);
  const d1 = (Math.log(meanMonths / clockMonths) + (logSd * logSd) / 2) / logSd;
  return Math.min(meanMonths, Math.max(0, meanMonths * normalCdf(d1) - clockMonths * normalCdf(d1 - logSd)));
}

export interface ClockEffect {
  /** Months today (mean), the clock (months), expected months beyond it, months saved. */
  monthsNow: Float64Array; clockMonths: Float64Array; excess: Float64Array; saved: Float64Array;
  /** Cost before ÷ after (≥ 1) for new homes (land and predevelopment carried), and for ADUs (predevelopment only). */
  costRatio: Float64Array; aduCostRatio: Float64Array;
  /** Cut in the required return (decimal) and the required-return ratio before ÷ after (≥ 1). */
  premiumCut: Float64Array; returnRatio: Float64Array;
}

/** The clock's effect per draw (M4), from the variant's terms and the lever's parameters. */
export function clockEffect(terms: ApprovalClockTerms, params: Draws, treasury10y: number, D: number): ClockEffect {
  const g = (id: string) => get(params, id);
  const monthsNow = terms.stage === "site_permit" ? g("ac_site_permit_months_now") : g("ac_permit_months_now");
  const logSd = g("ac_permit_months_log_sd");
  const tp = terms.addThirdPartyMonths ? g("ac_third_party_review_months") : undefined;
  const cut = g({ deemed_approval: "ac_time_cut_deemed", third_party_review: "ac_time_cut_third_party", fee_refund: "ac_time_cut_fee_refund" }[terms.remedy]);
  const cert = g({ deemed_approval: "ac_certainty_deemed", third_party_review: "ac_certainty_third_party", fee_refund: "ac_certainty_fee_refund" }[terms.remedy]);
  const riskShare = g("ac_permit_risk_share");
  const premium = g("risk_premium_small_builder"), cSpread = g("construction_rate_spread");
  const land = g("land_share_of_cost"), predev = g("vg_predevelopment_share_of_direct");
  const e: ClockEffect = {
    monthsNow: new Float64Array(D), clockMonths: new Float64Array(D), excess: new Float64Array(D), saved: new Float64Array(D),
    costRatio: new Float64Array(D), aduCostRatio: new Float64Array(D), premiumCut: new Float64Array(D), returnRatio: new Float64Array(D),
  };
  for (let d = 0; d < D; d++) {
    const M = monthsNow[d]!, C = terms.clockDays / DAYS_PER_MONTH + (tp ? tp[d]! : 0);
    const excess = expectedExcess(M, C, logSd[d]!);
    const saved = Math.min(excess, Math.max(0, cut[d]!) * excess);
    const r = treasury10y + cSpread[d]!;
    const carry = (m: number) => approvalCarry(m, land[d]!, predev[d]!, r);
    const carryAdu = (m: number) => approvalCarry(m, 0, predev[d]!, r);
    const pc = premium[d]! * Math.max(0, riskShare[d]!) * Math.max(0, cert[d]!) * (M > 0 ? excess / M : 0);
    const req = treasury10y + premium[d]!;
    e.monthsNow[d] = M; e.clockMonths[d] = C; e.excess[d] = excess; e.saved[d] = saved;
    e.costRatio[d] = (1 + carry(M)) / (1 + carry(M - saved));
    e.aduCostRatio[d] = (1 + carryAdu(M)) / (1 + carryAdu(M - saved));
    e.premiumCut[d] = pc;
    e.returnRatio[d] = req > pc && pc > 0 ? req / (req - pc) : 1;
  }
  return e;
}

/** Share of a county's new 1-unit homes a variant reaches, per draw. */
export function clockCoverage(terms: ApprovalClockTerms, c: CountyContext, params: Draws, d: number): number {
  const g = (id: string) => get(params, id)[d]!;
  switch (terms.coverage) {
    case "under_3000_sqft": return g("ac_share_under_3000_sqft");
    case "az_cities": {
      if (!c.densityClass) throw new Error(`approval clock: no density class for ${c.name}`);
      return g(`ac_az_scope_share_${c.densityClass}`);
    }
    case "ks_opt_in": return g("ac_ks_opt_in_share");
    // E-084: homes the by-right definition keeps (1 − exclusions A-E) × the share of building-permit-stage review the
    // deemed approval reaches (which approval stage the clock covers is not stated in the act). Both judgment.
    case "ks_by_right": return (1 - g("ac_ks_by_right_excluded_share")) * g("ac_ks_deemed_permit_stage_share");
    // D-375: HB 2088 Sec. 2(c) covers every building permit for a single-family residential improvement, statewide.
    case "ks_single_family_permits": return 1;
    case "ga_site_permits": return g("ac_ga_site_permit_share");
    case "adu": return 1;
  }
}

/**
 * New 1-unit homes added by a clock (WY, AZ, KS, GA variants). The ADU variant runs through runAduBenchmark's
 * `countyApproval` instead (cli/run.ts), from the same clockEffect.
 */
export function runApprovalClock(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order (all structure types; 1-unit = × (1 − shareMultiUnit)). */
  baselineCountyYear: Float64Array[][];
  variant: ApprovalClockVariant;
  /** Override of the variant's terms (tests and the CLI's later-clock check); default APPROVAL_CLOCK_VARIANTS[variant]. */
  terms?: ApprovalClockTerms;
  years: number[];
  draws: number;
  /** Production draws plus the lever's own parameters (assumptions/levers/approval_clocks.yaml). */
  params: Draws;
  treasury10y: number;
}): ScenarioResult & {
  effect: ClockEffect; uplift: Range[]; upliftDraws: Float64Array[]; coverage: Range[];
  /** Variants with fallback clauses (E-084, D-375): each one's effect, uplift, coverage of the homes left to it and
   *  state-total draws, in order, and the own clause's state-total draws. */
  fallbacks?: { effect: ClockEffect; uplift: Range[]; coverage: Range[]; stateTotalDraws: Float64Array }[];
  ownStateTotalDraws?: Float64Array;
  /** combine "larger_uplift" with a priorLaw clause (D-375): that clause alone, state-total draws (its coverage × uplift). */
  priorLawStateTotalDraws?: Float64Array;
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? APPROVAL_CLOCK_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown approval-clock variant '${args.variant}'`);
  if (terms.coverage === "adu") throw new Error("approval clock: the ADU variant runs through the ADU benchmark (countyApproval)");
  if (args.baselineCountyYear.length !== counties.length) throw new Error("baselineCountyYear: one entry per county");
  const fbs = terms.fallbacks ?? [];
  // D-375: an ordered, flat list of new-home clauses (a fallback with fallbacks of its own would be read in no fixed order).
  for (const f of fbs) if (f.coverage === "adu" || f.fallbacks?.length) throw new Error("approval clock: a fallback clause acts on new homes and has no fallbacks of its own");
  const eff = clockEffect(terms, params, args.treasury10y, D);
  const effF = fbs.map((f) => clockEffect(f, params, args.treasury10y, D));
  const p0 = get(params, "share_penciling_now"), sigma = get(params, "yield_dispersion"), rampY = get(params, "fee_response_ramp_years");
  const upliftOf = (e: ClockEffect, d: number) => {
    const after = pencilAfterCostRatio(p0[d]!, e.costRatio[d]! * e.returnRatio[d]!, sigma[d]!);
    return p0[d]! > 0 ? Math.max(0, after / p0[d]! - 1) : 0;
  };
  const uplift = counties.map(() => new Float64Array(D));
  const cover = counties.map(() => new Float64Array(D));
  const upliftF = fbs.map(() => counties.map(() => new Float64Array(D)));
  const coverF = fbs.map(() => counties.map(() => new Float64Array(D)));
  const ownTotal = new Float64Array(D), fbTotal = fbs.map(() => new Float64Array(D));
  const part = new Float64Array(fbs.length);
  const maxMode = terms.combine === "larger_uplift";
  if (maxMode && !fbs.length) throw new Error("approval clock: larger_uplift needs at least two clauses");
  const priorK = fbs.findIndex((f) => f.priorLaw);
  const priorTotal = new Float64Array(D);
  const cs = new Float64Array(fbs.length + 1), us = new Float64Array(fbs.length + 1), credited = new Float64Array(fbs.length + 1);
  const order = Array.from({ length: fbs.length + 1 }, (_, k) => k);
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      uplift[i]![d] = upliftOf(eff, d);
      cover[i]![d] = Math.min(1, Math.max(0, clockCoverage(terms, c, params, d)));
      // E-084, D-375: each fallback reaches its share of the homes the own clause and the earlier fallbacks leave
      // (independent reach): part k = left × c_k × u_k, then left × (1 − c_k) is left for the next.
      let own = cover[i]![d]! * uplift[i]![d]!;
      let left = 1 - cover[i]![d]!, other = 0;
      if (!maxMode) {
        for (let k = 0; k < fbs.length; k++) {
          upliftF[k]![i]![d] = upliftOf(effF[k]!, d);
          coverF[k]![i]![d] = Math.min(1, Math.max(0, clockCoverage(fbs[k]!, c, params, d)));
          part[k] = left * coverF[k]![i]![d]! * upliftF[k]![i]![d]!;
          other = k === 0 ? part[k]! : other + part[k]!;
          left = left * (1 - coverF[k]![i]![d]!);
        }
      } else {
        // D-375 (review): independent reach, each home credited the largest uplift among the clauses reaching it.
        cs[0] = cover[i]![d]!; us[0] = uplift[i]![d]!;
        for (let k = 0; k < fbs.length; k++) {
          upliftF[k]![i]![d] = upliftOf(effF[k]!, d);
          coverF[k]![i]![d] = Math.min(1, Math.max(0, clockCoverage(fbs[k]!, c, params, d)));
          cs[k + 1] = coverF[k]![i]![d]!; us[k + 1] = upliftF[k]![i]![d]!;
        }
        order.sort((a, b) => us[b]! - us[a]! || a - b);
        let none = 1;
        for (const k of order) { credited[k] = none * cs[k]! * us[k]!; none = none * (1 - cs[k]!); }
        own = credited[0]!;
        for (let k = 0; k < fbs.length; k++) { part[k] = credited[k + 1]!; other = k === 0 ? part[k]! : other + part[k]!; }
      }
      for (let h = 0; h < years.length; h++) {
        if (!fbs.length) {
          // Single clause: the E-080 expression, unchanged.
          yd[h]![d] = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * cover[i]![d]! * uplift[i]![d]! * ramp(h + 1, rampY[d]!)
            * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
          continue;
        }
        const common = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * ramp(h + 1, rampY[d]!) * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
        yd[h]![d] = common * (own + other);
        ownTotal[d] = ownTotal[d]! + common * own;
        for (let k = 0; k < fbs.length; k++) fbTotal[k]![d] = fbTotal[k]![d]! + common * part[k]!;
        if (maxMode && priorK >= 0) priorTotal[d] = priorTotal[d]! + common * coverF[priorK]![i]![d]! * upliftF[priorK]![i]![d]!;
      }
    }
    return yd;
  });
  const notes = [`${terms.label}; register ${terms.register.join(", ")}`];
  return {
    ...summarize(`approval_clock_${args.variant}`, years, counties, countyYear, D, notes), effect: eff, uplift: uplift.map(range), upliftDraws: uplift, coverage: cover.map(range),
    ...(fbs.length ? { fallbacks: fbs.map((_, k) => ({ effect: effF[k]!, uplift: upliftF[k]!.map(range), coverage: coverF[k]!.map(range), stateTotalDraws: fbTotal[k]! })), ownStateTotalDraws: ownTotal } : {}),
    ...(maxMode && priorK >= 0 ? { priorLawStateTotalDraws: priorTotal } : {}),
  };
}

/** The clause's own-state exclusions missing from a run's --exclude-places (empty = in scope, or another state). */
export function missingOwnStateExclusions(terms: ApprovalClockTerms, stateFips: string, excluded: readonly string[]): string[] {
  const x = terms.ownStateExclusions;
  if (!x || x.stateFips !== stateFips) return [];
  return x.places.filter((p) => !excluded.includes(p));
}

// ------------------------------------------------------------------------------------------------------------------
// F4 levers by_right and design_standards (D-385; register levers/f4/levers_f4.yaml, D-373 rulings M4 and M11).
//
// What:   A hearing path (special exception or conditional use) instead of approval by right, and case-by-case design
//         review instead of objective standards, for the adoption benchmarks (ADU, missing middle). Both off unless the
//         integrator passes a setting; the official settings ("by right", "objective standards, no premium") return
//         `official: true` and leave every input of the published runs untouched.
// Why:    HB 2186 and SB 1346 (ADUs) and HB 2185 (missing middle) approve by right; HB 2186 6305(7) and HB 2185 602(a)
//         require objective design standards. The levers show what those clauses are worth: the approval-clock terms
//         (M4, E-080, D-116) run in reverse, plus approval odds and deterrence on the yearly take-up.
// Method: The clock's formulas with "before" the slower path and "after" the published one, the time cut and the
//         certainty both 1 (by right removes the extra months entirely, and with them their timing risk). With M =
//         ac_permit_months_now (months by right today) and X extra months:
//           cost ratio   = (1 + carry(M + X)) ÷ (1 + carry(M))                 (≥ 1; ADUs: predevelopment only)
//           premium add  = risk_premium_small_builder × ac_permit_risk_share × X ÷ (M + X)    (≤ the timing part)
//         The premium add is the register's bounded form; a strict reverse of the clock (X ÷ M, capped at the timing
//         part) would be larger, so the risk channel likely runs low (by about M ÷ (M + X); disclosed).
//         Months per lot, with X = f4_relief_extra_months and ts = f4_design_time_share (the share of a hearing's
//         time caused by design review; the register's X includes it): under a hearing, lots in towns without
//         case-by-case design review wait X × (1 − ts) and reviewed lots (the share f4_design_review_share, only
//         with local review) wait X; by right, reviewed lots wait ts × X and the others nothing. Reviewed lots also
//         carry the hard-cost premium f4_design_cost_premium (a user setting). A hearing removes the share
//         f4_relief_deterrence of eligible lots for good (never proposed) and passes approval odds (a user setting)
//         on the yearly rate, so a denied owner may apply again (scenario.ts adoptionIncrement).
//         ADUs: a current law already allows some ADUs; the lever's whole loss is charged to the bill
//         (approvalProcessAduBill), so current-law output stays at its by-right figure.
// Invariants (tested): hearing ≤ by right and local review ≤ objective in every county, year and draw at the yearly
//         take-up rates the benchmarks use; odds 1, months 0, deterrence 0 give the by-right figures exactly; premium
//         0 and time share 0 give the objective figures exactly; non-increasing in the premium; cost ratio ≥ 1 and
//         premium add ≤ premium × permit-risk share.
// ------------------------------------------------------------------------------------------------------------------

export type ByRightSetting = "by_right" | "hearing";
export type DesignStandardsSetting = "objective" | "local_review";
/** Official settings (register; coordinator rulings): approval by right; objective standards with no premium. */
export const BY_RIGHT_OFFICIAL: ByRightSetting = "by_right";
export const DESIGN_STANDARDS_OFFICIAL: DesignStandardsSetting = "objective";
/** On-screen label for every result these levers move away from official (D-373 ruling M11). */
export const APPROVAL_PROCESS_EVIDENCE_LABEL = "assumption-driven: shows direction, not size";
/** User settings, shown with their ranges (register user_settings; assumptions/levers/approval_process.yaml). */
export const RELIEF_APPROVAL_ODDS_SETTING = { id: "f4_relief_approval_odds", central: 0.8, range: [0.5, 0.95] } as const;
export const DESIGN_COST_PREMIUM_SETTING = { id: "f4_design_cost_premium", central: 0.02, range: [0, 0.08] } as const;
/** Lever file (read only when one of the two levers is set away from official). */
export const APPROVAL_PROCESS_PARAMS = "assumptions/levers/approval_process.yaml";

/** Extra approval months on a group of lots and their effect on cost and the required return, per draw. */
export interface ProcessDelay {
  extraMonths: Float64Array;
  /** Total cost after ÷ before (≥ 1): new homes carry land and predevelopment, ADUs predevelopment only. */
  costRatio: Float64Array; aduCostRatio: Float64Array;
  /** Added required return (decimal), at most risk_premium_small_builder × ac_permit_risk_share. */
  premiumAdd: Float64Array;
}

/** The approval-clock terms in reverse for X extra months per draw (time cut 1, certainty 1; see the block above). */
export function processDelay(extraMonths: Float64Array, params: Draws, treasury10y: number, D: number): ProcessDelay {
  const g = (id: string) => get(params, id);
  const monthsNow = g("ac_permit_months_now"), riskShare = g("ac_permit_risk_share");
  const premium = g("risk_premium_small_builder"), cSpread = g("construction_rate_spread");
  const land = g("land_share_of_cost"), predev = g("vg_predevelopment_share_of_direct");
  const out: ProcessDelay = { extraMonths: new Float64Array(D), costRatio: new Float64Array(D), aduCostRatio: new Float64Array(D), premiumAdd: new Float64Array(D) };
  for (let d = 0; d < D; d++) {
    const M = monthsNow[d]!, X = extraMonths[d]!;
    if (!(X >= 0)) throw new Error(`approval process: extra months must be ≥ 0 (got ${X})`);
    const r = treasury10y + cSpread[d]!;
    out.extraMonths[d] = X;
    out.costRatio[d] = (1 + approvalCarry(M + X, land[d]!, predev[d]!, r)) / (1 + approvalCarry(M, land[d]!, predev[d]!, r));
    out.aduCostRatio[d] = (1 + approvalCarry(M + X, 0, predev[d]!, r)) / (1 + approvalCarry(M, 0, predev[d]!, r));
    out.premiumAdd[d] = M + X > 0 ? premium[d]! * Math.max(0, riskShare[d]!) * (X / (M + X)) : 0;
  }
  return out;
}

export interface ApprovalProcessEffect {
  byRight: ByRightSetting;
  design: DesignStandardsSetting;
  /** True at both official settings: the published runs, nothing to apply. */
  official: boolean;
  /** Lots without case-by-case design review (zero months by right, X × (1 − ts) under a hearing). */
  plain: ProcessDelay;
  /** Lots with review: ts × X by right, X under a hearing. Equal to `plain` with objective standards. */
  reviewed: ProcessDelay;
  /** Hearing: share of applications approved (the user setting), on the yearly rate. Undefined by right. */
  approvalOdds?: number;
  /** Hearing: share of eligible lots never proposed (f4_relief_deterrence), per draw. Undefined by right. */
  deterrence?: Float64Array;
  /** Local review: share of lots in towns with case-by-case review, per draw. Undefined with objective standards. */
  reviewShare?: Float64Array;
  /** Local review: hard-cost premium on reviewed lots (the user setting). Undefined with objective standards. */
  designCostPremium?: number;
}

/**
 * The two levers' effect per draw. `params` holds the production draws, assumptions/levers/approval_clocks.yaml (for
 * ac_permit_months_now and ac_permit_risk_share) and assumptions/levers/approval_process.yaml. The user settings are
 * passed as numbers (defaults: the register's centrals); they are read only away from the official settings.
 */
export function approvalProcessEffect(args: {
  byRight: ByRightSetting;
  design: DesignStandardsSetting;
  params: Draws;
  treasury10y: number;
  draws: number;
  /** Share of hearing applications approved, in [0, 1]; the app offers 0.5 to 0.95. Default 0.8. */
  approvalOdds?: number;
  /** Hard-cost premium of case-by-case review, ≥ 0; the app offers 0 to 0.08. Default 0.02. */
  designCostPremium?: number;
}): ApprovalProcessEffect {
  const { byRight, design, params, treasury10y, draws: D } = args;
  if (byRight !== "by_right" && byRight !== "hearing") throw new Error(`by_right: unknown setting '${byRight}'`);
  if (design !== "objective" && design !== "local_review") throw new Error(`design_standards: unknown setting '${design}'`);
  const hearing = byRight === "hearing", review = design === "local_review";
  if (!hearing && !review) {
    // Both official: no parameter is read (the lever files need not be loaded); nothing to apply.
    const none: ProcessDelay = { extraMonths: new Float64Array(D), costRatio: new Float64Array(D).fill(1), aduCostRatio: new Float64Array(D).fill(1), premiumAdd: new Float64Array(D) };
    return { byRight, design, official: true, plain: none, reviewed: none };
  }
  const X = get(params, "f4_relief_extra_months");
  const ts = get(params, "f4_design_time_share");
  for (let d = 0; d < D; d++) if (!(ts[d]! >= 0 && ts[d]! <= 1)) throw new Error(`design_standards: time share must lie in [0, 1] (got ${ts[d]})`);
  // Hearing: X × (1 − ts) without case-by-case review, X with it. By right: 0 without, ts × X with it.
  const plainMonths = hearing ? X.map((x, d) => x * (1 - ts[d]!)) : new Float64Array(D);
  const reviewedMonths = hearing ? Float64Array.from(X) : X.map((x, d) => ts[d]! * x);
  const plain = processDelay(plainMonths, params, treasury10y, D);
  const reviewed = review ? processDelay(reviewedMonths, params, treasury10y, D) : plain;
  const out: ApprovalProcessEffect = { byRight, design, official: false, plain, reviewed };
  if (hearing) {
    const odds = args.approvalOdds ?? RELIEF_APPROVAL_ODDS_SETTING.central;
    if (!(odds >= 0 && odds <= 1)) throw new Error(`by_right: approval odds must lie in [0, 1] (got ${odds})`);
    const det = get(params, "f4_relief_deterrence");
    for (let d = 0; d < D; d++) if (!(det[d]! >= 0 && det[d]! <= 1)) throw new Error(`by_right: deterrence must lie in [0, 1] (got ${det[d]})`);
    out.approvalOdds = odds;
    out.deterrence = Float64Array.from(det);
  }
  if (review) {
    const prem = args.designCostPremium ?? DESIGN_COST_PREMIUM_SETTING.central;
    if (!(prem >= 0)) throw new Error(`design_standards: the premium must be ≥ 0 (got ${prem})`);
    out.reviewShare = Float64Array.from(get(params, "f4_design_review_share"));
    out.designCostPremium = prem;
  }
  return out;
}

/**
 * Adoption inputs for one county and draw under the two levers. `base` is the published run's AdoptionInputs (its
 * pPencil the published one); `pPencil` gives the share that pencils on plain lots and on reviewed lots, computed by
 * the benchmark's own pro forma with the delay's cost ratio (CostTerms.approvalCostFactor or the ADU cost factor), its
 * premium add on the risk premium, and on reviewed lots CostTerms.designCostPremium. At the official settings `base`
 * itself is returned (same object), so nothing changes.
 */
export function approvalProcessAdoption(base: AdoptionInputs, e: ApprovalProcessEffect, d: number, pPencil: { plain: number; reviewed: number }): AdoptionInputs {
  if (e.official) return base;
  return {
    ...base,
    pPencil: e.byRight === "hearing" ? pPencil.plain : base.pPencil,
    ...(e.approvalOdds !== undefined ? { approvalOdds: e.approvalOdds } : {}),
    ...(e.deterrence ? { deterrence: e.deterrence[d]! } : {}),
    ...(e.reviewShare ? { localReview: { lotShare: e.reviewShare[d]!, pPencil: pPencil.reviewed } } : {}),
  };
}

/**
 * ADU bills (D-385 ruling): a current law already allows some ADUs, and the benchmark splits each year's increment into
 * current law (lawShare) and the bill (1 − lawShare). Current-law output stays at its by-right figure and the lever's
 * whole loss is charged to the bill: bill_t = max(0, incByRight_t × (1 − lawShare) − (incByRight_t − incLever_t)),
 * lawAlone_t = incByRight_t × lawShare, covered_t = incByRight_t (E-083 covered draws unchanged). `incLever` is the
 * increment under the lever settings (hearing and/or local review) with the same inputs otherwise.
 */
export function approvalProcessAduBill(incByRight: readonly number[], incLever: readonly number[], lawShare: number): { bill: number[]; lawAlone: number[]; covered: number[] } {
  if (incByRight.length !== incLever.length) throw new Error("approvalProcessAduBill: one value per year in each");
  if (!(lawShare >= 0 && lawShare <= 1)) throw new Error(`approvalProcessAduBill: lawShare must lie in [0, 1] (got ${lawShare})`);
  return {
    bill: incByRight.map((x, t) => Math.max(0, x * (1 - lawShare) - (x - incLever[t]!))),
    lawAlone: incByRight.map((x) => x * lawShare),
    covered: incByRight.slice(),
  };
}

// D-384 distribution rule, local copy. Group H adds the type `two_piece_uniform` to model/src/rng.ts, the validator,
// Sobol and the other samplers; until that merges into f5/build this file carries the identical definition so the
// lever file can be validated and drawn here. The integrator replaces both helpers with rng.ts's `sample` and the
// shared validator (docs/f5-wiring/E.md); draws are identical (same per-parameter stream, same inverse CDF).

/** D-384: half the mass uniform on [min, median], half on [median, max], by one uniform; the draws' median is `median`. */
export function sampleTwoPieceUniform(min: number, median: number, max: number, rng: Rng): number {
  const u = rng();
  return u < 0.5 ? min + (median - min) * (2 * u) : median + (max - median) * (2 * u - 1);
}

type TwoPiece = { type: "two_piece_uniform"; min: number; median: number; max: number };
const isTwoPiece = (dist: unknown): dist is TwoPiece => (dist as { type?: string } | null)?.type === "two_piece_uniform";

/** The shared validator, with two_piece_uniform checked as D-384 states (min ≤ median ≤ max, min < max, value = median). */
export function validateApprovalProcessFile(file: unknown, name = "approval_process.yaml"): string[] {
  const f = file as AssumptionFile | null;
  if (!f || !Array.isArray(f.parameters)) return validateAssumptions(file, name);
  const errors = validateAssumptions({ ...f, parameters: f.parameters.map((p) => (isTwoPiece(p.distribution) ? { ...p, distribution: { type: "fixed" } } : p)) }, name);
  for (const p of f.parameters) {
    const dist = p.distribution as unknown;
    if (!isTwoPiece(dist)) continue;
    const where = `${name}:${p.id}`;
    if (!(dist.min <= dist.median && dist.median <= dist.max && dist.min < dist.max)) errors.push(`${where}: two_piece_uniform needs min ≤ median ≤ max and min < max`);
    if (p.value !== dist.median) errors.push(`${where}: value ${p.value} must equal the two_piece_uniform median ${dist.median}`);
  }
  return errors;
}

/** Draws of the lever file's parameters: each on its own stream (as drawParameters), two_piece_uniform by the helper. */
export function drawApprovalProcessParameters(file: AssumptionFile, draws: number, seed: number): Draws {
  const out: Draws = new Map();
  for (const p of file.parameters) {
    const dist = p.distribution as unknown;
    if (!isTwoPiece(dist)) {
      out.set(p.id, drawParameters([file], [p.id], draws, seed).get(p.id)!);
      continue;
    }
    const rng = makeRng(streamSeed(seed, p.id));
    out.set(p.id, Float64Array.from({ length: draws }, () => sampleTwoPieceUniform(dist.min, dist.median, dist.max, rng)));
  }
  return out;
}
