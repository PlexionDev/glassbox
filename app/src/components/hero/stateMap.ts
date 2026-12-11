/**
 * Front lane (Paul, 2026-12-10: "all states need counties/house/senate districts not just the states we have").
 * The map's Counties, House districts and Senate districts tabs for any state, loaded on demand when that state is
 * chosen: one file per state, so the United States view stays light.
 *
 * The per-state file is being defined by the states lane. Until its contract is committed this reader is pointed at
 * the expected path (STATE_MAP_FILE) and reads it tolerantly: each level is a GeoJSON FeatureCollection whose features
 * carry an id (id, geoid or district) and a name. A state whose file is not on the site gets null, and the map hides
 * the tabs it has no shapes for ("not yet for this state").
 */
import { MissingFileError, fetchReader } from "../../../lib/loader.ts";
import type { Level } from "../../../lib/hero.ts";

/** The per-state file, relative to bundles/<st>/. Change here when the states lane's contract lands. */
export const STATE_MAP_FILE = "map.json";

type Geom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
export type MapFeature = { type: "Feature"; geometry: Geom; properties: { id: string; name: string } };
export type MapLayer = { type: "FeatureCollection"; features: MapFeature[] };
export type StateLayers = Record<Level, MapLayer | null>;

/** Nebraska has one chamber, the Legislature; the District of Columbia has a council, not state districts. */
export const UNICAMERAL = new Set(["NE"]);
export const NO_DISTRICTS = new Set(["DC"]);

/** The tab name for a level in a state. */
export function levelTabLabel(abbr: string, level: Level, fallback: string): string {
  return UNICAMERAL.has(abbr) && level !== "counties" ? "Legislative districts" : fallback;
}

/** One level from the file: a FeatureCollection, or an object holding one under "shapes" / "geometry". */
function layerOf(raw: unknown): MapLayer | null {
  const r = raw as { type?: string; features?: unknown[]; shapes?: unknown; geometry?: unknown } | null | undefined;
  const fc = r && r.type === "FeatureCollection" ? r : r && typeof r === "object" ? ((r.shapes ?? r.geometry) as typeof r) : null;
  if (!fc || fc.type !== "FeatureCollection" || !Array.isArray(fc.features)) return null;
  const features: MapFeature[] = [];
  for (const f of fc.features as { geometry?: Geom; properties?: Record<string, unknown> }[]) {
    if (!f?.geometry || !/Polygon$/.test(f.geometry.type)) continue;
    const p = f.properties ?? {};
    const id = p.id ?? p.geoid ?? p.district ?? p.GEOID;
    if (id === undefined || id === null) continue;
    features.push({ type: "Feature", geometry: f.geometry, properties: { id: String(id), name: String(p.name ?? p.NAME ?? id) } });
  }
  return features.length ? { type: "FeatureCollection", features } : null;
}

/** The levels in a state's map file. Nebraska's single chamber may be named "legislative"; it fills the Senate slot. */
export function parseStateMap(abbr: string, raw: unknown): StateLayers {
  const r = (raw ?? {}) as Record<string, unknown>;
  const lv = ((r.levels ?? r.layers ?? r) as Record<string, unknown>) ?? {};
  const out: StateLayers = { counties: layerOf(lv.counties ?? lv.county), house: layerOf(lv.house), senate: layerOf(lv.senate) };
  if (UNICAMERAL.has(abbr)) { out.senate = out.senate ?? out.house ?? layerOf(lv.legislative ?? lv.legislature); out.house = null; }
  if (NO_DISTRICTS.has(abbr)) { out.house = null; out.senate = null; }
  return out;
}

/** The chosen state's layers, or null when its file is not on the site yet (or cannot be read). */
export async function loadStateMap(abbr: string): Promise<StateLayers | null> {
  try {
    return parseStateMap(abbr, await fetchReader(`${import.meta.env.BASE_URL}bundles/${abbr.toLowerCase()}`).json(STATE_MAP_FILE));
  } catch (e) {
    if (!(e instanceof MissingFileError)) console.warn(`The map file for ${abbr} could not be read.`);
    return null;
  }
}
