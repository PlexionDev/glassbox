/**
 * Turbocharger T2 (D-240): zoning categories, nested choice and capacity, on top of T1's option economics. Economics and
 * choice only; nothing is adopted or read by production (docs/TURBO-T0-DESIGN.md §1, §5, §7, §8; signed off 2026-10-20).
 *
 * Zoning (Paul's rule, memo §5): category 1 forbidden (zero odds), category 2 a legal relief path (odds from evidence only;
 *   with no evidence yet the option stays out of the choice set and the gap is reported), category 3 by right. 5+ units on
 *   ordinary single-family lots are category 1 unless an objective rezoning marker is measured (none measurable without
 *   licensed parcel data). Where a product's status is unknown it is run both ways (category 3, and category 2 without
 *   odds) and reported as a range, never silently assumed.
 * Choice (memo §1): a three-level nested logit. Top level: keep (do nothing, rehab) vs build; build splits into a
 *   1–4 unit nest and a 5+ unit nest (formulas at nestedShares). Options with no margin (R ≤ 0) or excluded by zoning have zero share. The spread s and
 *   λ are provisional labeled judgment here; T3 fits them on pre-2022 building-type history under a pre-registered rule.
 * Owner-commissioned homes are not in this choice: they are T1's capped quantity (ownerChannelDraws), added separately.
 */

import type { Cell, OptionId } from "./options.ts";

export type Category = 1 | 2 | 3;
export type ZoningCase = "unknown_as_by_right" | "unknown_as_relief";
/** A municipality's recorded status for a product (the PA local implementation tracker's codes, D-109). */
export type Status = "adopted" | "partial" | "not_adopted" | "unknown";

export const NESTS: Record<"keep" | "build_1_4" | "build_5p", readonly OptionId[]> = {
  keep: ["do_nothing", "rehab"],
  build_1_4: ["new_sf", "new_sf_rent", "adu", "lot_split", "duplex", "fourplex"],
  build_5p: ["units_5_19", "units_20p"],
};
export const CHOICE_OPTIONS: readonly OptionId[] = [...NESTS.keep, ...NESTS.build_1_4, ...NESTS.build_5p];
/** Products whose zoning status on single-family lots varies by place. */
export const FLEX = ["adu", "lot_split", "duplex", "fourplex"] as const;
export type Flex = (typeof FLEX)[number];

/** BPS structure type each option's units are counted in (BPS counts townhouses and attached homes as 1-unit; an ADU is
 *  reported apart because many are not new-building permits). */
export const BPS_TYPE: Record<OptionId, "u1" | "u2" | "u34" | "u5p" | "adu" | null> = {
  do_nothing: null, rehab: null, new_sf: "u1", new_sf_rent: "u1", new_sf_owner: "u1", lot_split: "u1", adu: "adu", duplex: "u2", fourplex: "u34",
  units_5_19: "u5p", units_20p: "u5p",
};

/**
 * Category of an option whose status does not vary by place (memo §5, Paul's rule 2026-10-20). Keeping, repairing and a
 * single-family home are by right on a single-family lot. 5+ units on an ordinary single-family lot are category 1 unless an
 * objective rezoning marker is measured; no marker is measurable without licensed parcel data, so category 1 here. Returns
 * null for the products whose status varies (FLEX).
 */
export function fixedCategory(o: OptionId, markerMeasured = false): { cat: Category; why: string } | null {
  if (o === "do_nothing" || o === "rehab") return { cat: 3, why: "keeping or repairing the existing use" };
  if (o === "new_sf" || o === "new_sf_rent" || o === "new_sf_owner") return { cat: 3, why: "a single-family home on a single-family lot" };
  if (o === "units_5_19" || o === "units_20p")
    return markerMeasured ? { cat: 2, why: "objective rezoning marker measured; relief odds from evidence only" }
      : { cat: 1, why: "5+ units on an ordinary single-family lot: forbidden by default (spot-zoning doctrine; Paul's rule); no rezoning marker is measurable without licensed parcel data" };
  return null;
}

/** A recorded status as a category: adopted is by right; partial (a hearing, or only some districts or types) and not
 *  adopted (relief by variance or rezoning) are category 2; unknown stays unknown. */
export function categoryOfStatus(s: Status): Category | "unknown" {
  return s === "adopted" ? 3 : s === "unknown" ? "unknown" : 2;
}

/** Share of a county's single-family lots on which a product is in the choice set. Category 2 has no evidence-based odds
 *  yet, so it is out (the gap is reported); unknown is in for one end of the range and out for the other. */
export function inChoiceShare(mix: { cat3: number; cat2: number; unknown: number }, zc: ZoningCase): number {
  const tot = mix.cat3 + mix.cat2 + mix.unknown;
  if (!(tot > 0)) throw new Error("zoning mix with no lots");
  return (mix.cat3 + (zc === "unknown_as_by_right" ? mix.unknown : 0)) / tot;
}

/** Every combination of the FLEX products being in or out, weighted by the in-choice shares, taken as independent across
 *  products (a labeled simplification: a town that allows duplexes is likelier to allow ADUs). Zero-weight sets are dropped. */
export function allowedSets(share: Record<Flex, number>): { allowed: Set<OptionId>; w: number }[] {
  const out: { allowed: Set<OptionId>; w: number }[] = [];
  for (let mask = 0; mask < 1 << FLEX.length; mask++) {
    let w = 1;
    const allowed = new Set<OptionId>(CHOICE_OPTIONS.filter((o) => fixedCategory(o)?.cat === 3));
    FLEX.forEach((f, i) => { const on = (mask >> i) & 1; w *= on ? share[f] : 1 - share[f]; if (on) allowed.add(f); });
    if (w > 0) out.push({ allowed, w });
  }
  return out;
}

/** Nest scales of the three-level tree (memo §1(c)): keep vs build at the top; build splits into the 1-4 and 5+ nests.
 *  Consistency needs 0 < build_1_4, build_5p ≤ build ≤ 1 and 0 < keep ≤ 1. */
export interface NestScales { keep: number; build: number; build_1_4: number; build_5p: number }

/**
 * Nested-logit shares over the options of one cell (memo §1(c)). V_j = m_j / s. Within a lowest nest k (keep, 1-4, 5+):
 * I_k = ln Σ exp(V_j / λ_k), P(j | k) = exp(V_j / λ_k − I_k). The build nest over 1-4 and 5+: I_b = ln Σ_k exp(λ_k I_k / λ_b),
 * P(k | build) = exp(λ_k I_k / λ_b − I_b). Top: P(keep) ∝ exp(λ_keep I_keep), P(build) ∝ exp(λ_b I_b). Options with a null
 * margin, or not allowed (category 1, or category 2 without odds), get no share.
 */
export function nestedShares(margins: Partial<Record<OptionId, number | null>>, allowed: (o: OptionId) => boolean, s: number,
                             lambda: NestScales): Record<string, number> {
  if (!(lambda.build_1_4 <= lambda.build && lambda.build_5p <= lambda.build && lambda.build <= 1 && lambda.keep <= 1)) throw new Error("nest scales out of order");
  const lse = (xs: number[]) => { const mx = Math.max(...xs); return mx + Math.log(xs.reduce((a, v) => a + Math.exp(v - mx), 0)); };
  const lowest: Record<string, { I: number; p: Record<string, number> }> = {};
  for (const [k, opts] of Object.entries(NESTS) as [keyof typeof NESTS, readonly OptionId[]][]) {
    const ex: Record<string, number> = {};
    for (const o of opts) {
      const m = margins[o];
      if (m === null || m === undefined || !allowed(o)) continue;
      ex[o] = (m / s) / lambda[k];
    }
    const vals = Object.values(ex);
    if (!vals.length) continue;
    const I = lse(vals);
    lowest[k] = { I, p: Object.fromEntries(Object.entries(ex).map(([o, v]) => [o, Math.exp(v - I)])) };
  }
  const subs = (["build_1_4", "build_5p"] as const).filter((k) => lowest[k]);
  const top: Record<string, number> = {};
  if (lowest.keep) top.keep = lambda.keep * lowest.keep.I;
  let Ib = NaN;
  if (subs.length) { Ib = lse(subs.map((k) => (lambda[k] * lowest[k]!.I) / lambda.build)); top.build = lambda.build * Ib; }
  const T = lse(Object.values(top));
  const out: Record<string, number> = {};
  if (lowest.keep) for (const [o, p] of Object.entries(lowest.keep.p)) out[o] = Math.exp(top.keep! - T) * p;
  for (const k of subs) {
    const pk = Math.exp(top.build! - T) * Math.exp((lambda[k] * lowest[k]!.I) / lambda.build - Ib);
    for (const [o, p] of Object.entries(lowest[k]!.p)) out[o] = pk * p;
  }
  return out;
}

/** Net homes one decision adds: replacement on an occupied lot removes the existing home; ADU and lot split keep it. */
export function netHomes(o: OptionId, cell: Cell, units: number): number {
  if (o === "do_nothing" || o === "rehab") return 0;
  if (o === "adu" || o === "lot_split") return units;
  return cell.existing === "vacant" ? units : units - 1;
}

/** A per-draw cap: when the total exceeds the cap, every component is scaled by cap ÷ total (no reallocation). */
export function capScale(total: number, cap: number): number {
  return total > cap && total > 0 ? Math.max(0, cap) / total : 1;
}

/** The q-quantile of year-over-year growth in a county's 1-4 unit permits, by size class of the prior year. Rows must
 *  already exclude sealed county-years, the locked set and masked states. Growth needs a prior year of at least minPrior
 *  units, so a county going from 1 to 5 permits does not set the limit. */
export function growthQuantiles(rows: { geoid: string; year: number; u: number }[], classOf: (prior: number) => string, q: number, minPrior = 10): Record<string, { q: number; n: number }> {
  const by = new Map<string, Map<number, number>>();
  for (const r of rows) { if (!by.has(r.geoid)) by.set(r.geoid, new Map()); by.get(r.geoid)!.set(r.year, r.u); }
  const g: Record<string, number[]> = {};
  for (const ys of by.values()) for (const [y, u] of ys) {
    const p = ys.get(y - 1);
    if (p === undefined || p < minPrior) continue;
    (g[classOf(p)] ??= []).push(u / p - 1);
  }
  return Object.fromEntries(Object.entries(g).map(([k, xs]) => {
    const s = xs.sort((a, b) => a - b), i = (s.length - 1) * q, lo = Math.floor(i), hi = Math.ceil(i);
    return [k, { q: s[lo]! + (s[hi]! - s[lo]!) * (i - lo), n: s.length }];
  }));
}
