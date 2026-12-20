/** Two equal-length periods, in counts of homes authorized in each area.
 * Worksheet values are separate from recorded model runs and their scores.
 */
export type AreaCounts = { reform: string; comparison: string };
export type Periods = { before: AreaCounts; after: AreaCounts };

type ScorePair = { score: number; baseline_score: number };
export const TIE_RULE = "Score differences below 1% of the no-effect score count as ties.";

// Presentation only. Keep the source scores and their exact ordering intact.
export function reformOutcome({ score, baseline_score }: ScorePair): "win" | "tie" | "loss" {
  if (score === baseline_score || Math.abs(score - baseline_score) * 100 < baseline_score) return "tie";
  return score < baseline_score ? "win" : "loss";
}

export function reformTally(cases: readonly ScorePair[]) {
  const tally = { n: cases.length, wins: 0, ties: 0, losses: 0 };
  for (const row of cases) {
    const outcome = reformOutcome(row);
    if (outcome === "win") tally.wins++;
    else if (outcome === "loss") tally.losses++;
    else tally.ties++;
  }
  return tally;
}

export function reformRecord(cases: readonly ScorePair[]): string {
  const { wins, ties, losses } = reformTally(cases);
  return [wins + (wins === 1 ? " win" : " wins"), losses + (losses === 1 ? " loss" : " losses")].join(", ")
    + " and " + ties + (ties === 1 ? " tie" : " ties");
}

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
