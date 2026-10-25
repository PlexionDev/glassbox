/**
 * Builds the workspace forecast extract (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3): app/public/bundles/pa/workspace.json.
 *
 * What: the current-law path and each library bill's added homes for Pennsylvania, its 67 counties and its 203 House and
 *       50 Senate districts, copied from the freeze-3 run files the committed PA answer bundle was built from
 *       (outputs/app-runs/pa-<run>/run_42.json). Every figure is a "cite": { run, ptr, q } with q the P10, P50 and P90
 *       found at JSON Pointer ptr of that run (a list of triples for a by-year series). What the runs carry:
 *         - state: current law by year (typical economy) and over five years under each economy; each bill's added homes
 *           by year (typical) and over five years under each economy, and the five-year total with the bill;
 *         - counties: current law by year and over five years (typical); each bill's added homes over five years
 *           (typical; expansion where the run marks the bill's increment as the same as typical);
 *         - districts: current law over five years and each bill's added homes over five years (typical, same rule).
 *       Anything else is absent (null) and the workspace shows "not available".
 * Guards: each run file's SHA-256 must equal the run_json_sha256 the committed answer bundle recorded for that run, and its
 *       model code hash the freeze-3 hash; the state bundle is read with the app's reader (parseAnswers); the
 *       no-inspection check runs on the result. The Rules Gate's number check (R14, tools/brief_check.py
 *       workspace_problems) re-checks every cite against its run when the run files are pointed to
 *       (GLASSBOX_FREEZE3_OUTPUTS) and the run records against the committed bundle always. No model is run.
 * Run:  node app/scripts/build-workspace.ts --outputs <freeze-3 outputs folder>   (default: outputs)
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseAnswers, type Economy } from "../lib/answers.ts";
import { assertNoMaskedBundles } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUT = join(ROOT, "app", "public", "bundles", "pa", "workspace.json");
const ECON: Economy[] = ["typical", "expansion", "downturn"];
export const WORKSPACE_BILLS = ["hb2186", "sb1346", "hb2185"] as const;

type Json = Record<string, unknown>;
type Q = [number, number, number];
export interface Cite { run: string; ptr: string; q: Q | Q[] }
export interface RunRecord { path: string; run_id: string; sha256: string; command: string }

export function pointer(doc: unknown, p: string): unknown {
  return p.split("/").slice(1).reduce<unknown>((o, k) => (o as Json | undefined)?.[k.replace(/~1/g, "/").replace(/~0/g, "~")], doc);
}
const triple = (v: unknown): Q => { const o = v as { p10: number; p50: number; p90: number }; return [o.p10, o.p50, o.p90]; };

export function buildWorkspace(outputsDir: string) {
  const outputs = isAbsolute(outputsDir) ? outputsDir : join(ROOT, outputsDir);
  const freezeHash = String((JSON.parse(readFileSync(join(ROOT, "validation/freeze_regeneration.json"), "utf8")) as Json).expected_model_code_sha256);
  const a = parseAnswers(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/answers.json"), "utf8")));
  const runs: Record<string, RunRecord> = {};
  const docs: Record<string, Json> = {};
  const open = (key: string) => {
    const ref = a.runs[key]!;
    const rel = `app-runs/pa-${key}/run_42.json`;
    const buf = readFileSync(join(outputs, rel));
    const sha = createHash("sha256").update(buf).digest("hex");
    if (sha !== ref.run_json_sha256) throw new Error(`${rel}: SHA-256 ${sha} is not the committed bundle's ${ref.run_json_sha256}`);
    const doc = JSON.parse(buf.toString("utf8")) as Json;
    if ((doc.reproduce as Json).model_code_sha256 !== freezeHash || doc.run_id !== ref.run_id) throw new Error(`${rel}: not the freeze-3 run ${ref.run_id}`);
    runs[key] = { path: rel, run_id: ref.run_id, sha256: sha, command: ref.command };
    docs[key] = doc;
    return doc;
  };
  const cite = (key: string, ptr: string): Cite | null => {
    const v = pointer(docs[key], ptr);
    if (v === undefined || v === null) return null;
    return { run: key, ptr, q: Array.isArray(v) ? v.map(triple) : triple(v) };
  };

  const cur = open("current");
  const years = cur.forecast_years as number[];
  const state: Json = {
    current: { by_year: cite("current", "/baseline/by_year"), five_year: Object.fromEntries(ECON.map((e) => [e, cite("current", `/economy_conditions/conditions/${e}/baseline_five_year`)])) },
    policy: {} as Json,
  };
  const counties: Record<string, Json> = {};
  ((cur.baseline as Json).counties as Json[]).forEach((c, i) => {
    counties[String(c.geoid)] = { name: c.name, current: { by_year: cite("current", `/baseline/counties/${i}/by_year`), five_year: cite("current", `/baseline/counties/${i}/five_year_total`) }, policy: {} };
  });
  const districts: Record<string, Record<string, Json>> = { house: {}, senate: {} };
  for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) {
    ((cur.district_increments as Json)[side] as Json[]).forEach((d, i) => {
      districts[ch]![String(d.district)] = { current: { five_year: cite("current", `/district_increments/${side}/${i}/baseline_homes_permitted_five_year`) }, policy: {} };
    });
  }
  for (const id of WORKSPACE_BILLS) {
    const c = a.choices.find((x) => x.id === id)!;
    const doc = open(c.run);
    const scen = c.scenario === "adu_all_types" ? "/adu_all_types_scenario" : `/scenarios/${(doc.scenarios as Json[]).findIndex((s) => s.scenario === c.scenario)}`;
    const same = (e: Economy) => e === "typical" || c.conditions[e]?.same_as_typical === true;
    (state.policy as Json)[id] = {
      added_by_year: cite(c.run, `${scen}/increment_vs_baseline/by_year`),
      added_five_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `/economy_conditions/conditions/${e}/increments_five_year/${c.scenario}`)])),
      with_policy_five_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `/economy_conditions/conditions/${e}/with_reform_five_year/${c.scenario}`)])),
    };
    const crow = (pointer(doc, `${scen}/counties`) as Json[]);
    crow.forEach((k, i) => {
      const ct = counties[String(k.geoid)];
      if (!ct) throw new Error(`${id}: county ${String(k.geoid)} not in the current-law run`);
      const q = cite(c.run, `${scen}/counties/${i}/five_year_total`);
      (ct.policy as Json)[id] = Object.fromEntries(ECON.map((e) => [e, same(e) ? q : null]));
    });
    for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) {
      ((doc.district_increments as Json)[side] as Json[]).forEach((d, i) => {
        const h = ((d.homes_added_five_year as Json)?.[c.scenario]) as { reached: boolean } | undefined;
        if (!h) return;
        const q = cite(c.run, `/district_increments/${side}/${i}/homes_added_five_year/${c.scenario}/homes_added_five_year`);
        (districts[ch]![String(d.district)]!.policy as Json)[id] = { reached: h.reached, ...Object.fromEntries(ECON.map((e) => [e, same(e) ? q : null])) };
      });
    }
  }
  // statewide checks against the committed bundle (the same figures through the app's reader)
  const st = state as { current: { five_year: Record<Economy, Cite | null> }; policy: Record<string, { added_five_year: Record<Economy, Cite | null> }> };
  for (const e of ECON) {
    const b = a.choices[0]!.conditions[e]!.baseline_five_year;
    const q = st.current.five_year[e]!.q as Q;
    if (q[0] !== b.p10 || q[1] !== b.p50 || q[2] !== b.p90) throw new Error(`current law ${e}: differs from the bundle`);
    for (const id of WORKSPACE_BILLS) {
      const c = a.choices.find((x) => x.id === id)!;
      const want = c.conditions[e]!.five_year;
      const got = st.policy[id]!.added_five_year[e]!.q as Q;
      if (got[0] !== want.p10 || got[1] !== want.p50 || got[2] !== want.p90) throw new Error(`${id} ${e}: added homes differ from the bundle`);
    }
  }
  return {
    schema_version: "0.1",
    about: "Workspace forecast extract (app/scripts/build-workspace.ts): cites { run, ptr, q } from the freeze-3 run files behind the committed PA answer bundle; null where a run carries no figure. No model was run.",
    freeze_tag: "model-freeze-3",
    model_code_sha256: freezeHash,
    forecast_years: years,
    runs, state, counties, districts,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const i = process.argv.indexOf("--outputs");
  const doc = buildWorkspace(i > 0 ? process.argv[i + 1]! : "outputs");
  writeFileSync(OUT, JSON.stringify(doc) + "\n");
  assertNoMaskedBundles(join(ROOT, "app", "public"), join(ROOT, "validation", "no_inspection.json"));
  console.log(`wrote app/public/bundles/pa/workspace.json: ${Object.keys(doc.counties).length} counties, ${Object.keys(doc.districts.house!).length} House, ${Object.keys(doc.districts.senate!).length} Senate districts; runs ${Object.values(doc.runs).map((r) => r.run_id).join(", ")}`);
}
