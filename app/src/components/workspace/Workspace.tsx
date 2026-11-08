/**
 * The workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 to 4), /workspace/: one live view with linked areas: the
 * question bar (State, Geography, Policy, Economy), the timeline (Section 3), the map with the place list and the ranked
 * list (Section 4, Phase D), the policy panel, the funnel and the outputs. Choosing an area by clicking the map, from the
 * place list, from the ranked list or in the question bar scopes every panel to it; each panel prints the file and
 * pointer it reads for the area in scope (lib/scope.ts panelSources). The whole view is kept in the address (shareable).
 * Pennsylvania: every figure comes from app/public/bundles/pa (answers.json through the app's reader; history.json,
 * workspace.json and next_funnel.json, checked by the Rules Gate's number check). New Hampshire, where its outputs
 * exist: the state's figures from its answer bundle (parseAnswers) and its districts' from its district bundle
 * (loadBundle); the rest reads "not available". The national view reads app/public/bundles/hero.json.
 */
import { useEffect, useMemo, useState } from "react";
import { ECONOMY_LABEL, confidenceLabel, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import type { Bundle, Chamber } from "../../../lib/contract.ts";
import { fetchReader, loadBundle } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import { DISTRICT_CAVEAT, showDistrictCaveat, statFor } from "../../../lib/select.ts";
import {
  E191_NOTE, MAP_LEVELS, MEASURES, NOT_AVAILABLE, WORKSPACE_STATES, areaCsv, levelsFor, nhAreaRows, paAreaRows, panelSources, stateRows,
  type AreaRow, type HeroFile, type MapLevel, type Measure, type Place, type StateAbbr,
} from "../../../lib/scope.ts";
import {
  GEO_KINDS, POLICIES_BY_STATE, citeSource, forecastFor, geoName, historyFor, parseView, plainText, triple, viewQuery,
  type Cite, type Geo, type GeoKind, type HistoryFile, type PolicyId, type Q, type View, type WorkspaceFile,
} from "../../../lib/workspace.ts";
import { funnelFor, type NextFunnelFile } from "../../../lib/funnel.ts";
import { useAnswers } from "../useAnswers.ts";
import { Funnel } from "./Funnel.tsx";
import { Timeline } from "./Timeline.tsx";
import { ScopePanel } from "./ScopePanel.tsx";
import { areasFor, statesOf, type GFC, type WsGeo } from "./WorkspaceMap.tsx";
import { RangesNote } from "../RangesNote.tsx";

const BASE = import.meta.env.BASE_URL;

function billShort(label: string): string {
  return label.replace(/\s*\(.*\)\s*$/, "");
}
const isMiddle = (id: PolicyId) => id === "hb2185" || id === "middle";
const defaultLevel = (s: StateAbbr): MapLevel => (s === "PA" ? "county" : "house");
function readLevel(s: StateAbbr, kind: GeoKind): MapLevel {
  const p = new URLSearchParams(window.location.search).get("map") as MapLevel | null;
  if (kind !== "state") return kind;
  return p && levelsFor(s).includes(p) ? p : defaultLevel(s);
}
function readMeasure(): Measure {
  const p = new URLSearchParams(window.location.search).get("measure");
  return MEASURES.some((m) => m.id === p) ? (p as Measure) : "added";
}
function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const qText = (q: Q | null) => q ? <><strong>{formatCount(q[1])}</strong> homes (80% range {formatCount(q[0])} to {formatCount(q[2])})</> : <span className="ws-na">{NOT_AVAILABLE}</span>;

export function Workspace() {
  const pa = useAnswers("pa");
  const nhA = useAnswers("nh");
  const [hist, setHist] = useState<HistoryFile | null>(null);
  const [ws, setWs] = useState<WorkspaceFile | null>(null);
  const [nf, setNf] = useState<NextFunnelFile | null>(null);
  const [geo, setGeo] = useState<WsGeo | null>(null);
  const [hero, setHero] = useState<HeroFile | null>(null);
  const [nhB, setNhB] = useState<Bundle | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const r = fetchReader(`${BASE}bundles/pa`);
    const fail = (e: unknown) => setErr(String(e));
    r.json("history.json").then((x) => setHist(x as HistoryFile)).catch(fail);
    r.json("workspace.json").then((x) => setWs(x as WorkspaceFile)).catch(fail);
    r.json("next_funnel.json").then((x) => setNf(x as NextFunnelFile)).catch(fail);
    fetchReader(`${BASE}bundles`).json("hero.json").then((x) => setHero(x as HeroFile)).catch(fail);
    fetchReader(`${BASE}hero`).json("geo.json").then((x) => setGeo(x as WsGeo)).catch(fail);
    loadBundle(fetchReader(`${BASE}bundles/nh/districts`)).then(setNhB).catch(fail);
  }, []);
  const lastYear = ws ? ws.forecast_years[ws.forecast_years.length - 1]! : 2031;
  const [rawView, setView] = useState<View>(() => parseView(window.location.search, 2031));
  const st = rawView.state as StateAbbr;
  const [level, setLevel] = useState<MapLevel>(() => readLevel(st, rawView.geo.kind));
  const [measure, setMeasure] = useState<Measure>(readMeasure);
  const [nationalPick, setNationalPick] = useState<string | null>(null);
  useEffect(() => {
    const extra = `${level !== (rawView.geo.kind === "state" ? defaultLevel(st) : rawView.geo.kind) ? `&map=${level}` : ""}${measure !== "added" ? `&measure=${measure}` : ""}`;
    window.history.replaceState(null, "", `${window.location.pathname}${viewQuery(rawView, lastYear)}${extra}`);
  }, [rawView, lastYear, level, measure, st]);
  const set = (p: Partial<View>) => setView((v) => ({ ...v, ...p }));
  const scopeTo = (g: Geo) => { set({ geo: g }); setNationalPick(null); if (g.kind !== "state") setLevel(g.kind); };
  const switchState = (s: StateAbbr) => {
    setView((v) => ({ ...v, state: s, geo: { kind: "state", id: null }, policy: POLICIES_BY_STATE[s]!.includes(v.policy) ? v.policy : "current" }));
    setLevel(defaultLevel(s)); setNationalPick(null);
  };

  const answers: AnswersFile | null = st === "PA" ? pa.answers : nhA.answers;
  const districtNames = useMemo(() => {
    const out: Record<string, string> = {};
    if (geo) for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) out[`${ch}:${String(f.properties.id)}`] = String(f.properties.name);
    if (nhB) for (const d of nhB.districts) out[`nh-${d.chamber}:${d.district}`] = d.name;
    return out;
  }, [geo, nhB]);
  const nhAreas = useMemo(() => {
    const out: Record<Chamber, GFC> = { house: { type: "FeatureCollection", features: [] }, senate: { type: "FeatureCollection", features: [] } };
    for (const f of nhB?.geometry?.features ?? []) out[f.properties.chamber].features.push({ type: "Feature", geometry: f.geometry, properties: { id: f.properties.district, name: districtNames[`nh-${f.properties.chamber}:${f.properties.district}`] ?? f.properties.district } });
    return out;
  }, [nhB, districtNames]);

  if (err) return <main className="ws"><p role="alert" className="ws-note">The workspace could not load its files: {err}</p></main>;
  if (!pa.answers || !nhA.answers || !answers || !hist || !ws || !geo || !nf || !hero || !nhB) return <main className="ws"><p aria-live="polite" className="ws-note">Loading the workspace.</p></main>;

  const nh = nhA.answers;
  const places: Place[] = [{ kind: "state", id: null, name: st === "PA" ? "Pennsylvania" : "New Hampshire", kindLabel: "State" }];
  if (st === "PA") {
    for (const f of areasFor(geo, "county").features) places.push({ kind: "county", id: String(f.properties.id), name: String(f.properties.name), kindLabel: "County" });
    for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) places.push({ kind: ch, id: String(f.properties.id), name: String(f.properties.name), kindLabel: ch === "house" ? "House district" : "Senate district" });
  } else {
    for (const ch of ["house", "senate"] as const) for (const f of nhAreas[ch].features) places.push({ kind: ch, id: String(f.properties.id), name: String(f.properties.name), kindLabel: ch === "house" ? "House district" : "Senate district" });
  }
  places.sort((a, b) => (a.kind === "state" ? -1 : b.kind === "state" ? 1 : a.kind === b.kind ? a.name.localeCompare(b.name, "en", { numeric: true }) : GEO_KINDS.findIndex((g) => g.id === a.kind) - GEO_KINDS.findIndex((g) => g.id === b.kind)));
  // an address naming an area that is not in the list shows the whole state (never a made-up area)
  const known = rawView.geo.kind === "state" || places.some((p) => p.kind === rawView.geo.kind && p.id === rawView.geo.id);
  const view: View = known ? rawView : { ...rawView, geo: { kind: "state", id: null } };
  const choice: Choice | null = view.policy === "current" ? null : answers.choices.find((c) => c.id === view.policy) ?? null;
  const policyLabel = choice ? billShort(choice.label) : null;
  const fy = ws.forecast_years;
  const period = `${fy[0]} to ${fy[fy.length - 1]}`;
  const district = view.geo.kind === "house" || view.geo.kind === "senate";
  const name = st === "PA" ? geoName(hist, view.geo, districtNames)
    : view.geo.kind === "state" ? "New Hampshire" : districtNames[`nh-${view.geo.kind}:${view.geo.id}`] ?? `District ${view.geo.id}`;
  const kindLabel = GEO_KINDS.find((g) => g.id === view.geo.kind)!;
  const nhChoiceIndex = choice ? nh.choices.findIndex((c) => c.id === choice.id) : -1;
  const funnelPick = st === "PA" ? funnelFor(nf, view.geo, view.policy) : null;
  const src = panelSources(st, view.geo, view.policy, view.economy, { funnelPtr: funnelPick?.ok ? funnelPick.block.ptr : null, nhChoiceIndex });
  const conf = choice && view.geo.kind === "state" ? confidenceLabel(answers, choice, view.economy) : null;
  const middleNotes = choice && isMiddle(view.policy) ? [choice.headline_caution, choice.sensitivity_note, E191_NOTE].filter((x): x is string => !!x) : [];
  const districtNote = district ? st === "PA"
    ? "District figures: each county's draws split over its district parts by where homes were built (E-181), as in the published district results."
    : `${(nhB.manifest.note ?? "").split(". ")[0]}.${showDistrictCaveat(nhB.manifest) ? ` ${DISTRICT_CAVEAT}.` : ""}`
    : null;

  // ------------------------------------------------ map and lists (Phase D)
  const levels = levelsFor(st);
  const rows: AreaRow[] = level === "states" ? stateRows(hero, ws, nh, st, view.policy, view.economy, measure)
    : st === "PA" ? paAreaRows(ws, districtNames, level, view.policy, view.economy, measure)
    : level === "house" || level === "senate" ? nhAreaRows(nhB, level, view.policy, view.economy, measure) : [];
  const areas: GFC = level === "states" ? statesOf(geo) : st === "PA" ? areasFor(geo, level) : level === "house" || level === "senate" ? nhAreas[level] : { type: "FeatureCollection", features: [] };
  const selId = level === "states" ? nationalPick ?? st : view.geo.kind === level ? view.geo.id : null;
  const onPickArea = (id: string) => {
    if (level !== "states") { scopeTo({ kind: level, id }); return; }
    const s = WORKSPACE_STATES.find((x) => x.abbr === id);
    if (s) { if (s.abbr !== st) switchState(s.abbr); else { set({ geo: { kind: "state", id: null } }); setLevel(defaultLevel(s.abbr)); setNationalPick(null); } }
    else setNationalPick(id);
  };
  const picked = nationalPick ? rows.find((r) => r.id === nationalPick) ?? null : null;
  const pickedCurrent = nationalPick ? stateRows(hero, ws, nh, st, view.policy, "typical", "current").find((r) => r.id === nationalPick) ?? null : null;
  const levelNote = level === "states"
    ? `National view: each state's current path comes from its published run (typical economy). Added homes are shown only for ${st === "PA" ? "Pennsylvania's bills in Pennsylvania" : "New Hampshire's benchmarks in New Hampshire"}; other states read "${NOT_AVAILABLE}". Click Pennsylvania or New Hampshire to open its workspace.${picked ? ` ${picked.name}: current path over five years (typical economy) ${pickedCurrent?.q ? `${formatCount(pickedCurrent.q[1])} homes (80% range ${formatCount(pickedCurrent.q[0])} to ${formatCount(pickedCurrent.q[2])})` : NOT_AVAILABLE}; its counties, districts and bills are not in the workspace (${NOT_AVAILABLE}).` : ""}`
    : st === "NH" ? `New Hampshire counties: ${NOT_AVAILABLE} (the committed bundles carry no county figures or county shapes for it). Districts carry added homes under the ADU and missing-middle benchmarks, typical economy.` : null;
  const context = `${MEASURES.find((m) => m.id === measure)!.short}, ${period}${measure === "current" ? "" : `, ${policyLabel ?? "no bill chosen"}`}, ${ECONOMY_LABEL[view.economy].toLowerCase()} economy. Official figures (published runs; no assumption changed).`;

  // ------------------------------------------------ scoped figures and outputs
  const forecast = st === "PA" ? forecastFor(ws, view.geo, view.policy, view.economy) : null;
  const nhFig = (() => {
    if (st !== "NH") return null;
    if (district) {
      const s = choice && nhB.draws.districts[view.geo.kind as Chamber]?.[view.geo.id!]?.[choice.id] !== undefined && view.economy === "typical" ? statFor(nhB, view.geo.kind as Chamber, view.geo.id!, choice.id) : null;
      return { current: null as Q | null, added: s ? [s.p10, s.p50, s.p90] as Q : null, addedWhy: !choice ? "choose a benchmark" : view.economy !== "typical" ? "typical economy only for districts" : "the district bundle covers the ADU and missing-middle benchmarks only" };
    }
    const cond = choice?.conditions[view.economy];
    const base = view.economy === "typical" ? nh.context.baseline_five_year : nh.choices.find((c) => c.conditions[view.economy]?.baseline_five_year)?.conditions[view.economy]?.baseline_five_year ?? null;
    return { current: base ? [base.p10, base.p50, base.p90] as Q : null, added: cond ? [cond.five_year.p10, cond.five_year.p50, cond.five_year.p90] as Q : null, addedWhy: "not in the run for this economy" };
  })();
  const csvRows = st === "PA"
    ? [
      { what: "Current path, five years", q: triple(forecast?.currentFive ?? null), src: citeSource(ws, forecast?.currentFive ?? null) },
      ...(choice ? [
        { what: `With ${policyLabel}, five years`, q: triple(forecast?.withPolicyFive ?? null), src: citeSource(ws, forecast?.withPolicyFive ?? null) },
        { what: `Added homes under ${policyLabel}, five years`, q: triple(forecast?.addedFive ?? null), src: citeSource(ws, forecast?.addedFive ?? null) },
      ] : []),
    ]
    : [
      { what: "Current path, five years", q: nhFig?.current ?? null, src: district ? "" : "bundles/nh/answers.json#/context/baseline_five_year", note: district ? "no current path by district in the New Hampshire bundle" : null },
      ...(choice ? [{ what: `Added homes under ${policyLabel}, five years`, q: nhFig?.added ?? null, src: src.results, note: nhFig?.addedWhy ?? null }] : []),
    ];
  const placeFile = st === "PA" ? `${BASE}bundles/pa/places/${view.geo.kind === "state" || !view.geo.id ? "state/42" : `${view.geo.kind}/${view.geo.id}`}.json` : null;
  const fileName = `glassbox-${st.toLowerCase()}-${view.geo.kind}${view.geo.id ? `-${view.geo.id}` : ""}-${view.policy}-${view.economy}.csv`;

  const fig = (c: Cite | null, what: string) => {
    const q = triple(c);
    if (!q) return <span className="ws-na">{NOT_AVAILABLE}</span>;
    return <span title={`${what}: ${citeSource(ws, c)}`}><strong>{formatCount(q[1])}</strong> homes (80% range {formatCount(q[0])} to {formatCount(q[2])})</span>;
  };
  const areaOptions = view.geo.kind === "state" ? [] : places.filter((p) => p.kind === view.geo.kind);
  const scopedSrc = (s: string) => <p className="ws-src ws-scope-src">Read for {name}: <span className="mono">{s}</span></p>;

  return (
    <div className="ws">
      <a className="skip-link" href="#ws-timeline">Skip to the timeline</a>
      <a className="skip-link" href="#ws-place-search">Skip to the place list</a>
      <header className="ws-bar" aria-label="Question">
        <span className="ws-logo" role="img" aria-label="Glassbox" />
        <label className="ws-field"><span>State</span>
          <select value={st} onChange={(e) => switchState(e.target.value as StateAbbr)}>
            {WORKSPACE_STATES.map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
            <option disabled>Other states: national view only</option>
          </select>
        </label>
        <label className="ws-field"><span>Geography</span>
          <select value={view.geo.kind} onChange={(e) => {
            const k = e.target.value as GeoKind;
            const first = k === "state" ? null : places.find((p) => p.kind === k)?.id ?? null;
            scopeTo({ kind: k, id: k === view.geo.kind ? view.geo.id : first });
          }}>
            {GEO_KINDS.map((g) => <option key={g.id} value={g.id} disabled={st === "NH" && g.id === "county"}>{g.label}{st === "NH" && g.id === "county" ? ` (${NOT_AVAILABLE})` : ""}</option>)}
          </select>
        </label>
        {view.geo.kind !== "state" && (
          <label className="ws-field ws-field-wide"><span>{kindLabel.label}</span>
            <select value={view.geo.id ?? ""} onChange={(e) => scopeTo({ kind: view.geo.kind, id: e.target.value })}>
              {areaOptions.map((o) => <option key={o.id ?? ""} value={o.id ?? ""}>{o.name}</option>)}
            </select>
          </label>
        )}
        <label className="ws-field ws-field-wide"><span>Policy</span>
          <select value={view.policy} onChange={(e) => set({ policy: e.target.value as PolicyId })}>
            {POLICIES_BY_STATE[st]!.map((p) => { const c = answers.choices.find((x) => x.id === p); return <option key={p} value={p}>{p === "current" ? "Current law" : plainText(c?.label ?? p)}</option>; })}
          </select>
        </label>
        <label className="ws-field"><span>Economy</span>
          <select value={view.economy} onChange={(e) => set({ economy: e.target.value as Economy })}>
            {(["typical", "expansion", "downturn"] as Economy[]).map((e) => <option key={e} value={e}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <button type="button" className="ws-share" onClick={() => void navigator.clipboard?.writeText(window.location.href)}>Copy link to this view</button>
      </header>
      {!known && <p className="ws-scope-line" role="status">The address named an area that is not in {st === "PA" ? "Pennsylvania" : "New Hampshire"}'s list ({rawView.geo.kind} {rawView.geo.id}); showing the whole state.</p>}
      <p className="ws-scope-line" aria-live="polite">Scope: <strong>{name}</strong>{view.geo.kind === "state" ? "" : ` (${kindLabel.one})`}. Every panel below reads this area's figures.{view.geo.kind !== "state" && <> <button type="button" className="ws-linkish" onClick={() => scopeTo({ kind: "state", id: null })}>Back to the whole state</button></>}</p>

      <main className="ws-grid">
        <section className="ws-card ws-timeline-card" id="ws-timeline" aria-labelledby="ws-tl-title">
          <h1 id="ws-tl-title" className="ws-h1">{name}: homes permitted per year</h1>
          {st === "PA" ? (() => {
            const history = historyFor(hist, view.geo);
            const economyNote = view.economy !== "typical" && view.geo.kind !== "state" ? `Year by year under ${view.economy === "expansion" ? "an expansion" : "a downturn"}: not available for counties and districts (the runs carry their figures for the typical economy only; year-by-year paths under each economy are statewide).` : null;
            return <>
              <p className="ws-sub">History: Census building permits, {hist.years[0]} to {hist.years[hist.years.length - 1]}, by building type{view.geo.kind === "state" ? " (sum of the county files)" : view.geo.kind === "county" ? "" : " (place files allocated to districts by the E-181 location basis)"}. Path: {period}, if nothing changes{policyLabel ? (forecast?.withPolicyByYear ? `, and with ${policyLabel} (each line with its own 80% range from the simulated futures)` : `, and added homes under ${policyLabel} over five years`) : ""}; {ECONOMY_LABEL[view.economy].toLowerCase()} economy. ADUs: {hist.adu}.</p>
              <Timeline history={history} forecast={forecast} w={ws} from={view.from} to={view.to} onZoom={(from, to) => set({ from, to })}
                policyLabel={policyLabel} typeLabels={hist.types} economyNote={economyNote} />
              {history?.unplaced && history.unplaced.some((v) => v > 0) && (
                <p className="ws-note">Some years have permits in this district's counties that could not be placed (a permit office in a file before 2007 with no later row): {history.years.filter((_, i) => history.unplaced![i]! > 0).join(", ")}. Hover a year for the count.</p>
              )}
            </>;
          })() : <p className="ws-note">Permit history and the year-by-year path: {NOT_AVAILABLE} for New Hampshire in the workspace (no history extract or yearly fields are committed for it). The five-year figures are beside.</p>}
          {scopedSrc(src.timeline)}
        </section>

        <section className="ws-card ws-five" aria-labelledby="ws-five-title">
          <h2 id="ws-five-title" className="ws-h2">Next five years, {period}</h2>
          <p className="ws-kicker">{name} · {ECONOMY_LABEL[view.economy]} economy{conf ? ` · ${conf.level[0]!.toUpperCase()}${conf.level.slice(1)} confidence` : ""}</p>
          <p className="ws-badge ws-badge-official">Official figures: published runs, no assumption changed</p>
          {st === "PA" ? (
            <dl className="ws-dl">
              <dt>If nothing changes</dt><dd>{fig(forecast?.currentFive ?? null, "current law, five years")}</dd>
              {choice && <>
                <dt>With {policyLabel}</dt><dd>{forecast?.withPolicyFive ? fig(forecast.withPolicyFive, `with ${policyLabel}, five years`) : <span className="ws-na">not available for this area and economy</span>}</dd>
                <dt>Added homes under {policyLabel}</dt>
                <dd>{forecast?.reached === false ? <span>0 homes: {policyLabel} does not reach this district</span> : fig(forecast?.addedFive ?? null, `added homes under ${policyLabel}, five years`)}</dd>
              </>}
            </dl>
          ) : (
            <dl className="ws-dl">
              <dt>If nothing changes</dt><dd title={district ? "" : "bundles/nh/answers.json"}>{nhFig?.current ? qText(nhFig.current) : <span className="ws-na">{NOT_AVAILABLE}{district ? " (no current path by district in the New Hampshire bundle)" : ""}</span>}</dd>
              {choice && <>
                <dt>Added homes under {policyLabel}</dt>
                <dd title={src.results}>{nhFig?.added ? qText(nhFig.added) : <span className="ws-na">{NOT_AVAILABLE} ({nhFig?.addedWhy})</span>}</dd>
              </>}
            </dl>
          )}
          {middleNotes.map((n) => <p key={n} className="ws-caveat">{n}</p>)}
          {districtNote && <p className="ws-note">{districtNote}</p>}
          <RangesNote ranges={answers.ranges} />
          <p className="ws-src">{st === "PA"
            ? <>Sources: published runs {Object.values(ws.runs).map((r) => r.run_id).join(", ")} (model {ws.model_code_sha256}: model freeze 3 with the approved Phase B shared-lot accounting, D-292), their yearly figures (D-318); Census Building Permits Survey. Hover a figure for its exact source.</>
            : <>Sources: New Hampshire answer bundle (runs {Object.values(nh.runs).map((r) => r.run_id).join(", ")}) and district bundle (run {nhB.manifest.run_id}).</>}</p>
          {scopedSrc(src.results)}
        </section>

        <section className="ws-card ws-policy" aria-labelledby="ws-pol-title">
          <h2 id="ws-pol-title" className="ws-h2">Policy panel</h2>
          {choice ? <>
            <p className="ws-sub">{plainText(choice.description)}</p>
            <p>Effect in {name}: {st === "PA"
              ? forecast?.reached === false ? <>0 homes ({policyLabel} does not reach this district)</> : fig(forecast?.addedFive ?? null, `added homes under ${policyLabel}`)
              : nhFig?.added ? qText(nhFig.added) : <span className="ws-na">{NOT_AVAILABLE}</span>} over five years, relative to current law.</p>
            {middleNotes.length > 0 && <p className="ws-note">Missing-middle caveats (D-287, E-191) apply to this effect; see the five-year panel.</p>}
          </> : <p>Current law is chosen: no added homes. Choose a bill or benchmark in the question bar to see its effect in {name}.</p>}
          <p className="ws-note">Policy levers come in a later phase. Every figure here is official; a changed setting will be marked "your assumptions".</p>
          {scopedSrc(src.levers)}
        </section>

        <section className="ws-card ws-map-card" aria-labelledby="ws-map-title">
          <h2 id="ws-map-title" className="ws-h2">Map, places and ranking</h2>
          <ScopePanel geo={geo} areas={areas} levels={levels} level={level} measure={measure} focus={st} rows={rows} selId={selId}
            onLevel={(l) => { setLevel(l); setNationalPick(null); }} onMeasure={setMeasure} onPickArea={onPickArea}
            places={places} placeKey={`${view.geo.kind}:${view.geo.id ?? ""}`}
            onPickPlace={(p) => { if (p.kind === "state") { set({ geo: { kind: "state", id: null } }); setLevel(defaultLevel(st)); setNationalPick(null); } else scopeTo({ kind: p.kind, id: p.id }); }}
            context={context} caveats={measure !== "current" && isMiddle(view.policy) ? middleNotes : []}
            source={`${level === "states" ? "bundles/hero.json (current path) and the state's own bundles (added homes)" : st === "PA" ? `bundles/pa/workspace.json, ${MAP_LEVELS.find((l) => l.id === level)!.label.toLowerCase()}` : "bundles/nh/districts/draws.json"}; boundaries: Census cartographic files 1:500,000 (2024) and TIGER/Line 2026 districts, public domain`}
            levelNote={levelNote} />
          {scopedSrc(src.map)}
        </section>

        <section className="ws-card ws-funnel" aria-labelledby="ws-fun-title">
          <h2 id="ws-fun-title" className="ws-h2">Funnel: eligible lots to likely built</h2>
          {st === "PA" ? <>
            <Funnel f={nf} w={ws} geo={view.geo} policy={view.policy} policyLabel={policyLabel} areaName={name}
              eligibleLots={view.geo.kind === "county" && view.geo.id ? ws.counties[view.geo.id]?.eligible_lots ?? null : null}
              eligibleState={view.geo.kind === "state" ? (() => { const s = choice?.math.steps.find((x) => /^eligible_lots\b/.test(x.source ?? "")); return s ? { label: s.label, value: s.value, source: s.source ?? "" } : null; })() : null}
              addedFive={forecastFor(ws, view.geo, view.policy, "typical")?.addedFive ?? null} />
            {view.economy !== "typical" && <p className="ws-note">The funnel is shown for the typical economy, whatever the economy chosen above.</p>}
          </> : <p className="ws-note">Funnel: {NOT_AVAILABLE} for New Hampshire (the eligible-lot stack is built for Pennsylvania only).</p>}
          {scopedSrc(src.funnel)}
        </section>

        <section className="ws-card ws-outputs" aria-labelledby="ws-out-title">
          <h2 id="ws-out-title" className="ws-h2">Outputs for {name}</h2>
          <ul className="ws-out-list">
            <li><button type="button" className="ws-more" onClick={() => download(fileName, areaCsv(name, csvRows))}>Download this area's figures (CSV)</button> <span className="ws-note">P10, P50 and P90 with each figure's source; blank where not available.</span></li>
            {placeFile && <li><a href={placeFile}>Place data for {name}</a> <span className="ws-note">(Census figures for this area, JSON)</span></li>}
            <li className="ws-note">District report, briefing memo and draft text for {name}: coming in a later phase.</li>
          </ul>
          {scopedSrc(src.outputs)}
        </section>
      </main>
    </div>
  );
}
