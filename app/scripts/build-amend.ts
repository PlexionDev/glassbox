/**
 * Builds the amendment bench's file: app/public/bundles/pa/amend.json and its shards amend_pairs/<family>.json.
 *
 * What: for every pair of bench runs on the same scenario (app/scripts/amend-runs.ts; the runs each bill's one-term
 *       changes resolve to), the paired difference, second run minus first, draw by draw over the 5,000 simulated
 *       futures both runs share (same seed and draws): statewide, each county and each House and Senate district,
 *       summarised as P10, P50 and P90 of the difference itself (type 7 quantiles, model/src/stats.ts) and rounded to
 *       whole homes, with the share of futures in which the second version gives fewer, the same and more homes.
 *       Statewide and county draws are the run's county, year and draw values summed over the five years; district
 *       draws are the run's own district five-year draws (after its allocation split).
 * Guards: each run's run ID equals the lever file's for that grid run (the per-draw outputs change no figure); the
 *       statewide P10, P50 and P90 of each run's draws equal the lever file's stored figures for that scenario; each
 *       district's P50 equals the run file's own district figure (to rounding). A pair of a run with itself is never
 *       stored (the bench says zero without one).
 * Run:  node app/scripts/build-amend.ts [--outputs outputs]
 */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { quantile } from "../../model/src/stats.ts";
import { AMEND_BILLS, type AmendBillFacts, type AmendFile, type AmendPolicy, type PairBlock } from "../lib/amend.ts";
import type { Q } from "../lib/levers.ts";
import { amendDir, benchRuns, readLevers } from "./amend-runs.ts";
import { ROOT } from "./lever-grid.ts";

const OUT_DIR = join(ROOT, "app", "public", "bundles", "pa");
type Draws = { state: Float64Array; counties: Map<string, Float64Array>; house: Map<string, Float64Array>; senate: Map<string, Float64Array> };

export function q3(v: Float64Array): Q {
  const s = Float64Array.from(v).sort();
  const r = (x: number) => Math.round(x) || 0;
  return [r(quantile(s, 0.1)), r(quantile(s, 0.5)), r(quantile(s, 0.9))];
}
/** Second minus first, draw by draw, then its P10, P50, P90 (never the difference of two ranges). */
export function pairedQ(a: Float64Array, b: Float64Array): Q {
  if (a.length !== b.length) throw new Error("paired difference: draw counts differ");
  return q3(b.map((x, i) => x - a[i]!));
}
/** Share of futures with fewer, the same (within half a home) and more homes in b than in a. */
export function split(a: Float64Array, b: Float64Array): [number, number, number] {
  let lo = 0, eq = 0, hi = 0;
  for (let i = 0; i < a.length; i++) { const d = b[i]! - a[i]!; if (d < -0.5) lo++; else if (d > 0.5) hi++; else eq++; }
  const n = a.length, r = (x: number) => Math.round((x / n) * 1000) / 1000;
  return [r(lo), r(eq), r(hi)];
}

function loadDraws(outputs: string, id: string, scenario: string, draws: number): { d: Draws; run: Record<string, any> } {
  const dir = amendDir(outputs, id);
  const run = JSON.parse(readFileSync(join(dir, "run_42.json"), "utf8"));
  const idx = JSON.parse(readFileSync(join(dir, "scenario_draws_42", "index.json"), "utf8")) as { draws: number; years: number; counties: string[]; files: string[] };
  if (idx.draws !== draws) throw new Error(`${id}: ${idx.draws} draws, expected ${draws}`);
  const buf = readFileSync(join(dir, "scenario_draws_42", `${scenario}.f32`));
  const f = new Float32Array(buf.buffer, buf.byteOffset, buf.length / 4);
  const counties = new Map<string, Float64Array>();
  const state = new Float64Array(draws);
  idx.counties.forEach((g, ci) => {
    const v = new Float64Array(draws);
    for (let h = 0; h < idx.years; h++) { const o = (ci * idx.years + h) * draws; for (let k = 0; k < draws; k++) v[k]! += f[o + k]!; }
    for (let k = 0; k < draws; k++) state[k]! += v[k]!;
    counties.set(g, v);
  });
  const dd = JSON.parse(readFileSync(join(dir, "district_draws_42.json"), "utf8")) as { run_id: string; series: Record<"lower" | "upper", Record<string, Record<string, number[]>>> };
  if (dd.run_id !== run.run_id) throw new Error(`${id}: district draws from run ${dd.run_id}, run file ${run.run_id}`);
  const ch = (c: "lower" | "upper") => new Map(Object.entries(dd.series[c]?.[scenario] ?? {}).map(([k, v]) => [k, Float64Array.from(v)]));
  return { d: { state, counties, house: ch("lower"), senate: ch("upper") }, run };
}

export function pairBlock(a: Draws, b: Draws): PairBlock {
  const tab = (x: Map<string, Float64Array>, y: Map<string, Float64Array>) => Object.fromEntries([...x.keys()].filter((k) => y.has(k)).sort().map((k) => [k, pairedQ(x.get(k)!, y.get(k)!)]));
  return { state: pairedQ(a.state, b.state), split: split(a.state, b.state), counties: tab(a.counties, b.counties), house: tab(a.house, b.house), senate: tab(a.senate, b.senate) };
}

/** Each bench bill's facts from its definition file (bills/definitions/<policy>.json). */
export function billFacts(): Record<AmendPolicy, AmendBillFacts> {
  return Object.fromEntries(AMEND_BILLS.map((b) => {
    const d = JSON.parse(readFileSync(join(ROOT, "bills", "definitions", `${b.policy}.json`), "utf8"));
    return [b.policy, { number: d.bill, title: d.title, chamber: d.chamber, prime_sponsor: d.prime_sponsor, printers_number: d.printers_number,
      outcome: d.status?.outcome ?? null, status_as_of: d.status?.as_of ?? "", page: d.source?.bill_page_url ?? "" }];
  })) as Record<AmendPolicy, AmendBillFacts>;
}

function main() {
  const { values } = parseArgs({ options: { outputs: { type: "string", default: join(ROOT, "outputs") } } });
  const lv = readLevers();
  const runs = benchRuns(lv);
  const loaded = new Map<string, Draws>();
  const meta: AmendFile["runs"] = {};
  const dates: string[] = [];
  for (const r of runs) {
    const { d, run } = loadDraws(values.outputs!, r.id, r.scenario, lv.draws);
    const stored = lv.runs[r.id];
    if (!stored || stored.run_id !== run.run_id) throw new Error(`${r.id}: run ${run.run_id} is not the lever file's run ${stored?.run_id}`);
    const block = lv.blocks[r.id]?.[r.scenario]?.state.added_five_year.typical?.q as Q | undefined;
    const mine = q3(d.state);
    if (!block || block.some((x, i) => Math.abs(x - mine[i]!) > 1)) throw new Error(`${r.id}: statewide draws give ${mine}, the lever file ${block}`);
    for (const [ch, tab] of [["lower", d.house], ["upper", d.senate]] as const) {
      for (const row of run.district_increments[ch] as { district: string; homes_added_five_year: Record<string, { homes_added_five_year: { p50: number } }> }[]) {
        const v = tab.get(row.district), want = row.homes_added_five_year[r.scenario]?.homes_added_five_year.p50;
        if (v && want !== undefined && Math.abs(q3(v)[1] - want) > 1) throw new Error(`${r.id}: district ${ch} ${row.district} P50 ${q3(v)[1]}, run file ${want}`);
      }
    }
    for (const x of run.reproduce?.data_versions ?? []) if (x.fetched_at) dates.push(String(x.fetched_at).slice(0, 10));
    loaded.set(r.id, d);
    meta[r.id] = { run_id: run.run_id, command: stored.command, scenario: r.scenario };
  }
  const families = new Map<string, string[]>();
  for (const r of runs) families.set(r.scenario, [...(families.get(r.scenario) ?? []), r.id]);
  rmSync(join(OUT_DIR, "amend_pairs"), { recursive: true, force: true });
  mkdirSync(join(OUT_DIR, "amend_pairs"), { recursive: true });
  const files: string[] = [];
  for (const [scenario, ids] of families) {
    const pairs: Record<string, PairBlock> = {};
    const sorted = [...ids].sort();
    for (let i = 0; i < sorted.length; i++) for (let j = i + 1; j < sorted.length; j++) pairs[`${sorted[i]}|${sorted[j]}`] = pairBlock(loaded.get(sorted[i]!)!, loaded.get(sorted[j]!)!);
    // R4 (no committed file over 5 MB): split a family's pairs into shards under 4 MB
    const keys = Object.keys(pairs);
    let part: Record<string, PairBlock> = {}, n = 0;
    const flush = () => { if (!Object.keys(part).length) return; const p = `amend_pairs/${scenario}_${String(n++).padStart(2, "0")}.json`; writeFileSync(join(OUT_DIR, p), JSON.stringify({ pairs: part }) + "\n"); files.push(p); part = {}; };
    for (const k of keys) { part[k] = pairs[k]!; if (JSON.stringify(part).length > 3_500_000) { const last = part[k]!; delete part[k]; flush(); part[k] = last; } }
    flush();
  }
  const head: AmendFile = {
    schema_version: "1.0",
    about: "The amendment bench: the paired change in added homes over five years (typical economy) between two versions of a Pennsylvania bill, each a stored full model run.",
    method: "Second version minus first, draw by draw over the 5,000 simulated futures both runs share (same seed and draws); P10, P50 and P90 of that difference, rounded to whole homes. Statewide and county figures sum each run's county draws over the five years; district figures use each run's own district draws.",
    draws: lv.draws, model_code_sha256: lv.model_code_sha256,
    data_date: dates.sort().at(-1) ?? "",
    runs: meta, bills: billFacts(), pairs: {}, pair_files: files,
  };
  writeFileSync(join(OUT_DIR, "amend.json"), JSON.stringify(head, null, 1) + "\n");
  console.log(`amend.json: ${runs.length} runs, ${files.length} pair files, data as of ${head.data_date}; sha ${createHash("sha256").update(JSON.stringify(head)).digest("hex").slice(0, 12)}`);
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
