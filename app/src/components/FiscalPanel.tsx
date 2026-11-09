/**
 * The "Public budgets" panel (win plan N7, W8a; D-357), shared by the workspace results and the state page.
 *
 * What: for the policy and area in scope, revenue and costs for each level of government (state, county, municipality,
 *       school district) in two readings side by side ("new residents only", the default, and "every occupant
 *       counted", the bound on costs), a per-level net only inside the reading that stores one, one-time amounts
 *       kept apart from yearly ones, the statewide lines and the labelled sensitivities on demand, what is counted and
 *       what is not, which way each remaining bias leans, the consistency check, and every formula and assumption with
 *       its label and source. Every figure is read as stored from bundles/<abbr>/fiscal.json (lib/fiscal.ts) and shows
 *       its exact value and pointer on hover and in the sources view. Areas or states without fiscal figures read
 *       "not available"; districts read "not available for districts (counted by county)". Neutral words only.
 * Inputs: the bundle (null when the state has none), the policy, the area, and whether your assumptions are on.
 */
import { plainCodes } from "../../lib/plain.ts";
import { FISCAL_TEXT, LEVELS, closureRows, exactWords, fiscalView, paramValue, dollars, type Cell, type FiscalBundle, type Reading } from "../../lib/fiscal.ts";
import { formatCount } from "../../lib/stats.ts";
import { Fig, PanelSources } from "./workspace/Sources.tsx";

const words = (s: string) => plainCodes(s);
const pct = (v: number) => `${(100 * v).toFixed(1)}%`;

function CellView({ c, file }: { c: Cell; file: string }) {
  if ("text" in c) return <span className="fiscal-na">{c.text}</span>;
  const src = `${file}#${c.fig.ptr} (${exactWords(c.fig)})`;
  return <Fig src={src}><strong>{dollars(c.fig.q[1])}</strong><span className="fiscal-range">{dollars(c.fig.q[0])} to {dollars(c.fig.q[2])}</span></Fig>;
}

function ReadingTable({ r, file }: { r: Reading; file: string }) {
  const applied = r.note === null;
  return (
    <div className="fiscal-reading" data-fiscal-reading={r.id} data-default={r.isDefault ? "true" : "false"}>
      <p className="fiscal-reading-head">{r.label}{r.isDefault ? " (default)" : ""}</p>
      <p className="ws-note">{r.plain}.</p>
      {applied ? <div className="fiscal-wrap"><table className="fiscal-table">
        <caption>Dollars a year once the homes are lived in: median, then the 80% range</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">Revenue</th><th scope="col" className="num">Costs</th><th scope="col" className="num">Net for this level</th></tr></thead>
        <tbody>{r.rows.map((x) => <tr key={x.level} data-fiscal-level={x.level}>
          <th scope="row">{x.label}</th>
          <td className="num" data-col="revenue"><CellView c={x.revenue} file={file} /></td>
          <td className="num" data-col="costs"><CellView c={x.costs} file={file} /></td>
          <td className="num" data-col="net"><CellView c={x.net} file={file} /></td>
        </tr>)}</tbody>
      </table>{r.netNote && <p className="ws-note" data-fiscal-net-note="true">{r.netNote}</p>}</div> : <p className="fiscal-na" data-not-applied="true">Not applied: {words(r.note!.replace(/^not applied:\s*/, ""))}.</p>}
    </div>
  );
}

export function FiscalPanel({ b, file, stateName, policy, geo, yours, economy, loadError }: {
  b: FiscalBundle | null; file: string; stateName: string; policy: string; geo: { kind: string; id: string | null };
  yours: boolean; economy: string; loadError?: string | null;
}) {
  const v = fiscalView(b, policy, geo, stateName);
  const flags = <>
    {yours && <p className="fiscal-flag" data-fiscal-yours="true">{FISCAL_TEXT.yours}</p>}
    {economy !== "typical" && <p className="fiscal-flag" data-fiscal-economy="true">{FISCAL_TEXT.economy}</p>}
  </>;
  if (loadError) return <div className="fiscal-panel" data-fiscal="error"><p role="alert" className="ws-note">The public budgets file could not be loaded: {loadError}</p></div>;
  if (!v.ok || !b) return (
    <div className="fiscal-panel" data-fiscal="na">
      <p className="fiscal-lead">{FISCAL_TEXT.headline}</p>
      <p className="fiscal-na" data-fiscal-na="true">Public budgets: {v.ok ? "not available" : v.why}.</p>
    </div>
  );
  const closure = closureRows(b);
  const tol = b.closure?.tolerance_all_revenue_form;
  const params = b.parameters;
  const hs = b.scenarios[v.scenario]!.homes_source;
  return (
    <div className="fiscal-panel" data-fiscal="ok" data-fiscal-scenario={v.scenario} data-fiscal-area={v.area}>
      <p className="fiscal-lead">{FISCAL_TEXT.headline}</p>
      {flags}
      {v.homes && <p>These amounts rest on <Fig src={`${file}#${v.homes.ptr} (${exactWords(v.homes).replace(" dollars", " homes")})`}><strong>{formatCount(v.homes.q[1])}</strong> homes (80% range {formatCount(v.homes.q[0])} to {formatCount(v.homes.q[2])})</Fig> in {v.name} over five years ({words(v.scenarioLabel)}), drawn from the run's stored range, so they can differ slightly from the headline.</p>}
      <p>{FISCAL_TEXT.levels} {FISCAL_TEXT.state}</p>
      <h3>Yearly amounts by level of government: two readings</h3>
      <p className="ws-note">{FISCAL_TEXT.readings}</p>
      <div className="fiscal-readings">{v.readings.map((r) => <ReadingTable key={r.id} r={r} file={file} />)}</div>
      {v.countyRangesNote && <p className="ws-note">{v.countyRangesNote}</p>}

      <h3>One-time amounts while the homes are built</h3>
      <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="one-time">
        <caption>Dollars over the five years: median, then the 80% range. Kept apart from the yearly amounts and not added to them.</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">One-time revenue</th></tr></thead>
        <tbody>{v.oneTime.map((o) => <tr key={o.level} data-fiscal-level={o.level}><th scope="row">{o.label}</th><td className="num"><CellView c={o.cell} file={file} /></td></tr>)}</tbody>
      </table></div>

      {v.lines.length > 0 && <details className="fiscal-details" data-fiscal-details="lines">
        <summary>Each revenue and cost line, statewide (default reading)</summary>
        <div className="fiscal-wrap"><table className="fiscal-table">
          <thead><tr><th scope="col">Level</th><th scope="col">Line</th><th scope="col">Kind</th><th scope="col" className="num">Dollars</th></tr></thead>
          <tbody>{v.lines.map((l) => <tr key={`${l.level}-${l.kind}-${l.label}`} data-fiscal-level={l.level}><td>{LEVELS.find((x) => x.id === l.level)!.label}</td><td>{l.label}</td><td>{l.kind === "one_time" ? "one time, five years" : l.kind === "revenue" ? "revenue a year" : "costs a year"}</td><td className="num"><CellView c={l.cell} file={file} /></td></tr>)}</tbody>
        </table></div>
      </details>}

      <details className="fiscal-details" data-fiscal-details="sensitivities">
        <summary>Sensitivities, statewide: other readings of the same homes</summary>
        <p className="ws-note">Each reading changes one stated choice and shows revenue and costs by level. Statewide only.{v.area === "county" ? ` These are for ${stateName}, not ${v.name}.` : ""}</p>
        {v.sensitivities.map((s) => <div key={s.id} data-fiscal-sensitivity={s.id}>
          <h4>{s.name}</h4>
          <p className="ws-note">{words(s.label)}</p>
          <div className="fiscal-wrap"><table className="fiscal-table">
            <thead><tr><th scope="col">Level</th><th scope="col" className="num">Revenue a year</th><th scope="col" className="num">Costs a year</th></tr></thead>
            <tbody>{s.rows.map((x) => <tr key={x.level} data-fiscal-level={x.level}><th scope="row">{x.label}</th><td className="num"><CellView c={x.revenue} file={file} /></td><td className="num"><CellView c={x.costs} file={file} /></td></tr>)}</tbody>
          </table></div>
        </div>)}
      </details>

      <h3>What is counted and what is not</h3>
      <p>{FISCAL_TEXT.counted}</p>
      <p>{FISCAL_TEXT.notCounted}</p>
      {v.ratesMissing && <p className="fiscal-flag" data-fiscal-rates="missing">No published state tax rates are recorded for {stateName}, so its sales, income and transfer tax lines read not available.</p>}
      <h3>Which way the remaining biases lean</h3>
      <ul className="fiscal-list">{FISCAL_TEXT.biases.map((x) => <li key={x}>{x}</li>)}</ul>

      <h3>Consistency check (not validation)</h3>
      <p>{FISCAL_TEXT.check}</p>
      <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="check">
        <caption>Average existing home, statewide, weighted by residents: revenue minus costs as a share of revenue</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">Share of all revenue{tol !== undefined ? ` (checked against ${(100 * tol).toFixed(0)}%)` : ""}</th><th scope="col" className="num">Share of property tax (reported only)</th></tr></thead>
        <tbody>{closure.map((c) => <tr key={c.level}><th scope="row">{c.label}</th>
          <td className="num"><Fig src={`${file}#${c.allPtr} (${c.all})`}>{pct(c.all)}</Fig>{c.within === null ? "" : c.within ? ", within" : ", outside"}</td>
          <td className="num"><Fig src={`${file}#${c.ptPtr} (${c.pt})`}>{pct(c.pt)}</Fig></td></tr>)}</tbody>
      </table></div>

      <details className="fiscal-details" data-fiscal-details="formulas">
        <summary>Every formula and assumption, with its label and source</summary>
        <h4>Formulas</h4>
        {Object.entries(b.formulas).map(([k, f]) => <p key={k} className="fiscal-formula" title={`${file}#/formulas/${k}`}><strong>{k.replace(/_/g, " ")}</strong>: {words(f)}</p>)}
        <h4>Assumptions and inputs</h4>
        <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="parameters">
          <thead><tr><th scope="col">Input</th><th scope="col">Value</th><th scope="col">Label</th><th scope="col">Source or reason</th></tr></thead>
          <tbody>{params.map((p, i) => <tr key={`${p.id}-${i}`} title={`${file}#/parameters/${i}`} data-label={p.label}>
            <td>{p.id.replace(/_/g, " ")}</td><td>{paramValue(p)}</td><td><span className="fiscal-label">{p.label}</span></td>
            <td>{[p.source, p.citation, p.why ?? p.note].filter(Boolean).map((x) => words(String(x))).join("; ")}</td>
          </tr>)}</tbody>
        </table></div>
        <h4>Not available, and left out</h4>
        <ul className="fiscal-list">{b.not_available.map((x) => <li key={x}>{words(x)}</li>)}</ul>
        <h4>Cautions as stored</h4>
        <ul className="fiscal-list">{b.cautions.map((x) => <li key={x}>{words(x)}</li>)}</ul>
      </details>

      <PanelSources panel="fiscal" lines={[
        `Public budgets: ${file} (a pruned copy of ${b._bundle.source.path} at the same JSON Pointers, SHA-256 ${b._bundle.source.sha256}), built by node app/scripts/build-fiscal.ts`,
        `This area: ${file}#${v.base}`,
        `Homes: ${hs.file}#${hs.pointer} (run ${hs.run_id}); ${words(hs.note ?? "")}`,
        `Calculation: pipeline/fiscal.py with pipeline/fiscal_assumptions.yaml; rebuild: ${b.built_by}`,
        `Method record: ${b.decision} (fiscal method and its two reviews), D-357 (this panel)`,
      ]} codes={["D-354", "D-355", "D-356", "D-357"]} />
    </div>
  );
}
