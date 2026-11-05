/**
 * Yearly totals check (D-318): the yearly outputs add up to the committed five-year totals, for every unit and economy.
 *
 * What:   for each state bundle the app ships (app/public/bundles/index.json) and each run its answer bundle records, reads
 *         the run file (outputs/yearly-check/<state>-<run>/run_<fips>.json; --run first recomputes it with the bundle's own
 *         command) and checks:
 *           1. in the run: yearly_outputs.checks passed (each unit's years added draw by draw equal its five-year draws
 *              where the run keeps them, and the rounded P10 / P50 / P90 of that sum equal the published figure);
 *           2. the same run file: every unit's five_year_from_years equals the existing five-year field (state, counties,
 *              county bill results, districts, every economy);
 *           3. the committed outputs: when the run ID equals the bundle's, the state figures under each economy in
 *              answers.json and each district figure in districts/draws.json equal five_year_from_years.
 *         Any difference fails. Nothing is adjusted to make a figure match.
 * Output: validation/yearly/totals_match_d318.json (or --out).
 * Usage:  node cli/yearly-check.ts [--run] [--outputs outputs/yearly-check] [--out validation/yearly/totals_match_d318.json]
 */

import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

type R = { p10: number; p50: number; p90: number };
type J = Record<string, any>;
export interface Pair { label: string; years: R | null | undefined; committed: R | null | undefined }

const tri = (x: R | null | undefined) => (x ? { p10: x.p10, p50: x.p50, p90: x.p90 } : x);
const equal = (a: R | null | undefined, b: R | null | undefined) => !!a && !!b && a.p10 === b.p10 && a.p50 === b.p50 && a.p90 === b.p90;

/** Check 2: every unit's five_year_from_years against the existing five-year field of the same run file. */
export function sameRunPairs(run: J): Pair[] {
  const y = run.yearly_outputs as J;
  if (!y) throw new Error("run file has no yearly_outputs block");
  const out: Pair[] = [];
  const scen = new Map<string, J>((run.scenarios as J[]).map((s) => [s.scenario, s]));
  if (run.adu_all_types_scenario) scen.set(run.adu_all_types_scenario.scenario, run.adu_all_types_scenario);
  out.push({ label: "state current law", years: y.state.current_law.five_year_from_years, committed: run.baseline.five_year_total });
  for (const [id, v] of Object.entries(y.state.scenarios as J)) out.push({ label: `state ${id}`, years: v.added_five_year_from_years, committed: scen.get(id)?.increment_vs_baseline.five_year_total });
  const baseCounties = new Map<string, J>((run.baseline.counties as J[]).map((c) => [c.geoid, c]));
  for (const c of y.counties as J[]) {
    out.push({ label: `county ${c.geoid} current law`, years: c.current_law.five_year_from_years, committed: baseCounties.get(c.geoid)?.five_year_total });
    for (const [id, v] of Object.entries(c.scenarios as J)) {
      if (v === null) continue;
      out.push({ label: `county ${c.geoid} ${id}`, years: v.added_five_year_from_years, committed: (scen.get(id)?.counties as J[] | undefined)?.find((k) => k.geoid === c.geoid)?.five_year_total });
    }
  }
  if (typeof y.districts === "object") for (const ch of ["lower", "upper"] as const) {
    const rows = new Map<string, J>(((run.district_increments?.[ch] ?? []) as J[]).map((r) => [r.district, r]));
    for (const d of y.districts[ch] as J[]) {
      const row = rows.get(d.district);
      if (d.current_law !== undefined && d.current_law !== null) out.push({ label: `${ch} ${d.district} current law`, years: d.current_law.five_year_from_years, committed: row?.baseline_homes_permitted_five_year });
      for (const [id, v] of Object.entries(d.scenarios as J)) {
        if (v.withheld) continue;
        out.push({ label: `${ch} ${d.district} ${id}`, years: v.added_five_year_from_years, committed: row?.homes_added_five_year?.[id]?.homes_added_five_year });
      }
    }
  }
  if (typeof y.economies === "object") for (const [e, v] of Object.entries(y.economies.conditions as J)) {
    const c = run.economy_conditions.conditions[e] as J;
    out.push({ label: `${e} current law`, years: v.current_law.five_year_from_years, committed: c.baseline_five_year });
    for (const [id, s] of Object.entries(v.scenarios as J)) {
      out.push({ label: `${e} ${id}`, years: s.added_five_year_from_years, committed: c.increments_five_year[id] });
      out.push({ label: `${e} ${id} with reform`, years: s.with_reform_five_year_from_years, committed: c.with_reform_five_year[id] });
    }
  }
  return out;
}

/** Check 3: the committed bundle's figures for this run (answers.json under each economy, districts/draws.json). */
export function committedPairs(run: J, runKey: string, answers: J, districts?: { manifest: J; draws: J }): Pair[] {
  const y = run.yearly_outputs as J;
  const out: Pair[] = [];
  for (const ch of answers.choices as J[]) {
    if (ch.run !== runKey) continue;
    for (const [e, cond] of Object.entries(ch.conditions as J)) {
      const ye = y.economies?.conditions?.[e];
      out.push({ label: `answers ${ch.id} ${e} current law`, years: ye?.current_law?.five_year_from_years, committed: cond.baseline_five_year });
      if (!ye?.scenarios?.[ch.scenario]) continue; // an opt-in lever outside the yearly block (listed in its scope)
      out.push({ label: `answers ${ch.id} ${e} added`, years: ye.scenarios[ch.scenario].added_five_year_from_years, committed: cond.five_year });
    }
  }
  if (districts) for (const s of districts.manifest.scenarios as J[]) {
    if (s.run_id !== run.run_id) continue;
    const scenario = (answers.choices as J[]).find((c) => c.id === s.id)?.scenario as string;
    out.push({ label: `districts bundle ${s.id} state`, years: y.state.scenarios[scenario]?.added_five_year_from_years, committed: districts.draws.state_total?.[s.id] });
    for (const [chamber, side] of [["house", "lower"], ["senate", "upper"]] as const) {
      const rows = new Map<string, J>((y.districts[side] as J[]).map((d) => [d.district, d]));
      for (const [d, v] of Object.entries((districts.draws.districts?.[chamber] ?? {}) as J)) {
        if (!v[s.id]) continue;
        out.push({ label: `districts bundle ${s.id} ${chamber} ${d}`, years: rows.get(d)?.scenarios?.[scenario]?.added_five_year_from_years, committed: v[s.id] });
      }
    }
  }
  return out;
}

const tally = (pairs: Pair[]) => {
  const bad = pairs.filter((p) => !equal(p.years, p.committed));
  return { compared: pairs.length, matched: pairs.length - bad.length, mismatches: bad.map((p) => ({ label: p.label, years: tri(p.years) ?? null, committed: tri(p.committed) ?? null })) };
};

function main(): void {
  const { values } = parseArgs({ options: { run: { type: "boolean", default: false }, outputs: { type: "string", default: "outputs/yearly-check" }, out: { type: "string", default: "validation/yearly/totals_match_d318.json" } } });
  const index = JSON.parse(readFileSync("app/public/bundles/index.json", "utf8")) as { states: { abbr: string; fips: string; folder: string; districts?: boolean }[] };
  const results: J = {};
  let pass = true;
  for (const st of index.states) {
    const dir = `app/public/bundles/${st.folder}`;
    const answers = JSON.parse(readFileSync(`${dir}/answers.json`, "utf8")) as J;
    if (answers.fixture) continue;
    const districts = st.districts && existsSync(`${dir}/districts/manifest.json`)
      ? { manifest: JSON.parse(readFileSync(`${dir}/districts/manifest.json`, "utf8")), draws: JSON.parse(readFileSync(`${dir}/districts/draws.json`, "utf8")) } : undefined;
    for (const [key, ref] of Object.entries(answers.runs as Record<string, { run_id: string; command: string }>)) {
      const outDir = `${values.outputs}/${st.folder}-${key}`;
      const args = ref.command.replace(/^.*?node cli\/run\.ts /, "").split(" ").filter(Boolean);
      if (values.run) {
        mkdirSync(outDir, { recursive: true });
        const t0 = Date.now();
        execFileSync("node", ["cli/run.ts", ...args, "--out-dir", outDir], { stdio: "ignore" });
        console.log(`${st.abbr} ${key}: ran in ${Math.round((Date.now() - t0) / 1000)} s`);
      }
      const run = JSON.parse(readFileSync(`${outDir}/run_${st.fips}.json`, "utf8")) as J;
      const inRun = run.yearly_outputs?.checks;
      const same = tally(sameRunPairs(run));
      const sameId = run.run_id === ref.run_id;
      const committed = sameId ? tally(committedPairs(run, key, answers, districts)) : null;
      const ok = inRun?.pass === true && !same.mismatches.length && sameId && !!committed && !committed.mismatches.length;
      pass &&= ok;
      const fam = (c: J | undefined) => Object.fromEntries(Object.entries((c?.families ?? {}) as J).map(([k, f]) => [k, { units: f.units, draws_compared: f.draws_compared, draws_bitwise_equal: f.draws_bitwise_equal, max_rel_diff: f.max_rel_diff, published_compared: f.published_compared, published_mismatches: f.published_mismatches.length }]));
      results[`${st.folder}-${key}`] = {
        pass: ok, run_id: run.run_id, committed_run_id: ref.run_id, command: `node cli/run.ts ${args.join(" ")}`,
        in_run: { pass: inRun?.pass ?? null, rule: inRun?.state_counties_economies?.rule ?? null, families: { ...fam(inRun?.state_counties_economies), ...fam(inRun?.districts) } },
        same_run_file: same,
        committed_outputs: committed ?? `not compared: the run ID ${run.run_id} is not the committed bundle's ${ref.run_id}`,
      };
      console.log(`${st.abbr} ${key}: ${ok ? "match" : "MISMATCH"} (in run ${inRun?.pass}; same file ${same.matched}/${same.compared}; committed ${committed ? `${committed.matched}/${committed.compared}` : "run ID differs"})`);
    }
  }
  mkdirSync(dirname(values.out!), { recursive: true });
  writeFileSync(values.out!, JSON.stringify({ decision: "D-318", pass, checked: "yearly outputs (cli/yearly-outputs.ts) added up against the run's five-year draws and fields and the committed bundles (app/public/bundles/<state>/answers.json, districts/draws.json)", runs: results }, null, 1) + "\n");
  console.log(`yearly totals ${pass ? "match" : "DO NOT MATCH"}: ${values.out}`);
  if (!pass) process.exitCode = 1;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) main();
