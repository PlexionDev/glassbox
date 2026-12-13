/**
 * Check a number (D-537): type or paste any number of homes someone said, optionally with a bill or kind of reform and a
 * state, and see where it falls against a result Glassbox has already published: below, inside or above the range, in
 * the cards' own words and labels, and what would have to be true for it to hold. All wording and comparisons are in
 * lib/claimCheck.ts; this page reads the state's answer bundle, the held-back ADU test record (for the ADU label) and the
 * bill-status data (for a bill that died). It never makes a figure: with no matching published result it says so.
 */
import { useEffect, useMemo, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { parseAnswers, type AnswersFile } from "../../lib/answers.ts";
import { checkClaim, matchTargets, noMatchText, parseClaim, targets, type ClaimResult, type StateRef, type Target } from "../../lib/claimCheck.ts";
import { ROUNDING_RULE } from "../../lib/stats.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import { ResultLabel } from "./ResultLabel.tsx";
import { diedLine } from "./hero/rulings.ts";
import { readParam } from "./url.ts";

const BASE = import.meta.env.BASE_URL;
const EXAMPLES = ["HB 2186 would add 50,000 homes in Pennsylvania", "Missing middle zoning means 2,000 new homes a year", "Parking reform adds 300 homes"];

interface IndexFile { states: { abbr: string; name: string; folder: string }[] }

function Result({ t, r }: { t: Target; r: ClaimResult }) {
  return (
    <article className="claim-result" data-claim-where={r.where} data-claim-target={t.id} aria-labelledby={`claim-${t.id}`}>
      <h3 id={`claim-${t.id}`}>{t.label}</h3>
      {r.died && <p className="claim-died" data-bill-status="died">{r.died}</p>}
      <ResultLabel label={r.label} />
      {r.scenario && <p className="text-note">{r.scenario}</p>}
      <p className={`claim-verdict claim-${r.where}`}>{r.verdict}</p>
      <p>{r.published}</p>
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
  const results = submitted && parsed.number !== null && !otherState
    ? chosen.map((t) => ({ t, r: checkClaim({ answers: a!, target: t, claim: parsed.number!, perYear: parsed.perYear, adu, died: t.choice?.kind === "bill" ? diedLine(billsFile?.abbr === st ? billsFile.data : null, watch, st, t.id) : null }) }))
        .filter((x): x is { t: Target; r: ClaimResult } => x.r !== null)
    : [];

  return (
    <section className="claim-page" aria-labelledby="claim-title">
      <h1 id="claim-title">Check a number</h1>
      <p className="lede">Heard a number of homes for a bill or reform? Type or paste it to see where it falls against the range Glassbox has already published, and what would have to be true for it to hold. This page compares only with published results. It makes no new estimate, and it sends nothing anywhere.</p>
      <form className="claim-form" onSubmit={(e) => { e.preventDefault(); setSubmitted(text); }}>
        <label htmlFor="claim-text">The number, as it was said</label>
        <textarea id="claim-text" rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="For example: HB 2186 would add 50,000 homes" />
        <div className="claim-controls">
          <label>State
            <select value={stateSel} onChange={(e) => { setStateSel(e.target.value); setPick("auto"); }}>
              {(index ?? [{ abbr: "PA", name: "Pennsylvania" }]).map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
            </select>
          </label>
          <label>Result to compare with
            <select value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="auto">Match the bill or reform named in the text</option>
              {all.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
            </select>
          </label>
          <button type="submit" className="button button-primary">Check</button>
        </div>
        <div className="text-note claim-examples">Try one:
          <ul>{EXAMPLES.map((x) => <li key={x}><button type="button" className="link-button" onClick={() => { setText(x); setSubmitted(x); setPick("auto"); }}>{x}</button></li>)}</ul>
        </div>
      </form>
      {error && <p className="notice" role="alert">{error}</p>}
      <div className="claim-output" aria-live="polite">
        {submitted && parsed.state && parsed.state.abbr !== stateSel && !otherState && <p className="text-note">Your text names {parsed.state.name}, so its published results are used.</p>}
        {submitted && results.length === 0 && a && <p className="claim-none" data-claim-none>{noMatchText(parsed, otherState ?? (parsed.state ?? null), index ?? [])}</p>}
        {results.length > 1 && <p className="text-note">Your text matches {results.length} published results; each is checked below.</p>}
        {results.map(({ t, r }) => <Result key={t.id} t={t} r={r} />)}
      </div>
      <details className="panel">
        <summary>How this check works</summary>
        <p>The number is compared with the published five-year range of the matching result: homes permitted over the five years in the whole state, relative to current law (or, for current law itself, all homes permitted). Below, inside or above refers to that range as shown, between its rounded ends. The lines on what would have to be true quote only what the run already published: the same result under the other economies, the settings that move it most with the medians the run wrote at each end of their ranges, and the other results whose range holds the number. Ratios are given in words. Nothing here is a new figure.</p>
        <p>{ROUNDING_RULE}</p>
      </details>
    </section>
  );
}
