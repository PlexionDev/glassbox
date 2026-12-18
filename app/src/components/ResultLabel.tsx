/**
 * The plain label a result carries before its number (Paul's rulings of 2026-12-10; lib/resultLabels.ts): for missing
 * middle, fees, parking and transit, why it is a scenario and not a headline; for ADU results, "likely high" with the
 * held-back test's own figures. Render it before any figure of the result.
 * Search lane (round 5 judges: on a phone the five-sentence ADU label pushed the number below the first screen): the
 * "likely high" label's first sentence always shows; on a narrow screen the rest waits behind a "Why?" button that
 * opens it in place. The words are the ruling's, unchanged and all in the page (print and wide screens show them all).
 */
import { useId, useState, type ReactNode } from "react";
import { splitLabel, type ResultLabel as Label } from "../../lib/resultLabels.ts";
import { HeldOutLine } from "./workspace/RangeContext.tsx";

/** more (r6fix, D-557): a line that belongs with the label (the ADU track-record line), shown after it on a wide screen and
 * behind the same "Why?" tap on a narrow one. */
export function ResultLabel({ label, className, more }: { label: Label | null; className?: string; more?: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!label) return null;
  const [lead, rest] = label.kind === "likely_high" ? splitLabel(label.text) : [label.text, ""];
  // r6fix (D-557): an ADU "likely high" label carries the plain track-record line, behind the same "Why?" tap on a phone
  more ??= label.kind === "likely_high" && label.mechanism === "adu" ? <HeldOutLine inline /> : undefined;
  return (
    <p className={`result-label result-label-${label.kind}${className ? ` ${className}` : ""}`} data-result-label={label.kind} data-mechanism={label.mechanism} data-open={rest ? String(open) : undefined}>
      {label.kind === "demoted" && <strong>Read first: </strong>}{lead}
      {!rest && more ? <>{" "}{more}</> : null}
      {rest && <>{" "}<span className="result-label-rest" id={`rl-${id}`}>{rest}{more ? <>{" "}{more}</> : null}</span>{" "}
        <button type="button" className="result-label-why" aria-expanded={open} aria-controls={`rl-${id}`} onClick={() => setOpen((o) => !o)}>{open ? "Hide" : "Why?"}</button></>}
    </p>
  );
}
