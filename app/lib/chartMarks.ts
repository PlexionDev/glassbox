/**
 * Mark classes for the results charts (app/src/components/workspace/Charts.tsx), kept here so they can be tested
 * without the components.
 *
 * What: insideClass() gives an accuracy row's mark its colour class from the published flag for whether the actual
 *       outcome fell inside the 80% range: inside, outside, or neutral when the record has no flag. A chart colours a
 *       mark by that flag, never by the row's verdict (a blind test can fail its check with the outcome inside its range).
 * Inputs/outputs: plain values; no I/O.
 */
export const insideClass = (inside: boolean | null | undefined, fallback = ""): string =>
  inside === true ? "ws-acc-in" : inside === false ? "ws-acc-out" : inside === null ? "ws-acc-na" : fallback;

/** D-429: a chart's lower scale end: the next nice number below the lowest value, or zero when nothing is below zero. */
export function scaleFloor(min: number): number {
  if (!(min < 0)) return 0;
  const v = -min, p = 10 ** Math.floor(Math.log10(Math.max(1, v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return -m * p;
  return -10 * p;
}

/** D-429: the source of a chart, shown on the card under it (file or run, without the pointer); the exact pointers on hover. */
export function sourceShort(src: string): string {
  return src.replace(/#.*$/, "").replace(/^(\S+?\.json),.*$/, "$1").replace(/, \/.*$/, "").trim();
}
