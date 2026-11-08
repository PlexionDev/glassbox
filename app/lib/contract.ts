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
  /** Chamber the bill was introduced in (absent for a generic reform benchmark, which no chamber introduced). */
  chamber_of_origin?: Chamber;
  label: string;
  /** When the figures are another scenario's, the label saying so (e.g. HB 2186 shown with the ADU benchmark). */
  stand_in?: string;
  /** What is counted, e.g. "Homes likely to be permitted in five years". */
  measure: string;
  unit: string;
  /** Run this scenario's numbers come from, when it differs from the manifest's run (bill overlays). */
  run_id?: string;
  /** Exact command that reproduces that run. */
  command?: string;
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
  /** Long-range context per district (E-094). Optional; the district panel shows its note where it applies. */
  long_range?: string;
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
  /** D-241: the within-county district split every run of this bundle carries (district_increments.allocation_uncertainty.experiment); absent = none. */
  allocation_experiment?: string;
  /** D-246, D-271: measures shown as "not assessed" with the reason, never as a value. */
  not_assessed?: { measure: string; reason: string }[];
  /** D-336: a labelled range layer of the runs behind the bundle and the label shown with every range (absent since D-345). */
  ranges?: { decision: string; label: string; sum_note?: string };
  /** D-271: paired differences per district (choice a minus choice b, draw by draw); figures in draws.differences[id]. */
  differences?: DifferenceDef[];
}

export interface DifferenceDef {
  id: string;
  /** Scenario ids of the two sides (a minus b). */
  a: string;
  b: string;
  label: string;
  run_ids: string[];
  method: string;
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

/** D-205: one district's figures for one scenario beyond its range, read from the run file's district_increments. */
export interface DistrictDetail {
  /** False where the bill reaches no home in the district (e.g. SB 1346 in Philadelphia): no range is shown. */
  reached: boolean;
  /** For an all-ADU-types headline: the detached ADUs alone, as their own line. */
  detached?: Summary | null;
  /** JSON Pointer into the run file holding this district's row (the source of every figure here). */
  source: string;
}

export interface SummariesFile {
  mode: "summaries";
  state_total?: Record<string, Summary>;
  districts: Partial<Record<Chamber, DistrictSummaries>>;
  /** D-205: the run's own per-draw check that each chamber's districts add to the state total (district_increments). */
  per_draw_check?: { run_id: string; passed: boolean; source: string };
  /** D-205: chamber -> district -> scenario -> detail. */
  detail?: Partial<Record<Chamber, Record<string, Record<string, DistrictDetail>>>>;
  /** D-271: difference id -> chamber -> district -> paired-difference summary (may be negative). */
  differences?: Record<string, Partial<Record<Chamber, Record<string, Summary>>>>;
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

/** Exact label of the long-range block (E-094); the loader refuses a file with any other label. */
export const LONG_RANGE_LABEL = "long-range context, outside the 5-year horizon";

/** One district's long-range result (from the run's long_range_context block, baseline, central release speed). */
export interface LongRangeDistrict {
  status: string;
  first_likely_surplus_year: number | null;
  /** The "short-term shortage, possible long-term surplus" note, or null where the rule does not fire. */
  note: string | null;
  /** Scenario id -> the same note under that reform, where it fires. */
  notes_with_reform?: Record<string, string> | null;
}

export interface LongRangeFile {
  label: string;
  experiment: string;
  /** Run the notes come from (same run as the draws in a real bundle). */
  run_id: string;
  districts: Partial<Record<Chamber, Record<string, LongRangeDistrict>>>;
}

export interface Bundle {
  manifest: Manifest;
  draws: DrawsFile | SummariesFile;
  districts: DistrictRow[];
  crosswalk: CrosswalkRow[];
  geometry: GeoFeatureCollection | null;
  /** Long-range context per district (E-094), or null when the bundle has none. */
  longRange: LongRangeFile | null;
  /** Non-fatal findings (missing optional files, unrecognised columns, ...). */
  warnings: string[];
}

/** One scenario's numbers for one district. */
export interface DistrictScenarioStat extends Summary {
  district: string;
  chamber: Chamber;
  scenario: string;
}
