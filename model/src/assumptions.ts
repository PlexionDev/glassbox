/**
 * Assumption files: types and validation.
 *
 * What:   The shape of assumptions/*.yaml and a validator that lists every
 *         problem (missing source, bad distribution, value outside its range).
 * Why:    Parameters live only in YAML, each with a source and rationale
 *         (CLAUDE.md §10); a bad file must fail loudly, not silently change
 *         results. Pure: callers parse the YAML and pass the object in.
 */

import type { Distribution } from "./rng.ts";

export interface Parameter {
  id: string;
  label: string;
  value: number;
  distribution: Distribution;
  units: string;
  source: string;
  citation: string;
  rationale: string;
  last_reviewed: string;
  /**
   * How the value is supported: "sourced" (stated by the cited source),
   * "derived" (our arithmetic on sourced figures), "judgment" (no public
   * source found — always on the sensitivity panel), "rule" (fixed by the
   * challenge or a statute), or "setting" (a condition the user chooses, such
   * as the interest-rate path).
   */
  evidence?: "sourced" | "derived" | "judgment" | "rule" | "setting";
}

export interface AssumptionFile {
  version: string;
  parameters: Parameter[];
}

const TEXT_FIELDS = ["id", "label", "units", "source", "citation", "rationale"] as const;

export function validateAssumptions(file: unknown, name = "assumptions"): string[] {
  const errors: string[] = [];
  const f = file as Partial<AssumptionFile> | null;
  if (!f || typeof f.version !== "string") errors.push(`${name}: missing 'version'`);
  if (!f || !Array.isArray(f.parameters)) return [...errors, `${name}: missing 'parameters' list`];
  const seen = new Set<string>();
  for (const p of f.parameters as Partial<Parameter>[]) {
    const where = `${name}:${p.id ?? "?"}`;
    for (const k of TEXT_FIELDS) {
      if (typeof p[k] !== "string" || p[k] === "") errors.push(`${where}: missing '${k}'`);
    }
    if (typeof p.value !== "number" || !Number.isFinite(p.value)) errors.push(`${where}: 'value' must be a number`);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(p.last_reviewed ?? ""))) {
      errors.push(`${where}: 'last_reviewed' must be YYYY-MM-DD`);
    }
    if (p.id) {
      if (seen.has(p.id)) errors.push(`${where}: duplicate id`);
      seen.add(p.id);
    }
    if (p.evidence !== undefined && !["sourced", "derived", "judgment", "rule", "setting"].includes(p.evidence)) {
      errors.push(`${where}: evidence must be sourced, derived, judgment, rule or setting`);
    }
    errors.push(...validateDistribution(p.distribution, p.value, where));
  }
  return errors;
}

function validateDistribution(d: Distribution | undefined, value: number | undefined, where: string): string[] {
  if (!d || typeof d !== "object") return [`${where}: missing 'distribution'`];
  const v = value ?? NaN;
  switch (d.type) {
    case "fixed":
      return [];
    case "uniform":
      if (!(d.min < d.max)) return [`${where}: uniform needs min < max`];
      return v >= d.min && v <= d.max ? [] : [`${where}: value ${v} outside [${d.min}, ${d.max}]`];
    case "lognormal":
      if (!(d.median > 0 && d.sdlog > 0)) return [`${where}: lognormal needs median > 0 and sdlog > 0`];
      return v === d.median ? [] : [`${where}: value ${v} must equal the lognormal median ${d.median}`];
    case "triangular":
      if (!(d.min <= d.mode && d.mode <= d.max && d.min < d.max)) return [`${where}: triangular needs min ≤ mode ≤ max`];
      return v >= d.min && v <= d.max ? [] : [`${where}: value ${v} outside [${d.min}, ${d.max}]`];
    case "normal":
      return d.sd > 0 ? [] : [`${where}: normal needs sd > 0`];
    case "two_piece_uniform":
      if (!(d.min <= d.median && d.median <= d.max && d.min < d.max)) return [`${where}: two_piece_uniform needs min ≤ median ≤ max and min < max`];
      return v === d.median ? [] : [`${where}: value ${v} must equal the two-piece uniform's median ${d.median}`];
    default:
      return [`${where}: unknown distribution type '${(d as { type: string }).type}'`];
  }
}

/** Look up a parameter; throws if absent so a typo cannot silently use a default. */
export function param(file: AssumptionFile, id: string): Parameter {
  const p = file.parameters.find((x) => x.id === id);
  if (!p) throw new Error(`assumption '${id}' not found in ${file.version}`);
  return p;
}
