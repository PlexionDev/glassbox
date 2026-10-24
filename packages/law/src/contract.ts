/**
 * The law package's one coupling to the forecasting model (LAW-MOTOR-BUILD.md §1.3), both directions.
 *
 * What:   law -> model: checks a lever-settings document against its schema and turns it into the arguments of the
 *         model's existing public command line (`node cli/run.ts --state <fips> [--set id=value ...] [--<option> v]`).
 *         model -> law: reads the run file that command writes (outputs/run_<fips>.json, a public output) into a
 *         run-bundle reference (run ID, model version, results) and checks it against its schema. States under the
 *         no-inspection rule (D-157) get a hash in place of their results. With no run, the impact text reads
 *         "impact not computed".
 * Why:    Neither package imports the other's code; the documents are the whole interface, so the law package can
 *         change while the model is frozen, and runs with no model present.
 * Inputs: parsed JSON documents; the schemas and pinned files under packages/law/. Output: plain values. No network.
 */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { validate, type Schema } from "./jsonschema.ts";

const PKG = new URL("../", import.meta.url);
const readJson = (rel: string): unknown => JSON.parse(readFileSync(new URL(rel, PKG), "utf8"));

export const LEVER_SETTINGS_SCHEMA = readJson("schemas/lever-settings.schema.json") as Schema;
export const RUN_BUNDLE_SCHEMA = readJson("schemas/run-bundle-ref.schema.json") as Schema;
export const PACKAGE_VERSION = (readJson("package.json") as { version: string }).version;
/** D-222: model limits the impact appendix states, by starter-bill kind; pinned with the model version (model-limits.json). */
export const MODEL_LIMITS = readJson("model-limits.json") as Record<string, { text: string; limits: Record<string, string | null>; headline_caution?: string; alternative_estimate?: Record<string, string> } | string>;
export const MODEL_PIN = readJson("model-pin.json") as { model_code_sha256: string; cli_run_sha256: string; assumptions_versions: string[]; integration_commit: string; tested: string; model_package_version: string };
/** Pinned copy of validation/no_inspection.json's state list (D-157); the contract test keeps the two equal. */
// D-284: tests point this at a fixture list (tests/fixtures/masked-states.json); production never sets the variable.
const MASKED_LIST = (process.env.GLASSBOX_NO_INSPECTION_FILE ? JSON.parse(readFileSync(process.env.GLASSBOX_NO_INSPECTION_FILE, "utf8"))
  : readJson("masked-states.json")) as { states: { fips: string; abbr: string }[] };
export const MASKED_STATES = MASKED_LIST.states.map((s) => s.fips);
export const MASKED_ABBR = MASKED_LIST.states.map((s) => s.abbr);
export const IMPACT_NOT_COMPUTED = "impact not computed";

/** The scenario options of cli/run.ts a lever-settings document may set, in the order they are passed. */
export const MODEL_OPTIONS = Object.keys(
  ((LEVER_SETTINGS_SCHEMA["properties"] as Record<string, Schema>)["model_inputs"]!["properties"] as Record<string, Schema>)["options"]!["properties"] as object,
);

export interface LeverSettings {
  schema_version: 1;
  kind: "glassbox.lever_settings";
  law_package_version: string;
  jurisdiction: { state_fips: string; name: string };
  source?: { kind: "bill" | "manual"; bill?: string; session?: string; printers_number?: number; snapshot_date: string };
  provisions: { id: string; lever: string; mapping: "set" | "option" | "default" | "structural" | "not_modeled"; description?: string; bias?: "over" | "under" | "unknown"; reason?: string; citation?: string }[];
  model_inputs: { set: { id: string; value: number | string }[]; options: Record<string, string> };
  model_pin?: { model_code_sha256: string; integration_commit?: string };
  law_inputs?: LawInput[];
}

export interface Range { p10: number; p50: number; p90: number }
/** D-205: one district's increment for a scenario, with the JSON Pointers into the run file that hold its values (R14 anchors). */
export interface DistrictRow { chamber: "lower" | "upper"; district: string; reached: boolean; homes_added_five_year: Range | null;
  balance_current_law: Range | null; balance_with: Range | null; pointer: string }
export interface RunBundleRef {
  schema_version: 1;
  kind: "glassbox.run_bundle_ref";
  run_id: string;
  model_version: { model_code_sha256: string; assumptions_versions: string[] };
  state_fips: string;
  command: string;
  lever_settings_sha256?: string;
  results:
    | { masked: false; baseline_five_year_total: Range; scenarios: { scenario: string; five_year_total: Range }[]; excluded_places?: string[];
        districts?: { scenario: string; rows: DistrictRow[] }[] }
    | { masked: true; decision: "D-157"; results_sha256: string };
}

/** Schema errors plus the rules a schema cannot state (empty = valid). */
export function checkLeverSettings(doc: unknown): string[] {
  const errs = validate(LEVER_SETTINGS_SCHEMA, doc);
  if (errs.length) return errs;
  const d = doc as LeverSettings;
  for (const p of d.provisions) {
    if (p.mapping === "not_modeled" && (!p.bias || !p.reason)) errs.push(`provision ${p.id}: not_modeled needs bias and reason (§4e)`);
  }
  const ids = d.model_inputs.set.map((s) => s.id);
  for (const id of new Set(ids)) if (ids.filter((x) => x === id).length > 1) errs.push(`--set ${id} given twice`);
  for (const s of d.model_inputs.set) if (!/^[A-Za-z0-9_.+-]+$/.test(String(s.value))) errs.push(`--set ${s.id}: value must be a plain number or token (letters, digits, _ . + -)`);
  if (d.provisions.some((p) => p.mapping === "set") && d.model_inputs.set.length === 0) errs.push("a provision maps to set but model_inputs.set is empty");
  if (d.provisions.some((p) => p.mapping === "option") && Object.keys(d.model_inputs.options).length === 0) errs.push("a provision maps to option but model_inputs.options is empty");
  return errs;
}

/** Arguments for `node cli/run.ts` (deterministic order: state, sets in document order, options in MODEL_OPTIONS order). */
export function toModelArgs(doc: LeverSettings): string[] {
  const errs = checkLeverSettings(doc);
  if (errs.length) throw new Error(`lever-settings document invalid:\n  ${errs.join("\n  ")}`);
  const args = ["--state", doc.jurisdiction.state_fips];
  for (const s of doc.model_inputs.set) args.push("--set", `${s.id}=${s.value}`);
  for (const k of MODEL_OPTIONS) if (doc.model_inputs.options[k] !== undefined) args.push(`--${k}`, doc.model_inputs.options[k]!);
  return args;
}

export const toModelCommand = (doc: LeverSettings): string => ["node", "cli/run.ts", ...toModelArgs(doc)].join(" ");

/** The law snapshots an output was built from (D-201): each loaded snapshot's jurisdiction, date and the SHA-256 of
 *  its canonical JSON, stamped on every output so a reader can tell which corpus produced it. */
export interface LawInput { jurisdiction: string; snapshot_date: string; snapshot_sha256: string }
const inputsCache = new WeakMap<object, LawInput>();
export function lawInputs(snaps: { jurisdiction: { abbr: string }; snapshot_date: string }[]): LawInput[] {
  return snaps.map((s) => {
    let v = inputsCache.get(s);
    if (!v) { v = { jurisdiction: s.jurisdiction.abbr, snapshot_date: s.snapshot_date, snapshot_sha256: canonicalSha256(s) }; inputsCache.set(s, v); }
    return v;
  });
}
/** One line naming the law inputs, for an HTML or Word output. */
export const lawInputsLine = (li: LawInput[]) => `Law inputs: ${li.map((x) => `${x.jurisdiction} ${x.snapshot_date} (${x.snapshot_sha256.slice(0, 12)})`).join("; ")}.`;

/** SHA-256 of a document's canonical JSON (keys sorted), to link a run bundle to the settings that produced it. */
export function canonicalSha256(doc: unknown): string {
  const canon = (x: unknown): unknown => Array.isArray(x) ? x.map(canon)
    : x && typeof x === "object" ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, canon((x as Record<string, unknown>)[k])])) : x;
  return createHash("sha256").update(JSON.stringify(canon(doc))).digest("hex");
}

const rng = (r: unknown, where: string): Range => {
  const o = r as Partial<Range> | undefined;
  if (!o || typeof o.p10 !== "number" || typeof o.p50 !== "number" || typeof o.p90 !== "number") throw new Error(`run file: ${where} has no p10/p50/p90`);
  return { p10: o.p10, p50: o.p50, p90: o.p90 };
};

/** Run-bundle reference from a cli/run.ts run file. Masked states (D-157): results become a hash, never values. */
export function runBundleFromRunFile(run: Record<string, unknown>, leverSettings?: LeverSettings): RunBundleRef {
  const rep = run["reproduce"] as { command?: string; model_code_sha256?: string; assumptions_versions?: string[] } | undefined;
  const state = String(run["state_fips"] ?? "");
  if (!rep?.command || !rep.model_code_sha256) throw new Error("run file: reproduce.command and reproduce.model_code_sha256 are required");
  let results: RunBundleRef["results"];
  const scenarios: { scenario: string; five_year_total: Range }[] = [];
  if (MASKED_STATES.includes(state)) {
    const body = JSON.stringify({ baseline: run["baseline"], scenarios: run["scenarios"] });
    results = { masked: true, decision: "D-157", results_sha256: createHash("sha256").update(body).digest("hex") };
  } else {
    for (const s of (run["scenarios"] ?? []) as { scenario: string; increment_vs_baseline?: { five_year_total?: unknown } }[]) {
      scenarios.push({ scenario: s.scenario, five_year_total: rng(s.increment_vs_baseline?.five_year_total, `scenario ${s.scenario}`) });
    }
    // Optional scenario blocks a flag adds (e.g. adu_all_types_scenario, approval_clock_scenario), in key order.
    for (const k of Object.keys(run).filter((k) => k.endsWith("_scenario")).sort()) {
      const t = (run[k] as { increment_vs_baseline?: { five_year_total?: unknown } } | null)?.increment_vs_baseline?.five_year_total;
      if (t) scenarios.push({ scenario: k, five_year_total: rng(t, k) });
    }
    const ex = run["excluded_places"] as { places?: string[] } | undefined; // "<place>:<county>" codes
    // D-205: per-district increments (run file district_increments), every scenario, both chambers, with their pointers.
    const di = run["district_increments"] as { scenarios?: string[]; lower?: any[]; upper?: any[] } | undefined;
    const districts = di?.scenarios ? di.scenarios.map((sc) => ({ scenario: sc, rows: (["lower", "upper"] as const).flatMap((ch) => (di[ch] ?? []).map((d: any, i: number): DistrictRow => {
      const h = d.homes_added_five_year?.[sc] ?? { reached: false, homes_added_five_year: null };
      const b = d.balance_2027_2031;
      return { chamber: ch, district: String(d.district), reached: !!h.reached, homes_added_five_year: h.homes_added_five_year ? rng(h.homes_added_five_year, `district ${ch} ${d.district}`) : null,
        balance_current_law: b?.current_law ? rng(b.current_law, "balance") : null, balance_with: b?.[sc] ? rng(b[sc], "balance") : null, pointer: `/district_increments/${ch}/${i}` };
    })) })) : undefined;
    results = { masked: false, baseline_five_year_total: rng((run["baseline"] as { five_year_total?: unknown } | undefined)?.five_year_total, "baseline"), scenarios,
      ...(ex?.places ? { excluded_places: ex.places.map(String) } : {}), ...(districts ? { districts } : {}) };
  }
  const ref: RunBundleRef = {
    schema_version: 1, kind: "glassbox.run_bundle_ref", run_id: String(run["run_id"]),
    model_version: { model_code_sha256: rep.model_code_sha256, assumptions_versions: rep.assumptions_versions ?? [] },
    state_fips: state, command: rep.command,
    ...(leverSettings ? { lever_settings_sha256: canonicalSha256(leverSettings) } : {}),
    results,
  };
  const errs = validate(RUN_BUNDLE_SCHEMA, ref);
  if (errs.length) throw new Error(`run-bundle reference invalid:\n  ${errs.join("\n  ")}`);
  assertMaskRespected(ref);
  return ref;
}

/** A bundle for a D-157 state must carry a hash, never values, and its command must name its own state. */
export function assertMaskRespected(bundle: RunBundleRef): void {
  if (MASKED_STATES.includes(bundle.state_fips) && !bundle.results.masked) throw new Error(`run bundle for state ${bundle.state_fips} carries results: refused under the no-inspection rule (D-157)`);
  const m = /--state (\d{2})\b/.exec(bundle.command);
  if (!m || m[1] !== bundle.state_fips) throw new Error(`run bundle: command names state ${m?.[1] ?? "none"}, state_fips is ${bundle.state_fips}`);
}

const fmt = (n: number) => Math.round(n).toLocaleString("en-US");

/** Plain-text impact section: "impact not computed" without a run; otherwise ranges, run ID and model version. */
export function impactSection(bundle: RunBundleRef | null | undefined): string[] {
  if (!bundle) return [`Impact: ${IMPACT_NOT_COMPUTED}.`];
  const errs = validate(RUN_BUNDLE_SCHEMA, bundle);
  if (errs.length) throw new Error(`run-bundle reference invalid:\n  ${errs.join("\n  ")}`);
  assertMaskRespected(bundle);
  // A run may list more assumption files (a flag adds its own); every pinned version must be among them.
  const sameAssumptions = MODEL_PIN.assumptions_versions.every((v) => bundle.model_version.assumptions_versions.includes(v));
  const head = `Run ${bundle.run_id}, model code ${bundle.model_version.model_code_sha256}, assumptions ${bundle.model_version.assumptions_versions.join(", ") || "not listed"}`
    + (bundle.model_version.model_code_sha256 === MODEL_PIN.model_code_sha256 ? "" : ` (model code differs from the version this package was tested against, ${MODEL_PIN.model_code_sha256})`)
    + (sameAssumptions ? "" : ` (assumption versions differ from those this package was tested against: ${MODEL_PIN.assumptions_versions.join(", ")})`);
  if (bundle.results.masked) return [head, "Impact: withheld under the no-inspection rule (D-157); results hash " + bundle.results.results_sha256.slice(0, 12) + "."];
  const r = bundle.results;
  return [head,
    `Baseline, five years, relative to current law: ${fmt(r.baseline_five_year_total.p50)} homes (80% range ${fmt(r.baseline_five_year_total.p10)} to ${fmt(r.baseline_five_year_total.p90)}).`,
    ...r.scenarios.map((s) => `${s.scenario}: ${fmt(s.five_year_total.p50)} more homes than the baseline (80% range ${fmt(s.five_year_total.p10)} to ${fmt(s.five_year_total.p90)}).`),
    `Reproduce: ${bundle.command}`];
}
