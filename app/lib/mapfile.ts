/**
 * Per-state map file contract (D-460 (states lane)): app/public/bundles/<abbr>/map.json, one small file per state with
 * its Counties, House and Senate layers: simplified shapes plus each area's figures. Written by app/scripts/build-maps.ts;
 * read by the map pages. Full field list and units: docs/MAP-FILE.md.
 *
 * Figures are copied, never computed: each area's P10 / P50 / P90 is the run's own percentile of that area's draws
 * (counties: the run's county percentiles; districts: the run's district_increments and yearly district outputs,
 * D-205), never a sum of percentiles. Each layer names, per choice, the run array the figures come from (src), so a
 * check can compare every figure with its run file.
 *
 * Coordinates: longitude and latitude (degrees, not projected; Alaska and Hawaii not moved into insets), quantised to
 * integers at `scale` units per degree, each ring delta-encoded: [x0, y0, dx1, dy1, ...], the first point absolute and
 * each later one the difference from the one before; the ring closes back to its first point (not repeated).
 * Inputs/outputs: plain JSON values; no I/O.
 */

export const MAP_SCHEMA = "glassbox-map/1";
export type Triple = [number, number, number];
export type LayerId = "counties" | "house" | "senate";
export const LAYERS: LayerId[] = ["counties", "house", "senate"];

export interface MapFeature {
  /** County GEOID (5 digits) or district code as the run writes it ("001", "12A"). */
  id: string;
  name: string;
  /** polygons -> rings -> delta-encoded integer coordinates (see above). */
  polygons: number[][][];
  /** choice id -> [P10, P50, P90] in homes over the five years, or null (no figure: county not fitted). */
  fig: Record<string, Triple | null>;
}
export interface LayerSource {
  /** Run key in `runs`. */
  run: string;
  /** JSON Pointer of the run array holding the areas, the key field matched to feature id, and the path inside a row to {p10, p50, p90}. */
  array: string; key: string; field: string;
}
export interface MapLayer {
  label: string;
  /** Where the shapes come from, and their simplification. */
  shapes: string; tolerance_degrees: number;
  src: Record<string, LayerSource>;
  features: MapFeature[];
  note?: string;
}
export interface MapChoice { id: string; label: string; kind: "current" | "reform" | "bill"; scenario: string | null; measure: string }
export interface MapFile {
  schema: typeof MAP_SCHEMA;
  state: string; abbr: string; fips: string; created: string;
  years: number[]; economy: "typical"; unit: "homes";
  scale: number;
  choices: MapChoice[];
  runs: Record<string, { run_id: string; run_json_sha256: string; command: string }>;
  layers: Partial<Record<LayerId, MapLayer>>;
  /** A layer the state does not have, and why (DC has no legislature; Nebraska has one chamber; shapes not built). */
  missing: Partial<Record<LayerId, string>>;
  notes: string[];
}

/** Integer coordinates at `scale`, delta-encoded (ring closed implicitly). */
export function encodeRing(ring: number[][], scale: number): number[] {
  const out: number[] = [];
  let px = 0, py = 0;
  const pts = ring.length > 1 && ring[0]![0] === ring[ring.length - 1]![0] && ring[0]![1] === ring[ring.length - 1]![1] ? ring.slice(0, -1) : ring;
  pts.forEach(([x, y], i) => {
    const qx = Math.round(x! * scale), qy = Math.round(y! * scale);
    if (i > 0 && qx === px && qy === py) return;
    out.push(i === 0 ? qx : qx - px, i === 0 ? qy : qy - py);
    px = qx; py = qy;
  });
  return out;
}
/** Back to [lon, lat] pairs, closed (first point repeated at the end), for a GeoJSON ring. */
export function decodeRing(enc: number[], scale: number): [number, number][] {
  const out: [number, number][] = [];
  let x = 0, y = 0;
  for (let i = 0; i + 1 < enc.length; i += 2) { x += enc[i]!; y += enc[i + 1]!; out.push([x / scale, y / scale]); }
  if (out.length) out.push(out[0]!);
  return out;
}
/** A layer as a GeoJSON FeatureCollection with one choice's figures as properties p10, p50, p90 (null when none). */
export function layerGeoJSON(m: MapFile, layer: LayerId, choice: string) {
  const l = m.layers[layer];
  if (!l) return null;
  return { type: "FeatureCollection" as const, features: l.features.map((f) => {
    const q = f.fig[choice] ?? null;
    return { type: "Feature" as const, properties: { id: f.id, name: f.name, p10: q?.[0] ?? null, p50: q?.[1] ?? null, p90: q?.[2] ?? null },
      geometry: { type: "MultiPolygon" as const, coordinates: f.polygons.map((p) => p.map((r) => decodeRing(r, m.scale))) } };
  }) };
}

/** Schema check; throws on the first problem (the map shows nothing it cannot trust). */
export function parseMapFile(x: unknown): MapFile {
  const m = x as MapFile;
  const bad = (s: string): never => { throw new Error(`map.json: ${s}`); };
  if (!m || typeof m !== "object" || m.schema !== MAP_SCHEMA) bad(`schema must be ${MAP_SCHEMA}`);
  if (!/^\d{2}$/.test(m.fips) || !/^[A-Z]{2}$/.test(m.abbr)) bad("fips and abbr");
  if (!(m.scale > 0)) bad("scale");
  if (!Array.isArray(m.choices) || !m.choices.some((c) => c.id === "current")) bad("choices must include current");
  const ids = new Set(m.choices.map((c) => c.id));
  for (const k of Object.keys(m.layers ?? {})) if (!LAYERS.includes(k as LayerId)) bad(`unknown layer ${k}`);
  for (const k of LAYERS) if (!m.layers[k] && !m.missing?.[k]) bad(`layer ${k} is neither present nor explained in missing`);
  for (const [k, l] of Object.entries(m.layers) as [LayerId, MapLayer][]) {
    if (!l.features.length) bad(`${k}: no features`);
    for (const c of Object.keys(l.src)) if (!ids.has(c)) bad(`${k}: source for unknown choice ${c}`);
    for (const f of l.features) {
      if (!f.polygons.length || f.polygons.some((p) => !p.length || p.some((r) => r.length < 6 || r.length % 2 || r.some((v) => !Number.isInteger(v))))) bad(`${k} ${f.id}: bad polygons`);
      for (const [c, q] of Object.entries(f.fig)) {
        if (!ids.has(c)) bad(`${k} ${f.id}: figure for unknown choice ${c}`);
        if (q !== null && !(q.length === 3 && q.every((v) => Number.isInteger(v)) && q[0] <= q[1] && q[1] <= q[2])) bad(`${k} ${f.id} ${c}: not an ordered whole-number P10/P50/P90`);
      }
    }
  }
  return m;
}
