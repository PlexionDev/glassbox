/**
 * Which calibration rows may set a scored origin's range widths (G0 item 4, D-206, E-157). A row from origin o has its
 * five-year outcome window o+1 .. o+H.
 *   all              every row (in-sample widths)
 *   non-overlapping  rows whose window does not overlap the scored origin's (the E-058 --loo pool; LATER origins
 *                    allowed, so an early origin's widths can rest on outcomes after it)
 *   rolling          rows whose window ended by the scored origin (o + H <= origin): only outcomes observed by then
 */
export type PoolMode = "all" | "non-overlapping" | "rolling";

export function calibrationPoolKeeps(rowOrigin: number, origin: number, H: number, mode: PoolMode): boolean {
  if (mode === "all") return true;
  if (mode === "rolling") return rowOrigin + H <= origin;
  return rowOrigin !== origin && Math.abs(rowOrigin - origin) >= H;
}
