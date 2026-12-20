/**
 * The six Phase I outputs (docs/GLASSBOX-DASHBOARD-SPEC.md Section 11) for a Pennsylvania area (the state, a county, a
 * House or Senate district) and a policy, official or under your assumptions: the district report, the briefing memo,
 * the plain-language summary (with shareable chart images), the research paper, the draft legislation, and the data
 * downloads.
 *
 * What: every figure is an anchor read by code from a committed bundle (lib/outputs/doc.ts): the workspace extract
 *       (bundles/pa/workspace.json, R14 workspace_problems ties each cite to its published run), the permit history
 *       (history.json), the answer bundle (answers.json: caveats, method steps, sensitivity, limits, run records),
 *       the place data (places/, R14 place_problems), the stored lever runs (levers.json, R14 levers_problems), the
 *       calibration card copy (accuracy.json), the law package's starter bills (bills.json) and, for references only,
 *       the economics literature file (knowledge/econ-style/sources.json) and the trap catalog
 *       (knowledge/traps/catalog.json). Under your assumptions the figures are the lever runs' (an exact stored run)
 *       or a straight line between two stored runs (rule "lerp"), and every document carries the banner on every
 *       printed page. Missing figures read "not available". Template text holds no digit and no advice on a vote.
 * Inputs/outputs: the loaded bundles and the view; returns documents (no I/O).
 */
import type { AnswersFile, Choice, Economy } from "../answers.ts";
import { ECONOMY_LABEL } from "../answers.ts";
import type { AccuracyFile } from "../accuracy.ts";
import { accuracyFor, caseName, MECHANISM } from "../accuracy.ts";
import { leversQuery, effectiveSettings, evidenceLabels, ledger, overlayWorkspace, POLICY_LEVERS, resolveLevers, resultLabel, settingText, type LeversFile, type Resolved, type Settings } from "../levers.ts";
import { caveatSet } from "../results.ts";
import { reformTally } from "../labReforms.ts";
import { ADU_TOTAL_METHOD, ADU_TOTAL_SCOPE, countWord, AREA_NOTE, BASELINE_DATA, FACT_LABELS, RANGE_CHANCE, plainLimit, TRACK_WORDS, YOURS_NOTE, dataFact, dataFacts, templateParts, trackFact, trackFacts } from "../knownFacts.ts";
import { BACKTEST_IDS, backtests, type DisplayFiguresFile } from "../displayFigures.ts";
import { E191_NOTE, REACH_READINGS, forecastReach, uncertainReachText } from "../scope.ts";
import { stripPlanning } from "../plain.ts";
import { DISTRICT_CAVEAT, DISTRICT_SPLIT_LINE } from "../select.ts";
import { stressDisplay } from "../evidenceLab.ts";
import { HELD_OUT_GROUP, heldOutParts, type EvidenceFile } from "../evidence.ts";
import { REFORM_TEST_LINE, resultLabel as cardLabel } from "../resultLabels.ts";
import { forecastFor, type Cite, type Geo, type HistoryFile, type PolicyId, type WorkspaceFile } from "../workspace.ts";
import { BASIS_WORDS, OBSERVED_LABEL, STAGE_TEXT, STEP_IDS, STEP_WORDS, pencilsPassed, ROOM_CHECK, unlockedNote, LENS_NAMES, OUTCOME_WORDS, type BillId, type FunnelArea, type FunnelIndex, type LotsHomes, type LensArea, type LensIndex, type PencilsArea, type PencilsIndex } from "../funnel.ts";
import { chartImage, chartPlace, chartSvg, Hh, MB, ML, MR, MT, W, type ChartSpec, type Palette, type Q } from "./chart.ts";
import { bills, esc, LITERALS, lit, prefix, Reader, segsText, year, type Block, type ChartKeyItem, type ChartLabel, type Doc, type N, type Seg } from "./doc.ts";
import { FISCAL_TEXT, LEVELS, SENSITIVITIES, closureRows, districtFile, fiscalView, scenarioFor, isMiddle, marketValueSchool, signRows, signSentence, type Cell, type FCite, type FiscalBundle, type FiscalView, type Reading } from "../fiscal.ts";

// ---------------------------------------------------------------- inputs

export interface BillsFile {
  counsel_caveat: { legal_text: string }; floor_caveat: { legal_text: string };
  variants: Record<string, { kind: string; settings: Record<string, unknown>; snapshot_date: string; header: unknown; title: unknown; parts: { id: string; kind: string; label: unknown; lead: unknown; paras: { legal_text: string; provision: string | null; floor: boolean }[] }[];
    provenance: { provision: string; source: string; tier: string | null }[]; lever_settings: { id: string; lever: string; mapping: string; bias?: string }[]; model_command: string; checks: { check: string; status: string; note?: string | null; scope?: string | null }[];
    /** D-428: the stored run the draft is shown with, its reach setting and whether it is a what-if. */
    paired_run?: { id: string; reach: string | null; what_if: boolean } }>;
  /** The Municipalities Planning Code sections the law package's snapshot holds (the scans of the act read only these). */
  mpc_snapshot?: { sections: string[]; sections_text: string; count: number; note: string };
  /** D-428: each tracked bill's printer's number and last recorded action, from the law package's snapshot. */
  bill_status?: Record<string, { bill: string; version: string; last_action: string; outcome?: string; as_of: string }>;
}
export interface Bundles {
  /** Paired Pennsylvania city test and historical ADU comparisons for legislative memos. */
  economic?: import("../economicEvidence.ts").Exhibit | null;
  ws: WorkspaceFile; hist: HistoryFile; ans: AnswersFile; acc: AccuracyFile; lv: LeversFile; bills: BillsFile;
  /** places/<kind>/<id>.json for the area, and places/state/42.json. */
  place: unknown; stplace: unknown;
  lit: { sources: { id: string; short: string; authors: string; year: number; title: string; venue: string | null; read?: unknown }[] };
  traps: { traps: { id: string; name: string; applies_to: string[]; address: { study?: string } }[] };
  /** Public budgets (bundles/pa/fiscal.json, a pruned copy of validation/fiscal/fiscal_42.json; D-357). */
  fiscal: FiscalBundle;
  /** f7/audit item 4: bundles/evidence.json, for the track-record sentence and the held-back ADU ratio the card shows
   *  beside an ADU "likely high" label; absent in a build without it (the label is then given in words). */
  ev?: EvidenceFile | null;
  /** D-480: the figures shown beside ranges (bundles/display_figures.json), for the measured back-test hit rates; absent
   *  in a build without it (the track record then names no figure). */
  figs?: DisplayFiguresFile | null;
  /** D-402: each scenario's district public budgets (bundles/pa/fiscal_districts/<scenario>.json), for a district. */
  fiscalDistricts?: Record<string, unknown>;
  /** The district bundle's summaries (bundles/pa/districts/draws.json): the paired HB 2186 minus SB 1346 difference by district. */
  pair: { differences?: Record<string, Record<string, Record<string, { p10: number; p50: number; p90: number }>>>; detail?: Record<string, Record<string, Record<string, { reached: boolean }>>> };
  /** The freeze-5 funnel and Pencils files for the area (D-392), with the repository paths they were read from; absent
   *  while those bundles are not in the build (the legacy funnel lines are written then). */
  f5?: F5Docs;
}
export interface F5Docs {
  fi: FunnelIndex; fa: FunnelArea; pi: PencilsIndex; pa: PencilsArea; li?: LensIndex | null; la?: LensArea | null;
  paths: { fi: string; fa: string; pi: string; pa: string; la?: string; li?: string };
}
/** Repository paths of the freeze-5 files for an area. */
export function f5Paths(geo: Geo): F5Docs["paths"] {
  const a = geo.kind === "state" || !geo.id ? "state/42" : `${geo.kind}/${geo.id}`;
  return { fi: `${B}/pa/funnel_geo/index.json`, fa: `${B}/pa/funnel_geo/${a}.json`, pi: `${B}/pa/pencils/index.json`, pa: `${B}/pa/pencils/${a}.json`, la: `${B}/pa/lenses/${a}.json`, li: `${B}/pa/lenses/index.json` };
}
export interface OutView { geo: Geo; policy: PolicyId; economy: Economy; user: Settings }
export type DocKind = "report" | "memo" | "summary" | "paper" | "bill" | "data";
export const DOC_KINDS: { id: DocKind; label: string; plain: string }[] = [
  { id: "report", label: "District report", plain: "Neutral report on the area: today, permits over time, the path if nothing changes, the policy's effect, drivers, limits" },
  { id: "memo", label: "Briefing memo", plain: "One to two pages for staff" },
  { id: "summary", label: "Plain-language summary", plain: "Short summary with shareable chart images" },
  { id: "paper", label: "Research paper", plain: "Data, method, results, sensitivity, validation, limits, references, reproducibility" },
  { id: "bill", label: "Draft legislation", plain: "Starter bill from the lever settings, with the floor clause and the counsel caveat" },
  { id: "data", label: "Data downloads", plain: "Every chart and table as CSV, with each figure's source" },
];
/** The bills tracked in the Pennsylvania library (standing pages are built for each). */
export const TRACKED_BILLS: PolicyId[] = ["hb2186", "sb1346", "hb2185", "hb2155"];

const B = "app/public/bundles";
export function placePath(geo: Geo): string {
  return `${B}/pa/places/${geo.kind === "state" || !geo.id ? "state/42" : `${geo.kind}/${geo.id}`}.json`;
}
export function sourcePaths(geo: Geo): Record<string, string> {
  return {
    ws: `${B}/pa/workspace.json`, hist: `${B}/pa/history.json`, ans: `${B}/pa/answers.json`, acc: `${B}/accuracy.json`, lv: `${B}/pa/levers.json`,
    bills: `${B}/pa/bills.json`, place: placePath(geo), stplace: `${B}/pa/places/state/42.json`, lit: "knowledge/econ-style/sources.json", traps: "knowledge/traps/catalog.json",
    fiscal: `${B}/pa/fiscal.json`, pair: `${B}/pa/districts/draws.json`, figs: `${B}/display_figures.json`,
  };
}

// ---------------------------------------------------------------- the context every document is built from

interface Loc { src: string; ptr: string }
function indexOf(doc: unknown, src: string, into: Map<object, Loc>, ptr = ""): void {
  if (!doc || typeof doc !== "object") return;
  into.set(doc as object, { src, ptr });
  if (Array.isArray(doc)) doc.forEach((x, i) => indexOf(x, src, into, `${ptr}/${i}`));
  else for (const [k, v] of Object.entries(doc)) if (v && typeof v === "object") indexOf(v, src, into, `${ptr}/${esc(k)}`);
}
const INDEX = new WeakMap<object, Map<object, Loc>>();
function locIndex(b: Bundles): Map<object, Loc> {
  let m = INDEX.get(b.ws);
  if (!m || !m.has(b.lv)) { m = new Map(); indexOf(b.ws, "ws", m); indexOf(b.lv, "lv", m); INDEX.set(b.ws, m); }
  return m;
}

const billShort = (label: string) => label.replace(/\s*\(.*\)\s*$/, "");
type Trio = [N, N, N];

export interface Ctx {
  b: Bundles; v: OutView; r: Reader; paths: Record<string, string>;
  choice: Choice | null; ci: number; resolved: Resolved; yours: boolean; wsE: WorkspaceFile;
  name: Seg[]; policy: Seg[]; policyText: string; period: Seg[]; district: boolean;
  fig: (c: Cite | null, yi?: number) => Trio | null;
  /** Under a straight-line estimate: the lever-run pointers of the two stored runs for an area. */
}

/**
 * D-428: decision and experiment codes (D-287, E-074) are record-keeping, not reading: the generated documents quote
 * every stored string without them. The same rule is applied by the R14 checker (tools/brief_check.py no_codes) and by
 * the number check here, because both read a quoted string through this reader.
 */
const CODE = /\b[DE]-\d{2,3}[a-z]?\b/g;
export function noCodes(s: string): string {
  s = stripPlanning(s); // D-432: no internal planning reference either (tools/brief_check.py strip_planning mirrors it)
  if (!/\b[DE]-\d{2,3}[a-z]?\b/.test(s)) return s;
  let t = s.replace(/\b(?:see|of|in)\s+(?=[DE]-\d{2,3}[a-z]?\b)/g, "").replace(CODE, "");
  for (let i = 0; i < 3; i++) {
    t = t.replace(/\(\s*(?:and)?\s*[,;:]*\s*\)/g, "")
      .replace(/\(\s*[,;:]\s*/g, "(")
      .replace(/\s*[,;]\s*\)/g, ")")
      .replace(/\(\s+/g, "(").replace(/\s+\)/g, ")")
      .replace(/,\s*,/g, ",").replace(/;\s*;/g, ";")
      .replace(/\s+([,;:.])/g, "$1")
      .replace(/[,;:]+(?=\.|$)/g, "")
      .replace(/ {2,}/g, " ").trim();
  }
  return t.replace(/^\s*[:,;]\s*/, "").trim();
}
class PlainReader extends Reader {
  override get(src: Parameters<Reader["get"]>[0], ptr: string): unknown {
    const v = super.get(src, ptr);
    return typeof v === "string" ? noCodes(v) : v;
  }
}

export function makeCtx(b: Bundles, v: OutView): Ctx {
  const f5p = b.f5 ? { fi: b.f5.paths.fi, fa: b.f5.paths.fa, pi: b.f5.paths.pi, pa: b.f5.paths.pa, ...(b.f5.la && b.f5.paths.la ? { la: b.f5.paths.la } : {}) } : {};
  // D-402: a district reads its public budgets from the scenario's district file
  const dkey = v.geo.kind === "house" || v.geo.kind === "senate" ? scenarioFor(b.fiscal, v.policy)?.key ?? null : null;
  const fiscald = dkey ? b.fiscalDistricts?.[dkey] : undefined;
  const paths: Record<string, string> = { ...sourcePaths(v.geo), ...f5p, ...(fiscald ? { fiscald: districtFile("pa", dkey!) } : {}), ...(b.ev ? { ev: `${B}/evidence.json` } : {}) };
  const r = new PlainReader({ economic: b.economic, ws: b.ws, hist: b.hist, ans: b.ans, acc: b.acc, lv: b.lv, bills: b.bills, place: b.place, stplace: b.stplace, lit: b.lit, traps: b.traps, fiscal: b.fiscal, pair: b.pair, ...(fiscald ? { fiscald } : {}), ...(b.figs ? { figs: b.figs } : {}), ...(b.ev ? { ev: b.ev } : {}),
    ...(b.f5 ? { fi: b.f5.fi, fa: b.f5.fa, pi: b.f5.pi, pa: b.f5.pa, ...(b.f5.la ? { la: b.f5.la } : {}) } : {}) }, paths);
  const ci = b.ans.choices.findIndex((c) => c.id === v.policy);
  const choice = v.policy === "current" ? null : b.ans.choices[ci] ?? null;
  const resolved = resolveLevers(b.lv, v.policy, v.user);
  const yours = resolved.kind !== "official";
  const wsE = overlayWorkspace(b.ws, b.lv, v.policy, resolved);
  const idx = locIndex(b);
  const g = v.geo;
  const lerpBase = (id: string, scen: string): string | null => {
    const base = `/blocks/${esc(id)}/${esc(scen)}`;
    if (g.kind === "state") return `${base}/state/added_five_year/typical`;
    if (g.kind === "county") return `${base}/counties/${g.id}`;
    return `${base}/districts/${g.kind}/${g.id}/added`;
  };
  const fig = (c: Cite | null, yi?: number): Trio | null => {
    if (!c) return null;
    const at = (i: number) => (yi === undefined ? `/q/${i}` : `/q/${yi}/${i}`);
    const loc = idx.get(c);
    if (loc) return [0, 1, 2].map((i) => r.n(loc.src, `${loc.ptr}${at(i)}`)) as Trio;
    if (c.run === "estimate" && resolved.kind === "approximate" && yi === undefined) {
      const [lo, hi] = resolved.estimate.between;
      const plo = lerpBase(lo, resolved.scenario), phi = lerpBase(hi, resolved.scenario);
      const vlo = (b.lv.runs[lo]!.settings as Record<string, number>)[resolved.lever]!, vhi = (b.lv.runs[hi]!.settings as Record<string, number>)[resolved.lever]!;
      const t = Math.abs(vhi - vlo) < 1e-9 ? 0 : (resolved.value - vlo) / (vhi - vlo);
      if (!plo || !phi || !r.has("lv", `${plo}/q/0`) || !r.has("lv", `${phi}/q/0`)) return null;
      return [0, 1, 2].map((i) => r.lerp("lv", `${plo}/q/${i}`, `${phi}/q/${i}`, t)) as Trio;
    }
    return null;
  };
  const name: Seg[] = g.kind === "state" ? ["Pennsylvania"] : g.kind === "county" ? [b.hist.counties[g.id!]?.name ?? "this county"]
    : [g.kind === "house" ? "House District " : "Senate District ", r.key("ws", `/districts/${g.kind}/${g.id}`)];
  const pText = choice ? billShort(choice.label) : "Current law";
  const policy: Seg[] = [...bills(pText), ...(yours ? [", your assumptions"] : [])];
  const n = b.ws.forecast_years.length - 1;
  const period: Seg[] = [year(r, "ws", "/forecast_years/0"), " to ", year(r, "ws", `/forecast_years/${n}`)];
  return { b, v, r, paths, choice, ci, resolved, yours, wsE, name, policy, policyText: pText, period, district: g.kind === "house" || g.kind === "senate", fig };
}

// ---------------------------------------------------------------- shared pieces

const NA = "no figure";
/** D-428: what a range means, beside the answer's range in every document. */
// D-480 (judging panel): the range is a statement about the simulated futures, not a promise about real outcomes; how
// often such ranges held the real count is in the track-record line. Range words: Paul's ruled sentence (knownFacts).
const between = (lo: Seg, hi: Seg): Seg[] => ["between ", lo, " and ", hi, ` ${RANGE_CHANCE}`];
const p = (...segs: Seg[]): Block => ({ b: "p", segs });
const h2 = (...segs: Seg[]): Block => ({ b: "h", level: 2, segs });
const h3 = (...segs: Seg[]): Block => ({ b: "h", level: 3, segs });
const Pq = (k: "P10" | "P50" | "P90") => lit("quantile", k);
const range = (q: Trio | null): Seg[] => q ? [q[1], " homes (range ", q[0], " to ", q[2], ")"] : [NA];
const econWords = (e: Economy) => (e === "typical" ? "" : ` under ${e === "expansion" ? "an expansion" : "a downturn"}`);

function forecast(c: Ctx, geo: Geo = c.v.geo, e: Economy = c.v.economy) {
  return forecastFor(c.wsE, geo, c.v.policy, e);
}

// The official fiscal and capacity calculations use the typical economy even when the view changes.
function officialUncertain(c: Ctx, policy: PolicyId = c.v.policy): boolean {
  if (REACH_READINGS[policy]?.modelled !== "excluded") return false;
  return forecastReach(policy, c.v.geo, forecastFor(c.b.ws, c.v.geo, policy, "typical")) === "uncertain";
}

/** Section 8.1's answer sentence, as anchored segments. */
export function answerSegs(c: Ctx): Seg[] {
  const f = forecast(c);
  const econ = econWords(c.v.economy);
  if (!c.choice) {
    const q = c.fig(f?.currentFive ?? null);
    return q ? ["If nothing changes, about ", q[1], " homes are likely to be permitted in ", ...c.name, " over five years (", ...c.period, "), ", ...between(q[0], q[2]), `${econ}.`]
      : ["If nothing changes: the five-year path for ", ...c.name, ` is ${NA}${econ}.`];
  }
  const who: Seg[] = c.yours ? ["Your policy, based on ", ...bills(c.policyText), ","] : bills(c.policyText);
  // Paul (2026-11-30): no figure (rail stop data missing): the reason, never 0 or a range
  const naWhy = f?.notAvailable ?? c.choice.not_available ?? null;
  if (naWhy) return [...who, " added homes in ", ...c.name, `: ${naWhy}.`];
  const reach = forecastReach(c.v.policy, c.v.geo, f);
  if (reach === "uncertain") return [...who, " in ", ...c.name, ": ", uncertainReachText(c.v.policy), "."];
  if (f?.reached === false) return [...who, " does not reach ", ...c.name, ": it adds no homes there (the bill's reach)."];
  const q = c.fig(f?.addedFive ?? null);
  if (!q) return [...who, " added homes in ", ...c.name, `: ${NA} for this area and economy${c.resolved.kind === "none" ? " (no stored run for this combination of settings)" : ""}.`];
  return [...who, ` would likely add ${c.resolved.kind === "approximate" ? "approximately" : "about"} `, q[1], " permitted homes in ", ...c.name, " over five years (", ...c.period, "), ", ...between(q[0], q[2]), `, relative to current law${econ}.`];
}

function bannerSegs(c: Ctx): Seg[] | null {
  if (!c.yours) return null;
  const rows = ledger(c.v.policy, c.v.user);
  const val = (s: string): Seg => (!/\d/.test(s) ? s : (LITERALS.setting_text as Set<string>).has(s) ? lit("setting_text", s) : lit("setting", s));
  // D-396 minor 7: the changed levers' evidence labels beside the result, as on screen
  const labels = evidenceLabels(c.v.policy, c.v.user);
  return [`${resultLabel(c.resolved)}. Changed from official: `, ...rows.flatMap((x, i): Seg[] => [i ? "; " : "", ...bills(x.label), ", from ", val(x.from), " to ", val(x.to)]), ". ", ...(labels.length ? [`Evidence: ${labels.join("; ")}. `] : []), "Official figures are one click away in the workspace."];
}

/** Caveats: one short line (linked to the full list) and the full list, each read as stored. */
/** The bill's stored reach reading for Philadelphia and Pittsburgh (a question for counsel), as template text with bill numbers as literals. */
export function reachNoteBlocks(c: Ctx): Block[] {
  const r = REACH_READINGS[c.v.policy];
  if (!r) return [];
  const segs: Seg[] = r.note.split(/(Title 53)/).filter(Boolean).flatMap((x): Seg[] => (x === "Title 53" ? [lit("ref", x)] : bills(x)));
  return [{ b: "p", cls: "caveat-line", segs }];
}
function caveatShort(c: Ctx, more = " More: see Caveats in full."): Block[] {
  const set = caveatSet(c.choice, c.v.economy, c.choice?.mechanism === "missing_middle" ? [E191_NOTE] : []);
  return set ? [{ b: "p", cls: "caveat-line", segs: [set.short, more] }] : [];
}
function e191Segs(): Seg[] {
  const out: Seg[] = [];
  for (const part of noCodes(E191_NOTE).split(/(freeze-3)/)) if (part) out.push(part === "freeze-3" ? lit("e191", part) : part);
  return out;
}
/** The caveats in full. brief (D-428; memo and summary): the sensitivity note and the alternative estimate are left to
 *  the district report, because they state statewide missing-middle figures from other readings, and a staff page keeps
 *  one statewide figure, the current run's. */
function caveatsFull(c: Ctx, brief = false): Block[] {
  if (!c.choice) return [];
  const base = `/choices/${c.ci}`;
  const items: Seg[][] = [];
  const keys = brief ? (["headline_caution", "reach_note"] as const) : (["headline_caution", "sensitivity_note", "alternative_estimate", "reach_note"] as const);
  for (const k of keys) if (c.choice[k]) items.push([c.r.q("ans", `${base}/${k}`)]);
  if (brief && (c.choice.sensitivity_note || c.choice.alternative_estimate)) items.push(["Other readings of the missing-middle rate, and what they would give, are in the district report; the figure above is the current run's."]);
  if (c.choice.stand_in) items.push(["Stand-in: ", c.r.q("ans", `${base}/stand_in`)]);
  if (c.choice.conditions[c.v.economy]?.stress_label) items.push(["Downturn: ", c.r.q("ans", `${base}/conditions/${c.v.economy}/stress_label`)]);
  if (c.choice.mechanism === "missing_middle") items.push(e191Segs());
  return items.length ? [h2("Caveats in full"), { b: "list", items }] : [];
}

/**
 * D-480: what is known about the answer, in three short lines (range, data, track record; lib/knownFacts.ts), in place
 * of the withdrawn confidence label. The range is the answer's own anchored range; the data and track-record lines are
 * template text with no digit (the track record names no case here, since the case labels carry years). An area below
 * the state, or your own settings, gets one note instead.
 */
function knownBlock(c: Ctx): Block[] {
  const f = forecast(c);
  if (c.choice && (f?.notAvailable ?? c.choice.not_available)) return [];
  if (c.yours && c.choice) return [p(YOURS_NOTE)];
  const q = c.fig((c.choice ? f?.addedFive : f?.currentFive) ?? null);
  if (!q) return [];
  const bt = c.b.figs ? backtests(c.b.figs) : null;
  const range: Seg[] = [`${FACT_LABELS.range}: Between `, q[0], " and ", q[2], ` ${RANGE_CHANCE}.`];
  // a county's current-law range was back-tested as a county range; other areas below the state were not
  if (c.v.geo.kind === "county" && !c.choice && bt) {
    return [{ b: "list", items: [range, [`${FACT_LABELS.data}: ${BASELINE_DATA}`], [`${FACT_LABELS.track}: `, ...btSegs(c, TRACK_WORDS.baseline_county, "county")]] }];
  }
  if (c.v.geo.kind !== "state") return [p(AREA_NOTE)];
  const data = c.choice ? dataFact(dataFacts(c.b.ans, c.choice)) : BASELINE_DATA;
  // r7fix / f7/audit item 4: as on the card, an ADU result's one track record is the held-out line beside its label
  if (heldOutSegs(c)) return [{ b: "list", items: [range, [`${FACT_LABELS.data}: ${data}`], ...(bt ? [["How the ranges held: ", ...btSegs(c, TRACK_WORDS.reform_range, "state")]] : [])] }];
  const track: Seg[] = c.choice
    ? [trackFact(trackFacts(c.b.ans, c.choice), { names: false }), ...(bt ? [" ", ...btSegs(c, TRACK_WORDS.reform_range, "state")] : [])]
    : bt ? btSegs(c, TRACK_WORDS.baseline_state, "state") : [TRACK_WORDS.baseline];
  return [{ b: "list", items: [range, [`${FACT_LABELS.data}: ${data}`], [`${FACT_LABELS.track}: `, ...track]] }];
}
/** A track-record template with each measured hit rate anchored on the figures file (its value under the shown rule). */
function btSegs(c: Ctx, t: string, level: "state" | "county"): Seg[] {
  const ids: Record<string, string> = BACKTEST_IDS[level];
  return templateParts(t).map((x) => {
    if (typeof x === "string") return x;
    const id = ids[x.key];
    if (!id) throw new Error(`known facts: no figure for {${x.key}}`);
    const f = c.b.figs!.figures[id]!;
    return c.r.n("figs", `/figures/${id}/value`, "pct", f.dp ?? 0);
  });
}

function allTypesAdu(c: Ctx): boolean {
  return (c.resolved.kind === "official" ? c.choice?.scenario : "scenario" in c.resolved ? c.resolved.scenario : null) === "adu_all_types";
}
const broaderCount = " " + ADU_TOTAL_SCOPE;

function fiveYearRows(c: Ctx, geo: Geo, label: Seg[]): Seg[][][] {
  const f = forecast(c, geo);
  // Paul (2026-11-30): a policy row with no figure (rail stop data missing) gives the reason in each cell, never 0
  const naWhy = f?.notAvailable ?? (geo.kind === "state" ? c.choice?.not_available ?? null : null);
  const row = (what: string | Seg[], q: Trio | null, why: string = NA): Seg[][] => [[...label], typeof what === "string" ? [what] : what, ...(q ? [[q[0]], [q[1]], [q[2]]] : [[why], [why], [why]])];
  const out = [row("If nothing changes", c.fig(f?.currentFive ?? null))];
  if (c.choice) {
    // Keep the statewide row even when the selected area's inclusion depends on a legal reading.
    const uncertain = forecastReach(c.v.policy, geo, f) === "uncertain";
    out.push(row(["With ", ...bills(c.policyText), c.yours ? " (your assumptions)" : "", ...(uncertain ? [" (area assumed excluded)"] : [])], naWhy ? null : c.fig(f?.withPolicyFive ?? null), naWhy ?? NA));
    out.push(row(`Added homes, relative to current law${c.yours ? " (your assumptions)" : ""}`, naWhy || f?.reached === false || uncertain ? null : c.fig(f?.addedFive ?? null), naWhy ?? (uncertain ? "uncertain reach" : NA)));
  }
  return out;
}
function fiveYearTable(c: Ctx, name: string): Block {
  const rows = fiveYearRows(c, c.v.geo, c.name);
  if (c.v.geo.kind !== "state") rows.push(...fiveYearRows(c, { kind: "state", id: null }, ["Pennsylvania"]));
  const caption: Seg[] = ["Homes likely to be permitted over five years (", ...c.period, `), ${ECONOMY_LABEL[c.v.economy].toLowerCase()} economy.`];
  if (allTypesAdu(c)) caption.push(broaderCount);
  if (name === "key-figures" && allTypesAdu(c)) caption.push(" " + ADU_TOTAL_METHOD);
  else if (c.choice && forecast(c, { kind: "state", id: null })?.withPolicyFive) caption.push(" We calculate the change in each simulation, then take the median. Subtracting the two medians can give a different answer.");
  return { b: "table", name, caption, head: ["Area", "Figure", ["Low end (", Pq("P10"), ")"], ["Median (", Pq("P50"), ")"], ["High end (", Pq("P90"), ")"]], rows };
}

function byYearTable(c: Ctx, name: string): Block {
  const f = forecast(c);
  const why = f?.notAvailable ?? c.choice?.not_available ?? NA; // Paul (2026-11-30): the reason, never 0
  const rows: Seg[][][] = c.b.ws.forecast_years.map((_, i) => {
    const cur = c.fig(f?.currentByYear ?? null, i), wp = c.fig(f?.withPolicyByYear ?? null, i);
    return [[year(c.r, "ws", `/forecast_years/${i}`)], ...(cur ? [[cur[0]], [cur[1]], [cur[2]]] : [[NA], [NA], [NA]]), ...(c.choice ? (wp ? [[wp[0]], [wp[1]], [wp[2]]] : [[why], [why], [why]]) : [])];
  });
  const head: (string | Seg[])[] = ["Year", ["If nothing changes, ", Pq("P10")], [Pq("P50")], [Pq("P90")], ...(c.choice ? [["With ", ...bills(c.policyText), ", ", Pq("P10")], [Pq("P50")], [Pq("P90")]] : [])];
  return { b: "table", name, caption: ["Homes likely to be permitted each year in ", ...c.name, ` (each year's own range; ${c.v.economy === "typical" || c.v.geo.kind === "state" ? "" : "counties and districts have yearly figures for the typical economy only; "}${c.yours ? "your-assumptions results have yearly figures only for an exact stored run, statewide" : "official runs"}).${allTypesAdu(c) ? broaderCount : ""}`], head, rows };
}

/** Permit history by building type, the latest ten years in the table (all years in the chart and the download). */
function historyPtr(c: Ctx, geo: Geo, t: string, i: number): string | null {
  if (geo.kind === "state") return `/state/${esc(t)}/${i}`;
  if (geo.kind === "county") return `/counties/${geo.id}/${esc(t)}/${i}`;
  return `/districts/${geo.kind}/${geo.id}/${esc(t)}/${i}`;
}
function histCell(c: Ctx, ptr: string | null): Seg[] { return ptr && c.r.has("hist", ptr) ? [c.r.n("hist", ptr, "exact")] : [NA]; }
function historyBlocks(c: Ctx, nameT: string, all = false): Block[] {
  const h = c.b.hist;
  const types = Object.keys(h.types);
  const n = h.years.length;
  const from = all ? 0 : Math.max(0, n - 10);
  const idx = h.years.map((_, i) => i).slice(from);
  const rows = idx.map((i): Seg[][] => [[year(c.r, "hist", `/years/${i}`)], ...types.map((t) => histCell(c, historyPtr(c, c.v.geo, t, i))),
    ...(c.v.geo.kind === "state" ? [] : types.map((t) => histCell(c, historyPtr(c, { kind: "state", id: null }, t, i))))]);
  const head = ["Year", ...types.map((t) => `${typeWords(t)}, this area`), ...(c.v.geo.kind === "state" ? [] : types.map((t) => `${typeWords(t)}, state`))];
  const tbl: Block = { b: "table", name: nameT, caption: ["Census building permits by building type, ", year(c.r, "hist", `/years/${from}`), " to ", year(c.r, "hist", `/years/${n - 1}`), c.district ? " (place files allocated to districts by where homes were built)" : c.v.geo.kind === "state" ? " (sum of the county files)" : "", c.v.geo.kind === "state" ? "." : ", with the state beside it."], head, rows };
  return [tbl];
}
const typeWords = (t: string) => ({ "1": "Single-family", "2-4": "Two to four units", "5+": "Five or more units" } as Record<string, string>)[t] ?? t;

function chartSpec(c: Ctx): ChartSpec {
  const h = c.b.hist;
  const types = Object.keys(h.types);
  const val = (t: string, i: number) => { const ptr = historyPtr(c, c.v.geo, t, i); return ptr && c.r.has("hist", ptr) ? (c.r.get("hist", ptr) as number) : null; };
  const f = forecast(c);
  const qs = (cite: Cite | null): Q[] | null => (cite && Array.isArray(cite.q[0]) ? (cite.q as Q[]) : null);
  const cur = qs(f?.currentByYear ?? null), wp = qs(f?.withPolicyByYear ?? null);
  return {
    years: h.years, stacks: types.map((t) => ({ key: t, label: typeWords(t), values: h.years.map((_, i) => val(t, i)) })),
    path: cur ? { years: c.b.ws.forecast_years, q: cur } : null,
    policy: wp && c.choice ? { years: c.b.ws.forecast_years, q: wp, label: `With ${c.policyText}` } : null,
  };
}
/**
 * The document chart: the SVG (no text) with its scale, years and divider laid over it as HTML and its key under it,
 * every figure an anchor. The scale is labelled at stored figures (the largest one the chart draws, and the one nearest
 * half of it), so no label is a number the run did not store; bars and ranges start from zero at the bottom line.
 */
function chartBlock(c: Ctx, name: string, table: string): Block {
  const spec = chartSpec(c);
  const pl = chartPlace(spec);
  const f = forecast(c);
  const cands: { v: number; seg: N }[] = [];
  const types = Object.keys(c.b.hist.types);
  c.b.hist.years.forEach((_, i) => types.forEach((t) => {
    const ptr = historyPtr(c, c.v.geo, t, i);
    if (ptr && c.r.has("hist", ptr)) cands.push({ v: c.r.get("hist", ptr) as number, seg: c.r.n("hist", ptr, "exact") });
  }));
  for (const cite of [f?.currentByYear ?? null, c.choice ? f?.withPolicyByYear ?? null : null]) {
    if (!cite) continue;
    c.b.ws.forecast_years.forEach((_, i) => { const q = c.fig(cite, i); if (q) for (const n of q) if (n.rule !== "lerp") cands.push({ v: c.r.get(n.src, n.ptr) as number, seg: n }); });
  }
  const top = cands.filter((x) => x.v > 0).sort((a, b) => b.v - a.v)[0] ?? null;
  const mid = top ? cands.filter((x) => x.v > 0 && x.v < top.v && Math.abs(x.v - top.v / 2) <= top.v * 0.2).sort((a, b) => Math.abs(a.v - top.v / 2) - Math.abs(b.v - top.v / 2))[0] ?? null : null;
  const ticks = [top, mid].filter((x): x is { v: number; seg: N } => !!x);
  const label = `Homes permitted each year in the area by building type, then the five-year path if nothing changes with its range${spec.policy ? `, and with ${c.policyText}` : ""}. Figures in the table that follows.`;
  const over: ChartLabel[] = ticks.map((t) => ({ cls: "y", left: (100 * ML) / W, top: pl.yPct(t.v), segs: [t.seg] }));
  const base = (100 * (Hh - MB)) / Hh;
  const half = (100 * (W - ML - MR)) / W / (Math.max(...spec.years, ...(spec.path?.years ?? [])) - Math.min(...spec.years, ...(spec.path?.years ?? [])) + 1) / 2;
  const h = c.b.hist, fy = c.b.ws.forecast_years;
  if (h.years.length) {
    over.push({ cls: "x", left: pl.xPct(h.years[0]!) - half, top: base, segs: [year(c.r, "hist", "/years/0")] });
    over.push({ cls: "x", right: 100 - pl.xPct(h.years[h.years.length - 1]!) - half, top: base, segs: [year(c.r, "hist", `/years/${h.years.length - 1}`)] });
  }
  if (spec.path || spec.policy) {
    over.push({ cls: "x", left: pl.xPct(fy[0]!) - half, top: base, segs: [year(c.r, "ws", "/forecast_years/0")] });
    over.push({ cls: "x", right: (100 * MR) / W, top: base, segs: [year(c.r, "ws", `/forecast_years/${fy.length - 1}`)] });
  }
  if (pl.dividerPct !== null) {
    over.push({ cls: "div", right: 100 - pl.dividerPct + 0.6, top: (100 * MT) / Hh, segs: ["permits counted"] });
    over.push({ cls: "div", left: pl.dividerPct + 0.6, top: (100 * MT) / Hh, segs: ["modelled path"] });
  }
  const with_: Seg[] = c.choice ? bills(`With ${c.policyText}`) : [];
  const key: ChartKeyItem[] = [
    ...types.map((t, k): ChartKeyItem => ({ cls: `t${k}`, kind: "fill", segs: [`${typeWords(t)}, permits counted`] })),
    ...(spec.path ? [{ cls: "median", kind: "line", segs: ["If nothing changes, median"] }, { cls: "band", kind: "fill", segs: ["If nothing changes, range"] }] as ChartKeyItem[] : []),
    ...(spec.policy ? [{ cls: "pline", kind: "line", segs: [...with_, ", median"] }, { cls: "pband", kind: "fill", segs: [...with_, ", range"] }] as ChartKeyItem[] : []),
  ];
  return { b: "chart", name, table, caption: ["Permits by year, then the path ahead (figures in the tables). The shaded band is the range."],
    svg: chartSvg(spec, label, ticks.map((t) => t.v)), image: name, aspect: `${W} / ${Hh}`, over, key,
    note: ["Vertical scale: homes permitted a year (Census building permits, then the modelled path). Bars and ranges start from zero at the bottom line; each labelled line is a figure from the tables. Left of the dashed line, permits counted; right of it, the modelled five-year path."] };
}
/** The shareable image of a document's chart (title, years, scale and legend written in). */
export function chartImageFor(c: Ctx, p: Palette): { name: string; svg: string } {
  const spec = chartSpec(c);
  const area = c.name.map((s) => (typeof s === "string" ? s : s.text)).join("");
  const run = segsText(editionRun(c));
  const warnings = resultNotes(c).map((b) => b.b === "p" ? segsText(b.segs) : "").join(" ");
  const series = spec.policy ? " with " + c.policyText : c.choice ? " (current law only)" : "";
  const source = [
    "Glassbox Housing  /  " + ECONOMY_LABEL[c.v.economy] + " economy  /  " + run,
    (c.b.ans.created ? "Bundle dated " + c.b.ans.created + ". " : "") + segsText(c.period) + ". Census Building Permits Survey and Glassbox runs. " + measurement(c),
    c.yours ? "Your assumptions are on. See the changed settings in the accompanying report." : "",
  ].filter(Boolean).join(" ");
  return { name: "chart-permits-and-path.svg", svg: chartImage(spec, area + ": homes permitted each year, and the path ahead" + series, source, p, warnings) };
}

/** The area today, from the place data, with the state beside it. */
const FACTS: { fact: string; label: string; rule: "int" | "pct" | "dp1"; dollars?: boolean }[] = [
  { fact: "population", label: "People", rule: "int" },
  { fact: "households", label: "Households", rule: "int" },
  { fact: "housing_units", label: "Homes (housing units)", rule: "int" },
  { fact: "median_age", label: "Median age", rule: "dp1" },
  { fact: "median_household_income", label: "Median household income", rule: "int", dollars: true },
  { fact: "renter_share", label: "Households that rent", rule: "pct" },
  { fact: "vacancy_rate", label: "Homes vacant", rule: "pct" },
  { fact: "median_gross_rent", label: "Median rent (gross, monthly)", rule: "int", dollars: true },
  { fact: "median_value", label: "Median home value (owner estimate)", rule: "int", dollars: true },
  { fact: "renters_cost_burdened_share", label: "Renters paying more than thirty percent of income", rule: "pct" },
  { fact: "units_2_4_share", label: "Homes in buildings of two to four units", rule: "pct" },
  { fact: "units_permitted_2021_2025_per_1000_homes", label: "Homes permitted in the latest five years, per thousand homes", rule: "dp1" },
];
function factPtr(doc: unknown, fact: string): string | null {
  const secs = (doc as { sections: Record<string, { fact: string }[]> }).sections;
  for (const [s, fs] of Object.entries(secs)) { const j = fs.findIndex((f) => f.fact === fact); if (j >= 0) return `/sections/${esc(s)}/${j}`; }
  return null;
}
function factCell(c: Ctx, src: "place" | "stplace", f: (typeof FACTS)[number]): Seg[] {
  const ptr = factPtr(c.r.docs[src], f.fact);
  if (!ptr) return [NA];
  const x = c.r.get(src, ptr) as { v: number | null; reason?: string };
  if (x.v === null) return [`${NA}`, ...(x.reason ? [" (", c.r.q(src, `${ptr}/reason`), ")"] : [])];
  const n = c.r.n(src, `${ptr}/v`, f.rule, f.rule === "pct" ? 1 : 0);
  return f.dollars ? ["$", n] : [n];
}
const VS: Record<string, string> = { higher: "higher than the state", lower: "lower than the state", not_different: "not clearly different from the state" };
function todayTable(c: Ctx, name: string): Block {
  const state = c.v.geo.kind === "state";
  const rows = FACTS.map((f): Seg[][] => {
    const ptr = factPtr(c.r.docs.place, f.fact);
    const vs = ptr ? (c.r.get("place", ptr) as { vs?: string }).vs : undefined;
    return [[f.label], factCell(c, "place", f), ...(state ? [] : [factCell(c, "stplace", f), [vs && VS[vs] ? VS[vs]! : "not compared"]])];
  });
  // Use the published survey version and the years of this specific permit-rate measure.
  const run = c.choice?.run ?? "current";
  const acs = c.b.ans.runs[run]?.data_versions.findIndex((v) => v.source === "census_acs5_households") ?? -1;
  const caption: Seg[] = [acs >= 0 ? c.r.q("ans", `/runs/${esc(run)}/data_versions/${acs}/version`) : "Census American Community Survey five-year estimates"];
  const rate = FACTS.find((f) => f.fact.startsWith("units_permitted_"));
  const span = rate?.fact.match(/^units_permitted_(\d{4})_(\d{4})_/);
  const from = c.b.hist.years.indexOf(Number(span?.[1])), to = c.b.hist.years.indexOf(Number(span?.[2]));
  caption.push(". Census building permits");
  if (from >= 0 && to > from) caption.push(" from ", year(c.r, "hist", `/years/${from}`), " to ", year(c.r, "hist", `/years/${to}`));
  caption.push(".");
  if (!state) caption.push(" Comparisons account for margins of error.");
  return { b: "table", name, caption,
    head: state ? ["Measure", "Pennsylvania"] : ["Measure", "This area", "Pennsylvania", "Compared with the state"], rows };
}

/**
 * The freeze-5 funnel lines (D-392): the four stages for the area, each figure anchored to its per-area file, with the
 * step rows under Fits and, unless the modelled stage has passed (ruling 4), the observed stand-in under its label.
 * Official settings (the stored lever runs' funnel blocks are shown in the workspace).
 */
/** D-398: the room check as on screen, its county count a registered literal (R14 kind e192). */
const roomCheckSegs = (): Seg[] => { const [a, b] = ROOM_CHECK.split("10 rural and suburban counties"); return [a!, lit("e192", "10 rural and suburban counties"), `${b}.`]; };
function funnelBlocksF5(c: Ctx, f: F5Docs): Block[] {
  const naWhy = forecast(c)?.notAvailable ?? c.choice?.not_available ?? null; // Paul (2026-11-30): no stage figures, never 0
  if (naWhy) return [h3("From homes allowed to homes likely permitted"), p(`${naWhy}.`)];
  const bill = c.v.policy as BillId;
  const byBill = f.fa.bills[bill];
  if (!byBill?.settings.official) return [h3("From homes allowed to homes likely permitted"), p("The funnel is computed bill by bill, for ", ...bills(Object.values(f.fi.bills).map((x) => x!.name).join(", ")), ".")];
  const base = `/bills/${bill}/settings/official`;
  const b = byBill.settings.official;
  const tri = (ptr: string): Seg[] => [c.r.n("fa", `${ptr}/p50`), " (range ", c.r.n("fa", `${ptr}/p10`), " to ", c.r.n("fa", `${ptr}/p90`), ")"];
  const none = b.reach === "not_reached";
  /** "N homes (80% range a to b)", as the screen writes a homes figure */
  const homesTri = (ptr: string): Seg[] => [c.r.n("fa", `${ptr}/p50`), " homes (range ", c.r.n("fa", `${ptr}/p10`), " to ", c.r.n("fa", `${ptr}/p90`), ")"];
  // D-396 M6: the screen's headline (homes added), then the lots, the gross count where it differs and, under Unlocked,
  // the note (lib/funnel.ts headlineOf, grossOf, noteOf)
  const stage = (label: string, ptr: string, x: LotsHomes): Seg[] => none ? [`${label}: none; the bill does not reach this area.`]
    : [`${label}: `, ...homesTri(`${ptr}/homes`), " added, on ", ...tri(`${ptr}/lots`), " lots",
      ...(x.homes_gross && JSON.stringify(x.homes_gross) !== JSON.stringify(x.homes) ? ["; ", ...homesTri(`${ptr}/homes_gross`), " in all, including the existing house"] as Seg[] : []),
      ".", ...(ptr.endsWith("/unlocked") && unlockedNote(x) ? [" ", ...(x.note ? [c.r.q("fa", `${ptr}/note`)] : [unlockedNote(x)!])] as Seg[] : [])];
  const steps: Seg[][] = STEP_IDS.map((id) => {
    const s = b.fits.steps[id];
    const sp = `${base}/fits/steps/${id}`;
    return s.applies
      ? [`${STEP_WORDS[id]}: removes `, ...tri(`${sp}/removed`), ` lots; ${BASIS_WORDS[s.basis]}${s.county_rate ? ", county rate" : ""}.`]
      : [`${STEP_WORDS[id]}: does not apply to this bill.`];
  });
  const pm = pencilsPassed(f.pi) ? f.pa.modelled?.bills[bill]?.settings.official ?? null : null;
  const gate = pencilsPassed(f.pi);
  // D-428: each stage names its basis (what kind of figure it is)
  const PB = "Basis: observed building permits";
  const pencils: Seg[] = none && pm ? [`${STAGE_TEXT.pencils.label}: none; the bill does not reach this area.`] : pm
    ? [`${STAGE_TEXT.pencils.label} (basis: the model's builder test): `, c.r.n("pa", `/modelled/bills/${bill}/settings/official/homes/p50`), " (range ", c.r.n("pa", `/modelled/bills/${bill}/settings/official/homes/p10`), " to ", c.r.n("pa", `/modelled/bills/${bill}/settings/official/homes/p90`), "), at today's costs and rents."]
    // D-396: an area with no municipality in the Building Permits Survey says so, as on screen, never "0 buildings"
    : f.pa.observed.covered === false && f.pa.observed.office_note ? [`${PB}. ${OBSERVED_LABEL}: `, c.r.q("pa", "/observed/office_note"), "."]
    : f.pa.observed.covered === false ? [`${PB}. ${OBSERVED_LABEL}: not in the Building Permits Survey `, year(c.r, "pi", "/observed/first_year"), " to ", year(c.r, "pi", "/observed/last_year"), ", so there is no count for this area."]
    : [`${PB}. ${OBSERVED_LABEL}: `, c.r.n("pa", "/observed/buildings", "int"), " buildings with two to four homes (", c.r.n("pa", "/observed/homes", "int"), " homes) permitted from ", year(c.r, "pi", "/observed/first_year"), " to ", year(c.r, "pi", "/observed/last_year"),
      ...(gate ? [". The model's test of whether buildings pay (the builder test) passed, but this area has no modelled figure for this stage in the bundle; this observed count stands in its place."] as Seg[]
        : [". The model's own test of whether buildings pay (the builder test) has not passed, so its figure for this stage is not shown; this observed count stands in its place."] as Seg[]),
      ...(f.pa.observed.office_note ? [" ", c.r.q("pa", "/observed/office_note"), "."] as Seg[] : [])];
  const built = none ? null : c.fig(forecast(c)?.addedFive ?? null);
  const BB = `${STAGE_TEXT.built.label} (basis: the model's full run)`;
  const builtSegs: Seg[] = none ? [`${STAGE_TEXT.built.label}: none.`] : built ? [`${BB}: `, ...range(built), c.yours ? ", under your assumptions." : "."] : [`${BB}: `, ...tri(`${base}/likely_built/homes`), " homes."];
  // These marks share a zero baseline. Only draw comparable official, typical medians in the same area.
  const capacity: Block[] = [];
  if (built && !c.yours && c.v.economy === "typical" && c.choice?.mechanism === "adu" && b.reach === "reached") {
    const figures = [c.r.n("fa", base + "/unlocked/homes/p50"), c.r.n("fa", base + "/fits/homes/p50"), built[1]];
    if (figures.every((v) => v.full !== undefined && v.full >= 0)) {
      capacity.push({ b: "capacity", figures });
    }
  }
  return [h3("From homes allowed to homes likely permitted"), ...(f.fi.fixture || f.pi.fixture || !!f.li?.fixture ? [p("Test fixture: these funnel and lens figures are synthetic and stand in for the funnel bundle.")] : []), ...capacity, { b: "list", ordered: true, items: [
    stage(`${STAGE_TEXT.unlocked.label} (basis: the bill's text applied to counted single-family lots)`, `${base}/unlocked`, b.unlocked),
    stage(`${STAGE_TEXT.fits.label} (basis: a lot-area check only, not a site plan; the steps below name the basis of each other barrier)`, `${base}/fits`, b.fits),
    pencils,
    builtSegs,
  ] }, ...(c.yours ? [p("The first three stages are at the bill's official settings.")] : []), p("What stands between allowed and fits, step by step:"), { b: "list", items: steps }, p(...roomCheckSegs())];
}

function funnelBlocks(c: Ctx): Block[] {
  if (!c.choice) return [];
  if (officialUncertain(c)) return [
    h3("From homes allowed to homes likely permitted"),
    p("The official calculation excludes this area under its reading of the bill. Counsel should confirm coverage before a local estimate is used."),
  ];
  if (c.b.f5) return funnelBlocksF5(c, c.b.f5);
  const f = forecast(c);
  const naWhy = f?.notAvailable ?? c.choice.not_available ?? null;
  if (naWhy) return [h3("From unlocked to likely permitted"), p(`${naWhy}.`)];
  const built = f?.reached === false ? null : c.fig(f?.addedFive ?? null);
  let lots: Seg[] = [NA];
  if (c.v.geo.kind === "county") { const q = c.fig(c.b.ws.counties[c.v.geo.id!]?.eligible_lots ?? null); if (q) lots = [q[1], " eligible single-family lots (range ", q[0], " to ", q[2], ")"]; }
  else if (c.v.geo.kind === "state") { const j = c.choice.math.steps.findIndex((s) => /^eligible_lots\b/.test(s.source ?? "")); if (j >= 0) lots = [c.r.q("ans", `/choices/${c.ci}/math/steps/${j}/value`)]; }
  else lots = [`${NA} for districts (lots are counted by county)`];
  return [h3("From unlocked to likely permitted"), { b: "list", ordered: true, items: [
    ["Unlocked, lots where the policy allows new homes: ", ...lots, "."],
    [`Fits, lots where the homes physically fit: ${NA} (the published model does not report this stage on its own).`],
    [`Pencils, where the homes make financial sense: ${NA} (weighed inside the model's single calculation, not reported on its own).`],
    ["Likely permitted, over five years: ", ...range(built), c.yours ? ", under your assumptions." : "."],
  ] }];
}

/** The sensitivity panel can describe a narrower outcome than the bill's headline. */
function sensitivityScope(c: Ctx): Block[] {
  const measure = c.choice?.sensitivity_measure;
  if (!measure || measure.same_as_headline) return [];
  const path = `/choices/${c.ci}/sensitivity_measure`;
  const segs: Seg[] = ["Sensitivity covers ", c.r.q("ans", path + "/label"), " only. Its reference is ", c.r.n("ans", path + "/p50"), " homes. These tests cannot quantify uncertainty in the whole bill."];
  if (c.choice?.sensitivity_basis?.includes("without") && c.v.policy === "sb1346") segs.push(" The test also omits the bill's municipal exclusions.");
  return [{ b: "p", cls: "caveat-line", segs }];
}

/** Use the same plain-language labels as the lab for standardized inputs.
 * Leave the stored low and high settings and the results anchored to their run. */
function assumptionLabel(c: Ctx, j: number): Seg {
  const a = c.choice!.assumptions[j]!;
  if (/^(yield_dispersion|fees_pool_z_(urban|suburban|rural)|ins_trend_z)$/.test(a.id)) {
    return stressDisplay({ id: a.id, label: a.label, from: String(a.low_value), to: String(a.high_value) }).label;
  }
  return c.r.q("ans", `/choices/${c.ci}/assumptions/${j}/label`);
}
function driversBlocks(c: Ctx): Block[] {
  if (!c.choice) return [p("Choose a policy to see what drives its result.")];
  const base = `/choices/${c.ci}`;
  const rows = c.choice.assumptions.map((a, j) => ({ a, j })).sort((x, y) => y.a.swing - x.a.swing).slice(0, 3);
  const out = sensitivityScope(c);
  if (rows.length) out.push(p("These assumptions move the statewide median most in the published test for a typical economy. The model tests each at its low and high settings while the others vary."),
    { b: "list", items: rows.map(({ j }) => [assumptionLabel(c, j), ": from ", c.r.n("ans", `${base}/assumptions/${j}/result_at_low`), " to ", c.r.n("ans", `${base}/assumptions/${j}/result_at_high`), " homes statewide."]) });
  else out.push(p("No sensitivity results are available for this policy."));
  const la = c.b.f5?.la?.results[c.v.policy]?.settings.official;
  if (la) {
    // D-392: the area's own Five Lenses (lane L's per-area bundle), official settings
    const lp = `/results/${c.v.policy}/settings/official`;
    const strip = la.strip.map((x) => `${LENS_NAMES[x.lens]} ${OUTCOME_WORDS[x.outcome] ?? x.outcome}${x.basis_label ? ` (${x.basis_label})` : ""}`).join("; ");
    out.push(p("Where the policy is held back (the Five Lenses, this area): ", strip, ". ", c.r.q("la", `${lp}/bottleneck/text`)));
  } else if (c.choice.lenses) out.push(p("Where the policy is held back (the Five Lenses, statewide): ", c.r.q("ans", `${base}/lenses/strip`), ". ", c.r.q("ans", `${base}/lenses/bottleneck`)));
  const f = forecast(c), s = forecast(c, { kind: "state", id: null });
  const a = c.fig(f?.addedFive ?? null), st = c.fig(s?.addedFive ?? null);
  if (c.v.geo.kind !== "state" && forecastReach(c.v.policy, c.v.geo, f) !== "uncertain" && a && st && a[1].src === st[1].src && a[1].rule !== "lerp" && (c.r.get(st[1].src, st[1].ptr) as number) > 0) {
    out.push(p("This area's share of the statewide added homes (medians): ", c.r.pctOf(a[1].src, a[1].ptr, st[1].ptr, 1), "."));
  }
  out.push(p("Local context in the area today table (rents, values, renters and the recent building rate against the state) shapes how many projects make financial sense here; the model reads it at the county level."));
  return out;
}

/** The statewide approval-clock study also describes laws in other states.
 * Preserve its complete source quotes in the district report and paper. Only
 * the Pennsylvania effects belong on the short hearing memo. */
function memoLimits(c: Ctx): Block[] {
  if (!c.choice?.limits.length) return [];
  const items: Seg[][] = [];
  let clock = false, overlays = false;
  c.choice.limits.forEach((text, j) => {
    if (c.v.policy === "sb1346") {
      if (text.startsWith("Bill overlay not applied to ")) { overlays = true; return; }
      if (text.startsWith("Not modeled: entitlement") && text.includes("for SB 1346, ADU types other than detached")) { clock = true; return; }
    }
    items.push([c.r.q("ans", `/choices/${c.ci}/limits/${j}`)]);
  });
  if (clock) items.unshift(["The approval deadline applies more widely than the model tests. Only detached ADUs receive the modeled timing effect. That may understate the effect. The calculation covers permit review, including units possible under current law. It leaves out zoning and subdivision delays. The assumed time savings and risk reduction are judgments."]);
  if (overlays) items.push(["The local exclusion does not change the separate estimates for transit areas, development costs or office conversions."]);
  if (clock || overlays) items.push(["The district report and research paper retain the full technical limits and comparisons with other states."]);
  return [h2("Limits that change how to read it"), { b: "list", items }];
}

function limitsBlocks(c: Ctx): Block[] {
  const items: Seg[][] = [];
  if (c.choice) c.choice.limits.forEach((_, j) => items.push([c.r.q("ans", `/choices/${c.ci}/limits/${j}`)]));
  c.b.ans.limits.forEach((l, j) => items.push([plainLimit(l) !== l ? plainLimit(l) : c.r.q("ans", `/limits/${j}`)]));
  if (c.district) items.push([c.v.policy === "tod"
    ? "District figures: each county's simulated transit homes are split over its district parts by the homes near major stops, the same basis as the funnel, so a district with no station area gets none; district ranges are a share of county ranges."
    : DISTRICT_SPLIT_LINE]);
  if (c.v.geo.kind !== "state") items.push([AREA_NOTE]);
  return [h2("Limits"), { b: "list", items }];
}

function runKeys(c: Ctx): string[] {
  const keys = new Set<string>(["current"]);
  if (c.choice) keys.add(c.choice.run);
  return [...keys].filter((k) => k in c.b.ws.runs);
}
function howMadeBlocks(c: Ctx, full: boolean): Block[] {
  const out: Block[] = [h2("How the numbers were made"),
    p("Every figure here is read by code from a published Glassbox run, never typed by hand, and each carries its file and position in the HTML so a checker can re-read it. Glassbox estimates homes likely to be permitted (Census building permits) over five years as ranges: each run simulates many possible futures, and the range runs from the tenth to the ninetieth percentile of them, so the result falls inside it ", RANGE_CHANCE, ". A policy's effect is the future with the policy minus the future without it, on the same simulated futures.")];
  const runs: Seg[][] = runKeys(c).map((k) => [...(k === "current" ? ["Current law"] : bills(c.policyText)), " run ", c.r.q("ws", `/runs/${k}/run_id`), " (run file checksum ", prefix(c.r, "ws", `/runs/${k}/sha256`), "); command: ", c.r.q("ws", `/runs/${k}/command`)]);
  if (c.resolved.kind === "exact") runs.push(["Your assumptions: stored full run ", c.r.q("lv", `/runs/${esc(c.resolved.run)}/run_id`), "; command: ", c.r.q("lv", `/runs/${esc(c.resolved.run)}/command`)]);
  if (c.resolved.kind === "approximate") for (const id of c.resolved.estimate.between) runs.push(["Your assumptions: straight line between stored full runs; one end is run ", c.r.q("lv", `/runs/${esc(id)}/run_id`), "; command: ", c.r.q("lv", `/runs/${esc(id)}/command`)]);
  out.push({ b: "list", items: [["Model code ", prefix(c.r, "ws", "/model_code_sha256"), " (the current frozen model with the approved shared-lot accounting)."], ...runs] });
  if (full && c.choice) {
    const k = c.choice.run in c.b.ans.runs ? c.choice.run : "current";
    const dv = c.b.ans.runs[k]!.data_versions;
    out.push({ b: "table", name: "data-versions", caption: ["Data versions behind the run (source, version, date fetched, table checksum)."], head: ["Source", "Version", "Fetched", "Table checksum"],
      rows: dv.map((d, j): Seg[][] => [[c.r.q("ans", `/runs/${k}/data_versions/${j}/source`)], [c.r.q("ans", `/runs/${k}/data_versions/${j}/version`)],
        [d.fetched_at ? prefix(c.r, "ans", `/runs/${k}/data_versions/${j}/fetched_at`, 10) : NA], [d.table_sha256 ? prefix(c.r, "ans", `/runs/${k}/data_versions/${j}/table_sha256`) : NA]]) });
    out.push(p("Assumption versions: ", ...c.b.ans.runs[k]!.assumptions_versions.flatMap((_, j): Seg[] => [j ? ", " : "", c.r.q("ans", `/runs/${k}/assumptions_versions/${j}`)]), "."));
  }
  out.push(p("Rerun: ", ...(runKeys(c).length ? [c.r.q("ws", `/runs/${c.choice?.run && c.choice.run in c.b.ws.runs ? c.choice.run : "current"}/command`)] : [NA]), ". Every number traces to its run in one click in the workspace (Show sources)."));
  return out;
}

function ledgerBlocks(c: Ctx): Block[] {
  const rows = ledger(c.v.policy, c.v.user);
  if (!rows.length) return [h3("Assumption ledger"), p("No assumption changed: official figures from the published runs.")];
  const val = (s: string): Seg => (!/\d/.test(s) ? s : (LITERALS.setting_text as Set<string>).has(s) ? lit("setting_text", s) : lit("setting", s));
  return [h3("Assumption ledger"), { b: "table", name: "assumption-ledger", caption: ["Every changed setting, from official to yours."], head: ["Setting", "Official", "Yours"], rows: rows.map((x) => [bills(x.label), [val(x.from)], [val(x.to)]]) }];
}

/** The outcome must travel with the graphic and the printed copy. */
function measurement(c: Ctx): string {
  if (c.choice?.mechanism === "adu" && /conversions/i.test(String(c.r.has("ans", "/outcome") ? c.r.get("ans", "/outcome") : ""))) {
    return "A permit authorizes construction. It does not establish completion. The Census series tracks new homes. The all-types ADU estimate also counts conversions and junior units outside that series.";
  }
  return "The unit is a home authorized by permit. A permit does not establish completion, occupancy or affordability.";
}

/** Keep labels in the document model itself, so HTML, print and the independent number check agree. */
export function resultNotes(c: Ctx): Block[] {
  // Each edition shows its own run above these lines. Keep the same evidence as the card in every format.
  const out = cardBlocks(c, false);
  // doc-local follows the chart and every downloaded table in status_and_limits.
  if (officialUncertain(c)) out.push({ b: "p", cls: "doc-local", segs: ["Uncertain reach. Ask counsel."] });
  if (c.district) out.push(districtWarning());
  return out;
}

/** Never label a changed assumption with the underlying official run. */
export function editionRun(c: Ctx): Seg[] {
  const r = c.resolved;
  if (r.kind === "none") return ["No stored run for this combination"];
  if (r.kind === "exact") return ["Stored run ", c.r.q("lv", "/runs/" + esc(r.run) + "/run_id")];
  if (r.kind === "approximate") return ["Between runs ", ...r.estimate.between.flatMap((id, i): Seg[] => [i ? " and " : "", c.r.q("lv", "/runs/" + esc(id) + "/run_id")])];
  const key = c.choice?.run ?? "current";
  const path = "/runs/" + esc(key) + "/run_id";
  return c.r.has("ans", path) ? ["Published run ", c.r.q("ans", path)] : ["Published run ", c.r.q("ws", path)];
}

/** Reconstruct only a known public result. A pasted draft or unrelated search params never enter a file. */
function publication(c: Ctx, kind: DocKind): NonNullable<Doc["edition"]> {
  const { geo, policy, economy, user } = c.v;
  // The release PDF check counts every printed digit against the HTML. A repeating header uses the reform
  // name and place type. The exact district and bill are anchored once in the document title.
  const place = geo.kind === "house" || geo.kind === "senate" ? (geo.kind === "house" ? "House district" : "Senate district") : segsText(c.name);
  const reform = c.choice?.label.replace(/^(?:HB|SB) \d+ \((.+)\)$/, "$1") ?? "Current law";
  const bill = TRACKED_NAMES[policy];
  const billDate = bill ? "/bill_status/" + esc(bill) + "/as_of" : "";
  const params = new URLSearchParams(leversQuery(policy, user));
  params.set("state", "PA");
  params.set("geo", geo.id ? geo.kind + ":" + geo.id : "state");
  params.set("policy", policy);
  params.set("economy", economy);
  const origin = "https://glassbox.org";
  const workspace = origin + "/workspace/?" + params.toString();
  params.set("doc", kind);
  return {
    area: c.name, policy: c.policy, economy: ECONOMY_LABEL[economy], period: c.period, run: editionRun(c),
    billAsOf: billDate && c.r.has("bills", billDate) ? [c.r.q("bills", billDate)] : [],
    runningHead: place + " · " + reform, workspace, url: origin + "/outputs/?" + params.toString(),
  };
}

function docOf(c: Ctx, kind: DocKind, blocks: Block[]): Doc {
  const label = DOC_KINDS.find((d) => d.id === kind)!.label;
  const title = [label + ": ", ...c.name, ", ", ...c.policy];
  const lead: Block[] = [
    ...resultNotes(c),
    { b: "p", cls: "doc-intro", segs: [measurement(c), " ", c.yours ? "Your assumptions are an untested combination." : "Official figures from the published runs.", " Glassbox does not recommend a vote."] },
  ];
  // A scenario-only number should never acquire the visual emphasis of a headline estimate.
  const body = c.choice && cardLabel(c.choice)?.kind === "demoted"
    ? blocks.map((b) => b.b === "p" && b.cls === "doc-answer" ? { ...b, cls: "doc-scenario" } : b)
    : blocks;
  return { kind, title, sources: c.paths, edition: publication(c, kind), banner: bannerSegs(c), blocks: [...lead, ...body] };
}

// ---------------------------------------------------------------- the other chamber's bill, and what a district has

const PAIR: Partial<Record<PolicyId, PolicyId>> = { hb2186: "sb1346", sb1346: "hb2186" };
const PAIR_ID = "hb2186_minus_sb1346";
/**
 * For HB 2186 and SB 1346, the two chambers' ADU bills: both bills' added homes for this area and the state side by
 * side (official runs, typical economy), and for a district the paired difference, HB 2186 minus SB 1346 on the same
 * simulated futures, from the district bundle. Medians of the two bills do not subtract to the difference's median.
 */
export function pairBlocks(c: Ctx): Block[] {
  const other = PAIR[c.v.policy];
  if (!other) return [];
  const order: PolicyId[] = ["hb2186", "sb1346"];
  const cell = (geo: Geo, pol: PolicyId): Seg[] => {
    const f = forecastFor(c.b.ws, geo, pol, "typical");
    if (forecastReach(pol, geo, f) === "uncertain") return [uncertainReachText(pol)];
    if (f?.reached === false) return ["none (the bill does not reach this area)"];
    return range(c.fig(f?.addedFive ?? null));
  };
  const geos: { geo: Geo; label: Seg[] }[] = [{ geo: c.v.geo, label: c.name }, ...(c.v.geo.kind === "state" ? [] : [{ geo: { kind: "state", id: null } as Geo, label: ["Pennsylvania"] as Seg[] }])];
  const out: Block[] = [h2("Compared with the other chamber's bill"),
    p("The House and Senate ADU bills are compared under a typical economy using official runs. The figures measure the additional homes permitted over five years relative to current law."),
    { b: "p", cls: "doc-counsel", segs: ["Question for counsel: Would both bills cover Philadelphia and Pittsburgh? The model uses different readings."] },
    ...reachNoteBlocks({ ...c, v: { ...c.v, policy: other } }),
    { b: "table", name: "bill-pair", caption: ["Added homes under each bill: median, then the range."], head: ["Area", ...order.map((x): Seg[] => bills(x === "hb2186" ? "HB 2186" : "SB 1346"))],
      rows: geos.map((g): Seg[][] => [g.label, ...order.map((x) => cell(g.geo, x))]) }];
  const ch = c.v.geo.kind;
  const dp = `/differences/${PAIR_ID}/${ch}/${c.v.geo.id}`;
  if ((ch === "house" || ch === "senate") && c.r.has("pair", `${dp}/p50`)) {
    out.push(p("Paired difference in this district, ", ...bills("HB 2186 minus SB 1346"), " on the same simulated futures: ", c.r.n("pair", `${dp}/p50`), " homes (range ", c.r.n("pair", `${dp}/p10`), " to ", c.r.n("pair", `${dp}/p90`), "). Each comparison uses the same conditions for both bills. Subtracting their separate medians can give a different answer."));
  } else {
    out.push(p("The paired difference between the two bills is stored by district only (in the district bundle); for this area the two bills' figures are shown side by side, and their medians do not subtract to the difference."));
  }
  return out;
}

/** District documents: what is and is not available at district level, said plainly in one place. */
export function districtScopeBlocks(c: Ctx): Block[] {
  if (!c.district) return [];
  return [h2("What a district document has, and what it does not"),
    p("Available for this district: the homes likely to be permitted over five years if nothing changes and with the policy, each with its range; the same by year; permits by building type over time; the area today from the Census American Community Survey; the district's share of the statewide added homes", PAIR[c.v.policy] ? "; and the paired difference between the House and Senate ADU bills" : "", "."),
    p("Counted for the state or the county, not for a district: the split of added homes by building type, what is known about the result (its data and track record) and the assumption sensitivity. Public budgets for a district are shared from the county by the district's share of added homes, draw by draw. ", DISTRICT_SPLIT_LINE)];
}

// ---------------------------------------------------------------- public budgets (D-357)

/** A stored amount in dollars: three significant figures (whole dollars for a zero), anchored to the fiscal bundle. */
function fiscalDistrictsOf(c: Ctx): unknown {
  const k = scenarioFor(c.b.fiscal, c.v.policy)?.key;
  return k ? c.b.fiscalDistricts?.[k] : undefined;
}
function money(c: Ctx, ptr: string, src: "fiscal" | "fiscald" = "fiscal"): N { return c.r.n(src, ptr, (c.r.get(src, ptr) as number) === 0 ? "int" : "sig3"); }
function moneyRange(c: Ctx, f: FCite): Seg[] { const s = f.src ?? "fiscal"; return [money(c, `${f.ptr}/p50`, s), " (", money(c, `${f.ptr}/p10`, s), " to ", money(c, `${f.ptr}/p90`, s), ")"]; }
function cellSegs(c: Ctx, x: Cell): Seg[] { return "fig" in x ? moneyRange(c, x.fig) : [x.text]; }
const RANGE_WORDS = (): Seg[] => [`${FISCAL_TEXT.range} (`, Pq("P10"), " to ", Pq("P90"), ")"];
const MONEY_CAPTION: Seg[] = ["Dollars a year once the homes are lived in: median, then the ", ...RANGE_WORDS(), "."];

function readingTable(c: Ctx, r: Reading, name: string, report = false): Block[] {
  const cap: Seg[] = [r.label, r.isDefault ? " (default)" : "", `: ${r.plain}. `, ...MONEY_CAPTION];
  if (r.note !== null) return [p(r.label, ": ", c.r.q("fiscal", `/scenarios/${esc(fiscalKey(c)!)}/state/by_attribution/net_new`), ".")];
  const head = report ? ["Government", "Revenue per year ($)", "Service costs per year ($)", "Net per year ($)"] : ["Level", "Revenue", "Costs", "Net for this level"];
  const caption: Seg[] = report
    ? [r.label, r.isDefault ? " (default)" : "", ". Median followed by the ", ...RANGE_WORDS(), " in parentheses."]
    : cap;
  return [{ b: "table", name, caption, head,
    rows: r.rows.map((x): Seg[][] => [[x.label], cellSegs(c, x.revenue), cellSegs(c, x.costs), cellSegs(c, x.net)]) }];
}
/** Only statewide totals have a published breakdown. Keep each source on its own
 * time basis and show any missing amount as supplied by the fiscal view. */
function receiptLines(c: Ctx, v: FiscalView, kind: "revenue" | "one_time"): Block[] {
  if (v.area !== "state") return [];
  const lines = v.lines.filter(line => line.kind === kind);
  if (!lines.length) return [];
  const annual = kind === "revenue";
  const period = annual ? "per year after occupancy" : "over five years of construction";
  return [{
    b: "table", name: annual ? "public-budgets-annual-sources" : "public-budgets-construction-sources",
    caption: [`Statewide receipts by source, ${period}. The default reading shows each median and `, ...RANGE_WORDS(), ". Medians may not add up to the total."],
    head: ["Government", annual ? "Annual source" : "One-time source", "Median ($)", "Range ($)"],
    rows: lines.map(({ level, label, cell }): Seg[][] => {
      const who = LEVELS.find(l => l.id === level)!.label;
      if ("text" in cell) return [[who], [label], [cell.text], [cell.text]];
      const { ptr } = cell.fig;
      return [[who], [label], [money(c, `${ptr}/p50`)], [money(c, `${ptr}/p10`), " to ", money(c, `${ptr}/p90`)]];
    }),
  }];
}
function fiscalKey(c: Ctx): string | null {
  const v = fiscalView(c.b.fiscal, c.v.policy, c.v.geo, "Pennsylvania", undefined, fiscalDistrictsOf(c));
  return v.ok ? v.scenario : null;
}
function closureSegs(c: Ctx): Seg[] {
  const rows = closureRows(c.b.fiscal);
  const tol = c.r.has("fiscal", "/closure/tolerance_all_revenue_form") ? [", each checked against ", c.r.n("fiscal", "/closure/tolerance_all_revenue_form", "pct", 0)] : [];
  return ["Statewide, weighted by residents, revenue minus costs for the average existing home is ",
    ...rows.flatMap((x, i): Seg[] => [i === 0 ? "" : i === rows.length - 1 ? " and " : ", ", c.r.n("fiscal", x.allPtr, "pct", 1), ` of all revenue for ${x.label.split(" (")[0]!.toLowerCase()}`]), ...tol, "."];
}

/**
 * The "Public budgets" section: the same rules as the workspace panel (lib/fiscal.ts). Mode memo: a short table and
 * one caveat line. Mode report: both readings, one-time amounts, what is counted, the biases and the consistency
 * check. Mode paper: the report's section plus the statewide lines, the labelled sensitivities, every formula and
 * every assumption with its label and source, and the stored cautions.
 */
export function fiscalBlocks(c: Ctx, mode: "memo" | "report" | "paper"): Block[] {
  const v = fiscalView(c.b.fiscal, c.v.policy, c.v.geo, "Pennsylvania", undefined, fiscalDistrictsOf(c));
  const out: Block[] = [h2("Public budgets")];
  const flags: Block[] = [...(c.yours ? [p(FISCAL_TEXT.yours)] : []), ...(c.v.economy !== "typical" ? [p(FISCAL_TEXT.economy)] : [])];
  if (!v.ok) return [...out, p(mode === "memo" ? FISCAL_TEXT.memoLine : FISCAL_TEXT.headline), p("Public budgets: ", v.why, ".")];
  if (officialUncertain(c)) flags.push(p("The local budget figures assume the bill excludes this area. If counsel finds it is covered, these figures do not apply."));
  const sp = `/scenarios/${esc(v.scenario)}`;
  const middle: Block[] = isMiddle(c.b.fiscal, v.scenario) ? [{ b: "p", cls: "caveat-line", segs: [FISCAL_TEXT.middle] }] : [];
  if (mode === "memo") {
    // Both readings, each with its own net, one table each (a single seven-column table does not fit a printed page).
    return [...out, p(FISCAL_TEXT.memoLine), ...flags, ...middle, ...v.readings.flatMap((r) => readingTable(c, r, `public-budgets-${r.id.replace("_", "-")}`)),
      p(signSentence(signRows(v))), p("There is no state net and no net across levels.")];
  }
  const report = mode === "report";
  if (report) {
    const homes = v.scenario === "current_law" ? "new homes under current law" : "additional homes";
    out.push(...flags, ...middle,
      p("Glassbox estimates the receipts governments could collect if the ", homes, " in the ", ...c.period, " forecast for ", ...c.name, " are built. This analysis is separate from an official fiscal note and does not estimate appropriations."),
      h3("Annual revenue and service costs after occupancy"),
      p("State revenue covers realty transfer tax on resales. Local revenue includes property taxes and other receipts. State costs are outside the estimate, so there is no state net. The amounts are never added across levels."));
  } else out.push(p(FISCAL_TEXT.headline), ...flags);
  const readings = v.readings.flatMap(r => readingTable(c, r, `public-budgets-${r.id.replace("_", "-")}`, report));
  if (report) out.push(...readings,
    p("A positive net means annual revenue exceeds the costs counted for that government. The estimates exclude the capital cost of new schools, roads and utility capacity."),
    ...receiptLines(c, v, "revenue"));

  const hs = v.homes?.src ?? "fiscal";
  if (v.homes) {
    const area: Seg[] = v.area === "county" ? [c.r.q("fiscal", `${v.base}/name`)] : v.area === "district" ? c.name : ["Pennsylvania"];
    const sample: Seg[] = [];
    if (v.area !== "district") sample.push("The budget model samples the published range, so counts may differ slightly from the headline.");
    else if (c.r.has(hs, "/parts_source/draws_used")) sample.push("The budget model uses a sample of ", c.r.n(hs, "/parts_source/draws_used", "int"), " district simulations. Its median and range can differ from the full housing forecast.");
    out.push(p("These amounts rest on ", c.r.n(hs, `${v.homes.ptr}/p50`), " homes (range ", c.r.n(hs, `${v.homes.ptr}/p10`), " to ", c.r.n(hs, `${v.homes.ptr}/p90`), ") in ", ...area, " over five years (", c.r.q("fiscal", `${sp}/label`), "). ", ...sample));
  }
  if (!report) out.push(...middle, p(FISCAL_TEXT.levels, " ", FISCAL_TEXT.state));
  out.push(p(FISCAL_TEXT.rangeNote), p(FISCAL_TEXT.readings),
    p("The model subtracts costs from revenue in each simulation, then takes the median net. Subtracting the displayed medians can give a different answer."));
  if (!report) out.push(...readings);
  if (v.countyRangesNote) out.push(p(v.countyRangesNote));
  for (const t of v.districtNotes ?? []) out.push(p(t)); // D-402
  out.push(...signBlocks(c, v));
  if (report) {
    out.push(h3("One-time taxes and fees during construction"));
    if (v.scenario === "fee_benchmark" || v.scenario === "fee_companion_documented_fees") {
      out.push(p("Municipal receipts also reflect fees given up on homes that would have been permitted under current law."));
    }
  }
  out.push({ b: "table", name: "public-budgets-one-time", caption: ["One-time revenue while the homes are built, dollars over the five years: median, then the ", ...RANGE_WORDS(), ". Kept apart from the yearly amounts and not added to them."],
    head: report ? ["Government", "One-time revenue over five years ($)"] : ["Level", "One-time revenue"], rows: v.oneTime.map((o): Seg[][] => [[o.label], cellSegs(c, o.cell)]) });
  if (report) out.push(...receiptLines(c, v, "one_time"));
  out.push(h3("What is counted and what is not"), p(FISCAL_TEXT.counted), p(FISCAL_TEXT.notCounted),
    { b: "list", items: c.b.fiscal.not_available.map((_, j): Seg[] => [c.r.q("fiscal", `/not_available/${j}`)]) });
  out.push(h3("Which way the remaining biases lean"),
    p("Leaning toward a higher local net (in the policy's favour):"), { b: "list", items: FISCAL_TEXT.biasesHigh.map((x): Seg[] => [x]) },
    p("Leaning toward a lower local net:"), { b: "list", items: FISCAL_TEXT.biasesLow.map((x): Seg[] => [x]) },
    p("Either way, or larger in size:"), { b: "list", items: [...FISCAL_TEXT.biasesOther, ...(middle.length ? [FISCAL_TEXT.middle] : [])].map((x): Seg[] => [x]) },
    p(FISCAL_TEXT.biasesOverall));
  out.push(h3("Valuation"), p(FISCAL_TEXT.valuation));
  const mv = marketValueSchool(c.b.fiscal, v);
  if (mv) out.push(p("Statewide, under the market-value reading, school districts' revenue a year has a median of ", money(c, `${mv.revenue.ptr}/p50`), " and their costs a median of ", money(c, `${mv.costs.ptr}/p50`),
    "; the default reading's school net has a median of ", money(c, `${mv.net.ptr}/p50`), ". ", mv.changes ? "So the school net's sign changes with the valuation basis." : "The school net's median is on the same side of zero under both valuations.",
    " The market-value reading stores revenue and costs, not a net, so its medians are compared here, not subtracted."));
  out.push(h3("Consistency check, not validation"), p(FISCAL_TEXT.check), p(...closureSegs(c)));
  if (mode === "paper") {
    if (v.lines.length) out.push({ b: "table", name: "public-budgets-lines", caption: ["Each revenue and cost line, statewide, default reading: median, then the ", ...RANGE_WORDS(), " (dollars)."], head: ["Level", "Line", "Kind", "Dollars"],
      rows: v.lines.map((l): Seg[][] => [[LEVELS.find((x) => x.id === l.level)!.label], [l.label], [l.kind === "one_time" ? "one time, five years" : l.kind === "revenue" ? "revenue a year" : "costs a year"], cellSegs(c, l.cell)]) });
    out.push(h3("Sensitivities"), p("Each reading changes one stated choice; statewide revenue and costs a year by level, median, then the ", ...RANGE_WORDS(), " (dollars)."));
    out.push({ b: "table", name: "public-budgets-sensitivities", caption: ["Labelled sensitivities of the public budgets, statewide."], head: ["Reading", "What changes", "Level", "Revenue", "Costs"],
      rows: v.sensitivities.flatMap((s) => s.rows.map((x): Seg[][] => [[SENSITIVITIES.find((y) => y.id === s.id)!.name], [c.r.q("fiscal", `${s.ptr}/label`)], [x.label], cellSegs(c, x.revenue), cellSegs(c, x.costs)])) });
    out.push(h3("Formulas"), { b: "list", items: Object.keys(c.b.fiscal.formulas).map((k): Seg[] => [k.replace(/_/g, " "), ": ", c.r.q("fiscal", `/formulas/${esc(k)}`)]) });
    out.push(h3("Assumptions and inputs"), { b: "table", name: "public-budgets-parameters", caption: ["Every parameter of the fiscal calculation, labelled measured, estimated or assumed, with its source."], head: ["Input", "Value", "Label", "Source or reason"],
      rows: c.b.fiscal.parameters.map((x, j): Seg[][] => [[c.r.q("fiscal", `/parameters/${j}/id`)], paramSegs(c, j), [c.r.q("fiscal", `/parameters/${j}/label`)],
        ([["source", x.source], ["citation", x.citation], ["why", x.why], ["note", x.note]] as const).filter(([, y]) => y).flatMap(([k], i): Seg[] => [i ? "; " : "", c.r.q("fiscal", `/parameters/${j}/${k}`)])]) });
    out.push(h3("Cautions as stored"), { b: "list", items: c.b.fiscal.cautions.map((_, j): Seg[] => [c.r.q("fiscal", `/cautions/${j}`)]) },
      p("Consistency check method: ", c.r.q("fiscal", "/closure/method")), p("Rebuild: ", c.r.q("fiscal", "/built_by"), "; source file checksum ", prefix(c.r, "fiscal", "/_bundle/source/sha256"), "."));
  }
  return out;
}
/** The sign of each local net across the assumed share new to the county: the two stored readings side by side. */
function signBlocks(c: Ctx, v: FiscalView): Block[] {
  const rows = signRows(v);
  const j = c.b.fiscal.parameters.findIndex((x) => x.id === "new_resident_share_local");
  const out: Block[] = [h3("The sign of each local net across the assumed share"), p(FISCAL_TEXT.signLead, ...(j >= 0 ? [" Assumed share: ", ...paramSegs(c, j), "."] : []))];
  if (rows.length) out.push({ b: "table", name: "public-budgets-sign", caption: ["Net a year for each local level in the two stored readings: median, then the ", ...RANGE_WORDS(), ", and where the range sits against zero."],
    head: ["Level", "Default (share over its assumed range)", "Every occupant counted (share one)", "Sign"],
    rows: rows.map((r): Seg[][] => [[r.label], [...cellSegs(c, r.def), r.defSign ? `, ${r.defSign}` : ""], [...cellSegs(c, r.gross), r.grossSign ? `, ${r.grossSign}` : ""], [r.flips ? "changes with the share" : r.defSign === r.grossSign ? "same in both" : "not settled by the share"]]) });
  out.push(p(signSentence(rows)));
  return out;
}
/** A parameter's value as anchored figures: a number, an estimate with its standard error, a distribution or a range. */
function paramSegs(c: Ctx, j: number): Seg[] {
  const x = c.b.fiscal.parameters[j]!;
  const P = `/parameters/${j}`;
  const ex = (ptr: string): N => c.r.n("fiscal", ptr, "exact");
  const d = x.distribution as Record<string, unknown> | undefined;
  if (d?.type === "triangular") return [ex(`${P}/distribution/min`), " to ", ex(`${P}/distribution/max`), ", most likely ", ex(`${P}/distribution/mode`), " (triangular)"];
  if (d?.type === "uniform") return [ex(`${P}/distribution/min`), " to ", ex(`${P}/distribution/max`), " (uniform)"];
  if (d?.type === "two_piece_uniform") return [ex(`${P}/distribution/min`), " to ", ex(`${P}/distribution/max`), ", median ", ex(`${P}/distribution/median`), " (two-piece uniform)"];
  if (typeof x.value === "number") return [ex(`${P}/value`), ...(x.units ? [" ", c.r.q("fiscal", `${P}/units`)] : [])];
  if (typeof x.est === "number") return [ex(`${P}/est`), ...(typeof x.se === "number" ? [" (standard error ", ex(`${P}/se`), ")"] : [])];
  if (x.range && typeof x.range === "object" && "low" in (x.range as object)) return [ex(`${P}/range/low`), " to ", ex(`${P}/range/high`)];
  if (typeof x.range === "string") return [c.r.q("fiscal", `${P}/range`)];
  if (x.value && typeof x.value === "object") return Object.keys(x.value as object).flatMap((k, i): Seg[] => [i ? ", " : "", k.replace(/_/g, " "), " ", ex(`${P}/value/${esc(k)}`)]);
  return ["see source"];
}

// ---------------------------------------------------------------- what the card carries (f7/audit item 4)

function districtWarning(): Block {
  return { b: "p", cls: "doc-local", segs: [`${DISTRICT_CAVEAT}: each county's added homes are shared out to its districts by where homes were built before, so the district range is likely too narrow.`] };
}

/** The held-out track-record sentence the card shows beside an ADU "likely high" label (evidence.ts heldOutLine), anchored. */
function heldOutSegs(c: Ctx): Seg[] | null {
  if (!c.choice || c.choice.not_available || cardLabel(c.choice)?.kind !== "likely_high" || !c.b.ev) return null;
  const gi = c.b.ev.calibration.groups.findIndex((g) => g.label === HELD_OUT_GROUP);
  if (gi < 0) return null;
  const g = c.b.ev.calibration.groups[gi]!;
  const at = (k: string) => c.r.n("ev", `/calibration/groups/${gi}/${k}`, "exact");
  return heldOutParts(c.b.ev, g, at);
}
/**
 * The lines the card on screen carries, at the top of every shareable document: the bill's status where it has one,
 * the plain label before any number (the ADU "likely high" label with the held-back ratio read from evidence.json; its
 * registered band is named, its figures are on the test record), the card's track-record sentence, the published run
 * ID, and for a district the district caveat. Each document edition adds the exact run ID in its byline and the district caveat where applicable.
 */
export function cardBlocks(c: Ctx, full = true): Block[] {
  const out: Block[] = billStatusBlocks(c).map((b) => b.b === "p" ? { ...b, cls: "doc-status" } : b);
  const ch = c.choice;
  const label = ch ? cardLabel(ch) : null;
  if (ch && label) {
    if (label.kind === "demoted") out.push({ b: "p", cls: "result-label", segs: ["Read first: ", label.text] });
    else {
      const ratio: Seg[] = c.b.ev?.calibration.locked_adu.actual_over_estimate != null ? ["at about ", c.r.n("ev", "/calibration/locked_adu/actual_over_estimate", "dp2"), " times the estimate"] : ["below the estimate"];
      out.push({ b: "p", cls: "result-label", segs: ["Likely high: in the held-back ADU test, actual permits came in ", ...ratio, `, inside the registered band. ${REFORM_TEST_LINE} This check was scored once on an earlier model version; the current figures were not rescored.`] });
    }
  }
  const ho = heldOutSegs(c);
  if (ho) out.push({ b: "p", cls: "result-label", segs: ho });
  if (!full) return out;
  const k = ch && ch.run in c.b.ans.runs ? ch.run : "current";
  if (c.b.ans.runs[k]) out.push(p("Published run ", c.r.q("ans", `/runs/${k}/run_id`), c.yours ? " (the official run; your assumptions are marked below)." : "."));
  if (c.district) out.push(districtWarning());
  return out;
}

// ---------------------------------------------------------------- 1. district report

export function districtReport(c: Ctx): Doc {
  const report = docOf(c, "report", [
    { b: "p" as const, cls: "doc-answer", segs: answerSegs(c) }, ...caveatShort(c), ...reachNoteBlocks(c), ...knownBlock(c),
    h2(...c.name, " today"), todayTable(c, "area-today"),
    h2("Permits over time, by type, against the state"), chartBlock(c, "chart-permits", "permits-by-year"), ...historyBlocks(c, "permits-by-year"),
    h2("If nothing changes"), p("The current-law path: ", ...range(c.fig(forecast(c)?.currentFive ?? null)), " over five years (", ...c.period, ")."), byYearTable(c, "path-by-year"),
    h2("With ", ...c.policy), ...(c.choice ? [{ b: "p" as const, cls: "doc-answer", segs: answerSegs(c) }, fiveYearTable(c, "five-year"), ...funnelBlocks(c)] : [p("No bill selected: choose one in the workspace.")]),
    ...pairBlocks(c),
    h2("Main drivers"), ...driversBlocks(c),
    ...fiscalBlocks(c, "report"),
    ...districtScopeBlocks(c),
    ...limitsBlocks(c), ...caveatsFull(c),
  ]);
  report.appendixStart = report.blocks.length;
  report.blocks.push(...howMadeBlocks(c, false), ...ledgerBlocks(c));
  return report;
}

// ---------------------------------------------------------------- 2. briefing memo

function policyDesc(c: Ctx): Block[] {
  return c.choice ? [p("What it does: ", c.r.q("ans", `/choices/${c.ci}/description`))] : [];
}

function aduMemo(c: Ctx): boolean {
  return !c.yours && c.v.economy === "typical" && (c.v.policy === "hb2186" || c.v.policy === "sb1346");
}

/** The city test holds the approval deadline off. It cannot measure the gap between bills. */
function staffQuestions(c: Ctx): Block[] {
  const basics: Seg[][] = [
    ["Is this the number of homes the law allows? No. It estimates how many homes would get permits."],
    ["Does it count homes that would have been built anyway? ", c.choice
      ? "The total does. Added homes exclude those expected under current law in each simulation."
      : "Yes. This estimate assumes current law stays in place."],
  ];
  const exhibit = c.b.economic;
  if (exhibit && aduMemo(c)) {
    const cityIndex = c.v.geo.kind === "county"
      ? exhibit.reach.cities.findIndex(row => row.geoid === c.v.geo.id) : -1;
    const city = exhibit.reach.cities[cityIndex];
    const local = (i: number) => c.r.n("economic", `/reach/cities/${cityIndex}/paired/${i}`, "int");
    const localQuestion: Seg[][] = city ? [[
      `What would covering ${city.city} change here? With the approval deadline off, we compare the same simulated futures with and without both cities. The median increase in ${city.county} is `,
      local(1), " ADU permits over five years (", local(0), " to ", local(2), " ", RANGE_CHANCE, "). ",
      `The House estimate already includes ${city.city}. The Senate estimate excludes it. Ask counsel whether home rule changes that reading.`,
    ]] : [];
    const statewide = city ? "What changes statewide? Covering both cities in those same simulations adds a median of "
      : "What if both cities are covered? With the approval deadline off, including Philadelphia and Pittsburgh adds a median of ";
    const count = (i: number) => c.r.n("economic", `/reach/all_types/paired/${i}`, "int");
    const family = exhibit.by_family.findIndex(row => row.label === "ADU");
    const tally = reformTally(exhibit.cases.filter(row => row.family === "ADU"));
    const record = (key: string) => c.r.n("economic", `/by_family/${family}/${key}`, "int");
    return [h2("Questions staff may hear"), { b: "list", items: [
      ...basics,
      ...localQuestion,
      [statewide, count(1),
        " ADU permits statewide over five years (", count(0), " to ", count(2), " ", RANGE_CHANCE,
        city ? "). The model excludes both cities when the Senate deadline applies. Its effect there is unknown."
          : "). Subtracting the bills’ medians cannot isolate this effect. The effect with the deadline in both cities is unknown."],
      ["How reliable is the estimate? An earlier model scored lower than assuming no effect in ", record("wins"), " of ", record("n"),
        ` earlier ADU cases. Counting gaps below one percent as ties gives ${countWord(tally.wins)} ${tally.wins === 1 ? "win" : "wins"}, ${countWord(tally.losses)} ${tally.losses === 1 ? "loss" : "losses"} and ${countWord(tally.ties)} ${tally.ties === 1 ? "tie" : "ties"}.`],
      ["Who benefits? Permits cannot show who can afford a home."],
    ] }];
  }
  return [h2("Questions staff may hear"), { b: "list", items: [
    ...basics,
    ["How certain is it? Read the range alongside the test record and limits."],
    ["Who benefits? The model does not measure rents, prices or affordability."],
  ] }];
}

/**
 * The briefing memo is "One to two pages for staff" (DOC_KINDS; R16 limits its printed PDF to two pages, D-371). It
 * keeps the answer with its 80% range, the short caveat (which way the figure likely leans), the reach note, the
 * confidence line, the current-law baseline, the key figures, what the policy does, the policy's own limits (each says
 * whether it understates or overstates), the questions staff may hear, for missing middle the caveats in full (they size
 * the likely upward lean) and the runs it comes from; everything else is in the district report for
 * the same place and policy, which the pointer line names (each moved part is checked there by tests/app/outputs.test.ts).
 */
export function briefingMemo(c: Ctx): Doc {
  const f = forecast(c);
  const moved: string[] = [];
  if (PAIR[c.v.policy]) moved.push("the other chamber's bill side by side");
  if (c.choice) moved.push("the steps from unlocked to likely permitted");
  if (c.district) moved.push("what a district document has and does not have");
  moved.push(c.district ? "public budgets (county documents)" : "public budgets");
  // Missing middle keeps its caveats in full on the memo: they size the likely upward lean (D-371 review ruling).
  const mm = c.choice?.mechanism === "missing_middle";
  if (caveatsFull(c).length && !mm) moved.push("the caveats in full");
  if (mm && (c.choice?.sensitivity_note || c.choice?.alternative_estimate)) moved.push("the other readings of the missing-middle rate");
  moved.push(c.choice?.limits.length ? "the other limits" : "the limits", "main drivers", "how the numbers were made");
  const runs = howMadeBlocks(c, false).filter((b) => b.b === "list");
  const memo = docOf(c, "memo", [
    h2("Bottom line"), { b: "p" as const, cls: "doc-answer", segs: answerSegs(c) },
    ...(aduMemo(c) ? [p("The statewide estimate is likely high. The model counts all ADU types on lots with a detached single-family house only. It applies no house-size cap.")] : []),
    ...caveatShort(c, mm ? " More: see Caveats in full." : " More: the caveats in full are in the district report."), ...reachNoteBlocks(c), ...knownBlock(c),
    ...(c.choice ? [p("If nothing changes (current law): ", ...range(c.fig(f?.currentFive ?? null)), " over five years (", ...c.period, ").")] : []),
    h2("Key figures"), fiveYearTable(c, "key-figures"),
    ...(c.choice ? [h2("The policy"), ...policyDesc(c), ...senateAduLine(c)] : []),
    ...memoLimits(c),
  ]);
  // Let a second page start with staff questions instead of a stranded citation.
  // Keep the report links and the run identifiers with the questions in print.
  if (aduMemo(c) && c.b.economic) memo.sources = { ...memo.sources, economic: `${B}/economic_evidence.json` };
  memo.appendixStart = memo.blocks.length;
  memo.blocks.push(
    ...staffQuestions(c),
    ...(mm ? caveatsFull(c, true) : []),
    p("More in the district report for the same place and policy (", "District report: ", ...c.name, ", ", ...c.policy, "): ", `${moved.slice(0, -1).join(", ")} and ${moved.at(-1)}.`, " The research paper adds the method and the tests."),
    h2("Sources"), p("Homes are Census building permits (units authorized) in the historical series."), ...runs,
  );
  return memo;
}

/** D-428: the bill's printer's number and last recorded action, from the law package's snapshot (bills.json bill_status). */
function billStatusBlocks(c: Ctx): Block[] {
  const name = TRACKED_NAMES[c.v.policy];
  const st = name ? c.b.bills.bill_status?.[name] : undefined;
  if (!name || !st) return [];
  const bp = `/bill_status/${esc(name)}`;
  // Paul's ruling of 2026-12-10: a bill that died says so first, in the record's exact words (bill_status.<bill>.outcome)
  if (st.outcome) return [p("Status: ", c.r.q("bills", `${bp}/outcome`), ".")];
  return [p("Printer's number ", c.r.q("bills", `${bp}/version`), "; last action: ", c.r.q("bills", `${bp}/last_action`), ".")];
}
/** D-428: an ADU bill's memo names the Senate ADU bill and its official statewide figure (the side-by-side is in the report). */
function senateAduLine(c: Ctx): Block[] {
  if (c.v.policy !== "hb2186") return [];
  const f = forecastFor(c.b.ws, { kind: "state", id: null }, "sb1346", "typical");
  const q = c.fig(f?.addedFive ?? null);
  return [p("The Senate ADU bill, ", ...bills("SB 1346"), ", in its official run: ", ...(q ? [q[1], " homes statewide (range ", q[0], " to ", q[2], ")"] : [NA]),
    ", over the same five years, relative to current law. It is read as not reaching Philadelphia and Pittsburgh; the district report sets the two bills side by side.")];
}
const TRACKED_NAMES: Partial<Record<PolicyId, string>> = { hb2185: "HB 2185", hb2186: "HB 2186", sb1346: "SB 1346", hb2155: "HB 2155" };

// ---------------------------------------------------------------- 3. plain-language summary

export function plainSummary(c: Ctx): Doc {
  const f = forecast(c);
  const cur = c.fig(f?.currentFive ?? null);
  return docOf(c, "summary", [
    h2("In one sentence"), { b: "p" as const, cls: "doc-answer", segs: answerSegs(c) }, ...caveatShort(c), ...reachNoteBlocks(c),
    h2("What this means"), p("If nothing changes, about ", ...(cur ? [cur[1], " homes are likely to be permitted in ", ...c.name, " over the next five years, ", ...between(cur[0], cur[2]), "."] : [`the path for this area is ${NA}.`])),
    ...(c.choice ? [p(...bills(c.policyText), " changes what may be built. Not every lot it opens will get a new home: builders and owners decide based on costs, rents, financing and demand, so the likely number is far smaller than what the law allows.")] : []),
    ...pairBlocks(c),
    h2("The chart"), chartBlock(c, "chart-permits", "path-by-year"), byYearTable(c, "path-by-year"),
    p("Shareable chart images (SVG and PNG) of this chart are on the outputs page, with the same figures."),
    h2("What this does not say"), { b: "list", items: [["Who can afford the new homes: the figures count homes, not prices or rents."], ["When homes are finished: these are permits, not completions."], ["How anyone should vote: this is information, not a recommendation."]] },
    ...caveatsFull(c, true), ...howMadeBlocks(c, false).slice(0, 2),
  ]);
}

// ---------------------------------------------------------------- 4. research paper

export function researchPaper(c: Ctx): Doc {
  const ch = c.choice;
  const base = `/choices/${c.ci}`;
  const blocks: Block[] = [];
  blocks.push(h2("Abstract"), p("We estimate the homes likely to be permitted under ", ...c.policy, " in ", ...c.name, " over five years, relative to current law, with a seeded simulation over every uncertain input. ", ...answerSegs(c), " The estimate is tested against reforms that already happened, including two blind tests that both ran high, and its limits are stated beside it."));
  blocks.push(h2("Introduction"), p("The question is how many additional homes a state housing law is likely to produce, where, and how sure that estimate is. Legal capacity is not construction: only a small share of lots a reform opens is built on within five years, and estimates that skip that step overstate effects. This paper reports the full range and the reasons for it."), ...caveatShort(c));
  blocks.push(h2("Data"), p("Outcome: homes authorized by permit, assigned to districts using past permitting and summed to the state. ", measurement(c), " Inputs: construction costs, rents and values, rates, jobs and household formation, and eligible lots, each recorded with its source, version and checksum (the table in the reproducibility appendix)."), todayTable(c, "area-today"), ...historyBlocks(c, "permits-by-year"));
  if (ch) {
    blocks.push(h2("Method"), p("The added homes are computed as:"), { b: "pre", segs: [c.r.q("ans", `${base}/math/equation`)] },
      { b: "table", name: "calculation-chain", caption: ["The calculation chain of the statewide run: each step, its value and its source."], head: ["Step", "Value", "Source"],
        rows: ch.math.steps.map((s, j): Seg[][] => [[c.r.q("ans", `${base}/math/steps/${j}/label`)], [c.r.q("ans", `${base}/math/steps/${j}/value`)], [s.source ? c.r.q("ans", `${base}/math/steps/${j}/source`) : NA]]) });
  }
  blocks.push(h2("Results"), fiveYearTable(c, "five-year"), chartBlock(c, "chart-permits", "path-by-year"), byYearTable(c, "path-by-year"), ...funnelBlocks(c));
  if (ch && c.v.geo.kind === "state" && ch.top_counties.length) {
    blocks.push({ b: "table", name: "top-counties", caption: ["Counties with the most added homes (statewide run, five years)."], head: ["County", [Pq("P10")], [Pq("P50")], [Pq("P90")]],
      rows: ch.top_counties.map((t, j): Seg[][] => [[c.r.q("ans", `${base}/top_counties/${j}/name`)], [c.r.n("ans", `${base}/top_counties/${j}/five_year/p10`)], [c.r.n("ans", `${base}/top_counties/${j}/five_year/p50`)], [c.r.n("ans", `${base}/top_counties/${j}/five_year/p90`)]]) });
  }
  blocks.push(h2("Robustness and sensitivity"));
  if (ch) {
    blocks.push(...sensitivityScope(c));
    blocks.push({ b: "table", name: "sensitivity", caption: ["Sensitivity (statewide): the median with one assumption pinned at its low and high values, the others varying."], head: ["Assumption", "Evidence", "Low value", "High value", "Median at low", "Median at high", "Swing"],
      rows: ch.assumptions.map((a, j): Seg[][] => [[assumptionLabel(c, j)], [a.evidence], [c.r.n("ans", `${base}/assumptions/${j}/low_value`, "sig3")], [c.r.n("ans", `${base}/assumptions/${j}/high_value`, "sig3")],
        [c.r.n("ans", `${base}/assumptions/${j}/result_at_low`)], [c.r.n("ans", `${base}/assumptions/${j}/result_at_high`)], [c.r.n("ans", `${base}/assumptions/${j}/swing`)]]) });
    if (ch.decisive) blocks.push(p("Decisive assumption: ", c.r.q("ans", `${base}/decisive/assumption`), ". Why: ", c.r.q("ans", `${base}/decisive/why_decisive`), ". Medians with it pinned: ",
      ...Object.keys(ch.decisive.pins).flatMap((k, i): Seg[] => [i ? "; " : "", "at ", c.r.key("ans", `${base}/decisive/pins/${esc(k)}`), ", ", c.r.n("ans", `${base}/decisive/pins/${esc(k)}`), " homes"]), "."));
    const econRows = (["typical", "expansion", "downturn"] as Economy[]).filter((e) => ch.conditions[e]).map((e): Seg[][] => [[ECONOMY_LABEL[e]], [c.r.n("ans", `${base}/conditions/${e}/five_year/p10`)], [c.r.n("ans", `${base}/conditions/${e}/five_year/p50`)], [c.r.n("ans", `${base}/conditions/${e}/five_year/p90`)], [c.r.n("ans", `${base}/conditions/${e}/baseline_five_year/p50`)]]);
    blocks.push({ b: "table", name: "economies", caption: ["Statewide added homes under each economy (official runs). Glassbox compares policies under a chosen economy; it does not forecast the cycle."], head: ["Economy", ["Added, ", Pq("P10")], [Pq("P50")], [Pq("P90")], ["Current-law path, ", Pq("P50")]], rows: econRows });
    if (ch.sensitivity_note) blocks.push(p("Missing-middle sensitivity: ", c.r.q("ans", `${base}/sensitivity_note`)));
  }
  blocks.push(...ledgerBlocks(c));
  blocks.push(...fiscalBlocks(c, "paper"));
  const mech = ch ? MECHANISM[ch.scenario] ?? null : null;
  const accRows = accuracyFor(c.b.acc, mech);
  const accIdx = (kind: string, id: string) => c.b.acc.items.findIndex((i) => i.kind === kind && i.id === id);
  const accRow = (kind: string, id: string): Seg[][] => {
    const i = accIdx(kind, id);
    const v = c.b.acc.items[i]!.value as { forecast_80pct?: unknown; actual?: unknown; inside_80pct?: boolean; verdict?: string };
    const n = (k: string) => (c.r.has("acc", `/items/${i}/value/forecast_80pct/${k}`) ? [c.r.n("acc", `/items/${i}/value/forecast_80pct/${k}`)] : [NA]);
    return [[caseWords(id)], [kind === "blind" ? "blind test" : kind === "episode" ? "held-out reform" : "past reform, tuning"], n("p10"), n("p50"), n("p90"),
      c.r.has("acc", `/items/${i}/value/actual`) ? [c.r.n("acc", `/items/${i}/value/actual`)] : [NA], [kind === "blind" ? (String(v.verdict ?? "").startsWith("FAIL") ? "failed, ran high" : "see the card") : v.inside_80pct ? "inside the range" : "outside the range"]];
  };
  blocks.push(h2("Validation"), p("The method was run as of each reform's date on data from before it and compared with what happened (the approved calibration card). Both blind tests failed, running high; they are shown with the cases that went well."),
    { b: "table", name: "validation", caption: ["Past reforms and blind tests: the range estimated before the reform and the outcome measured after."], head: ["Case", "Kind", [Pq("P10")], [Pq("P50")], [Pq("P90")], "Actual", "Result"],
      rows: [...accRows.rows.map((x) => accRow(x.kind === "held-out reform" ? "episode" : "retrocast", x.id)), ...accRows.blind.map((x) => accRow("blind", x.id))] });
  if (accRows.none) blocks.push(p(accRows.none));
  if (ch?.sensitivity_note) blocks.push(p("The missing-middle sensitivity beside these results is in Robustness and sensitivity and in Caveats in full."));
  const traps = c.b.traps.traps.filter((t) => t.applies_to.includes("economic_study") && t.address.study);
  blocks.push(h2("Threats to validity"), p("Each documented mistake in housing policy estimates (the trap catalog) and the standard a study is held to for it; the sections above report where this estimate meets it and the limits say where it does not:"),
    { b: "list", items: traps.map((t) => { const i = c.b.traps.traps.indexOf(t); return [c.r.q("traps", `/traps/${i}/name`), ": ", c.r.q("traps", `/traps/${i}/address/study`)]; }) });
  blocks.push(...limitsBlocks(c), ...caveatsFull(c));
  blocks.push(h2("Conclusion"), p("The evidence supports a range, not a point: ", ...answerSegs(c), " Where the blind tests and the caveats say the method runs high, the low end of the range deserves more weight."));
  const lits = c.b.lit.sources.map((s, i) => ({ s, i })).filter(({ s }) => s.read);
  blocks.push(h2("References"), p("From the project's verified literature file (economics style guide sources); no other citation is used."),
    { b: "list", items: lits.map(({ i, s }) => [c.r.q("lit", `/sources/${i}/authors`), " (", year(c.r, "lit", `/sources/${i}/year`), "). ", c.r.q("lit", `/sources/${i}/title`), ". ", ...(s.venue ? [c.r.q("lit", `/sources/${i}/venue`), "."] : [])]) });
  blocks.push(h2("Reproducibility appendix"), ...howMadeBlocks(c, true).slice(1));
  return docOf(c, "paper", blocks);
}

/** A case's plain name with no digit (template text): the calibration card's case ids are named in words. */
const CASE_WORDS: Record<string, string> = { mpls_2040_2019: "Minneapolis citywide plan", vt_act179_2020: "Vermont housing act (Act one seventy-nine)", ut_hb82_2021: "Utah ADU law (House bill eighty-two)" };
function caseWords(id: string): string {
  const w = CASE_WORDS[id] ?? caseName(id).replace(/, \d{4}$/, "");
  return /\d/.test(w) ? id.replace(/_\d{4}$/, "").replace(/\d+/g, "").replace(/_+/g, " ").trim() : w;
}

// ---------------------------------------------------------------- 5. draft legislation

export type BillPick = { ok: true; id: string; leverRun: string; scenario: string; notes: string[]; narrower?: boolean; whatIf?: boolean } | { ok: false; why: string };
/** The starter bill these lever settings can be written as, or why the generator cannot write them yet. */
export function billFor(policy: PolicyId, user: Settings): BillPick {
  const fam = POLICY_LEVERS[policy]?.family ?? null;
  const s = effectiveSettings(policy, user);
  if (fam === "adu") {
    if (s.adu_reach === "covered") return { ok: false, why: "This setting covers Philadelphia and Pittsburgh. Under current law the two cities zone under their own city-class statutes, not the Municipalities Planning Code, so an ADU bill reaches them only if it also amends Title 53 for cities of the first and second class. The law package's ADU starter bill amends the Municipalities Planning Code alone, which is read as not reaching the two cities, so no starter text is written for this setting. Set Philadelphia and Pittsburgh to not covered, with the deadline on, to get the starter bill." };
    if (s.adu_clock !== "on") return { ok: false, why: "The law package's ADU starter bill always carries the decision deadline, so no starter text is written without it. Turn the deadline on to get the starter bill." };
    const notes: string[] = [];
    if (s.adu_min_size !== 600) notes.push("The smallest-ADU setting is the model's assumption about the ADU built, not a clause of the bill, so the bill text does not change with it.");
    if (s.adu_types === "detached") notes.push("Counting detached ADUs only is a choice about the estimate, not a clause of the bill; the bill allows the kinds of ADU its text lists.");
    return { ok: true, id: "adu_default", leverRun: "official_sb1346", scenario: s.adu_types === "detached" ? "adu_benchmark" : "adu_all_types", notes };
  }
  if (fam === "mm") {
    const u = s.homes_per_lot ?? 6;
    if (u < 2 || u > 4) return { ok: false, why: "The law package's missing-middle starter bill writes two to four homes per building (from the text of the House bill on duplexes to quadplexes), so no starter text is written for five or six homes per lot. Set homes per lot to two, three or four to get the starter bill." };
    const none = s.mm_parking === "none";
    // D-428: the draft is shown with a stored run whose reach matches its text (the law package's threshold check reads it)
    const reach = s.reach_population ?? "statewide";
    const cities = "It covers Philadelphia and Pittsburgh. This starter bill amends the Municipalities Planning Code, which is read as not reaching them (a question for counsel), so its own effect is lower; its own run is not stored, and its command is below. How much lower, from the stored runs:";
    if (reach === "hb2185") {
      if (!(u === 4 && none)) return { ok: false, why: "The starter text with the bill's own population tiers is written at the bill's own settings, four homes per building with no parking minimums, and no stored run applies the tiers at other settings. Set homes per lot to 4 and parking to none, or set where it applies to Statewide, to get a starter bill." };
      return { ok: true, id: "mm_u4_no_parking_minimums_tiers", leverRun: "official_hb2185", scenario: "missing_middle_benchmark",
        notes: [`This draft carries the bill's own population and density tiers, and the stored run shown is the official run, which applies the same tiers by whole municipality. ${cities}`], narrower: true };
    }
    if (reach !== "statewide") return { ok: false, why: "A limit to towns above a population is a what-if setting: no library bill limits its reach that way, so no starter text is written for it. Set where it applies to Statewide, or to the bill's own tiers, to get a starter bill." };
    if (u === 4 && none) return { ok: true, id: "mm_u4_no_parking_minimums", leverRun: "f5_reach_statewide_hb2185", scenario: "missing_middle_benchmark", whatIf: true,
      notes: [`This draft carries no population tiers, so the stored run shown is the statewide run at these settings: a what-if, not the official HB 2185 run, which applies the bill's own tiers. ${cities}`], narrower: true };
    const run = none ? `mm_u${u}_market` : `mm_u${u}_required`;
    return { ok: true, id: `mm_u${u}_${none ? "no_parking_minimums" : "parking_minimums_kept"}`, leverRun: run, scenario: "missing_middle_benchmark",
      notes: [`The stored run at these settings applies the permission in every municipality, as this draft does. ${cities}`], narrower: true };
  }
  return { ok: false, why: "The law package writes starter bills for ADU and missing-middle policies; this policy changes fees, parking or transit-area rules, which it does not write as a bill. The figures and the other documents for this policy are complete." };
}

/**
 * The gap between the stored run (which covers Philadelphia and Pittsburgh) and a starter text read as not reaching
 * them, from stored runs only. The model's reach rule removes an excluded city's eligible lots and changes nothing else
 * (in the paired ADU runs, which exclude the same two cities, every other county is unchanged), so: statewide, the
 * starter is lower by at least the stored Philadelphia County homes and at most those and Allegheny County's; a county
 * with neither city keeps the stored figure; Philadelphia County gets none; Allegheny County's stored figure is an
 * upper bound. A district reads the paired ADU runs: not reached there, the same there, or different there.
 */
function reachGapBlocks(c: Ctx, blk: string, q: (ptr: string) => Seg[]): Block[] {
  const PHILA = "42101", ALLEGHENY = "42003";
  const g = c.v.geo;
  const rule = "under the model's reach rule (an excluded city's eligible lots are removed and nothing else changes; in the paired ADU runs, which exclude the same two cities, every other county is unchanged)";
  if (g.kind === "state") return [p("In the stored run, Philadelphia County (all of it the city of Philadelphia) adds ", ...q(`${blk}/counties/${PHILA}`), ", and Allegheny County, which contains Pittsburgh, adds ", ...q(`${blk}/counties/${ALLEGHENY}`),
    `. This draft and the stored run apply the permission to the same municipalities except the two cities, which the run covers and this draft is read as not reaching. So, ${rule}, this draft's own effect statewide is lower than the stored run's, by at least the Philadelphia County homes and by at most those and Allegheny County's together. Medians do not subtract, so no single statewide figure for the draft is given.`)];
  if (g.kind === "county") {
    if (g.id === PHILA) return [p("This draft does not reach this county (all of it is the city of Philadelphia): its own effect here is none, and the stored figure above does not apply to it.")];
    if (g.id === ALLEGHENY) return [p(`This county contains Pittsburgh, which this draft does not reach: its own effect here is lower than the stored figure above, by Pittsburgh's part, which no stored run gives on its own; the stored figure is an upper bound, ${rule}.`)];
    return [p(`No part of this county is in Philadelphia or Pittsburgh: ${rule}, this draft's effect here is the stored figure above.`)];
  }
  const ch = g.kind, id = g.id!;
  const dp = `/differences/${PAIR_ID}/${ch}/${id}`;
  if (c.b.pair.detail?.[ch]?.[id]?.sb1346?.reached === false) return [p("This district lies wholly in Philadelphia or Pittsburgh (the paired ADU runs reach none of it without the two cities): this draft's own effect here is none, and the stored figure above does not apply to it.")];
  if (!c.r.has("pair", `${dp}/p50`)) return [p("Whether this district lies partly in Philadelphia or Pittsburgh is not stored, so the gap here is not estimated; the stored figure above is an upper bound.")];
  const d = c.b.pair.differences![PAIR_ID]![ch]![id]!;
  const diff: Seg[] = [" (paired ADU difference here, with the two cities minus without them: ", c.r.n("pair", `${dp}/p50`), " homes, range ", c.r.n("pair", `${dp}/p10`), " to ", c.r.n("pair", `${dp}/p90`), ")"];
  if (d.p10 === 0 && d.p50 === 0 && d.p90 === 0) return [p("In the paired ADU runs, which leave out the same two cities, this district's homes are the same with and without them", ...diff, `, so ${rule}, this draft's effect here is the stored figure above.`)];
  const lower = d.p10 >= 0 && d.p50 > 0;
  return [p("In the paired ADU runs, which leave out the same two cities, this district's homes differ with and without them", ...diff, `: leaving out the two cities changes this district, so this draft's own effect here ${lower ? "is likely lower than" : "likely differs from"} the stored figure above, by an amount no stored run gives for this bill (the ADU difference shows the kind of change, not its size for this bill).`)];
}

export function draftLegislation(c: Ctx): Doc {
  const pick = billFor(c.v.policy, c.v.user);
  const blocks: Block[] = [p("Effect of the selected policy: ", ...answerSegs(c))];
  if (c.v.geo.kind === "county") blocks.push(p(c.v.policy === "sb1346"
    ? "The text is a state bill. Whether it applies here depends on the bill's coverage."
    : "Scope is a county: the generator writes state bills, which apply in every county, so the statewide bill for these settings follows."));
  if (!pick.ok) { blocks.push(h2("No starter text for these settings"), p(...pick.why.split(/(Title 53)/).filter(Boolean).map((x): Seg => (x === "Title 53" ? lit("ref", x) : x)))); return docOf(c, "bill", blocks); }
  const vb = `/variants/${pick.id}`;
  const v = c.b.bills.variants[pick.id]!;
  blocks.push(p(c.r.q("bills", "/counsel_caveat/legal_text"), " ", c.r.q("bills", `${vb}/header/legal_text`)));
  blocks.push(h2("Bill text"), p(c.r.q("bills", `${vb}/title/legal_text`)));
  v.parts.forEach((pt, k) => {
    blocks.push(h3(c.r.q("bills", `${vb}/parts/${k}/label/legal_text`)), p(c.r.q("bills", `${vb}/parts/${k}/lead/legal_text`)));
    pt.paras.forEach((x, j) => blocks.push({ b: "p", cls: x.floor ? "floor" : "bill", segs: [...(x.floor ? ["Floor clause. "] : []), c.r.q("bills", `${vb}/parts/${k}/paras/${j}/legal_text`)] }));
  });
  blocks.push(p("About the floor clause: ", c.r.q("bills", "/floor_caveat/legal_text")));
  blocks.push(h2("Companion sheet"), p("What each provision does in the model, and the estimated effect from a stored full model run at the same lever settings."),
    { b: "table", name: "provisions", caption: ["Each provision of the bill and the lever it maps to (modeled, set, structural, or not modeled with the direction it biases the estimate)."], head: ["Provision", "Lever", "Mapping", "Bias if not modeled"],
      rows: v.lever_settings.map((x, j): Seg[][] => [[c.r.q("bills", `${vb}/lever_settings/${j}/id`)], [c.r.q("bills", `${vb}/lever_settings/${j}/lever`)], [c.r.q("bills", `${vb}/lever_settings/${j}/mapping`)], [x.bias ? c.r.q("bills", `${vb}/lever_settings/${j}/bias`) : "none"]]) });
  const blk = `/blocks/${esc(pick.leverRun)}/${esc(pick.scenario)}`;
  const area = c.v.geo.kind === "state" ? `${blk}/state/added_five_year/typical` : c.v.geo.kind === "county" ? `${blk}/counties/${c.v.geo.id}` : `${blk}/districts/${c.v.geo.kind}/${c.v.geo.id}/added`;
  const q = (ptr: string): Seg[] => (c.r.has("lv", `${ptr}/q/1`) ? [c.r.n("lv", `${ptr}/q/1`), " homes (range ", c.r.n("lv", `${ptr}/q/0`), " to ", c.r.n("lv", `${ptr}/q/2`), ")"] : [NA]);
  const areaEffect: Seg[] = pick.id === "adu_default" && officialUncertain(c, "sb1346")
    ? [uncertainReachText("sb1346")] : q(area);
  blocks.push(p("Estimated effect over five years, typical economy, from stored run ", c.r.q("lv", `/runs/${esc(pick.leverRun)}/run_id`), pick.whatIf ? " (a what-if run, not the official one)" : "", ": ", ...c.name, " ", ...areaEffect, c.v.geo.kind === "state" ? "." : "; Pennsylvania ", ...(c.v.geo.kind === "state" ? [] : [...q(`${blk}/state/added_five_year/typical`), "."])));
  for (const n of pick.notes) blocks.push(p(...bills(n)));
  if (pick.narrower) blocks.push(...reachGapBlocks(c, blk, q));
  blocks.push(p("This bill's own model command: ", c.r.q("bills", `${vb}/model_command`)));
  if (c.b.bills.mpc_snapshot) blocks.push(p(c.r.q("bills", "/mpc_snapshot/note")));
  blocks.push({ b: "table", name: "bill-checks", caption: ["The law package's checks on this draft (pass, flag for counsel, or pending), what each read, and its detail."], head: ["Check", "Status", "What it read", "Detail"],
    rows: v.checks.map((x, j): Seg[][] => [[c.r.q("bills", `${vb}/checks/${j}/check`)], [c.r.q("bills", `${vb}/checks/${j}/status`)],
      [x.scope ? "the snapshot's extract of the act only" : "the bill and the package's records"], [x.note ? c.r.q("bills", `${vb}/checks/${j}/note`) : NA]]) });
  return docOf(c, "bill", blocks);
}

// ---------------------------------------------------------------- 6. data downloads

export function dataDownloads(c: Ctx): Doc {
  return docOf(c, "data", [
    { b: "p" as const, cls: "doc-answer", segs: answerSegs(c) },
    p("Every chart and table of the other outputs is a CSV on the outputs page (and in the bulk files), with each figure's file and JSON Pointer in a sources column. The tables here are the main ones."),
    fiveYearTable(c, "five-year"), byYearTable(c, "path-by-year"), ...historyBlocks(c, "permits-by-year-all", true), todayTable(c, "area-today"),
  ]);
}

export function generate(c: Ctx, kind: DocKind): Doc {
  switch (kind) {
    case "report": return districtReport(c);
    case "memo": return briefingMemo(c);
    case "summary": return plainSummary(c);
    case "paper": return researchPaper(c);
    case "bill": return draftLegislation(c);
    case "data": return dataDownloads(c);
  }
}
/** Lever value text for literals (exported for the page's ledger). */
export const settingWords = settingText;
