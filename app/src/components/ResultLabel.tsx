/**
 * The plain label a result carries before its number (Paul's rulings of 2026-12-10; lib/resultLabels.ts): for missing
 * middle, fees, parking and transit, why it is a scenario and not a headline; for ADU results, "likely high" with the
 * held-back test's own figures. Render it before any figure of the result.
 * Search lane (round 5 judges: on a phone the five-sentence ADU label pushed the number below the first screen): the
 * "likely high" label's first sentence always shows; on a narrow screen the rest waits behind a "Why?" button that
 * opens it in place. The words are the ruling's, unchanged and all in the page (print and wide screens show them all).
 */
import { useId, useState, type ReactNode } from "react";
import { foldedLaw, splitLabel, type ResultLabel as Label } from "../../lib/resultLabels.ts";
import { HeldOutLine } from "./workspace/RangeContext.tsx";

/** r7fix (judging panel round 7): a label that carries the held-out track-record line; the card's own three lines then
 * leave out their older track line (the past reforms the ADU rule was tuned on), so a card gives one track record. */
export const carriesHeldOut = (label: Label | null | undefined): boolean => label?.kind === "likely_high" && label.mechanism === "adu";
/** more (r6fix, D-557): a line that belongs with the label (the ADU track-record line), shown after it on a wide screen and
 * behind the same "Why?" tap on a narrow one. */
/** law (r7fix): the card's "already state law" note (answers.json already_law). Where the run does not take that law into
 * account (resultLabels foldedLaw), it is folded into this label: the overstatement beside the first sentence, the law
 * and its citation behind "Why?" with the rest, on every width. Callers then leave out their own law line (lawFolds). */
export const lawFolds = (label: Label | null | undefined, law: string | null | undefined): boolean => label?.kind === "likely_high" && !!foldedLaw(law);
export function ResultLabel({ label, className, more, law }: { label: Label | null; className?: string; more?: ReactNode; law?: string | null }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!label) return null;
  const [lead, rest] = label.kind === "likely_high" ? splitLabel(label.text) : [label.text, ""];
  const fold = label.kind === "likely_high" ? foldedLaw(law) : null;
  // r6fix (D-557): an ADU "likely high" label carries the plain track-record line, behind the same "Why?" tap on a phone
  more ??= label.kind === "likely_high" && label.mechanism === "adu" ? <HeldOutLine inline /> : undefined;
  return (
    <p className={`result-label result-label-${label.kind}${className ? ` ${className}` : ""}`} data-result-label={label.kind} data-mechanism={label.mechanism} data-open={rest ? String(open) : undefined}
      data-fold={fold ? "1" : undefined} data-already-law={fold ? "1" : undefined}>
      {label.kind === "demoted" && <strong>Read first: </strong>}{lead}
      {fold && <>{" "}<span className="result-label-law" data-overstates="1">{fold.overstates}</span></>}
      {!rest && more ? <>{" "}{more}</> : null}
      {rest && <>{" "}<span className="result-label-rest" id={`rl-${id}`}>{rest}{more ? <>{" "}{more}</> : null}{fold ? <>{" "}<span className="result-label-more" data-law-cited="1">{fold.law}</span></> : null}</span>{" "}
        <button type="button" className="result-label-why" aria-expanded={open} aria-controls={`rl-${id}`} onClick={() => setOpen((o) => !o)}>{open ? "Hide" : "Why?"}</button></>}
    </p>
  );
}
