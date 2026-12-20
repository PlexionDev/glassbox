/** Two equal-length periods, in counts of homes authorized in each area.
 * Worksheet values are separate from recorded model runs and their scores.
 */
export type AreaCounts = { reform: string; comparison: string };
export type Periods = { before: AreaCounts; after: AreaCounts };

export const example: Periods = {
  before: { reform: "1000", comparison: "1000" },
  after: { reform: "1400", comparison: "1250" },
};

export function permitCount(input: string): number | null {
  const clean = input.trim();
  if (!/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(clean)) return null;
  const n = Number(clean.replaceAll(",", ""));
  // Both the net gap and the implied count can be twice a single input.
  return Number.isSafeInteger(2 * n) ? n : null;
}

export function compareChanges({ before, after }: Periods) {
  const start = permitCount(before.reform);
  const end = permitCount(after.reform);
  const otherStart = permitCount(before.comparison);
  const otherEnd = permitCount(after.comparison);
  if (start === null || end === null || otherStart === null || otherEnd === null) return null;
  const reform = end - start;
  const comparison = otherEnd - otherStart;
  // A common absolute change is the assumption being explored. Do not truncate
  // negative values. They can signal an implausible comparison.
  return { reform, comparison, withoutReform: start + comparison, gap: reform - comparison };
}
