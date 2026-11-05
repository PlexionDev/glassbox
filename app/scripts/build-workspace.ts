/**
 * Builds the workspace forecast extract (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 and 3): app/public/bundles/pa/workspace.json.
 *
 * What: the current-law path and each library bill's added homes and line for Pennsylvania, its 67 counties and its 203
 *       House and 50 Senate districts, copied from the published runs the committed PA answer bundle was built from
 *       (model freeze 3 with the approved Phase B accounting, D-292), read from their D-318 reruns
 *       (outputs/yearly-check/pa-<run>/run_42.json, cli/yearly-check.ts): the same run IDs with one field added,
 *       yearly_outputs. Every figure is a "cite": { run, ptr, q } with q the P10, P50 and P90 found at JSON Pointer ptr
 *       of that run (a list of triples for a by-year series). What the runs carry:
 *         - state: current law, each bill's added homes and the line with the bill, by year (yearly_outputs, each
 *           economy) and over five years (each economy). The line's yearly range comes from the draws (per-draw
 *           difference, D-318), never from stacked medians;
 *         - counties and districts: the same by year and over five years for the typical economy (yearly_outputs);
 *           each county's eligible single-family lots (the run's eligible_lots, the funnel's official first stage);
 *           added homes over five years under expansion where the run marks the bill's increment as the same as typical.
 *       Anything else is absent (null) and the workspace shows "not available".
 * Guards: each run file with its trailing yearly_outputs field cut off must have the SHA-256 the committed answer bundle
 *       recorded (run_json_sha256), the run ID and model code hash it recorded, and a passing D-318 check block; every
 *       yearly five-year sum equals the published five-year figure it sits beside; the state bundle is read with the
 *       app's reader (parseAnswers); the no-inspection check runs on the result. The Rules Gate's number check (R14,
 *       tools/brief_check.py workspace_problems) re-checks every cite against its run when the run files are pointed to
 *       (GLASSBOX_FREEZE3_OUTPUTS) and the run records against the committed bundle always. No model is run.
 * Run:  node app/scripts/build-workspace.ts --outputs <outputs folder holding yearly-check/>   (default: outputs)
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
export interface RunRecord { path: string; run_id: string; sha256: string; file_sha256: string; command: string }
/** Where cli/yearly-check.ts writes the D-318 reruns of the bundle runs (same run IDs, the yearly_outputs field added). */
export const YEARLY_DIR = "yearly-check";
const YEARLY_TAIL = ',\n  "yearly_outputs": ';
/**
 * A D-318 run file is the published run file with one last top-level field, yearly_outputs, added (cli/run.ts writes
 * JSON.stringify(out, null, 2) + "\n"; validation/yearly/field_diff_d318.json: every other field byte-identical). Cutting
 * that field off gives the published file byte for byte, so its SHA-256 is checked against the committed bundle's record.
 */
export function baseOf(buf: Buffer): { base: Buffer; fileSha: string } {
  const t = buf.toString("utf8");
  const i = t.lastIndexOf(YEARLY_TAIL);
  if (i < 0 || !t.endsWith("\n}\n")) throw new Error("run file has no trailing yearly_outputs field");
  return { base: Buffer.from(t.slice(0, i) + "\n}\n", "utf8"), fileSha: createHash("sha256").update(buf).digest("hex") };
}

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
    const rel = `${YEARLY_DIR}/pa-${key}/run_42.json`;
    const buf = readFileSync(join(outputs, rel));
    const { base, fileSha } = baseOf(buf);
    const sha = createHash("sha256").update(base).digest("hex");
    if (sha !== ref.run_json_sha256) throw new Error(`${rel}: without yearly_outputs, SHA-256 ${sha} is not the committed bundle's ${ref.run_json_sha256}`);
    const doc = JSON.parse(buf.toString("utf8")) as Json;
    if ((doc.reproduce as Json).model_code_sha256 !== ref.model_code_sha256 || doc.run_id !== ref.run_id) throw new Error(`${rel}: not the published run ${ref.run_id}`);
    const y = doc.yearly_outputs as Json | undefined;
    if (!y || y.decision !== "D-318" || (y.checks as Json | undefined)?.pass !== true) throw new Error(`${rel}: no passing D-318 yearly_outputs block`);
    if (JSON.stringify(y.years) !== JSON.stringify(doc.forecast_years)) throw new Error(`${rel}: yearly_outputs years differ from forecast_years`);
    runs[key] = { path: rel, run_id: ref.run_id, sha256: sha, file_sha256: fileSha, command: ref.command };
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
  /** Two cites hold the same P10, P50 and P90 (a yearly field's five-year sum against the published five-year figure). */
  const same = (x: Cite | null, y: Cite | null, what: string) => {
    if (!x || !y || JSON.stringify(x.q) !== JSON.stringify(y.q)) throw new Error(`${what}: ${x?.ptr ?? "missing"} differs from ${y?.ptr ?? "missing"}`);
  };
  const Y = "/yearly_outputs";
  const econ = (e: Economy) => `${Y}/economies/conditions/${e}`;
  const state: Json = {
    current: {
      by_year: Object.fromEntries(ECON.map((e) => [e, cite("current", `${econ(e)}/current_law/by_year`)])),
      five_year: Object.fromEntries(ECON.map((e) => [e, cite("current", `/economy_conditions/conditions/${e}/baseline_five_year`)])),
    },
    policy: {} as Json,
  };
  for (const e of ECON) same(cite("current", `${econ(e)}/current_law/five_year_from_years`), (state.current as { five_year: Record<string, Cite | null> }).five_year[e]!, `current law ${e}`);
  same(cite("current", `${econ("typical")}/current_law/by_year`), cite("current", "/baseline/by_year"), "current law by year");
  const yc = pointer(cur, `${Y}/counties`) as Json[];
  const counties: Record<string, Json> = {};
  ((cur.baseline as Json).counties as Json[]).forEach((c, i) => {
    const j = yc.findIndex((r) => r.geoid === c.geoid);
    if (j < 0) throw new Error(`county ${String(c.geoid)}: no yearly row`);
    const five = cite("current", `/baseline/counties/${i}/five_year_total`);
    same(cite("current", `${Y}/counties/${j}/current_law/five_year_from_years`), five, `county ${String(c.geoid)} current law`);
    const e = ((cur.eligible_lots as Json).counties as Json[]).findIndex((r) => r.geoid === c.geoid);
    counties[String(c.geoid)] = {
      name: c.name,
      current: { by_year: cite("current", `${Y}/counties/${j}/current_law/by_year`), five_year: five },
      eligible_lots: e < 0 ? null : cite("current", `/eligible_lots/counties/${e}/eligible_lots`),
      policy: {},
    };
  });
  const districts: Record<string, Record<string, Json>> = { house: {}, senate: {} };
  for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) {
    const yd = pointer(cur, `${Y}/districts/${side}`) as Json[];
    ((cur.district_increments as Json)[side] as Json[]).forEach((d, i) => {
      const j = yd.findIndex((r) => r.district === d.district);
      if (j < 0) throw new Error(`${ch} district ${String(d.district)}: no yearly row`);
      const five = cite("current", `/district_increments/${side}/${i}/baseline_homes_permitted_five_year`);
      same(cite("current", `${Y}/districts/${side}/${j}/current_law/five_year_from_years`), five, `${ch} district ${String(d.district)} current law`);
      districts[ch]![String(d.district)] = { current: { by_year: cite("current", `${Y}/districts/${side}/${j}/current_law/by_year`), five_year: five }, policy: {} };
    });
  }
  for (const id of WORKSPACE_BILLS) {
    const c = a.choices.find((x) => x.id === id)!;
    const doc = open(c.run);
    const scen = c.scenario === "adu_all_types" ? "/adu_all_types_scenario" : `/scenarios/${(doc.scenarios as Json[]).findIndex((s) => s.scenario === c.scenario)}`;
    const ys = (e: Economy) => `${econ(e)}/scenarios/${c.scenario}`;
    const sameAsTypical = (e: Economy) => e === "typical" || c.conditions[e]?.same_as_typical === true;
    const st = {
      added_by_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `${ys(e)}/added_by_year`)])),
      with_policy_by_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `${ys(e)}/with_reform_by_year`)])),
      added_five_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `/economy_conditions/conditions/${e}/increments_five_year/${c.scenario}`)])),
      with_policy_five_year: Object.fromEntries(ECON.map((e) => [e, cite(c.run, `/economy_conditions/conditions/${e}/with_reform_five_year/${c.scenario}`)])),
    };
    for (const e of ECON) {
      same(cite(c.run, `${ys(e)}/added_five_year_from_years`), st.added_five_year[e]!, `${id} ${e} added`);
      same(cite(c.run, `${ys(e)}/with_reform_five_year_from_years`), st.with_policy_five_year[e]!, `${id} ${e} with the bill`);
      same(cite(c.run, `${econ(e)}/current_law/by_year`), cite("current", `${econ(e)}/current_law/by_year`), `${id} ${e}: the bill run's current path is the current-law run's`);
    }
    (state.policy as Json)[id] = st;
    const crow = (pointer(doc, `${scen}/counties`) as Json[]);
    const ycb = pointer(doc, `${Y}/counties`) as Json[];
    crow.forEach((k, i) => {
      const ct = counties[String(k.geoid)];
      if (!ct) throw new Error(`${id}: county ${String(k.geoid)} not in the current-law run`);
      const q = cite(c.run, `${scen}/counties/${i}/five_year_total`);
      const j = ycb.findIndex((r) => r.geoid === k.geoid);
      const yp = `${Y}/counties/${j}/scenarios/${c.scenario}`;
      if (j < 0 || pointer(doc, yp) === undefined) throw new Error(`${id}: county ${String(k.geoid)} has no yearly row`);
      same(cite(c.run, `${yp}/added_five_year_from_years`), q, `${id} county ${String(k.geoid)} added`);
      (ct.policy as Json)[id] = {
        added_five_year: Object.fromEntries(ECON.map((e) => [e, sameAsTypical(e) ? q : null])),
        added_by_year: cite(c.run, `${yp}/added_by_year`),
        with_policy_by_year: cite(c.run, `${yp}/with_reform_by_year`),
        with_policy_five_year: cite(c.run, `${yp}/with_reform_five_year_from_years`),
      };
    });
    for (const [ch, side] of [["house", "lower"], ["senate", "upper"]] as const) {
      const ydb = pointer(doc, `${Y}/districts/${side}`) as Json[];
      ((doc.district_increments as Json)[side] as Json[]).forEach((d, i) => {
        const h = ((d.homes_added_five_year as Json)?.[c.scenario]) as { reached: boolean } | undefined;
        if (!h) return;
        const q = cite(c.run, `/district_increments/${side}/${i}/homes_added_five_year/${c.scenario}/homes_added_five_year`);
        const j = ydb.findIndex((r) => r.district === d.district);
        const yp = `${Y}/districts/${side}/${j}/scenarios/${c.scenario}`;
        const yr = j < 0 ? undefined : pointer(doc, yp) as { reached?: boolean } | undefined;
        if (!yr || yr.reached !== h.reached) throw new Error(`${id}: ${ch} district ${String(d.district)}: no yearly row or a different reached flag`);
        same(cite(c.run, `${yp}/added_five_year_from_years`), q, `${id} ${ch} district ${String(d.district)} added`);
        (districts[ch]![String(d.district)]!.policy as Json)[id] = {
          reached: h.reached,
          added_five_year: Object.fromEntries(ECON.map((e) => [e, sameAsTypical(e) ? q : null])),
          added_by_year: cite(c.run, `${yp}/added_by_year`),
          with_policy_by_year: cite(c.run, `${yp}/with_reform_by_year`),
          with_policy_five_year: cite(c.run, `${yp}/with_reform_five_year_from_years`),
        };
      });
    }
  }
  // statewide checks against the committed bundle (the same figures through the app's reader)
  const stt = state as { current: { five_year: Record<Economy, Cite | null> }; policy: Record<string, { added_five_year: Record<Economy, Cite | null> }> };
  for (const e of ECON) {
    const b = a.choices[0]!.conditions[e]!.baseline_five_year;
    const q = stt.current.five_year[e]!.q as Q;
    if (q[0] !== b.p10 || q[1] !== b.p50 || q[2] !== b.p90) throw new Error(`current law ${e}: differs from the bundle`);
    for (const id of WORKSPACE_BILLS) {
      const c = a.choices.find((x) => x.id === id)!;
      const want = c.conditions[e]!.five_year;
      const got = stt.policy[id]!.added_five_year[e]!.q as Q;
      if (got[0] !== want.p10 || got[1] !== want.p50 || got[2] !== want.p90) throw new Error(`${id} ${e}: added homes differ from the bundle`);
    }
  }
  return {
    schema_version: "0.2",
    about: "Workspace forecast extract (app/scripts/build-workspace.ts): cites { run, ptr, q } from the published runs behind the committed PA answer bundle (model freeze 3 with the approved Phase B shared-lot accounting, D-292), read from their D-318 reruns, which add the yearly_outputs field and are otherwise byte for byte the published files; null where a run carries no figure. No model was run.",
    freeze_tag: "model-freeze-3",
    freeze_model_code_sha256: freezeHash,
    model_code_sha256: a.runs.current!.model_code_sha256,
    yearly_decision: "D-318",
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
