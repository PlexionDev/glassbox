/**
 * Turbocharger T4 (docs/TURBO-BUILD.md §6): gap tables and the missing-middle waterfall, on the adopted T1 option economics
 * (turbo/src/options.ts) and T2 zoning categories (turbo/src/choice.ts) only. Explanation only: nothing is adopted, nothing
 * is read by production.
 *
 * The developer-choice step is NOT applied. T3 (E-174) and T3b (E-178) failed and the nested-logit shares are shelved as a
 * disclosed diagnostic (docs/TURBO-T3-DIAGNOSIS.md), so no share, spread or nest scale is used here. The winner is the
 * memo's best-option diagnostic (docs/TURBO-T0-DESIGN.md §1(a): "(a) is a diagnostic in the gap tables (T4)"): the option
 * with the highest margin m = ln(R / H) in one draw.
 *
 * Gap table: each choice option's return R, hurdle H and margin m, and the winner under two option sets: every option not
 *   forbidden on a single-family lot (category 1: 5+ units, memo §5), and only the options by right on every single-family
 *   lot (keep, rehab, a new single-family home for sale or for rent).
 * Waterfall: the fourplex's margin against the best alternative (the winner with the fourplex left out), split by cause.
 *   Each cause is one change to the fourplex's own inputs, made cumulatively in a fixed order, toward a single-family or
 *   duplex reference; its contribution is the change in the fourplex's margin. What is left after every cause is the
 *   remainder (rent per home, land per home and tenure). Contributions sum exactly to the gap in each draw.
 * Levers: each lever is an input change applied to every option (the winner is chosen again), and its contribution is
 *   the change in the gap.
 */

import { evaluate, type Cell, type CountyInputs, type DrawInputs, type OptionId } from "./options.ts";
import { CHOICE_OPTIONS, fixedCategory } from "./choice.ts";

/** Options never in a single-family lot's choice set (category 1 by default; no rezoning marker is measurable). */
export const NOT_FORBIDDEN: readonly OptionId[] = CHOICE_OPTIONS.filter((o) => fixedCategory(o)?.cat !== 1);
/** Options by right on every single-family lot (category 3 whatever the place). */
export const BY_RIGHT_EVERYWHERE: readonly OptionId[] = CHOICE_OPTIONS.filter((o) => fixedCategory(o)?.cat === 3);

export interface GapRow { option: OptionId; feasible: boolean; R: number | null; H: number; m: number | null }

/** Every choice option's R, H and m in one cell and draw. */
export function gapRows(cell: Cell, c: CountyInputs, d: DrawInputs): GapRow[] {
  return CHOICE_OPTIONS.map((o) => { const r = evaluate(o, cell, c, d); return { option: o, feasible: r.feasible, R: r.R, H: r.H, m: r.feasible ? r.m : null }; });
}

/** The best-option diagnostic (memo §1(a)): the highest margin among the given options. Do nothing has m = 0 and is
 *  always feasible, so a winner always exists when it is in the set. Ties go to the earlier option in CHOICE_OPTIONS. */
export function winner(rows: GapRow[], among: readonly OptionId[]): { option: OptionId; m: number } {
  let best: { option: OptionId; m: number } | null = null;
  for (const r of rows) if (among.includes(r.option) && r.m !== null && (best === null || r.m > best.m)) best = { option: r.option, m: r.m };
  if (!best) throw new Error("no option with a margin in the set");
  return best;
}

export const CAUSES = ["exit_premium", "code_cost_jump", "per_unit_fees", "parking", "approval_risk", "financing_time", "remainder"] as const;
export type Cause = (typeof CAUSES)[number];

/** One cause's change to the fourplex's inputs (cumulative, in CAUSES order). approval_risk changes nothing: T1 gives every
 *  option the same approval time, and T2 has no evidence-based denial odds, so the fourplex carries no extra approval cost. */
const STEP: Record<Exclude<Cause, "remainder">, (c: CountyInputs, d: DrawInputs) => [CountyInputs, DrawInputs]> = {
  exit_premium: (c, d) => [c, { ...d, premium: { ...d.premium, u2_4: d.premium.sf_rent } }],      // a single-family rental's premium
  code_cost_jump: (c, d) => [{ ...c, hardPerUnit: { ...c.hardPerUnit, u34: c.hardPerUnit.u2 } }, d], // a duplex's cost per home (residential code)
  per_unit_fees: (c, d) => [{ ...c, feePerUnit: c.feePerUnit / 4 }, d],                              // one home's fees for the lot, as a house pays
  parking: (c, d) => [c, { ...d, parkingPerUnit: 0 }],                                              // a single-family home carries no parking line
  approval_risk: (c, d) => [c, d],
  financing_time: (c, d) => [c, { ...d, months: { ...d.months, u2_4: d.months.sf } }],              // a house's construction months
};

export interface Waterfall { alternative: OptionId; gap: number; contributions: Record<Cause, number> }

/** The fourplex's shortfall against the best alternative (gap = m_alt − m_fourplex; negative when the fourplex wins), split
 *  by cause. Null where the fourplex is infeasible or has no margin at the start or at any step. */
export function fourplexWaterfall(cell: Cell, c: CountyInputs, d: DrawInputs): Waterfall | null {
  const rows = gapRows(cell, c, d);
  const alt = winner(rows, NOT_FORBIDDEN.filter((o) => o !== "fourplex"));
  let m = rows.find((r) => r.option === "fourplex")!.m;
  if (m === null) return null;
  const gap = alt.m - m;
  const contributions = {} as Record<Cause, number>;
  let cc = c, dd = d;
  for (const cause of CAUSES) {
    if (cause === "remainder") { contributions.remainder = alt.m - m; break; }
    [cc, dd] = STEP[cause](cc, dd);
    const next = evaluate("fourplex", cell, cc, dd).m;
    if (next === null) return null;
    contributions[cause] = next - m; // how much of the shortfall this cause accounts for
    m = next;
  }
  return { alternative: alt.option, gap, contributions };
}

/** Levers as input changes applied to every option (TURBO-BUILD §4). Each takes the draw's lever parameters. */
export interface LeverParams { parkingShareDropped: number; approvalTimeCut: number }
export const LEVERS = ["parking_minimums_removed", "fees_waived", "approval_time_cut", "property_tax_abatement"] as const;
export type Lever = (typeof LEVERS)[number];
export const LEVER_CHANGE: Record<Lever, (c: CountyInputs, d: DrawInputs, p: LeverParams) => [CountyInputs, DrawInputs]> = {
  parking_minimums_removed: (c, d, p) => [c, { ...d, parkingPerUnit: d.parkingPerUnit * (1 - p.parkingShareDropped) }],
  fees_waived: (c, d) => [{ ...c, feePerUnit: 0 }, d],
  approval_time_cut: (c, d, p) => [c, { ...d, approvalMonths: d.approvalMonths * (1 - p.approvalTimeCut) }],
  property_tax_abatement: (c, d) => [{ ...c, ptaxRate: Math.min(c.ptaxRate, d.ptaxReference) }, d],
};

/** The fourplex's gap to the best alternative after a set of levers (winner chosen again); null where it has no margin. */
export function gapAfter(levers: readonly Lever[], cell: Cell, c: CountyInputs, d: DrawInputs, p: LeverParams): number | null {
  let cc = c, dd = d;
  for (const l of levers) [cc, dd] = LEVER_CHANGE[l](cc, dd, p);
  const rows = gapRows(cell, cc, dd);
  const m = rows.find((r) => r.option === "fourplex")!.m;
  return m === null ? null : winner(rows, NOT_FORBIDDEN.filter((o) => o !== "fourplex")).m - m;
}
