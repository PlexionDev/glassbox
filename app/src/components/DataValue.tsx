/**
 * What better data would buy (D-538): for a state (on the state page) or every state (the /data-value/ page), the one
 * borrowed input that, measured in the state, would narrow each reform's range the most; who would collect it and a
 * rough cost, labelled as an estimate. Reads app/public/bundles/data_value.json (pipeline/data_value.py).
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { afterLawWords, hasComparablePanel, lowerFirst, parseDataValue, percentWords, rangeShort, type DataValueFile, type DataValueRow, type DataValueState } from "../../lib/dataValue.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { plainCodes } from "../../lib/plain.ts";

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);

export function useDataValue(): { f: DataValueFile | null; err: string | null } {
  const [f, setF] = useState<DataValueFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { reader.json("data_value.json").then((x) => setF(parseDataValue(x))).catch((e: unknown) => setErr(String(e))); }, []);
  return { f, err };
}

/** Keep the caveat ahead of a numerical example on both routes. */
function Lead({ row, state }: { row: DataValueRow | undefined; state: string }) {
  if (!row || !hasComparablePanel(row)) return null;
  return <p data-lead="1">
    <strong>{state}, {row.label}</strong>{" "}
    {row.status && <span className="step-note">{row.status} </span>}
    {row.read_first && <span className="step-note dv-label" data-label-note="1">{row.read_first} </span>}
    {row.sentence}
  </p>;
}

function Row({ r }: { r: DataValueRow }) {
  const comparable = hasComparablePanel(r);
  const b = comparable ? r.best : null;
  const later = comparable ? afterLawWords(r) : null;
  return (
    <tr data-choice={r.choice}>
      <th scope="row">{r.label}{r.read_first && <span className="step-note dv-label" data-label-note="1"> {r.read_first}</span>}{r.status && <span className="step-note"> {r.status[0]!.toUpperCase() + r.status.slice(1)}</span>}</th>
      <td className="num">{rangeShort(r.range)}</td>
      <td className="num">{!comparable ? <strong data-panel-mismatch="1">Not estimated</strong> : b ? <>{rangeShort(b.range)}<br /><span className="step-note">{percentWords(b.narrowing)} narrower</span>{r.checked_narrowing !== undefined && <><br /><span className="step-note" data-checked="1">re-run check: {percentWords(r.checked_narrowing)}</span></>}</> : "No change"}</td>
      <td>
        {!comparable ? <>
          <strong>The sensitivity study does not cover this entire result.</strong>{" "}
          The study must cover the same homes and places before we can estimate how much a new dataset would help.
        </> : b ? <>
          <strong>{b.measure}.</strong>{" "}
          <span className="step-note">In place of {lowerFirst(b.name)}, now {b.borrowed}. Could be collected by {b.collector} (listed in our data plan as {b.collector_role}){b.with ? `, with ${b.with}` : ""}; no agency was asked. Our rough estimate of the cost, not an agency figure: {b.cost}.</span>
        </> : "No dataset collected today moves this range much."}
        {later && <span className="step-note" data-after-law="1"> {later}</span>}
        {r.panel_basis && <span className="step-note"> {plainCodes(r.panel_basis)}</span>}
      </td>
    </tr>
  );
}

export function DataValueTable({ states, caption }: { states: DataValueState[]; caption: string }) {
  const many = states.length > 1;
  return (
    <div className="table-wrap"><table className="data-table data-value">
      <caption>{caption}</caption>
      <thead><tr>
        <th scope="col">Reform or scenario</th><th scope="col" className="num">Range today</th>
        <th scope="col" className="num">Range if measured</th><th scope="col">What to measure and where the estimate applies</th>
      </tr></thead>
      {states.map((s) => (
        <tbody key={s.abbr} data-state={s.abbr}>
          {many && <tr className="dv-state"><th scope="colgroup" colSpan={4}>{s.name}</th></tr>}
          {s.rows.map((r) => <Row key={`${s.abbr}-${r.choice}`} r={r} />)}
        </tbody>
      ))}
    </table></div>
  );
}

export function DataValueNotes({ f }: { f: DataValueFile }) {
  return (
    <>
      <p className="step-note">Ranges are homes likely permitted over five years, relative to current law: the low and high ends {RANGE_CHANCE}. "Range if measured" keeps the same middle figure; where the real value lands would move the middle figure too. Part of every range comes from the simulated futures themselves and from inputs acting together, which no single dataset removes.</p>
      <p className="step-note"><strong>How this is worked out:</strong> {f.method}</p>
      {f.kansas_check && <p className="step-note" data-kansas-check="1"><strong>Checked:</strong> {f.kansas_check.text}</p>}
      <p className="step-note"><strong>Costs:</strong> {f.cost_note}</p>
    </>
  );
}

/** The state page section: the state's rows and the notes, with a link to every state's table. */
export function DataValueSection({ abbr, stateName }: { abbr: string; stateName: string }) {
  const { f, err } = useDataValue();
  const s = f?.states.find((x) => x.abbr === abbr) ?? null;
  return (
    <section className="panel" aria-labelledby="dv-title" id="data-value-panel">
      <h2 id="dv-title">What better data would buy: {stateName}</h2>
      {err && <p role="alert" className="panel-error">This section could not be loaded, so nothing is shown.</p>}
      {!err && !f && <p aria-live="polite">Loading.</p>}
      {f && !s && <p className="na">Not worked out for {stateName}: it needs the state's published reform runs with their sensitivity step.</p>}
      {f && s && <>
        <Lead row={s.rows[0]} state={s.name} />
        <DataValueTable states={[s]} caption={`${stateName}: estimated effect of measuring one input locally, where comparable`} />
        <DataValueNotes f={f} />
        <p className="step-note"><a href={`${BASE}data-value/`}>Compare all states in this study</a>.</p>
      </>}
    </section>
  );
}

export function DataValuePage() {
  const { f, err } = useDataValue();
  if (err) return <div role="alert" className="panel panel-error"><h1>What better data would buy</h1><p>This page could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading.</p>;
  const lead = f.states[0]?.rows[0];
  return (
    <div className="state-page dv-page">
      <h1>What better data would buy</h1>
      <p className="landing-lede">Much of each range comes from inputs the model borrows from other places, such as California's ADU permits or Portland's middle housing. Where the study covers the same units and places as the result, compare what local data might change, who could collect it and what that might cost.</p>
      {lead && <Lead row={lead} state={f.states[0]!.name} />}
      <DataValueTable states={f.states} caption={`Estimated effect of measuring one input locally in ${f.states.length} ${f.states.length === 1 ? "state" : "states"}, where comparable`} />
      <DataValueNotes f={f} />
      <section className="panel reproduce" aria-labelledby="dv-check">
        <h2 id="dv-check">Check it yourself</h2>
        <ul className="sc-files">
          <li>The inputs, what would measure each, who would collect it and the cost bands: <code>{f.catalogue}</code></li>
          <li>The command that rebuilds this page from the published runs: <code>{f.command}</code></li>
          <li>The Kansas check, re-running the model with the input held at five points across its range: <code>{f.check}</code></li>
          {f.sources.map((s) => <li key={`${s.state}-${s.run}`}>{s.state} run {s.run_id}: <code>{s.path}</code></li>)}
        </ul>
      </section>
    </div>
  );
}
