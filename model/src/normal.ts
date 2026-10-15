/**
 * Standard normal distribution function Φ(x).
 *
 * What:   P(Z ≤ x) for a standard normal Z.
 * Why:    P_pencil treats project returns within a county as log-normally
 *         spread around the prototype's yield; Φ turns that into a share.
 * Method: Abramowitz & Stegun (1964) formula 26.2.17, absolute error < 7.5e-8.
 */
export function normalCdf(x: number): number {
  if (x === Infinity) return 1;
  if (x === -Infinity) return 0;
  const t = 1 / (1 + 0.2316419 * Math.abs(x));
  const poly = t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  const tail = (Math.exp(-0.5 * x * x) / Math.sqrt(2 * Math.PI)) * poly;
  return x >= 0 ? 1 - tail : tail;
}
