/**
 * One readable sources view for any figure (D-443): what the figure is, each input in plain words with its value and
 * source, the method in a few sentences with a link to the Model and Assumptions Overview, the run, the command that
 * reproduces it, and a citation ready to paste.
 *
 * What: provenanceView() turns a figure's own source lines (the file, JSON Pointer and run ID strings the panels already
 *       carry) and, where there is one, its calculation chain, into a ProvenanceView. Every value comes from a committed
 *       record: the source registry, the published runs and their data versions (app/public/bundles/provenance.json,
 *       built by app/scripts/build-provenance.ts from pipeline/sources.yaml, the run files and the answer bundles), the
 *       answer bundle's calculation chain and assumption rows, and lib/plain.ts RECORD_NAMES for the records a line
 *       names. A field a record does not hold is shown as NOT_RECORDED, never filled in; recordGaps() lists them.
 *       citation() writes the plain-text and BibTeX citation; METHODS holds the method sentences, each summarising a
 *       section of docs/MODEL_ASSUMPTIONS_OVERVIEW.md, with the section's heading (tests check the heading exists).
 * Why:  a staffer or an economist opening a figure's sources should read who published each input, which table and
 *       vintage, and how sure it is, not file paths and JSON. The exact paths, pointers and checksums stay one click
 *       further, under "Reproduce this" and "Raw data".
 * Inputs/outputs: plain objects; no I/O.
 */
import type { AssumptionRow, MathStep, RunRef } from "./answers.ts";
import { plainCodes, recordLabel, codesIn, namedCodes, RECORD_NAMES } from "./plain.ts";
import { plainText } from "./workspace.ts";

export const NOT_RECORDED = "not recorded";

// ---------- the bundle ----------

export interface RegistrySource { dataset?: string; publisher?: string; table?: string; vintage?: string; accessed?: string; licence?: string; url?: string; terms_url?: string }
export interface DataVersionRecord { source: string; vintage?: string; fetched?: string; sha256?: string }
/**
 * How a reader remakes a run from the repository (tools/offline_record.py, tools/repro_quantiles.py): its committed
 * quantiles, the offline command and the measured result where the committed extracts cover the state, and the check.
 */
export interface RunRepro { quantiles?: string; offline_command?: string; offline_result?: string; check: string }
/** A committed run extract that holds a run's figures (pipeline/run_ids.py), keyed by its own run ID: run_id is the run
 *  it copies (the one every view names), with the extract's file, SHA-256, its own command and quantiles. */
export interface CommittedCopy { run_id: string; file: string; sha256: string; command: string; quantiles: string; note: string }
export interface RunRecord { /** r6fix: the run's own ID (the key it is filed under) */ run_id?: string; label: string; file?: string; sha256?: string; command?: string; model?: string; assumptions?: string[]; data_mode?: string; data: number[]; repro?: RunRepro }
/** The offline route in plain words (validation/repro/offline_record.json): why reforms differ offline, what the live command does. */
export interface ReproduceRoute { reason: string; live_refresh: string; other_states: string }
export interface AssumptionRecord { file: string; units?: string; source?: string; citation?: string; evidence?: string; borrowed_from?: string }
export interface ProvenanceFile {
  schema_version: string;
  about: string;
  model: { tag: string; tag_commit: string; model_code: string };
  sources: Record<string, RegistrySource>;
  data: DataVersionRecord[];
  runs: Record<string, RunRecord>;
  /** Committed run extracts that copy a run's figures, by their own run ID (one run ID per figure). */
  committed_copies?: Record<string, CommittedCopy>;
  /** The assumption rows' own records (assumptions/*.yaml): units, source, citation, evidence label. */
  assumptions: Record<string, AssumptionRecord>;
  /** For a figures bundle, which run each of its keys names ("bundles/pa/workspace.json" -> { hb2186: run ID }). */
  bundle_runs: Record<string, Record<string, string>>;
  /** For an answer bundle, the run of each choice by index (a pointer /choices/3/... names the fourth choice's run). */
  choice_runs: Record<string, string[]>;
  /** Registry sources a non-run bundle's own records name ("bundles/pa/history.json", or a folder "bundles/pa/pencils/"). */
  bundle_sources: Record<string, string[]>;
  reproduce_route?: ReproduceRoute;
}

// ---------- what a view holds ----------

/** How an input is known, in the Overview's own terms (section 2, evidence labels). */
export type InputKind = "measured" | "estimated" | "borrowed" | "assumed" | "rule" | "setting" | "result";
export const KIND_WORDS: Record<InputKind, { label: string; plain: string }> = {
  measured: { label: "Measured", plain: "taken directly from a published dataset or study" },
  estimated: { label: "Estimated from data", plain: "worked out from public data, with the method recorded" },
  borrowed: { label: "Borrowed from similar places", plain: "shared from similar places where the area has no measure of its own" },
  assumed: { label: "Assumed", plain: "a modelling choice where no usable published estimate was found, given a wide range" },
  rule: { label: "Set by rule", plain: "set by the challenge rules or a statute" },
  setting: { label: "Your setting", plain: "a choice made on the page, such as the economy" },
  result: { label: "Model result", plain: "worked out by the model from the inputs below" },
};

/** The Overview's evidence labels (sourced, derived, judgment, rule, setting) as plain kinds. */
export function kindOfEvidence(evidence: string | null | undefined): InputKind {
  switch ((evidence ?? "").toLowerCase()) {
    case "sourced": return "measured";
    case "derived": return "estimated";
    case "judgment": return "assumed";
    case "rule": return "rule";
    case "setting": return "setting";
    default: return "assumed";
  }
}

export interface SourceFacts {
  id: string;
  agency: string;
  dataset: string;
  table: string;
  vintage: string;
  retrieved: string;
  /** Official address, or null when the registry holds none. */
  link: string | null;
  licence: string;
  /** SHA-256 of the table the run read, when the run records it. */
  sha256: string | null;
}

export interface InputRow {
  name: string;
  value: string;
  kind: InputKind;
  /** The registry entry behind it, when one is named. */
  source: SourceFacts | null;
  /** The source as the record words it, in plain words, when no registry entry matches. */
  note: string | null;
}

export interface RunFacts {
  name: string;
  runId: string;
  modelVersion: string;
  modelCode: string;
  /** The latest date the run's data were fetched (run files record no run date of their own). */
  dataAsOf: string;
  command: string;
  file: string;
  fileSha256: string;
  assumptions: string;
  /** The offline command (committed extracts, minutes) and its measured result; null where the extracts do not cover the state. */
  offlineCommand: string | null;
  expected: string | null;
  /** The command that compares a rerun with the committed quantiles of this run. */
  check: string | null;
  quantiles: string | null;
  route: ReproduceRoute | null;
  /** The committed run extract with the same figures (pipeline/run_ids.py), where there is one. */
  committedCopy?: { file: string; runId: string; note: string } | null;
}

export interface MethodFacts { text: string; section: string; href: string }
export interface RefFacts { record: string; file: string; pointer: string | null; served: boolean }
export interface Citation { text: string; bibtex: string; link: string }

export interface ProvenanceView {
  title: string;
  figure: string;
  what: string;
  /** Inputs the figure rests on: its calculation chain and assumptions first, then the data series the run read. */
  inputs: InputRow[];
  data: InputRow[];
  method: MethodFacts;
  runs: RunFacts[];
  refs: RefFacts[];
  records: string[];
  /** Exact source strings from the caller, verbatim, for "Reproduce this". */
  rawSources: string[];
  citation: Citation;
}

// ---------- method sentences (each summarises one section of the Overview) ----------

export const OVERVIEW = "docs/MODEL_ASSUMPTIONS_OVERVIEW.md";
export type MethodTopic = "baseline" | "reform" | "bills" | "combined" | "funnel" | "lenses" | "levers" | "history" | "fiscal" | "market" | "validation" | "nh" | "national";

export const METHODS: Record<MethodTopic, { section: string; text: string }> = {
  baseline: {
    section: "4.2 The baseline (current law)",
    text: "Each county's five years of permits start from its average over the last three years, held level. Year-to-year swings are resampled from the county's own permit history, and 5,000 simulated futures give the median and the range. Counties are added to the state future by future, so the state median sits above the sum of the county medians and above five times the recent average (in Pennsylvania by about a tenth): each county's futures lean upward, and the middle of the sums is above the sum of the middles.",
  },
  national: {
    section: "4.2 The baseline (current law)",
    text: "Each state's figure is its own published run under current law, with no reform. Each county's permits start from its average over the last three years, held level, with year-to-year swings resampled from its own history; 5,000 simulated futures give the median and the range.",
  },
  reform: {
    section: "4.3 The added homes from a reform",
    text: "For each county, the added homes are the lots the reform makes eligible, times the share of projects that would pay, times the pace of uptake seen after real reforms elsewhere, times homes per project and the share the market absorbs, less the homes that would have been built anyway. The reform and current law are run on the same 5,000 simulated futures, so the difference is the reform's effect, not luck.",
  },
  bills: {
    section: "4.5 Pennsylvania bills",
    text: "Each operative clause of the bill is classified as modelled, modelled in part, not modelled, or left to municipalities, and the modelled clauses set the run's inputs. The added homes then follow the reform method: eligible lots, the share of projects that pay, uptake, demand and the homes built anyway, over 5,000 paired futures.",
  },
  combined: {
    section: "4.5 Pennsylvania bills",
    text: "Bills combined are run together with every lot counted once. The interaction is the combined result less the sum of the bills alone, worked out future by future, with its own range. Medians do not add.",
  },
  funnel: {
    section: "4.10 From homes allowed to homes likely permitted: the funnel (Pennsylvania)",
    text: "Each area shows four stages: the homes the bill allows, the homes that fit on the land after six site checks, where small buildings were permitted in the last five years (observed, not a model estimate), and the homes likely permitted, shared from the bill run's added homes. Each site check is labelled measured, modelled, proxy or judgment.",
  },
  lenses: {
    section: "4.11 The Five Lenses for every area",
    text: "Each result is read through five tests a project must pass, in order: is it allowed, can the site handle it, does the market want it, can it be funded, and will anyone build it. Each lens is green, yellow, red or limited, read from run and law files only.",
  },
  levers: {
    section: "4.8 Policy levers",
    text: "Each stored lever setting is a full run. A setting between two stored runs is estimated from those two runs, and its error is measured against full runs held out of the grid. At its official setting every lever reproduces the published run exactly.",
  },
  history: {
    section: "3. Data Sources and Cleaning Steps",
    text: "Permit counts are the Census Bureau's Building Permits Survey totals, downloaded from the publisher with their checksums recorded. District figures share each permit-issuing place's homes over its census blocks by population.",
  },
  fiscal: {
    section: "1. Purpose and Scope",
    text: "The yearly revenue and service costs the homes in each published run would bring are shown separately for the county, the municipalities, the school districts and the state, as ranges from the run's homes under stated inputs. No net across levels is made, and the state line counts revenue only.",
  },
  market: {
    section: "4.9 Context and a companion package (not part of any estimate)",
    text: "Market readings are public national signals shown as published, with their dates and attribution. They are context only: no estimate reads them, and the economy is the one you choose.",
  },
  validation: {
    section: "7. Validation: How Well Has It Done?",
    text: "Each test was registered, with its question and its pass rule, before it was scored, and was scored once; passes and fails are both shown. Back-tests use revised historical data.",
  },
  nh: {
    section: "4.12 New Hampshire by area",
    text: "New Hampshire shows where small buildings were permitted in the last five years, from the Census Building Permits Survey, for the state, its counties, towns and districts. A town's permits count in its base House district and also in its floterial district, so floterial districts are never added into a total.",
  },
};

/** GitHub's heading anchor: lower case, punctuation other than hyphens and spaces dropped, spaces to hyphens. */
export function headingSlug(heading: string): string {
  return heading.trim().toLowerCase().replace(/[^\p{L}\p{N}\s-]/gu, "").replace(/\s/g, "-");
}

/** The repository the stable links point into, at the frozen model's tag. */
export const REPO = "https://github.com/PlexionDev/glassbox";
export function repoLink(tag: string, path: string, anchor?: string): string {
  return `${REPO}/blob/${tag}/${path}${anchor ? `#${anchor}` : ""}`;
}

export function methodFacts(topic: MethodTopic, tag: string): MethodFacts {
  const m = METHODS[topic];
  return { text: m.text, section: m.section, href: repoLink(tag, OVERVIEW, headingSlug(m.section)) };
}

// ---------- reading the source lines ----------

/** Plain names for the committed files a line points into. */
const FILE_NAMES: [RegExp, (m: RegExpExecArray) => string][] = [
  [/^bundles\/pa\/workspace\.json$/, () => "Pennsylvania figures by area and year"],
  [/^bundles\/(\w\w)\/answers\.json$/, (m) => `${stateName(m[1]!)} answer figures`],
  [/^bundles\/pa\/history\.json$/, () => "Pennsylvania permit history"],
  [/^bundles\/pa\/funnel_geo\//, () => "Pennsylvania funnel: homes allowed to homes likely permitted"],
  [/^bundles\/(\w\w)\/pencils\//, (m) => `${stateName(m[1]!)} small buildings permitted, last five years`],
  [/^bundles\/pa\/places\//, () => "Pennsylvania figures for download"],
  [/^bundles\/(\w\w)\/fiscal/, (m) => `${stateName(m[1]!)} public budgets`],
  [/^bundles\/pa\/levers/, () => "Pennsylvania policy lever results"],
  [/^bundles\/pa\/combos\.json$/, () => "Pennsylvania bills combined"],
  [/^bundles\/pa\/next_funnel\.json$/, () => "Next version of the eligible-lot study, not validated"],
  [/^bundles\/pa\/bills\.json$/, () => "Pennsylvania bill texts and status"],
  [/^bundles\/(\w\w)\/lenses\//, (m) => `${stateName(m[1]!)} Five Lenses`],
  [/^bundles\/(\w\w)\/districts\//, (m) => `${stateName(m[1]!)} district figures`],
  [/^bundles\/(\w\w)\/state_panel\.json$/, (m) => `${stateName(m[1]!)} state page figures`],
  [/^bundles\/hero\.json$/, () => "Every state's published current-law figures"],
  [/^bundles\/market\.json$/, () => "Market signals"],
  [/^bundles\/accuracy\.json$/, () => "Accuracy record"],
  [/^bundles\/scorecard\.json$/, () => "Test record"],
  [/^bundles\/display_figures\.json$/, () => "Display figures"],
  [/^docs\/generated\/runs\/(\w\w)\.json$/, (m) => `${stateName(m[1]!)} published run file`],
  [/^docs\/generated\/runs\//, () => "Published run file"],
  [/^(?:outputs\/)?app-runs\//, () => "Published run file"],
  [/^validation\/calibration_card\.json$/, () => "Calibration card"],
  [/^validation\/experiments\.json$/, () => "Register of pre-registered tests"],
  [/^validation\/registrations\//, () => "Test registration, recorded before scoring"],
  [/^validation\/accuracy\//, () => "Test result record"],
  [/^validation\//, () => "Validation record"],
];

const STATES: Record<string, string> = { pa: "Pennsylvania", nh: "New Hampshire", in: "Indiana", ks: "Kansas", ok: "Oklahoma" };
const stateName = (abbr: string) => STATES[abbr.toLowerCase()] ?? abbr.toUpperCase();

export function recordName(file: string): string {
  for (const [re, f] of FILE_NAMES) { const m = re.exec(file); if (m) return f(m); }
  return "Committed record";
}

const PATH = /\b((?:bundles|docs\/generated|validation|outputs|app-runs|assumptions|data\/frozen)\/[\w./-]*\w)(#[\w/.~-]*)?/g;
const RUN_ID = /\b(?:published )?run (?:ID )?([0-9a-f]{12})\b/g;
const HEX12 = /\b[0-9a-f]{12}\b/g;

/** Every file and JSON Pointer a line names. A bundle under bundles/ is served with the app; other records are in the repository. */
export function refsIn(line: string): RefFacts[] {
  const out: RefFacts[] = [];
  for (const m of line.matchAll(PATH)) {
    const file = m[1]!;
    if (!/\.(json|md|yaml|csv)$/.test(file) && !/\/$/.test(file)) continue;
    out.push({ record: recordName(file), file, pointer: m[2] ? m[2].slice(1) || "" : null, served: file.startsWith("bundles/") });
  }
  return out;
}

/** The run IDs a line resolves to: run IDs it names, and the runs its bundle pointers name through the bundle's keys. */
export function runsIn(p: ProvenanceFile, line: string, refs: RefFacts[]): string[] {
  const ids = new Set<string>();
  // a committed copy's own ID resolves to the run it copies (one run per figure)
  const named = (id: string) => p.runs[id] ? id : p.committed_copies?.[id]?.run_id;
  for (const m of line.matchAll(RUN_ID)) { const id = named(m[1]!); if (id) ids.add(id); }
  for (const m of line.matchAll(HEX12)) { const id = named(m[0]); if (id) ids.add(id); }
  for (const r of refs) {
    // a folder of per-area files ("bundles/pa/funnel_geo/") names one run for all of them
    const folder = Object.keys(p.bundle_runs).find((k) => k.endsWith("/") && r.file.startsWith(k));
    if (folder) { for (const id of Object.values(p.bundle_runs[folder]!)) ids.add(id); continue; }
    const keys = p.bundle_runs[r.file];
    if (keys && r.pointer) {
      const segs = r.pointer.split("/");
      const ch = segs.indexOf("choices");
      const byChoice = ch >= 0 ? p.choice_runs[r.file]?.[Number(segs[ch + 1])] : undefined;
      if (byChoice) { ids.add(byChoice); continue; }
      const hit = segs.find((s) => keys[s] && s !== "current") ?? segs.find((s) => keys[s]);
      if (hit) ids.add(keys[hit]!);
      // an answer bundle's shared context (the current-law baseline, the counties' context) is the current-law run's
      else if (r.file.endsWith("answers.json") && segs[1] === "context" && keys.current) ids.add(keys.current);
    }
  }
  return [...ids];
}

const RUN_PTR = /\bpublished run ([0-9a-f]{12}), (\/[\w/.~-]+)/g;
/**
 * "published run <id>, /<pointer>" (lib/workspace.ts citeSource): the figures bundle that names that run and holds
 * such a pointer (the area bundle for /state, /counties and /districts pointers), as a reference the raw view can read.
 */
export function runPointerRefs(p: ProvenanceFile, line: string): RefFacts[] {
  const out: RefFacts[] = [];
  for (const m of line.matchAll(RUN_PTR)) {
    const files = Object.entries(p.bundle_runs).filter(([, keys]) => Object.values(keys).includes(m[1]!)).map(([f]) => f);
    const area = /^\/(?:state|counties|districts)\b/.test(m[2]!);
    const file = files.find((f) => (area ? f.endsWith("workspace.json") : f.endsWith("answers.json"))) ?? files[0];
    if (file) out.push({ record: recordName(file), file, pointer: m[2]!, served: file.startsWith("bundles/") });
  }
  return out;
}

// ---------- sources and runs ----------

const or = (v: string | null | undefined) => (v && v.trim() ? plainCodes(plainText(v)) : NOT_RECORDED);
const dateOf = (iso: string | undefined) => (iso ? iso.slice(0, 10) : undefined);

export function sourceFacts(p: ProvenanceFile, id: string, version?: DataVersionRecord): SourceFacts {
  const s = p.sources[id];
  return {
    id,
    agency: or(s?.publisher),
    dataset: or(s?.dataset),
    table: or(s?.table),
    vintage: or(version?.vintage ?? s?.vintage),
    retrieved: version?.fetched ? dateOf(version.fetched)! : s?.accessed ? `${s.accessed} (address checked)` : NOT_RECORDED,
    link: s?.url ?? null,
    licence: or(s?.licence),
    sha256: version?.sha256 ?? null,
  };
}

/** A data series a record names that the source registry does not list, named by its identifier in words. */
const unregistered = (id: string) => `A data series not in the source registry (${id.replace(/_/g, " ")})`;

/** The data series a run read, each with its registry entry. */
export function dataInputs(p: ProvenanceFile, runId: string): InputRow[] {
  const r = p.runs[runId];
  if (!r) return [];
  return r.data.map((i) => p.data[i]!).filter(Boolean).map((v) => {
    const f = sourceFacts(p, v.source, v);
    return { name: f.dataset === NOT_RECORDED ? unregistered(v.source) : f.dataset, value: f.vintage, kind: "measured" as InputKind, source: f, note: null };
  });
}

export function runFacts(p: ProvenanceFile, runId: string): RunFacts {
  const r = p.runs[runId];
  const dates = (r?.data ?? []).map((i) => p.data[i]?.fetched).filter((x): x is string => !!x).sort();
  const sameModel = r?.model && r.model === p.model.model_code;
  return {
    name: r ? plainCodes(r.label) : NOT_RECORDED,
    runId,
    modelVersion: sameModel ? p.model.tag : r?.model ? "an earlier model version" : NOT_RECORDED,
    modelCode: r?.model ?? NOT_RECORDED,
    dataAsOf: dates.length ? dateOf(dates[dates.length - 1])! : NOT_RECORDED,
    command: r?.command ?? NOT_RECORDED,
    file: r?.file ?? NOT_RECORDED,
    fileSha256: r?.sha256 ?? NOT_RECORDED,
    assumptions: r?.assumptions?.length ? r.assumptions.join(", ") : NOT_RECORDED,
    offlineCommand: r?.repro?.offline_command ?? null,
    expected: r?.repro?.offline_result ?? null,
    check: r?.repro?.check ?? null,
    quantiles: r?.repro?.quantiles ?? null,
    route: p.reproduce_route ?? null,
    committedCopy: ((c) => c ? { file: c[1].file, runId: c[0], note: c[1].note } : null)(Object.entries(p.committed_copies ?? {}).find(([, x]) => x.run_id === runId)),
  };
}

/** A run named by an answer bundle's own run block (used before the provenance bundle has loaded, and as a check). */
export function runFactsFromRef(run: RunRef, label: string, tag: string, modelCode: string): RunFacts {
  const dates = run.data_versions.map((d) => d.fetched_at).filter((x): x is string => !!x).sort();
  return {
    name: label, runId: run.run_id,
    modelVersion: run.model_code_sha256 === modelCode ? tag : "an earlier model version",
    modelCode: run.model_code_sha256, dataAsOf: dates.length ? dates[dates.length - 1]!.slice(0, 10) : NOT_RECORDED,
    command: run.command, file: NOT_RECORDED, fileSha256: run.run_json_sha256 ?? NOT_RECORDED, assumptions: run.assumptions_versions.join(", "),
    offlineCommand: null, expected: null, check: null, quantiles: null, route: null,
  };
}

// ---------- inputs from a calculation chain ----------

/** One step of a calculation chain as an input row: its registry source when the step names one. */
export function stepInput(p: ProvenanceFile | null, s: MathStep, runId?: string): InputRow {
  const src = s.source ?? "";
  // a registry source the step names, or one of the run's own data series whose name starts with a word the step uses
  // ("fed_h15 / treasury_yields_annual" names the run's fed_h15_treasury series)
  const runData = p && runId ? (p.runs[runId]?.data ?? []).map((i) => p.data[i]!).filter(Boolean) : [];
  const words = src.split(/[^\w]+/).filter((w) => w.length >= 6 && w.includes("_"));
  const inRegistry = p ? Object.keys(p.sources).filter((id) => new RegExp(`\\b${id}\\b`).test(src)).sort((a, b) => b.length - a.length)[0] : undefined;
  const id = inRegistry ?? runData.find((v) => words.some((w) => v.source === w || v.source.startsWith(`${w}_`)))?.source;
  const version = id ? runData.find((v) => v.source === id) : undefined;
  const isResult = /^(?:result\b|full distribution|by year|current law\b)/i.test(s.label);
  return {
    name: plainCodes(s.label),
    value: plainText(s.value),
    kind: isResult ? "result" : id ? "measured" : "estimated",
    source: id && p ? sourceFacts(p, id, version) : null,
    note: id ? null : src ? plainSourceNote(src) : null,
  };
}

/** A record's own wording of where a value comes from, with field names and codes turned to plain words. */
export function plainSourceNote(src: string): string {
  const t = plainCodes(src)
    .replace(/\brun JSON\b/g, "the run file")
    .replace(/\b[a-z]+(?:_[a-z0-9]+)+(?:\.[a-z0-9_]+)*\b/g, (w) => w.replace(/[._]/g, " "))
    .replace(/\s{2,}/g, " ").trim();
  return t || NOT_RECORDED;
}

export function assumptionInput(a: AssumptionRow, fmt: (v: number) => string, rec?: AssumptionRecord): InputRow {
  const units = rec?.units ? ` (${plainText(rec.units)})` : "";
  const src = [rec?.source, rec?.citation].filter((x): x is string => !!x).map((x) => plainCodes(plainText(x))).filter(Boolean);
  return {
    name: plainCodes(a.label),
    value: `range ${fmt(a.low_value)} to ${fmt(a.high_value)}${units}; across that range the median moves from ${Math.round(a.result_at_low).toLocaleString("en-US")} to ${Math.round(a.result_at_high).toLocaleString("en-US")} homes`,
    kind: rec?.borrowed_from ? "borrowed" : kindOfEvidence(a.evidence),
    source: null,
    note: rec?.borrowed_from ? `Borrowed from ${plainCodes(plainText(rec.borrowed_from))}. ${src.join(". ")}${rec ? ` (${rec.file})` : ""}` : src.length ? `${src.join(". ")}${rec ? ` (${rec.file})` : ""}` : NOT_RECORDED,
  };
}

// ---------- the citation ----------

export function citation(o: { title: string; figure: string; what: string; tag: string; modelCode: string; runIds: string[]; link: string; accessed: string }): Citation {
  const runs = o.runIds.length ? `, run${o.runIds.length > 1 ? "s" : ""} ${o.runIds.join(" and ")}` : "";
  const year = o.accessed.slice(0, 4);
  const sentence = (s: string) => { const t = s.trim(); return t ? `${t.charAt(0).toUpperCase()}${t.slice(1)}${/[.!?]$/.test(t) ? "" : "."}` : ""; };
  const figure = sentence(o.figure), what = sentence(o.what), title = o.title.replace(/[.\s]+$/, "");
  const text = `Glassbox Housing (${year}). ${title}. ${figure === `${title}.` ? "" : `${figure} `}${what} Model version ${o.tag} (model code ${o.modelCode})${runs}. ${o.link} (accessed ${o.accessed}).`;
  const key = `glassbox_${(o.runIds[0] ?? o.modelCode)}_${slugKey(title)}`;
  const esc = (s: string) => s.replace(/([{}%&#_$])/g, "\\$1");
  const bibtex = [
    `@misc{${key},`,
    `  author       = {{Glassbox Housing}},`,
    `  title        = {{${esc(title)}}},`,
    `  year         = {${year}},`,
    `  howpublished = {\\url{${o.link}}},`,
    `  note         = {${esc(`${figure === `${title}.` ? "" : `${figure} `}${what} Model version ${o.tag}, model code ${o.modelCode}${runs}.`)} Accessed ${o.accessed}},`,
    `}`,
  ].join("\n");
  return { text, bibtex, link: o.link };
}

const slugKey = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40);

// ---------- the view ----------

export interface ViewInput {
  p: ProvenanceFile;
  /** The panel's source lines, as the panel carries them. */
  lines: string[];
  /** Codes the panel names besides those in its lines (shown as the records' plain names). */
  codes?: string[];
  title: string;
  figure: string;
  what: string;
  topic: MethodTopic;
  /** Exact source strings a caller holds (a bundle path with a dotted pointer, say), shown verbatim under "Reproduce this". */
  rawSources?: string[];
  /** Calculation chain and assumption rows, when the figure has them. */
  steps?: MathStep[];
  assumptions?: AssumptionRow[];
  fmt?: (v: number) => string;
  /** The page address the citation links to, and the date it is read on (YYYY-MM-DD). */
  link: string;
  accessed: string;
  runIds?: string[];
}

export function provenanceView(v: ViewInput): ProvenanceView {
  const refs = [...v.lines, ...(v.rawSources ?? [])].flatMap((l) => [...runPointerRefs(v.p, l), ...refsIn(l)]);
  const seen = new Set<string>();
  const uniqRefs = refs.filter((r) => { const k = `${r.file}#${r.pointer}`; if (seen.has(k)) return false; seen.add(k); return true; });
  const ids = [...new Set([...(v.runIds ?? []), ...[...v.lines, ...(v.rawSources ?? [])].flatMap((l) => runsIn(v.p, l, refsIn(l)))])];
  const runs = ids.map((id) => runFacts(v.p, id));
  const first = ids[0];
  const inputs: InputRow[] = [
    ...(v.steps ?? []).map((s) => stepInput(v.p, s, first)),
    ...[...(v.assumptions ?? [])].sort((x, y) => y.swing - x.swing).map((a) => assumptionInput(a, v.fmt ?? ((x) => String(Math.round(x * 1000) / 1000)), v.p.assumptions?.[a.id])),
  ];
  // the data series every named run read, once each
  const dataSeen = new Set<string>();
  const data: InputRow[] = [];
  const bundleData = uniqRefs.flatMap((r) => Object.entries(v.p.bundle_sources ?? {}).filter(([k]) => r.file === k || (k.endsWith("/") && r.file.startsWith(k))).flatMap(([, ids]) => ids))
    .map((sid): InputRow => { const f = sourceFacts(v.p, sid); return { name: f.dataset === NOT_RECORDED ? unregistered(sid) : f.dataset, value: f.vintage, kind: "measured", source: f, note: null }; });
  for (const d of [...bundleData, ...ids.flatMap((id) => dataInputs(v.p, id))]) { const k = `${d.source?.id}|${d.value}`; if (!dataSeen.has(k)) { dataSeen.add(k); data.push(d); } }
  const codes = [...new Set([...(v.codes ?? []), ...v.lines.flatMap(codesIn)])].sort();
  const records = codes.filter((c) => RECORD_NAMES[c] || /^[DER]/.test(c)).map((c) => plainRecord(recordLabel(c)));
  return {
    title: v.title, figure: v.figure, what: v.what, inputs, data,
    method: methodFacts(v.topic, v.p.model.tag),
    runs, refs: uniqRefs, records, rawSources: v.rawSources ?? [],
    citation: citation({ title: v.title, figure: v.figure, what: v.what, tag: v.p.model.tag, modelCode: v.p.model.model_code, runIds: ids, link: v.link, accessed: v.accessed }),
  };
}

/** "decision record: X (docs/DECISIONS.md)" -> "Decision record: X, in docs/DECISIONS.md". */
function plainRecord(label: string): string {
  const m = /^([^:]+): (.*) \(([^()]+)\)$/.exec(label);
  if (!m) return label;
  return `${m[1]![0]!.toUpperCase()}${m[1]!.slice(1)}: ${m[2]}`;
}

/**
 * A record's value for the raw view: every string with dashes as words and each decision or test code as the plain name
 * of its record (the D-433 convention for sources views); numbers, keys and structure unchanged.
 */
export function readableDeep(x: unknown): unknown {
  if (typeof x === "string") return namedCodes(plainText(x));
  if (Array.isArray(x)) return x.map(readableDeep);
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, readableDeep(v)]));
  return x;
}

/** A JSON Pointer's value in a parsed document, or undefined. */
export function atPointer(doc: unknown, pointer: string): unknown {
  if (!pointer) return doc;
  let cur: unknown = doc;
  for (const raw of pointer.replace(/^\//, "").split("/")) {
    const k = raw.replace(/~1/g, "/").replace(/~0/g, "~");
    if (cur && typeof cur === "object" && k in (cur as Record<string, unknown>)) cur = (cur as Record<string, unknown>)[k];
    else return undefined;
  }
  return cur;
}

// ---------- gaps, for the report and the tests ----------

/** Every field the records do not hold, as one line each, so it can be filled at the source. */
export function recordGaps(p: ProvenanceFile): string[] {
  const out: string[] = [];
  const fields: [keyof RegistrySource, string][] = [["publisher", "publisher"], ["dataset", "dataset name"], ["table", "file or table"], ["vintage", "vintage"], ["accessed", "access date"], ["licence", "licence"], ["url", "official address"]];
  const used = new Set<string>();
  for (const r of Object.values(p.runs)) for (const i of r.data) used.add(p.data[i]!.source);
  for (const id of [...used].sort()) {
    const s = p.sources[id];
    if (!s) { out.push(`${id}: read by the published runs but not in the source registry (pipeline/sources.yaml) (not filled here: a new registry entry needs validation/vintage_register.json rebuilt by tools/vintage_register.py, which reads sealed retrocast records)`); continue; }
    for (const [k, w] of fields) if (!s[k]) out.push(`${id}: no ${w} in pipeline/sources.yaml`);
  }
  for (const [k, ids] of Object.entries(p.bundle_sources ?? {})) for (const id of ids) if (!p.sources[id]) out.push(`${id}: named by ${k} but not in the source registry (pipeline/sources.yaml) (not filled here: a new registry entry needs validation/vintage_register.json rebuilt by tools/vintage_register.py, which reads sealed retrocast records)`);
  const noSha = new Set<string>(), noFetch = new Set<string>();
  for (const d of p.data) { if (!d.sha256) noSha.add(d.source); if (!d.fetched) noFetch.add(d.source); }
  for (const id of [...noSha].sort()) out.push(`${id}: some runs record no table SHA-256 for it`);
  for (const id of [...noFetch].sort()) out.push(`${id}: some runs record no fetch time for it`);
  const noCmd = Object.entries(p.runs).filter(([, r]) => !r.command).map(([id]) => id);
  if (noCmd.length) out.push(`runs ${noCmd.join(", ")}: no command recorded in any committed record`);
  const noFile = Object.entries(p.runs).filter(([, r]) => !r.file).map(([id]) => id);
  if (noFile.length) out.push(`runs ${noFile.join(", ")}: no committed run file path recorded`);
  const noSha256 = Object.entries(p.runs).filter(([, r]) => !r.sha256).map(([id]) => id);
  if (noSha256.length) out.push(`runs ${noSha256.join(", ")}: no run-file SHA-256 recorded`);
  const uncommitted = Object.entries(p.runs).filter(([, r]) => r.file?.startsWith("outputs/")).map(([id]) => id);
  if (uncommitted.length) out.push(`runs ${uncommitted.join(", ")}: run file under outputs/ is generated output and is not committed; each is recorded in validation/app_run_records.json by its SHA-256, with the command that rebuilds it and the committed quantiles a rerun must match`);
  const noData = Object.entries(p.runs).filter(([, r]) => !r.data.length).map(([id]) => id);
  if (noData.length) out.push(`runs ${noData.join(", ")}: no data versions in any committed record`);
  out.push("every run: no run date recorded in the run file (the view shows the latest data fetch date instead)");
  return out;
}
