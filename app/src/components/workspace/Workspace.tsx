/**
 * The workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Section 2), /workspace/: one live view with four linked areas: the
 * question bar (State, Geography, Policy, Economy), the timeline (Section 3), the map, and the policy panel (a placeholder
 * until levers arrive). Changing any one updates the others, and the whole view is kept in the address (shareable).
 * Every figure comes from app/public/bundles/pa (answers.json through the app's reader; history.json, workspace.json and
 * next_funnel.json, checked by the Rules Gate's number check); missing figures read "not available". Below the timeline,
 * the funnel card sets the official figures beside the next-version eligible-lot stack (read-only).
 */
import { useEffect, useMemo, useState } from "react";
import { ECONOMY_LABEL, confidenceLabel, type AnswersFile, type Economy } from "../../../lib/answers.ts";
import { fetchReader } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import {
  GEO_KINDS, POLICIES, citeSource, forecastFor, geoName, historyFor, parseView, plainText, triple, viewQuery,
  type Cite, type GeoKind, type HistoryFile, type PolicyId, type View, type WorkspaceFile,
} from "../../../lib/workspace.ts";
import { useAnswers } from "../useAnswers.ts";
import type { NextFunnelFile } from "../../../lib/funnel.ts";
import { Funnel } from "./Funnel.tsx";
import { Timeline } from "./Timeline.tsx";
import { WorkspaceMap, areasFor, type WsGeo } from "./WorkspaceMap.tsx";
import { RangesNote } from "../RangesNote.tsx";

const BASE = import.meta.env.BASE_URL;

function billShort(label: string): string {
  return label.replace(/\s*\(.*\)\s*$/, "");
}

export function Workspace() {
  const pa = useAnswers("pa");
  const [hist, setHist] = useState<HistoryFile | null>(null);
  const [ws, setWs] = useState<WorkspaceFile | null>(null);
  const [nf, setNf] = useState<NextFunnelFile | null>(null);
  const [geo, setGeo] = useState<WsGeo | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const r = fetchReader(`${BASE}bundles/pa`);
    r.json("history.json").then((x) => setHist(x as HistoryFile)).catch((e: unknown) => setErr(String(e)));
    r.json("workspace.json").then((x) => setWs(x as WorkspaceFile)).catch((e: unknown) => setErr(String(e)));
    r.json("next_funnel.json").then((x) => setNf(x as NextFunnelFile)).catch((e: unknown) => setErr(String(e)));
    fetchReader(`${BASE}hero`).json("geo.json").then((x) => setGeo(x as WsGeo)).catch((e: unknown) => setErr(String(e)));
  }, []);
  const lastYear = ws ? ws.forecast_years[ws.forecast_years.length - 1]! : 2031;
  const [view, setView] = useState<View>(() => parseView(window.location.search, 2031));
  useEffect(() => { window.history.replaceState(null, "", `${window.location.pathname}${viewQuery(view, lastYear)}`); }, [view, lastYear]);
  const set = (p: Partial<View>) => setView((v) => ({ ...v, ...p }));

  const answers: AnswersFile | null = pa.answers;
  const districtNames = useMemo(() => {
    const out: Record<string, string> = {};
    if (geo) for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) out[`${ch}:${String(f.properties.id)}`] = String(f.properties.name);
    return out;
  }, [geo]);
  const areaOptions = useMemo(() => {
    if (!geo || view.geo.kind === "state") return [];
    return areasFor(geo, view.geo.kind).features.map((f) => ({ id: String(f.properties.id), name: String(f.properties.name) }))
      .sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));
  }, [geo, view.geo.kind]);

  if (err) return <main className="ws"><p role="alert" className="ws-note">The workspace could not load its files: {err}</p></main>;
  if (!answers || !hist || !ws || !geo || !nf) return <main className="ws"><p aria-live="polite" className="ws-note">Loading the workspace.</p></main>;

  const choice = view.policy === "current" ? null : answers.choices.find((c) => c.id === view.policy) ?? null;
  const history = historyFor(hist, view.geo);
  const forecast = forecastFor(ws, view.geo, view.policy, view.economy);
  const name = geoName(hist, view.geo, districtNames);
  const fy = ws.forecast_years;
  const period = `${fy[0]} to ${fy[fy.length - 1]}`;
  const policyLabel = choice ? billShort(choice.label) : null;
  const conf = choice && view.geo.kind === "state" ? confidenceLabel(answers, choice, view.economy) : null;
  const economyNote = view.economy !== "typical" && view.geo.kind !== "state" ? `Year by year under ${view.economy === "expansion" ? "an expansion" : "a downturn"}: not available for counties and districts (the runs carry their figures for the typical economy only; year-by-year paths under each economy are statewide).` : null;
  const eligibleState = (() => {
    const s = choice?.math.steps.find((x) => /^eligible_lots\b/.test(x.source ?? ""));
    return s ? { label: s.label, value: s.value, source: s.source ?? "" } : null;
  })();

  const fig = (c: Cite | null, what: string) => {
    const q = triple(c);
    if (!q) return <span className="ws-na">not available</span>;
    return <span title={`${what}: ${citeSource(ws, c)}`}><strong>{formatCount(q[1])}</strong> homes (80% range {formatCount(q[0])} to {formatCount(q[2])})</span>;
  };
  const kindLabel = GEO_KINDS.find((g) => g.id === view.geo.kind)!;

  return (
    <div className="ws">
      <a className="skip-link" href="#ws-timeline">Skip to the timeline</a>
      <header className="ws-bar" aria-label="Question">
        <span className="ws-logo" role="img" aria-label="Glassbox" />
        <label className="ws-field"><span>State</span>
          <select value={view.state} onChange={() => undefined}>
            <option value="PA">Pennsylvania</option>
            <option disabled>Other states: not available yet</option>
          </select>
        </label>
        <label className="ws-field"><span>Geography</span>
          <select value={view.geo.kind} onChange={(e) => {
            const k = e.target.value as GeoKind;
            const first = k === "state" ? null : areasFor(geo, k).features.map((f) => String(f.properties.id)).sort()[0] ?? null;
            set({ geo: { kind: k, id: k === view.geo.kind ? view.geo.id : first } });
          }}>
            {GEO_KINDS.map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}
          </select>
        </label>
        {view.geo.kind !== "state" && (
          <label className="ws-field ws-field-wide"><span>{kindLabel.label}</span>
            <select value={view.geo.id ?? ""} onChange={(e) => set({ geo: { kind: view.geo.kind, id: e.target.value } })}>
              {areaOptions.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </label>
        )}
        <label className="ws-field ws-field-wide"><span>Policy</span>
          <select value={view.policy} onChange={(e) => set({ policy: e.target.value as PolicyId })}>
            {POLICIES.map((p) => { const c = answers.choices.find((x) => x.id === p); return <option key={p} value={p}>{p === "current" ? "Current law" : plainText(c?.label ?? p)}</option>; })}
          </select>
        </label>
        <label className="ws-field"><span>Economy</span>
          <select value={view.economy} onChange={(e) => set({ economy: e.target.value as Economy })}>
            {(["typical", "expansion", "downturn"] as Economy[]).map((e) => <option key={e} value={e}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <button type="button" className="ws-share" onClick={() => void navigator.clipboard?.writeText(window.location.href)}>Copy link to this view</button>
      </header>

      <main className="ws-grid">
        <section className="ws-card ws-timeline-card" id="ws-timeline" aria-labelledby="ws-tl-title">
          <h1 id="ws-tl-title" className="ws-h1">{name}: homes permitted per year</h1>
          <p className="ws-sub">History: Census building permits, {hist.years[0]} to {hist.years[hist.years.length - 1]}, by building type{view.geo.kind === "state" ? " (sum of the county files)" : view.geo.kind === "county" ? "" : " (place files allocated to districts by the E-181 location basis)"}. Path: {period}, if nothing changes{policyLabel ? (forecast?.withPolicyByYear ? `, and with ${policyLabel} (each line with its own 80% range from the simulated futures)` : `, and added homes under ${policyLabel} over five years`) : ""}; {ECONOMY_LABEL[view.economy].toLowerCase()} economy. ADUs: {hist.adu}.</p>
          <Timeline history={history} forecast={forecast} w={ws} from={view.from} to={view.to} onZoom={(from, to) => set({ from, to })}
            policyLabel={policyLabel} typeLabels={hist.types} economyNote={economyNote} />
          {history?.unplaced && history.unplaced.some((v) => v > 0) && (
            <p className="ws-note">Some years have permits in this district's counties that could not be placed (a permit office in a file before 2007 with no later row): {history.years.filter((_, i) => history.unplaced![i]! > 0).join(", ")}. Hover a year for the count.</p>
          )}
        </section>

        <section className="ws-card ws-five" aria-labelledby="ws-five-title">
          <h2 id="ws-five-title" className="ws-h2">Next five years, {period}</h2>
          <p className="ws-kicker">{name} · {ECONOMY_LABEL[view.economy]} economy{conf ? ` · ${conf.level[0]!.toUpperCase()}${conf.level.slice(1)} confidence` : ""}</p>
          <dl className="ws-dl">
            <dt>If nothing changes</dt><dd>{fig(forecast?.currentFive ?? null, "current law, five years")}</dd>
            {choice && <>
              <dt>With {policyLabel}</dt><dd>{forecast?.withPolicyFive ? fig(forecast.withPolicyFive, `with ${policyLabel}, five years`) : <span className="ws-na">not available for this area and economy</span>}</dd>
              <dt>Added homes under {policyLabel}</dt>
              <dd>{forecast?.reached === false ? <span>0 homes: {policyLabel} does not reach this district</span> : fig(forecast?.addedFive ?? null, `added homes under ${policyLabel}, five years`)}</dd>
            </>}
          </dl>
          {choice?.sensitivity_note && <p className="ws-caveat">{choice.sensitivity_note}</p>}
          {(view.geo.kind === "house" || view.geo.kind === "senate") && <p className="ws-note">District figures: each county's draws split over its district parts by where homes were built (E-181), as in the published district results.</p>}
          <RangesNote ranges={answers.ranges} />
          <p className="ws-src">Sources: published runs {Object.values(ws.runs).map((r) => r.run_id).join(", ")} (model {ws.model_code_sha256}: model freeze 3 with the approved Phase B shared-lot accounting, D-292), their yearly figures (D-318); Census Building Permits Survey. Hover a figure for its exact source.</p>
        </section>

        <section className="ws-card ws-funnel" aria-labelledby="ws-fun-title">
          <h2 id="ws-fun-title" className="ws-h2">Funnel: eligible lots to likely built</h2>
          <Funnel f={nf} w={ws} geo={view.geo} policy={view.policy} policyLabel={policyLabel} areaName={name}
            eligibleLots={view.geo.kind === "county" && view.geo.id ? ws.counties[view.geo.id]?.eligible_lots ?? null : null}
            eligibleState={view.geo.kind === "state" ? eligibleState : null}
            addedFive={forecastFor(ws, view.geo, view.policy, "typical")?.addedFive ?? null} />
          {view.economy !== "typical" && <p className="ws-note">The funnel is shown for the typical economy, whatever the economy chosen above.</p>}
        </section>

        <section className="ws-card ws-map-card" aria-label="Map">
          <WorkspaceMap geo={geo} sel={view.geo} label={name} onPick={(g) => set({ geo: g })} />
          <p className="ws-note">{view.geo.kind === "state" ? "Click a county to scope the workspace to it." : `Click a ${kindLabel.one} to scope the workspace to it.`} Shading by measure and the ranked list come in a later phase.</p>
        </section>

        <section className="ws-card ws-policy" aria-labelledby="ws-pol-title">
          <h2 id="ws-pol-title" className="ws-h2">Policy panel</h2>
          <p>Policy levers are coming in a later phase. For now, choose current law or a bill from the library in the question bar.</p>
          {choice && <p className="ws-sub">{plainText(choice.description)}</p>}
        </section>
      </main>
    </div>
  );
}
