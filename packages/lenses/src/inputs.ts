/**
 * Lens inputs (LENSES-MOTOR-BUILD.md §4): the only way the lenses read Glassbox results.
 *
 * What:   loadInputs() reads a published model run file and, where they exist, the law package's reach, loophole and
 *         durability outputs; each is validated against this package's schema in schemas/ and hashed. It returns the
 *         validated documents and an input record (schemas/lens-inputs.schema.json) that labels each lens's basis:
 *         Rules "limited" when the law package has no reach or loophole output for the state; Money and Builder
 *         "interim basis" while the developer-choice layer (turbocharger) is not adopted.
 * Why:    The lenses never import model or law code and never write to their outputs; they read documents through
 *         documented schemas, so either side can change without breaking the other silently, and no model number moves.
 * Masked: for a state on the no-inspection list (D-157, masked-states.json) the state is read from the file's bytes before
 *         it is parsed; the record carries the file hash only and the view is "pass_fail_only".
 * State:  a law-package output is refused unless its home jurisdiction (law_inputs[0]) is the run's state.
 * Inputs: file paths. Output: { record, run, law }. Throws on a document that does not match its schema.
 */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { validate, type Schema } from "./jsonschema.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));

export const PACKAGE_VERSION: string = readJson(join(PKG, "package.json")).version;
// D-284: tests point this at a fixture list (tests/fixtures/masked-states.json); production never sets the variable.
export const MASKED_STATES: string[] = (readJson(process.env.GLASSBOX_NO_INSPECTION_FILE || join(PKG, "masked-states.json")).states as { fips: string }[]).map((s) => s.fips);
export const STATE_ABBR: Record<string, string> = readJson(join(PKG, "states.json")).states;
export const SCHEMAS = {
  run: readJson(join(PKG, "schemas/run-file.schema.json")) as Schema,
  lawReach: readJson(join(PKG, "schemas/law-reach.schema.json")) as Schema,
  lawLoopholes: readJson(join(PKG, "schemas/law-loopholes.schema.json")) as Schema,
  lawDurability: readJson(join(PKG, "schemas/law-durability.schema.json")) as Schema,
  inputs: readJson(join(PKG, "schemas/lens-inputs.schema.json")) as Schema,
  marketStock: readJson(join(PKG, "schemas/market-stock.schema.json")) as Schema,
};

export const INTERIM_NOTE = "Money and Builder: interim basis (the developer-choice layer is not adopted; the model's value-gap and pro forma outputs are used).";
export const LIMITED_NOTE = "Rules: limited (the law package has no reach or loophole output for this state; only the run's own fields are used).";
export const MASKED_NOTE = "No-inspection state (D-157): no result value is read; every lens shows pass/fail only until the rule is lifted.";

export interface Source { path: string; sha256: string; law_package_version?: string }
export interface LensInputRecord {
  schema_version: 1; kind: "glassbox.lens_inputs"; lenses_package_version: string;
  state_fips: string; run_id?: string; model_code_sha256?: string; masked: boolean; view: "full" | "pass_fail_only";
  sources: { run: Source; law_reach: Source | null; law_loopholes: Source | null; law_durability: Source | null; turbo: null };
  basis: { rules: "full" | "limited"; site: "full"; market: "full"; money: "interim basis"; builder: "interim basis" };
  notes: string[];
}
export interface LawDocs { reach: Record<string, unknown> | null; loopholes: Record<string, unknown> | null; durability: Record<string, unknown> | null }
export interface LensInputs { record: LensInputRecord; run: Record<string, unknown> | null; law: LawDocs }
export interface InputPaths { run: string; lawReach?: string | null; lawLoopholes?: string | null; lawDurability?: string | null; root?: string }

function load(path: string, schema: Schema, what: string, root: string): { doc: Record<string, unknown>; source: Source } {
  const bytes = readFileSync(path);
  const doc = JSON.parse(bytes.toString("utf8")) as Record<string, unknown>;
  const errs = validate(schema, doc);
  if (errs.length) throw new Error(`${what} ${path} does not match ${String(schema["$id"])}: ${errs.slice(0, 5).join("; ")}`);
  const abs = resolve(path);
  const source: Source = { path: relative(root, abs), sha256: createHash("sha256").update(bytes).digest("hex") };
  if (typeof doc["law_package_version"] === "string") source.law_package_version = doc["law_package_version"] as string;
  return { doc, source };
}

function maskedRecord(fips: string, bytes: Buffer, path: string, root: string): LensInputs {
  // D-157: only the state code and the file's hash are kept.
  const record: LensInputRecord = { schema_version: 1, kind: "glassbox.lens_inputs", lenses_package_version: PACKAGE_VERSION, state_fips: fips, masked: true, view: "pass_fail_only",
    sources: { run: { path: relative(root, resolve(path)), sha256: createHash("sha256").update(bytes).digest("hex") }, law_reach: null, law_loopholes: null, law_durability: null, turbo: null },
    basis: { rules: "limited", site: "full", market: "full", money: "interim basis", builder: "interim basis" }, notes: [MASKED_NOTE] };
  const errs = validate(SCHEMAS.inputs, record);
  if (errs.length) throw new Error(`input record does not match its schema: ${errs.join("; ")}`);
  return { record, run: null, law: { reach: null, loopholes: null, durability: null } };
}

/** Reads and validates the inputs of one lens review. A masked state's run values never leave this function. */
export function loadInputs(p: InputPaths): LensInputs {
  const root = resolve(p.root ?? join(PKG, "../.."));
  const bytes = readFileSync(p.run);
  // A masked state is recognised from any "state_fips" in the bytes, before the file is parsed (D-157): a masked code
  // anywhere in the file marks it masked (a nested one can only mark a file masked wrongly, which errs safe).
  const masked = [...bytes.toString("utf8").matchAll(/"state_fips"\s*:\s*"(\d{2})"/g)].map((m) => m[1]!).find((f) => MASKED_STATES.includes(f));
  if (masked) return maskedRecord(masked, bytes, p.run, root);
  const fips = String((JSON.parse(bytes.toString("utf8")) as { state_fips?: unknown }).state_fips ?? "");
  if (!/^\d{2}$/.test(fips)) throw new Error(`run file ${p.run}: state_fips missing or not a FIPS code`);
  if (MASKED_STATES.includes(fips)) return maskedRecord(fips, bytes, p.run, root);
  const basis = { rules: "full" as "full" | "limited", site: "full" as const, market: "full" as const, money: "interim basis" as const, builder: "interim basis" as const };
  const run = load(p.run, SCHEMAS.run, "run file", root);
  const abbr = STATE_ABBR[fips];
  const opt = (path: string | null | undefined, schema: Schema, what: string) => {
    if (!path) return null;
    const got = load(path, schema, what, root);
    const home = (got.doc["law_inputs"] as { jurisdiction: string }[])[0]!.jurisdiction;
    if (home !== abbr) throw new Error(`${what} ${path} is for ${home}, not the run's state ${abbr ?? fips}`);
    return got;
  };
  const reach = opt(p.lawReach, SCHEMAS.lawReach, "law reach output");
  const loopholes = opt(p.lawLoopholes, SCHEMAS.lawLoopholes, "law loophole output");
  const durability = opt(p.lawDurability, SCHEMAS.lawDurability, "law durability output");
  const notes: string[] = [];
  if (!reach && !loopholes) { basis.rules = "limited"; notes.push(LIMITED_NOTE); }
  notes.push(INTERIM_NOTE);
  const reproduce = run.doc["reproduce"] as { model_code_sha256: string };
  const record: LensInputRecord = { schema_version: 1, kind: "glassbox.lens_inputs", lenses_package_version: PACKAGE_VERSION, state_fips: fips,
    run_id: run.doc["run_id"] as string, model_code_sha256: reproduce.model_code_sha256, masked: false, view: "full",
    sources: { run: run.source, law_reach: reach?.source ?? null, law_loopholes: loopholes?.source ?? null, law_durability: durability?.source ?? null, turbo: null },
    basis, notes };
  const errs = validate(SCHEMAS.inputs, record);
  if (errs.length) throw new Error(`input record does not match its schema: ${errs.join("; ")}`);
  return { record, run: run.doc, law: { reach: reach?.doc ?? null, loopholes: loopholes?.doc ?? null, durability: durability?.doc ?? null } };
}
