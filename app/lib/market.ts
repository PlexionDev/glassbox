/**
 * "If the market turns" (D-359): the panel beside the economy choice. Two parts, kept apart on purpose:
 *   1. Side by side: the chosen bill's five-year added homes and the current-law path under each of the three economies
 *      (typical, expansion, downturn), read as stored from the published runs (the same cites the results panel reads).
 *      Where a run is not stored for an area and economy, the cell says "not available" with the reason; nothing is
 *      filled in or scaled.
 *   2. Market conditions now: two public national signals (the Federal Reserve's Senior Loan Officer Opinion Survey and
 *      Census New Residential Sales), as published, with their dates and history (a spliced survey series is drawn as
 *      one segment per survey question, never one joined line), from app/public/bundles/market.json
 *      (pipeline/market_signals.py; numbers checked by tools/brief_check.py, R14).
 * The two parts never meet: nothing here reads a signal to choose, rank or suggest an economy. The user chooses the
 * economy; Glassbox compares policies under it and does not forecast the cycle (D-169). The signal half of this module
 * takes no economy and returns none; tests/app/market.test.ts checks that.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { AnswersFile, Choice, Economy } from "./answers.ts";
import type { Bundle, Chamber } from "./contract.ts";
import { statFor } from "./select.ts";
import { NOT_AVAILABLE, reachOf, uncertainReachText } from "./scope.ts";
import { citeSource, forecastFor, triple, type Geo, type PolicyId, type Q, type WorkspaceFile } from "./workspace.ts";

// ---------------------------------------------------------------- 1. side by side under each economy

export const TURN_ECONOMIES: Economy[] = ["typical", "expansion", "downturn"];
export interface TurnCell { q: Q | null; src: string; why: string | null; zero?: boolean; uncertain?: boolean }
export interface TurnRow { economy: Economy; chosen: boolean; current: TurnCell; added: TurnCell | null; note: string | null }

/**
 * Policy families whose increments do not read the baseline (docs/MODEL_AND_ASSUMPTIONS.md, economy conditions; D-169,
 * D-173): their expansion figures are the typical figures by construction, because there is no expansion stress path
 * (only the downturn has one). The note is driven by the family, never by comparing numbers.
 */
export const SAME_AS_TYPICAL_FAMILIES = ["adu", "missing_middle", "tod"] as const;
export const SAME_AS_TYPICAL_NOTE = "Same as typical: ADU, missing-middle and transit-area effects do not depend on the baseline, and only the downturn has its own stress path.";
export const sameAsTypical = (mechanism: string | null | undefined): boolean => (SAME_AS_TYPICAL_FAMILIES as readonly string[]).includes(mechanism ?? "");
const noteFor = (e: Economy, mechanism: string | null | undefined, added: TurnCell | null): string | null =>
  e === "expansion" && added?.q && !added.zero && sameAsTypical(mechanism) ? SAME_AS_TYPICAL_NOTE : null;

const cell = (q: Q | null, src: string, why: string): TurnCell => (q ? { q, src, why: null } : { q: null, src: "", why: `${NOT_AVAILABLE}: ${why}` });

/** Pennsylvania: the published runs' cites (app/public/bundles/pa/workspace.json), official settings. */
export function paTurnRows(w: WorkspaceFile, geo: Geo, policy: PolicyId, chosen: Economy, mechanism: string | null): TurnRow[] {
  const area = geo.kind === "state" ? "the state" : geo.kind === "county" ? "counties" : "districts";
  return TURN_ECONOMIES.map((e) => {
    const f = forecastFor(w, geo, policy, e);
    const cur = triple(f?.currentFive ?? null);
    const current = cell(cur, citeSource(w, f?.currentFive ?? null),
      geo.kind === "state" ? "no stored current-law path for this economy" : `the runs store the current-law path for ${area} under the typical economy only`);
    let added: TurnCell | null = null;
    if (policy !== "current") {
      const reach = reachOf(policy, { reached: f?.reached ?? null, county: geo.kind === "county" ? geo.id : null, q: triple(f?.addedFive ?? null) });
      // a place the bill's reading leaves out where reach is a question for counsel reads "uncertain reach", not 0 homes
      if (reach === "uncertain") added = { q: null, src: citeSource(w, f?.addedFive ?? null), why: uncertainReachText(policy), uncertain: true };
      else if (f?.reached === false) added = { q: [0, 0, 0], src: citeSource(w, f.addedFive), why: null, zero: true };
      else added = cell(triple(f?.addedFive ?? null), citeSource(w, f?.addedFive ?? null), `no stored run for this bill in ${area} under this economy`);
    }
    return { economy: e, chosen: e === chosen, current, added, note: noteFor(e, mechanism, added) };
  });
}

/** New Hampshire: the state from its answer bundle; districts from its district bundle (typical economy only). */
export function nhTurnRows(a: AnswersFile, b: Bundle | null, geo: Geo, choice: Choice | null, chosen: Economy, st: { abbr: string; name: string } = { abbr: "NH", name: "New Hampshire" }): TurnRow[] {
  // New Hampshire first; D-535: any state but Pennsylvania, from its answer and district bundles
  const district = geo.kind === "house" || geo.kind === "senate";
  const f = st.abbr.toLowerCase();
  return TURN_ECONOMIES.map((e) => {
    let current: TurnCell;
    let added: TurnCell | null = null;
    if (district) {
      current = cell(null, "", `the ${st.name} district bundle has no current-law path by district`);
      if (choice) {
        const has = e === "typical" && !!b && b.draws.districts[geo.kind as Chamber]?.[geo.id!]?.[choice.id] !== undefined;
        const s = has ? statFor(b!, geo.kind as Chamber, geo.id!, choice.id) : null;
        added = cell(s ? [s.p10, s.p50, s.p90] : null, `bundles/${f}/districts/draws.json`,
          e === "typical" ? "the district bundle has no figure for this choice" : "districts are stored under the typical economy only");
      }
    } else {
      const base = e === "typical" ? a.context.baseline_five_year : a.choices.find((c) => c.conditions[e]?.baseline_five_year)?.conditions[e]?.baseline_five_year ?? null;
      current = cell(base ? [base.p10, base.p50, base.p90] : null, `bundles/${f}/answers.json (${e} current-law path)`, "no stored current-law path for this economy");
      if (choice) {
        const c = choice.conditions[e]?.five_year;
        added = cell(c ? [c.p10, c.p50, c.p90] : null, `bundles/${f}/answers.json (${choice.id}, ${e})`, "not in the run for this economy");
      }
    }
    return { economy: e, chosen: e === chosen, current, added, note: noteFor(e, choice?.mechanism, added) };
  });
}

// ---------------------------------------------------------------- 2. market conditions now (published readings in, plain text out)

export interface MarketSignal {
  id: string; group: "a" | "b"; source: string; title: string; unit: string; unit_long: string; period: "quarter" | "month";
  meaning: string; series_note: string; latest: { period: string; value: number }; first: string; series_codes: string[];
  /** Where a spliced series changes survey question: the first period of each later question (empty if unspliced). */
  breaks?: { period: string; series: string }[];
  history: [string, number][];
}
export interface MarketSource { publisher: string; name: string; url: string; page: string; licence: string; terms_url: string; attribution: string; raw_file: { sha256: string; accessed: string | null; file: string } }
export interface MarketBundle {
  _bundle: { built_by: string; extracts: Record<string, { path: string; sha256: string }>; used_in_estimates: false };
  label: string; about: string; caution: string; not_shown_rule: string;
  signals: MarketSignal[]; sources: Record<string, MarketSource>; not_shown: { name: string; reason: string }[];
}

/**
 * D-429: what is known about each survey source's sampling error, shown beside its reading. The bundle carries no
 * margin of error for either survey (pipeline/market_signals.py copies the published value only), so none is drawn;
 * the line says so in plain words instead of leaving a survey figure without one.
 */
export const SAMPLING_ERROR: Record<string, string> = {
  fed_sloos_market: "Sampling error: none is published. The survey asks a fixed panel of large banks rather than a random sample, so it comes with no margin of error, and a small move can be a handful of banks changing their answer.",
  census_nrs_for_sale: "Sampling error: this is a survey estimate, and the file Glassbox reads carries no margin of error for it, so none is shown. Read a small month to month change as possibly noise; the latest months are first estimates and are revised later.",
};
export const samplingError = (sourceId: string): string => SAMPLING_ERROR[sourceId] ?? "Sampling error: not stated for this source, so read small changes as possibly noise.";

export function parseMarket(x: unknown): MarketBundle {
  const m = x as MarketBundle;
  if (!m || !Array.isArray(m.signals) || typeof m.caution !== "string" || !m.sources) throw new Error("market.json: not a market bundle");
  if (m._bundle?.used_in_estimates !== false) throw new Error("market.json: signals must be marked as not used in estimates");
  for (const s of m.signals) {
    if (!m.sources[s.source]) throw new Error(`market.json: ${s.id} cites unknown source ${s.source}`);
    const last = s.history[s.history.length - 1];
    if (!last || last[0] !== s.latest.period || last[1] !== s.latest.value) throw new Error(`market.json: ${s.id} latest is not the last history point`);
  }
  return m;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** "2026-09" as "September 2026"; a quarter ("2026 Q4") as stored. */
export function periodLabel(p: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(p);
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : p;
}
/** A value as published (one decimal, as the extract writes it). */
export const valueText = (v: number): string => v.toFixed(1);
/** The plain, dated readout of one signal, as published; no reading of what it implies. */
export function readout(s: MarketSignal): string {
  return `${valueText(s.latest.value)} ${s.unit}, ${periodLabel(s.latest.period)}`;
}
/**
 * A signal's history cut at each change of survey question, one run of points per question, so a chart never joins
 * two questions with one line (levels across a change are not strictly comparable).
 */
export function segments(s: MarketSignal): { from: number; points: [string, number][] }[] {
  const at = new Set((s.breaks ?? []).map((b) => b.period));
  const out: { from: number; points: [string, number][] }[] = [];
  s.history.forEach((h, i) => {
    if (i === 0 || at.has(h[0])) out.push({ from: i, points: [] });
    out[out.length - 1]!.points.push(h);
  });
  return out;
}
/** The year of a history period ("2026 Q4" or "2026-09"), for the chart's axis. */
export const periodYear = (p: string): number => Number(p.slice(0, 4));
