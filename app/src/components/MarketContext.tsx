// Market context tab (track B, D-193; Paul 2026-10-18: a tab within the state and district views, not a page of its own).
// Shows one state's current readings from open sources, and a district's metro where one maps cleanly, read from
// public/pulse/pulse.json (pipeline/sentiment/panel.py). Context only: no reading enters any estimate unless a
// pre-registered test adopts it. Masked states (D-157) are absent from the data file, so they get no tab (hasMarketContext).
// The two survey estimates in the file (Household Pulse, Survey of Consumer Expectations) are not shown here: the file
// carries no sampling error for either, and the Pulse reading is one old survey cycle, so neither belongs in a list of
// current readings; the tab says so and gives each one's data date (D-361).
import { useEffect, useState } from "react";
import { plainDeep } from "../../lib/workspace.ts";

type Reading = { value: number | null; date: string; source: string; change_1y_points?: number | null; change_pct?: number | null; scope?: string; note?: string; article?: string };
type Row = { fips?: string; cbsa?: string; abbr?: string; name: string; readings: Record<string, Reading> };
type Source = { publisher: string; attribution: string; attribution_in_file?: string; terms: string; vintage: string; manifest_sha256: string; used_in_forecast: boolean };
export type PulseDoc = {
  label: string; about: string; masked_states_excluded: string[]; units: Record<string, string>; states: Row[]; metros: Row[]; sources: Record<string, Source>;
  district_metros: { rule: string; by_state: Record<string, Partial<Record<"house" | "senate", Record<string, string>>>> };
};

const BASE = import.meta.env.BASE_URL;
const LABELS: Record<string, string> = {
  job_postings: "Job postings index",
  expected_home_price_change: "Expected home price change, next 12 months (%)",
  behind_on_housing_payments: "Adults behind on rent or mortgage (%)",
  article_views: "Wikipedia article views, last 12 months",
};

/** Survey estimates left out of the current readings: no sampling error in the file (and, for the Pulse, an old cycle). */
export const NOT_SHOWN_SURVEYS: Record<string, string> = {
  behind_on_housing_payments: "the Household Pulse reading of adults behind on rent or mortgage",
  expected_home_price_change: "the Survey of Consumer Expectations reading of expected home price change",
};
/** On-screen text has no en or em dashes (the file's label carries one). */
const nodash = (t: string) => t.replace(/\s*[\u2013\u2014]\s*/g, ": ");
const shown = (row: Row): Row => ({ ...row, readings: Object.fromEntries(Object.entries(row.readings).filter(([k]) => !(k in NOT_SHOWN_SURVEYS))) });
function surveysLeftOut(rows: Row[]): string | null {
  const parts = Object.entries(NOT_SHOWN_SURVEYS).flatMap(([k, what]) => {
    const r = rows.map((x) => x.readings[k]).find((x) => x);
    return r ? [`${what} (data ${r.date})`] : [];
  });
  return parts.length ? `Not shown here: ${parts.join(" and ")}. Both are survey estimates whose sampling error is not in the data file, and the Household Pulse reading is a single survey cycle that ended in 2024, so neither is shown as a current reading.` : null;
}

let cache: Promise<PulseDoc> | null = null;
/** The panel file, fetched once per page from this site's own origin. */
export function usePulse(): { doc: PulseDoc | null; error: string | null } {
  const [doc, setDoc] = useState<PulseDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    cache ??= fetch(`${BASE}pulse/pulse.json`).then((r) => (r.ok ? (r.json().then((d) => plainDeep(d) as PulseDoc)) : Promise.reject(new Error(`HTTP ${r.status}`))));
    cache.then((d) => { if (live) setDoc(d); }, (e: Error) => { cache = null; if (live) setError(e.message); });
    return () => { live = false; };
  }, []);
  return { doc, error };
}

/** True when the state has readings (masked states never do while D-157 holds). */
export function hasMarketContext(doc: PulseDoc | null, stateFips: string): boolean {
  return !!doc?.states.some((s) => s.fips === stateFips);
}

function describe(key: string, r: Reading): string {
  if (r.value === null) return "not published";
  const v = key.endsWith("views") ? Math.round(r.value).toLocaleString("en-US") : r.value.toFixed(1);
  const ch = r.change_1y_points != null ? ` (${r.change_1y_points >= 0 ? "+" : ""}${r.change_1y_points.toFixed(1)} points over a year)`
    : r.change_pct != null ? ` (${r.change_pct >= 0 ? "+" : ""}${r.change_pct.toFixed(1)}% vs the 12 months before)` : "";
  return `${v}${ch}`;
}

function Readings({ row, sources }: { row: Row; sources: Record<string, Source> }) {
  return (
    <dl className="pulse-readings">
      {Object.entries(row.readings).map(([k, r]) => (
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

export function MarketContext({ doc, stateFips, chamber, district }: { doc: PulseDoc; stateFips: string; chamber?: "house" | "senate"; district?: string }) {
  const st = doc.states.find((s) => s.fips === stateFips);
  if (!st) return null;
  const code = chamber && district ? doc.district_metros.by_state[stateFips]?.[chamber]?.[district] : undefined;
  const metro = code ? doc.metros.find((m) => m.cbsa === code) : undefined;
  const left = surveysLeftOut([st, ...(metro ? [metro] : [])]);
  const used = new Set([...Object.values(shown(st).readings), ...Object.values(metro ? shown(metro).readings : {})].map((r) => r.source));
  return (
    <div className="market-context">
      <p className="notice pulse-label"><strong>{nodash(doc.label)}.</strong> {nodash(doc.about.replace(/from four open sources/, "from open sources"))}</p>
      <h3>{st.name}</h3>
      <Readings row={shown(st)} sources={doc.sources} />
      {left && <p className="text-note" data-surveys-left-out="true">{left}</p>}
      {district && (metro ? <><h3>{metro.name} (metro area)</h3><Readings row={shown(metro)} sources={doc.sources} /></>
        : <p className="text-small">No metro area shown for this district: {doc.district_metros.rule}, and this district does not.</p>)}
      <h3>Sources and attribution</h3>
      <ul className="pulse-sources">
        {Object.entries(doc.sources).filter(([id]) => used.has(id)).map(([id, s]) => (
          <li key={id}>
            <strong>{s.publisher}</strong>: {s.used_in_forecast ? "used in the forecast" : "not used in the forecast"}. {s.attribution_in_file ?? s.attribution}{" "}
            <a href={s.terms}>Terms</a>. <span className="mono">Vintage {s.vintage}; manifest SHA-256 {s.manifest_sha256}</span>
          </li>
        ))}
      </ul>
      <p className="text-note">Units: {Object.entries(doc.units).filter(([k]) => k in LABELS && !(k in NOT_SHOWN_SURVEYS)).map(([k, u]) => `${LABELS[k]}: ${u}`).join(". ")}.</p>
    </div>
  );
}

/** Shown instead of the tab when the readings could not be loaded (the estimate is unaffected). */
export function MarketContextError({ error }: { error: string | null }) {
  return error ? <p className="text-note">Market context unavailable ({error}); the estimate above does not use it.</p> : null;
}
