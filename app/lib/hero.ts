/**
 * Home page hero prototype (docs/HERO-PROTOTYPE.md): the pure helpers behind /hero-prototype/.
 *
 * What: picks the figures the hero shows from the committed freeze-3 outputs and turns them into on-screen text:
 *       the state answer (app/public/bundles/<abbr>/answers.json, read with lib/answers.ts), district figures
 *       (app/public/bundles/pa/districts, read with lib/loader.ts) and the hero bundle (app/public/bundles/hero.json:
 *       baselines and county figures copied from the committed freeze-3 run files with their JSON Pointers). It also places one column per area (label point and radius) and sets the column height scale.
 * Why:  no invented numbers. Every figure is read, never computed: where the outputs have no figure for an area, a
 *       level or an economy, the hero shows nothing there and says so (AreaSet.gap).
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { confidenceLabel, quantFor, type AnswersFile, type Choice, type Economy, type Quant } from "./answers.ts";
import type { Bundle, Chamber } from "./contract.ts";
import { formatCount } from "./stats.ts";

export type Level = "counties" | "house" | "senate";
export const LEVELS: { id: Level; label: string; one: string }[] = [
  { id: "counties", label: "Counties", one: "county" },
  { id: "house", label: "House districts", one: "House district" },
  { id: "senate", label: "Senate districts", one: "Senate district" },
];
/** The bills the prototype offers (docs/HERO-PROTOTYPE.md: at least HB 2186, SB 1346 and HB 2185). */
export const HERO_BILLS = ["hb2186", "sb1346", "hb2185"] as const;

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

/** On-screen text carries no en or em dashes (Paul): a dash between numbers reads "to"; any other becomes a comma. */
export function plain(s: string): string {
  return s.replace(/(\d)\s*[\u2013\u2014]\s*(\d)/g, "$1 to $2").replace(/\s*[\u2013\u2014]\s*/g, ", ");
}

/** Bill number for the sentence: "HB 2186 (House ADU bill)" -> "HB 2186". */
export function billName(c: Choice): string {
  return c.label.replace(/\s*\(.*\)\s*$/, "");
}
/** What the bill does, from its label's parenthesis ("House ADU bill"), for the Bill menu. */
export function billWhat(c: Choice): string {
  return /\(([^)]*)\)/.exec(c.label)?.[1] ?? "";
}

export interface AreaFigure { id: string; name: string; q: Quant | null; reached: boolean }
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
  runs: Record<string, { path: string; run_id: string; sha256: string; draws: number; basis: string }>;
  baselines: HeroBaseline[];
  baselines_missing: { abbr: string; name: string; reason: string }[];
  counties: Record<string, Record<string, Partial<Record<Economy, HeroCounties | null>> & { notes: string[] }>>;
}

/** Area figures exist for the typical economy only; expansion reuses them where the run says the increment does not move. */
function economyGap(c: Choice, e: Economy): string | null {
  if (e === "typical" || c.conditions[e]?.same_as_typical) return null;
  return `Area figures under a ${e} economy are not in the committed outputs, so no columns are drawn; the statewide answer is shown.`;
}

export function areaSet(a: AnswersFile, c: Choice, e: Economy, level: Level, b: Bundle | null, hero: HeroBundle | null, countyNames: Map<string, string>): AreaSet {
  const figures = new Map<string, AreaFigure>();
  const label = LEVELS.find((l) => l.id === level)!.label.toLowerCase();
  const eg = level === "counties" && hero?.counties[a.state_abbr]?.[c.id]?.[e] ? null : economyGap(c, e);
  if (eg) return { level, figures, source: "", gap: eg };
  if (level === "counties") {
    const k = hero?.counties[a.state_abbr]?.[c.id]?.[e];
    if (k) {
      for (const r of k.rows) figures.set(r.geoid, { id: r.geoid, name: r.name, q: { p10: r.p10, p50: r.p50, p90: r.p90 }, reached: true });
      const r = hero!.runs[k.run];
      return { level, figures, source: `${r?.path ?? k.run} (run ${r?.run_id ?? ""}, SHA-256 ${r?.sha256.slice(0, 12) ?? ""}), ${k.pointer}; app/public/bundles/hero.json`, gap: null };
    }
    const byName = new Map([...countyNames].map(([g, n]) => [n, g]));
    for (const t of c.top_counties) {
      const g = byName.get(t.name);
      if (g) figures.set(g, { id: g, name: t.name, q: t.five_year, reached: true });
    }
    return {
      level, figures, source: `app/public/bundles/${a.state_abbr.toLowerCase()}/answers.json, choices[${c.id}].top_counties (run ${a.runs[c.run]?.run_id ?? ""})`,
      gap: `The committed run files give county figures for ${billName(c)} in its top ${c.top_counties.length} counties only; House and Senate districts cover every area.`,
    };
  }
  const chamber: Chamber = level;
  const scen = b?.manifest.scenarios.find((s) => s.id === c.id);
  const per = b?.draws.districts[chamber];
  if (!b || !scen || !per) return { level, figures, source: "", gap: `${label[0]!.toUpperCase()}${label.slice(1)} figures for ${billName(c)} are not in the committed outputs; choose Counties to see its areas.` };
  for (const [id, row] of Object.entries(per)) {
    const s = row[c.id];
    if (!s || Array.isArray(s)) continue;
    const det = b.draws.mode === "summaries" ? b.draws.detail?.[chamber]?.[id]?.[c.id] : undefined;
    const name = b.districts.find((d) => d.chamber === chamber && d.district === id)?.name ?? `${chamber === "house" ? "House" : "Senate"} district ${id}`;
    figures.set(id, { id, name, q: det?.reached === false ? null : s, reached: det?.reached !== false });
  }
  return { level, figures, source: `app/public/bundles/pa/districts/draws.json, districts.${chamber}.<district>.${c.id} (run ${scen.run_id ?? b.manifest.run_id})`, gap: null };
}

/** The tallest median at a level across the hero's bills (typical economy), so one scale serves every bill there. */
export function levelMax(sets: AreaSet[]): number {
  let m = 0;
  for (const s of sets) for (const f of s.figures.values()) if (f.q) m = Math.max(m, f.q.p50);
  return m;
}

// ---------------------------------------------------------------- answer panel text

export interface HeroAnswer {
  context: string;
  confidence: string | null;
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
  driver: string | null;
}

export function heroAnswer(a: AnswersFile, c: Choice, e: Economy): HeroAnswer | null {
  const r = quantFor(c, e);
  if (!r) return null;
  const q = r.five_year;
  const k = confidenceLabel(a, c, e);
  const years = a.forecast_years;
  const qs = q.quantiles;
  const caveats: string[] = [];
  if (a.ranges) caveats.push(a.ranges.sum_note ? `${a.ranges.label} ${a.ranges.sum_note}` : a.ranges.label); // D-336, D-341
  if (c.headline_caution) caveats.push(plain(c.headline_caution));
  if (c.sensitivity_note) caveats.push(c.sensitivity_note); // D-287: exactly as committed
  const stress = c.conditions[e]?.stress_label;
  if (stress) caveats.push(`Downturn: ${plain(stress)} (E-135).`);
  if (!c.headline_caution && !c.sensitivity_note && c.limits[0]) caveats.push(plain(c.limits[0]));
  const top = [...c.assumptions].sort((x, y) => y.swing - x.swing)[0];
  const driver = top ? `Biggest driver of the range: ${plain(top.label)}${c.sensitivity_basis ? " (from the detached ADU panel)" : ""}.` : null;
  return {
    context: `${a.state} · ${billName(c)}`,
    confidence: k ? `${k.level[0]!.toUpperCase()}${k.level.slice(1)} confidence` : null,
    lead: `${billName(c)} would likely add about `,
    median: `${formatCount(q.p50)} homes`,
    tail: " over five years, between ",
    low: formatCount(q.p10),
    high: formatCount(q.p90),
    q,
    mid: qs?.p25 !== undefined && qs?.p75 !== undefined ? [qs.p25, qs.p75] : null,
    compared: `Compared with current law · ${years[0]} to ${years[years.length - 1]}`,
    economy: `Under a ${e} economy${e !== "typical" && c.conditions[e]?.same_as_typical ? " (same as typical for this bill)" : ""}.`,
    caveats,
    driver,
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

/** Column height scale text (docs/HERO-PROTOTYPE.md: "column height = median added homes", and whether it is linear). */
export function scaleText(max: number, what: string): string {
  return `Column height = ${what}. Linear scale; the tallest column here is ${formatCount(max)} homes. Every column has the same footprint, so only its height carries the number.`;
}
