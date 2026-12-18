/**
 * Which results may lead, and the plain label each result carries before any number (Paul's rulings of 2026-12-10,
 * after the judging panel; recorded in the D-480 row).
 *
 * What: pure label data and rules, for every surface (guided answer, comparison, workspace, the map page, documents,
 *       deck data):
 *         1. Missing middle, the fee response, parking and transit leave the headline slot and every ranking of effects.
 *            They stay fully shown as scenarios (change against the baseline, drivers, sensitivity, limits), each with
 *            its plain label first, before the number. The labels are Paul's wording.
 *         2. The ADU bills lead, with a "likely high" label from the held-back ADU test: actual permits came in at about
 *            0.69 times the estimate, inside the registered band. The ratio and band are read from the committed,
 *            published test record (validation/calibration_card.json locked_test_set.adu_uptake, as copied into
 *            bundles/accuracy.json), never typed here and never read from a sealed file.
 *         4. Transit is never ranked as the largest effect, anywhere.
 *       app/display_rules.json result_labels publishes the same data for the pipeline and the other lanes;
 *       tests/app/result-labels.test.ts holds the two in step and enforces the rules.
 * Inputs/outputs: plain values; no I/O.
 */
import type { Choice } from "./answers.ts";

/** The four results that leave the headline and every ranking (rule 1), by kind of reform. */
export const DEMOTED = ["missing_middle", "fees", "parking", "tod"] as const;
export type Demoted = (typeof DEMOTED)[number];

/**
 * Rule 1's labels. Missing middle is Paul's sentence verbatim; fees and transit contain his quoted words verbatim. Parking
 * carries only "no past reform to test against": the study clause is about transit, and Paul has not confirmed the parking
 * wording (coordinator, 2026-12-10). The same text is each mechanism's headline_caution in app/display_rules.json
 * (confidence.validation.mechanisms), which the bundle build copies into every result of that kind.
 */
export const RESULT_LABELS: Record<Demoted, string> = {
  missing_middle: "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.",
  fees: "Shown as a scenario only: the model's response to a fee cut fails its check against published studies.",
  parking: "Shown as a scenario only: no past reform to test against.",
  tod: "Shown as a scenario only: no past reform to test against; the one direct US study found no effect.",
};
/** The words each label must contain (Paul's quoted wording). */
export const REQUIRED_WORDS: Record<Demoted, string> = {
  missing_middle: RESULT_LABELS.missing_middle,
  fees: "fails its check against published studies",
  parking: "no past reform to test against",
  tod: "no past reform to test against; the one direct US study found no effect",
};
/** Said beside a demoted result's figure, so it reads as a scenario, not a headline. */
export const SCENARIO_NOTE = "A scenario, not a headline result: its change against current law, drivers, sensitivity and limits are all shown.";

type Kind = Pick<Choice, "mechanism">;
/** A stored caution that only repeats the result's label (once the bundles carry the labels): shown once, as the label. */
export const repeatsLabel = (caution: string | null | undefined, label: ResultLabel | null): boolean => !!caution && !!label && caution.trim() === label.text;
export const isDemoted = (c: Kind): boolean => (DEMOTED as readonly string[]).includes(c.mechanism);
/** May this result take a headline slot (the lead answer, a hero figure, a "biggest effect" line)? */
export const headlineEligible = (c: Kind & Partial<Pick<Choice, "not_available">>): boolean => !isDemoted(c) && !c.not_available;

/** The held-back ADU test as the committed record states it, parsed from its own text (no figure typed here). */
export interface LockedAdu { ratio: string; low: string; high: string; cite: string }
const RATIO = /observed\s*÷\s*estimated\s+(\d+(?:\.\d+)?)/;
const BAND = /within \[(\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?)\]/;
/** From bundles/accuracy.json (item "locked_adu", copied from validation/calibration_card.json); null when absent. */
export function lockedAdu(acc: { source?: { path: string }; items: { id?: string; ptr?: string; value?: unknown }[] } | null | undefined): LockedAdu | null {
  const it = acc?.items.find((x) => x.id === "locked_adu");
  const v = it?.value as { result?: string; rule?: string } | undefined;
  const r = v?.result ? RATIO.exec(v.result) : null;
  const b = v?.rule ? BAND.exec(v.rule) : null;
  if (!r || !b) return null;
  return { ratio: Number(r[1]).toFixed(2), low: b[1]!, high: b[2]!, cite: `${acc?.source?.path ?? "validation/calibration_card.json"}#${it?.ptr ?? ""}` };
}
/**
 * The test record's verdict on reform effects, said beside every ADU headline with the 0.69 (lane f6/headline, after the
 * second judging round): the scorecard's fresh reform cases (app/scripts/build-scorecard.ts FRESH, each checked to carry
 * its committed Fail) are the only reform cases forecast before their outcome was known, and none has passed. The ADU
 * figure itself is not adjusted by the 0.69 (that would tune to a seen result). tests/app/headline-honesty.test.ts shows
 * this line only while the scorecard says so.
 */
export const REFORM_TEST_LINE = "No reform case forecast before its outcome was known has passed yet (test record).";
/** Rule 2's label for ADU results, with the test's own figures; without the record, the words alone. */
export function aduLikelyHigh(l: LockedAdu | null): string {
  return l
    ? `Likely high: in the held-back ADU test, actual permits came in at about ${l.ratio} times the estimate, inside the registered band of ${l.low} to ${l.high}. ${REFORM_TEST_LINE} This check was scored once on an earlier model version; the current figures were not rescored.`
    : `Likely high: in the held-back ADU test, actual permits came in below the estimate, inside the registered band. ${REFORM_TEST_LINE} This check was scored once on an earlier model version; the current figures were not rescored.`;
}

/** The label a result carries before its number: a demoted result's (rule 1) or the ADU "likely high" (rule 2). */
export interface ResultLabel { kind: "demoted" | "likely_high"; mechanism: string; text: string }
export function resultLabel(c: Kind, adu: LockedAdu | null = null): ResultLabel | null {
  if (isDemoted(c)) return { kind: "demoted", mechanism: c.mechanism, text: RESULT_LABELS[c.mechanism as Demoted] };
  if (c.mechanism === "adu") return { kind: "likely_high", mechanism: "adu", text: aduLikelyHigh(adu) };
  return null;
}

/**
 * A ranking of effects, largest first: demoted results are left out (rule 1), so transit can never be ranked first
 * (rule 4, checked again here in case the demoted list ever changes). Results with no figure go last.
 */
export function rankEffects<T>(items: T[], kind: (t: T) => Kind, value: (t: T) => number | null): T[] {
  const out = items.filter((t) => !isDemoted(kind(t)))
    .sort((a, b) => (value(b) ?? -Infinity) - (value(a) ?? -Infinity));
  if (out.length && kind(out[0]!).mechanism === "tod") throw new Error("transit is never ranked as the largest effect");
  return out;
}

/** The result that leads a state's answers: its first ADU bill, else its first headline-eligible result. */
export function leadChoice<T extends Kind & Pick<Choice, "kind"> & Partial<Pick<Choice, "not_available">>>(choices: T[]): T | null {
  return choices.find((c) => c.mechanism === "adu" && c.kind === "bill" && headlineEligible(c)) ?? choices.find(headlineEligible) ?? null;
}

/** Search lane: a label's first sentence and the rest (a stop followed by a space and a capital, so "0.69" does not
 *  split). ResultLabel.tsx shows the first and, on a narrow screen, keeps the rest behind "Why?"; the words are unchanged. */
/**
 * r7fix (judging panel round 7: the law note, "likely high" and the track record stacked above the number): a state ADU
 * law the run does not take into account (build-bundles alreadyLaw, not credited) is folded into the "likely high"
 * label. overstates: the note's second sentence, naming the state's law in place of "that law", shown beside the label's
 * first sentence; law: the note's first sentence (the law and its citation), behind the label's "Why?" with the rest.
 * Null for any other note (New Hampshire's credited law keeps its own line first).
 */
const NOT_TAKEN = /^Read this first: (.+)\. (This figure does not take (that law|those laws) into account, so it (?:likely overstates|may overstate) the homes this reform would add in (.+)\.)$/;
export function foldedLaw(note: string | null | undefined): { law: string; overstates: string } | null {
  const m = NOT_TAKEN.exec(note ?? "");
  if (!m) return null;
  return { law: `${m[1]}.`, overstates: m[2]!.replace(m[3]!, `${m[4]}'s ADU ${m[3] === "those laws" ? "laws" : "law"}`) };
}
export function splitLabel(text: string): [string, string] {
  const m = /^(.+?\.)\s+(?=[A-Z])([\s\S]+)$/.exec(text);
  return m ? [m[1]!, m[2]!] : [text, ""];
}
