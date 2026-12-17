/**
 * National map (/national/): every state's current-law five-year baseline, shaded by fixed classes on a plain 2D map.
 *
 * What: nationalRows() turns the committed hero extract (app/public/bundles/hero.json, copied from each state's published
 *       run file docs/generated/runs/<abbr>.json at /baseline/five_year_total, with its run ID and SHA-256) into one row
 *       per state with its source; classOf() puts a median into one of five fixed classes (NATIONAL_BREAKS, the same on
 *       every visit, so a shade always means the same range); statePaths() projects the Census state shapes
 *       (app/public/hero/geo.json, Alaska and Hawaii already placed as insets) to SVG paths with an Albers equal-area
 *       projection. No WebGL: the page draws plain SVG.
 * Why:  the national view of the motion study, rebuilt as a finished page (keyboard and tap readings, a table of every
 *       figure with its source, a legend with fixed breaks). Nothing is computed from the figures but their class.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { HeroBundle } from "./hero.ts";
import { formatCount, formatWhole } from "./stats.ts";
import type { Coverage, CoverageIndex, DataGrade } from "./coverage.ts";

/** Lower bounds of classes 1 to 4 (class 0 is everything below the first). Fixed: they do not follow the data. */
export const NATIONAL_BREAKS = [25_000, 50_000, 100_000, 250_000] as const;

export interface NationalClass { index: number; label: string }
export const NATIONAL_CLASSES: NationalClass[] = [
  { index: 0, label: `Under ${formatWhole(NATIONAL_BREAKS[0])}` },
  { index: 1, label: `${formatWhole(NATIONAL_BREAKS[0])} to ${formatWhole(NATIONAL_BREAKS[1] - 1)}` },
  { index: 2, label: `${formatWhole(NATIONAL_BREAKS[1])} to ${formatWhole(NATIONAL_BREAKS[2] - 1)}` },
  { index: 3, label: `${formatWhole(NATIONAL_BREAKS[2])} to ${formatWhole(NATIONAL_BREAKS[3] - 1)}` },
  { index: 4, label: `${formatWhole(NATIONAL_BREAKS[3])} or more` },
];

export function classOf(median: number): number {
  let k = 0;
  for (const b of NATIONAL_BREAKS) if (median >= b) k++;
  return k;
}

/** States with their own pages in the app (answers, chamber, map and state data) before the states rollout; pages that
 *  load bundles/index.json use its list instead (nationalRows' index argument, lib/coverage.ts statesWithPages). */
export const STATES_WITH_PAGES = ["PA", "NH", "IN", "KS", "OK"] as const;

export interface NationalRow {
  abbr: string; name: string; p10: number; p50: number; p90: number; cls: number;
  /** run file, run ID, JSON Pointer of the five-year total (the p10, p50 and p90 sit under it) */
  path: string; runId: string; pointer: string;
  /** lane oneid: the file's own ID when it is the committed copy of run runId (validation/run_ids.json) */
  copyRunId?: string; sha256: string; draws: number;
  hasPages: boolean;
  /** D-460 (states lane): the state's coverage label from bundles/index.json, or why it has none (not covered). */
  coverage?: Coverage | null; notCovered?: string | null;
  /** D-535: the state's A, B or C data grade from bundles/index.json (null when not covered). */
  grade?: DataGrade | null;
}

/** How a row names its run: a committed copy says so, so the file it points to and the ID it shows agree. */
export function runWords(r: { runId: string; copyRunId?: string }): string {
  return r.copyRunId ? `committed copy of run ${r.runId}` : `run ${r.runId}`;
}

export function nationalRows(h: HeroBundle, index?: CoverageIndex | null): NationalRow[] {
  return h.baselines.map((b) => {
    const r = h.runs[b.run];
    if (!r) throw new Error(`hero.json: no run record ${b.run} for ${b.abbr}`);
    return {
      abbr: b.abbr, name: b.name, p10: b.p10, p50: b.p50, p90: b.p90, cls: classOf(b.p50),
      path: r.path, runId: r.run_id, ...(r.copy_run_id ? { copyRunId: r.copy_run_id } : {}), pointer: b.pointer, sha256: r.sha256, draws: r.draws,
      hasPages: index ? index.states.some((s) => s.abbr === b.abbr) : (STATES_WITH_PAGES as readonly string[]).includes(b.abbr),
      ...(index ? { coverage: index.states.find((s) => s.abbr === b.abbr)?.coverage ?? null, grade: index.states.find((s) => s.abbr === b.abbr)?.grade ?? null, notCovered: index.not_covered?.find((s) => s.abbr === b.abbr)?.reason ?? null } : {}),
    };
  }).sort((a, b) => a.name.localeCompare(b.name));
}

/** "X to Y (median Z)" in the app's range wording (lib/stats.ts formatCount; a zero reads 0). */
export function rangeWords(r: { p10: number; p50: number; p90: number }): string {
  return `${formatCount(r.p10)} to ${formatCount(r.p90)} (median ${formatCount(r.p50)})`;
}

/** The years a five-year total covers, in words ("2027 to 2031"). */
export function yearsWords(years: number[]): string {
  return years.length ? `${years[0]} to ${years[years.length - 1]}` : "";
}

// ------------------------------------------------------------------ geometry

/** A shape smaller than this (square drawing units; Washington DC) also gets a round marker large enough to tap. */
export const SMALL_AREA = 10;

type Ring = number[][];
interface Feature { properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }
export interface StateShape { abbr: string; name: string; d: string; inset: boolean; cx: number; cy: number; area: number }

const RAD = Math.PI / 180;
/** Albers equal-area conic for the United States (standard parallels 29.5 and 45.5, centre 37.5 N, 96 W). */
export function albers(lon: number, lat: number): [number, number] {
  const p1 = 29.5 * RAD, p2 = 45.5 * RAD, p0 = 37.5 * RAD, l0 = -96 * RAD;
  const n = (Math.sin(p1) + Math.sin(p2)) / 2;
  const C = Math.cos(p1) ** 2 + 2 * n * Math.sin(p1);
  const rho = (p: number) => Math.sqrt(C - 2 * n * Math.sin(p)) / n;
  const th = n * (lon * RAD - l0);
  const r = rho(lat * RAD);
  return [r * Math.sin(th), rho(p0) - r * Math.cos(th)];
}

function polygonsOf(g: Feature["geometry"]): Ring[][] {
  if (g.type === "Polygon") return [g.coordinates as Ring[]];
  if (g.type === "MultiPolygon") return g.coordinates as Ring[][];
  return [];
}

/** State shapes as SVG paths in a width x height box (north up), with a label point (largest ring's centroid). */
export function statePaths(features: Feature[], width: number, height: number, pad = 8): StateShape[] {
  const proj = features.map((f) => polygonsOf(f.geometry).map((poly) => poly.map((ring) => ring.map(([x, y]) => albers(x!, y!)))));
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const polys of proj) for (const poly of polys) for (const ring of poly) for (const [x, y] of ring) {
    x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!);
  }
  const s = Math.min((width - 2 * pad) / (x1 - x0), (height - 2 * pad) / (y1 - y0));
  const ox = pad + ((width - 2 * pad) - s * (x1 - x0)) / 2, oy = pad + ((height - 2 * pad) - s * (y1 - y0)) / 2;
  const X = (x: number) => Math.round((ox + (x - x0) * s) * 10) / 10;
  const Y = (y: number) => Math.round((oy + (y1 - y) * s) * 10) / 10;
  return features.map((f, i) => {
    let d = "", best = { area: -1, cx: 0, cy: 0 }, total = 0;
    for (const poly of proj[i]!) for (const [k, ring] of poly.entries()) {
      const pts = ring.map(([x, y]) => [X(x!), Y(y!)] as const);
      d += `M${pts.map(([x, y]) => `${x},${y}`).join("L")}Z`;
      if (k !== 0) continue;
      let a = 0, cx = 0, cy = 0;
      for (let j = 0; j < pts.length; j++) {
        const [xa, ya] = pts[j]!, [xb, yb] = pts[(j + 1) % pts.length]!;
        const c = xa * yb - xb * ya; a += c; cx += (xa + xb) * c; cy += (ya + yb) * c;
      }
      const area = Math.abs(a / 2);
      total += area;
      if (area > best.area && a !== 0) best = { area, cx: cx / (3 * a), cy: cy / (3 * a) };
    }
    return { abbr: String(f.properties.abbr), name: String(f.properties.name), d, inset: !!f.properties.inset, cx: Math.round(best.cx * 10) / 10, cy: Math.round(best.cy * 10) / 10, area: total };
  });
}
