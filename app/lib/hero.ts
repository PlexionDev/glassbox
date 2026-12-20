/**
 * The front door's 3D map (docs/HERO-PROTOTYPE.md, D-437): the pure helpers behind the home page, /.
 *
 * What: picks the figures the hero shows from the committed freeze-3 outputs and turns them into on-screen text:
 *       the state answer (app/public/bundles/<abbr>/answers.json, read with lib/answers.ts), district figures
 *       (app/public/bundles/pa/districts, read with lib/loader.ts) and the hero bundle (app/public/bundles/hero.json:
 *       baselines and county figures copied from the committed freeze-3 run files with their JSON Pointers). It also places one column per area (label point and radius) and sets the column height scale.
 * Why:  no invented numbers. Every figure is read, never computed: where the outputs have no figure for an area, a
 *       level or an economy, the hero shows nothing there and says so (AreaSet.gap).
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { otherEstimates, type OtherEstimates } from "./otherEstimates.ts";
import { literatureText, quantFor, type AnswersFile, type Choice, type Economy, type Quant } from "./answers.ts";
import { knownFacts, type Backtests, type KnownFactsView } from "./knownFacts.ts";
import { headlineEligible, repeatsLabel, resultLabel, type LockedAdu, type ResultLabel } from "./resultLabels.ts";
import type { Bundle, Chamber } from "./contract.ts";
import { formatCount } from "./stats.ts";
import { plainCodes } from "./plain.ts";
import { publishedDistrict } from "./publishedDistrict.ts";
import { POLICIES_BY_STATE, type WorkspaceFile } from "./workspace.ts";
import { WORKSPACE_STATES, reachOf } from "./scope.ts";

export type Level = "counties" | "house" | "senate";
export const LEVELS: { id: Level; label: string; one: string }[] = [
  { id: "counties", label: "Counties", one: "county" },
  { id: "house", label: "House districts", one: "House district" },
  { id: "senate", label: "Senate districts", one: "Senate district" },
];
/** The Pennsylvania bills whose county figures app/public/bundles/hero.json carries (app/scripts/build-hero-bundles.ts). */

/** The area levels the map can draw for a state: Pennsylvania's counties come from hero/geo.json; districts wherever
 *  the state's district bundle has shapes (D-437). */
export function levelsFor(abbr: string, hasDistrictShapes: boolean): Level[] {
  if (abbr === "PA") return ["counties", "house", "senate"];
  return hasDistrictShapes ? ["house", "senate"] : [];
}

/** A choice's short name: the bill number for a bill, the label for a benchmark reform. */
export function choiceName(c: Choice): string {
  return c.kind === "bill" ? billName(c) : c.label;
}

/** Housing types the outputs split, and only those (accessory units for the ADU bills; 2 to 4 homes for HB 2185). */
export type HousingType = "accessory" | "middle";
export const HOUSING_TYPE_LABEL: Record<HousingType, string> = {
  accessory: "Accessory units (detached, garage and interior conversions, attached additions)",
  middle: "Duplexes to quadplexes",
};
export function housingType(c: Choice): HousingType | null {
  if (c.mechanism === "adu") return "accessory";
  if (c.mechanism === "middle" || c.scenario === "missing_middle_benchmark") return "middle";
  return null;
}

/** On-screen text carries no en or em dashes (Paul): a dash between numbers reads "to"; any other becomes a comma.
 *  Decision and experiment codes and planning references are removed as on every other page (lib/plain.ts). */
export function plain(s: string): string {
  return plainCodes(s.replace(/(\d)\s*[\u2013\u2014]\s*(\d)/g, "$1 to $2").replace(/\s*[\u2013\u2014]\s*/g, ", "));
}

/** Bill number for the sentence: "HB 2186 (House ADU bill)" -> "HB 2186". */
export function billName(c: Choice): string {
  return c.label.replace(/\s*\(.*\)\s*$/, "");
}
/** What the bill does, from its label's parenthesis ("House ADU bill"), for the Bill menu. */
export function billWhat(c: Choice): string {
  return /\(([^)]*)\)/.exec(c.label)?.[1] ?? "";
}

export interface AreaFigure {
  id: string; name: string; q: Quant | null; reached: boolean;
  /** A building type split where the outputs hold one (the detached ADUs inside an all-types ADU figure). */
  byType?: { label: string; q: Quant }[];
  /** JSON Pointer into the run file for this area's row, where the district bundle records one. */
  pointer?: string;
  /** An unresolved reading of the bill is not a settled zero. */
  uncertainReach?: boolean;
}
export interface AreaSet {
  level: Level;
  /** Areas with a figure (q) or known not to be reached; areas the outputs lack are absent. */
  figures: Map<string, AreaFigure>;
  /** Where the figures come from: run ID and JSON Pointer or bundle path. */
  source: string;
  /** Plain note when the outputs hold no figure, or only some, for this level, bill and economy. */
  gap: string | null;
}

/** The hero's compact extract (app/public/bundles/hero.json, app/scripts/build-hero-bundles.ts; the fields read here). */
export interface HeroCountyRow { geoid: string; name: string; p10: number; p50: number; p90: number }
export interface HeroCounties { run: string; pointer: string; rows: HeroCountyRow[] }
export interface HeroBaseline { abbr: string; name: string; run: string; pointer: string; p10: number; p50: number; p90: number }
export interface HeroBundle {
  freeze_tag?: string;
  forecast_years: number[];
  runs: Record<string, { path: string; run_id: string; sha256: string; draws: number; basis: string; committed?: boolean; copy_run_id?: string }>;
  baselines: HeroBaseline[];
  baselines_missing: { abbr: string; name: string; reason: string }[];
  counties: Record<string, Record<string, Partial<Record<Economy, HeroCounties | null>> & { notes: string[] }>>;
}

/** Area figures exist for the typical economy only; expansion reuses them where the run says the increment does not move. */
function economyGap(c: Choice, e: Economy): string | null {
  if (e === "typical" || c.conditions[e]?.same_as_typical) return null;
  return `Area figures under a ${e} economy are not in the committed outputs, so the map stays flat; the statewide answer is shown.`;
}

export function areaSet(a: AnswersFile, c: Choice, e: Economy, level: Level, b: Bundle | null, hero: HeroBundle | null, countyNames: Map<string, string>, workspace?: WorkspaceFile | null): AreaSet {
  const figures = new Map<string, AreaFigure>();
  const label = LEVELS.find((l) => l.id === level)!.one;
  const eg = level === "counties" && hero?.counties[a.state_abbr]?.[c.id]?.[e] ? null : economyGap(c, e);
  if (eg) return { level, figures, source: "", gap: eg };
  if (level === "counties") {
    const k = hero?.counties[a.state_abbr]?.[c.id]?.[e];
    if (k) {
      for (const r of k.rows) {
        const uncertainReach = a.state_abbr === "PA" && reachOf(c.id, { county: r.geoid, q: [r.p10, r.p50, r.p90] }) === "uncertain";
        figures.set(r.geoid, { id: r.geoid, name: r.name, q: uncertainReach ? null : { p10: r.p10, p50: r.p50, p90: r.p90 }, reached: !uncertainReach, uncertainReach });
      }
      const r = hero!.runs[k.run];
      return { level, figures, source: `${r?.path ?? k.run} (${r?.committed ? "committed copy of run" : "run"} ${r?.run_id ?? ""}, SHA-256 ${r?.sha256.slice(0, 12) ?? ""}), ${k.pointer}; app/public/bundles/hero.json`, gap: null };
    }
    const byName = new Map([...countyNames].map(([g, n]) => [n, g]));
    for (const t of c.top_counties) {
      const g = byName.get(t.name);
      if (g) figures.set(g, { id: g, name: t.name, q: t.five_year, reached: true });
    }
    return {
      level, figures, source: `app/public/bundles/${a.state_abbr.toLowerCase()}/answers.json, choices[${c.id}].top_counties (run ${a.runs[c.run]?.run_id ?? ""})`,
      gap: `The committed run files give county figures for ${choiceName(c)} in its top ${c.top_counties.length} counties only.`,
    };
  }
  const chamber: Chamber = level;
  const scen = b?.manifest.scenarios.find((s) => s.id === c.id);
  const per = b?.draws.districts[chamber];
  if (!b || !scen || !per) {
    if (a.state_abbr === "PA") {
      // The compact ADU map file omits the other policies in Workspace.
      for (const id of Object.keys(workspace?.districts?.[chamber] ?? {})) {
        const row = publishedDistrict(workspace, a, c, e, chamber, id);
        if (!row) continue;
        const name = `State ${chamber === "house" ? "House" : "Senate"} District ${Number(id)}`;
        figures.set(id, { name, id, q: row.reach ? null : row.q, reached: !row.reach, uncertainReach: row.reach === "uncertain", pointer: row.pointer });
      }
      if (figures.size) return {
        level, figures, gap: null,
        source: `app/public/bundles/pa/workspace.json, districts.${chamber}.<district>.policy.${c.id}.added_five_year.${e} (run ${a.runs[c.run]!.run_id})`,
      };
      return { level, figures, source: "", gap: `The map could not load ${label} figures for ${choiceName(c)} under this economy. Check the selected area in Workspace.` };
    }
    const split = b?.manifest.scenarios.map((x) => x.label.replace(/\s*\(.*\)\s*$/, "")) ?? [];
    const why = split.length ? ` (the district split was run for ${split.join(" and ")} only)` : "";
    return { level, figures, source: "", gap: `${label[0]!.toUpperCase()}${label.slice(1)} figures for ${choiceName(c)} are not in the committed outputs${why}, so the map stays flat; the statewide answer is shown${a.state_abbr === "PA" ? " and Counties shows its county figures" : ""}.` };
  }
  for (const [id, row] of Object.entries(per)) {
    const s = row[c.id];
    if (!s || Array.isArray(s)) continue;
    const det = b.draws.mode === "summaries" ? b.draws.detail?.[chamber]?.[id]?.[c.id] : undefined;
    const name = b.districts.find((d) => d.chamber === chamber && d.district === id)?.name ?? `${chamber === "house" ? "House" : "Senate"} district ${id}`;
    const byType = det?.detached && det.reached !== false ? [{ label: "Detached ADUs within it", q: det.detached }] : undefined;
    const uncertainReach = a.state_abbr === "PA" && reachOf(c.id, { reached: det?.reached }) === "uncertain";
    figures.set(id, { id, name, q: det?.reached === false ? null : s, reached: det?.reached !== false, uncertainReach, byType, pointer: det?.source });
  }
  return { level, figures, source: `app/public/bundles/${a.state_abbr.toLowerCase()}/districts/draws.json, districts.${chamber}.<district>.${c.id} (run ${scen.run_id ?? b.manifest.run_id})`, gap: null };
}

/** The tallest median at a level across the hero's bills (typical economy), so one scale serves every bill there. */
export function levelMax(sets: AreaSet[]): number {
  let m = 0;
  for (const s of sets) for (const f of s.figures.values()) if (f.q) m = Math.max(m, f.q.p50);
  return m;
}

// ---------------------------------------------------------------- measured coverage (D-437)

/** The test record's measured coverage of the published county ranges (bundles/scorecard.json; R14 scorecard_problems
 *  checks every figure text against its result file), in place of a fixed promise about the 80% range. */
export interface ScorecardLike { tests: { key: string; name: string; result: { text: string }; figures: { label: string; parts: { ptr: string; text: string }[] }[] }[] }
export function coverageLine(sc: ScorecardLike | null): string | null {
  if (!sc) return null;
  for (const t of sc.tests) {
    const fig = (ptr: string) => t.figures.flatMap((f) => f.parts).find((p) => p.ptr === ptr)?.text;
    const inside = fig("/county/arms/freeze3/coverage80");
    if (!inside) continue;
    const n = fig("/rows/county"), months = fig("/month");
    const what = `Measured so far: ${inside} of ${n ?? "the"} counties scored${months ? ` over the first ${months} months of this year` : ""} fell inside the published county ranges`;
    // r7fix (senator, rounds 5 to 7: the bare result read like a pass): the plain reason, from the result's own protocol
    // note (validation/accuracy/e189_result.json readings.protocol_v2_why: one period, below the minimum counts)
    if (t.result.text === "Not enough evidence") return `${what}, but the test record calls this not enough evidence: part of one year is a single period, its rule needs at least three periods before it judges the ranges, and more years of permits scored against their ranges would settle it.`;
    return `${what} (test record result: ${t.result.text}).`;
  }
  return null;
}

// ---------------------------------------------------------------- the Full result link (D-437)

/**
 * Where "Full result" goes: the workspace, with the state, policy and economy in its address, for a state and choice it
 * carries; the guided answer for a choice it does not carry (or a state it does not cover) that has results; the
 * national map for a state with its current-law path only, or before a state is chosen. `note` says where, for the
 * button's description.
 */
export function fullResult(base: string, state: string, c: Choice | null, e: Economy, hasPages?: boolean): { href: string; note: string; kind: "workspace" | "guided" | "national" } {
  const econ = e !== "typical" ? `&economy=${e}` : "";
  if (state === "US") return { href: `${base}national/`, note: "Opens the national map: the current-law path of 49 states and DC in a table.", kind: "national" };
  // D-535: every state with bill and reform results opens in the workspace (hasPages: the site index lists it)
  // without the site index, only the states built before the rollout (the workspace's static list) count as having pages
  const pages = hasPages ?? WORKSPACE_STATES.some((s) => s.abbr === state);
  const policies = pages ? POLICIES_BY_STATE[state] as string[] | undefined : undefined;
  if (policies && (!c || policies.includes(c.id))) {
    return { href: `${base}workspace/?state=${state}&geo=state${c ? `&policy=${c.id}` : ""}${econ}`, note: "Opens the workspace with this state, bill or reform and economy: permit history, five-year ranges, the map and every district.", kind: "workspace" };
  }
  if (c) return { href: `${base}guided/?state=${state}&choice=${c.id}${econ}`, note: "Opens the guided answer for this state, bill or reform and economy, with every figure's calculation and the odds.", kind: "guided" };
  return { href: `${base}national/?show=${state}`, note: "Opens the national map at this state, with the figures for 49 states and DC in a table.", kind: "national" };
}

// ---------------------------------------------------------------- answer panel text

export interface HeroAnswer {
  context: string;
  /** D-480: always null. The single "low / medium / high confidence" badge is withdrawn; `known` replaces it. Kept so
   *  a panel built before D-480 shows no badge (it renders the badge only when this is set). */
  confidence: string | null;
  /** D-480: what is known, in three short lines (range, data, track record), for components/KnownFacts.tsx. */
  known: KnownFactsView | null;
  /** Paul's rulings of 2026-12-10: the plain label shown before the number (components/ResultLabel.tsx), and whether
   *  this result may take a headline slot at all (false for missing middle, fees, parking and transit: a scenario). */
  label: ResultLabel | null;
  headline: boolean;
  lead: string;
  median: string;
  tail: string;
  low: string;
  high: string;
  q: Quant;
  /** Middle half of the range (P25 to P75), when the run wrote the grid for this economy. */
  mid: [number, number] | null;
  compared: string;
  economy: string;
  caveats: string[];
  /** Lane f6/headline: the missing-middle alternatives in one titled block (lib/otherEstimates.ts), not in the caveats. */
  other: OtherEstimates | null;
  /** Lane f6/headline: where the benchmark is already state law, why the figure is small, said first. */
  already: string | null;
  driver: string | null;
  /** "More on this result" (D-437): the five lenses and bottleneck, the separate lines (never added to the headline
   *  unless the run says they are part of it), and the literature benchmark for rents and home values. */
  more: {
    lenses: string | null;
    bottleneck: string | null;
    lines: { label: string; range: string; note: string; inHeadline: boolean }[];
    literature: { text: string; oneSigned: boolean } | null;
  };
}

/** The literature benchmark's caveat, as the guided answer shows it (src/components/AnswerCard.tsx). */
export const ONE_SIGNED = "This range is one-signed by construction: the benchmark never lets added homes raise rents or values, and its upper end of zero also stands for the studies that find little or no rent effect. It is a market-wide average and says nothing about particular neighbourhoods, renters or owners, or income groups.";
const rangeOf = (q: Quant) => `median ${formatCount(q.p50)}, range ${formatCount(q.p10)} to ${formatCount(q.p90)}`;
function moreFor(a: AnswersFile, c: Choice, e: Economy): HeroAnswer["more"] {
  const years = a.forecast_years;
  const tOnly = e !== "typical" ? " (typical economy)" : "";
  const lines = c.separate_lines.map((l) => ({ label: `${plain(l.label)}${tOnly}`, range: rangeOf(l.five_year), note: plain(l.note), inHeadline: !!l.in_headline }));
  const mh = a.context.manufactured_placed_five_year;
  if (mh) lines.push({ label: `Manufactured homes placed ${years[0]} to ${years[years.length - 1]} under current law${tOnly}`, range: rangeOf(mh), note: plain(a.context.manufactured_note ?? ""), inHeadline: false });
  const lit = c.literature;
  const lt = lit ? literatureText(lit) : null;
  return {
    lenses: c.lenses ? plain(c.lenses.strip) : null,
    bottleneck: c.lenses ? plain(c.lenses.bottleneck) : null,
    lines,
    literature: lit ? (lt ? { text: plain(lt), oneSigned: true } : { text: `Not estimated. ${plain(lit.reason ?? "")}`, oneSigned: false }) : null,
  };
}

/** backtests: the measured back-test hit rates (displayFigures.ts backtests()), for the track-record line; optional. */
/** adu: the held-back ADU test (resultLabels.ts lockedAdu over bundles/accuracy.json), for the ADU "likely high" label. */
export function heroAnswer(a: AnswersFile, c: Choice, e: Economy, backtests: Backtests | null = null, adu: LockedAdu | null = null): HeroAnswer | null {
  const r = quantFor(c, e);
  if (!r) return null;
  const q = r.five_year;
  const years = a.forecast_years;
  const qs = q.quantiles;
  const caveats: string[] = [];
  if (a.ranges) caveats.push(a.ranges.sum_note ? `${a.ranges.label} ${a.ranges.sum_note}` : a.ranges.label); // D-336, D-341
  if (c.headline_caution && !repeatsLabel(c.headline_caution, resultLabel(c, adu))) caveats.push(plain(c.headline_caution));
  // D-287's sensitivity note and the held re-tune go to the "Other ways to estimate this" block (lane f6/headline)
  if (c.reach_note) caveats.push(plain(c.reach_note));
  const stress = c.conditions[e]?.stress_label;
  if (stress) caveats.push(`Downturn: ${plain(stress)}`);
  if (!c.headline_caution && !c.sensitivity_note && c.limits[0]) caveats.push(plain(c.limits[0]));
  const top = [...c.assumptions].sort((x, y) => y.swing - x.swing)[0];
  const driver = top ? `Biggest driver of the range: ${plain(top.label)}${c.sensitivity_basis ? " (from the detached ADU panel)" : ""}.` : null;
  return {
    context: `${a.state} · ${choiceName(c)}`,
    confidence: null,
    known: knownFacts(a, c, e, { backtests }),
    label: resultLabel(c, adu),
    headline: headlineEligible(c),
    // lane f6/headline: a missing-middle figure is said as an upper end (its label), never as the likely effect
    lead: c.mechanism === "missing_middle"
      ? `${c.kind === "bill" ? billName(c) : `The ${/^[A-Z][a-z]/.test(c.label) ? c.label[0]!.toLowerCase() + c.label.slice(1) : c.label}`}: the model's figure, read as an upper end, is about `
      : `${c.kind === "bill" ? billName(c) : `The ${/^[A-Z][a-z]/.test(c.label) ? c.label[0]!.toLowerCase() + c.label.slice(1) : c.label}`} would likely add about `,
    median: `${formatCount(q.p50)} homes`,
    tail: " over five years, between ",
    low: formatCount(q.p10),
    high: formatCount(q.p90),
    q,
    mid: qs?.p25 !== undefined && qs?.p75 !== undefined ? [qs.p25, qs.p75] : null,
    compared: `Compared with current law · ${years[0]} to ${years[years.length - 1]}`,
    economy: `Under a ${e} economy${e !== "typical" && c.conditions[e]?.same_as_typical ? " (same as typical for this bill)" : ""}.`,
    caveats,
    other: otherEstimates(c),
    already: c.already_law ?? null,
    driver,
    more: moreFor(a, c, e),
  };
}

// ---------------------------------------------------------------- columns

type Ring = number[][];
function rings(g: { type: string; coordinates: unknown }): Ring[][] {
  return g.type === "Polygon" ? [g.coordinates as Ring[]] : (g.coordinates as Ring[][]);
}
function ringArea(r: Ring): number {
  let s = 0;
  for (let i = 0; i < r.length - 1; i++) s += r[i]![0]! * r[i + 1]![1]! - r[i + 1]![0]! * r[i]![1]!;
  return Math.abs(s / 2);
}
function inside(x: number, y: number, r: Ring): boolean {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i]!, [xj, yj] = r[j]!;
    if ((yi! > y) !== (yj! > y) && x < ((xj! - xi!) * (y - yi!)) / (yj! - yi!) + xi!) c = !c;
  }
  return c;
}
function edgeDist(x: number, y: number, r: Ring): number {
  let d = Infinity;
  for (let i = 0; i < r.length - 1; i++) {
    const [ax, ay] = r[i]!, [bx, by] = r[i + 1]!;
    const dx = bx! - ax!, dy = by! - ay!;
    const t = Math.max(0, Math.min(1, ((x - ax!) * dx + (y - ay!) * dy) / (dx * dx + dy * dy || 1)));
    d = Math.min(d, Math.hypot(x - ax! - t * dx, y - ay! - t * dy));
  }
  return d;
}

/** A point well inside the area's largest polygon (best of a 16 x 16 grid by distance to the edge) and its area in km². */
export function labelPoint(g: { type: string; coordinates: unknown }): { lon: number; lat: number; km2: number } {
  const polys = rings(g);
  let best = polys[0]!, ba = -1, total = 0;
  for (const p of polys) { const a = ringArea(p[0]!); total += a; if (a > ba) { ba = a; best = p; } }
  const outer = best[0]!;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of outer) { x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!); }
  const kx = Math.cos(((y0 + y1) / 2) * Math.PI / 180);
  const scaled: Ring[] = best.map((r) => r.map(([a, b]) => [a! * kx, b!]));
  let px = (x0 + x1) / 2, py = (y0 + y1) / 2, pd = -1;
  const n = 16;
  for (let i = 0; i <= n; i++) for (let j = 0; j <= n; j++) {
    const x = x0 + ((x1 - x0) * i) / n, y = y0 + ((y1 - y0) * j) / n;
    if (!inside(x, y, outer) || best.slice(1).some((h) => inside(x, y, h))) continue;
    const d = Math.min(...scaled.map((r) => edgeDist(x * kx, y, r)));
    if (d > pd) { pd = d; px = x; py = y; }
  }
  return { lon: px, lat: py, km2: total * 111.32 * 111.32 * kx };
}

/** A column's footprint: a 20-sided polygon of radius r km around (lon, lat). */
export function columnFootprint(lon: number, lat: number, rKm: number): number[][] {
  const out: number[][] = [];
  const dLat = rKm / 110.574, dLon = rKm / (111.32 * Math.cos((lat * Math.PI) / 180));
  for (let i = 0; i <= 20; i++) {
    const t = (i / 20) * 2 * Math.PI;
    out.push([lon + dLon * Math.cos(t), lat + dLat * Math.sin(t)]);
  }
  return out;
}

/** Column radius from the area's size (the earlier footprint, kept for reference; the map now draws COLUMN_RADIUS_KM). */
export function columnRadiusKm(km2: number): number {
  return Math.max(0.4, Math.min(3.4, 0.14 * Math.sqrt(km2)));
}

/**
 * D-429: one fixed footprint per area level, the same for every area, bill and economy, so a column never changes width
 * when its figure changes and only its height carries the number (a wider column for a larger area read as more homes).
 * Sized so neighbouring city districts do not overlap at the level's usual zoom.
 */
export const COLUMN_RADIUS_KM: Record<Level, number> = { counties: 2.8, house: 1.0, senate: 1.8 };

/** The column scale for a choice: one linear scale shared by every choice at the level (so heights compare across
 *  choices), naming the tallest column this choice draws, not another choice's (D-437: the legend matches the map). */
export function sharedScaleText(sharedMax: number, drawnMax: number, what: string): string {
  return `Column height = ${what}. Linear scale, the same for every bill and reform here (a column ${formatCount(sharedMax)} homes high is the tallest any of them draws); the tallest column drawn now is ${formatCount(drawnMax)} homes. Every column has the same footprint, so only its height carries the number.`;
}

/** Column height scale text (docs/HERO-PROTOTYPE.md: "column height = median added homes", and whether it is linear). */
export function scaleText(max: number, what: string): string {
  return `Column height = ${what}. Linear scale; the tallest column here is ${formatCount(max)} homes. Every column has the same footprint, so only its height carries the number.`;
}
