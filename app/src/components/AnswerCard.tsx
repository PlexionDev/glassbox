/** The guided answer: one sentence with range, odds and confidence, a "why" line, separate lines, limits and reproduce. */
import type { AnswersFile, Choice, Economy, MathStep, Part, Quant } from "../../lib/answers.ts";
import { answerParts, confidenceSentence, oddsSentence, reproduceLine, whyLine } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";

export type OpenMath = (choice: Choice, label: string, value: string, extra?: { title: string; steps: MathStep[] }) => void;

export function Parts({ parts, choice, onShowMath, extra }: { parts: Part[]; choice: Choice; onShowMath: OpenMath; extra?: { title: string; steps: MathStep[] } }) {
  return (
    <>
      {parts.map((p, i) =>
        typeof p === "string" ? <span key={i}>{p}</span> : (
          <button key={i} type="button" className="figure-link" onClick={() => onShowMath(choice, p.label, p.figure, extra)} aria-label={`${p.figure}, ${p.label}: show the math`}>{p.figure}</button>
        ),
      )}
    </>
  );
}

export function RangeText({ q, choice, what, onShowMath, steps }: { q: Quant; choice: Choice; what: string; onShowMath: OpenMath; steps?: MathStep[] }) {
  return (
    <Parts choice={choice} onShowMath={onShowMath} extra={steps?.length ? { title: `This figure: ${what}`, steps } : undefined} parts={[
      "80% range ", { figure: formatCount(q.p10), label: `low end of the 80% range, ${what}` }, " to ", { figure: formatCount(q.p90), label: `high end of the 80% range, ${what}` },
      ", median ", { figure: formatCount(q.p50), label: `median, ${what}` },
    ]} />
  );
}

export function AnswerCard({ answers, choice, economy, onShowMath }: { answers: AnswersFile; choice: Choice; economy: Economy; onShowMath: OpenMath }) {
  const parts = answerParts(answers, choice, economy);
  const run = answers.runs[choice.run]!;
  if (!parts) return <p className="notice">No result for {choice.label} under this economy in the run.</p>;
  const r = choice.conditions[economy]!;
  const mh = answers.context.manufactured_placed_five_year;
  const why = whyLine(choice);
  return (
    <section className="answer" aria-labelledby="answer-title">
      <h2 id="answer-title">{answers.state}: {choice.label}</h2>
      <p className="answer-sentence" aria-live="polite"><Parts parts={parts} choice={choice} onShowMath={onShowMath} /></p>
      <p className="answer-line">{oddsSentence(choice, economy)}</p>
      <p className="answer-line">{confidenceSentence(choice, economy)} <span className="text-small">(Display rule: up to 1.5 times is higher, up to 3 times medium, above 3 low.)</span></p>
      {why && <p className="answer-why">{why}</p>}
      {choice.cost_only && <p className="text-note">Cost-only headline: counts homes that pencil because of the cost saving; the site-feasibility effect is reported on its own line below and not added.</p>}

      {choice.separate_lines.map((l) => (
        <p key={l.id} className="separate-line">
          <strong>Separate line, not added above: {l.label}.</strong> <RangeText q={l.five_year} choice={choice} what={l.label} onShowMath={onShowMath} steps={l.steps} />. <span className="text-small">{l.note}</span>
        </p>
      ))}
      {mh && (
        <p className="separate-line">
          <strong>Separate line, not added above: manufactured homes placed {answers.forecast_years[0]}–{answers.forecast_years[answers.forecast_years.length - 1]} under current law.</strong>{" "}
          <RangeText q={mh} choice={choice} what="manufactured homes placed, current law" onShowMath={onShowMath} steps={answers.context.manufactured_steps} />. <span className="text-small">{answers.context.manufactured_note}</span>
        </p>
      )}
      <p className="text-note">Current law (the baseline) for comparison: <RangeText q={r.baseline_five_year} choice={choice} what="homes likely permitted under current law" onShowMath={onShowMath} /> homes permitted over the same years.</p>

      {choice.literature && (
        <div className="literature-benchmark" role="note" aria-label="Literature benchmark">
          <p><span className="badge">literature benchmark</span> Rents and home values, not measured by Glassbox.</p>
          {choice.literature.status === "estimated" && choice.literature.rent_change_pct ? (
            <p className="text-note">Applying published elasticities to these added homes: rents change by an 80% range of {choice.literature.rent_change_pct.p10}% to {choice.literature.rent_change_pct.p90}%, median {choice.literature.rent_change_pct.p50}%{choice.literature.value_change_pct ? `; home values ${choice.literature.value_change_pct.p10}% to ${choice.literature.value_change_pct.p90}%, median ${choice.literature.value_change_pct.p50}%` : ""}, relative to current law. {choice.literature.reading}</p>
          ) : (
            <p className="text-note">Not estimated. {choice.literature.reason}</p>
          )}
        </div>
      )}

      <details>
        <summary>Limits</summary>
        <ul className="limits-list">
          {answers.limits.map((l) => <li key={l}>{l}</li>)}
          {choice.limits.map((l) => <li key={l} className="text-note">{l}</li>)}
        </ul>
      </details>
      <div className="answer-actions">
        <button type="button" className="button button-primary" onClick={() => onShowMath(choice, "median (P50)", formatCount(r.five_year.p50))}>Show the math</button>
        <a className="button" href="#assumptions-title">Change an assumption</a>
      </div>
      <p className="reproduce-line">Reproduce: {reproduceLine(run)} <span className="mono">(model code {run.model_code_sha256})</span>.</p>
    </section>
  );
}
