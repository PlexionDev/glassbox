/**
 * Map and scoping (docs/GLASSBOX-DASHBOARD-SPEC.md Section 4, Phase D): the rows the map shades, the ranked list sorts
 * and the place list searches, and the source each workspace panel reads for the area in scope.
 *
 * What: for a map level (the 50 states and DC, Pennsylvania's 67 counties, its 203 House and 50 Senate districts, or New
 *       Hampshire's House and Senate districts) and a measure (added homes, current-path homes, share change), one row
 *       per area with its P10, P50 and P90 as stored and the file and JSON Pointer they were read from:
 *         - Pennsylvania counties and districts: app/public/bundles/pa/workspace.json (cites of the published runs,
 *           checked by the Rules Gate's number check R14, tools/brief_check.py workspace_problems);
 *         - states: app/public/bundles/hero.json (each state's published run, current path; R14 hero_problems), and
 *           for Pennsylvania's bills the state cites of workspace.json; New Hampshire's benchmarks from its answer
 *           bundle (app/public/bundles/nh/answers.json, read with the app's reader parseAnswers);
 *         - New Hampshire districts: its district bundle (app/public/bundles/nh/districts, read with loadBundle), which
 *           carries added homes under the ADU and missing-middle benchmarks for the typical economy only.
 *       Where no output exists the row's figure is null with the reason, and the screen says "not available"; nothing
 *       is filled in. The only arithmetic: the share change is the added-homes median over the current-path median
 *       (display arithmetic on two stored medians, no range, said where shown), and the legend's class breaks.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { AnswersFile, Choice, Economy } from "./answers.ts";
import type { Bundle, Chamber } from "./contract.ts";
import { statFor } from "./select.ts";
import { formatCount, formatWhole } from "./stats.ts";
import type { Cite, ForecastSeries, Geo, GeoKind, PolicyId, Q, WorkspaceFile } from "./workspace.ts";
import { citeSource, triple } from "./workspace.ts";
import type { Reach } from "./results.ts";

export type Measure = "added" | "current" | "share";
export const MEASURES: { id: Measure; label: string; short: string }[] = [
  { id: "added", label: "Added homes over five years, relative to current law", short: "Added homes" },
  { id: "current", label: "Current-path homes over five years (if nothing changes)", short: "Current-path homes" },
  { id: "share", label: "Share change: added homes as a share of the current path", short: "Share change" },
];
export type MapLevel = "states" | "county" | "house" | "senate";
export const MAP_LEVELS: { id: MapLevel; label: string }[] = [
  { id: "states", label: "United States" },
  { id: "county", label: "Counties" },
  { id: "house", label: "House districts" },
  { id: "senate", label: "Senate districts" },
];
export type StateAbbr = string;
export interface WorkspaceState { abbr: StateAbbr; name: string; fips: string; levels: MapLevel[] }
/**
 * The states the workspace opens before the site index is read (D-535: every state with bill and reform results, not
 * only Pennsylvania and New Hampshire). Once bundles/index.json is read, workspaceStates() lists every state in it.
 */
export const WORKSPACE_STATES: WorkspaceState[] = [
  { abbr: "PA", name: "Pennsylvania", fips: "42", levels: ["states", "county", "house", "senate"] },
  { abbr: "NH", name: "New Hampshire", fips: "33", levels: ["states", "house", "senate"] },
  { abbr: "IN", name: "Indiana", fips: "18", levels: ["states", "house", "senate"] },
  { abbr: "KS", name: "Kansas", fips: "20", levels: ["states", "house", "senate"] },
  { abbr: "OK", name: "Oklahoma", fips: "40", levels: ["states", "house", "senate"] },
];
/**
 * D-535: every state in the site index opens in the workspace. Pennsylvania scopes to counties too (its workspace file
 * carries county figures); every other state to its districts from its district bundle (Nebraska: the Senate only;
 * the District of Columbia, with no legislature: the whole District).
 */
export function workspaceStates(index: { states: { abbr: string; name: string; fips: string; districts: boolean; coverage?: { chambers: string[] } }[] } | null | undefined): WorkspaceState[] {
  if (!index) return WORKSPACE_STATES;
  return index.states.map((s) => {
    if (s.abbr === "PA") return WORKSPACE_STATES[0]!;
    const ch = (s.coverage?.chambers ?? (s.districts ? ["house", "senate"] : [])).filter((c) => c === "house" || c === "senate") as MapLevel[];
    return { abbr: s.abbr, name: s.name, fips: s.fips, levels: ["states", ...(s.districts ? ch : [])] };
  });
}
/** The levels a state's workspace can scope to (only Pennsylvania has county outputs in the committed workspace files). */
export const levelsFor = (s: StateAbbr, list: WorkspaceState[] = WORKSPACE_STATES): MapLevel[] => list.find((x) => x.abbr === s)?.levels ?? ["states", "house", "senate"];
export const NOT_AVAILABLE = "no figure";
/** E-191 (D-347): shown beside every missing-middle figure with the D-287 note; no figure in it, so nothing to anchor. */
export const E191_NOTE = "Refit (E-191, D-347; stopped): freeze-3's missing-middle uptake rate stays; held out, a refit did not beat it. Minneapolis and Austin point to a lower rate; Portland's starting forecast alone runs above its actual.";

/**
 * Bills whose reach in some places rests on the project's reading of the statute, which is a question for counsel
 * (app/bundles.config.json reach_reading for SB 1346; the HB 2186 Title 53 reading; tests/app/scope.test.ts ties this
 * list to the bundle config and to the published zeros). Where the reading leaves a place out, the screen says
 * "uncertain reach" instead of a settled 0 homes; the figures themselves are unchanged.
 */
export interface ReachReading { cities: string; modelled: "covered" | "excluded"; counties: string[]; note: string }
export const REACH_READINGS: Partial<Record<PolicyId, ReachReading>> = {
  hb2186: { cities: "Philadelphia and Pittsburgh", modelled: "covered", counties: [],
    note: "Reach in Philadelphia and Pittsburgh is a question for counsel. Glassbox reads HB 2186 as covering both cities (its own reading of Title 53, not a court decision) and counts their homes in this figure." },
  sb1346: { cities: "Philadelphia and Pittsburgh", modelled: "excluded", counties: ["42101"],
    note: "Reach in Philadelphia and Pittsburgh is a question for counsel. Glassbox reads SB 1346 as not covering them (the Municipalities Planning Code does not name first- or second-class cities) and counts none of their homes; whether \"home rule municipality\" brings them in is not settled." },
};
export const UNCERTAIN_REACH = "uncertain reach";
/** A place's reach under a bill: "uncertain" where the bill's reading leaves it out, "not_reached" where it reaches no home for a settled reason, else null. */
export function reachOf(policy: PolicyId | string, o: { reached?: boolean | null; county?: string | null; q?: Q | null }): Reach {
  const r = REACH_READINGS[policy as PolicyId];
  const zero = o.reached === false || (!!o.q && o.q[0] === 0 && o.q[1] === 0 && o.q[2] === 0);
  if (r?.modelled === "excluded" && (o.reached === false || (!!o.county && r.counties.includes(o.county) && zero))) return "uncertain";
  return o.reached === false ? "not_reached" : null;
}
/** The note shown where a place's reach is uncertain. */
export function uncertainReachText(policy: PolicyId | string): string {
  const r = REACH_READINGS[policy as PolicyId];
  return `${UNCERTAIN_REACH}: Glassbox reads the bill as not reaching ${r?.cities ?? "this place"}, so it counts no added homes here; a question for counsel`;
}

/** A district carries a reach flag. A county needs its identifier and the stored increment together. */
export function forecastReach(policy: PolicyId, geo: Geo, f: ForecastSeries | null): Reach {
  if (!f || f.notAvailable) return null;
  return reachOf(policy, { reached: f.reached, county: geo.kind === "county" ? geo.id : null, q: triple(f.addedFive) });
}

/** One area's figure under the chosen measure: q is P10, P50, P90 as stored (null for the share, which has no range). */
export interface AreaRow {
  id: string;
  name: string;
  q: Q | null;
  /** The value shaded and ranked: the P50 (homes) or the share; null where not available. */
  value: number | null;
  /** File and JSON Pointer the figure was read from ("" when none). */
  src: string;
  /** Run and pointer inside the run, where the figure is a workspace cite. */
  cite: string;
  /** Why the figure is not available, or what it is (the share's note). */
  note: string | null;
  /** District and bill: false where the bill reaches no home in the district (0 in every draw). */
  reached: boolean | null;
  /** Shown in place of a figure where none is asked for (current law chosen: "no bill chosen"), not "not available". */
  label?: string;
  /** "uncertain" where the bill's reading leaves the place out (a question for counsel): no figure is shaded or ranked. */
  reach?: Reach;
}

const na = (id: string, name: string, note: string, src = ""): AreaRow => ({ id, name, q: null, value: null, src, cite: "", note, reached: null });
const fromQ = (id: string, name: string, q: Q, src: string, cite = "", reached: boolean | null = null): AreaRow => ({ id, name, q, value: q[1], src, cite, note: null, reached });
const citeText = (c: Cite) => `run ${c.run}, ${c.ptr}`;
const fromCite = (id: string, name: string, c: Cite | null | undefined, src: string, why: string, reached: boolean | null = null): AreaRow => {
  const q = triple(c ?? null);
  return q ? fromQ(id, name, q, src, citeText(c!), reached) : na(id, name, why, src);
};
/** Share change from two rows: the added median over the current-path median; no range. */
function shareRow(added: AreaRow, current: AreaRow): AreaRow {
  if (!added.q || !current.q) return { ...na(added.id, added.name, added.note ?? current.note ?? NOT_AVAILABLE, added.src), ...(added.reach ? { reach: added.reach } : {}) };
  if (current.q[1] <= 0) return na(added.id, added.name, "the current-path median is 0, so no share", added.src);
  return {
    id: added.id, name: added.name, q: null, value: added.q[1] / current.q[1], src: `${added.src} over ${current.src}`,
    cite: [added.cite, current.cite].filter(Boolean).join("; "), reached: added.reached,
    note: "ratio of the two medians (display arithmetic); the runs carry no range for the share",
  };
}

const PA_WS = "bundles/pa/workspace.json#";
const ptrKey = (s: string) => s.replace(/~/g, "~0").replace(/\//g, "~1");
type Unit = WorkspaceFile["counties"][string] | WorkspaceFile["districts"]["house"][string];

/** Pennsylvania counties or districts from workspace.json. */
export function paAreaRows(w: WorkspaceFile, names: Record<string, string>, level: "county" | "house" | "senate", policy: PolicyId, economy: Economy, measure: Measure): AreaRow[] {
  const units: [string, Unit, string, string][] = level === "county"
    ? Object.entries(w.counties).map(([id, u]) => [id, u, u.name, `/counties/${id}`])
    : Object.entries(w.districts[level]).map(([id, u]) => [id, u, names[`${level}:${id}`] ?? `${level === "house" ? "State House" : "State Senate"} District ${Number(id)}`, `/districts/${level}/${id}`]);
  const typical = economy === "typical";
  return units.map(([id, u, name, base]) => {
    const current = typical
      ? fromCite(id, name, u.current.five_year, `${PA_WS}${base}/current/five_year`, NOT_AVAILABLE)
      : na(id, name, `no figure under ${economy === "expansion" ? "an expansion" : "a downturn"}: the runs carry county and district current paths for the typical economy only`, `${PA_WS}${base}/current/five_year`);
    const p = policy === "current" ? null : u.policy[policy] ?? null;
    const reach = p && !p.not_available ? reachOf(policy, { reached: p.reached ?? null, county: level === "county" ? id : null, q: triple(p.added_five_year[economy] ?? null) }) : null;
    const added = policy === "current"
      ? { ...na(id, name, "choose a bill to see added homes"), label: "no bill chosen" }
      : !p ? na(id, name, "no figure: no run of this bill covers this area")
      : p.not_available ? na(id, name, p.not_available, `${PA_WS}${base}/policy/${policy}/not_available`) // Paul (2026-11-30): never 0
      : reach === "uncertain" ? { ...na(id, name, uncertainReachText(policy), `${PA_WS}${base}/policy/${policy}/added_five_year/${economy}`), reach }
      : fromCite(id, name, p.added_five_year[economy], `${PA_WS}${base}/policy/${policy}/added_five_year/${economy}`,
        `no figure under ${economy === "expansion" ? "an expansion" : economy === "downturn" ? "a downturn" : "this economy"} for this area: the runs carry it for the typical economy`, p.reached ?? null);
    return measure === "current" ? current : measure === "added" ? added : shareRow(added, typical ? current : na(id, name, current.note ?? NOT_AVAILABLE));
  });
}

/** "A, B and C" (plain list for a note). */
const andWords = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);

/**
 * A state's districts from its district bundle (added homes, typical economy, the benchmarks the bundle carries).
 * New Hampshire first; D-535: any state but Pennsylvania (st names its folder and its name on screen).
 */
export function nhAreaRows(b: Bundle, chamber: Chamber, policy: PolicyId, economy: Economy, measure: Measure, st: { abbr: string; name: string } = { abbr: "NH", name: "New Hampshire" },
  currentFor?: (id: string) => { q: Q; src: string } | null): AreaRow[] {
  const ids = Object.keys(b.draws.districts[chamber] ?? {}).sort((x, y) => x.localeCompare(y, "en", { numeric: true }));
  const scen = b.manifest.scenarios.map((s) => s.id);
  const carried = `the ${andWords(b.manifest.scenarios.map((s) => s.label.replace(/ benchmark$/, "")))} benchmarks`;
  return ids.map((id) => {
    const name = b.districts.find((d) => d.chamber === chamber && d.district === id)?.name ?? `${chamber} district ${id}`;
    const src = `bundles/${st.abbr.toLowerCase()}/districts/draws.json#/districts/${chamber}/${id}`;
    if (measure === "current") {
      const current = economy === "typical" ? currentFor?.(id) : null;
      return current ? fromQ(id, name, current.q, current.src)
        : na(id, name, economy === "typical" ? "No published district estimate" : "District estimates use the typical economy only");
    }
    if (measure === "share") return na(id, name, "Choose added homes or homes under current law for district estimates", src);
    if (policy === "current") return { ...na(id, name, "choose a benchmark to see added homes", src), label: "no benchmark chosen" };
    if (!scen.includes(policy)) return na(id, name, `no figure: the ${st.name} district bundle covers ${carried} only`, src);
    if (economy !== "typical") return na(id, name, `no figure: ${st.name} district figures are for the typical economy only`, src);
    const s = statFor(b, chamber, id, policy);
    return fromQ(id, name, [s.p10, s.p50, s.p90], `${src}/${policy}`, `run ${b.manifest.run_id}`);
  });
}

export interface HeroFile {
  runs: Record<string, { run_id: string; path: string }>;
  baselines: { abbr: string; name: string; run: string; pointer: string; p10: number; p50: number; p90: number }[];
}
const qOf = (x: { p10: number; p50: number; p90: number }): Q => [x.p10, x.p50, x.p90];
const choiceIndex = (a: AnswersFile, id: string) => a.choices.findIndex((c) => c.id === id);
const anyWith = (a: AnswersFile, e: Economy): [Choice, number] | null => {
  const i = a.choices.findIndex((c) => c.conditions[e]?.baseline_five_year);
  return i < 0 ? null : [a.choices[i]!, i];
};

/** The 50 states and DC: current path from each state's published run; added homes only for the state in scope. */
export function stateRows(hero: HeroFile, paWs: WorkspaceFile, nh: AnswersFile | null, scope: StateAbbr, policy: PolicyId, economy: Economy, measure: Measure): AreaRow[] {
  // D-535: nh is the answer bundle of the state in scope when it is not Pennsylvania (New Hampshire first, now any state)
  const other = scope === "PA" ? null : nh;
  const otherName = hero.baselines.find((b) => b.abbr === scope)?.name ?? scope;
  const folder = scope.toLowerCase();
  return hero.baselines.map((b, i) => {
    const current = (() => {
      if (economy === "typical") return fromQ(b.abbr, b.name, qOf(b), `bundles/hero.json#/baselines/${i}`, `run ${hero.runs[b.run]?.run_id ?? b.run}, ${b.pointer}`);
      if (b.abbr === "PA") return fromCite("PA", b.name, paWs.state.current.five_year[economy], `${PA_WS}/state/current/five_year/${economy}`, NOT_AVAILABLE);
      if (other && b.abbr === scope) {
        const w = anyWith(other, economy);
        return w ? fromQ(b.abbr, b.name, qOf(w[0].conditions[economy]!.baseline_five_year), `bundles/${folder}/answers.json#/choices/${w[1]}/conditions/${economy}/baseline_five_year`) : na(b.abbr, b.name, NOT_AVAILABLE);
      }
      return na(b.abbr, b.name, "no figure: the published state runs are for the typical economy only");
    })();
    const added = (() => {
      if (policy === "current") return na(b.abbr, b.name, "choose a bill or benchmark to see added homes");
      if (b.abbr !== scope) return na(b.abbr, b.name, `no figure: no run of this ${scope === "PA" ? "Pennsylvania bill" : `${otherName} benchmark`} for ${b.name}`);
      if (scope === "PA") {
        const p = paWs.state.policy[policy];
        return p?.not_available ? na("PA", b.name, p.not_available) : p ? fromCite("PA", b.name, p.added_five_year[economy], `${PA_WS}/state/policy/${policy}/added_five_year/${economy}`, NOT_AVAILABLE) : na("PA", b.name, NOT_AVAILABLE);
      }
      if (!other) return na(b.abbr, b.name, NOT_AVAILABLE);
      const ci = choiceIndex(other, policy);
      const c = other.choices[ci]?.conditions[economy]?.five_year;
      if (other.choices[ci]?.not_available) return na(b.abbr, b.name, other.choices[ci]!.not_available!);
      return c ? fromQ(b.abbr, b.name, qOf(c), `bundles/${folder}/answers.json#/choices/${ci}/conditions/${economy}/five_year`) : na(b.abbr, b.name, NOT_AVAILABLE);
    })();
    return measure === "current" ? current : measure === "added" ? added : shareRow(added, current);
  });
}

/** Sorted by the measure, highest first; areas without a figure last, by name. */
export function rankRows(rows: AreaRow[]): AreaRow[] {
  return [...rows].sort((a, b) => (a.value === null) !== (b.value === null) ? (a.value === null ? 1 : -1)
    : a.value !== null && b.value !== null && a.value !== b.value ? b.value - a.value
    : a.name.localeCompare(b.name, "en", { numeric: true }));
}

/**
 * D-429: fixed colour breaks. Each map level and measure has its own five classes, set once here and never recomputed
 * from the areas in view, so a shade means the same number under every policy, economy and area chosen, and the legend
 * states the breaks. `cuts` are the four lower edges of classes 2 to 5 (class 1 is everything below the first cut).
 * The breaks were set from the spread of the published figures at each level (display only; no figure moves).
 */
export interface Breaks { cuts: [number, number, number, number]; share: boolean }
const SHARE_CUTS: [number, number, number, number] = [0.01, 0.025, 0.05, 0.1];
const FIXED_CUTS: Record<string, Partial<Record<MapLevel, Partial<Record<Exclude<Measure, "share">, [number, number, number, number]>>>>> = {
  PA: {
    states: { added: [100, 1000, 5000, 10000], current: [20000, 50000, 100000, 250000] },
    county: { added: [10, 50, 200, 1000], current: [250, 1000, 3000, 8000] },
    house: { added: [5, 15, 40, 100], current: [250, 500, 750, 1000] },
    senate: { added: [25, 75, 200, 500], current: [1500, 2500, 3500, 5000] },
  },
  NH: {
    states: { added: [100, 1000, 5000, 10000], current: [20000, 50000, 100000, 250000] },
    house: { added: [1, 2, 3, 5], current: [250, 500, 750, 1000] },
    senate: { added: [1, 5, 15, 30], current: [1500, 2500, 3500, 5000] },
  },
};
export function fixedBreaks(state: StateAbbr, level: MapLevel, measure: Measure): Breaks {
  if (measure === "share") return { cuts: SHARE_CUTS, share: true };
  // D-535: a state without breaks of its own takes Pennsylvania's (they were set on the larger spread)
  const c = FIXED_CUTS[state]?.[level]?.[measure] ?? FIXED_CUTS.PA![level]?.[measure] ?? FIXED_CUTS.PA!.county![measure]!;
  return { cuts: c, share: false };
}

/** The legend's five lines for fixed breaks, in plain words ("under 10", "10 to 49", ..., "1,000 or more"). */
export function breakLabels(b: Breaks): string[] {
  // class boundaries are fixed numbers, not modelled home counts: shown exactly (D-537)
  const f = (v: number) => (b.share ? formatShare(v) : formatWhole(v));
  const [c1, c2, c3, c4] = b.cuts;
  const mid = (lo: number, hi: number) => (b.share ? `${f(lo)} to under ${f(hi)}` : hi - 1 <= lo ? f(lo) : `${f(lo)} to ${f(hi - 1)}`);
  return [`under ${f(c1)}`, mid(c1, c2), mid(c2, c3), mid(c3, c4), `${f(c4)} or more`];
}

/** Each area's class under fixed breaks (0 to 4; -1 not available) and how many areas fall in each class. */
export interface Classes { breaks: Breaks; labels: string[]; classOf: Record<string, number>; counts: number[] }
export function classify(rows: AreaRow[], breaks: Breaks): Classes {
  const classOf: Record<string, number> = {};
  const counts = [0, 0, 0, 0, 0];
  for (const r of rows) {
    if (r.value === null) { classOf[r.id] = -1; continue; }
    let c = 0;
    while (c < breaks.cuts.length && r.value >= breaks.cuts[c]!) c++;
    classOf[r.id] = c;
    counts[c]!++;
  }
  return { breaks, labels: breakLabels(breaks), classOf, counts };
}

/** Place list search: case-insensitive match on the name, or a district number ("101" finds District 101). */
export interface Place { kind: GeoKind; id: string | null; name: string; kindLabel: string }
export function searchPlaces(all: Place[], query: string): Place[] {
  const q = query.trim().toLowerCase();
  if (!q) return all;
  const num = /^\d+$/.test(q) ? Number(q) : null;
  return all.filter((p) => p.name.toLowerCase().includes(q) || p.kindLabel.toLowerCase().includes(q) || (num !== null && p.id !== null && Number(p.id) === num));
}

/**
 * The source each workspace panel reads for the area in scope (Phase D "done when": selecting a county or district
 * scopes every panel). Shown on screen under each panel and tested (tests/app/scope.test.ts).
 */
export interface PanelSources { timeline: string; results: string; funnel: string; levers: string; outputs: string; map: string }
export function panelSources(state: StateAbbr, geo: Geo, policy: PolicyId, economy: Economy, opts: { nhChoiceIndex?: number; name?: string; districtSource?: string } = {}): PanelSources {
  if (state !== "PA") {
    // New Hampshire first; D-535: every other state from its answer and district bundles the same way
    const ci = opts.nhChoiceIndex ?? -1;
    const f = state.toLowerCase();
    const name = opts.name ?? (state === "NH" ? "New Hampshire" : state);
    const district = geo.kind === "house" || geo.kind === "senate";
    const base = district ? `bundles/${f}/districts/draws.json#/districts/${geo.kind}/${geo.id}` : `bundles/${f}/answers.json#`;
    const results = district ? (policy === "current" ? opts.districtSource ?? NOT_AVAILABLE : `${base}/${policy}`) : policy === "current" ? `${base}/context/baseline_five_year` : `${base}/choices/${ci}/conditions/${economy}/five_year`;
    return {
      timeline: `${NOT_AVAILABLE}: permit history by year is shown for Pennsylvania only; ${name}'s permit records include outcomes held back for future tests of the model (${district ? `${geo.kind} district ${geo.id}` : "state"})`,
      results,
      funnel: state === "NH" ? `bundles/nh/pencils/${district && geo.id ? `${geo.kind}/${geo.id}` : "state/33"}.json (the observed Pencils measure; the other funnel stages are built for Pennsylvania)`
        : `${NOT_AVAILABLE}: the funnel is built for Pennsylvania (${name}: ${district ? `${geo.kind} district ${geo.id}` : "state"})`,
      levers: policy === "current" ? `${results} (current law)` : results,
      outputs: `${results} (figures for download)`,
      map: district ? policy === "current" ? results : `bundles/${f}/districts/draws.json#/districts/${geo.kind}, ${base} outlined` : `bundles/hero.json#/baselines (${name} in scope)`,
    };
  }
  const base = geo.kind === "state" || !geo.id ? "/state" : geo.kind === "county" ? `/counties/${geo.id}` : `/districts/${geo.kind}/${geo.id}`;
  const hist = geo.kind === "state" || !geo.id ? "/state" : geo.kind === "county" ? `/counties/${geo.id}` : `/districts/${geo.kind}/${geo.id}`;
  const curPath = geo.kind === "state" ? `${base}/current/by_year/${economy}` : `${base}/current/by_year`;
  const results = policy === "current" ? `${PA_WS}${base}/current/five_year${geo.kind === "state" ? `/${economy}` : ""}`
    : `${PA_WS}${base}/policy/${policy}/added_five_year/${economy}`;
  const place = geo.kind === "state" || !geo.id ? "state/42" : `${geo.kind}/${geo.id}`;
  return {
    timeline: `bundles/pa/history.json#${hist} and ${PA_WS}${curPath}`,
    results,
    funnel: `bundles/pa/funnel_geo/${place}.json and bundles/pa/pencils/${place}.json`,
    levers: policy === "current" ? `${PA_WS}${base}/current` : `${PA_WS}${base}/policy/${ptrKey(policy)}`,
    outputs: `bundles/pa/places/${place}.json and ${results}`,
    map: geo.kind === "state" ? `${PA_WS}/counties (Pennsylvania in scope)` : `${PA_WS}${geo.kind === "county" ? "/counties" : `/districts/${geo.kind}`}, ${PA_WS}${base} outlined`,
  };
}

/** Do not export a legal assumption as a measured zero. Preserve the source pointer even when withholding a range. */
export function policyCsvRows(w: WorkspaceFile, f: ForecastSeries | null, geo: Geo, policy: PolicyId, label: string, tag = "", allTypes = false) {
  const uncertain = forecastReach(policy, geo, f) === "uncertain";
  const scope = allTypes
    ? "The bill counts conversions and junior ADUs outside the Census baseline. The policy total is a broader measure. Do not add the change to the baseline."
    : "Homes authorized by permits. Completion and affordability are outside the estimate.";
  const note = [uncertain ? uncertainReachText(policy) + "." : f?.notAvailable, scope,
    "The change is calculated within each simulation. The reported medians need not add up."].filter(Boolean).join(" ");
  return [
    { what: `With ${label}, five years${tag}`, q: triple(f?.withPolicyFive ?? null), src: citeSource(w, f?.withPolicyFive ?? null), note },
    { what: `Added homes under ${label}, five years${tag}`, q: uncertain ? null : triple(f?.addedFive ?? null), src: citeSource(w, f?.addedFive ?? null), note },
  ];
}

/** A CSV of the area's figures for the outputs panel: every number is a stored P10, P50 or P90 with its source. */
export function areaCsv(area: string, rows: { what: string; q: Q | null; src: string; note?: string | null }[]): string {
  const esc = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  const out = ["area,figure,p10,p50,p90,source,note"];
  for (const r of rows) out.push([area, r.what, r.q ? String(r.q[0]) : "", r.q ? String(r.q[1]) : "", r.q ? String(r.q[2]) : "", r.src, r.note ?? (r.q ? "" : NOT_AVAILABLE)].map(esc).join(","));
  return `${out.join("\n")}\n`;
}

/** Display of a share (a ratio of medians) as a percent; null as "not available". */
export function formatShare(v: number | null): string {
  if (v === null) return NOT_AVAILABLE;
  const p = v * 100;
  return `${p >= 10 ? p.toFixed(0) : p >= 1 ? p.toFixed(1) : p.toFixed(2)}%`;
}
