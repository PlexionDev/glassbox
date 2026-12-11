/**
 * The plain label a result carries before its number (Paul's rulings of 2026-12-10; lib/resultLabels.ts): for missing
 * middle, fees, parking and transit, why it is a scenario and not a headline; for ADU results, "likely high" with the
 * held-back test's own figures. Render it before any figure of the result.
 */
import type { ResultLabel as Label } from "../../lib/resultLabels.ts";

export function ResultLabel({ label, className }: { label: Label | null; className?: string }) {
  if (!label) return null;
  return (
    <p className={`result-label result-label-${label.kind}${className ? ` ${className}` : ""}`} data-result-label={label.kind} data-mechanism={label.mechanism}>
      {label.kind === "demoted" && <strong>Read first: </strong>}{label.text}
    </p>
  );
}
