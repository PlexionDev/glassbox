/**
 * Data contract for a "frozen run" bundle read by the app.
 *
 * What: TypeScript types for the manifest, the scenario draws (or summaries),
 *       and the district and crosswalk tables.
 * Why:  the app shows numbers from one frozen run only (CLAUDE.md section 18:
 *       every number comes from one run ID). The bundle names that run, the
 *       model version and the freeze tag so the screen can say where each
 *       number came from.
 * Inputs/outputs: plain JSON-compatible values; no I/O here.
 *
 * The district and crosswalk tables are being built on branch phase4/districts
 * (columns: district, chamber, target geography, population share, weight
 * method). The loader normalises several spellings of those columns so the
 * app keeps working when the real files arrive; see loader.ts.
 */

export const SUPPORTED_SCHEMA_MAJOR = 0;

export type Chamber = "house" | "senate";
export const CHAMBERS: readonly Chamber[] = ["house", "senate"];

export interface ScenarioDef {
  /** Stable id used as the key in the draws file, e.g. "hb2186". */
  id: string;
  /** Official bill label, e.g. "HB 2186". */
  bill: string;
  /** Chamber the bill was introduced in. */
  chamber_of_origin: Chamber;
  label: string;
  /** What is counted, e.g. "Homes likely to be permitted in five years". */
  measure: string;
  unit: string;
}

export interface BundleFiles {
  /** Draws or summaries JSON. */
  draws: string;
  /** District table: JSON rows or Parquet. Optional. */
  districts?: string;
  /** Crosswalk table: JSON rows or Parquet. Optional. */
  crosswalk?: string;
  /** District polygons (GeoJSON). Optional; the map page needs it. */
  geometry?: string;
}

export interface Manifest {
  schema_version: string;
  /** True for the synthetic bundle under fixtures; the UI says so. */
  fixture: boolean;
  run_id: string;
  model_version: string;
  freeze_tag: string;
  created: string;
  state: string;
  state_fips: string;
  /** Number of draws per series; null when the bundle holds summaries only. */
  draws: number | null;
  scenarios: ScenarioDef[];
  files: BundleFiles;
  /** True only for a one-chamber legislature (Nebraska): then exactly one chamber is required. */
  unicameral?: boolean;
  /** Free-text note shown beside the numbers. */
  note?: string;
}

export interface Summary {
  p10: number;
  p50: number;
  p90: number;
}

export type DrawSeries = number[];

/** district id -> scenario id -> draws */
export type DistrictDraws = Record<string, Record<string, DrawSeries>>;
/** district id -> scenario id -> summary */
export type DistrictSummaries = Record<string, Record<string, Summary>>;

export interface DrawsFile {
  mode: "draws";
  /** scenario id -> one value per draw, state level. */
  state_total: Record<string, DrawSeries>;
  districts: Partial<Record<Chamber, DistrictDraws>>;
}

export interface SummariesFile {
  mode: "summaries";
  state_total?: Record<string, Summary>;
  districts: Partial<Record<Chamber, DistrictSummaries>>;
}

export interface DistrictRow {
  district: string;
  chamber: Chamber;
  name: string;
  population: number | null;
}

export interface CrosswalkRow {
  district: string;
  chamber: Chamber;
  target_geography: string;
  pop_share: number;
  weight_method: string;
}

export interface GeoFeature {
  type: "Feature";
  properties: { district: string; chamber: Chamber; [k: string]: unknown };
  geometry: { type: "Polygon" | "MultiPolygon"; coordinates: unknown };
}
export interface GeoFeatureCollection {
  type: "FeatureCollection";
  features: GeoFeature[];
}

export interface Bundle {
  manifest: Manifest;
  draws: DrawsFile | SummariesFile;
  districts: DistrictRow[];
  crosswalk: CrosswalkRow[];
  geometry: GeoFeatureCollection | null;
  /** Non-fatal findings (missing optional files, unrecognised columns, ...). */
  warnings: string[];
}

/** One scenario's numbers for one district. */
export interface DistrictScenarioStat extends Summary {
  district: string;
  chamber: Chamber;
  scenario: string;
}
