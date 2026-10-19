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
 *         A variant with a second clause (KS, E-084: `fallback`) splits each county's homes per draw: the variant's own
 *         clause reaches a share c1 with uplift u1; of the rest, the fallback clause reaches c2 with uplift u2 (reach
 *         taken as independent; a home both reach takes the variant's own clause only): homes = baseline × 1-unit share
 *         × (c1 u1 + (1 − c1) c2 u2) × ramp × absorption × reach.
 *         ADUs (SB 1346): the ADU benchmark's own pro forma, county rows only (California's calibration rows keep their
 *         conditions), with costs × (1 + carry(M − saved)) ÷ (1 + carry(M)) on predevelopment only (owner's lot, no
 *         land bought) and the premium cut; the increment is the ADU run with the clock minus the ADU run without, over
 *         every ADU the clause covers on the reached lots (E-083: current-law ADUs included; E-080 counted only the
 *         ADUs the bill newly allows).
 * Invariants (tested): outputs ≥ 0; with a fallback, no reach by the own clause gives the fallback clause alone; no coverage or a zero time cut and certainty ⇒ no homes; a later clock never
 *         raises homes; months saved ≤ excess ≤ M; premium cut ≤ premium × permit-risk share.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import { normalCdf } from "./normal.ts";
import { pencilAfterCostRatio, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { approvalCarry } from "./commercialLand.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export type ApprovalClockVariant = "wy_hb2" | "az_sb1353" | "ks_sb418" | "ga_sb447" | "pa_sb1346";
export type ClockRemedy = "deemed_approval" | "third_party_review" | "fee_refund";
/** Who a variant reaches among new 1-unit homes (or the ADU benchmark). */
export type ClockCoverage = "under_3000_sqft" | "az_cities" | "ks_opt_in" | "ks_by_right" | "ga_site_permits" | "adu";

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
   * A second clause of the same act (E-084, D-121), applied to the new 1-unit homes the variant's own clause does not
   * reach: Kansas's New Sec. 2 opt-in third-party review behind New Sec. 1(c)(2)'s deemed approval. New-home variants
   * only; no nesting.
   */
  fallback?: ApprovalClockTerms;
}

/** Days per month (365.25 / 12). */
export const DAYS_PER_MONTH = 30.4375;
/** Working or business days to calendar days. */
export const WORKDAYS_TO_DAYS = 7 / 5;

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
    fallback: {
      label: "Kansas SB 418 (2026) New Sec. 2: third-party review if a political subdivision that opts in does not act within 30 days (results within 15 days)",
      register: ["KS-SB418-2026"], proposal: false, remedy: "third_party_review", stage: "building_permit",
      clockDays: 30 + 15, addThirdPartyMonths: false, coverage: "ks_opt_in",
      clause: "New Sec. 2 opt-in third-party review (30 + 15 days)",
    },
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
  /** Variants with a fallback clause (E-084): its effect, uplift and coverage, and each clause's state-total draws. */
  fallback?: { effect: ClockEffect; uplift: Range[]; coverage: Range[]; stateTotalDraws: Float64Array; ownStateTotalDraws: Float64Array };
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? APPROVAL_CLOCK_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown approval-clock variant '${args.variant}'`);
  if (terms.coverage === "adu") throw new Error("approval clock: the ADU variant runs through the ADU benchmark (countyApproval)");
  if (args.baselineCountyYear.length !== counties.length) throw new Error("baselineCountyYear: one entry per county");
  const fb = terms.fallback;
  if (fb && (fb.coverage === "adu" || fb.fallback)) throw new Error("approval clock: a fallback clause acts on new homes and has no fallback of its own");
  const eff = clockEffect(terms, params, args.treasury10y, D);
  const effF = fb ? clockEffect(fb, params, args.treasury10y, D) : undefined;
  const p0 = get(params, "share_penciling_now"), sigma = get(params, "yield_dispersion"), rampY = get(params, "fee_response_ramp_years");
  const upliftOf = (e: ClockEffect, d: number) => {
    const after = pencilAfterCostRatio(p0[d]!, e.costRatio[d]! * e.returnRatio[d]!, sigma[d]!);
    return p0[d]! > 0 ? Math.max(0, after / p0[d]! - 1) : 0;
  };
  const uplift = counties.map(() => new Float64Array(D));
  const cover = counties.map(() => new Float64Array(D));
  const upliftF = counties.map(() => new Float64Array(D));
  const coverF = counties.map(() => new Float64Array(D));
  const ownTotal = new Float64Array(D), fbTotal = new Float64Array(D);
  const countyYear = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      uplift[i]![d] = upliftOf(eff, d);
      cover[i]![d] = Math.min(1, Math.max(0, clockCoverage(terms, c, params, d)));
      // E-084: the fallback clause reaches a share of the homes the variant's own clause leaves (independent reach).
      if (fb && effF) {
        upliftF[i]![d] = upliftOf(effF, d);
        coverF[i]![d] = Math.min(1, Math.max(0, clockCoverage(fb, c, params, d)));
      }
      const own = cover[i]![d]! * uplift[i]![d]!, other = (1 - cover[i]![d]!) * coverF[i]![d]! * upliftF[i]![d]!;
      for (let h = 0; h < years.length; h++) {
        if (!fb) {
          // Single clause: the E-080 expression, unchanged.
          yd[h]![d] = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * cover[i]![d]! * uplift[i]![d]! * ramp(h + 1, rampY[d]!)
            * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
          continue;
        }
        const common = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * ramp(h + 1, rampY[d]!) * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.units ?? 1);
        yd[h]![d] = common * (own + other);
        ownTotal[d] = ownTotal[d]! + common * own;
        fbTotal[d] = fbTotal[d]! + common * other;
      }
    }
    return yd;
  });
  const notes = [`${terms.label}; register ${terms.register.join(", ")}`];
  return {
    ...summarize(`approval_clock_${args.variant}`, years, counties, countyYear, D, notes), effect: eff, uplift: uplift.map(range), upliftDraws: uplift, coverage: cover.map(range),
    ...(fb && effF ? { fallback: { effect: effF, uplift: upliftF.map(range), coverage: coverF.map(range), stateTotalDraws: fbTotal, ownStateTotalDraws: ownTotal } } : {}),
  };
}

/** The clause's own-state exclusions missing from a run's --exclude-places (empty = in scope, or another state). */
export function missingOwnStateExclusions(terms: ApprovalClockTerms, stateFips: string, excluded: readonly string[]): string[] {
  const x = terms.ownStateExclusions;
  if (!x || x.stateFips !== stateFips) return [];
  return x.places.filter((p) => !excluded.includes(p));
}
