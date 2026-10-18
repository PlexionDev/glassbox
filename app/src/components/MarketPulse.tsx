// Market pulse panel (track B, D-193): current readings by state and metro from four open sources, shown for context only.
// Reads bundles written by pipeline/sentiment/panel.py (public/pulse/pulse.json). No reading here enters any estimate unless
// a pre-registered test adopts it; each source shows whether it is used in the forecast, its data date and its attribution.
// Masked states (D-157) are absent from the data file itself.
import { useEffect, useMemo, useState } from "react";

type Reading = { value: number | null; date: string; source: string; change_1y_points?: number | null; change_pct?: number | null; scope?: string; note?: string; article?: string; articles?: string[] };
type Row = { fips?: string; cbsa?: string; abbr?: string; name: string; region?: string; readings: Record<string, Reading> };
type Source = { publisher: string; attribution: string; attribution_in_file?: string; terms: string; vintage: string; manifest_sha256: string; used_in_forecast: boolean };
export type PulseDoc = { label: string; about: string; masked_states_excluded: string[]; units: Record<string, string>; national: Record<string, Reading>; states: Row[]; metros: Row[]; sources: Record<string, Source> };

const BASE = import.meta.env.BASE_URL;
export const LABELS: Record<string, string> = {
  job_postings: "Job postings index",
  expected_home_price_change: "Expected home price change, next 12 months (%)",
  behind_on_housing_payments: "Adults behind on rent or mortgage (%)",
  article_views: "Wikipedia article views, last 12 months",
  probability_of_buying_3y: "Chance of buying a home within 3 years (median %)",
  stress_article_views: "Views of housing-stress articles, last 12 months",
  demand_article_views: "Views of home-buying articles, last 12 months",
};

/** One reading as text: value, the computed change when there is one, and its data date. */
export function describe(key: string, r: Reading): string {
  if (r.value === null) return "not published";
  const v = key.endsWith("views") ? Math.round(r.value).toLocaleString("en-US") : r.value.toFixed(1);
  const ch = r.change_1y_points != null ? ` (${r.change_1y_points >= 0 ? "+" : ""}${r.change_1y_points.toFixed(1)} points over a year)`
    : r.change_pct != null ? ` (${r.change_pct >= 0 ? "+" : ""}${r.change_pct.toFixed(1)}% vs the 12 months before)` : "";
  return `${v}${ch}`;
}

function ReadingList({ readings, sources }: { readings: Record<string, Reading>; sources: Record<string, Source> }) {
  return (
    <dl className="pulse-readings">
      {Object.entries(readings).map(([k, r]) => (
        <div key={k} className="pulse-reading">
          <dt>{LABELS[k] ?? k}</dt>
          <dd>
            {describe(k, r)}
            <span className="pulse-meta"> Data: {r.date}{r.scope ? `; ${r.scope}` : ""}{r.note ? `; ${r.note}` : ""}. Source: {sources[r.source]?.publisher ?? r.source}.
              {sources[r.source]?.used_in_forecast ? " Used in the forecast." : " Not used in the forecast."}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function MarketPulse() {
  const [doc, setDoc] = useState<PulseDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [state, setState] = useState("42");
  const [metroQuery, setMetroQuery] = useState("Pittsburgh");
  useEffect(() => {
    fetch(`${BASE}pulse/pulse.json`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))).then(setDoc, (e: Error) => setError(e.message));
  }, []);
  const metros = useMemo(() => (doc ? doc.metros.filter((m) => m.name.toLowerCase().includes(metroQuery.trim().toLowerCase())).slice(0, 12) : []), [doc, metroQuery]);
  if (error) return <div className="panel panel-error" role="alert">The market pulse data could not be loaded ({error}).</div>;
  if (!doc) return <p aria-live="polite">Loading the market pulse…</p>;
  const st = doc.states.find((s) => s.fips === state) ?? doc.states[0]!;
  return (
    <section aria-labelledby="pulse-title">
      <h1 id="pulse-title">Market pulse</h1>
      <p className="notice pulse-label"><strong>{doc.label}.</strong> {doc.about}</p>
      <div className="panel">
        <h2>United States</h2>
        <ReadingList readings={doc.national} sources={doc.sources} />
      </div>
      <div className="panel">
        <h2>By state</h2>
        <label className="pulse-control">State{" "}
          <select value={st.fips} onChange={(e) => setState(e.target.value)}>
            {doc.states.map((s) => <option key={s.fips} value={s.fips}>{s.name}</option>)}
          </select>
        </label>
        <h3>{st.name}</h3>
        <ReadingList readings={st.readings} sources={doc.sources} />
        <p className="text-note">Not shown while their results are masked for blind testing: {doc.masked_states_excluded.join(", ")}.</p>
      </div>
      <div className="panel">
        <h2>By metro area</h2>
        <label className="pulse-control">Find a metro area{" "}
          <input type="search" value={metroQuery} onChange={(e) => setMetroQuery(e.target.value)} />
        </label>
        {metros.length === 0 ? <p className="text-small">No metro area matches.</p> : metros.map((m) => (
          <div key={m.cbsa} className="pulse-metro">
            <h3>{m.name}</h3>
            <ReadingList readings={m.readings} sources={doc.sources} />
          </div>
        ))}
      </div>
      <div className="panel">
        <h2>Sources and attribution</h2>
        <ul className="pulse-sources">
          {Object.entries(doc.sources).map(([id, s]) => (
            <li key={id}>
              <strong>{s.publisher}</strong> — {s.used_in_forecast ? "used in the forecast" : "not used in the forecast"}. {s.attribution_in_file ?? s.attribution}{" "}
              <a href={s.terms}>Terms</a>. <span className="mono">Vintage {s.vintage}; manifest SHA-256 {s.manifest_sha256}</span>
            </li>
          ))}
        </ul>
        <p className="text-note">Units: {Object.entries(doc.units).map(([k, u]) => `${LABELS[k] ?? k}: ${u}`).join(". ")}.</p>
      </div>
    </section>
  );
}
