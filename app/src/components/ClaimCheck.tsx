/**
 * Verify a claim (D-537): type or paste any number of homes someone said, optionally with a bill or kind of reform and a
 * state, and see where it falls against a result Glassbox has already published: below, inside or above the range, in
 * the cards' own words and labels, and what would have to be true for it to hold. All wording and comparisons are in
 * lib/claimCheck.ts; this page reads the state's answer bundle, the held-back ADU test record (for the ADU label) and the
 * bill-status data (for a bill that died). It never makes a figure: with no matching published result it says so.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { parseAnswers, periodLabel, type AnswersFile } from "../../lib/answers.ts";
import { checkClaim, claimIssue, matchTargets, noMatchText, parseClaim, targets, type ClaimResult, type StateRef, type Target } from "../../lib/claimCheck.ts";
import { formatCount, formatWhole, ROUNDING_RULE } from "../../lib/stats.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import { ResultLabel } from "./ResultLabel.tsx";
import { diedLine } from "./hero/rulings.ts";
import { readParam } from "./url.ts";

const BASE = import.meta.env.BASE_URL;
const EXAMPLES = ["HB 2186 would add 50,000 homes in Pennsylvania", "Missing middle zoning means 2,000 new homes a year", "Parking reform adds 300 homes"];

interface IndexFile { states: { abbr: string; name: string; folder: string }[] }

function Result({ t, r, a }: { t: Target; r: ClaimResult; a: AnswersFile }) {
  const q = t.choice ? t.choice.conditions.typical?.five_year : a.context.baseline_five_year;
  const run = t.choice ? a.runs[t.choice.run]?.run_id : a.runs.current?.run_id;
  return (
    <article className="claim-result" data-claim-where={r.where} data-claim-target={t.id} aria-labelledby={`claim-${t.id}`}>
      <h3 id={`claim-${t.id}`}>{t.label}</h3>
      {r.died && <p className="claim-died" data-bill-status="died">{r.died}</p>}
      <ResultLabel label={r.label} />
      {r.scenario && <p className="text-note">{r.scenario}</p>}
      <p className="text-note" data-claim-scope="1"><strong>{a.state} statewide</strong> · {periodLabel(a.forecast_years)} · Typical economy<br />
        {t.choice ? "Additional homes permitted relative to current law" : "Total homes permitted under current law"}
      </p>
      <p className={`claim-verdict claim-${r.where}`}>{r.verdict}</p>
      <p>{r.published}</p>
      {q && <details className="panel" data-claim-trace="1">
        <summary>How the estimate was rounded</summary>
        <p>The stored median is {formatWhole(q.p50)} homes permitted. Glassbox displays {formatCount(q.p50)} using the same rounding rule as the published result.{run && <> Run <code>{run}</code>.</>}</p>
        <p>{ROUNDING_RULE}</p>
      </details>}
      <p className="claim-question"><strong>Ask at the hearing</strong>
        {t.choice ? "Does the count include only homes permitted because of the proposal, or every home that would get a permit?" : "Does the count cover all homes permitted under current law, or just those added by a proposal?"}
      </p>
      <h4>Which assumptions matter?</h4>
      <ul className="limits-list">{r.holds.map((h) => <li key={h}>{h}</li>)}</ul>
      <ul className="claim-notes">{r.notes.map((n) => <li key={n} className="text-note">{n}</li>)}</ul>
    </article>
  );
}

export function ClaimCheck() {
  const [index, setIndex] = useState<StateRef[] | null>(null);
  const [folders, setFolders] = useState<Record<string, string>>({});
  const [text, setText] = useState(readParam("claim") ?? "");
  const [submitted, setSubmitted] = useState(readParam("claim") ?? "");
  const [repeatAnnual, setRepeatAnnual] = useState(false);
  const [stateSel, setStateSel] = useState((readParam("state") ?? "PA").toUpperCase());
  const [pick, setPick] = useState<string>("auto");
  const [answers, setAnswers] = useState<{ abbr: string; a: AnswersFile } | null>(null);
  const [billsFile, setBillsFile] = useState<{ abbr: string; data: unknown } | null>(null);
  const [watch, setWatch] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const adu = useLockedAdu();
  const output = useRef<HTMLDivElement>(null);
  const [showResult, setShowResult] = useState(false);
  function submit(value: string, example = false) {
    if (example) {
      setText(value);
      setPick("auto");
      setRepeatAnnual(false);
    }
    setSubmitted(value.trim());
    setShowResult(true);
  }

  useEffect(() => {
    fetchReader(`${BASE}bundles`).json("index.json").then((x) => {
      const f = x as IndexFile;
      setIndex(f.states.map((s) => ({ abbr: s.abbr, name: s.name })).sort((a, b) => a.name.localeCompare(b.name, "en")));
      setFolders(Object.fromEntries(f.states.map((s) => [s.abbr, s.folder])));
    }).catch(() => setError("The list of states could not be read."));
    fetchReader(`${BASE}bundles`).json("bill_watch.json").then(setWatch).catch(() => undefined);
  }, []);

  const parsed = useMemo(() => parseClaim(submitted), [submitted]);
  // a state named in the text wins when the page has results for it
  const st = parsed.state && index?.some((s) => s.abbr === parsed.state!.abbr) ? parsed.state.abbr : stateSel;

  useEffect(() => {
    const folder = folders[st];
    if (!folder) return;
    let live = true;
    setError(null);
    fetchReader(`${BASE}bundles/${folder}`).json("answers.json").then((x) => { if (live) setAnswers({ abbr: st, a: parseAnswers(x) }); })
      .catch(() => { if (live) { setAnswers(null); setError(`The published results for ${st} could not be read.`); } });
    if (st === "PA") fetchReader(`${BASE}bundles/${folder}`).json("bills.json").then((x) => live && setBillsFile({ abbr: st, data: x })).catch(() => live && setBillsFile({ abbr: st, data: null }));
    return () => { live = false; };
  }, [st, folders]);

  const a = answers?.abbr === st ? answers.a : null;
  const all = a ? targets(a) : [];
  // Draw the worked example from the same answer file and rounding rule as the map.
  const bill = st === "PA" ? all.find(t => t.id === "hb2186")?.choice?.conditions.typical?.five_year : null;
  const example = a && (bill
    ? `Under HB 2186, Pennsylvania could permit ${formatCount(bill.p50)} additional homes over five years.`
    : `Under current law, ${a.state} could permit ${formatCount(a.context.baseline_five_year.p50)} homes over five years.`);
  useEffect(() => {
    if (!showResult || !submitted || (!a && !error)) return;
    setShowResult(false);
    if (!error) {
      output.current?.focus({ preventScroll: true });
      output.current?.scrollIntoView({ block: "nearest" });
    }
  }, [showResult, submitted, a, error]);
  const chosen = !a ? [] : pick !== "auto" ? all.filter((t) => t.id === pick) : matchTargets(a, parsed);
  const otherState = parsed.state && index && !index.some((s) => s.abbr === parsed.state!.abbr) ? parsed.state : null;
  const issue = submitted && a && !otherState ? claimIssue(submitted, parsed, a, pick, repeatAnnual) : null;
  const district = issue?.district;
  const selected = chosen.length === 1 ? chosen[0]?.choice : null;
  const districtPath = district && selected?.kind === "bill" && a?.districts
    ? `${BASE}outputs/?state=PA&geo=${district.chamber}:${district.id}&policy=${encodeURIComponent(selected.id)}&doc=report`
    : null;
  const results = submitted && parsed.number !== null && !otherState && !issue
    ? chosen.map((t) => ({ t, r: checkClaim({ answers: a!, target: t, claim: parsed.number!, perYear: parsed.perYear, adu, died: t.choice?.kind === "bill" ? diedLine(billsFile?.abbr === st ? billsFile.data : null, watch, st, t.id) : null }) }))
        .filter((x): x is { t: Target; r: ClaimResult } => x.r !== null)
    : [];

  return (
    <section className="claim-page" aria-labelledby="claim-title">
      <h1 id="claim-title">Verify a claim</h1>
      <p className="lede">Before quoting a housing estimate at a hearing, see how it compares with the statewide range Glassbox models for five years. A match alone cannot establish that the claim is true.</p>
      <form className="claim-form" onSubmit={(e) => { e.preventDefault(); submit(text); }}>
        <div className="claim-prompt">
          <label htmlFor="claim-text">What did you hear or read?</label>
          {example && <button className="link-button" type="button" onClick={() => submit(example, true)}>Try the {bill ? "HB 2186" : "current law"} example</button>}
        </div>
        <textarea id="claim-text" rows={2} required aria-describedby="claim-hint" value={text} onChange={(e) => { setText(e.target.value); setSubmitted(""); setRepeatAnnual(false); }} placeholder="Paste a sentence from testimony or enter a count of homes permitted." />
        <p className="text-note claim-hint" id="claim-hint">Include the bill or reform, or choose it below if you only have a number. Your text stays in this browser.</p>
        <div className="claim-controls">
          <label>State
            <select value={stateSel} onChange={(e) => { setStateSel(e.target.value); setPick("auto"); setRepeatAnnual(false); }}>
              {(index ?? [{ abbr: "PA", name: "Pennsylvania" }]).map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
            </select>
          </label>
          <label>Bill, reform or current law
            <select value={pick} onChange={(e) => { setPick(e.target.value); setRepeatAnnual(false); }}>
              <option value="auto">Match from the sentence</option>
              {all.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
          </label>
          <button type="submit" className="button button-primary" disabled={!text.trim()}>Compare estimate</button>
        </div>
        <details className="text-note claim-examples">
          <summary>More sample claims</summary>
          <ul>{EXAMPLES.map((x) => <li key={x}><button type="button" className="link-button" onClick={() => submit(x, true)}>{x}</button></li>)}</ul>
        </details>
      </form>
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="claim-output" aria-live="polite" tabIndex={-1} ref={output} role="region" aria-label="Comparison with Glassbox">
        {submitted && !a && !error && <p>Loading published estimates…</p>}
        {submitted && parsed.state && parsed.state.abbr !== stateSel && !otherState && <p className="text-note">Your text names {parsed.state.name}, so its published results are used.</p>}
        {issue && <div className="claim-none" data-claim-none data-claim-reason={issue.reason}>
          <h3>{issue.reason === "annual" ? "Confirm the time period" : "No statewide comparison"}</h3>
          <p>{issue.message}</p>
          {issue.reason === "place" && <p>
            {districtPath && district && <><a href={districtPath}>Open {district.chamber === "house" ? "House" : "Senate"} District {Number(district.id)} for {selected?.label}</a> · </>}
            <a href={`${BASE}map/?state=${st}`}>Districts</a>{st === "PA" && <> · <a href={`${BASE}town/?state=PA`}>Find a town</a></>}
          </p>}
          {issue.reason === "time" && <a href={`${BASE}workspace/?state=${st}${selected ? `&policy=${encodeURIComponent(selected.id)}` : ""}`}>View published results by year where available</a>}
          {issue.reason === "annual" && chosen.length > 0 && <button type="button" className="button button-primary" onClick={() => setRepeatAnnual(true)}>Use the same amount each year</button>}
        </div>}
        {submitted && !issue && results.length === 0 && a && <p className="claim-none" data-claim-none>{noMatchText(parsed, otherState ?? (parsed.state ?? null), index ?? []).replace("pick a published result below", "choose a result above").replace("Pick a published result below", "Choose a result above")}</p>}
        {results.length > 1 && <p className="text-note">Your text matches {results.length} published results. Each appears below.</p>}
        {repeatAnnual && parsed.perYear && results.length > 0 && <p className="text-note">Using the same count each year. <button type="button" className="link-button" onClick={() => setRepeatAnnual(false)}>Undo</button></p>}
        {a && results.map(({ t, r }) => <Result key={t.id} t={t} r={r} a={a} />)}
      </div>
      <details className="panel">
        <summary>How this check works</summary>
        <p>Glassbox reads one count, one state and one policy at a time. Check that the result matches the place and years you meant. For a proposal, compare additional homes permitted. For current law, compare the statewide total. Neither count measures completed homes.</p>
        <p>Under typical economic conditions, the permit count falls between the two ends of the range {RANGE_CHANCE}. A claim outside the range may use different assumptions. The example uses the rounded middle estimate from the published results.</p>
        <p>{ROUNDING_RULE}</p>
      </details>
    </section>
  );
}
