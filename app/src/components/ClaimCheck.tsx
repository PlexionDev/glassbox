/**
 * Check a number (D-537): type or paste any number of homes someone said, optionally with a bill or kind of reform and a
 * state, and see where it falls against a result Glassbox has already published: below, inside or above the range, in
 * the cards' own words and labels, and what would have to be true for it to hold. All wording and comparisons are in
 * lib/claimCheck.ts; this page reads the state's answer bundle, the held-back ADU test record (for the ADU label) and the
 * bill-status data (for a bill that died). It never makes a figure: with no matching published result it says so.
 */
import { useEffect, useMemo, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { parseAnswers, periodLabel, type AnswersFile } from "../../lib/answers.ts";
import { checkClaim, claimIssue, matchTargets, noMatchText, parseClaim, targets, type ClaimResult, type StateRef, type Target } from "../../lib/claimCheck.ts";
import { formatCount, formatWhole, ROUNDING_RULE } from "../../lib/stats.ts";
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
      <h4>What would have to be true for it to hold</h4>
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

  useEffect(() => {
    fetchReader(`${BASE}bundles`).json("index.json").then((x) => {
      const f = x as IndexFile;
      setIndex(f.states.map((s) => ({ abbr: s.abbr, name: s.name })));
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
    fetchReader(`${BASE}bundles/${folder}`).json("bills.json").then((x) => live && setBillsFile({ abbr: st, data: x })).catch(() => live && setBillsFile({ abbr: st, data: null }));
    return () => { live = false; };
  }, [st, folders]);

  const a = answers?.abbr === st ? answers.a : null;
  const all = a ? targets(a) : [];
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
      <h1 id="claim-title">Check a number</h1>
      <p className="lede">Paste a claim about homes permitted statewide to compare it with a published five-year estimate. The text stays in this browser.</p>
      <form className="claim-form" onSubmit={(e) => { e.preventDefault(); setSubmitted(text); }}>
        <label htmlFor="claim-text">The number, as it was said</label>
        <textarea id="claim-text" rows={3} value={text} onChange={(e) => { setText(e.target.value); setSubmitted(""); setRepeatAnnual(false); }} placeholder="For example: HB 2186 would add 50,000 homes" />
        <div className="claim-controls">
          <label>State
            <select value={stateSel} onChange={(e) => { setStateSel(e.target.value); setPick("auto"); setRepeatAnnual(false); }}>
              {(index ?? [{ abbr: "PA", name: "Pennsylvania" }]).map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
            </select>
          </label>
          <label>Result to compare with
            <select value={pick} onChange={(e) => { setPick(e.target.value); setRepeatAnnual(false); }}>
              <option value="auto">Match the bill or reform named in the text</option>
              {all.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
          </label>
          <button type="submit" className="button button-primary">Check</button>
        </div>
        <div className="text-note claim-examples">Try one:
          <ul>{EXAMPLES.map((x) => <li key={x}><button type="button" className="link-button" onClick={() => { setText(x); setSubmitted(x); setPick("auto"); setRepeatAnnual(false); }}>{x}</button></li>)}</ul>
        </div>
      </form>
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="claim-output" aria-live="polite">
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
        {submitted && !issue && results.length === 0 && a && <p className="claim-none" data-claim-none>{noMatchText(parsed, otherState ?? (parsed.state ?? null), index ?? [])}</p>}
        {results.length > 1 && <p className="text-note">Your text matches {results.length} published results; each is checked below.</p>}
        {repeatAnnual && parsed.perYear && results.length > 0 && <p className="text-note">Using the same count each year. <button type="button" className="link-button" onClick={() => setRepeatAnnual(false)}>Undo</button></p>}
        {a && results.map(({ t, r }) => <Result key={t.id} t={t} r={r} a={a} />)}
      </div>
      <details className="panel">
        <summary>How this check works</summary>
        <p>The number is compared with the published five-year range of the matching result: homes permitted over the five years in the whole state, relative to current law (or, for current law itself, all homes permitted). Below, inside or above refers to that range as shown, between its rounded ends. This is a text match. Verify the interpreted place, time period and measure. The explanation uses the published run: the same result under the other economies, the settings that move it most with the medians the run wrote at each end of their ranges, and the other results whose range holds the number. Ratios are given in words. Nothing here is a new figure.</p>
        <p>{ROUNDING_RULE}</p>
      </details>
    </section>
  );
}
