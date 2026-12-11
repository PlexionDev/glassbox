/**
 * Front lane (Paul, 2026-12-10: "all states need counties/house/senate districts not just the states we have").
 * The map's Counties, House districts and Senate districts tabs for any state, loaded on demand when that state is
 * chosen: one file per state, so the United States view stays light.
 *
 * The file is the states lane's contract, bundles/<st>/map.json (docs/MAP-FILE.md, app/lib/mapfile.ts): checked with
 * parseMapFile and turned into GeoJSON with layerGeoJSON. Its coordinates are true longitude and latitude, so Alaska
 * and Hawaii are moved into the national map's insets here, with the same transform hero/geo.json was drawn with
 * (pipeline/hero_geo.py). A layer the file lists under "missing" carries its reason, shown in place of the tab. A
 * state whose file is not on the site gets null, and the map hides the tabs it has no shapes for ("not yet for this
 * state"). An older file of plain GeoJSON levels is still read.
 */
import { MissingFileError, fetchReader } from "../../../lib/loader.ts";
import type { Level } from "../../../lib/hero.ts";
import { MAP_SCHEMA, layerGeoJSON, parseMapFile, type LayerId } from "../../../lib/mapfile.ts";

/** The per-state file, relative to bundles/<st>/. Change here when the states lane's contract lands. */
export const STATE_MAP_FILE = "map.json";

type Geom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
export type MapFeature = { type: "Feature"; geometry: Geom; properties: { id: string; name: string } };
export type MapLayer = { type: "FeatureCollection"; features: MapFeature[] };
export type StateLayers = Record<Level, MapLayer | null> & { missing?: Partial<Record<Level, string>> };

/** The national map's inset for a state, keyed by FIPS (hero/geo.json "insets"). */
export type Inset = { source_anchor: number[]; target: number[]; scale: number[] };

/** One point into its inset (pipeline/hero_geo.py _inset): the Aleutians across the antimeridian are brought west. */
export function insetPoint([lon, lat]: [number, number], i: Inset): [number, number] {
  const x = lon > 0 ? lon - 360 : lon;
  return [i.target[0]! + (x - i.source_anchor[0]!) * i.scale[0]!, i.target[1]! + (lat - i.source_anchor[1]!) * i.scale[1]!];
}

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

/** The levels in a state's map file. Nebraska's single chamber may be named "legislative"; it fills the Senate slot.
 *  insets: hero/geo.json's insets (by FIPS), applied to Alaska and Hawaii. */
export function parseStateMap(abbr: string, raw: unknown, insets?: Record<string, Inset>): StateLayers {
  const r = (raw ?? {}) as Record<string, unknown>;
  if (r.schema === MAP_SCHEMA) return fromContract(abbr, raw, insets);
  const lv = ((r.levels ?? r.layers ?? r) as Record<string, unknown>) ?? {};
  const out: StateLayers = { counties: layerOf(lv.counties ?? lv.county), house: layerOf(lv.house), senate: layerOf(lv.senate) };
  if (UNICAMERAL.has(abbr)) { out.senate = out.senate ?? out.house ?? layerOf(lv.legislative ?? lv.legislature); out.house = null; }
  if (NO_DISTRICTS.has(abbr)) { out.house = null; out.senate = null; }
  return out;
}

/** The states lane's map file (schema glassbox-map/1): shapes and names per layer, the reasons for missing layers. */
function fromContract(abbr: string, raw: unknown, insets?: Record<string, Inset>): StateLayers {
  const m = parseMapFile(raw);
  const inset = insets?.[m.fips];
  const out: StateLayers = { counties: null, house: null, senate: null, missing: {} };
  for (const id of ["counties", "house", "senate"] as LayerId[]) {
    const g = layerGeoJSON(m, id, "current");
    if (m.missing[id]) out.missing![id] = m.missing[id];
    if (!g) continue;
    out[id] = { type: "FeatureCollection", features: g.features.map((f) => ({ type: "Feature", properties: { id: f.properties.id, name: f.properties.name },
      geometry: { type: "MultiPolygon", coordinates: inset ? f.geometry.coordinates.map((p) => p.map((r) => r.map((pt) => insetPoint(pt, inset)))) : f.geometry.coordinates } })) };
  }
  if (UNICAMERAL.has(abbr)) { out.senate = out.senate ?? out.house; out.house = null; delete out.missing!.senate; }
  if (NO_DISTRICTS.has(abbr)) { out.house = null; out.senate = null; }
  return out;
}

/** The chosen state's layers, or null when its file is not on the site yet (or cannot be read). */
export async function loadStateMap(abbr: string, base: string, insets?: Record<string, Inset>): Promise<StateLayers | null> {
  try {
    return parseStateMap(abbr, await fetchReader(`${base}bundles/${abbr.toLowerCase()}`).json(STATE_MAP_FILE), insets);
  } catch (e) {
    if (!(e instanceof MissingFileError)) console.warn(`The map file for ${abbr} could not be read.`);
    return null;
  }
}
