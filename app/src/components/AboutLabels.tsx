/**
 * "About these labels": the odds and confidence display rules (app/display_rules.json, D-174) printed from the
 * bundle, with the cutoffs, and, for the chosen result, each input's grade and why.
 */
import { plainCodes } from "../../lib/plain.ts";
import { confidenceLabel, showsOdds, thresholdText, type AnswersFile, type Choice, type Economy } from "../../lib/answers.ts";

export function AboutLabels({ answers, choice, economy }: { answers: AnswersFile; choice?: Choice; economy?: Economy }) {
  const r = answers.display_rules;
  const c = r.confidence;
  const k = choice && economy ? confidenceLabel(answers, choice, economy) : null;
  const t = choice && economy && showsOdds(choice) ? thresholdText(answers, choice, economy) : null;
  return (
    <details className="panel about-labels" id="about-labels">
      <summary>About these labels</summary>
      <p className="text-note">These are display rules, not model outputs: they read the run's own percentiles, the State Data Availability Ledger and the committed validation results, and change no number (app/display_rules.json).</p>
      <h3>Odds</h3>
      <dl className="def-list">
        <dt>{r.odds.any.label}</dt><dd>{capitalise(r.odds.any.plain)}.</dd>
        <dt>{r.odds.meaningful.label}</dt><dd>The chance of {r.odds.meaningful.plain}.{t && <> For this result: {t}.</>} {r.odds.meaningful.why}</dd>
      </dl>
      <p className="text-note">{r.odds.reading} Odds are shown only for results whose method was back-tested on past reforms; other results show their range alone.</p>
      <h3>Confidence: high, medium or low</h3>
      <p>{c.combine_plain}</p>
      <div className="table-wrap">
        <table className="data-table">
          <caption>Cutoffs for each input</caption>
          <thead><tr><th scope="col">Input</th><th scope="col">What it measures</th><th scope="col">High</th><th scope="col">Medium</th><th scope="col">Low</th></tr></thead>
          <tbody>
            <tr>
              <th scope="row">{c.range.label}</th><td>{capitalise(c.range.plain)}</td>
              <td>up to {c.range.high_max_ratio} times</td><td>above {c.range.high_max_ratio}, up to {c.range.medium_max_ratio} times</td><td>above {c.range.medium_max_ratio} times, or a low end at or below zero</td>
            </tr>
            <tr>
              <th scope="row">{c.data.label}</th><td>{capitalise(c.data.plain)}</td>
              <td>tier {tiers(c.data.ledger_grade, "high")}; and, for {c.data.eligible_lot_mechanisms.map((m) => c.validation.mechanisms[m]?.label ?? m).join(", ")}, at least {pct(c.data.place.high_min_share_high)} of counties at high confidence</td>
              <td>tier {tiers(c.data.ledger_grade, "medium")}; or at least {pct(c.data.place.medium_min_share_high_or_medium)} of counties at high or medium confidence</td>
              <td>tier {tiers(c.data.ledger_grade, "low")}; or fewer counties than that</td>
            </tr>
            <tr>
              <th scope="row">{c.validation.label}</th><td>{capitalise(c.validation.plain)}</td>
              <td>{capitalise(plainCodes(c.validation.rules.high))}</td><td>{capitalise(plainCodes(c.validation.rules.medium))}</td><td>{capitalise(plainCodes(c.validation.rules.low))}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {k && choice && (
        <>
          <h3>This result: {k.level}</h3>
          <ul className="limits-list">
            {k.inputs.map((x) => <li key={x.input}><strong>{x.label}: {x.grade}.</strong> {capitalise(plainCodes(x.reason).replace(/\.$/, ""))}.</li>)}
          </ul>
          <p className="text-note">State data tier used: {answers.data_tier} ({c.data.ledger_file}).</p>
        </>
      )}
    </details>
  );
}

function tiers(g: Record<string, string>, level: string): string {
  return Object.entries(g).filter(([, v]) => v === level).map(([k]) => k).join(" or ") || "none";
}
function pct(x: number): string {
  return `${Math.round(x * 100)}%`;
}
function capitalise(s: string): string {
  return s ? s[0]!.toUpperCase() + s.slice(1) : s;
}
