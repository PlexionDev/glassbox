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
import { plainDeep } from "./workspace.ts";
import {
  CHAMBERS,
  LONG_RANGE_LABEL,
  SUPPORTED_SCHEMA_MAJOR,
  type Bundle,
  type Chamber,
  type CrosswalkRow,
  type DistrictRow,
  type DrawsFile,
  type GeoFeatureCollection,
  type LongRangeFile,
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
  | "district_mismatch"
  | "table_invalid"
  | "read_failed"
  /** Front lane: the bundle's manifest is not on the site at all (a state without that page), not a broken bundle. */
  | "not_found";

export class BundleError extends Error {
  code: BundleErrorCode;
  constructor(code: BundleErrorCode, message: string) {
    super(message);
    this.name = "BundleError";
    this.code = code;
  }
}

/** Front lane: a file the site does not have. A static host answers a missing path with 404 or with its index page
 *  (HTML), so either one means "not here", never "corrupt". */
export class MissingFileError extends Error {
  constructor(path: string) {
    super(`${path} is not on this site`);
    this.name = "MissingFileError";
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
  if (raw.unicameral !== undefined && typeof raw.unicameral !== "boolean") fail('"unicameral" must be true or false');
  const draws = raw.draws;
  if (draws !== null && !(Number.isInteger(draws) && (draws as number) > 0)) fail('"draws" must be a positive integer or null');
  if (!Array.isArray(raw.scenarios) || raw.scenarios.length === 0) fail('"scenarios" must be a non-empty array');
  const ids = new Set<string>();
  const scenarios: ScenarioDef[] = (raw.scenarios as unknown[]).map((s, i) => {
    if (!isObj(s)) return fail(`scenarios[${i}] is not an object`);
    for (const k of ["id", "bill", "label", "measure", "unit"] as const) if (!isStr(s[k])) fail(`scenarios[${i}].${k} missing`);
    if (s.chamber_of_origin !== undefined && !CHAMBERS.includes(s.chamber_of_origin as Chamber)) fail(`scenarios[${i}].chamber_of_origin must be house or senate`);
    if (ids.has(s.id as string)) fail(`duplicate scenario id "${String(s.id)}"`);
    ids.add(s.id as string);
    return s as unknown as ScenarioDef;
  });
  if (!isObj(raw.files) || !isStr(raw.files.draws)) fail('"files.draws" is required');
  const files = raw.files as Record<string, unknown>;
  for (const k of ["districts", "crosswalk", "geometry", "long_range"]) if (files[k] !== undefined && !isStr(files[k])) fail(`files.${k} must be a string`);
  return { ...(raw as unknown as Manifest), scenarios, draws: draws as number | null };
}

function checkSummary(s: unknown, where: string, signed = false): Summary {
  if (!isObj(s) || !isNum(s.p10) || !isNum(s.p50) || !isNum(s.p90)) {
    throw new BundleError("draws_invalid", `${where}: needs numeric p10, p50, p90`);
  }
  if (!signed && s.p10 < 0) throw new BundleError("draws_invalid", `${where}: negative value`);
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

  const unknown = Object.keys(raw.districts as Record<string, unknown>).filter((k) => !(CHAMBERS as readonly string[]).includes(k));
  if (unknown.length > 0) return bad(`unknown chamber key(s) in districts: ${unknown.join(", ")}`);
  const chambersIn = CHAMBERS.filter((c) => (raw.districts as Record<string, unknown>)[c] !== undefined);
  const needChambers = (): void => {
    if (chambersIn.length === 0) bad("no chamber has any districts");
    if (m.unicameral) {
      if (chambersIn.length !== 1) bad("a unicameral bundle needs exactly one chamber");
    } else if (chambersIn.length !== CHAMBERS.length) {
      throw new BundleError("missing_series", `missing chamber: ${CHAMBERS.filter((c) => !chambersIn.includes(c)).join(", ")} (declare "unicameral": true for a one-chamber state)`);
    }
  };

  if (raw.mode === "summaries") {
    if (m.draws !== null) return bad('"summaries" mode needs manifest draws: null; this manifest has draws, so the draw-by-draw check cannot be skipped');
    if (!isObj(raw.state_total)) return bad("summaries mode still needs state_total");
    needChambers();
    for (const ch of chambersIn) {
      const byD = (raw.districts as Record<string, unknown>)[ch];
      if (!isObj(byD) || Object.keys(byD).length === 0) return bad(`districts.${ch} must be a non-empty object`);
      for (const [d, per] of Object.entries(byD)) {
        if (!isObj(per)) return bad(`districts.${ch}.${d} must be an object`);
        for (const sid of scenarioIds) {
          if (per[sid] === undefined) throw new BundleError("missing_series", `${ch} district ${d} has no summary for ${sid}`);
          checkSummary(per[sid], `${ch}/${d}/${sid}`);
        }
      }
    }
    for (const sid of scenarioIds) {
      if (!isObj(raw.state_total) || raw.state_total[sid] === undefined) throw new BundleError("missing_series", `state_total/${sid}: missing summary`);
      checkSummary(raw.state_total[sid], `state_total/${sid}`);
    }
    const pd = raw.per_draw_check as { passed?: unknown } | undefined;
    if (pd !== undefined && (!isObj(pd) || typeof pd.passed !== "boolean")) return bad("per_draw_check must be an object with a boolean passed");
    if (pd?.passed === false) return bad("per_draw_check failed: the run's districts do not add to the state total draw by draw");
    if (raw.detail !== undefined) {
      if (!isObj(raw.detail)) return bad("detail must be an object");
      for (const [ch, byD] of Object.entries(raw.detail)) for (const [d, per] of Object.entries(isObj(byD) ? byD : {})) for (const [sid, x] of Object.entries(isObj(per) ? per : {})) {
        if (!isObj(x) || typeof x.reached !== "boolean" || typeof x.source !== "string") return bad(`detail.${ch}.${d}.${sid} needs reached and source`);
        if (x.detached !== undefined && x.detached !== null) checkSummary(x.detached, `detail/${ch}/${d}/${sid}/detached`);
        // D-246, D-271: the shortage balance is not assessed; a bundle that carries it as a figure is refused
        for (const k of ["balance_current_law", "balance_with"]) if (x[k] !== undefined && x[k] !== null) return bad(`detail.${ch}.${d}.${sid}.${k}: the district shortage balance is not assessed (D-246) and cannot be shown as a figure`);
      }
    }
    // D-271: paired differences (one bill minus another), one summary per district in every chamber; may be negative
    const diffs = m.differences ?? [];
    const rawDiffs = raw.differences as Record<string, unknown> | undefined;
    for (const x of diffs) {
      const byCh = rawDiffs?.[x.id];
      if (!isObj(byCh)) throw new BundleError("missing_series", `differences/${x.id}: missing`);
      for (const ch of chambersIn) {
        const byD = byCh[ch];
        if (!isObj(byD)) throw new BundleError("missing_series", `differences/${x.id}/${ch}: missing`);
        for (const d of Object.keys((raw.districts as Record<string, Record<string, unknown>>)[ch]!)) {
          if (byD[d] === undefined) throw new BundleError("missing_series", `differences/${x.id}/${ch}/${d}: missing`);
          checkSummary(byD[d], `differences/${x.id}/${ch}/${d}`, true);
        }
      }
    }
    warnings.push(pd?.passed
      ? "summaries of the run's own district draws: the run checked that districts add to the state total in every draw"
      : "summaries only: district totals cannot be checked against the state total draw by draw");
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
    if (v.some((x) => (x as number) < 0)) bad(`${where}: negative draw (counts of homes cannot be negative)`);
    return v as number[];
  };
  const total: Record<string, number[]> = {};
  for (const sid of scenarioIds) total[sid] = series((raw.state_total as Record<string, unknown>)[sid], `state_total/${sid}`);

  needChambers();
  for (const ch of CHAMBERS) {
    const byD = (raw.districts as Record<string, unknown>)[ch];
    if (byD === undefined) continue;
    if (!isObj(byD) || Object.keys(byD).length === 0) return bad(`districts.${ch} must be a non-empty object`);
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

/** GeoJSON with chamber and district normalised to the values the checks and the map use. */
export function normaliseGeometry(g: GeoFeatureCollection): GeoFeatureCollection {
  return {
    ...g,
    features: g.features.map((f) => {
      const ch = normaliseChamber(f.properties?.chamber);
      const d = f.properties?.district;
      if (ch === null || d === undefined || d === null) {
        throw new BundleError("table_invalid", "geometry: every feature needs properties.district and a known properties.chamber");
      }
      return { ...f, properties: { ...f.properties, chamber: ch, district: String(d) } };
    }),
  };
}

/**
 * District ids in draws must match the district table and the geometry when
 * those are present: same chambers, same ids, no duplicates. Ids compare as
 * exact strings on purpose ("1" is not "01"): a silent mismatch would put a
 * number on the wrong district.
 */
function checkDistrictIds(draws: DrawsFile | SummariesFile, districts: DistrictRow[], geometry: GeoFeatureCollection | null, crosswalk: CrosswalkRow[]): void {
  const sources: { what: string; rows: { chamber: Chamber; district: string }[] }[] = [];
  if (districts.length > 0) sources.push({ what: "district table", rows: districts });
  if (geometry && geometry.features.length > 0) {
    sources.push({
      what: "geometry",
      rows: geometry.features.map((f) => ({ chamber: f.properties.chamber, district: f.properties.district })),
    });
  }
  // The crosswalk may list a district many times (once per target geography), but only districts that have draws.
  for (const r of crosswalk) {
    if (draws.districts[r.chamber]?.[r.district] === undefined) {
      throw new BundleError("district_mismatch", `crosswalk lists ${r.chamber} district ${r.district}, which has no draws`);
    }
  }
  for (const { what, rows } of sources) {
    for (const ch of CHAMBERS) {
      const byD = draws.districts[ch];
      const got = rows.filter((r) => r.chamber === ch).map((r) => r.district);
      if (byD === undefined) {
        if (got.length > 0) throw new BundleError("district_mismatch", `${what} lists ${ch} districts but the draws have none`);
        continue;
      }
      const want = new Set(Object.keys(byD));
      const gotSet = new Set(got);
      if (gotSet.size !== got.length) throw new BundleError("district_mismatch", `${what} (${ch}) lists a district more than once`);
      const missing = [...want].filter((x) => !gotSet.has(x));
      const extra = got.filter((x) => !want.has(x));
      if (missing.length || extra.length) {
        throw new BundleError("district_mismatch", `${what} (${ch}) does not match the draws: in draws only ${missing.join(",") || "none"}; in ${what} only ${extra.join(",") || "none"}`);
      }
    }
  }
}

/**
 * The optional long-range file (E-094): the exact label, known chambers, district ids that have draws, and a note that
 * is a string or null. A wrong label or an unknown district is an error: a note on the wrong district would mislead.
 */
export function validateLongRange(raw: unknown, draws: DrawsFile | SummariesFile, runId: string): LongRangeFile {
  const bad = (m: string): never => {
    throw new BundleError("table_invalid", `long-range file: ${m}`);
  };
  if (!isObj(raw)) return bad("not an object");
  if (raw.label !== LONG_RANGE_LABEL) bad(`label must be exactly "${LONG_RANGE_LABEL}"`);
  if (!isStr(raw.experiment) || !isStr(raw.run_id)) bad("needs experiment and run_id");
  if (raw.run_id !== runId) bad(`run_id ${String(raw.run_id)} is not the bundle's run ${runId} (every number comes from one run)`);
  if (!isObj(raw.districts)) return bad("needs a districts object");
  for (const [ch, byD] of Object.entries(raw.districts)) {
    if (!(CHAMBERS as readonly string[]).includes(ch)) bad(`unknown chamber ${ch}`);
    if (!isObj(byD)) return bad(`districts.${ch} must be an object`);
    for (const [d, v] of Object.entries(byD)) {
      if (draws.districts[ch as Chamber]?.[d] === undefined) throw new BundleError("district_mismatch", `long-range file lists ${ch} district ${d}, which has no draws`);
      if (!isObj(v) || !isStr(v.status) || !(v.note === null || isStr(v.note))) bad(`${ch}/${d}: needs status and a note (string or null)`);
      const y = (v as Record<string, unknown>).first_likely_surplus_year;
      if (!(y === null || (Number.isInteger(y) && (y as number) >= 2027 && (y as number) <= 2040))) bad(`${ch}/${d}: first_likely_surplus_year must be null or a year 2027 to 2040`);
      const nr = (v as Record<string, unknown>).notes_with_reform;
      if (!(nr === undefined || nr === null || (isObj(nr) && Object.values(nr).every(isStr)))) bad(`${ch}/${d}: notes_with_reform must be null or an object of text`);
    }
  }
  return raw as unknown as LongRangeFile;
}

/** Load and validate a bundle. `manifestPath` defaults to "manifest.json". */
export async function loadBundle(reader: BundleReader, manifestPath = "manifest.json"): Promise<Bundle> {
  let rawManifest: unknown;
  try {
    rawManifest = await reader.json(manifestPath);
  } catch (e) {
    if (e instanceof MissingFileError) throw new BundleError("not_found", `${manifestPath} is not on this site`);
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
    if (rows) {
      districts = normaliseDistrictRows(rows, warnings);
      if (rows.length > 0 && districts.length === 0) throw new BundleError("table_invalid", "district table: rows were supplied but none have a recognised district id and chamber");
    }
  } else warnings.push("no district table in the manifest; names come from district ids");

  let crosswalk: CrosswalkRow[] = [];
  if (manifest.files.crosswalk) {
    const rows = await readTable(reader, manifest.files.crosswalk, "crosswalk", warnings);
    if (rows) {
      crosswalk = normaliseCrosswalkRows(rows, warnings);
      if (rows.length > 0 && crosswalk.length === 0) throw new BundleError("table_invalid", "crosswalk: rows were supplied but none have a recognised district, chamber, geography and share");
    }
  } else warnings.push("no crosswalk in the manifest");

  let geometry: GeoFeatureCollection | null = null;
  if (manifest.files.geometry) {
    try {
      const g = await reader.json(manifest.files.geometry);
      if (!isObj(g) || g.type !== "FeatureCollection" || !Array.isArray(g.features)) {
        throw new BundleError("table_invalid", "geometry must be a GeoJSON FeatureCollection");
      }
      geometry = normaliseGeometry(g as unknown as GeoFeatureCollection);
    } catch (e) {
      if (e instanceof BundleError) throw e;
      warnings.push(`geometry: could not read ${manifest.files.geometry}; map unavailable`);
    }
  } else warnings.push("no geometry in the manifest; map unavailable");

  checkDistrictIds(draws, districts, geometry, crosswalk);

  let longRange: LongRangeFile | null = null;
  if (manifest.files.long_range) {
    let raw: unknown;
    try {
      raw = await reader.json(manifest.files.long_range);
    } catch (e) {
      warnings.push(`long-range file: could not read ${manifest.files.long_range} (${e instanceof Error ? e.message : String(e)}); notes unavailable`);
    }
    if (raw !== undefined) longRange = validateLongRange(raw, draws, manifest.run_id);
  }
  return { manifest, draws, districts, crosswalk, geometry, longRange, warnings };
}

/** Reader over a base URL using fetch (browser). */
export function fetchReader(baseUrl: string): BundleReader {
  return {
    async json(path) {
      const res = await fetch(`${baseUrl.replace(/\/$/, "")}/${path}`);
      if (res.status === 404) throw new MissingFileError(path);
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      const text = await res.text();
      // the host's index page served for a path it does not have: an HTML document, never a JSON file
      if (/^\s*</.test(text)) throw new MissingFileError(path);
      return plainDeep(JSON.parse(text)); // no en or em dash reaches the screen (D-366)
    },
  };
}
