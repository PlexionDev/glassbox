/**
 * W6 for the optional lever scenarios (D-222; freeze audit item 8): every lever a run includes reports rent and price
 * as "not estimated", with the reason recorded in assumptions/reporting/rent_price.yaml (lever_evidence).
 *
 * What:   leverRentPrice(present, table) returns one entry per lever block present in the run.
 * Why:    W6 is fixed when every scenario shows a rent/price effect or an explicit "not estimated" with its reason;
 *         the lever scenarios previously carried a single unspecific note.
 * Inputs: the lever blocks in the run; the lever_evidence table. Output: entries for the run's rent_price_effects
 *         block (report only: the block feeds nothing back, cli/golden-lib.ts REPORT_ONLY).
 */
export interface LeverEvidence { status: string; reason: string }

export const LEVER_BLOCKS = ["min_lot_size_scenario", "commercial_by_right_scenario", "lot_size_cap_scenario", "approval_clock_scenario",
  "single_stair_scenario", "manufactured_housing_scenario", "office_conversion_scenario"] as const;

export function leverRentPrice(present: string[], table: Record<string, LeverEvidence> | undefined): { scenario: string; status: "not estimated"; reason: string }[] {
  return present.map((block) => {
    const e = table?.[block];
    if (!e || e.status !== "not_estimated" || !e.reason?.trim()) throw new Error(`rent_price.yaml lever_evidence: no reviewed "not estimated" entry for ${block}`);
    return { scenario: block, status: "not estimated" as const, reason: e.reason.trim() };
  });
}
