/**
 * Test record page (D-427): every pre-registered test of the model scored once, passes and fails alike, then the
 * registered tests waiting for their data. Reads app/public/bundles/scorecard.json (app/scripts/build-scorecard.ts);
 * every result, figure and date is shown as stored there and names its file and JSON Pointer on hover. D-429: then the
 * tests registered but not scored (waiting on something they need, or retired), each anchored to its register row. The three
 * results (Pass, Fail, Not enough evidence) share one style, so none stands out over another.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { FILE_COPY_TEXT, FILE_LABEL, FILE_LINK_TEXT, figureText, parseScorecard, tally, type Anchor, type ScoreFile, type ScoreTest, type ScorecardFile } from "../../lib/scorecard.ts";
import { repoLink } from "../../lib/provenance.ts";
import { namedCodes } from "../../lib/plain.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { parseDisplayFigures, stateCoverage, type DisplayFiguresFile } from "../../lib/displayFigures.ts";
import { FigureSources } from "./Provenance.tsx";
import { parseEvidence, type EvidenceFile } from "../../lib/evidence.ts";
import { BaselineSection, CalibrationSection } from "./EvidenceTables.tsx";

const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);

const where = (f: ScorecardFile, a: { src: string; ptr: string }) => `${f.sources[a.src]?.path ?? a.src}#${a.ptr}`;

function When({ f, a, note }: { f: ScorecardFile; a: Anchor | null; note?: string }) {
  if (a) return <span title={namedCodes(where(f, a))} data-src={where(f, a)}>{a.text}</span>;
  return <>{note}</>;
}

/** One file to check: plain words on screen; the path is the link's target and what the copy button copies. */
function FileLink({ x }: { x: ScoreFile }) {
  const [copied, setCopied] = useState(false);
  const copy = () => { void navigator.clipboard?.writeText(x.path).then(() => setCopied(true), () => setCopied(false)); };
  return <>{FILE_LABEL[x.role]}: <a href={repoLink("main", x.path)} data-path={x.path} className="sc-file-link">{FILE_LINK_TEXT}</a>{" "}
    <button type="button" className="sc-copy" onClick={copy} data-copy-path={x.path}>{copied ? "Path copied" : FILE_COPY_TEXT}</button></>;
}

function TestCard({ f, t }: { f: ScorecardFile; t: ScoreTest }) {
  const id = `sc-${t.key.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <article className="sc-test" aria-labelledby={id} data-test={t.key}>
      <header className="sc-test-head">
        <h3 id={id}>{t.name}</h3>
        {t.result
          ? <p className="sc-result">Result: <strong className="sc-badge" title={namedCodes(where(f, t.result))} data-src={where(f, t.result)}>{t.result.text}</strong></p>
          : <p className="sc-result">Result: <strong className="sc-badge">Waiting</strong></p>}
      </header>
      <dl className="sc-facts">
        <dt>What it asked</dt>
        <dd>{t.asked}</dd>
        {t.figures.length > 0 && <>
          <dt>Key numbers</dt>
          <dd>
            <ul className="sc-figures">
              {t.figures.map((g) => {
                const src = g.parts.map((p) => where(f, p)).join(" ");
                return <li key={g.label} title={namedCodes(src)} data-src={src}><span className="sc-fig-label">{g.label}:</span> {figureText(g)}</li>;
              })}
            </ul>
          </dd>
        </>}
        {t.explain && <>
          <dt>{t.explain.label}</dt>
          <dd title={namedCodes(t.explain.parts.map((p) => where(f, p)).join(" "))} data-src={t.explain.parts.map((p) => where(f, p)).join(" ")}>{figureText(t.explain)}</dd>
        </>}
        <dt>What it means for you</dt>
        <dd>{t.takeaway}{t.caveat && <span className="sc-caveat"> {t.caveat}</span>}</dd>
        {t.status === "scored" && <>
          <dt>Forecast and pass rule fixed</dt>
          <dd><When f={f} a={t.fixed} note={t.fixed_note} /></dd>
          <dt>Answer read</dt>
          <dd><When f={f} a={t.read} note={t.read_note} /></dd>
        </>}
        <dt>Check it yourself</dt>
        <dd>
          {t.files.length > 0
            ? <ul className="sc-files">
                {t.files.map((x) => <li key={x.path}><FileLink x={x} /></li>)}
                {t.fingerprint && <li>Registration fingerprint, recorded before scoring: <code title={namedCodes(where(f, t.fingerprint))} data-src={where(f, t.fingerprint)}>{t.fingerprint.text}</code></li>}
              </ul>
            : <span>The registration and its result will be listed here when the test is scored.</span>}
        </dd>
      </dl>
      <FigureSources label="Show sources" meta={{
        id: id, topic: "validation",
        title: t.name,
        figure: `${t.name}: ${t.result ? t.result.text : "waiting"}`,
        what: t.status === "scored" ? "a test registered with its pass rule before it was scored, and scored once" : "a test registered before it was scored, not yet scored",
        lines: [...(t.result ? [where(f, t.result)] : []), ...t.files.map((x) => x.path), `bundles/scorecard.json#/tests/${f.tests.indexOf(t)}`],
      }} />
    </article>
  );
}

export function Scorecard() {
  const [f, setF] = useState<ScorecardFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { reader.json("scorecard.json").then((x) => setF(parseScorecard(x))).catch((e: unknown) => setErr(String(e))); }, []);
  // D-458: the plain line that the bust-year widening is left out of model version 6 (left out if not loaded)
  const [figs, setFigs] = useState<DisplayFiguresFile | null>(null);
  useEffect(() => { reader.json("display_figures.json").then((x) => setFigs(parseDisplayFigures(x))).catch(() => setFigs(null)); }, []);
  const stateCov = stateCoverage(figs);
  // D-532: the pooled reform calibration and the baseline against the simple rule (left out if not loaded)
  const [ev, setEv] = useState<EvidenceFile | null>(null);
  useEffect(() => { reader.json("evidence.json").then((x) => setEv(parseEvidence(x))).catch(() => setEv(null)); }, []);

  if (err) return <div role="alert" className="panel panel-error"><h1>Test record</h1><p>The test record could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading the test record.</p>;
  const n = tally(f);
  const scored = f.tests.filter((t) => t.status === "scored");
  const waiting = f.tests.filter((t) => t.status === "waiting");
  return (
    <div className="sc-page">
      <h1>Test record</h1>
      <p><a href={import.meta.env.BASE_URL + "methods/#past-reforms"}>Compare each permit forecast with a no-effect forecast</a></p>
      <p className="sc-lead">Every test of the model that was written down in advance and scored once, whether it passed or failed.</p>
      <p>For each test, the forecast and the rule for passing were committed to the project's code repository, with a fingerprint of the file, before the answer existed. The answer was then read and scored one time. No test was scored again, and a failed test stays on this page. Where a rule was changed before scoring, the change is stated with the test and in its files.</p>
      <p className="sc-tally" aria-live="polite">{n.scored} tests scored: {n.Pass} passed, {n.Fail} failed, {n["Not enough evidence"]} gave not enough evidence. {n.waiting} waiting for data.</p>
      <p className="sc-fresh">{f.fresh_cases.text}</p>
      <p className="sc-fresh" data-forecast-log="1">Every forecast Glassbox has published for the years ahead is also written down with its scoring rule and scored once when the Census counts arrive, misses shown like hits: <a href={`${import.meta.env.BASE_URL}forecasts/`}>the forecast log</a>.</p>
      {stateCov && <p className="sc-fresh" data-state-coverage="1" title={namedCodes(stateCov.cites.join("; "))}>{stateCov.text}</p>}
      <details className="sc-how">
        <summary>How to read this page</summary>
        <ul>
          <li><strong>Pass</strong> or <strong>Fail</strong>: the result under the rule written before scoring.</li>
          <li><strong>Not enough evidence</strong>: too few cases or too short a period to call it either way, as the rule says in advance.</li>
          <li>A <strong>range</strong> is the span the result falls inside {RANGE_CHANCE}: a statement about the model, not a promised hit rate; the tests on this page say how often such ranges held.</li>
          <li>A <strong>range score</strong> rewards a narrow range that still holds the actual count; lower is better.</li>
          <li>Each file link opens a file in the project's code repository; "{FILE_COPY_TEXT}" copies its path, relative to the repository's top folder. Hover over a figure to see the file and the place in it that the figure comes from.</li>
        </ul>
      </details>
      <section aria-labelledby="sc-scored">
        <h2 id="sc-scored">Scored tests, newest first</h2>
        {scored.map((t) => <TestCard key={t.key} f={f} t={t} />)}
      </section>
      {waiting.length > 0 && <section aria-labelledby="sc-waiting">
        <h2 id="sc-waiting">Waiting to be scored</h2>
        {waiting.map((t) => <TestCard key={t.key} f={f} t={t} />)}
      </section>}
      {ev && <div data-evidence="1"><CalibrationSection f={ev} /><BaselineSection f={ev} /><p>The studies behind each reform and the headlines beside outside estimates are on the <a href={`${import.meta.env.BASE_URL}methods/`}>Methods and evidence</a> page.</p></div>}
      {(f.registered ?? []).length > 0 && <section aria-labelledby="sc-registered" data-registered="1">
        <h2 id="sc-registered">Registered, not yet scored</h2>
        <p>Tests that were written down in advance but have no score: each is still waiting on something it needs, or was retired without one. None of them is counted above, and none will be scored more than once.</p>
        <ul className="sc-registered">
          {f.registered!.map((r) => (
            <li key={r.key} data-test={r.key}>
              <strong>{r.name}</strong>. <span className="sc-badge" title={namedCodes(where(f, r.status))} data-src={where(f, r.status)}>{r.status.text}</span>{" "}
              <span className="sc-reg-date">(registered <span title={namedCodes(where(f, r.registered))} data-src={where(f, r.registered)}>{r.registered.text}</span>)</span>. {r.reason}{" "}
              <span className="sc-reg-files">Check it yourself: {r.files.map((x, i) => <span key={x.path}>{i ? "; " : ""}<FileLink x={x} /></span>)}.</span>
            </li>
          ))}
        </ul>
      </section>}
    </div>
  );
}
