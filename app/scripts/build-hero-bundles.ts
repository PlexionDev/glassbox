/**
 * Builds the hero prototype's compact extract (docs/HERO-PROTOTYPE.md): app/public/bundles/hero.json.
 *
 * What: medians and 80% ranges copied from existing published run files (model freeze 3's medians and ranges, D-345; the Pennsylvania and New Hampshire runs with the approved Phase B shared-lot accounting, D-292), each with its run ID, the run file's SHA-256
 *       and the JSON Pointer it was read at:
 *         - baselines: the current-law five-year baseline of every state and DC: for a state with a published
 *           production run (docs/generated/runs/<abbr>.json; Pennsylvania and New Hampshire with their answer bundles,
 *           the others from pipeline/hero_baselines.py) that run; for a state without one the A13 all-states runs at
 *           model-freeze-3 (outputs/all_states/run_<code>.json; D-284). These are the all-states check runs:
 *           `cli/run.ts --live` (1,000 simulated futures each, cli/run.ts LIVE_DRAWS), not the production count
 *           (5,000, assumptions/baseline.yaml), so they are labelled as such wherever they are shown;
 *         - counties: Pennsylvania's 67 counties for HB 2186, SB 1346 and HB 2185 from the bill runs the committed
 *           app bundle was built from (outputs/app-runs/pa-<bill>/run_42.json).
 * Guards (the build stops on any failure; nothing is computed, no model is run):
 *       - every run file carries the freeze-3 model code hash (validation/freeze_regeneration.json);
 *       - a bill run file's SHA-256 must equal the run_json_sha256 the committed answer bundle recorded for it, so
 *         it is byte for byte the run behind the committed outputs; its statewide result (P10, P50, P90 and the
 *         percentile grid) must equal the bundle's, and every House and Senate district figure (and reached flag)
 *         must equal the committed district bundle's; HB 2185's counties must also equal the committed run extract
 *         docs/generated/runs/pa_hb2185.json;
 *       - the state bundles are read with the app's reader (lib/answers.ts parseAnswers, lib/loader.ts loadBundle);
 *       - the no-inspection check runs on the result.
 *       The Rules Gate's number check (R14, tools/brief_check.py hero_problems) re-checks the committed extract.
 * Run:  node app/scripts/build-hero-bundles.ts --outputs <freeze-3 outputs folder>   (default: outputs)
 */
import { FREEZE } from "../lib/freeze.ts";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseAnswers, type AnswersFile, type Economy, type Quant } from "../lib/answers.ts";
import type { Summary } from "../lib/contract.ts";
import { loadBundle } from "../lib/loader.ts";
import { assertNoMaskedBundles } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUT = join(ROOT, "app", "public", "bundles", "hero.json");
/** States whose figures are sealed and never shown (FIPS 30, Montana). */
export const SEALED_STATES = new Set(["MT"]);
export const LIVE_DRAWS = 1000;
const BILLS = ["hb2186", "sb1346", "hb2185"] as const;
/** Census state codes (the all-states run files are named by them). */
const CODE: Record<string, string> = {
  AL: "01", AK: "02", AZ: "04", AR: "05", CA: "06", CO: "08", CT: "09", DE: "10", DC: "11", FL: "12", GA: "13", HI: "15", ID: "16",
  IL: "17", IN: "18", IA: "19", KS: "20", KY: "21", LA: "22", ME: "23", MD: "24", MA: "25", MI: "26", MN: "27", MS: "28", MO: "29",
  MT: "30", NE: "31", NV: "32", NH: "33", NJ: "34", NM: "35", NY: "36", NC: "37", ND: "38", OH: "39", OK: "40", OR: "41", PA: "42",
  RI: "44", SC: "45", SD: "46", TN: "47", TX: "48", UT: "49", VT: "50", VA: "51", WA: "53", WV: "54", WI: "55", WY: "56",
};

type Json = Record<string, unknown>;
export interface RunRecord { path: string; run_id: string; sha256: string; bytes: number; draws: number; basis: string; committed?: boolean }
export interface HeroBaseline { abbr: string; name: string; run: string; pointer: string; p10: number; p50: number; p90: number }
export interface HeroCountyRow { geoid: string; name: string; p10: number; p50: number; p90: number }
export interface HeroCounties { run: string; pointer: string; rows: HeroCountyRow[] }
export interface HeroBundle {
  schema_version: string;
  about: string;
  freeze_tag: string;
  model_code_sha256: string;
  forecast_years: number[];
  runs: Record<string, RunRecord>;
  baselines: HeroBaseline[];
  baselines_missing: { abbr: string; name: string; reason: string }[];
  counties: Record<string, Record<string, Partial<Record<Economy, HeroCounties | null>> & { notes: string[] }>>;
  verification: string[];
}

export function pointer(doc: unknown, p: string): unknown {
  return p.split("/").slice(1).reduce<unknown>((o, k) => (o as Json | undefined)?.[k.replace(/~1/g, "/").replace(/~0/g, "~")], doc);
}
const q3 = (q: Summary) => ({ p10: q.p10, p50: q.p50, p90: q.p90 });
const eq = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const readRel = (rel: string) => JSON.parse(readFileSync(join(ROOT, rel), "utf8")) as Json;
const RUN_IDS = (existsSync(join(ROOT, "validation/run_ids.json")) ? readRel("validation/run_ids.json").runs : {}) as Record<string, { run_id: string }>;

export async function buildHero(outputsDir: string): Promise<HeroBundle> {
  const outputs = isAbsolute(outputsDir) ? outputsDir : join(ROOT, outputsDir);
  // D-336 (Paul, 2026-11-07, "Adopt register"): the D-336 range layer changed model/src after the freeze-3 tag (freeze-3's
  // medians unchanged), so the published runs carry the current model code's hash (the hash cli/run.ts writes).
  const h0 = createHash("sha256");
  for (const f of readdirSync(join(ROOT, "model/src")).filter((x) => x.endsWith(".ts")).sort()) h0.update(readFileSync(join(ROOT, "model/src", f)));
  const freezeHash = h0.digest("hex").slice(0, 16);
  const runs: Record<string, RunRecord> = {};
  const verification: string[] = [];
  // A run behind a committed answer bundle carries the model code that bundle records (since D-292: model freeze 3 with
  // the approved Phase B shared-lot accounting); the all-states check runs carry the freeze-3 hash itself.
  const bundleHash: Record<string, string> = {};
  for (const st of ["pa", "nh"]) if (existsSync(join(ROOT, `app/public/bundles/${st}/answers.json`))) bundleHash[st] = String(parseAnswers(readRel(`app/public/bundles/${st}/answers.json`)).runs.current!.model_code_sha256);
  const openRun = (key: string, rel: string, draws: number, basis: string, committed = false, want = freezeHash): Json => {
    const buf = readFileSync(join(committed ? ROOT : outputs, rel));
    const run = JSON.parse(buf.toString("utf8")) as Json;
    const h = (run.reproduce as Json | undefined)?.model_code_sha256;
    if (h !== want) throw new Error(`${rel}: model code ${String(h)} is not the expected hash ${want}`);
    // one run ID per figure (pipeline/run_ids.py): a committed run extract is the committed copy of the app's run (same
    // figures), so the card names that run
    const copyOf = committed ? RUN_IDS[String(run.run_id)]?.run_id : undefined;
    runs[key] = { path: rel, run_id: copyOf ?? String(run.run_id), sha256: createHash("sha256").update(buf).digest("hex"), bytes: buf.length, draws, basis, ...(committed ? { committed } : {}), ...(copyOf ? { copy_run_id: String(run.run_id) } : {}) };
    return run;
  };

  // ---- baselines: every state from the A13 all-states runs
  const geo = readRel("app/public/hero/geo.json") as { land: { features: { properties: { abbr: string; name: string } }[] } };
  const baselines: HeroBaseline[] = [], missing: HeroBundle["baselines_missing"] = [];
  let years: number[] = [];
  for (const s of geo.land.features.map((f) => f.properties).sort((a, b) => a.abbr.localeCompare(b.abbr))) {
    // Montana is sealed (the no-inspection rule): no file of it is opened and no row of it is written, by its key
    if (SEALED_STATES.has(s.abbr)) continue;
    const ptr = "/baseline/five_year_total";
    // A state with a published production run (committed run extract and answer bundle) shows that: one number per state.
    const pub = `docs/generated/runs/${s.abbr.toLowerCase()}.json`;
    const bundleRel = `app/public/bundles/${s.abbr.toLowerCase()}/answers.json`;
    if (existsSync(join(ROOT, pub))) {
      const run = openRun(`published_${s.abbr}`, pub, 5000, "published production run (committed run extract, 5,000 draws)", true, bundleHash[s.abbr.toLowerCase()] ?? freezeHash);
      const q = pointer(run, ptr) as Quant;
      if (existsSync(join(ROOT, bundleRel)) && !eq(q3(q), q3(parseAnswers(readRel(bundleRel)).context.baseline_five_year))) throw new Error(`${pub}: baseline differs from ${bundleRel}`);
      years = run.forecast_years as number[];
      baselines.push({ abbr: s.abbr, name: s.name, run: `published_${s.abbr}`, pointer: ptr, ...q3(q) });
      continue;
    }
    const rel = `all_states/run_${CODE[s.abbr]}.json`;
    let run: Json;
    try { run = openRun(`all_states_${s.abbr}`, rel, LIVE_DRAWS, "A13 all-states check run at model-freeze-3 (cli/run.ts --live, D-284)"); }
    catch (e) { if ((e as NodeJS.ErrnoException).code === "ENOENT") { missing.push({ abbr: s.abbr, name: s.name, reason: `no run file ${rel}` }); continue; } throw e; }
    if (String(run.state_fips) !== CODE[s.abbr]) throw new Error(`${rel}: state ${String(run.state_fips)} is not ${s.abbr}`);
    years = run.forecast_years as number[];
    baselines.push({ abbr: s.abbr, name: s.name, run: `all_states_${s.abbr}`, pointer: ptr, ...q3(pointer(run, ptr) as Quant) });
  }
  const checkRuns = baselines.filter((b) => b.run.startsWith("all_states_")).map((b) => b.abbr);
  verification.push(`Baselines: ${baselines.length - checkRuns.length} from published production runs (5,000 draws; PA and NH equal to their answer bundles)${checkRuns.length ? `; ${checkRuns.join(", ")} from the all-states check runs (1,000 draws), labelled` : ""}.`);

  // ---- PA counties from the bill runs behind the committed bundle, verified first
  const pa: AnswersFile = parseAnswers(readRel("app/public/bundles/pa/answers.json"));
  const dist = await loadBundle({ json: async (p: string) => readRel(`app/public/bundles/pa/districts/${p}`) });
  const counties: HeroBundle["counties"] = { PA: {} };
  for (const id of BILLS) {
    const c = pa.choices.find((x) => x.id === id)!;
    const ref = pa.runs[c.run]!;
    const rel = `app-runs/pa-${c.run}/run_42.json`;
    const key = `pa_${id}`;
    const run = openRun(key, rel, 5000, "the bill run the committed PA answer bundle was built from (app/scripts/build-bundles.ts)", false, ref.model_code_sha256);
    if (runs[key]!.sha256 !== ref.run_json_sha256) throw new Error(`${rel}: SHA-256 ${runs[key]!.sha256} is not the committed bundle's ${ref.run_json_sha256}`);
    if (runs[key]!.run_id !== ref.run_id) throw new Error(`${rel}: run ${runs[key]!.run_id} is not the committed bundle's ${ref.run_id}`);
    const scen = c.scenario === "adu_all_types" ? "/adu_all_types_scenario" : `/scenarios/${(run.scenarios as Json[]).findIndex((s) => s.scenario === c.scenario)}`;
    const state = pointer(run, `${scen}/increment_vs_baseline/five_year_total`) as Quant;
    const committed = c.conditions.typical!.five_year;
    if (!eq(q3(state), q3(committed)) || (committed.quantiles && !eq(state.quantiles, committed.quantiles))) throw new Error(`${rel}: statewide result differs from the committed bundle`);
    let nd = 0;
    for (const [chamber, side] of [["house", "lower"], ["senate", "upper"]] as const) {
      const rows = (pointer(run, `/district_increments/${side}`) as Json[] | undefined) ?? [];
      const committedDistricts = dist.draws.districts[chamber] ?? {};
      for (const r of rows) {
        const want = committedDistricts[String(r.district)]?.[id] as Summary | undefined;
        if (!want) continue; // the district bundle carries the two ADU bills only
        const h = (r.homes_added_five_year as Json | undefined)?.[c.scenario] as { reached: boolean; homes_added_five_year: Summary } | undefined;
        if (!h || !eq(q3(h.homes_added_five_year), q3(want))) throw new Error(`${rel}: ${chamber} district ${String(r.district)} differs from the committed district bundle`);
        const det = dist.draws.mode === "summaries" ? dist.draws.detail?.[chamber]?.[String(r.district)]?.[id] : undefined;
        if (det && det.reached !== h.reached) throw new Error(`${rel}: ${chamber} district ${String(r.district)} reached flag differs`);
        nd++;
      }
    }
    if (id !== "hb2185" && nd !== 253) throw new Error(`${rel}: ${nd} district figures checked, expected 253`);
    const cp = `${scen}/counties`;
    const rowsIn = pointer(run, cp) as { geoid: string; name: string; five_year_total: Summary }[];
    if (!Array.isArray(rowsIn) || rowsIn.length !== 67) throw new Error(`${rel}: no 67 county rows at ${cp}`);
    const rows = rowsIn.map((k) => ({ geoid: k.geoid, name: k.name, ...q3(k.five_year_total) }));
    for (const t of c.top_counties) {
      const r = rows.find((x) => x.name === t.name);
      if (!r || !eq(q3(r), q3(t.five_year))) throw new Error(`${rel}: ${t.name} differs from the bundle's top counties`);
    }
    if (id === "hb2185") {
      const ext = readRel("docs/generated/runs/pa_hb2185.json") as { scenarios: { scenario: string; counties?: { geoid: string; five_year_total: Summary }[] }[] };
      const ec = ext.scenarios.find((s) => s.scenario === c.scenario)?.counties ?? [];
      if (!eq(ec.map((k) => [k.geoid, q3(k.five_year_total)]), rows.map((r) => [r.geoid, q3(r)]))) throw new Error(`${rel}: counties differ from docs/generated/runs/pa_hb2185.json`);
    }
    verification.push(`${c.label.replace(/ \(.*/, "")}: run ${ref.run_id}, file SHA-256 equals the committed bundle's record; statewide P10, P50, P90 and grid equal; ${nd} district figures equal the committed district bundle; ${c.top_counties.length} top counties equal${id === "hb2185" ? "; 67 counties equal the committed run extract" : ""}.`);
    const entry: Partial<Record<Economy, HeroCounties | null>> & { notes: string[] } = { notes: [], typical: { run: key, pointer: cp, rows } };
    for (const e of ["expansion", "downturn"] as const) {
      if (c.conditions[e]?.same_as_typical) { entry[e] = entry.typical; entry.notes.push(`${e}: the run marks the increment as the same as typical, so typical's county figures apply.`); }
      else { entry[e] = null; entry.notes.push(`${e}: the run files carry county figures for the typical economy only.`); }
    }
    counties.PA![id] = entry;
  }
  return {
    schema_version: "0.2",
    about: `Hero prototype compact extract (app/scripts/build-hero-bundles.ts): medians and ranges copied from existing published run files (model version ${FREEZE.tag}, read from validation/regeneration_record.json), each with its run ID, the run file's SHA-256 and the JSON Pointer read. No model was run.`,
    freeze_tag: FREEZE.tag, // D-429: the current freeze, from the regeneration record (lib/freeze.ts)
    model_code_sha256: freezeHash,
    forecast_years: years,
    runs, baselines, baselines_missing: missing, counties, verification,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const i = process.argv.indexOf("--outputs");
  const doc = await buildHero(i > 0 ? process.argv[i + 1]! : "outputs");
  writeFileSync(OUT, JSON.stringify(doc, null, 1) + "\n");
  assertNoMaskedBundles(join(ROOT, "app", "public"), join(ROOT, "validation", "no_inspection.json"));
  console.log(`wrote app/public/bundles/hero.json: ${doc.baselines.length} baselines, ${doc.baselines_missing.length} missing; counties ${Object.keys(doc.counties.PA!).join(", ")}`);
  for (const v of doc.verification) console.log(`  ${v}`);
  for (const [k, r] of Object.entries(doc.runs)) if (k.startsWith("pa_")) console.log(`  ${k}: run ${r.run_id} sha256 ${r.sha256}`);
}
