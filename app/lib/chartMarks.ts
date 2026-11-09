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
