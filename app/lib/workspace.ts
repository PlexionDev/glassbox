/**
 * Workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3): the view state, its URL, and the series the timeline and
 * the five-year panel show for a geography, policy and economy.
 *
 * What: reads app/public/bundles/pa/history.json (Census BPS permits by type, pipeline/workspace_history.py) and
 *       app/public/bundles/pa/workspace.json (published-run forecast cites with the D-318 yearly fields,
 *       app/scripts/build-workspace.ts) and app/public/bundles/pa/next_funnel.json (the next-version Part A stack,
 *       app/scripts/build-next-funnel.ts). Every figure is
 *       read as stored; where a file has no figure the result is null and the screen says "not available". The only
 *       arithmetic is display arithmetic on history counts (a year's total over its building types, a district's
 *       unplaced count over its counties), stated where shown.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { Economy } from "./answers.ts";

export type GeoKind = "state" | "county" | "house" | "senate";
export const GEO_KINDS: { id: GeoKind; label: string; one: string }[] = [
  { id: "state", label: "State", one: "state" },
  { id: "county", label: "County", one: "county" },
  { id: "house", label: "House district", one: "House district" },
  { id: "senate", label: "Senate district", one: "Senate district" },
];
export type PolicyId = "current" | "hb2186" | "sb1346" | "hb2185" | "hb2155" | "adu" | "middle" | "parking" | "tod" | "fees" | "fees_documented";
export const POLICIES: PolicyId[] = ["current", "hb2186", "sb1346", "hb2185", "hb2155", "middle", "tod", "fees", "fees_documented"];
/** The five contest benchmarks and current law: what every state but Pennsylvania offers in the workspace. */
export const BENCHMARK_POLICIES: PolicyId[] = ["current", "adu", "middle", "parking", "tod", "fees"];
/**
 * Every jurisdiction the workspace can open once its bundles are built (D-535): the 50 states and DC but Montana, which
 * is held back as a sealed test (app/bundles.config.json held_back). Whether a state has its files yet is read from the
 * site index on screen (lib/scope.ts workspaceStates); a state without them gets the availability panel.
 */
export const WORKSPACE_ABBRS = ["AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN",
  "MS", "MO", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"] as const;
/** Policies per workspace state (Phase D): Pennsylvania's library bills; every other state's benchmark runs (D-535). */
export const POLICIES_BY_STATE: Record<string, PolicyId[]> = Object.fromEntries(WORKSPACE_ABBRS.map((a) => [a, a === "PA" ? POLICIES : BENCHMARK_POLICIES]));
export const FIRST_YEAR = 1990;

export interface Geo { kind: GeoKind; id: string | null }
export interface View { state: string; geo: Geo; policy: PolicyId; economy: Economy; from: number; to: number }

export type Q = [number, number, number];
export interface Cite { run: string; ptr: string; q: Q | Q[] }
type Five = Partial<Record<Economy, Cite | null>>;

export interface HistoryFile {
  years: number[];
  types: Record<string, string>;
  adu: string;
  state_method: string;
  district_method: string;
  files: Record<string, { county: string; place: string }>;
  state: Record<string, (number | null)[]>;
  counties: Record<string, { name: string } & Record<string, (number | null)[]>>;
  districts: Record<"house" | "senate", Record<string, Record<string, number[]>>>;
  unplaced_by_county: Record<string, number[]>;
  district_counties: Record<"house" | "senate", Record<string, string[]>>;
}
export interface PolicyCites {
  /** Five-year added homes per economy (null where the run carries none for this area and economy). */
  added_five_year: Five;
  /** By year, typical economy (yearly_outputs, D-318); the line's range is from the draws, not stacked medians. */
  added_by_year: Cite | null;
  with_policy_by_year: Cite | null;
  with_policy_five_year: Cite | null;
  reached?: boolean;
  /** Paul (2026-11-30): the reason there is no figure here ("Not available yet: rail stop data missing"); every cite is null. */
  not_available?: string;
}
export interface WorkspaceFile {
  forecast_years: number[];
  model_code_sha256: string;
  runs: Record<string, { path: string; run_id: string; sha256: string; yearly?: { path: string; sha256: string }; command: string }>;
  state: {
    current: { by_year: Five; five_year: Five };
    policy: Record<string, { added_by_year: Five; with_policy_by_year: Five; added_five_year: Five; with_policy_five_year: Five; not_available?: string }>;
  };
  counties: Record<string, { name: string; current: { by_year: Cite | null; five_year: Cite | null }; eligible_lots: Cite | null; policy: Record<string, PolicyCites> }>;
  districts: Record<"house" | "senate", Record<string, { current: { by_year: Cite | null; five_year: Cite | null }; policy: Record<string, PolicyCites> }>>;
}

// ---------------------------------------------------------------- URL

export function parseView(search: string, lastYear: number): View {
  const p = new URLSearchParams(search);
  const [k, id] = (p.get("geo") ?? "state").split(":");
  const asked = (p.get("state") ?? "").toUpperCase();
  const state = asked in POLICIES_BY_STATE ? asked : "PA";
  // only Pennsylvania has county outputs in the committed workspace files, so every other state scopes to the state or a district
  const kind = (GEO_KINDS.some((g) => g.id === k) && !(state !== "PA" && k === "county") ? k : "state") as GeoKind;
  const policy = (POLICIES_BY_STATE[state]! as string[]).includes(p.get("policy") ?? "") ? (p.get("policy") as PolicyId) : "current";
  const economy = (["typical", "expansion", "downturn"].includes(p.get("economy") ?? "") ? p.get("economy") : "typical") as Economy;
  const from = Number(p.get("from")) || FIRST_YEAR;
  const to = Number(p.get("to")) || lastYear;
  return { state, geo: { kind, id: kind === "state" ? null : id ?? null }, policy, economy, from: Math.max(FIRST_YEAR, Math.min(from, to - 3)), to: Math.min(lastYear, Math.max(to, from + 3)) };
}

export function viewQuery(v: View, lastYear: number): string {
  const p = new URLSearchParams();
  p.set("state", v.state);
  p.set("geo", v.geo.kind === "state" || !v.geo.id ? "state" : `${v.geo.kind}:${v.geo.id}`);
  if (v.policy !== "current") p.set("policy", v.policy);
  if (v.economy !== "typical") p.set("economy", v.economy);
  if (v.from !== FIRST_YEAR) p.set("from", String(v.from));
  if (v.to !== lastYear) p.set("to", String(v.to));
  return `?${p.toString()}`;
}

// ---------------------------------------------------------------- series

export interface HistorySeries {
  years: number[];
  byType: Record<string, (number | null)[]>;
  /** District series only: homes in the district's counties that could not be placed, per year (null elsewhere). */
  unplaced: number[] | null;
  method: string;
  source: (year: number) => string;
}

export function historyFor(h: HistoryFile, geo: Geo): HistorySeries | null {
  const source = (y: number) => {
    const f = h.files[String(y)];
    return geo.kind === "house" || geo.kind === "senate" ? `Census BPS place file ${f?.place.split("/").pop() ?? ""}, allocated to districts (E-181 location basis)` : `Census BPS county file ${f?.county.split("/").pop() ?? ""}`;
  };
  if (geo.kind === "state") return { years: h.years, byType: h.state, unplaced: null, method: h.state_method, source };
  if (!geo.id) return null;
  if (geo.kind === "county") {
    const c = h.counties[geo.id];
    if (!c) return null;
    const byType = Object.fromEntries(Object.keys(h.types).map((t) => [t, c[t] as (number | null)[]]));
    return { years: h.years, byType, unplaced: null, method: "county file", source };
  }
  const d = h.districts[geo.kind][geo.id];
  if (!d) return null;
  const cs = h.district_counties[geo.kind][geo.id] ?? [];
  const unplaced = h.years.map((_, i) => cs.reduce((s, c) => s + (h.unplaced_by_county[c]?.[i] ?? 0), 0));
  return { years: h.years, byType: d, unplaced, method: h.district_method, source };
}

export interface ForecastSeries {
  years: number[];
  currentByYear: Cite | null;
  currentFive: Cite | null;
  addedByYear: Cite | null;
  /** The line with the policy by year, its own P10, P50 and P90 from the draws (D-318). */
  withPolicyByYear: Cite | null;
  addedFive: Cite | null;
  withPolicyFive: Cite | null;
  /** District and bill: false where the bill reaches no home in the district. */
  reached: boolean | null;
  /** Paul (2026-11-30): no figure here, and why; shown in place of every number (never 0). */
  notAvailable: string | null;
}

/**
 * The series for a geography, policy and economy. By year: the state under each economy; counties and districts under
 * the typical economy only (the runs carry no county or district figures under the other economies to check years
 * against, D-318), so there the five-year figures stand alone.
 */
export function forecastFor(w: WorkspaceFile, geo: Geo, policy: PolicyId, economy: Economy): ForecastSeries | null {
  const years = w.forecast_years;
  const typical = economy === "typical";
  if (geo.kind === "state") {
    const p = policy === "current" ? null : w.state.policy[policy];
    return {
      years,
      currentByYear: w.state.current.by_year[economy] ?? null,
      currentFive: w.state.current.five_year[economy] ?? null,
      addedByYear: p ? p.added_by_year[economy] ?? null : null,
      withPolicyByYear: p ? p.with_policy_by_year[economy] ?? null : null,
      addedFive: p ? p.added_five_year[economy] ?? null : null,
      withPolicyFive: p ? p.with_policy_five_year[economy] ?? null : null,
      reached: null,
      notAvailable: p?.not_available ?? null,
    };
  }
  if (!geo.id) return null;
  const unit = geo.kind === "county" ? w.counties[geo.id] : w.districts[geo.kind][geo.id];
  if (!unit) return null;
  const p = policy === "current" ? null : unit.policy[policy] ?? null;
  return {
    years,
    currentByYear: typical ? unit.current.by_year : null,
    currentFive: typical ? unit.current.five_year : null,
    addedByYear: p && typical ? p.added_by_year : null,
    withPolicyByYear: p && typical ? p.with_policy_by_year : null,
    addedFive: p ? p.added_five_year[economy] ?? null : null,
    withPolicyFive: p && typical ? p.with_policy_five_year : null,
    reached: p && !p.not_available ? p.reached ?? null : null,
    notAvailable: p?.not_available ?? null,
  };
}

export const series = (c: Cite | null): Q[] | null => (c && Array.isArray(c.q[0]) ? (c.q as Q[]) : null);
export const triple = (c: Cite | null): Q | null => (c && !Array.isArray(c.q[0]) ? (c.q as Q) : null);

export function citeSource(w: WorkspaceFile, c: Cite | null): string {
  if (!c) return "";
  const r = w.runs[c.run];
  return r ? `published run ${r.run_id}, ${c.ptr}` : c.ptr;
}

/** A year's history total over its building types; null when any type is missing that year. */
export function yearTotal(h: HistorySeries, i: number): number | null {
  let s = 0;
  for (const v of Object.values(h.byType)) {
    const x = v[i];
    if (x === null || x === undefined) return null;
    s += x;
  }
  return s;
}

export function geoName(h: HistoryFile, geo: Geo, districtNames: Record<string, string>): string {
  if (geo.kind === "state") return "Pennsylvania";
  if (!geo.id) return "";
  if (geo.kind === "county") return h.counties[geo.id]?.name ?? geo.id;
  return districtNames[`${geo.kind}:${geo.id}`] ?? `${geo.kind === "house" ? "State House" : "State Senate"} District ${Number(geo.id)}`;
}

/** On-screen text has no en or em dashes. */
export function plainText(s: string): string {
  return s.replace(/(\d)\s*[\u2013\u2014]\s*(\d)/g, "$1 to $2").replace(/\s*[\u2013\u2014]\s*/g, ", ");
}

/** plainText over every string value of a parsed JSON document (bundle prose is copied from records, D-366).
 *  Numbers, keys and structure are untouched. A dash joining two words with no spaces (a place name such as
 *  Dallas and Fort Worth joined by a dash) becomes a hyphen so the name still reads as one. */
export function plainDeep<T>(x: T): T {
  if (typeof x === "string") return plainText(x.replace(/([A-Za-z])[\u2013\u2014](?=[A-Za-z])/g, "$1-")) as T;
  if (Array.isArray(x)) return x.map(plainDeep) as T;
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, plainDeep(v)])) as T;
  return x;
}

// ---------------------------------------------------------------- links in (D-436)

/** Where the guided answer's "Open in the workspace" link goes for a state, a choice and an economy. The workspace
 *  covers the states in POLICIES_BY_STATE; elsewhere there is no link (null). A choice the state's workspace does not
 *  carry opens the state at current law, and `carried` says so, so the link text can say it plainly. */
export function workspaceLink(state: string, choiceId: string | null, economy: Economy): { query: string; carried: boolean } | null {
  const policies = POLICIES_BY_STATE[state];
  if (!policies) return null;
  const carried = choiceId !== null && (policies as string[]).includes(choiceId);
  const p = new URLSearchParams();
  p.set("state", state);
  p.set("geo", "state");
  if (carried && choiceId !== "current") p.set("policy", choiceId);
  if (economy !== "typical") p.set("economy", economy);
  return { query: `?${p.toString()}`, carried };
}
