/**
 * "What a reporter will ask" (lane f7/handon; senator item 4): under each result, three to five short questions a member
 * is likely to get, each answered in two sentences at most, in plain words drawn from what the result shows
 * (lib/handOn.ts reporterQuestions). No percentile, run ID or limit number. Closed by default (coordinator ruling), so the
 * cards stay uncluttered; the heading names what opens.
 */
import { reporterQuestions, type ShareInput } from "../../lib/handOn.ts";

export function ReporterQuestions({ input, className }: { input: Omit<ShareInput, "made" | "link">; className?: string }) {
  const qs = reporterQuestions(input);
  if (!qs.length) return null;
  return (
    <details className={`reporter-qs${className ? ` ${className}` : ""}`} data-reporter-questions={qs.length}>
      <summary className="reporter-qs-title">What a reporter will ask ({qs.length} {qs.length === 1 ? "question" : "questions"})</summary>
      <dl>
        {qs.map((x) => <div key={x.q} className="reporter-qa"><dt>{x.q}</dt><dd>{x.a}</dd></div>)}
      </dl>
    </details>
  );
}
