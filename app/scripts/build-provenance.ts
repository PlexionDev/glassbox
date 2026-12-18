/**
 * Builds the provenance bundle every "Show sources" view reads (D-443): app/public/bundles/provenance.json.
 *
 * What: copies, never computes, the records a figure's sources view needs to name its inputs in plain words:
 *       - each source in the pipeline's registry (pipeline/sources.yaml, the same file docs/DATA_PROVENANCE.md's
 *         generated table is written from) that a view can name (a run's data, a bundle's own sources, a calculation
 *         step): dataset, publisher, file or table, vintage, access date, licence, the official and terms addresses;
 *       - every published run the app shows, with its command, model code, assumption versions, data mode, run-file
 *         path and SHA-256 and its data versions (source, vintage, fetch time, table SHA-256), from the committed run
 *         files (docs/generated/runs/*.json) and the run blocks of the committed answer bundles (bundles/<st>/answers.json);
 *         data versions are stored once and referred to by index, since most runs read the same tables;
 *       - which run each figures bundle's keys name (bundles/pa/workspace.json "hb2186" -> run ID), so a source line
 *         that names a bundle and a JSON Pointer resolves to its run;
 *       - for each assumption row the answer bundles show, its file, units, source, citation and evidence label, from the
 *         current assumptions/*.yaml;
 *       - for the bundles that are not run results (the permit history, the observed small-building counts), the registry
 *         sources their own records name (data/raw/<source id>/ in their file lists and source lines);
 *       - for runs whose files are generated output under outputs/ (not committed), the run file's own path, SHA-256 and
 *         reproduce block from validation/app_run_records.json (app/scripts/build-run-records.ts);
 *       - the model version (tag, commit, model code) from validation/regeneration_record.json;
 *       - for each run, how a reader remakes it from the repository: its committed quantiles
 *         (validation/repro/quantiles/<label>.json), and where the committed extracts cover the state the offline command
 *         and its measured result, with the reason reform figures differ offline and what the live command does
 *         (validation/repro/offline_record.json, tools/offline_record.py); the check command for any rerun.
 *       Text is copied with dashes turned to words and planning references removed, as every bundle builder does.
 *       A field missing in a record is left out here, and the sources view shows "not recorded" for it.
 * Run:  node app/scripts/build-provenance.ts            (writes the bundle)
 *       node app/scripts/build-provenance.ts --check    (fails when the committed bundle differs from a fresh build)
 */
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import YAML from "yaml";
import { stripPlanningDeep } from "../lib/plain.ts";
import { plainDeep } from "../lib/workspace.ts";
import type { AssumptionRecord, CommittedCopy, ProvenanceFile, RegistrySource, ReproduceRoute, RunRecord, DataVersionRecord } from "../lib/provenance.ts";

const ROOT = join(fileURLToPath(new URL(".", import.meta.url)), "..", "..");
/** D-536 follow-up: held-back states (bundles.config.json held_back) are sealed; their files are skipped by name, never opened. */
const HELD = ((JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")).held_back ?? []) as { abbr: string }[]).map((h) => h.abbr.toLowerCase());
const heldBack = (name: string): boolean => {
  const stem = (name.split("/").pop() ?? "").split(".")[0]?.toLowerCase() ?? "";
  return HELD.some((a) => stem === a || stem.startsWith(`${a}_`));
};
const OUT = join(ROOT, "app", "public", "bundles", "provenance.json");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as Record<string, unknown>;
const str = (v: unknown) => (typeof v === "string" && v.trim() ? v.trim() : typeof v === "number" ? String(v) : undefined);
const day = (v: unknown) => (v instanceof Date ? v.toISOString().slice(0, 10) : str(v));

interface RawVersion { source?: string; version?: string; fetched_at?: string; table_sha256?: string | null }
interface RawRun { run_id?: string; command?: string; model_code_sha256?: string; assumptions_versions?: string[]; data_mode?: string; data_versions?: RawVersion[]; run_json_sha256?: string }

export function buildProvenance(): ProvenanceFile {
  const reg = YAML.parse(readFileSync(join(ROOT, "pipeline", "sources.yaml"), "utf8")) as { sources: Record<string, unknown>[] };
  const sources: Record<string, RegistrySource> = {};
  for (const s of reg.sources) {
    const id = str(s.id)!;
    const row: RegistrySource = {
      dataset: str(s.name), publisher: str(s.publisher), table: tableText(s), vintage: str(s.version),
      accessed: day(s.access_date), licence: str(s.license), url: str(s.url), terms_url: str(s.terms_url),
    };
    sources[id] = Object.fromEntries(Object.entries(row).filter(([, v]) => v !== undefined)) as RegistrySource;
  }
  // D-4xx (docs lane, judging panel): the published runs still name two sources the registry has since replaced (the
  // Federal Reserve's H.15 yields, replaced by Treasury's own CSVs; the BTS National Transit Map stops, replaced by the
  // NTD Facility Inventory, D-447). Their records as the registry held them when those runs were made, so the sources
  // view names the publisher and licence instead of "not recorded".
  for (const [id, rec] of Object.entries(RETIRED_SOURCES)) if (!sources[id]) sources[id] = rec;

  const data: DataVersionRecord[] = [];
  const dataKey = new Map<string, number>();
  const dataIndex = (v: RawVersion): number => {
    const rec: DataVersionRecord = { source: v.source ?? "", vintage: str(v.version), fetched: str(v.fetched_at), sha256: str(v.table_sha256 ?? undefined) };
    const clean = Object.fromEntries(Object.entries(rec).filter(([, x]) => x !== undefined)) as DataVersionRecord;
    const k = JSON.stringify(clean);
    if (!dataKey.has(k)) { dataKey.set(k, data.length); data.push(clean); }
    return dataKey.get(k)!;
  };
  const runs: Record<string, RunRecord> = {};
  const addRun = (r: RawRun, file: string | undefined, sha: string | undefined, label: string) => {
    if (!r.run_id || runs[r.run_id]) return;
    const rec: RunRecord = {
      // r6fix (D-557): the run's own ID inside its record, so a document's hidden source tag can point at the tool's ID
      run_id: r.run_id, label, file, sha256: sha, command: str(r.command), model: str(r.model_code_sha256),
      assumptions: r.assumptions_versions, data_mode: str(r.data_mode), data: (r.data_versions ?? []).map(dataIndex),
    };
    runs[r.run_id] = Object.fromEntries(Object.entries(rec).filter(([, v]) => v !== undefined)) as RunRecord;
  };

  // one run ID per figure (pipeline/run_ids.py): a committed run extract that is the committed copy of an app run (same
  // figures; the ID differs by the --economy typical and --sensitivity skip flags only) is not a run of its own: it is
  // recorded in committed_copies under its own ID, naming the run it copies, so every view names one run for one figure
  const copies = (existsSync(join(ROOT, "validation/run_ids.json")) ? (J("validation/run_ids.json") as { runs: Record<string, RunIdAlias> }).runs : {});
  // the published run files, tied to the freeze tag by the regeneration record
  const regen = J("validation/regeneration_record.json") as { tag: { tag: string; tag_commit: string }; model_code_sha256: string; built_from_commit: string; run_files: { file: string; sha256: string; run_id: string }[] };
  for (const f of regen.run_files) {
    if (heldBack(f.file) || !existsSync(join(ROOT, f.file))) continue;
    const d = J(f.file) as { run_id?: string; reproduce?: RawRun; state_fips?: string };
    if (!d.reproduce || (d.run_id && copies[d.run_id])) continue;
    addRun({ ...d.reproduce, run_id: d.run_id ?? f.run_id }, f.file, f.sha256, runLabel(f.file));
  }
  for (const f of readdirSync(join(ROOT, "docs", "generated", "runs")).filter((n) => n.endsWith(".json") && !heldBack(n)).sort()) {
    const file = `docs/generated/runs/${f}`;
    const d = J(file) as { run_id?: string; reproduce?: RawRun };
    if (d.run_id && d.reproduce && !copies[d.run_id]) addRun({ ...d.reproduce, run_id: d.run_id }, file, undefined, runLabel(file));
  }

  // the runs the answer bundles were built from (the app's own run files, outputs/app-runs/, are not committed;
  // their run blocks are, in each answer bundle)
  const bundleRuns: Record<string, Record<string, string>> = {};
  const choiceRuns: Record<string, string[]> = {};
  const idx = J("app/public/bundles/index.json") as { states: { abbr: string; name: string }[] };
  for (const st of idx.states) {
    const p = `app/public/bundles/${st.abbr.toLowerCase()}/answers.json`;
    if (!existsSync(join(ROOT, p))) continue;
    const a = J(p) as { runs: Record<string, RawRun>; choices: { id: string; label: string; run: string }[] };
    const key = `bundles/${st.abbr.toLowerCase()}/answers.json`;
    bundleRuns[key] = {};
    for (const [k, r] of Object.entries(a.runs)) {
      const choice = a.choices.find((c) => c.run === k && k !== "current");
      addRun(r, undefined, str(r.run_json_sha256), `${st.name}, ${k === "current" ? "current law and the benchmark reforms" : choice?.label ?? k}`);
      if (r.run_id) bundleRuns[key][k] = r.run_id;
    }
    choiceRuns[key] = a.choices.map((c) => a.runs[c.run]?.run_id ?? "");
  }
  // the state pages' runs (bundles/<st>/state_panel.json): current law and, where the state has them, its own laws
  for (const st of idx.states) {
    const p = `app/public/bundles/${st.abbr.toLowerCase()}/state_panel.json`;
    if (!existsSync(join(ROOT, p))) continue;
    const sp = J(p) as { runs: Record<string, { path: string; run_id: string; sha256: string; model_code_sha256: string; command: string }> };
    const key = `bundles/${st.abbr.toLowerCase()}/state_panel.json`;
    bundleRuns[key] = {};
    for (const [k, r] of Object.entries(sp.runs)) {
      addRun({ run_id: r.run_id, command: r.command, model_code_sha256: r.model_code_sha256 }, r.path, r.sha256, `${st.name}, ${k === "current" ? "current law and the benchmark reforms" : k === "law" ? "current law with the state's own housing laws" : k}`);
      const rec = runs[r.run_id]!;
      rec.file ??= r.path; rec.sha256 ??= r.sha256;
      bundleRuns[key][k] = r.run_id;
    }
  }
  // the funnel's own run (bundles/pa/funnel_geo/index.json names it; its command is not recorded there)
  const fg = "app/public/bundles/pa/funnel_geo/index.json";
  if (existsSync(join(ROOT, fg))) {
    const r = (J(fg) as { run: { path: string; run_id: string; sha256: string } }).run;
    addRun({ run_id: r.run_id }, r.path, r.sha256, "Pennsylvania, the funnel's run (HB 2186, official settings)");
    bundleRuns["bundles/pa/funnel_geo/"] = { run: r.run_id };
  }
  const ws = J("app/public/bundles/pa/workspace.json") as { runs: Record<string, { run_id: string; path?: string }> };
  bundleRuns["bundles/pa/workspace.json"] = Object.fromEntries(Object.entries(ws.runs).map(([k, r]) => [k, r.run_id]));
  for (const [k, r] of Object.entries(ws.runs)) if (runs[r.run_id] && !runs[r.run_id]!.file && r.path) runs[r.run_id]!.file = `outputs/${r.path}`;
  const hero = J("app/public/bundles/hero.json") as { runs: Record<string, { run_id: string; path: string; sha256: string }> };
  bundleRuns["bundles/hero.json"] = Object.fromEntries(Object.entries(hero.runs).map(([k, r]) => [k, r.run_id]));
  for (const r of Object.values(hero.runs)) if (runs[r.run_id] && !runs[r.run_id]!.sha256 && !(r as { committed?: boolean }).committed) runs[r.run_id]!.sha256 = r.sha256;

  // the app's run files' own reproduce blocks, committed in validation/app_run_records.json (the files are generated
  // output, not committed): they fill each run's file path, command, model code and data versions where a bundle left them out
  const recs = existsSync(join(ROOT, "validation/app_run_records.json"))
    ? (J("validation/app_run_records.json") as { runs: { run_id: string; path: string; sha256: string; reproduce: RawRun }[] }).runs : [];
  for (const rec of recs) {
    const cur = runs[rec.run_id];
    if (!cur) continue;
    cur.file ??= rec.path;
    cur.sha256 ??= rec.sha256;
    cur.command ??= str(rec.reproduce.command);
    cur.model ??= str(rec.reproduce.model_code_sha256);
    cur.assumptions ??= rec.reproduce.assumptions_versions;
    cur.data_mode ??= str(rec.reproduce.data_mode);
    if (!cur.data.length && rec.reproduce.data_versions?.length) cur.data = rec.reproduce.data_versions.map(dataIndex);
  }

  const committedCopies: Record<string, CommittedCopy> = {};
  for (const [copyId, a] of Object.entries(copies)) {
    if (!runs[a.run_id]) throw new Error(`validation/run_ids.json: run ${a.run_id} (committed copy ${copyId}) is not named by any bundle`);
    committedCopies[copyId] = {
      run_id: a.run_id, file: a.committed_copy.file, sha256: a.committed_copy.sha256, command: a.committed_copy.command,
      quantiles: a.committed_copy.quantiles,
      note: `The same figures as run ${a.run_id}, committed so they can be read without rebuilding: ${a.figures_compared} groups of quantiles equal (${a.quantiles} and ${a.committed_copy.quantiles}). Its own ID differs because its command differs by ${a.differs_by.join(" and ")}, which adds or leaves out a reporting panel and changes no published figure.`,
    };
  }

  // how each run is remade from the repository (replication review): its committed quantiles, and the offline command
  // with its measured result where the committed extracts cover the state (tools/offline_record.py)
  const reproduceRoute = addRepro(runs, new Map(Object.entries(copies).map(([copyId, a]) => [a.run_id, copyId])));

  // the assumption rows the answer bundles show (their sensitivity panels), with each parameter's own source and
  // citation from assumptions/*.yaml (the current files; the rows' values stay the bundles')
  const wanted = new Set<string>();
  for (const st of idx.states) {
    const p = `app/public/bundles/${st.abbr.toLowerCase()}/answers.json`;
    if (!existsSync(join(ROOT, p))) continue;
    for (const c of (J(p) as { choices: { assumptions?: { id: string }[] }[] }).choices) for (const a of c.assumptions ?? []) wanted.add(a.id);
  }
  const assumptions: Record<string, AssumptionRecord> = {};
  for (const f of readdirSync(join(ROOT, "assumptions")).filter((n) => n.endsWith(".yaml")).sort()) {
    const y = YAML.parse(readFileSync(join(ROOT, "assumptions", f), "utf8")) as { parameters?: Record<string, unknown>[] };
    for (const prm of y?.parameters ?? []) {
      const id = str(prm.id);
      if (!id || !wanted.has(id) || assumptions[id]) continue;
      const rec: AssumptionRecord = { file: `assumptions/${f}`, units: str(prm.units), source: str(prm.source), citation: str(prm.citation), evidence: str(prm.evidence) };
      assumptions[id] = Object.fromEntries(Object.entries(rec).filter(([, v]) => v !== undefined)) as AssumptionRecord;
    }
  }

  // the registry sources the non-run bundles name for their own data (the permit history's files, the observed
  // small-building counts), read from the paths those bundles record (data/raw/<source id>/...)
  const RAW = /data\/raw\/(\w+)/g;
  const idsIn = (x: unknown) => [...new Set([...JSON.stringify(x).matchAll(RAW)].map((m) => m[1]!))].sort();
  const bundleSources: Record<string, string[]> = {};
  const hist = "app/public/bundles/pa/history.json";
  if (existsSync(join(ROOT, hist))) bundleSources["bundles/pa/history.json"] = idsIn((J(hist) as { files: unknown }).files);
  for (const [st, fips] of [["pa", "42"], ["nh", "33"]] as const) {
    const f = `app/public/bundles/${st}/pencils/state/${fips}.json`;
    if (existsSync(join(ROOT, f))) bundleSources[`bundles/${st}/pencils/`] = idsIn((J(f) as { observed: unknown }).observed);
  }

  // only the registry entries a view can name: the runs' data, the bundles' own sources and the calculation chains' steps
  const named = new Set<string>(Object.values(bundleSources).flat());
  for (const r of Object.values(runs)) for (const i of r.data) named.add(data[i]!.source);
  for (const st of idx.states) {
    const p = `app/public/bundles/${st.abbr.toLowerCase()}/answers.json`;
    if (!existsSync(join(ROOT, p))) continue;
    const text = JSON.stringify((J(p) as { choices: { math: unknown }[] }).choices.map((c) => c.math));
    for (const id of Object.keys(sources)) if (new RegExp(`\\b${id}\\b`).test(text)) named.add(id);
  }
  for (const id of Object.keys(sources)) if (!named.has(id)) delete sources[id];

  // parameters whose own record says they are pooled from other places (assumptions/borrowed_from.json; each listed
  // only when its YAML source or citation says so, checked by tests/app/provenance.test.ts)
  const bf = existsSync(join(ROOT, "assumptions/borrowed_from.json"))
    ? (J("assumptions/borrowed_from.json") as { parameters: Record<string, { borrowed_from: string }> }).parameters : {};
  for (const [id, x] of Object.entries(bf)) if (assumptions[id]) assumptions[id]!.borrowed_from = x.borrowed_from;

  const doc: ProvenanceFile = {
    schema_version: "1",
    about: "Records behind every sources view (app/scripts/build-provenance.ts): the source registry (pipeline/sources.yaml), the published runs and their data versions, and which run each figures bundle names. Copied, never computed.",
    model: { tag: regen.tag.tag, tag_commit: regen.tag.tag_commit, model_code: regen.model_code_sha256 },
    sources, data, runs, committed_copies: committedCopies, assumptions, bundle_runs: bundleRuns, choice_runs: choiceRuns, bundle_sources: bundleSources,
    ...(reproduceRoute ? { reproduce_route: reproduceRoute } : {}),
  };
  return noCodesDeep(stripPlanningDeep(plainDeep(doc)));
}

interface RunIdAlias { run_id: string; quantiles: string; figures_compared: number; differs_by: string[]; committed_copy: { run_id: string; file: string; sha256: string; command: string; quantiles: string } }
interface OfflineRun { label: string; published_run_id: string; offline_command: string; current_law_identical: boolean; largest_statewide_reform_p50_difference: number; result: string }

/** Fills each run's repro block from the committed quantile files and offline record; returns the route's plain text. */
function addRepro(runs: Record<string, RunRecord>, copyOf: Map<string, string> = new Map()): ReproduceRoute | undefined {
  const qdir = join(ROOT, "validation", "repro", "quantiles");
  if (!existsSync(qdir)) return undefined;
  const labelOf = new Map<string, string>();
  for (const f of readdirSync(qdir).filter((n) => n.endsWith(".json") && !heldBack(n)).sort()) {
    const q = J(`validation/repro/quantiles/${f}`) as { run: { run_id: string; label: string } };
    if (!labelOf.has(q.run.run_id)) labelOf.set(q.run.run_id, q.run.label);
  }
  const recPath = "validation/repro/offline_record.json";
  const rec = existsSync(join(ROOT, recPath))
    ? (J(recPath) as { reason: string; live_refresh: string; other_states: string; runs: OfflineRun[] }) : undefined;
  const offline = new Map((rec?.runs ?? []).map((r) => [r.published_run_id, r]));
  for (const [id, r] of Object.entries(runs)) {
    const label = labelOf.get(id);
    if (!label) continue;
    // the offline record measured the committed copy of a run's figures (validation/run_ids.json): its route is this run's
    const viaCopy = !offline.has(id) && copyOf.has(id) && offline.has(copyOf.get(id)!);
    const o = offline.get(id) ?? (viaCopy ? offline.get(copyOf.get(id)!) : undefined);
    const pct = (x: number) => `${(x * 100).toFixed(2)}%`;
    const against = viaCopy ? `the committed copy of this run's figures (run ${copyOf.get(id)})` : "the published run";
    r.repro = {
      quantiles: `validation/repro/quantiles/${label}.json`,
      ...(o ? {
        offline_command: o.offline_command,
        offline_result: o.result === "identical" ? `Every figure identical to ${against}.`
          : `${o.current_law_identical ? `Current-law figures identical to ${against} (every quantile, every county and district)` : `Current-law figures close to ${against}`}; reform figures within ${pct(o.largest_statewide_reform_p50_difference)} of it statewide (median), for the reason below.`,
      } : {}),
      check: `uv run --frozen python -m tools.repro_quantiles check <your run file> --label ${label}${o ? " --offline" : ""}`,
    };
  }
  return rec ? { reason: rec.reason, live_refresh: rec.live_refresh, other_states: rec.other_states } : undefined;
}

const RETIRED_SOURCES: Record<string, RegistrySource> = {
  fed_h15_treasury: {
    dataset: "Selected Interest Rates (H.15), Treasury constant-maturity yields, daily (the source the published runs read; since replaced by Treasury's own yield files)",
    publisher: "Board of Governors of the Federal Reserve System", table: "h15_treasury_daily.csv", vintage: "Daily series from 1962; refreshed each business day",
    accessed: "2026-10-14", licence: "Public domain (U.S. Government work)", url: "https://www.federalreserve.gov/releases/h15/",
    terms_url: "https://www.federalreserve.gov/disclaimer.htm",
  },
  bts_ntm_rail_stops: {
    dataset: "National Transit Map, rail stops (light rail, subway, commuter rail) (the source the published runs read; since replaced by the National Transit Database Facility Inventory)",
    publisher: "U.S. DOT Bureau of Transportation Statistics (National Transportation Atlas Database), from GTFS submitted by transit agencies",
    table: "ntm_rail_stops_NN.json, query pages of 2,000 stops", vintage: "Compiled 2026-03-09 (quarterly maintenance)", accessed: "2026-10-15",
    licence: "Creative Commons Attribution 3.0 United States (CC BY 3.0 US); agency GTFS submitted to the National Transit Database is public domain",
    url: "https://www.bts.gov/geospatial/national-transit-map",
  },
};

/**
 * Decision, experiment and rule codes left out of the copied text (the views show plain words; each record's own file
 * keeps its codes), with the brackets and separators they leave behind tidied. File paths and figures are untouched.
 */
const CODE = /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b/g;
// D-4xx (docs lane, judging panel): wording the sources view shows legislators. A person's name is not a source: the
// judgment is described as the project's recorded judgment, still labelled judgment; the removed evidence is described
// neutrally. Each rewrite must match (tests/app/provenance.test.ts checks the bundle carries none of the old wording).
const DISPLAY_REWRITES: [RegExp, string][] = [
  [/\(([^()]*?),?\s*Paul's decisions\)/g, "($1, recorded project decisions)"],
  [/\bsince [DE]-\d{2,3}[a-z]?\s+the\b/g, "now the"],
  [/\(Paul,\s*/g, "(project judgment, "],
  [/\(Paul\)/g, "(project judgment)"],
  [/reports\s+that were never committed, with no source URL recorded and terms never cleared;/g,
    "reports whose source addresses and terms of use could not be documented;"],
];
const DANGLING_BY = /\s+by\s+(?:[DE]-\d{2,3}[a-z]?)(?:\s*(?:,|and)\s*(?:[DE]-\d{2,3}[a-z]?))*(?=[\s;,.)]|$)/g;
function noCodes(s: string): string {
  for (const [re, to] of DISPLAY_REWRITES) s = s.replace(re, to);
  if (!CODE.test(s)) return s;
  CODE.lastIndex = 0;
  let t = s.replace(DANGLING_BY, "").replace(/\b(?:see|per)\s+(?=(?:[DE]-\d{2,3}|R1\d)\b)/g, "").replace(CODE, "");
  for (let i = 0; i < 3; i++) {
    t = t.replace(/\(\s*(?:and|,|;|\s)*\)/g, "").replace(/\(\s*[,;]\s*/g, "(").replace(/\s*[,;]\s*\)/g, ")")
      .replace(/,\s*,/g, ",").replace(/;\s*;/g, ";").replace(/\s+([,;:.])/g, "$1").replace(/ {2,}/g, " ");
  }
  return t.trim();
}
function noCodesDeep<T>(x: T): T {
  if (typeof x === "string") return noCodes(x) as T;
  if (Array.isArray(x)) return x.map(noCodesDeep) as T;
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, noCodesDeep(v)])) as T;
  return x;
}

/**
 * The publisher's tables or files a source reads: the table IDs where the registry lists them (fetch.tables), else its
 * file names with the registry's own vintage put into the pattern; the processed table's name only as a last resort.
 */
function tableText(s: Record<string, unknown>): string | undefined {
  const fetch = (s.fetch ?? {}) as { tables?: unknown; vintage?: unknown };
  if (Array.isArray(fetch.tables) && fetch.tables.length) return `Tables ${fetch.tables.map((t) => String(t).toUpperCase()).join(", ")}${fetch.vintage ? ` (${fetch.vintage} release)` : ""}`;
  const files = str(s.files);
  if (files) return fetch.vintage ? files.replaceAll("{vintage}", String(fetch.vintage)) : files;
  return str(s.table);
}

/** "docs/generated/runs/pa_hb2186.json" -> "Pennsylvania, HB 2186"; a state file -> its state name. */
function runLabel(file: string): string {
  const base = file.split("/").pop()!.replace(/\.json$/, "");
  const [st, ...rest] = base.split("_");
  const name = STATE_NAMES[st!] ?? st!.toUpperCase();
  if (!rest.length) return `${name}, current law and the benchmark reforms`;
  const what = rest.join(" ");
  const bill = /^(hb|sb)(\d+)/.exec(what);
  if (bill) return `${name}, ${bill[1]!.toUpperCase()} ${bill[2]}${what.length > bill[0].length ? ` (${what.slice(bill[0].length).trim().replace(/_/g, " ")})` : ""}`;
  return `${name}, ${what === "levers" ? "policy levers" : what}`;
}

const STATE_NAMES: Record<string, string> = {
  ak: "Alaska", al: "Alabama", ar: "Arkansas", az: "Arizona", ca: "California", co: "Colorado", ct: "Connecticut", dc: "District of Columbia", de: "Delaware",
  fl: "Florida", ga: "Georgia", hi: "Hawaii", ia: "Iowa", id: "Idaho", il: "Illinois", in: "Indiana", ks: "Kansas", ky: "Kentucky", la: "Louisiana",
  ma: "Massachusetts", md: "Maryland", me: "Maine", mi: "Michigan", mn: "Minnesota", mo: "Missouri", ms: "Mississippi", mt: "Montana", nc: "North Carolina",
  nd: "North Dakota", ne: "Nebraska", nh: "New Hampshire", nj: "New Jersey", nm: "New Mexico", nv: "Nevada", ny: "New York", oh: "Ohio", ok: "Oklahoma",
  or: "Oregon", pa: "Pennsylvania", ri: "Rhode Island", sc: "South Carolina", sd: "South Dakota", tn: "Tennessee", tx: "Texas", ut: "Utah", va: "Virginia",
  vt: "Vermont", wa: "Washington", wi: "Wisconsin", wv: "West Virginia", wy: "Wyoming",
};

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const text = JSON.stringify(buildProvenance()) + "\n";
  if (process.argv.includes("--check")) {
    const cur = existsSync(OUT) ? readFileSync(OUT, "utf8") : "";
    if (cur !== text) { console.error("app/public/bundles/provenance.json is stale: run node app/scripts/build-provenance.ts"); process.exit(1); }
    console.log("app/public/bundles/provenance.json is current");
  } else {
    writeFileSync(OUT, text);
    console.log(`wrote app/public/bundles/provenance.json (${text.length} bytes)`);
  }
}
