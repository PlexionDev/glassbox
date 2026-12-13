/**
 * "About these labels": the odds rules (app/display_rules.json, D-174) printed from the bundle, and the wording rules of
 * the three lines that say what is known about a result (range, data, track record; D-480, which replaced the single
 * high, medium or low label), with, for the chosen result, its three lines and what they rest on.
 */
import { plainCodes } from "../../lib/plain.ts";
import { ROUNDING_RULE } from "../../lib/stats.ts";
import { showsOdds, thresholdText, type AnswersFile, type Choice, type Economy } from "../../lib/answers.ts";
import { FACT_LABELS, KNOWN_PLAIN, WORDING_RULES, knownFacts, plainReason } from "../../lib/knownFacts.ts";
import { KnownFacts } from "./KnownFacts.tsx";
import { backtests } from "../../lib/displayFigures.ts";
import { useDisplayFigures } from "./workspace/RangeContext.tsx";

export function AboutLabels({ answers, choice, economy }: { answers: AnswersFile; choice?: Choice; economy?: Economy }) {
  const r = answers.display_rules;
  const figs = useDisplayFigures();
  const k = choice && economy ? knownFacts(answers, choice, economy, { backtests: backtests(figs) }) : null;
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
      <h3>How figures are rounded</h3>
      <p data-rounding-rule>{ROUNDING_RULE}</p>
      <h3>What is known: range, data and track record</h3>
      <p>{KNOWN_PLAIN}</p>
      <div className="table-wrap">
        <table className="data-table">
          <caption>How each line is worded</caption>
          <thead><tr><th scope="col">Line</th><th scope="col">When</th><th scope="col">Wording</th></tr></thead>
          <tbody>
            {WORDING_RULES.map((w) => (
              <tr key={`${w.line} ${w.when}`}>
                <th scope="row">{FACT_LABELS[w.line]}</th><td>{w.when}</td><td>{w.text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-note">In the wording, the braces stand for the result's own figures: its range, the count of past reforms re-run for this kind of reform and their names, and the back-test figure. Counties are those the model fits. A note says when a figure is for an area below the state (the lines are stated for the statewide result) or comes from your own settings (an untested combination).</p>
      {k && choice && (
        <>
          <h3>This result</h3>
          <KnownFacts facts={k} />
          <ul className="limits-list">
            <li><strong>What the data line rests on.</strong> {capitalise(plainCodes(plainReason(choice.confidence_inputs.data.reason)).replace(/\.$/, ""))}.</li>
            <li><strong>What the track record line rests on.</strong> {capitalise(plainCodes(plainReason(choice.confidence_inputs.validation.reason)).replace(/\.$/, ""))}.</li>
          </ul>
          <p className="text-note">State data tier used: {answers.data_tier} ({r.confidence.data.ledger_file}).</p>
        </>
      )}
    </details>
  );
}

function capitalise(s: string): string {
  return s ? s[0]!.toUpperCase() + s.slice(1) : s;
}
