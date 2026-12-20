/**
 * The "Public budgets" panel (win plan N7, W8a; D-357), shared by the workspace results and the state page.
 *
 * What: for the policy and area in scope, revenue and costs for each level of government (state, county, municipality,
 *       school district) in two readings side by side ("new residents only", the default, and "every occupant
 *       counted", the bound on costs), a per-level net in each reading, one-time amounts
 *       kept apart from yearly ones, the statewide lines and the labelled sensitivities on demand, what is counted and
 *       what is not, which way each remaining bias leans, the consistency check, and every formula and assumption with
 *       its label and source. Every figure is read as stored from bundles/<abbr>/fiscal.json (lib/fiscal.ts) and shows
 *       its exact value and pointer on hover and in the sources view. Areas or states without fiscal figures read
 *       "not available"; districts read "not available for districts (counted by county)". Neutral words only.
 * Inputs: the bundle (null when the state has none), the policy, the area, and whether your assumptions are on.
 */
import { namedCodes, plainCodes } from "../../lib/plain.ts";
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { FISCAL_TEXT, LEVELS, closureRows, districtFile, exactWords, fiscalAbbr, fiscalView, scenarioFor, isMiddle, marketValueSchool, paramValue, dollars, signRows, signSentence, type Cell, type FiscalBundle, type Reading } from "../../lib/fiscal.ts";
import { formatCount } from "../../lib/stats.ts";
import { rangeBetween } from "../../lib/knownFacts.ts";
import { Fig, PanelSources } from "./workspace/Sources.tsx";

const words = (s: string) => plainCodes(s);
const pct = (v: number) => `${(100 * v).toFixed(1)}%`;

function CellView({ c, file }: { c: Cell; file: string }) {
  if ("text" in c) return <span className="fiscal-na">{c.text}</span>;
  const src = `${c.fig.file ?? file}#${c.fig.ptr} (${exactWords(c.fig)})`;
  return <Fig src={src}><strong>{dollars(c.fig.q[1])}</strong><span className="fiscal-range">{dollars(c.fig.q[0])} to {dollars(c.fig.q[2])}</span></Fig>;
}

function ReadingTable({ r, file }: { r: Reading; file: string }) {
  const applied = r.note === null;
  return (
    <div className="fiscal-reading" data-fiscal-reading={r.id} data-default={r.isDefault ? "true" : "false"}>
      <p className="fiscal-reading-head">{r.label}{r.isDefault ? " (default)" : ""}</p>
      <p className="ws-note">{r.plain}.</p>
      {applied ? <div className="fiscal-wrap"><table className="fiscal-table">
        <caption>Dollars a year once the homes are lived in: median, then the {FISCAL_TEXT.range} (P10 to P90)</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">Revenue</th><th scope="col" className="num">Costs</th><th scope="col" className="num">Net for this level</th></tr></thead>
        <tbody>{r.rows.map((x) => <tr key={x.level} data-fiscal-level={x.level}>
          <th scope="row">{x.label}</th>
          <td className="num" data-col="revenue"><CellView c={x.revenue} file={file} /></td>
          <td className="num" data-col="costs"><CellView c={x.costs} file={file} /></td>
          <td className="num" data-col="net"><CellView c={x.net} file={file} /></td>
        </tr>)}</tbody>
      </table></div> : <p className="fiscal-na" data-not-applied="true">Not applied: {words(r.note!.replace(/^not applied:\s*/, ""))}.</p>}
    </div>
  );
}

export function FiscalPanel({ b, file, stateName, policy, geo, yours, economy, loadError, areaName, textNote = null }: {
  b: FiscalBundle | null; file: string; stateName: string; policy: string; geo: { kind: string; id: string | null };
  yours: boolean; economy: string; loadError?: string | null; areaName?: string;
  /** r6fix (D-557): with a pasted bill text on the page, which text these amounts are for */
  textNote?: string | null;
}) {
  // D-402: a district's figures live in the scenario's district file, loaded when a district is in scope
  const dkey = b && (geo.kind === "house" || geo.kind === "senate") ? scenarioFor(b, policy)?.key ?? null : null;
  const dpath = dkey && (b!.scenarios[dkey] as { districts?: { file?: string } } | undefined)?.districts?.file ? districtFile(fiscalAbbr(b!.state_fips), dkey) : null;
  const [dd, setDd] = useState<{ path: string; data: unknown } | null>(null);
  useEffect(() => {
    if (!dpath) return;
    let live = true;
    fetchReader(`${import.meta.env.BASE_URL}bundles`).json(dpath.replace(/^app\/public\/bundles\//, "")).then((x) => { if (live) setDd({ path: dpath, data: x }); }).catch(() => { if (live) setDd({ path: dpath, data: null }); });
    return () => { live = false; };
  }, [dpath]);
  const v = fiscalView(b, policy, geo, stateName, areaName, dd && dd.path === dpath ? dd.data ?? undefined : undefined);
  const flags = <>
    {textNote && <p className="fiscal-flag" data-fiscal-text="reviewed">{textNote}</p>}
    {yours && <p className="fiscal-flag" data-fiscal-yours="true">{FISCAL_TEXT.yours}</p>}
    {economy !== "typical" && <p className="fiscal-flag" data-fiscal-economy="true">{FISCAL_TEXT.economy}</p>}
  </>;
  if (loadError) return <div className="fiscal-panel" data-fiscal="error"><p role="alert" className="ws-note">The public budgets file could not be loaded: {loadError}</p></div>;
  if (!v.ok || !b) return (
    <div className="fiscal-panel" data-fiscal="na">
      <p className="fiscal-lead">{FISCAL_TEXT.headline}</p>
      <p className="fiscal-na" data-fiscal-na="true">Public budgets: {v.ok ? "none worked out for this view" : v.why}.</p>
    </div>
  );
  const closure = closureRows(b);
  const tol = b.closure?.tolerance_all_revenue_form;
  const params = b.parameters;
  const hs = b.scenarios[v.scenario]!.homes_source;
  const signs = signRows(v);
  const shareParam = params.find((p) => p.id === "new_resident_share_local");
  const share = shareParam ? paramValue(shareParam) : null;
  const mv = marketValueSchool(b, v);
  return (
    <div className="fiscal-panel" data-fiscal="ok" data-fiscal-scenario={v.scenario} data-fiscal-area={v.area}>
      <p className="fiscal-lead">{FISCAL_TEXT.headline}</p>
      {flags}
      {v.homes && <p>{words(v.scenarioLabel)} · {v.name}. The five-year estimate behind the budget is <Fig src={`${v.homes.file ?? file}#${v.homes.ptr} (${exactWords(v.homes).replace(" dollars", " homes")})`}><strong>{formatCount(v.homes.q[1])}</strong> homes, {rangeBetween(formatCount(v.homes.q[0]), formatCount(v.homes.q[2]))}</Fig>. The budget uses samples from the stored range, so its median may differ slightly from the main result.</p>}
      {isMiddle(b, v.scenario) && <p className="fiscal-flag" data-fiscal-middle="true">{FISCAL_TEXT.middle}</p>}
      <p>Annual revenue includes property taxes and other receipts once the homes are occupied. One-time revenue covers construction taxes and fees, where counted, over all five years.</p>
      {v.lines.length > 0 ? <details className="fiscal-details" data-fiscal-details="lines">
        <summary>See taxes, fees and service costs by type for {stateName}</summary>
        <p className="ws-note">These statewide figures use the default assumptions. Each line shows its own median and range. The medians need not add up to the median total.</p>
        {([["revenue", "Yearly revenue after occupancy"], ["one_time", "One-time receipts over five years"], ["costs", "Yearly service costs after occupancy"]] as const).map(([kind, title]) =>
          <div key={kind} className="fiscal-wrap"><table className="fiscal-table">
            <caption>{title}</caption>
            <thead><tr><th scope="col">Government</th><th scope="col">Source or use</th><th scope="col" className="num">Dollars</th></tr></thead>
            <tbody>{v.lines.filter(l => l.kind === kind).map((l) => <tr key={l.level + l.label} data-fiscal-level={l.level}>
              <td>{LEVELS.find(x => x.id === l.level)!.label}</td>
              <th scope="row">{l.label}</th>
              <td className="num"><CellView c={l.cell} file={file} />{l.note && <span className="fiscal-range" data-fiscal-line-note="true" title={namedCodes(`${file}#/tax_line_notes`)}>{l.note}</span>}</td>
            </tr>)}</tbody>
          </table></div>)}
      </details> : <p className="ws-note">This area has totals by level of government. Choose the whole state for the breakdown by tax and fee.</p>}
      <p>{FISCAL_TEXT.levels} {FISCAL_TEXT.state}</p>
      <p className="ws-note" data-fiscal-range="assumptions">{FISCAL_TEXT.rangeNote}</p>
      <h3>Yearly revenue and service costs by government</h3>
      <p className="ws-note">{FISCAL_TEXT.readings}</p>
      <div className="fiscal-readings">{v.readings.map((r) => <ReadingTable key={r.id} r={r} file={file} />)}</div>
      {v.countyRangesNote && <p className="ws-note">{v.countyRangesNote}</p>}
      {v.districtNotes?.map((t) => <p key={t} className="ws-note" data-fiscal-district="1">{t}</p>)}

      <h3>Does revenue cover local costs under both assumptions?</h3>
      <p className="ws-note">{FISCAL_TEXT.signLead}{share ? ` Assumed share: ${share}.` : ""}</p>
      {signs.length > 0 && <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="sign">
        <caption>Net a year for each local level in the two stored readings: median, then the {FISCAL_TEXT.range}, and where the range sits against zero</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">Default (share over its assumed range)</th><th scope="col" className="num">Every occupant counted (share one)</th><th scope="col">Sign</th></tr></thead>
        <tbody>{signs.map((r) => <tr key={r.level} data-fiscal-level={r.level} data-flips={r.flips ? "true" : "false"}>
          <th scope="row">{r.label}</th>
          <td className="num"><CellView c={r.def} file={file} /> <span className="fiscal-range">{r.defSign ?? ""}</span></td>
          <td className="num"><CellView c={r.gross} file={file} /> <span className="fiscal-range">{r.grossSign ?? ""}</span></td>
          <td>{r.flips ? "changes with the share" : r.defSign === r.grossSign ? "same in both" : "not settled by the share"}</td>
        </tr>)}</tbody>
      </table></div>}
      <p data-fiscal-sign="sentence">{signSentence(signs)}</p>

      <h3>One-time taxes and fees during construction</h3>
      <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="one-time">
        <caption>Dollars over the five years: median, then the {FISCAL_TEXT.range} (P10 to P90). Kept apart from the yearly amounts and not added to them.</caption>
        <thead><tr><th scope="col">Level</th><th scope="col" className="num">One-time revenue</th></tr></thead>
        <tbody>{v.oneTime.map((o) => <tr key={o.level} data-fiscal-level={o.level}><th scope="row">{o.label}</th><td className="num"><CellView c={o.cell} file={file} /></td></tr>)}</tbody>
      </table></div>

      <details className="fiscal-details" data-fiscal-details="sensitivities">
        <summary>Sensitivities, statewide: other readings of the same homes (median, then the {FISCAL_TEXT.range})</summary>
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
      {v.stateTaxNotes.length > 0 ? <ul className="fiscal-list" data-fiscal-rates="notes">{v.stateTaxNotes.map((t, i) => <li key={i} title={namedCodes(`${file}#/state_tax_lines`)}>{t}</li>)}</ul>
        : v.ratesMissing && <p className="fiscal-flag" data-fiscal-rates="missing">No published state tax rates are recorded for {stateName}, so its sales, income and transfer tax lines are left out.</p>}
      <h3>Which way the remaining biases lean</h3>
      <p className="fiscal-reading-head">Leaning toward a higher local net (in the policy's favour)</p>
      <ul className="fiscal-list" data-fiscal-bias="high">{FISCAL_TEXT.biasesHigh.map((x) => <li key={x}>{x}</li>)}</ul>
      <p className="fiscal-reading-head">Leaning toward a lower local net</p>
      <ul className="fiscal-list" data-fiscal-bias="low">{FISCAL_TEXT.biasesLow.map((x) => <li key={x}>{x}</li>)}</ul>
      <p className="fiscal-reading-head">Either way, or larger in size</p>
      <ul className="fiscal-list" data-fiscal-bias="other">{[...FISCAL_TEXT.biasesOther, ...(isMiddle(b, v.scenario) ? [FISCAL_TEXT.middle] : [])].map((x) => <li key={x}>{x}</li>)}</ul>
      <p data-fiscal-bias="overall"><strong>{FISCAL_TEXT.biasesOverall}</strong></p>
      <h3>Valuation</h3>
      <p data-fiscal-valuation="true">{FISCAL_TEXT.valuation}</p>
      {mv && <p className="ws-note" data-fiscal-mv-school={mv.changes ? "changes" : "same"}>Statewide, under the market-value reading, school districts' revenue a year has a median of <Fig src={`${file}#${mv.revenue.ptr} (${exactWords(mv.revenue)})`}>{dollars(mv.revenue.q[1])}</Fig> and their costs a median of <Fig src={`${file}#${mv.costs.ptr} (${exactWords(mv.costs)})`}>{dollars(mv.costs.q[1])}</Fig>; the default reading's school net has a median of <Fig src={`${file}#${mv.net.ptr} (${exactWords(mv.net)})`}>{dollars(mv.net.q[1])}</Fig>. {mv.changes ? "So the school net's sign changes with the valuation basis." : "The school net's median is on the same side of zero under both valuations."} The market-value reading stores revenue and costs, not a net, so its medians are compared here, not subtracted.</p>}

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
        {Object.entries(b.formulas).map(([k, f]) => <p key={k} className="fiscal-formula" title={namedCodes(`${file}#/formulas/${k}`)}><strong>{k.replace(/_/g, " ")}</strong>: {words(f)}</p>)}
        <h4>Assumptions and inputs</h4>
        <div className="fiscal-wrap"><table className="fiscal-table" data-fiscal-table="parameters">
          <thead><tr><th scope="col">Input</th><th scope="col">Value</th><th scope="col">Label</th><th scope="col">Source or reason</th></tr></thead>
          <tbody>{params.map((p, i) => <tr key={`${p.id}-${i}`} title={namedCodes(`${file}#/parameters/${i}`)} data-label={p.label}>
            <td>{p.id.replace(/_/g, " ")}</td><td>{paramValue(p)}</td><td><span className="fiscal-label">{p.label}</span></td>
            <td>{[p.source, p.citation, p.why ?? p.note].filter(Boolean).map((x) => words(String(x))).join("; ")}</td>
          </tr>)}</tbody>
        </table></div>
        <h4>Left out, and why</h4>
        <ul className="fiscal-list">{b.not_available.map((x) => <li key={x}>{words(x)}</li>)}</ul>
        <h4>Cautions as stored</h4>
        <ul className="fiscal-list">{b.cautions.map((x) => <li key={x}>{words(x)}</li>)}</ul>
      </details>

      <PanelSources panel="fiscal" lines={[
        `Public budgets: ${file} (a pruned copy of ${b._bundle.source.path} at the same JSON Pointers, SHA-256 ${b._bundle.source.sha256}), built by node app/scripts/build-fiscal.ts`,
        `This area: ${v.homes?.file ?? file}#${v.base}`,
        `Homes: ${hs.file}#${hs.pointer} (run ${hs.run_id}); ${words(hs.note ?? "")}`,
        `Calculation: pipeline/fiscal.py with pipeline/fiscal_assumptions.yaml; rebuild: ${b.built_by}`,
        "The public budget method and both reviews are documented in the fiscal assumptions and source records.",
      ].map(line => namedCodes(line))} />
    </div>
  );
}
