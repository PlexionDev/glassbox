/**
 * Builds the hero prototype's bundle (docs/HERO-PROTOTYPE.md): app/public/bundles/hero.json.
 *
 * What: (1) the current-law five-year baseline for every state that has a committed freeze-3 run file
 *       (docs/generated/runs/<abbr>.json), and the list of states that do not; (2) Pennsylvania's county figures for
 *       HB 2186, SB 1346 and HB 2185 under each economy, from each bill's committed run file where it carries them.
 *       Every number is copied with its run file and JSON Pointer, so tests/app/hero.test.ts checks each one against
 *       the file it cites, as the Rules Gate's number check (R14) does for the briefs. Nothing is computed: a value a
 *       run file does not carry is left blank (null) with the reason.
 * Guards: the state's answer bundle is read with the app's reader (lib/answers.ts parseAnswers); a run file is used
 *       only when its model code hash is the freeze-3 hash (validation/freeze_regeneration.json) and its figures equal
 *       the committed answer bundle's for the same thing (baseline; a bill's statewide range); the no-inspection check
 *       (no-inspection-check.ts) runs on the result. No model is run.
 * Run:  node app/scripts/build-hero-bundles.ts
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseAnswers, type AnswersFile, type Economy, type Quant } from "../lib/answers.ts";
import { assertNoMaskedBundles } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const RUNS = "docs/generated/runs";
const OUT = join(ROOT, "app", "public", "bundles", "hero.json");
const BILLS: { id: string; file: string }[] = [
  { id: "hb2186", file: "pa_hb2186.json" },
  { id: "sb1346", file: "pa_sb1346.json" },
  { id: "hb2185", file: "pa_hb2185.json" },
];

type Json = Record<string, unknown>;
export interface Cited { file: string; run_id: string; pointer: string }
export interface HeroBaseline extends Cited { abbr: string; name: string; p10: number; p50: number; p90: number; forecast_years: number[] }
export interface HeroCountyRow { geoid: string; name: string; p10: number; p50: number; p90: number; pointer: string }
export interface HeroCounties extends Cited { rows: HeroCountyRow[] }
export interface HeroBundle {
  schema_version: string;
  about: string;
  freeze_tag: string;
  model_code_sha256: string;
  baselines: HeroBaseline[];
  baselines_missing: { abbr: string; name: string; reason: string }[];
  counties: Record<string, Record<string, Partial<Record<Economy, HeroCounties | null>> & { notes: string[] }>>;
}

export function pointer(doc: unknown, p: string): unknown {
  return p.split("/").slice(1).reduce<unknown>((o, k) => (o as Json | undefined)?.[k.replace(/~1/g, "/").replace(/~0/g, "~")], doc);
}
const same = (a: Quant, b: { p10: number; p50: number; p90: number }) => a.p10 === b.p10 && a.p50 === b.p50 && a.p90 === b.p90;
const read = (rel: string) => JSON.parse(readFileSync(join(ROOT, rel), "utf8")) as Json;

export function buildHero(): HeroBundle {
  const freezeHash = String((read("validation/freeze_regeneration.json") as { expected_model_code_sha256: string }).expected_model_code_sha256);
  const geo = read("app/public/hero/geo.json") as { land: { features: { properties: { abbr: string; name: string } }[] } };
  const states = geo.land.features.map((f) => f.properties).sort((a, b) => a.abbr.localeCompare(b.abbr));
  const runOk = (run: Json, rel: string) => {
    const h = (run.reproduce as Json | undefined)?.model_code_sha256;
    if (h !== freezeHash) throw new Error(`${rel}: model code ${String(h)} is not the freeze-3 hash ${freezeHash}`);
  };
  const baselines: HeroBaseline[] = [], missing: HeroBundle["baselines_missing"] = [];
  for (const s of states) {
    const rel = `${RUNS}/${s.abbr.toLowerCase()}.json`;
    if (!existsSync(join(ROOT, rel))) { missing.push({ abbr: s.abbr, name: s.name, reason: "no committed freeze-3 run file" }); continue; }
    const run = read(rel);
    runOk(run, rel);
    const ptr = "/baseline/five_year_total";
    const q = pointer(run, ptr) as Quant;
    const bundlePath = `app/public/bundles/${s.abbr.toLowerCase()}/answers.json`;
    if (existsSync(join(ROOT, bundlePath))) {
      const a = parseAnswers(read(bundlePath));
      if (!same(a.context.baseline_five_year, q)) throw new Error(`${rel}: baseline differs from ${bundlePath}`);
    }
    baselines.push({ abbr: s.abbr, name: s.name, file: rel, run_id: String(run.run_id), pointer: ptr, p10: q.p10, p50: q.p50, p90: q.p90, forecast_years: run.forecast_years as number[] });
  }
  const pa: AnswersFile = parseAnswers(read("app/public/bundles/pa/answers.json"));
  const counties: HeroBundle["counties"] = { PA: {} };
  for (const b of BILLS) {
    const rel = `${RUNS}/${b.file}`;
    const run = read(rel);
    runOk(run, rel);
    const c = pa.choices.find((x) => x.id === b.id)!;
    const entry: Partial<Record<Economy, HeroCounties | null>> & { notes: string[] } = { notes: [] };
    const scenarios = (run.scenarios as Json[] | undefined) ?? [];
    const i = scenarios.findIndex((s) => s.scenario === c.scenario && Array.isArray(s.counties));
    const total = i >= 0 ? (pointer(run, `/scenarios/${i}/increment_vs_baseline/five_year_total`) as Quant | undefined) : undefined;
    if (i >= 0 && total && same(c.conditions.typical!.five_year, total)) {
      const rows = (scenarios[i]!.counties as { geoid: string; name: string; five_year_total: Quant }[]).map((k, j) => ({
        geoid: k.geoid, name: k.name, p10: k.five_year_total.p10, p50: k.five_year_total.p50, p90: k.five_year_total.p90, pointer: `/scenarios/${i}/counties/${j}/five_year_total`,
      }));
      entry.typical = { file: rel, run_id: String(run.run_id), pointer: `/scenarios/${i}/counties`, rows };
    } else {
      entry.typical = null;
      entry.notes.push(`${rel} (run ${String(run.run_id)}) carries no county figures for this bill${i >= 0 ? " that match the bundle's statewide range" : ""}; the full run file is not committed.`);
    }
    for (const e of ["expansion", "downturn"] as const) {
      if (c.conditions[e]?.same_as_typical && entry.typical) { entry[e] = entry.typical; entry.notes.push(`${e}: the run marks the increment as the same as typical, so typical's county figures apply.`); }
      else { entry[e] = null; entry.notes.push(`${e}: the committed run files carry no county figures under this economy.`); }
    }
    counties.PA![b.id] = entry;
  }
  return {
    schema_version: "0.1",
    about: "Hero prototype bundle (app/scripts/build-hero-bundles.ts): figures copied from the committed freeze-3 run files with their JSON Pointers; blank (null) where a run file carries no value. No model was run.",
    freeze_tag: "model-freeze-3",
    model_code_sha256: freezeHash,
    baselines, baselines_missing: missing, counties,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildHero();
  writeFileSync(OUT, JSON.stringify(doc, null, 1) + "\n");
  assertNoMaskedBundles(join(ROOT, "app", "public"), join(ROOT, "validation", "no_inspection.json"));
  const filled = Object.entries(doc.counties.PA!).map(([k, v]) => `${k}: ${(["typical", "expansion", "downturn"] as const).filter((e) => v[e]).join("/") || "none"}`);
  console.log(`wrote app/public/bundles/hero.json: baselines for ${doc.baselines.map((b) => b.abbr).join(", ")}; ${doc.baselines_missing.length} states without a committed run file; counties ${filled.join("; ")}`);
}
