/**
 * Forecast log page (/forecasts/, D-538): every published forecast with its scoring rule, waiting or scored, read from
 * app/public/bundles/forecast_log.json (pipeline/forecast_log_page.py, from the append-only scores log). A miss is shown
 * exactly like a hit: same row, same type, same weight.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { benchmarkWords, dayText, monthText, parseForecastLog, rangeWords, resultWords, statusLine, type ForecastLogFile, type LogItem, type LogState } from "../../lib/forecastLog.ts";
import { namedCodes } from "../../lib/plain.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";

const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);
const BASE = import.meta.env.BASE_URL;

function ItemRow({ it, fixed }: { it: LogItem; fixed: string | null }) {
  return (
    <tr data-status={it.status} data-result={it.inside_80 === null ? "none" : it.inside_80 ? "inside" : "outside"}>
      <th scope="row">{it.year === null ? "Five-year total, 2027 to 2031" : String(it.year)}</th>
      <td>{rangeWords(it.forecast_q)}</td>
      <td>{dayText(fixed)}</td>
      <td title={it.actual_source ? namedCodes(it.actual_source) : undefined}>{resultWords(it)}</td>
      <td>{benchmarkWords(it)}</td>
    </tr>
  );
}

function StateBlock({ s }: { s: LogState }) {
  const [now, ...earlier] = s.versions;
  if (!now) return null;
  return (
    <section className="panel fl-state" aria-labelledby={`fl-${s.abbr}`} data-state={s.abbr}>
      <h3 id={`fl-${s.abbr}`}>{s.name}</h3>
      <div className="table-wrap"><table className="data-table">
        <caption>Homes permitted under current law: the latest published forecast (run {now.run_id})</caption>
        <thead><tr><th scope="col">What</th><th scope="col">Forecast</th><th scope="col">Written down</th><th scope="col">Result</th><th scope="col">Against the simple rule</th></tr></thead>
        <tbody>{now.items.map((it) => <ItemRow key={`${it.pointer}-${it.year}`} it={it} fixed={now.fixed} />)}</tbody>
      </table></div>
      {earlier.length > 0 && <details>
        <summary>{earlier.length} earlier published {earlier.length === 1 ? "version" : "versions"} of this forecast, each scored on its own</summary>
        {earlier.map((v) => (
          <div className="table-wrap" key={`${v.run_id}-${v.file_sha256}`}><table className="data-table">
            <caption>Run {v.run_id}, written down {dayText(v.fixed)}</caption>
            <thead><tr><th scope="col">What</th><th scope="col">Forecast</th><th scope="col">Written down</th><th scope="col">Result</th><th scope="col">Against the simple rule</th></tr></thead>
            <tbody>{v.items.map((it) => <ItemRow key={`${it.pointer}-${it.year}`} it={it} fixed={v.fixed} />)}</tbody>
          </table></div>
        ))}
      </details>}
    </section>
  );
}

export function ForecastLog() {
  const [f, setF] = useState<ForecastLogFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { reader.json("forecast_log.json").then((x) => setF(parseForecastLog(x))).catch((e: unknown) => setErr(String(e))); }, []);
  if (err) return <div role="alert" className="panel panel-error"><h1>Forecast log</h1><p>The forecast log could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading the forecast log.</p>;
  return (
    <div className="sc-page fl-page">
      <h1>Forecast log</h1>
      <p className="sc-lead">Every forecast Glassbox has published for the years ahead, written down with the rule it will be judged by before the answer exists.</p>
      <p>When the Census Bureau posts each year's building permit counts, one script reads them, scores every forecast that has come due exactly once, and adds the result to a log it never rewrites. A forecast that misses is shown the same way as one that hits. A published forecast that is later replaced keeps its place and is scored too.</p>
      <p className="sc-tally" aria-live="polite" data-scored={f.summary.scored}>{statusLine(f)}</p>
      <details className="sc-how">
        <summary>How each forecast is scored</summary>
        <ul>
          <li><strong>Inside its range</strong> or <strong>Outside its range</strong>: whether the Census count fell between the forecast's low and high ends, the span it held {RANGE_CHANCE}.</li>
          <li><strong>Score</strong>: how close the forecast was, on a scale that rewards a narrow range that still holds the count; lower is better.</li>
          <li><strong>The simple rule</strong>: the average of each state's last three yearly counts known when the forecast was made (2023 to 2025), carried forward. It gets the same score, so you can see whether the model did better than a plain rule of thumb.</li>
          <li><strong>A registered test</strong>: each state's latest forecast, fixed before the submission, is a test written down before any count exists. It passes only if, once every state's five-year count is in, the share of states whose count fell inside its range is between 70% and 90%. The result is published as it falls, pass or fail. Earlier versions of a forecast are scored the same way for the record but do not count toward the test.</li>
          <li>{f.held_back} {f.not_here}</li>
        </ul>
      </details>
      <section aria-labelledby="fl-states">
        <h2 id="fl-states">By state</h2>
        {f.states.map((s) => <StateBlock key={s.abbr} s={s} />)}
      </section>
      <section className="panel reproduce" aria-labelledby="fl-check">
        <h2 id="fl-check">Check it yourself</h2>
        <ul className="sc-files">
          <li>The scores log, added to and never rewritten: <code>{f.source}</code></li>
          <li>Each forecast's terms and scoring rule, recorded when it was published: <code>{f.terms}</code></li>
          <li>The list of every published forecast with its file fingerprint: <code>{f.ledger}</code></li>
          <li>The command that reads the Census files and scores what has come due: <code>{f.command}</code></li>
        </ul>
        <p className="step-note">The full test record is on the <a href={`${BASE}scorecard/`}>test record page</a>. Counts come from the Census Building Permits Survey annual state files; the next one this log waits for is expected about {f.summary.next_due ? monthText(f.summary.next_due) : "next year"}.</p>
      </section>
    </div>
  );
}
