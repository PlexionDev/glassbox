/**
 * Implied supply response to the fee cut (D-230): % more homes per 1% cut in development cost, statewide average costs.
 * One formula for the per-draw figure the run publishes (its median) and the central-input diagnostic.
 */
import { pencilAfterCostRatio } from "../model/index.ts";

export function impliedResponse(a: { valuation: number; feeBefore: number; cut: number; softCostShare: number; landShare: number; sharePencilingNow: number; sigma: number }): number {
  const costBefore = (a.valuation * (1 + a.softCostShare) + a.feeBefore) / (1 - a.landShare);
  const pctCostCut = (a.feeBefore * a.cut) / costBefore;
  const pctMore = pencilAfterCostRatio(a.sharePencilingNow, costBefore / (costBefore - a.feeBefore * a.cut), a.sigma) / a.sharePencilingNow - 1;
  return pctMore / pctCostCut;
}
