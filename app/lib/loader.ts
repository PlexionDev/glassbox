/**
 * Loader and validator for a frozen-run bundle.
 *
 * What: reads manifest.json, the draws file and the optional district,
 *       crosswalk and geometry files through an injected reader, checks them,
 *       and returns a Bundle.
 * Why:  the app must refuse a bundle whose numbers do not add up
 *       (CLAUDE.md section 8: district totals sum to the state in every draw).
 * Inputs: a BundleReader (browser fetch, or the file system in tests).
 * Errors: throws BundleError with a code; non-fatal findings go to warnings.
 *
 * Tolerance: the district and crosswalk tables are still being built, so
 * column names are matched through alias lists, extra columns are ignored,
 * and missing optional files or columns become warnings, not errors.
 */
import {
  CHAMBERS,
  SUPPORTED_SCHEMA_MAJOR,
  type Bundle,
  type Chamber,
  type CrosswalkRow,
  type DistrictRow,
  type DrawsFile,
  type GeoFeatureCollection,
  type Manifest,
  type ScenarioDef,
  type Summary,
  type SummariesFile,
} from "./contract.ts";

export type BundleErrorCode =
  | "manifest_invalid"
  | "schema_unsupported"
  | "draws_invalid"
  | "total_mismatch"
  | "missing_series"
  | "table_invalid"
  | "read_failed";

export class BundleError extends Error {
  code: BundleErrorCode;
  constructor(code: BundleErrorCode, message: string) {
    super(message);
    this.name = "BundleError";
    this.code = code;
  }
}

export type Row = Record<string, unknown>;

export interface BundleReader {
  json(path: string): Promise<unknown>;
  /** Optional: Parquet reader (DuckDB-WASM in the browser). */
  parquet?(path: string): Promise<Row[]>;
}

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === "string" && v.length > 0;
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** Relative-plus-absolute tolerance for floating-point sums. */
export const SUM_TOLERANCE = 1e-6;

export function parseManifest(raw: unknown): Manifest {
  const fail = (m: string): never => {
    throw new BundleError("manifest_invalid", `manifest: ${m}`);
  };
  if (!isObj(raw)) return fail("not an object");
  for (const k of ["schema_version", "run_id", "model_version", "freeze_tag", "created", "state", "state_fips"] as const) {
    if (!isStr(raw[k])) fail(`"${k}" must be a non-empty string`);
  }
  if (typeof raw.fixture !== "boolean") fail('"fixture" must be true or false');
  const major = Number(String(raw.schema_version).split(".")[0]);
  if (!Number.isInteger(major)) fail(`schema_version "${String(raw.schema_version)}" is not major.minor`);
  if (major !== SUPPORTED_SCHEMA_MAJOR) {
    throw new BundleError("schema_unsupported", `schema major ${major} is not supported (expected ${SUPPORTED_SCHEMA_MAJOR})`);
  }
  const draws = raw.draws;
  if (draws !== null && !(Number.isInteger(draws) && (draws as number) > 0)) fail('"draws" must be a positive integer or null');
  if (!Array.isArray(raw.scenarios) || raw.scenarios.length === 0) fail('"scenarios" must be a non-empty array');
  const ids = new Set<string>();
  const scenarios: ScenarioDef[] = (raw.scenarios as unknown[]).map((s, i) => {
    if (!isObj(s)) return fail(`scenarios[${i}] is not an object`);
    for (const k of ["id", "bill", "label", "measure", "unit"] as const) if (!isStr(s[k])) fail(`scenarios[${i}].${k} missing`);
    if (!CHAMBERS.includes(s.chamber_of_origin as Chamber)) fail(`scenarios[${i}].chamber_of_origin must be house or senate`);
    if (ids.has(s.id as string)) fail(`duplicate scenario id "${String(s.id)}"`);
    ids.add(s.id as string);
    return s as unknown as ScenarioDef;
  });
  if (!isObj(raw.files) || !isStr(raw.files.draws)) fail('"files.draws" is required');
  const files = raw.files as Record<string, unknown>;
  for (const k of ["districts", "crosswalk", "geometry"]) if (files[k] !== undefined && !isStr(files[k])) fail(`files.${k} must be a string`);
  return { ...(raw as unknown as Manifest), scenarios, draws: draws as number | null };
}

function checkSummary(s: unknown, where: string): Summary {
  if (!isObj(s) || !isNum(s.p10) || !isNum(s.p50) || !isNum(s.p90)) {
    throw new BundleError("draws_invalid", `${where}: needs numeric p10, p50, p90`);
  }
  if (!(s.p10 <= s.p50 && s.p50 <= s.p90)) throw new BundleError("draws_invalid", `${where}: p10 <= p50 <= p90 violated`);
  return s as unknown as Summary;
}

/**
 * Validate the draws file against the manifest. In draws mode this enforces
 * that district draws add up to the state total in every draw, per chamber
 * and scenario. Returns warnings.
 */
export function validateDraws(m: Manifest, raw: unknown): { draws: DrawsFile | SummariesFile; warnings: string[] } {
  const warnings: string[] = [];
  const bad = (msg: string): never => {
    throw new BundleError("draws_invalid", `draws: ${msg}`);
  };
  if (!isObj(raw) || !isObj(raw.districts)) return bad("needs a districts object");
  const scenarioIds = m.scenarios.map((s) => s.id);

  if (raw.mode === "summaries") {
    for (const ch of CHAMBERS) {
      const byD = (raw.districts as Record<string, unknown>)[ch];
      if (byD === undefined) continue;
      if (!isObj(byD)) return bad(`districts.${ch} must be an object`);
      for (const [d, per] of Object.entries(byD)) {
        if (!isObj(per)) return bad(`districts.${ch}.${d} must be an object`);
        for (const sid of scenarioIds) {
          if (per[sid] === undefined) throw new BundleError("missing_series", `${ch} district ${d} has no summary for ${sid}`);
          checkSummary(per[sid], `${ch}/${d}/${sid}`);
        }
      }
    }
    if (isObj(raw.state_total)) for (const [sid, s] of Object.entries(raw.state_total)) checkSummary(s, `state_total/${sid}`);
    warnings.push("summaries only: district totals cannot be checked against the state total draw by draw");
    return { draws: raw as unknown as SummariesFile, warnings };
  }

  if (raw.mode !== "draws") return bad('"mode" must be "draws" or "summaries"');
  if (m.draws === null) return bad('manifest has draws: null but the file is in "draws" mode');
  if (!isObj(raw.state_total)) return bad("needs state_total");
  const n = m.draws;
  const series = (v: unknown, where: string): number[] => {
    if (!Array.isArray(v)) throw new BundleError("missing_series", `${where}: missing series`);
    if (v.length !== n) bad(`${where}: ${v.length} draws, manifest says ${n}`);
    if (!v.every(isNum)) bad(`${where}: non-numeric or non-finite draw`);
    return v as number[];
  };
  const total: Record<string, number[]> = {};
  for (const sid of scenarioIds) total[sid] = series((raw.state_total as Record<string, unknown>)[sid], `state_total/${sid}`);

  let chambersSeen = 0;
  for (const ch of CHAMBERS) {
    const byD = (raw.districts as Record<string, unknown>)[ch];
    if (byD === undefined) continue;
    if (!isObj(byD) || Object.keys(byD).length === 0) return bad(`districts.${ch} must be a non-empty object`);
    chambersSeen++;
    const sums: Record<string, number[]> = Object.fromEntries(scenarioIds.map((s) => [s, new Array<number>(n).fill(0)]));
    for (const [d, per] of Object.entries(byD)) {
      if (!isObj(per)) return bad(`districts.${ch}.${d} must be an object`);
      for (const sid of scenarioIds) {
        const s = series(per[sid], `${ch}/${d}/${sid}`);
        const acc = sums[sid] as number[];
        for (let i = 0; i < n; i++) acc[i] = (acc[i] as number) + (s[i] as number);
      }
    }
    for (const sid of scenarioIds) {
      const acc = sums[sid] as number[];
      const t = total[sid] as number[];
      for (let i = 0; i < n; i++) {
        const diff = Math.abs((acc[i] as number) - (t[i] as number));
        if (diff > SUM_TOLERANCE * Math.max(1, Math.abs(t[i] as number))) {
          throw new BundleError(
            "total_mismatch",
            `${ch} districts sum to ${acc[i]} but the state total is ${t[i]} in draw ${i} of ${sid}`,
          );
        }
      }
    }
  }
  if (chambersSeen === 0) return bad("no chamber has any districts");
  return { draws: raw as unknown as DrawsFile, warnings };
}

// ---- tolerant table normalisation ------------------------------------------

const ALIASES = {
  district: ["district", "district_id", "districtid", "dist", "district_code", "geoid"],
  chamber: ["chamber", "house", "legislative_chamber", "body", "sldtype"],
  target_geography: ["target_geography", "target_geo", "target", "geography", "source_geography", "geo_level", "tract_or_county"],
  pop_share: ["pop_share", "population_share", "pop_weight", "share", "weight", "population_weight"],
  weight_method: ["weight_method", "method", "weighting", "weight_type", "weights"],
  name: ["name", "district_name", "label"],
  population: ["population", "pop", "total_population", "pop_total"],
} as const;

const norm = (k: string): string => k.toLowerCase().replace(/[^a-z0-9_]/g, "_");

function pick(row: Row, field: keyof typeof ALIASES): unknown {
  const byNorm = new Map(Object.keys(row).map((k) => [norm(k), k]));
  for (const a of ALIASES[field]) {
    const k = byNorm.get(a);
    if (k !== undefined && row[k] !== null && row[k] !== undefined) return row[k];
  }
  return undefined;
}

export function normaliseChamber(v: unknown): Chamber | null {
  const s = String(v ?? "").trim().toLowerCase();
  if (["house", "h", "lower", "sldl", "state house", "hd"].includes(s)) return "house";
  if (["senate", "s", "upper", "sldu", "state senate", "sd"].includes(s)) return "senate";
  return null;
}

export function normaliseDistrictRows(rows: Row[], warnings: string[]): DistrictRow[] {
  const out: DistrictRow[] = [];
  let skipped = 0;
  for (const r of rows) {
    const d = pick(r, "district");
    const ch = normaliseChamber(pick(r, "chamber"));
    if (d === undefined || ch === null) {
      skipped++;
      continue;
    }
    const pop = pick(r, "population");
    out.push({
      district: String(d),
      chamber: ch,
      name: String(pick(r, "name") ?? `${ch === "house" ? "House" : "Senate"} district ${String(d)}`),
      population: isNum(pop) ? pop : null,
    });
  }
  if (skipped > 0) warnings.push(`district table: ${skipped} row(s) skipped (no district id or unknown chamber)`);
  return out;
}

export function normaliseCrosswalkRows(rows: Row[], warnings: string[]): CrosswalkRow[] {
  const out: CrosswalkRow[] = [];
  let skipped = 0;
  let noMethod = 0;
  for (const r of rows) {
    const d = pick(r, "district");
    const ch = normaliseChamber(pick(r, "chamber"));
    const g = pick(r, "target_geography");
    const share = Number(pick(r, "pop_share"));
    if (d === undefined || ch === null || g === undefined || !Number.isFinite(share)) {
      skipped++;
      continue;
    }
    const wm = pick(r, "weight_method");
    if (wm === undefined) noMethod++;
    out.push({ district: String(d), chamber: ch, target_geography: String(g), pop_share: share, weight_method: wm === undefined ? "unspecified" : String(wm) });
  }
  if (skipped > 0) warnings.push(`crosswalk: ${skipped} row(s) skipped (missing district, chamber, geography or share)`);
  if (noMethod > 0) warnings.push(`crosswalk: ${noMethod} row(s) have no weight method column`);
  for (const r of out) {
    if (r.pop_share < 0 || r.pop_share > 1 + 1e-9) {
      throw new BundleError("table_invalid", `crosswalk: population share ${r.pop_share} outside [0, 1] (${r.chamber} ${r.district}, ${r.target_geography})`);
    }
  }
  // Shares from one target geography into one chamber's districts should add to 1.
  const sums = new Map<string, number>();
  for (const r of out) sums.set(`${r.chamber}|${r.target_geography}`, (sums.get(`${r.chamber}|${r.target_geography}`) ?? 0) + r.pop_share);
  const off = [...sums.entries()].filter(([, s]) => Math.abs(s - 1) > 1e-6);
  if (off.length > 0) warnings.push(`crosswalk: ${off.length} target geography/chamber pair(s) have population shares that do not add to 1 (first: ${off[0]?.[0]})`);
  return out;
}

async function readTable(reader: BundleReader, path: string, what: string, warnings: string[]): Promise<Row[] | null> {
  try {
    if (path.toLowerCase().endsWith(".parquet")) {
      if (!reader.parquet) {
        warnings.push(`${what}: ${path} is Parquet but this reader cannot open Parquet; table skipped`);
        return null;
      }
      return await reader.parquet(path);
    }
    const j = await reader.json(path);
    const rows = Array.isArray(j) ? j : isObj(j) && Array.isArray(j.rows) ? j.rows : null;
    if (rows === null) throw new BundleError("table_invalid", `${what}: ${path} must be an array of rows or {rows: [...]}`);
    return rows as Row[];
  } catch (e) {
    if (e instanceof BundleError) throw e;
    warnings.push(`${what}: could not read ${path} (${e instanceof Error ? e.message : String(e)}); table skipped`);
    return null;
  }
}

/** Load and validate a bundle. `manifestPath` defaults to "manifest.json". */
export async function loadBundle(reader: BundleReader, manifestPath = "manifest.json"): Promise<Bundle> {
  let rawManifest: unknown;
  try {
    rawManifest = await reader.json(manifestPath);
  } catch (e) {
    throw new BundleError("read_failed", `cannot read ${manifestPath}: ${e instanceof Error ? e.message : String(e)}`);
  }
  const manifest = parseManifest(rawManifest);
  let rawDraws: unknown;
  try {
    rawDraws = await reader.json(manifest.files.draws);
  } catch (e) {
    throw new BundleError("read_failed", `cannot read ${manifest.files.draws}: ${e instanceof Error ? e.message : String(e)}`);
  }
  const { draws, warnings } = validateDraws(manifest, rawDraws);

  let districts: DistrictRow[] = [];
  if (manifest.files.districts) {
    const rows = await readTable(reader, manifest.files.districts, "district table", warnings);
    if (rows) districts = normaliseDistrictRows(rows, warnings);
  } else warnings.push("no district table in the manifest; names come from district ids");

  let crosswalk: CrosswalkRow[] = [];
  if (manifest.files.crosswalk) {
    const rows = await readTable(reader, manifest.files.crosswalk, "crosswalk", warnings);
    if (rows) crosswalk = normaliseCrosswalkRows(rows, warnings);
  } else warnings.push("no crosswalk in the manifest");

  let geometry: GeoFeatureCollection | null = null;
  if (manifest.files.geometry) {
    try {
      const g = await reader.json(manifest.files.geometry);
      if (!isObj(g) || g.type !== "FeatureCollection" || !Array.isArray(g.features)) {
        throw new BundleError("table_invalid", "geometry must be a GeoJSON FeatureCollection");
      }
      geometry = g as unknown as GeoFeatureCollection;
    } catch (e) {
      if (e instanceof BundleError) throw e;
      warnings.push(`geometry: could not read ${manifest.files.geometry}; map unavailable`);
    }
  } else warnings.push("no geometry in the manifest; map unavailable");

  return { manifest, draws, districts, crosswalk, geometry, warnings };
}

/** Reader over a base URL using fetch (browser). */
export function fetchReader(baseUrl: string): BundleReader {
  return {
    async json(path) {
      const res = await fetch(`${baseUrl.replace(/\/$/, "")}/${path}`);
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      return res.json();
    },
  };
}
