/**
 * Indirect rent and price effects of added homes (W6; E-081, D-117). A reporting module, off the critical path.
 *
 * What:   For each scenario and each county (and the state as a whole), the long-run change in median rent and in
 *         median home value implied by the scenario's five-year added homes:
 *             effect (%) = elasticity × 100 × added homes ÷ existing homes,
 *         per draw, with the elasticity drawn from a literature range (assumptions/reporting/rent_price.yaml, from
 *         K12 of the evidence base) and the added homes taken draw by draw from the scenario's own five-year totals.
 *         Dollar figures apply the percentage to the ACS median gross rent (per month) and median value.
 * Why:    Legislators ask whether homes get cheaper (docs/WEAKNESSES.md W6). Glassbox measures permits, not rents;
 *         this block gives a clearly labelled, wide, indirect answer, or says "not estimated" where the evidence is
 *         too thin. It reads results and never feeds back into them: no existing number changes.
 * Inputs: scenario five-year increments per county and draw; ACS homes, median gross rent and median value per
 *         county and for the state; elasticity draws; the scenario evidence table; optional context (HUD FMR, FHFA HPI).
 * Output: one block per scenario: status, label, evidence grade, state and county ranges (P10/P50/P90), sanity checks.
 * Method: reduced form, not an equilibrium model. Effects are diffuse (chains of moves spread them beyond where homes
 *         are built), so they are reported for counties and the state, never for districts or neighbourhoods. Added
 *         homes are permits, counted as if all were built and occupied: the effect is a long-run level change, not a
 *         path within the five years. Elasticities and added homes are drawn independently.
 */

import { range, type Range } from "./stats.ts";
import type { Distribution } from "./rng.ts";

export const RENT_PRICE_LABEL = "indirect, literature-based; not a measured effect";

export type EvidenceGrade = "strong" | "moderate" | "limited";

export interface ScenarioEvidence {
  status: "estimated" | "not_estimated";
  grade?: EvidenceGrade;
  coverage?: string;
  reason?: string;
}

export interface RentPriceArea {
  geoid: string;
  name: string;
  /** ACS total housing units (the existing stock). */
  housingUnits: number;
  medianGrossRent: number;
  medianValue: number;
}

export interface RentPriceScenarioInput {
  scenario: string;
  counties: { geoid: string; name: string }[];
  /** Five-year added homes per county per draw (same order as `counties`). */
  countyTotalDraws: Float64Array[];
  stateTotalDraws: Float64Array;
}

export interface ElasticityInput {
  id: string;
  distribution: Distribution;
  draws: Float64Array;
}

/** True when a range leaves the sign in doubt: no negative part, or an upper end above zero by more than `limit` × |min|. */
export function spansZeroWidely(dist: Distribution, value: number, limit: number): boolean {
  const [lo, hi] = dist.type === "fixed" ? [value, value]
    : dist.type === "uniform" ? [dist.min, dist.max]
    : dist.type === "triangular" || dist.type === "two_piece_uniform" ? [dist.min, dist.max]
    : dist.type === "lognormal" ? [dist.median * Math.exp(-1.2816 * dist.sdlog), dist.median * Math.exp(1.2816 * dist.sdlog)] // its 80% range (always > 0)
    : [dist.mean - 1.2816 * dist.sd, dist.mean + 1.2816 * dist.sd]; // normal: its 80% range
  if (lo >= 0) return true;
  return hi > limit * Math.abs(lo);
}

function bounds(dist: Distribution, value: number): [number, number] {
  return dist.type === "uniform" || dist.type === "triangular" || dist.type === "two_piece_uniform" ? [dist.min, dist.max] : dist.type === "fixed" ? [value, value] : [-Infinity, Infinity];
}

const r3 = (x: number) => Number(x.toFixed(3));
const pctRange = (r: Range) => ({ p10: r3(r.p10), p50: r3(r.p50), p90: r3(r.p90) });
const usdRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });
const centsRange = (r: Range) => ({ p10: Number(r.p10.toFixed(2)), p50: Number(r.p50.toFixed(2)), p90: Number(r.p90.toFixed(2)) });

interface AreaEffect {
  added_homes_share_of_stock_pct: { p10: number; p50: number; p90: number };
  rent_change_pct: { p10: number; p50: number; p90: number };
  rent_change_usd_per_month: { p10: number; p50: number; p90: number };
  value_change_pct: { p10: number; p50: number; p90: number };
  value_change_usd: { p10: number; p50: number; p90: number };
  base_median_gross_rent_usd: number;
  base_median_value_usd: number;
  existing_homes: number;
}

export interface RentPriceChecks {
  /** Every draw with added homes ≥ 0 gives a rent and value change ≤ 0. */
  sign_non_positive: boolean;
  /** Every draw's implied elasticity (effect ÷ share) lies inside the literature range: a regression guard on the
   *  sampler (true by construction when the ranges are respected), not evidence of plausibility. */
  within_literature_range: boolean;
  /** Draws with negative added homes, state and counties together (their sign is not checked). */
  draws_with_negative_added_homes: number;
}

/** One area's effects, draw by draw. Returns undefined when the area lacks stock, rent or value. */
function areaEffect(added: Float64Array, area: RentPriceArea, rent: Float64Array, price: Float64Array,
  rentB: [number, number], priceB: [number, number], checks: RentPriceChecks): AreaEffect | undefined {
  if (!(area.housingUnits > 0) || !(area.medianGrossRent > 0) || !(area.medianValue > 0)) return undefined;
  const n = added.length;
  const share = new Float64Array(n), rp = new Float64Array(n), ru = new Float64Array(n), vp = new Float64Array(n), vu = new Float64Array(n);
  for (let d = 0; d < n; d++) {
    const s = (100 * added[d]!) / area.housingUnits;
    share[d] = s;
    rp[d] = rent[d]! * s;
    vp[d] = price[d]! * s;
    ru[d] = (rp[d]! / 100) * area.medianGrossRent;
    vu[d] = (vp[d]! / 100) * area.medianValue;
    if (added[d]! < 0) checks.draws_with_negative_added_homes++;
    if (added[d]! >= 0) {
      if (rp[d]! > 0 || vp[d]! > 0) checks.sign_non_positive = false;
    }
    if (s !== 0) {
      const er = rp[d]! / s, ep = vp[d]! / s, tol = 1e-12;
      if (er < rentB[0] - tol || er > rentB[1] + tol || ep < priceB[0] - tol || ep > priceB[1] + tol) checks.within_literature_range = false;
    }
  }
  return {
    added_homes_share_of_stock_pct: pctRange(range(share)),
    rent_change_pct: pctRange(range(rp)),
    rent_change_usd_per_month: centsRange(range(ru)),
    value_change_pct: pctRange(range(vp)),
    value_change_usd: usdRange(range(vu)),
    base_median_gross_rent_usd: Math.round(area.medianGrossRent),
    base_median_value_usd: Math.round(area.medianValue),
    existing_homes: Math.round(area.housingUnits),
  };
}

export function runRentPrice(args: {
  scenarios: RentPriceScenarioInput[];
  counties: Map<string, RentPriceArea>;
  state: RentPriceArea;
  rent: ElasticityInput;
  price: ElasticityInput;
  rentValue: number;
  priceValue: number;
  zeroSpanLimit: number;
  evidence: Record<string, ScenarioEvidence>;
}) {
  const { rent, price, evidence } = args;
  const rentThin = spansZeroWidely(rent.distribution, args.rentValue, args.zeroSpanLimit);
  const priceThin = spansZeroWidely(price.distribution, args.priceValue, args.zeroSpanLimit);
  const rentB = bounds(rent.distribution, args.rentValue), priceB = bounds(price.distribution, args.priceValue);
  return args.scenarios.map((s) => {
    const ev = evidence[s.scenario];
    if (!ev || ev.status !== "estimated" || rentThin || priceThin) {
      const reason = !ev ? "No evidence mapping is recorded for this scenario (assumptions/reporting/rent_price.yaml), so no effect is reported."
        : ev.status !== "estimated" ? (ev.reason ?? "Evidence too thin.")
        : `The ${[rentThin ? "rent" : "", priceThin ? "value" : ""].filter(Boolean).join(" and ")} elasticity range leaves the sign in doubt (rp_zero_span_limit).`;
      return { scenario: s.scenario, status: "not estimated" as const, reason };
    }
    const checks: RentPriceChecks = { sign_non_positive: true, within_literature_range: true, draws_with_negative_added_homes: 0 };
    const state = areaEffect(s.stateTotalDraws, args.state, rent.draws, price.draws, rentB, priceB, checks);
    const counties = s.counties.map((c, i) => {
      const area = args.counties.get(c.geoid);
      const e = area ? areaEffect(s.countyTotalDraws[i]!, area, rent.draws, price.draws, rentB, priceB, checks) : undefined;
      return e ? { geoid: c.geoid, name: c.name, ...e } : { geoid: c.geoid, name: c.name, status: "not estimated", reason: "ACS homes, rent or value missing" };
    });
    return {
      scenario: s.scenario,
      status: "estimated" as const,
      label: RENT_PRICE_LABEL,
      evidence_grade: { rent: ev.grade ?? "limited", value: ev.grade ?? "limited" },
      coverage: ev.coverage ?? "",
      reading: "Negative = lower than without the scenario. P10 is the larger fall, P90 the smaller. A long-run level change once the five years' added homes are occupied, not a forecast of market rents or prices.",
      state: state ?? { status: "not estimated", reason: "state ACS homes, rent or value missing" },
      counties,
      checks,
    };
  });
}
