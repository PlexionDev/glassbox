import { StateOptions } from "./StateOptions.tsx";
/**
 * The state page (/states/, D-353): for each state with a state panel, the current-law baseline panel (what is likely
 * to be permitted if nothing changes, with the laws already in the baseline) and the data panel (what data the state
 * has, what the run used, what is missing and how each gap was filled), plus the district map shaded by a benchmark.
 * Reads app/public/bundles/<abbr>/state_panel.json (lib/statePanel.ts) and the state's district bundle; every figure
 * shows its run and pointer on hover and in the sources list.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { formatCount } from "../../lib/stats.ts";
import { coverageText, fiscalFolderOf, hasStatePanel } from "../../lib/coverage.ts";
import { NOT_AVAILABLE, citeText, filledClass, panelPlain, parseStatePanel, rangeText, rankedCounties, type StatePanelFile } from "../../lib/statePanel.ts";
import { BundleGate } from "./BundleGate.tsx";
import { NotCovered } from "./NotCovered.tsx";
import { DistrictMap } from "./DistrictMap.tsx";
import { readParam, writeParams } from "./url.ts";
import { useStateIndex } from "./useAnswers.ts";
import { FiscalPanel } from "./FiscalPanel.tsx";
import { FISCAL_STATES, parseFiscal, scenarioFor, type FiscalBundle } from "../../lib/fiscal.ts";
import { backtests, bustCoverage, parseDisplayFigures, stateCoverage, type DisplayFiguresFile } from "../../lib/displayFigures.ts";
import { FACT_LABELS, RANGE_CHANCE, trackFact } from "../../lib/knownFacts.ts";
import { BustCoverage } from "./workspace/RangeContext.tsx";
import { namedCodes, plainCodes } from "../../lib/plain.ts";
import { BaselineLawsPanel } from "./BaselineLawsPanel.tsx";
import { FigureSources } from "./Provenance.tsx";
import { STATE_SPREAD_WHY, SPREAD_TITLE, parseSpread, stateSpreadParts, type SpreadState } from "../../lib/spread.ts";
import { DataGradeCard, DataGradeTable, RangeHoldTable } from "./DataGrade.tsx";
import { DataValueSection } from "./DataValue.tsx";

/** D-542 follow-up: where this state's current-law figure sits among other reasonable ways of running it. X and Y
 * carry their pointer into bundles/spread.json, the copy of the committed spread record. */
function SpreadLine({ abbr, s }: { abbr: string; s: SpreadState }) {
  const [a, x, b, y, c] = stateSpreadParts(s);
  return (
    <>
      <p className="step-note" data-spread-line={abbr}>{a}<span data-src="spread" data-path={`/state_lines/${abbr}/min`}>{x}</span>{b}<span data-src="spread" data-path={`/state_lines/${abbr}/max`}>{y}</span>{c}</p>
      <p className="step-note">{STATE_SPREAD_WHY} <a href={`${BASE}methods/#choices`}>{SPREAD_TITLE}</a></p>
    </>
  );
}

/** The public-budget scenarios a state page offers (current law and the five benchmarks). */
const FISCAL_CHOICES: { id: string; label: string }[] = [
  { id: "current", label: "Current law" }, { id: "adu", label: "ADU benchmark" }, { id: "middle", label: "Missing-middle benchmark" },
  { id: "parking", label: "Parking benchmark" }, { id: "tod", label: "Transit-oriented benchmark" }, { id: "fees", label: "Fee benchmark" },
];

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);

function Fig({ p, c }: { p: StatePanelFile; c: StatePanelFile["baseline"]["state"]["five_year"] | null }) {
  return c ? <span title={namedCodes(citeText(p, c))} data-src={citeText(p, c)}>{rangeText(c)}</span> : <span className="na">{NOT_AVAILABLE}</span>;
}

export function StatePanels() {
  const { index, error: indexError } = useStateIndex();
  // D-460 (states lane): every listed state with a state data panel, from the index (not a fixed list)
  const states = (index?.states ?? []).filter(s => s.abbr === "PA" || hasStatePanel(s));
  const asked = readParam("state")?.toUpperCase() ?? null;
  const gradeHash = /^#(data-grades|grade-title)$/.test(window.location.hash) ? window.location.hash : "";
  const [abbr, setAbbr] = useState<string>(asked && /^[A-Z]{2}$/.test(asked) ? asked : gradeHash ? "PA" : "KS");
  const entry = states.find((s) => s.abbr === abbr) ?? null;
  const hasPanel = !!entry && hasStatePanel(entry);
  const fiscalFolder = hasPanel ? fiscalFolderOf(abbr, index, FISCAL_STATES) : null;
  // front lane: a state this page does not have (Pennsylvania's figures are in the workspace) gets the availability
  // panel until another state is chosen, instead of a failed load
  const away = index && !entry ? abbr : null;
  const [panel, setPanel] = useState<StatePanelFile | null>(null);
  // D-542 follow-up: the spread record's copy; if it fails to load, the line is simply left out
  const [spread, setSpread] = useState<ReturnType<typeof parseSpread> | null>(null);
  useEffect(() => { reader.json("spread.json").then((x) => setSpread(parseSpread(x))).catch(() => setSpread(null)); }, []);
  const [err, setErr] = useState<string | null>(null);
  const [chamber, setChamber] = useState<"house" | "senate">("house");
  const [allCounties, setAllCounties] = useState(false);
  const [fiscal, setFiscal] = useState<FiscalBundle | null>(null);
  const [fiscalErr, setFiscalErr] = useState<string | null>(null);
  const [fiscalPolicy, setFiscalPolicy] = useState<string>(() => readParam("budget") ?? "current");
  const [figs, setFigs] = useState<DisplayFiguresFile | null>(null);
  useEffect(() => { reader.json("display_figures.json").then((x) => setFigs(parseDisplayFigures(x))).catch(() => setFigs(null)); }, []);
  // Keep an incoming grade link intact until its asynchronous content exists.
  useEffect(() => {
    if (gradeHash && abbr === (asked ?? "PA") && fiscalPolicy === (readParam("budget") ?? "current")) return;
    writeParams({ state: abbr, budget: fiscalPolicy === "current" ? null : fiscalPolicy });
  }, [abbr, fiscalPolicy, gradeHash, asked]);
  useEffect(() => {
    if (!gradeHash || !entry || (gradeHash === "#data-grades" && hasPanel && !panel && !err)) return;
    document.getElementById(gradeHash.slice(1))?.scrollIntoView();
  }, [gradeHash, entry, hasPanel, panel, err]);
  useEffect(() => {
    let live = true;
    setFiscal(null); setFiscalErr(null);
    const f = fiscalFolder;
    if (f) reader.json(`${f}/fiscal.json`).then((x) => live && setFiscal(parseFiscal(x))).catch((e: unknown) => live && setFiscalErr(String(e)));
    return () => { live = false; };
  }, [abbr, fiscalFolder]);
  useEffect(() => {
    let live = true;
    setPanel(null); setErr(null);
    if (!hasPanel) return;
    reader.json(`${abbr.toLowerCase()}/state_panel.json`).then((x) => live && setPanel(parseStatePanel(x))).catch((e: unknown) => live && setErr(String(e)));
    return () => { live = false; };
  }, [abbr, hasPanel]);
  // D-550 follow-up: a district row reads by its name (Vermont's "Rutland-10"), not its census short code
  const [distNames, setDistNames] = useState<Record<string, string>>({});
  useEffect(() => {
    let live = true;
    setDistNames({});
    if (!hasPanel || !entry?.districts) return;
    reader.json(`${abbr.toLowerCase()}/districts/districts.json`).then((x) => live && setDistNames(Object.fromEntries((x as { district: string; chamber: string; name: string }[])
      .map((r) => [`${r.chamber}:${r.district}`, r.name.replace(/ (State House|State Senate|Senatorial|Assembly|House|Senate) District$/i, "").replace(/^(State House|State Senate) District /i, "")])))).catch(() => undefined);
    return () => { live = false; };
  }, [abbr, hasPanel, entry?.districts]);

  const p = panel?.abbr === abbr ? panel : null;
  const counties = p ? rankedCounties(p) : [];
  const shown = allCounties ? counties : counties.slice(0, 10);
  const only = entry?.coverage?.chambers.length === 1 ? entry.coverage.chambers[0] as "house" | "senate" : null; // Nebraska: one chamber
  const dists = p ? p.baseline.districts[only ?? chamber] : [];
  const years = p?.baseline.years ?? [];

  return (
    <div className="state-page">
      <h1>State baseline and data</h1>
      <p className="landing-lede">See how many homes may be permitted under current law over the next five years and which local records support that estimate.</p>
      {indexError && <p role="alert" className="panel panel-error">The state list could not be loaded: {indexError}</p>}
      <label className="field">State{" "}
        <select value={abbr} onChange={(e) => setAbbr(e.target.value)} aria-label="State">
          {away && <option value={away} disabled>Choose a state</option>}
          <StateOptions rows={states} />
        </select>
      </label>
      {entry?.coverage && <p className="step-note" data-coverage={entry.coverage.level}>Coverage: {coverageText(entry.coverage)}</p>}
      {!away && entry?.grade && <DataGradeCard name={entry.name} abbr={entry.abbr} grade={entry.grade} />}
      {away && <NotCovered abbr={away} page="The state data page" covered={states} hrefFor={(a) => `${BASE}states/?state=${a}`} stateData={false} />}
      {abbr === "PA" && <p><a href={`${BASE}workspace/?state=PA&policy=current`}>Open Pennsylvania’s current-law estimate in the workspace</a> · <a href={`${BASE}workspace/?state=PA&policy=hb2186#ws-pa-housing`}>Housing costs, funding and recent laws</a></p>}
      {!away && err && <p role="alert" className="panel panel-error">This state's panel could not be loaded: {err}</p>}
      {hasPanel && !p && !err && <p aria-live="polite">Loading the state panel.</p>}
      {!away && p && <>
        <p className={`mode-badge mode-${p.data_mode.mode}`} data-mode={p.data_mode.mode}><strong>{p.data_mode.label}</strong>: {p.data_mode.counted} {panelPlain(p.data_mode.confidence)}</p>
        <p className="step-note">{p.data_mode.rule}</p>

        <section className="panel" aria-labelledby="bp-title" id="baseline-panel">
          <h2 id="bp-title">Baseline panel: {p.state} under current law</h2>
          <p>If nothing changes, about <strong><Fig p={p} c={p.baseline.state.five_year} /></strong> are likely to be permitted in {p.state} over {years[0]} to {years[years.length - 1]} (typical economy). The figure falls inside its range {RANGE_CHANCE}; how often such ranges held the real count is below.</p>
          {spread?.state_lines?.[p.abbr] && p.abbr !== "PA" && p.abbr !== "MT" && <SpreadLine abbr={p.abbr} s={spread.state_lines[p.abbr]!} />}
          {/* D-480: what the back-tests measured for state ranges, beside the range */}
          {backtests(figs) && <p className="step-note">{FACT_LABELS.track}: {trackFact({ kind: "baseline", level: "state" }, { backtests: backtests(figs) })}</p>}
          <BustCoverage line={bustCoverage(figs)} className="step-note" />
          <BustCoverage line={stateCoverage(figs)} className="step-note" />
          {figs && <p className="step-note"><a href="#range-hold">How the ranges held in calm and bust years</a>, in a table below.</p>}
          <FigureSources label="Show sources" meta={{
            id: "baseline", topic: "baseline",
            title: `${p.state}: homes likely permitted under current law`,
            figure: `About ${rangeText(p.baseline.state.five_year)} likely permitted in ${p.state}, ${years[0]} to ${years[years.length - 1]}`,
            what: "median and range of homes likely permitted over five years under current law, typical economy",
            lines: [citeText(p, p.baseline.state.five_year), `bundles/${p.abbr.toLowerCase()}/state_panel.json#/baseline/state/five_year`],
          }} />
          <div className="table-wrap">
            <table className="data-table">
              <caption>Homes likely permitted per year, current law</caption>
              <thead><tr><th scope="col">Year</th><th scope="col" className="num">P10</th><th scope="col" className="num">Median</th><th scope="col" className="num">P90</th></tr></thead>
              <tbody>{p.baseline.state.by_year.map((c, i) => <tr key={years[i]} title={namedCodes(citeText(p, c))}><th scope="row">{years[i]}</th><td className="num">{formatCount(c.q[0])}</td><td className="num">{formatCount(c.q[1])}</td><td className="num">{formatCount(c.q[2])}</td></tr>)}</tbody>
            </table>
          </div>
          <h3>What is already in the baseline</h3>
          <p className="step-note">{p.laws_note}</p>
          {p.laws.length > 0 && <div className="table-wrap"><table className="data-table">
            <caption>State housing laws and their effect over five years</caption>
            <thead><tr><th scope="col">Law</th><th scope="col">Status</th><th scope="col">Effect over five years</th><th scope="col">In the path?</th></tr></thead>
            <tbody>{p.laws.map((l, i) => <tr key={i}>
              <td>{l.law}{l.clause ? `: ${l.clause}` : ""} <span className="step-note">({l.citation})</span>{l.reach && <span className="step-note" data-reach-note="1"> {l.reach}</span>}</td>
              <td>{l.status}</td>
              <td>{l.effect_label}: <Fig p={p} c={l.effect} /></td>
              <td>{l.in_trend}</td>
            </tr>)}</tbody>
          </table></div>}
          {entry?.grade?.layers.some(l => l.id === "law_ledger" && l.status === "yes") ? <BaselineLawsPanel key={abbr} abbr={abbr} /> : entry?.grade && <p className="step-note">Glassbox has no separate inventory of state housing laws here. Check existing requirements before interpreting a reform estimate.</p>}
          <h3>Counties</h3>
          <div className="table-wrap"><table className="data-table">
            <caption>{allCounties ? `All ${counties.length} counties` : `The ${shown.length} counties with the most homes`}, five years, current law</caption>
            <thead><tr><th scope="col">County</th><th scope="col" className="num">P10</th><th scope="col" className="num">Median</th><th scope="col" className="num">P90</th></tr></thead>
            <tbody>{shown.map((c) => <tr key={c.geoid} title={namedCodes(citeText(p, c.five_year))}><th scope="row">{c.name}</th><td className="num">{formatCount(c.five_year.q[0])}</td><td className="num">{formatCount(c.five_year.q[1])}</td><td className="num">{formatCount(c.five_year.q[2])}</td></tr>)}</tbody>
          </table></div>
          <button type="button" className="ws-more" onClick={() => setAllCounties((x) => !x)}>{allCounties ? "Show the top 10" : `Show all ${counties.length} counties`}</button>
          <h3>Legislative districts</h3>
          <label className="field">Chamber{" "}
            <select value={only ?? chamber} onChange={(e) => setChamber(e.target.value as "house" | "senate")}>{entry?.coverage?.chambers.length !== 1 && <option value="house">House</option>}<option value="senate">Senate</option></select>
          </label>
          {dists.length ? <details><summary>{dists.length} {(only ?? chamber) === "house" ? "House" : "Senate"} districts, five years, current law</summary>
            <div className="table-wrap"><table className="data-table">
              <thead><tr><th scope="col">District</th><th scope="col" className="num">P10</th><th scope="col" className="num">Median</th><th scope="col" className="num">P90</th></tr></thead>
              <tbody>{dists.map((d) => <tr key={d.district} title={namedCodes(citeText(p, d.five_year))}><th scope="row">{Number(d.district) || distNames[`${only ?? chamber}:${d.district}`] || d.district}</th><td className="num">{formatCount(d.five_year.q[0])}</td><td className="num">{formatCount(d.five_year.q[1])}</td><td className="num">{formatCount(d.five_year.q[2])}</td></tr>)}</tbody>
            </table></div></details> : <p className="na">Districts: {entry?.coverage?.districts_note ?? NOT_AVAILABLE}</p>}
          {dists.length > 0 && entry?.coverage?.districts_note && <p className="step-note">{entry.coverage.districts_note}</p>}
          <p className="step-note">{p.baseline.note}</p>
        </section>

        <section className="panel" aria-labelledby="fp-title" id="fiscal-panel">
          <h2 id="fp-title">Public budgets: {p.state}</h2>
          {fiscalFolder ? <>
            <label className="field">Policy{" "}
              <select value={fiscalPolicy} onChange={(e) => setFiscalPolicy(e.target.value)} aria-label="Policy for public budgets">
                {FISCAL_CHOICES.filter((c) => !fiscal || scenarioFor(fiscal, c.id)).map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
              </select>
            </label>
            {(fiscal || fiscalErr) ? <FiscalPanel b={fiscal} file={`app/public/bundles/${fiscalFolder}/fiscal.json`} stateName={p.state} policy={fiscalPolicy} geo={{ kind: "state", id: null }} yours={false} economy="typical" loadError={fiscalErr} />
              : <p aria-live="polite">Loading the public budgets.</p>}
          </> : <FiscalPanel b={null} file="" stateName={p.state} policy="current" geo={{ kind: "state", id: null }} yours={false} economy="typical" />}
        </section>

        <section className="panel" aria-labelledby="dp-title" id="data-panel">
          <h2 id="dp-title">Data panel: what {p.state} has, what was used, what is missing</h2>
          <div className="table-wrap"><table className="data-table data-panel">
            <thead><tr><th scope="col">Input</th><th scope="col">Available</th><th scope="col">Used</th><th scope="col">Missing</th><th scope="col">How the gap was filled</th></tr></thead>
            <tbody>{p.data_panel.map((r) => <tr key={r.id} data-row={r.id}>
              <th scope="row">{r.input}</th><td data-label="Available">{r.available}</td><td data-label="Used">{r.used}</td><td data-label="Missing">{r.missing}</td>
              <td data-label="How the gap was filled"><span className={`filled filled-${filledClass(r.filled)}`}>{r.filled}</span>. {panelPlain(plainCodes(r.how))}</td>
            </tr>)}</tbody>
          </table></div>
          {p.zoning_note && <p className="step-note" data-zoning-note="1"><strong>Zoning share:</strong> {p.zoning_note}</p>}
          <p className="step-note">{plainCodes(p.ranges_note)}</p>
        </section>

        <DataValueSection abbr={p.abbr} stateName={p.state} />

        <section aria-labelledby="map-title">
          <h2 id="map-title">District map: {p.state}</h2>
          <p className="step-note">Shaded by the added homes under a benchmark, by district (the state's district bundle). <a href={`${BASE}map/?state=${p.abbr}`}>Open the full district map</a>.</p>
          <BundleGate url={`${BASE}bundles/${p.abbr.toLowerCase()}/districts`} stateAbbr={p.abbr}>{(b) => <DistrictMap bundle={b} stateAbbr={p.abbr} />}</BundleGate>
        </section>

        <section className="panel reproduce" aria-labelledby="runs-title">
          <h2 id="runs-title">Sources: the runs behind this page</h2>
          <p className="step-note">{plainCodes(p.about)}</p>
          <FigureSources label="Show the runs and their sources" meta={{
            id: "runs", topic: "baseline",
            title: `${p.state}: state page`,
            figure: `The runs behind the ${p.state} page`,
            what: "every figure on this page, read from these runs",
            lines: Object.values(p.runs).map((r) => `run ${r.run_id} (${r.path})`).concat(`bundles/${p.abbr.toLowerCase()}/state_panel.json#/runs`),
          }} />
        </section>
      </>}
      {!away && <RangeHoldTable figs={figs} />}
      {index && !away && <DataGradeTable index={index} base={BASE} />}
    </div>
  );
}
