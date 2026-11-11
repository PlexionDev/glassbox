/**
 * Statewide minimum-lot-size caps / starter homes (P1 lever 2; E-079, D-114). Off by default.
 *
 * What:   Homes added when a state caps the minimum single-family lot size local rules may require, per county and
 *         reported year, for four statute variants (validation/statute_register.json, corrections applied) and the
 *         F4 min_lot_size lever's three Pennsylvania what-if caps (D-373, D-380; no statute, same mechanism).
 * Why:    The lever acts on existing mechanisms (levers/min_lot_size_caps.yaml):
 *         Channel 1, lot splits (existing single-family lots), the E-071 Houston mechanism run unchanged
 *           (runMinLotSizeScenario, i.e. missing middle's adoption mechanism and pro forma):
 *           M1 eligible lots × the share large enough to split (at least twice the cap; parcel lot-size bins by
 *              density class) × coverage (sewer, growth areas: density-class shares) × the share where the cap
 *              binds (local minimum above it, no covenant barring a split);
 *           M5 the partially pooled split rate (E-099: splits per 1,000 eligible lot-years from places with published
 *              split counts, similarity-weighted by home value and density, E-102), ramped;
 *           M2 more homes per split lot spread the land cost: the county's own split pro forma at this cap's homes per
 *              lot vs at Houston's shifts the share of lots where a split pencils (pencilAfterCostRatio, σ).
 *              Homes per split lot is one parameter for every cap (the lot bins show about 3 homes per splittable
 *              lot at all three caps), so this factor carries homes-per-lot uncertainty, not a difference between
 *              caps; caps differ through M1 (the split threshold) only. Kansas's size condition (homes under
 *              2,500 sq ft) is not applied to splits: homes on 3,000 sq ft lots are taken as all under it.
 *           Each county is its own reference, so local rent, cost and hazards cancel (no out-of-state reference
 *           county and no 1-unit hazard prototype: both deferred, D-098 amendment); the Houston rate is therefore
 *           NOT adjusted for market strength, which its range must carry.
 *         Channel 2, new subdivisions (tracts of several acres laid out on smaller lots):
 *           M2 land cost per home falls by land share × take × (1 − cap ÷ today's new lot), raising the share of
 *              new single-family homes that pencil, as the parking benchmark does for a cost cut;
 *           M5 the response ramps in over lsc_ramp_years, × demand absorption.
 *           Homes = baseline 1-unit permits × share built in new subdivisions × coverage × (pencil after ÷ before − 1).
 *           No binding share here: where a local minimum is already at or below the cap, lsc_lot_shrink_take and
 *           lsc_new_lot_sqft_now must carry it (a likely upward bias, disclosed).
 * Method: Channel 1 homes are the split scenario's increment (net of the house replaced and of substitution);
 *         channel 2 homes are added 1-unit homes. Their sum is the lever's increment; the split channel's gross homes
 *         net of substitution (what 1-unit permit counts record) are reported for comparisons with permit data.
 * Invariants (tested): outputs ≥ 0; no coverage ⇒ no homes; a smaller cap never lowers homes; M2 factor ≥ 1 when a
 *         split lot holds more homes than Houston's.
 */

import { param, type AssumptionFile } from "./assumptions.ts";
import type { Draws } from "./params.ts";
import { get, streamSeed } from "./params.ts";
import { makeRng, sample } from "./rng.ts";
import { pencilAfterCostRatio, runMinLotSizeScenario, summarize, type CountyContext, type ScenarioResult } from "./benchmarks.ts";
import { proForma } from "./proforma.ts";
import { ramp } from "./scenario.ts";
import { range, type Range } from "./stats.ts";

export type LotSizeCapVariant = "tx_sb15" | "me_ld1829" | "ks_sb418" | "id_s1352" | "pa_cap_3000" | "pa_cap_5000" | "pa_cap_10000";
/** Who a tier reaches: sewered lots (inside or outside a growth area), all sewered lots, listed cities, or Idaho's cities over 10,000. */
export type Coverage = "sewered_growth" | "sewered_outside_growth" | "sewered" | "covered_places" | "id_cities";
export interface CapTier { capSqft: number; coverage: Coverage }

export interface LotSizeCapTerms {
  label: string;
  register: string[];
  /** Tiers for existing-lot splits (channel 1); empty when the statute covers only new subdivisions. */
  split: CapTier[];
  /** Tiers for new subdivisions (channel 2). */
  subdivision: CapTier[];
  /** True: only new homes under 2,500 sq ft of livable floor area get the cap (KS SB 418 New Sec. 3). */
  smallHomesOnly: boolean;
}

export const LOT_SIZE_CAP_VARIANTS: Record<LotSizeCapVariant, LotSizeCapTerms> = {
  tx_sb15: {
    label: "Texas SB 15-style: lots up to 3,000 sq ft on new unplatted tracts of 5+ acres zoned single-family, in cities over 150,000 in counties over 300,000",
    register: ["TX-SB15-2025"], split: [], subdivision: [{ capSqft: 3000, coverage: "covered_places" }], smallHomesOnly: false,
  },
  me_ld1829: {
    label: "Maine LD 1829 as amended by P.L. 2026 c. 733: 5,000 sq ft on sewered lots in growth areas, 10,000 sq ft on sewered lots outside them",
    register: ["ME-LD1829-2025"],
    split: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }],
    subdivision: [{ capSqft: 5000, coverage: "sewered_growth" }, { capSqft: 10000, coverage: "sewered_outside_growth" }],
    smallHomesOnly: false,
  },
  ks_sb418: {
    label: "Kansas SB 418 (by-right housing development act) New Sec. 3: 3,000 sq ft lots for new single-family homes under 2,500 sq ft, all political subdivisions",
    register: ["KS-SB418-2026"], split: [{ capSqft: 3000, coverage: "sewered" }], subdivision: [{ capSqft: 3000, coverage: "sewered" }], smallHomesOnly: true,
  },
  id_s1352: {
    label: "Idaho S 1352: lots up to 1,500 sq ft in starter-home subdivisions of 4+ acres, in cities over 10,000",
    register: ["ID-S1352-2026"], split: [], subdivision: [{ capSqft: 1500, coverage: "id_cities" }], smallHomesOnly: false,
  },
  // F4 min_lot_size (D-373, D-380): Pennsylvania what-if rows, no statute (register empty). The same mechanism and the
  // existing lsc_ parameters: coverage is the sewered share (the physical limit the Kansas row already uses), the
  // split threshold is twice the cap, and the binding share applies to splits; no size condition.
  pa_cap_3000: {
    label: "Pennsylvania what-if (no bill): local rules may require no more than 3,000 sq ft per single-family lot, on sewered lots",
    register: [], split: [{ capSqft: 3000, coverage: "sewered" }], subdivision: [{ capSqft: 3000, coverage: "sewered" }], smallHomesOnly: false,
  },
  pa_cap_5000: {
    label: "Pennsylvania what-if (no bill): local rules may require no more than 5,000 sq ft per single-family lot, on sewered lots",
    register: [], split: [{ capSqft: 5000, coverage: "sewered" }], subdivision: [{ capSqft: 5000, coverage: "sewered" }], smallHomesOnly: false,
  },
  pa_cap_10000: {
    label: "Pennsylvania what-if (no bill): local rules may require no more than 10,000 sq ft per single-family lot, on sewered lots",
    register: [], split: [{ capSqft: 10000, coverage: "sewered" }], subdivision: [{ capSqft: 10000, coverage: "sewered" }], smallHomesOnly: false,
  },
};

/**
 * F4 lever min_lot_size (levers/f4/levers_f4.yaml, docs/F4-LEVER-DESIGN.md 4.4; D-373, D-380). Settings "none"
 * (official: current law, no cap, so no lever run and every published figure unchanged), 3,000, 5,000 or 10,000 sq ft.
 * Each cap runs its Pennsylvania row through runLotSizeCap; the four statute rows are untouched.
 */
export type MinLotSizeSetting = "none" | 3000 | 5000 | 10000;
export const MIN_LOT_SIZE_LEVER = {
  settings: ["none", 3000, 5000, 10000] as MinLotSizeSetting[],
  official: "none" as MinLotSizeSetting,
  /** The six parameters carried from the Houston T5 retrocast overlay (E-093, E-096, E-098; D-129), unchanged. */
  houstonOverlayParameters: ["lsc_share_penciling_split", "lsc_binding_share", "lsc_ramp_years", "lsc_substitution_share", "lsc_rent_to_median_ratio", "lsc_land_to_median_value"],
  /** The split-rate prior's similarity pooling and shared draw (E-099, E-102 to E-104); Houston's two areas are evidence places. */
  splitPriorParameters: ["lsc_sim_weight_value", "lsc_sim_weight_density", "lsc_sim_weight_land", "lsc_sim_bandwidth", "lsc_split_rate_z"],
  disclosure: "No Pennsylvania bill sets a lot-size cap; the setting is a what-if. The split mechanism was tuned on one place, Houston (T5), six of its parameters come from that case, and its split-rate prior (lsc_sim_weight_value, lsc_sim_weight_density, lsc_sim_weight_land, lsc_sim_bandwidth, lsc_split_rate_z) pools published counts that include Houston; Pennsylvania's sewer limits and subdivision review are carried only as assumed shares. The new-subdivision channel has no binding share: lsc_lot_shrink_take stands in for it, a likely upward bias.",
  bias: "over" as const,
  biasReason: "Houston's market and its lack of zoning favour splits more than most Pennsylvania places; sewer limits slow splits more than a share shows.",
  comparison: "None available: Houston is the mechanism's tuning case, so a comparison with it would be circular.",
};
/** The variant a setting runs; null for "none" (official: no cap, nothing runs, current law). */
export function minLotSizeVariant(setting: MinLotSizeSetting): LotSizeCapVariant | null {
  switch (setting) {
    case "none": return null;
    case 3000: return "pa_cap_3000";
    case 5000: return "pa_cap_5000";
    case 10000: return "pa_cap_10000";
  }
  throw new Error(`min_lot_size: unknown setting '${String(setting)}' (none, 3000, 5000 or 10000)`);
}

/**
 * TX SB 15 coverage outside Texas (what-if runs): cities over 150,000 people in counties over 300,000 (2020 Census
 * counts), by state. A state not listed cannot run the tx_sb15 variant.
 */
export const TX_SB15_COVERED_PLACES: Record<string, { place: string; county: string; name: string }[]> = {
  "42": [{ place: "4260000", county: "42101", name: "Philadelphia" }, { place: "4261000", county: "42003", name: "Pittsburgh" }],
  "33": [], // New Hampshire: no city over 150,000 (Manchester about 115,000)
};

/** The split threshold's lot-size share parameter for a cap (a lot must hold two lots of the cap). */
export function splitShareId(capSqft: number, cls: "rural" | "suburban" | "urban"): string {
  const t = { 3000: 6000, 5000: 10000, 10000: 20000 }[capSqft];
  if (!t) throw new Error(`lot-size cap ${capSqft}: no lot-size share for a split threshold`);
  return `lsc_share_ge_${t}_${cls}`;
}

/**
 * The nine lot-size share parameters (lots of at least 6,000, 10,000 and 20,000 sq ft, by density class). They are
 * nested quantities: in every draw the share at a higher threshold cannot exceed the share at a lower one.
 */
export const LOT_SHARE_IDS = [6000, 10000, 20000].flatMap((t) => (["rural", "suburban", "urban"] as const).map((cls) => `lsc_share_ge_${t}_${cls}`));
/** The random streams of the shared quantiles: one per density class (stream key + "_" + class). */
export const LOT_SHARE_STREAM = "lsc_share_ge_shared_quantile";
const LOT_SHARE_CLASSES = ["rural", "suburban", "urban"] as const;
const LOT_SHARE_THRESHOLDS = [6000, 10000, 20000] as const;

/**
 * D-380 (coordinator rulings): the lot shares are drawn comonotonically within each density class: one shared uniform
 * u per draw and class, on the class's own stream, and each of the class's three shares is its own distribution's
 * inverse CDF at u. The nesting within a class then holds in every draw by construction (each smaller threshold's
 * distribution has a higher minimum, mode and maximum, tested on the lever file); classes stay independent (no
 * cross-class correlation is assumed). Replaces the nine independent streams drawParameters gives them; each share
 * keeps its own distribution. Reason: the shares are nested quantities; not any validation result.
 */
export function drawNestedLotShares(file: AssumptionFile, draws: number, seed: number): Draws {
  const out: Draws = new Map();
  for (const cls of LOT_SHARE_CLASSES) {
    const rng = makeRng(streamSeed(seed, `${LOT_SHARE_STREAM}_${cls}`));
    const u = Float64Array.from({ length: draws }, () => rng());
    for (const t of LOT_SHARE_THRESHOLDS) {
      const id = `lsc_share_ge_${t}_${cls}`;
      const p = param(file, id);
      if (!["fixed", "uniform", "triangular"].includes(p.distribution.type)) throw new Error(`${id}: a nested lot share needs a fixed, uniform or triangular distribution (one uniform per draw)`);
      out.set(id, Float64Array.from(u, (x) => sample(p.distribution, p.value, () => x)));
    }
  }
  return out;
}

/**
 * Refuses lot shares that break the nesting within a class in any draw (for example a pin of one share above the
 * share at a lower threshold): lots of at least 20,000 sq ft are also at least 10,000 and at least 6,000.
 */
export function assertNestedLotShares(params: Draws): void {
  for (const cls of LOT_SHARE_CLASSES) {
    const [a, b, c] = LOT_SHARE_THRESHOLDS.map((t) => params.get(`lsc_share_ge_${t}_${cls}`));
    if (!a || !b || !c) continue;
    for (let d = 0; d < a.length; d++) {
      if (!(a[d]! >= b[d]! && b[d]! >= c[d]!)) {
        throw new Error(`lot-size cap: lot shares not nested for ${cls} counties in draw ${d} (6,000 sq ft ${a[d]}, 10,000 ${b[d]}, 20,000 ${c[d]}): `
          + "draw them with drawNestedLotShares, and pin a share only to a value that keeps share(6,000) >= share(10,000) >= share(20,000) in every draw (D-380)");
      }
    }
  }
}

/** Homes on a split lot as the split scenario counts them: rounded, at least 2, at most `max` (4). */
export const roundHomes = (x: number, max = 4) => Math.min(max, Math.max(2, Math.round(x)));

/**
 * E-099 (Paul's principle: one mechanism everywhere, place-specific inputs, partial pooling). The split rate is a
 * lognormal draw matched to an empirical-Bayes Gamma (pipeline/e099_pool.py): splits per 1,000 eligible lot-years at
 * maturity = exp(mu + sigma z). In the lever every county takes its similarity-weighted prior (E-102; no county has
 * county-level split counts); a place with local counts uses its posterior through the same transform (the case path,
 * via its overlay).
 */
export function pooledSplitsPer1000(mu: number, sigma: number, z: number): number {
  return Math.exp(mu + sigma * z);
}

/**
 * E-102 to E-104 similarity-weighted pooling of split rates (pipeline/e104_evidence.py, validation/split_rate_evidence.json).
 * E-103 (D-140): each evidence place enters with its own partially pooled rate r_i = (alpha + y_i) / (beta + E_i) and a
 * similarity weight only (no exposure weight), on the log scale (place-level random effects): mu = sum k ln(1000 r) /
 * sum k, sigma^2 = sum k (ln(1000 r) - mu)^2 / sum k, with a heavy-tailed kernel k = 1 / (1 + d^2 / h^2) and
 * d^2 = sum_f w_f ((x_f - x_f,i) / s_f)^2 over log home value / U.S. median, log density of the median home's tract and
 * (E-104) log FHFA standardized quarter-acre land value.
 * The excluded place (a place's own prior) is left out. Returns each place's weight share for the dominance check.
 */
export type SplitFeature = "log_value_ratio" | "log_density" | "log_land_price";
export interface SplitEvidencePlace { name: string; y: number; E: number; log_value_ratio: number; log_density: number; log_land_price?: number; shrunk_rate_per_lot_year: number }
export interface SplitSimilaritySettings { weights: Partial<Record<SplitFeature, number>>; scales: Partial<Record<SplitFeature, number>>; bandwidth: number }
export function similarityPrior(places: SplitEvidencePlace[], x: Partial<Record<SplitFeature, number>>, s: SplitSimilaritySettings, exclude?: string): { meanPer1000: number; medianPer1000: number; mu: number; sigma: number; shares: Map<string, number> } {
  const ws = new Map<string, number>();
  for (const p of places) {
    if (p.name === exclude) continue;
    let d2 = 0;
    for (const f of Object.keys(s.weights) as SplitFeature[]) {
      const xv = x[f], pv = p[f], sc = s.scales[f], w = s.weights[f]!;
      if (w === 0) continue;
      if (xv === undefined || pv === undefined || !(sc! > 0)) throw new Error(`similarityPrior: feature ${f} missing`);
      d2 += w * ((xv - pv) / sc!) ** 2;
    }
    ws.set(p.name, 1 / (1 + d2 / s.bandwidth ** 2));
  }
  const den = [...ws.values()].reduce((a, b) => a + b, 0);
  if (!(den > 0)) throw new Error("similarityPrior: no evidence places");
  const lr = (n: string) => Math.log(1000 * places.find((p) => p.name === n)!.shrunk_rate_per_lot_year);
  let mu = 0;
  for (const [n, w] of ws) mu += (w * lr(n)) / den;
  let v = 0;
  for (const [n, w] of ws) v += (w * (lr(n) - mu) ** 2) / den;
  const shares = new Map([...ws].map(([n, w]) => [n, w / den] as [string, number]));
  return { meanPer1000: Math.exp(mu + v / 2), medianPer1000: Math.exp(mu), mu, sigma: Math.sqrt(v), shares };
}

export function runLotSizeCap(args: {
  counties: CountyContext[];
  /** Baseline draws [county][year][draw], same county order (all structure types; 1-unit = × (1 − shareMultiUnit)). */
  baselineCountyYear: Float64Array[][];
  variant: LotSizeCapVariant;
  /** Override of the variant's terms (tests and the CLI's smaller-cap check); default LOT_SIZE_CAP_VARIANTS[variant]. */
  terms?: LotSizeCapTerms;
  years: number[];
  draws: number;
  /** Production draws plus the lever's own parameters (assumptions/levers/lot_size_caps.yaml). */
  params: Draws;
  treasury10y: number;
  /** Share of each county's single-family homes inside covered places (tx_sb15), by geoid; missing = 0. */
  placeShare?: Map<string, number>;
  /** Fees per new home in each county, per draw (E-101: the same pooled-then-local level as every scenario; county order). */
  feesPerHome: Float64Array[];
  /** E-102: each county's pooled split-rate prior (lognormal mu, sigma of splits per 1,000 eligible lot-years, per draw), by geoid. */
  splitPrior: Map<string, { mu: Float64Array; sigma: Float64Array }>;
  rateShift?: number;
  costFactor?: number;
  premiumShift?: number;
}): ScenarioResult & {
  split: ScenarioResult; subdivision: ScenarioResult;
  splitGrossNetOfSubstitutionCountyTotalDraws: Float64Array[];
  eligibleLotsTotal: Range; eligibleLotsTotalDraws: Float64Array; m2Factor: Range[]; m2FactorDraws: Float64Array[]; subdivisionUplift: Range[];
} {
  const { counties, years, draws: D, params } = args;
  const terms = args.terms ?? LOT_SIZE_CAP_VARIANTS[args.variant];
  if (!terms) throw new Error(`unknown lot-size-cap variant '${args.variant}'`);
  if (args.baselineCountyYear.length !== counties.length) throw new Error("baselineCountyYear: one entry per county");
  const classOf = (c: CountyContext) => {
    if (!c.densityClass) throw new Error(`lot-size cap: no density class for ${c.name}`);
    return c.densityClass;
  };
  assertNestedLotShares(params);
  const g = (id: string) => get(params, id);
  const growth = g("lsc_me_growth_area_share");
  const coverage = (c: CountyContext, cov: Coverage, d: number): number => {
    const cls = classOf(c);
    switch (cov) {
      case "sewered": return g(`lsc_sewered_share_${cls}`)[d]!;
      case "sewered_growth": return g(`lsc_sewered_share_${cls}`)[d]! * growth[d]!;
      case "sewered_outside_growth": return g(`lsc_sewered_share_${cls}`)[d]! * (1 - growth[d]!);
      case "id_cities": return g(`lsc_id_city_share_${cls}`)[d]!;
      case "covered_places": return Math.min(1, Math.max(0, args.placeShare?.get(c.geoid) ?? 0));
    }
  };

  // ---------------------------------------------------------------- channel 1: lot splits (E-071 mechanism)
  // E-099/E-102: pooled split rates (splits per 1,000 eligible lot-years), each county's similarity-weighted prior; z shared by every county in a draw.
  const zRate = g("lsc_split_rate_z");
  const uHraw = g("lsc_houston_homes_per_split_lot");
  const uVraw = g("lsc_homes_per_split_lot");
  const anchor = g("lsc_share_penciling_split");
  const binding = g("lsc_binding_share");
  const hard = g("lsc_hard_cost_per_home"), rentRatio = g("lsc_rent_to_median_ratio"), landFactor = g("lsc_land_to_median_value");
  if (args.feesPerHome.length !== counties.length) throw new Error("lot-size cap: feesPerHome needs one draw array per county");
  const soft = g("soft_cost_share"), opex = g("opex_vacancy_share"), premium = g("risk_premium_small_builder"), cSpread = g("construction_rate_spread"), sigma = g("yield_dispersion"), spaceCost = g("parking_cost_per_space");
  const MAX_HOMES = 4, MONTHS = 9;
  const fixed = (x: number) => new Float64Array(D).fill(x);
  // A split's yield in this county at u homes per lot (the E-071 pro forma: buy a house, split, build u homes).
  const yieldAt = (c: CountyContext, fees: Float64Array, u: number, d: number) => proForma(
    { id: "middle", unitsPerProject: u, netNewUnits: u - 1, sqftPerUnit: 0, parkingSpaces: 0, needsLand: true, investor: "small_local" },
    { rentPerUnitMonthly: c.medianGrossRent * rentRatio[d]!, hardCostPerSqft: 0, hardCostPerUnit: hard[d]!, landCostPerProject: c.medianValue * landFactor[d]! },
    { softCostShare: soft[d]!, feesPerUnit: fees[d]!, costPerParkingSpace: spaceCost[d]!, opexAndVacancyShare: opex[d]!, propertyTaxExcess: c.propertyTaxExcess ?? 0 },
    { treasury10y: args.treasury10y, riskPremium: premium[d]!, constructionRate: args.treasury10y + cSpread[d]!, constructionMonths: MONTHS, yieldDispersion: sigma[d]! },
  ).yieldOnCost;

  const m2 = counties.map(() => new Float64Array(D));
  const eligibleTotal = new Float64Array(D);
  const splitCountyYear: Float64Array[][] = [];
  const splitGross: Float64Array[] = [];
  counties.forEach((c, i) => {
    const fees = args.feesPerHome[i]!;
    const share = new Float64Array(D), rate = new Float64Array(D);
    for (let d = 0; d < D; d++) {
      const cls = classOf(c);
      share[d] = Math.min(1, terms.split.reduce((t, tier) => t + coverage(c, tier.coverage, d) * g(splitShareId(tier.capSqft, cls))[d]!, 0) * binding[d]!);
      const uV = roundHomes(uVraw[d]!, MAX_HOMES), uH = roundHomes(uHraw[d]!, MAX_HOMES);
      const yV = c.medianValue > 0 && c.medianGrossRent > 0 ? yieldAt(c, fees, uV, d) : 0;
      const yH = c.medianValue > 0 && c.medianGrossRent > 0 ? yieldAt(c, fees, uH, d) : 0;
      m2[i]![d] = yV > 0 && yH > 0 ? pencilAfterCostRatio(anchor[d]!, yV / yH, sigma[d]!) / anchor[d]! : 0;
      // Houston's rate is homes per lot at Houston's yield: projects per lot = rateH ÷ uH; here each project builds uV.
      // Homes per 1,000 eligible lots a year at Houston's homes per split = splits x uH (projects per lot = splits).
      const prior = args.splitPrior.get(c.geoid);
      if (!prior) throw new Error(`lot-size cap: no pooled split-rate prior for ${c.geoid}`);
      const rateH = pooledSplitsPer1000(prior.mu[d]!, prior.sigma[d]!, zRate[d]!) * uH;
      rate[d] = rateH * (uV / uH) * m2[i]![d]!;
      if (c.medianValue > 0 && c.medianGrossRent > 0) eligibleTotal[d]! += (c.eligibleLotsDraws?.[d] ?? c.sfDetached) * share[d]! * (c.reformReach?.lots ?? 1);
    }
    if (!terms.split.length || !(c.medianValue > 0) || !(c.medianGrossRent > 0)) {
      splitCountyYear.push(years.map(() => new Float64Array(D)));
      splitGross.push(new Float64Array(D));
      return;
    }
    // The county is its own reference (no hazards on either side, same costs): the pro forma cancels and the rate
    // (with the M2 shift folded in) passes through, as in the Houston case.
    const p: Draws = new Map(params);
    const set = (id: string, v: Float64Array) => p.set(id, v);
    set("ls_reference_rate_per_1000", rate);
    set("ls_share_penciling_reference", anchor);
    set("ls_homes_per_split_lot", uVraw);
    set("ls_ramp_years", g("lsc_ramp_years"));
    set("ls_substitution_share", g("lsc_substitution_share"));
    set("ls_hard_cost_per_home_reference", hard);
    set("ls_rent_to_median_ratio", rentRatio);
    set("ls_land_to_median_value", landFactor);
    set("ls_construction_months", fixed(MONTHS));
    set("ls_parking_spaces_per_home", fixed(0));
    set("ls_fees_per_home", fees);
    set("ls_fees_per_home_reference", fees);
    set("ls_max_homes_per_split_lot", fixed(MAX_HOMES));
    set("ls_delay_years", fixed(0));
    const self: CountyContext = { ...c, hazard: undefined };
    const r = runMinLotSizeScenario({ counties: [self], reference: { name: `${c.name} (own reference)`, medianGrossRent: c.medianGrossRent, medianValue: c.medianValue, costScaler: c.costScaler, propertyTaxExcess: c.propertyTaxExcess ?? 0 },
      treasury10y: args.treasury10y, years, draws: D, params: p, eligibleShare: share, feesPerHome: [fees], rateShift: args.rateShift, costFactor: args.costFactor, premiumShift: args.premiumShift });
    splitCountyYear.push(r.countyYearDraws![0]!);
    splitGross.push(r.grossNetOfSubstitutionCountyTotalDraws[0]!);
  });
  const splitCY = splitCountyYear; // [county][year][draw]

  // ---------------------------------------------------------------- channel 2: new subdivisions (cost channel)
  const gShare = g("lsc_greenfield_share_of_1unit"), lotNow = g("lsc_new_lot_sqft_now"), take = g("lsc_lot_shrink_take");
  const small = g("lsc_ks_share_under_2500"), land = g("land_share_of_cost"), p0 = g("share_penciling_now"), rampY = g("lsc_ramp_years");
  const uplift = counties.map(() => new Float64Array(D));
  const subCY = counties.map((c, i) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      let u = 0;
      for (const tier of terms.subdivision) {
        const saving = land[d]! * take[d]! * Math.max(0, 1 - tier.capSqft / lotNow[d]!);
        const after = pencilAfterCostRatio(p0[d]!, 1 / (1 - saving), sigma[d]!);
        u += coverage(c, tier.coverage, d) * Math.max(0, after / p0[d]! - 1);
      }
      uplift[i]![d] = u * (terms.smallHomesOnly ? small[d]! : 1);
      for (let h = 0; h < years.length; h++) {
        yd[h]![d] = args.baselineCountyYear[i]![h]![d]! * (1 - c.shareMultiUnit) * gShare[d]! * uplift[i]![d]! * ramp(h + 1, rampY[d]!)
          * (c.absorptionDraws?.[d] ?? 1) * (c.reformReach?.lots ?? 1);
      }
    }
    return yd;
  });

  const total = counties.map((_, i) => years.map((_, h) => Float64Array.from({ length: D }, (_, d) => splitCY[i]![h]![d]! + subCY[i]![h]![d]!)));
  const notes = [`${terms.label}; register ${terms.register.join(", ")}`];
  return {
    ...summarize(`lot_size_cap_${args.variant}`, years, counties, total, D, notes),
    split: summarize("lot_size_cap_split", years, counties, splitCY, D),
    subdivision: summarize("lot_size_cap_subdivision", years, counties, subCY, D),
    splitGrossNetOfSubstitutionCountyTotalDraws: splitGross,
    eligibleLotsTotal: range(eligibleTotal),
    /** D-387 (C check 3): the state's split-eligible lots per draw, for the bound checks in cli/run.ts. */
    eligibleLotsTotalDraws: eligibleTotal,
    m2Factor: m2.map(range),
    m2FactorDraws: m2,
    subdivisionUplift: uplift.map(range),
  };
}
