/**
 * Builds the app's state bundles from run JSON (cli/run.ts output), for the states listed in app/bundles.config.json.
 *
 * What: for each configured state, reads outputs/app-runs/<abbr>-<run>/run_<fips>.json (one folder per run the
 *       state's choices need) and writes app/public/bundles/<abbr>/answers.json (guided answer, comparison,
 *       Show the math, precomputed sensitivity panel, reproduce blocks) and, where configured, a district bundle
 *       (contract.ts: manifest.json, draws.json in summaries mode; no long-range file, D-271). Writes bundles/index.json.
 *       Copies numbers from the runs; the only arithmetic is the district allocation (below), stated on screen.
 * Why:  the app shows numbers from committed bundles only: no server, no runtime fetch outside its own origin
 *       (D-094, PRIVACY RULES §00). Adding a state is a configuration change (Paul, 2026-10-18).
 * No-inspection rule (D-157): a state listed in validation/no_inspection.json is refused before any of its runs is
 *       read, and the Vite build check (no-inspection-check.ts) refuses any bundle that names one.
 * District allocation (D-205): each district's P10 / P50 / P90 are the run's own district_increments percentiles,
 *       computed from the district's draws (county draws × the district's population share, summed draw by draw);
 *       never sums of county percentiles. The run checks that districts add to the state in every draw.
 * Labels (D-174): the odds and confidence rules in app/display_rules.json are copied into every bundle; each choice's
 *       data-tier grade (ledger tier, eligible-lot confidence) and validation grade (humming report) are worked out here.
 * Shapes: where configured and built (districts.app_shapes), the simplified TIGER boundaries and district table are
 *       copied into the district bundle, and the run's ACS district shares are compared with the D-081 crosswalk.
 * Run:  node app/scripts/build-bundles.ts [--run] [--only PA,NH] [--lenses-only] [--labels-only]
 *       --labels-only rewrites only each choice's label texts (read_first, sensitivity_note, already_law) in the
 *       committed answers.json (lane f6/headline; the runs did not change).
 *       --lenses-only rewrites only each choice's Five Lenses line in the committed answers.json (D-410).
 *       --run first runs each missing run (node cli/run.ts --state <fips> <run_flags> <args> --out-dir <folder>; ~1 min each).
 */
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Chamber, DistrictDetail, ScenarioDef, Summary } from "../lib/contract.ts";
import { ECONOMIES, dataGrade, validationGrade, type AnswersFile, type AssumptionRow, type Choice, type DisplayRules, type Economy, type LeverRow, type MathStep, type Quant, type RetrocastRow, type RunRef, type SeparateLine } from "../lib/answers.ts";
import { type RunDistrict, type RunWithLongRange } from "./long-range-lib.ts";
import { loadMaskedStates } from "./no-inspection-check.ts";
import { buildIndex } from "./build-index.ts";
import { districtCountyShares } from "../../cli/demographics-county.ts";
import { CODE_PATHS, freezeTagAtHead, treeClean } from "../../cli/freeze-tag.ts";
import { range } from "../../model/src/stats.ts";
import { LENS_NAMES, OUTCOME_WORDS, type LensArea } from "../lib/funnel.ts";
import { decodeLensArea } from "../lib/lensFormat.ts";
import { stripPlanningDeep } from "../lib/plain.ts";
import { rulingsProblems } from "../lib/rulings.ts";
import { REFORM_TEST_LINE } from "../lib/resultLabels.ts";
import { DISTRICT_SPLIT, DISTRICT_SPLIT_LIMIT } from "../lib/select.ts";

/** The states built before the rollout; they get the label requirement once the labels lane's wording is merged. */
const EARLIER_STATES = new Set(["PA", "NH", "IN", "KS", "OK"]);

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

export interface ChoiceConfig {
  id: string; kind: "bill" | "reform"; label: string; description: string; run: string; scenario: string;
  sensitivity?: string; sensitivity_basis?: string; separate_lines?: string[]; cost_only?: boolean;
  /** Shown with the label when the figures are another scenario's (e.g. HB 2186 shown with the ADU benchmark). */
  stand_in?: string;
  /** A bill choice's definition, bills/definitions/<bill>.json; its run's flags are that bill's overlay command (D-175). */
  bill?: string;
}
export interface StateConfig {
  fips: string; abbr: string; name: string;
  runs?: Record<string, string[]>;
  choices?: ChoiceConfig[];
  extra_choices?: ChoiceConfig[];
  /** shapes: folder written by `uv run python -m districts.app_shapes --state <abbr>` (D-081 boundaries, simplified). */
  districts?: { run: string; shapes?: string; names?: Record<string, string>;
    /** reach_reading: the reading the bill's reach rests on, stated with the exclusion (D-204: SB 1346's counsel caveat). */
    scenarios: { choice: string; bill: string; chamber_of_origin?: Chamber; reach_reading?: string }[];
    /** D-271: per-district paired differences (choice a minus choice b) from the two runs' district draws. */
    differences?: { id: string; a: string; b: string }[] };
}
export interface BundlesConfig {
  runs_dir: string; out_dir: string; default_choices: ChoiceConfig[]; states: StateConfig[];
  /** Flags added to every run (E-134: --economy typical, so each run carries the three economies). */
  run_flags?: string[];
  /** Odds and confidence display rules (D-174). */
  display_rules: string;
  /** D-460 (states lane): states held back with an on-screen label (Montana, a sealed test until after the product freeze). */
  held_back?: { fips: string; abbr: string; name: string; label: string }[];
}

/** Inputs to the confidence label that are not in the run: the display rules, the ledger tier and the humming report. */
export interface LabelInputs { rules: DisplayRules; tier: string; retrocasts: RetrocastRow[]; levers: LeverRow[] }

/** The state's "tool runs at" tier from the ledger's coverage matrix (reads that state's row only). */
export function ledgerTier(rows: { state: string; tool_runs_at: string }[], abbr: string): string {
  const r = rows.find((x) => x.state === abbr);
  if (!r) throw new Error(`data-catalog/coverage-matrix.json has no row for ${abbr}`);
  return r.tool_runs_at.split(" ")[0]!;
}

export function loadLabelInputs(cfg: BundlesConfig, abbr: string): LabelInputs {
  const rules = JSON.parse(readFileSync(join(ROOT, cfg.display_rules), "utf8")) as DisplayRules;
  const matrix = JSON.parse(readFileSync(join(ROOT, rules.confidence.data.ledger_file), "utf8")) as { state: string; tool_runs_at: string }[];
  const humming = JSON.parse(readFileSync(join(ROOT, rules.confidence.validation.file), "utf8")) as { criteria: { id: number; retrocasts?: RetrocastRow[]; levers?: LeverRow[] }[] };
  const c5 = humming.criteria.find((c) => c.id === 5), c8 = humming.criteria.find((c) => c.id === 8);
  if (!c5?.retrocasts || !c8?.levers) throw new Error(`${rules.confidence.validation.file}: criteria 5 (retrocasts) and 8 (levers) are needed`);
  return { rules, tier: ledgerTier(matrix, abbr), retrocasts: c5.retrocasts, levers: c8.levers };
}

/** The states to build, in config order. Throws on a no-inspection state (D-157) or a duplicate. */
export function planStates(cfg: BundlesConfig, masked: { fips: string; abbr: string; name: string }[], only?: string[]): StateConfig[] {
  const seen = new Set<string>();
  for (const s of cfg.states) {
    if (!/^\d{2}$/.test(s.fips) || !s.abbr || !s.name) throw new Error(`bundles config: state entries need fips (2 digits), abbr and name`);
    if (seen.has(s.fips)) throw new Error(`bundles config: ${s.abbr} is listed twice`);
    seen.add(s.fips);
    const h = (cfg.held_back ?? []).find((x) => x.fips === s.fips || x.abbr === s.abbr);
    if (h) throw new Error(`bundles config lists ${h.name}, which is held back (${h.label}): its bundle cannot be built`);
    const m = masked.find((x) => x.fips === s.fips || x.abbr === s.abbr);
    if (m) throw new Error(`bundles config lists ${m.name}, a no-inspection state (D-157, validation/no_inspection.json): its bundle cannot be built until the rule is lifted`);
  }
  return only?.length ? cfg.states.filter((s) => only.includes(s.abbr)) : cfg.states;
}

export function choicesFor(cfg: BundlesConfig, s: StateConfig): ChoiceConfig[] {
  return [...(s.choices ?? cfg.default_choices), ...(s.extra_choices ?? [])];
}
export function runsFor(s: StateConfig): Record<string, string[]> {
  return s.runs ?? { current: [] };
}
export function runFolder(cfg: BundlesConfig, s: StateConfig, key: string): string {
  return join(ROOT, cfg.runs_dir, `${s.abbr.toLowerCase()}-${key}`);
}

// ------------------------------------------------------------------ run JSON reading (loose: the run format grows)
type Q = Quant & Record<string, unknown>;
type AnyRec = Record<string, any>;
const q3 = (x: AnyRec | undefined | null): Quant | null => {
  if (!x || typeof x.p50 !== "number") return null;
  const out: Quant = { p10: x.p10, p50: x.p50, p90: x.p90 };
  if (x.quantiles && typeof x.quantiles === "object") out.quantiles = { ...x.quantiles };
  return out;
};
const fmt = (n: number, d = 0): string => n.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: 0 });
/** A per-home count in plain words: a run writes it as a number or as a range ({p10, p50, p90}); never "[object Object]". */
export const perHome = (x: unknown): string => {
  if (typeof x === "number") return fmt(x, 2);
  const r = x as { p10?: unknown; p50?: unknown; p90?: unknown } | null | undefined;
  if (r && typeof r.p50 === "number") return typeof r.p10 === "number" && typeof r.p90 === "number" ? `${fmt(r.p50, 2)} (range ${fmt(r.p10, 2)} to ${fmt(r.p90, 2)})` : fmt(r.p50, 2);
  return "not recorded";
};
/** Dollars per home in plain words: a number, a range ({p10, p50, p90}) or a table by kind (urban, suburban, rural). */
export const dollarsPerHome = (x: unknown): string => {
  const d = (n: number) => `$${fmt(n)}`;
  if (typeof x === "number") return d(x);
  const r = x as Record<string, unknown> | null | undefined;
  if (r && typeof r === "object" && typeof r.p50 === "number") return typeof r.p10 === "number" && typeof r.p90 === "number" ? `${d(r.p50)} (range ${d(r.p10)} to ${d(r.p90)})` : d(r.p50);
  if (r && typeof r === "object") {
    const parts = Object.entries(r).map(([k, v]) => { const t = dollarsPerHome(v); return t === "not recorded" ? null : `${k.replace(/_/g, " ")}: ${t}`; }).filter((t): t is string => t !== null);
    if (parts.length) return parts.join("; ");
  }
  return "not recorded";
};
const rangeText = (x: Quant): string => `range ${fmt(x.p10)} to ${fmt(x.p90)}, median ${fmt(x.p50)}`;

// The parts of an all-types ADU headline (D-175; Paul, 2026-10-18): detached ADUs (the benchmark) and the ADU-types
// variant's types (D-076, E-053), each shown as its own line inside the headline.
const ADU_TYPE_LINES: Record<string, { component?: string; label: string }> = {
  adu_detached: { label: "Detached ADUs (the ADU benchmark)" },
  adu_garage_conversion: { component: "garage_conversion", label: "Garage conversions" },
  adu_interior_conversion: { component: "interior_conversion_or_junior_adu", label: "Interior conversions" },
  adu_attached_addition: { component: "attached_addition", label: "Attached additions" },
};

function scenarioBlock(run: AnyRec, key: string): AnyRec | null {
  if (key === "single_stair_scenario") return run.single_stair_scenario ?? null;
  if (key === "approval_clock") return run.approval_clock_scenario ?? null;
  if (key === "adu_all_types") return run.adu_all_types_scenario ?? null;
  const t = ADU_TYPE_LINES[key];
  // D-288: a run with the shared lot ledger carries each type's homes on the shared lots in adu_all_types_scenario.parts.
  // Only D-288 runs carry parts_on_shared_lots; older runs keep the standalone paths below.
  const all = run.adu_all_types_scenario as AnyRec | undefined;
  const shared = all?.parts_on_shared_lots?.[t?.component ?? "detached"]?.five_year_total as AnyRec | undefined;
  if (t && shared?.p50 !== undefined) {
    return { label: t.label, increment_vs_baseline: { five_year_total: shared }, adu_type_line: true,
      what_if: t.component ? "From the ADU-types variant (D-076, E-053), not the contest benchmark; on the shared lot inventory (D-288)." : "One detached ADU of at least 600 sq ft per single-family lot (the contest benchmark), on the shared lot inventory (D-288).",
      source_path: `adu_all_types_scenario.parts_on_shared_lots.${t.component ?? "detached"}.five_year_total` };
  }
  if (t) {
    if (!t.component) {
      const det = (run.scenarios as AnyRec[] | undefined)?.find((s) => s.scenario === "adu_benchmark");
      if (!det) return null;
      return { label: t.label, increment_vs_baseline: det.increment_vs_baseline, adu_type_line: true,
        what_if: "One detached ADU of at least 600 sq ft per single-family lot (the contest benchmark).", source_path: "scenarios[adu_benchmark].increment_vs_baseline.five_year_total" };
    }
    const v = run.adu_types_variant as AnyRec | undefined;
    const f = v?.components?.[t.component]?.five_year_total;
    if (!f) return null;
    return { label: t.label, method: String(v!.method ?? ""), increment_vs_baseline: { five_year_total: f }, adu_type_line: true,
      what_if: "From the ADU-types variant (D-076, E-053), not the contest benchmark.",
      source_path: `adu_types_variant.components.${t.component}.five_year_total` };
  }
  return (run.scenarios as AnyRec[] | undefined)?.find((s) => s.scenario === key) ?? null;
}

/** D-169 / E-134: a run made with --economy carries `economy_conditions.conditions.<economy>` with `baseline_five_year`
 *  and `increments_five_year.<scenario>` (statewide P10 / P50 / P90). Typical comes from the main block, which also has
 *  the percentile grid; the block's typical entry must equal it. Scenarios the block does not list (single-stair, the
 *  separate lines) have typical only. An older shape (`economic_conditions` or `economy`, each economy holding
 *  `baseline.five_year_total` and `scenarios[]`) is still read. */
export function economyResults(run: AnyRec, scenario: string): Choice["conditions"] {
  const out: Choice["conditions"] = {};
  const main = scenarioBlock(run, scenario);
  const five = q3(main?.increment_vs_baseline?.five_year_total), base = q3(run.baseline?.five_year_total);
  if (five && base) out.typical = { five_year: five, baseline_five_year: base };
  const ec = run.economy_conditions as AnyRec | undefined;
  if (ec?.conditions && typeof ec.conditions === "object") {
    for (const e of ECONOMIES) {
      const b = ec.conditions[e] as AnyRec | undefined;
      const f = q3(b?.increments_five_year?.[scenario]), bb = q3(b?.baseline_five_year);
      if (!f || !bb) continue;
      if (e === "typical") {
        if (out.typical && !(sameRange(out.typical.five_year, f) && sameRange(out.typical.baseline_five_year, bb))) throw new Error(`economy_conditions.typical differs from the main block for ${scenario}`);
        continue;
      }
      // An increment the economy does not move (ADU, missing middle and TOD read no baseline; E-134) reuses typical's
      // result with its percentile grid, so the odds do not differ by grid resolution alone (review, D-174).
      const same = !!out.typical && sameRange(out.typical.five_year, f);
      // E-135 (stageD/recess): the downturn may carry a stress path for some mechanisms; its label goes on screen.
      const sp = b!.stress_path as AnyRec | undefined;
      const applies = Array.isArray(sp?.applies_to) && (sp.applies_to as string[]).some((x) => x === scenario || x.startsWith(`${scenario} `));
      out[e] = { five_year: same ? out.typical!.five_year : f, baseline_five_year: bb, same_as_typical: same, ...(applies && typeof sp?.label === "string" ? { stress_label: sp.label } : {}) };
    }
    return out;
  }
  const block = (run.economic_conditions ?? run.economy) as AnyRec | undefined;
  if (block && typeof block === "object") {
    for (const e of ECONOMIES) {
      if (e === "typical" && out.typical) continue;
      const b = (block[e] ?? block.conditions?.[e]) as AnyRec | undefined;
      if (!b) continue;
      const sc = scenario === "single_stair_scenario" ? b.single_stair_scenario : (b.scenarios as AnyRec[] | undefined)?.find((s) => s.scenario === scenario);
      const f = q3(sc?.increment_vs_baseline?.five_year_total), bb = q3(b.baseline?.five_year_total);
      if (f && bb) out[e] = { five_year: f, baseline_five_year: bb };
    }
  }
  return out;
}

/** Flag/value pairs of `flags` (e.g. ["--economy", "typical", "--set", "a=1"]) that the run's reproduce command lacks,
 *  compared token by token ("--flag=value" is read as "--flag value"; a value may start with "-" if it is a number). */
export function missingRunFlags(command: string, flags: string[]): string[] {
  const pairs = (toks: string[]): string[] => {
    const t = toks.flatMap((x) => (/^--[^=]+=/.test(x) ? [x.slice(0, x.indexOf("=")), x.slice(x.indexOf("=") + 1)] : [x]));
    const out: string[] = [];
    for (let i = 0; i < t.length; i++) {
      if (!t[i]!.startsWith("--")) continue;
      const v = t[i + 1];
      const isValue = v !== undefined && (!v.startsWith("-") || /^-\d/.test(v));
      out.push(isValue ? `${t[i]} ${v}` : t[i]!);
      if (isValue) i++;
    }
    return out;
  };
  const have = new Set(pairs(command.split(/\s+/).filter(Boolean)));
  return pairs(flags).filter((f) => !have.has(f));
}

/** Same 10th, 50th and 90th percentiles, to the unit (the block rounds to whole homes). */
export function sameRange(x: Quant, y: Quant): boolean {
  return (["p10", "p50", "p90"] as const).every((k) => Math.abs(x[k] - y[k]) <= 1);
}

/** The economy block's framing and limits, for the screen (E-134); E-135's downturn stress path where present. */
export function economyLimits(run: AnyRec): string[] {
  const ec = run.economy_conditions as AnyRec | undefined;
  if (!ec) return [];
  // The cycle-bias disclosure is shown on its own next to the economy choice, so it is not repeated here.
  const sp = ec.downturn_stress_path as AnyRec | undefined;
  return [ec.framing, ec.increments, sp?.label ? `Downturn: ${sp.label} (${(sp.applies_to as string[] | undefined ?? []).join(", ")}).` : null, sp?.not_applied ? `Not stressed: ${sp.not_applied}` : null, ec.limits]
    .filter((x): x is string => typeof x === "string" && x.length > 0);
}

function runRef(run: AnyRec, json: string): RunRef {
  const r = run.reproduce as AnyRec;
  return {
    run_id: run.run_id, command: r.command, model_code_sha256: r.model_code_sha256, assumptions_versions: r.assumptions_versions ?? run.assumptions_versions ?? [],
    data_mode: r.data_mode, data_versions: ((r.data_versions as AnyRec[] | undefined) ?? []).map((d) => ({ source: d.source, version: d.version, fetched_at: d.fetched_at, table_sha256: d.table_sha256 })),
    run_json_sha256: createHash("sha256").update(json).digest("hex"), draws: null, sensitivity_draws: null,
  };
}

// Paul's ruling of 2026-12-10: a Pennsylvania bill that died at the session's end is never called pending; the run
// labels (model code, unchanged) still say "pending", so the bundle text is rewritten to the ruling's exact words
const DIED = "died at the end of the 2025 to 2026 session; analyzed as a proposal";
const DEAD_BILL_TEXT: [string, string][] = [
  ["is a pending bill, not law", `${DIED}, not law`],
  ["(PN 1747, pending, not law)", `(PN 1747; ${DIED}, not law)`],
  // D-463: the statewide-reform register notes (bills/ledger, hashed into every run's ledger stamp, so left unchanged)
  ["HB 2186 and SB 1346 are pending bills (scenarios).", `HB 2186 and SB 1346 each ${DIED}.`],
  ["HB 2185 is pending.", `HB 2185 ${DIED}.`],
  ["HB 2155 is pending.", `HB 2155 ${DIED}.`],
];
export function deadBills(json: string): string {
  for (const [a, b] of DEAD_BILL_TEXT) json = json.split(a).join(b);
  return json;
}

// Paul's rulings of 2026-12-10: the plain label read before each number. The ADU figures come only from the committed,
// published locked-set record (validation/final_accuracy.json /adu_uptake), never from sealed files.
export const NOT_HEADLINE = new Set(["missing_middle", "fees", "parking", "tod"]);
export function readFirst(mechanism: string): string | null {
  if (mechanism === "adu") {
    const fa = (JSON.parse(readFileSync(join(ROOT, "validation", "final_accuracy.json"), "utf8")) as { adu_uptake: { pooled: { observed_over_estimated: number }; rule: { band: [number, number] } } }).adu_uptake;
    const g = (x: number) => String(Number(x.toPrecision(2)));
    return `Likely high: on ADU permits held back from all tuning and scored once, actual permits came in at about ${g(fa.pooled.observed_over_estimated)} times the estimate, inside the band registered before scoring (${g(fa.rule.band[0])} to ${g(fa.rule.band[1])}). ${REFORM_TEST_LINE} This check was scored once on an earlier model version; the current figures were not rescored.`;
  }
  return READ_FIRST[mechanism] ?? null;
}
const READ_FIRST: Record<string, string> = {
  "missing_middle": "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.",
  "fees": "This result fails its check against published studies: long-run studies put the response of construction to cost higher than the model does.",
  "parking": "No past reform to test against.",
  "tod": "No past reform to test against; the one direct US study found no effect."
};

/**
 * The Census-basis sensitivity note (display rules, one text naming Pennsylvania's and New Hampshire's figures) as each
 * state's card shows it: only that state's own figures (lane f6/headline: a Kansas card showed Pennsylvania's text).
 * States the check was not run on get no note. Throws if the stored wording changes, so a card never shows the wrong
 * state's figures (tests/app/headline-honesty.test.ts checks every shipped card).
 */
const SENS_FIGS = /would put PA missing middle near ([\d,]+) and HB 2185 near ([\d,]+) \(New Hampshire missing middle near ([\d,]+)\)/;
export function sensitivityFor(note: string | null, fips: string): string | null {
  if (!note) return null;
  if (fips !== "42" && fips !== "33") return null;
  const m = SENS_FIGS.exec(note);
  if (!m) throw new Error("sensitivity note: stored wording changed; cannot split it by state");
  return note.replace(m[0], fips === "42" ? `would put Pennsylvania's missing middle near ${m[1]} and HB 2185 near ${m[2]}` : `would put New Hampshire's missing middle near ${m[3]}`);
}

/**
 * Lane f6/headline (second judging round): where the benchmark is already state law (bills/ledger/benchmark_register.json
 * status state_law), the reason a small figure is small goes first, before the label and the number (New Hampshire's ADU
 * result of about 21 homes read as "ADUs do nothing" without it). Only the register's own words and citation are used.
 */
const BENCH_KIND: Record<string, string> = { adu: "adu", missing_middle: "missing_middle", tod: "tod", parking: "parking", fees: "fees" };
/**
 * D-556 (lane f7/adulaw): the "figure is small" reason is given only where the run really takes the state's law off the
 * result (`credited`: the scenario block carries current_law_alone_five_year, the D-052 current-law path; today New
 * Hampshire's ADU result alone). Every other state whose law already makes the rule says plainly that the figure does
 * not take the law into account. ADU statutes come from the statewide ADU statute audit (bills/ledger/adu_statutes.json),
 * other levers from the register; a state the audit leaves out keeps its card unchanged.
 */
export function alreadyLaw(abbr: string, stateName: string, mechanism: string, kind: string, credited = false): string | null {
  if (kind !== "reform") return null;
  const reg = JSON.parse(readFileSync(join(ROOT, "bills", "ledger", "benchmark_register.json"), "utf8")) as { states: Record<string, { levers: Record<string, { status: string; note?: string | null; citation?: string | null }> }> };
  const b = BENCH_KIND[mechanism] ? reg.states[abbr]?.levers[BENCH_KIND[mechanism]!] : undefined;
  const small = (citation: string, note: string | null | undefined) =>
    `Read this first: ${stateName} already has this rule in state law (${citation}).${note ? ` ${note.replace(/\.$/, "")}.` : ""} So the benchmark adds only what goes beyond current law, which is why the figure is small; most of the reform is already in place.`;
  const notTaken = (what: string, likely: boolean, plural = false) =>
    `Read this first: ${what}. This figure does not take ${plural ? "those laws" : "that law"} into account, so it ${likely ? "likely overstates" : "may overstate"} the homes this reform would add in ${stateName}.`;
  if (mechanism === "adu") {
    const audit = (JSON.parse(readFileSync(join(ROOT, "bills", "ledger", "adu_statutes.json"), "utf8")) as { states: Record<string, { status: string; allows?: string; citation?: string | null; credited?: boolean; laws_plural?: boolean }> }).states[abbr];
    if (!audit || (audit.status !== "by_right" && audit.status !== "partial")) return null;
    if (!audit.allows || !audit.citation) throw new Error(`${abbr}: bills/ledger/adu_statutes.json lists a ${audit.status} ADU statute without its wording or citation`);
    if (!!audit.credited !== credited) throw new Error(`${abbr}: bills/ledger/adu_statutes.json says credited ${!!audit.credited}, but the run ${credited ? "carries" : "does not carry"} the current-law ADU path`);
    if (credited) {
      if (b?.status !== "state_law" || !b.citation) throw new Error(`${abbr}: the run credits a state ADU law the register does not list as state law`);
      return small(b.citation, b.note);
    }
    return notTaken(`${stateName} already ${audit.allows} (${audit.citation})`, audit.status === "by_right", audit.laws_plural === true);
  }
  if (!b || b.status !== "state_law" || !b.citation) return null;
  return credited ? small(b.citation, b.note) : notTaken(`${stateName} already has this rule in state law (${b.citation})`, true);
}
/** D-556: whether a run's scenario block takes the state's current law off the result (the D-052 current-law path). */
export function creditsCurrentLaw(sc: AnyRec | null | undefined): boolean {
  return !!sc && sc.current_law_alone_five_year !== undefined && sc.current_law_alone_five_year !== null;
}

const EQUATION = "Added homes = Σ over building types k of Eligible lots × P(project pencils) × Uptake × Homes per project × Demand absorption × Capacity limit − Homes built anyway (the method in the Model and Assumptions Overview)";

function mathFor(run: AnyRec, sc: AnyRec, c: ChoiceConfig): Choice["math"] {
  const steps: MathStep[] = [];
  const path = c.scenario === "single_stair_scenario" ? "single_stair_scenario" : c.scenario === "adu_all_types" ? "adu_all_types_scenario" : `scenarios[${c.scenario}]`;
  const five = q3(sc.increment_vs_baseline?.five_year_total)!;
  steps.push({ label: "Result: added homes over five years, relative to current law", value: rangeText(five), source: `run JSON ${path}.increment_vs_baseline.five_year_total (state draws summed draw by draw)` });
  if (five.quantiles) steps.push({ label: "Full distribution (5th to 95th percentile)", value: Object.entries(five.quantiles).map(([k, v]) => `${k.toUpperCase()} ${fmt(v)}`).join(" · "), source: `${path}.increment_vs_baseline.five_year_total.quantiles` });
  const by = (sc.increment_vs_baseline?.by_year as AnyRec[] | undefined) ?? [];
  if (by.length) steps.push({ label: "By year (range, median)", value: by.map((y, i) => `${run.forecast_years?.[i] ?? i + 1}: ${fmt(y.p10)} to ${fmt(y.p90)}, median ${fmt(y.p50)}`).join(" · "), source: `${path}.increment_vs_baseline.by_year` });
  const base = q3(run.baseline?.five_year_total);
  if (base) steps.push({ label: "Current law (baseline): homes likely permitted over the same five years", value: rangeText(base), source: `baseline.five_year_total (${run.method?.baseline ?? "baseline"}; Census BPS county permits)` });
  if (run.treasury_10y_used) steps.push({ label: "10-year Treasury yield used (required return = yield + risk premium)", value: `${run.treasury_10y_used.pct}% (${run.treasury_10y_used.year} average)`, source: "fed_h15 / treasury_yields_annual" });
  if (run.conditions?.treasury_10y_path_pct) steps.push({ label: "Rate path in the simulated futures", value: (run.conditions.treasury_10y_path_pct as number[]).map((v) => `${v}%`).join(", "), source: "conditions.treasury_10y_path_pct" });
  if (run.persistence) steps.push({ label: "Trend persistence (how long a county's recent pace lasts)", value: `${run.persistence.rho_estimate} (from ${run.persistence.counties_used} counties)`, source: "persistence.rho_estimate" });
  const el = run.eligible_lots?.counties as AnyRec[] | undefined;
  if (el?.length && c.scenario !== "single_stair_scenario") {
    const conf = { high: 0, medium: 0, low: 0 } as Record<string, number>;
    let sum = 0;
    for (const x of el) { conf[x.confidence] = (conf[x.confidence] ?? 0) + 1; sum += x.eligible_lots?.p50 ?? 0; }
    steps.push({ label: "Eligible single-family lots (sum of county medians; not the state median)", value: `${fmt(sum)} across ${el.length} counties; county confidence high ${conf.high}, medium ${conf.medium}, low ${conf.low}`, source: `eligible_lots: ${String(run.eligible_lots.method).slice(0, 160)}` });
  }
  const da = run.demand_absorption?.counties as AnyRec[] | undefined;
  if (da?.length) {
    const v = da.map((x) => x.absorption?.p50 as number).filter((x) => typeof x === "number").sort((a, b) => a - b);
    if (v.length) steps.push({ label: "Demand absorption (share of feasible homes the market takes up), county central values", value: `${fmt(v[0]!, 3)} to ${fmt(v[v.length - 1]!, 3)} across ${v.length} counties`, source: `demand_absorption: ${run.demand_absorption.method}` });
  }
  if (run.excluded_places && c.scenario !== "single_stair_scenario") {
    const ex = run.excluded_places as AnyRec;
    const reached = Object.entries(ex.counties ?? {}).map(([g, v]) => `county ${g}: ${fmt(100 * (v as AnyRec).homes_reached, 1)}% of single-family homes reached`).join("; ");
    steps.push({ label: "Bill overlay: municipalities the bill does not reach", value: `${(ex.places as string[]).join(", ")} (${reached})`, source: "excluded_places (ACS B25024)" });
  }
  const da2 = sc.decisive_assumption as AnyRec | undefined;
  if (da2?.five_year_total_p50_at) steps.push({ label: "Decisive assumption, median with it pinned", value: Object.entries(da2.five_year_total_p50_at).map(([k, v]) => `${k.replace(/_/g, " ")}: ${fmt(v as number)}`).join(" · "), source: String(da2.assumption).split(":")[0] });
  if (sc.saving_per_home) steps.push({ label: "Saving per home", value: dollarsPerHome(sc.saving_per_home), source: `${path}.saving_per_home` });
  if (sc.spaces_required_per_home !== undefined) steps.push({ label: "Parking spaces required vs built anyway, per home", value: `${perHome(sc.spaces_required_per_home)} required; ${perHome(sc.spaces_built_anyway_per_home)} built anyway`, source: `${path}` });
  if (sc.effect?.cost_cut_share_of_total_cost) steps.push({ label: "Cost cut as a share of total cost", value: `${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p50, 1)}% (range ${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p10, 1)} to ${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p90, 1)}%)`, source: `${path}.effect` });
  const notes = [...((sc.notes as string[] | undefined) ?? [])];
  if (typeof sc.method === "string") notes.push(`Method: ${sc.method}`);
  if (typeof sc.headline_basis === "string") notes.push(`Headline: ${sc.headline_basis}`);
  if (run.note) notes.push(run.note);
  return { equation: c.scenario === "single_stair_scenario" ? "Added homes = baseline × share in buildings of 2+ homes × share in small buildings (10 to 29 homes) × coverage × pencil uplift from the stair-and-corridor saving, ramped, × demand absorption (E-086, cost channel)" : EQUATION, steps, notes };
}

function assumptionsFor(run: AnyRec, key: string | undefined): AssumptionRow[] {
  if (!key) return [];
  // D-254: never publish a panel another run built (the cache records the flags of the run that built it).
  if (run.sensitivity?.cache && (run.sensitivity.computed_for === undefined || run.sensitivity.computed_for !== run.reproduce?.panel_flags))
    throw new Error(`${run.run_id}: its sensitivity panel was built by another run (${run.sensitivity.computed_for ?? "unknown"}); delete outputs/cache and rebuild`);
  const s = run.sensitivity?.scenarios?.[key] as AnyRec | undefined;
  if (!s?.tornado) return [];
  const share = new Map<string, number>(((s.variance?.shares as AnyRec[] | undefined) ?? []).map((x) => [x.id, x.share]));
  return (s.tornado as AnyRec[]).map((t) => ({
    id: t.id, label: t.label, evidence: t.evidence, low_value: t.low_value, high_value: t.high_value, result_at_low: t.result_at_low, result_at_high: t.result_at_high, swing: t.swing,
    ...(share.has(t.id) ? { variance_share: share.get(t.id)! } : {}),
  }));
}

/** D-444: the scenario each sensitivity panel (run JSON sensitivity.scenarios key) is computed on. */
const PANEL_SCENARIO: Record<string, string> = { adu: "adu_benchmark", middle: "missing_middle_benchmark", parking: "parking_benchmark", tod: "tod_benchmark", fees: "fee_benchmark" };

/** D-444: the central figure the "Change an assumption" panel shows, from the scenario its panel was computed on: the
 *  headline when the panel is the headline scenario's; for an all-types ADU headline (no panel of its own), the
 *  detached ADUs' line (the ADU benchmark's panel). Never the headline of another measure. */
function sensitivityMeasure(run: AnyRec, c: ChoiceConfig, headlineP50: number | undefined): Choice["sensitivity_measure"] {
  if (!c.sensitivity) return null;
  const ps = PANEL_SCENARIO[c.sensitivity];
  if (!ps) throw new Error(`choice ${c.id}: no scenario for sensitivity panel ${c.sensitivity} (build-bundles.ts PANEL_SCENARIO)`);
  if (ps === c.scenario) return headlineP50 === undefined ? null : { scenario: c.scenario, label: c.label, p50: headlineP50, same_as_headline: true };
  if (c.scenario === "adu_all_types" && ps === "adu_benchmark") {
    const b = scenarioBlock(run, "adu_detached");
    const f = q3(b?.increment_vs_baseline?.five_year_total);
    if (!b || !f) throw new Error(`choice ${c.id}: no detached ADU line for its panel's central figure`);
    return { scenario: "adu_detached", label: String(b.label), p50: f.p50, same_as_headline: false };
  }
  throw new Error(`choice ${c.id}: its panel (${c.sensitivity}, ${ps}) is not its headline scenario (${c.scenario}) and has no stated line`);
}

function separateLines(run: AnyRec, c: ChoiceConfig, sc: AnyRec): SeparateLine[] {
  const out: SeparateLine[] = [];
  for (const k of c.separate_lines ?? []) {
    const b = scenarioBlock(run, k);
    const f = q3(b?.increment_vs_baseline?.five_year_total);
    if (b && f) out.push({ id: k, label: k === "approval_clock" ? "14-day deemed approval of ADU permits" : String(b.label ?? k), five_year: f, note: String(b.what_if ?? b.label ?? ""), ...(b.adu_type_line ? { in_headline: true } : {}),
      steps: [
        { label: ADU_TYPE_LINES[k] ? "This figure: added ADUs of this kind over five years, relative to current law" : "This figure: added homes over five years from this clause alone, relative to current law", value: rangeText(f),
          source: typeof b.source_path === "string" ? `run JSON ${b.source_path}` : `run JSON ${k === "approval_clock" ? "approval_clock_scenario" : k}.increment_vs_baseline.five_year_total` },
        ...(typeof b.label === "string" && !b.adu_type_line ? [{ label: "Clause", value: b.label }] : []),
        ...(typeof b.method === "string" ? [{ label: "Method", value: b.method }] : []),
        ...(typeof b.parameters_file === "string" ? [{ label: "Parameters", value: b.parameters_file }] : []),
      ] });
  }
  if (c.cost_only && sc.possible_additional_effect) {
    const p = sc.possible_additional_effect as AnyRec;
    const f = q3(p.five_year);
    if (f) out.push({ id: "site_feasibility", label: `${p.label}: ${p.channel} (not in the headline)`, five_year: f, note: "Reported apart from the cost-only headline (D-126).",
      steps: [
        { label: "This figure: added homes over five years from site feasibility alone", value: rangeText(f), source: "run JSON single_stair_scenario.possible_additional_effect.five_year" },
        ...(p.evidence_grade ? [{ label: "Evidence grade", value: typeof p.evidence_grade === "string" ? p.evidence_grade : Object.entries(p.evidence_grade as AnyRec).map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v)}`).join("; ") }] : []),
        ...(typeof sc.method === "string" ? [{ label: "Method", value: sc.method }] : []),
      ] });
  }
  return out;
}

function literatureFor(run: AnyRec, scenario: string): Choice["literature"] {
  const r = (run.rent_price_effects?.scenarios as AnyRec[] | undefined)?.find((s) => s.scenario === scenario);
  if (!r) return null;
  const st = r.state as AnyRec | undefined;
  return {
    label: "literature benchmark", status: r.status, ...(r.reason ? { reason: r.reason } : {}), ...(r.evidence_grade ? { evidence_grade: r.evidence_grade } : {}),
    ...(st?.rent_change_pct ? { rent_change_pct: q3(st.rent_change_pct)! } : {}), ...(st?.value_change_pct ? { value_change_pct: q3(st.value_change_pct)! } : {}),
    ...(r.reading ? { reading: r.reading } : {}),
  };
}

/** D-224 (Paul, 2026-10-19): beside every fee and parking result, the long-run literature note, its numbers read from the
 *  evidence base (validation/evidence/k01_output_response.json, K1 long run). */
export const K1_SCENARIOS = new Set(["fee_benchmark", "fee_companion_documented_fees", "parking_benchmark"]);
export function k1Note(): string {
  const g = (JSON.parse(readFileSync(join(ROOT, "validation/evidence/k01_output_response.json"), "utf8")) as { syntheses: AnyRec[] }).syntheses[0]!;
  const n = g.result.n as number, med = (g.result.median as number).toFixed(2), cen = (g.glassbox_range.median as number).toFixed(2);
  return `The long-run literature (${n} US studies) puts the response of construction higher than the model's: a median of ${med} percent more homes for each percent of cost removed, against the model's median over its draws of ${cen}. Caveats: only ${n} estimates, with different methods and only one reporting standard errors; they measure the response to price, not to development cost; and fees partly fall back on land prices, which offsets part of the effect.`;
}

function limitsFor(run: AnyRec, sc: AnyRec, c: ChoiceConfig): string[] {
  const out: string[] = [];
  if (K1_SCENARIOS.has(c.scenario)) out.push(k1Note());
  if (typeof sc.limits === "string") out.push(sc.limits);
  if (Array.isArray(sc.limits)) out.push(...sc.limits);
  if (typeof sc.what_if === "string") out.push(`Scope: ${sc.what_if}.`);
  const ex = run.excluded_places as AnyRec | undefined;
  if (ex?.not_applied && c.scenario !== "single_stair_scenario") for (const [k, v] of Object.entries(ex.not_applied)) out.push(`Bill overlay not applied to ${k}: ${v}.`);
  for (const l of c.separate_lines ?? []) { const b = scenarioBlock(run, l); if (typeof b?.limits === "string") out.push(b.limits); }
  return out;
}

/** D-271: a result is back-tested when its mechanism has retrocasts in the display rules (the calibration card's cases). */
export function backTested(rules: DisplayRules, mechanism: string): boolean {
  const m = rules.confidence.validation.mechanisms[mechanism];
  if (!m) throw new Error(`display rules: no validation entry for mechanism ${mechanism}`);
  return m.retrocasts.length > 0;
}

/**
 * D-237 (V6), D-410: a choice's Five Lenses strip and bottleneck line. Pennsylvania reads the freeze-5 lens bundle's
 * state result at the official setting (bundles/pa/lenses/state/42.json, the same result and words as the workspace);
 * other states read the published lens results (docs/generated/runs/<abbr>_lenses.json), where a lens on the interim
 * basis reads as limited with its reason, never "interim".
 */
export function lensesFor(abbr: string, c: ChoiceConfig): { strip: string; bottleneck: string } | null {
  const f5 = join(ROOT, "app/public/bundles", abbr.toLowerCase(), "lenses/state/42.json");
  if (abbr.toUpperCase() === "PA" && existsSync(f5)) {
    const la = decodeLensArea<LensArea>(JSON.parse(readFileSync(f5, "utf8")));
    const r = la.results[c.id as keyof LensArea["results"]]?.settings["official"];
    if (!r) return null;
    return { strip: r.strip.map((x) => {
      const word = OUTCOME_WORDS[x.outcome] ?? x.outcome;
      const basis = x.basis === "full" ? null : x.basis_label ?? null;
      return `${LENS_NAMES[x.lens]} ${word === "limited" && basis?.startsWith("limited") ? basis : `${word}${basis ? ` (${basis})` : ""}`}${x.fragile ? ", close to a band edge" : ""}`;
    }).join("; "), bottleneck: r.bottleneck.text };
  }
  const f = join(ROOT, "docs/generated/runs", `${abbr.toLowerCase()}_lenses.json`);
  if (!existsSync(f)) return null;
  type LensDoc = { results: { id: string; kind: string; block: string; strip: { label: string; outcome: string; basis: string; fragile?: boolean }[]; bottleneck: { lens: string | null; label: string | null; lens_band: string | null } }[] };
  const doc = JSON.parse(readFileSync(f, "utf8")) as LensDoc;
  const r = c.kind === "bill" ? doc.results.find((x) => x.kind === "bill" && !!c.bill && x.id.endsWith(`.${c.bill}`))
    : doc.results.find((x) => (x.kind === "scenario" || x.kind === "lever") && x.block === c.scenario);
  if (!r) return null;
  const b = r.bottleneck;
  const interim = r.strip.filter((x) => x.outcome.startsWith("interim") || x.basis === "interim basis");
  const names = interim.map((x) => x.label);
  const nm = names.length === 1 ? names[0]! : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return { strip: r.strip.map((x) => {
      if (interim.includes(x)) return `${x.label} ${INTERIM_AS_LIMITED}`;
      const word = OUTCOME_WORDS[x.outcome] ?? x.outcome;
      return `${x.label} ${word}${x.basis === "full" ? "" : ` (${x.basis})`}${x.fragile ? ", close to a band edge" : ""}`;
    }).join("; "),
    bottleneck: b.lens ? `Bottleneck: ${b.label} (${String(b.lens_band ?? "").replace(/\.$/, "")}).`
      : interim.length ? `No colored lens reads as a barrier. ${nm} ${names.length === 1 ? "is" : "are"} limited (${names.length === 1 ? "it does" : "they do"} not test whether the building pays), so a bottleneck there cannot be named.`
      : "No lens reads as a barrier, so there is no bottleneck." };
}
/** D-410: a lens the published results leave on the interim basis (the Money and Builder layer is not adopted). */
export const INTERIM_AS_LIMITED = "limited: does not test whether the building pays";

/** D-271: while any lens is on interim basis (or uncolored), "no red lens" does not mean "no bottleneck". */
export function lensesInterim(strip: { outcome: string; basis: string }[]): boolean {
  return strip.some((x) => x.basis !== "full" || x.outcome.startsWith("interim") || x.outcome === "not assessed");
}

/** D-360: how many counties' single-family-only zoning share is assumed (no sibling data: every lot treated as restricted);
 *  D-429: and how many borrow it from sibling places rather than measure it. */
export function zoningCounts(run: AnyRec): { assumed: number; borrowed: number; of: number } | null {
  const rows = (run.zoning_single_family_only_share?.counties as AnyRec[] | undefined) ?? null;
  return rows ? { assumed: rows.filter((c) => /no sibling/.test(String(c.basis))).length, borrowed: rows.filter((c) => /^borrowed\b/.test(String(c.basis))).length, of: rows.length } : null;
}

/** D-543 (statesa lane): beside a transit figure of zero because the run found no homes near a major transit stop. */
export function todNoStops(name: string): string {
  return `${name} has no major transit stop in the model's data: no rail or light-rail station, and no bus route running every 15 minutes in both weekday peaks. The transit-oriented benchmark reaches no homes here, so its figure is zero.`;
}

export function buildAnswers(cfg: BundlesConfig, s: StateConfig, runs: Record<string, { run: AnyRec; json: string }>, created: string, districtsFolder: string | null, labels: LabelInputs): AnswersFile {
  const refs: Record<string, RunRef> = {};
  for (const [k, { run, json }] of Object.entries(runs)) {
    if (run.state_fips !== s.fips) throw new Error(`${s.abbr} run ${k}: state_fips ${run.state_fips} is not ${s.fips}`);
    refs[k] = runRef(run, json);
  }
  const current = runs.current?.run ?? Object.values(runs)[0]!.run;
  const choices: Choice[] = [];
  for (const c of choicesFor(cfg, s)) {
    const r = runs[c.run];
    if (!r) throw new Error(`${s.abbr} choice ${c.id}: run "${c.run}" is not configured`);
    const sc = scenarioBlock(r.run, c.scenario);
    if (!sc) throw new Error(`${s.abbr} choice ${c.id}: run ${c.run} has no ${c.scenario}`);
    const mechanism = labels.rules.confidence.validation.scenario_mechanism[c.scenario];
    if (!mechanism) throw new Error(`${s.abbr} choice ${c.id}: no mechanism for ${c.scenario} in ${cfg.display_rules}`);
    const place: Record<string, number> = {};
    for (const x of (r.run.eligible_lots?.counties as AnyRec[] | undefined) ?? []) place[x.confidence] = (place[x.confidence] ?? 0) + 1;
    // Paul (2026-11-30): a scenario the run publishes with no figure (rail stop data missing) carries its reason and
    // nothing else that could print a number: no range, odds, counties, panel or math figures.
    const na = typeof sc.not_available === "string" ? sc.not_available : null;
    choices.push({
      id: c.id, kind: c.kind, label: c.label, description: c.description, stand_in: c.stand_in ?? null, mechanism, run: c.run, scenario: c.scenario,
      ...(na ? { not_available: na } : {}),
      confidence_inputs: {
        data: dataGrade(labels.rules, labels.tier, mechanism, Object.keys(place).length ? place : null, zoningCounts(r.run)),
        validation: validationGrade(labels.rules, mechanism, labels.retrocasts, labels.levers),
      },
      measure: "Homes likely to be permitted over five years, relative to current law (Census building permits)",
      cost_only: c.cost_only === true,
      // D-223 (Paul, 2026-10-19): the mechanism's headline caution (app/display_rules.json, generated from the calibration card).
      headline_caution: (labels.rules.confidence.validation.mechanisms[mechanism] as { headline_caution?: string } | undefined)?.headline_caution ?? null,
      // Paul's ruling of 2026-12-10: the plain label before the number
      read_first: readFirst(mechanism),
      already_law: alreadyLaw(s.abbr, s.name, mechanism, c.kind, creditsCurrentLaw(sc)),
      // D-228 (Paul, C1): the held E-074 alternative estimate for this state, shown in place of the odds lines.
      alternative_estimate: (labels.rules.confidence.validation.mechanisms[mechanism] as { alternative_estimate?: Record<string, string> } | undefined)?.alternative_estimate?.[s.fips] ?? null,
      // D-287 (Paul, 2026-10-24): the Census-basis sensitivity note beside missing-middle and HB 2185 results.
      // each state's card carries only its own figures; states the check was not run on carry none (sensitivityFor)
      sensitivity_note: sensitivityFor((labels.rules.confidence.validation.mechanisms[mechanism] as { sensitivity_note?: string } | undefined)?.sensitivity_note ?? null, s.fips),
      // D-228 (Paul, 2026-10-19): beside the HB 2185 headline, the share from municipalities where its reach is uncertain
      // (docs/generated/runs/pa_hb2185_reach_uncertain.json, made by pipeline/reach_uncertain.py).
      lenses: lensesFor(s.abbr, c),
      // D-271 (Paul, 2026-10-22): odds are shown only for results whose method was back-tested (retrocasts for its mechanism).
      back_tested: backTested(labels.rules, mechanism),
      // D-543 (statesa lane): a state with no station-area homes says why its transit figure is zero (the run's own count).
      reach_note: c.bill === "hb2185" ? (JSON.parse(readFileSync(join(ROOT, "docs/generated/runs/pa_hb2185_reach_uncertain.json"), "utf8")) as { app_text: string }).app_text
        : !na && c.scenario === "tod_benchmark" && sc.station_area_homes === 0 ? todNoStops(s.name) : null,
      conditions: economyResults(r.run, c.scenario),
      by_year: ((sc.increment_vs_baseline?.by_year as AnyRec[] | undefined) ?? []).map((y) => q3(y)!),
      separate_lines: separateLines(r.run, c, sc),
      assumptions: na ? [] : assumptionsFor(r.run, c.sensitivity),
      sensitivity_basis: c.sensitivity_basis ?? null,
      sensitivity_measure: na ? null : sensitivityMeasure(r.run, c, economyResults(r.run, c.scenario).typical?.five_year.p50),
      decisive: (() => {
        // D-175: an all-types ADU headline has no panel of its own; it shows the detached ADUs' decisive assumption, labelled.
        const det = c.scenario === "adu_all_types" ? scenarioBlock(r.run, "adu_benchmark") : null;
        const da = (sc.decisive_assumption ?? det?.decisive_assumption) as AnyRec | undefined;
        return da && !na ? { assumption: String(da.assumption) + (det && !sc.decisive_assumption ? " (detached ADUs' panel)" : ""), why_decisive: String(da.why_decisive ?? ""), pins: da.five_year_total_p50_at ?? {} } : null;
      })(),
      math: na ? { equation: EQUATION, steps: [{ label: "Result", value: na, source: `run JSON scenarios[${c.scenario}].not_available` }], notes: [] } : mathFor(r.run, sc, c),
      top_counties: (((sc.counties ?? sc.by_county) as AnyRec[] | undefined) ?? []).map((x) => ({ name: String(x.name), five_year: q3(x.five_year_total ?? x.five_year)! })).filter((x) => x.five_year).sort((a, b) => b.five_year.p50 - a.five_year.p50).slice(0, 5),
      literature: na ? null : literatureFor(r.run, c.scenario) ?? (c.scenario === "adu_all_types" ? literatureFor(r.run, "adu_benchmark") : null),
      limits: limitsFor(r.run, sc, c),
    });
  }
  const economies = ECONOMIES.filter((e) => choices.some((c) => c.conditions[e]));
  const missing = (e: Economy) => choices.filter((c) => !c.conditions[e] && !c.not_available).map((c) => c.label);
  const mh = current.value_gap?.net_homes_five_year?.manufactured_homes_placed_not_in_permit_counts as AnyRec | undefined;
  const years = (current.forecast_years as number[]) ?? [];
  return {
    schema_version: "0.1", fixture: false, state: s.name, state_abbr: s.abbr, state_fips: s.fips, created, forecast_years: years, outcome: String(current.outcome ?? ""),
    economies_available: economies,
    economy_note: economies.length === 1
      ? "Only typical conditions are in these runs: the expansion and downturn results (D-169) are not in the run JSON yet, so those choices are unavailable."
      : `Expansion and downturn are computed in the same runs (E-134).${economies.filter((e) => e !== "typical").map((e) => missing(e).length ? ` Not computed under ${e}: ${missing(e).join(", ")} (typical only).` : "").join("")}`,
    economy_limits: economyLimits(current),
    display_rules: labels.rules,
    data_tier: labels.tier,
    runs: refs,
    context: {
      baseline_five_year: q3(current.baseline?.five_year_total)!,
      manufactured_placed_five_year: q3(mh?.five_year),
      manufactured_steps: mh ? [
        { label: "This figure: manufactured homes placed over the five years (current law; not in permit counts)", value: rangeText(q3(mh.five_year)!), source: "run JSON value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts.five_year" },
        { label: "Definition", value: String(mh.definition ?? "") },
        ...(mh.shipments_per_year_2021_2025 !== undefined ? [{ label: "Shipments to the state per year, 2021 to 2025 mean", value: fmt(mh.shipments_per_year_2021_2025, 1), source: "Census Manufactured Housing Survey" }] : []),
        ...(mh.placements_to_shipments_ratio ? [{ label: `Placements ÷ shipments, ${mh.region ?? "region"} (min / mode / max)`, value: `${mh.placements_to_shipments_ratio.min} / ${mh.placements_to_shipments_ratio.mode} / ${mh.placements_to_shipments_ratio.max}` }] : []),
      ] : [],
      manufactured_note: mh ? "Manufactured homes placed are not in building-permit counts (Census BPS leaves them out) and are never added to the figures above; Census Manufactured Housing Survey shipments × the region's placement ratio." : null,
    },
    choices,
    limits: [
      "Supply alone is not an affordability policy. These figures count homes permitted, not who can afford them; Glassbox does not measure rents or prices (any rent or price figure shown is a literature benchmark).",
      "Homes permitted are not homes completed or occupied; the figures cover permits over the five forecast years only.",
      "Each range is the 10th to 90th percentile of the simulated futures: about one outcome in five falls outside it.",
      String(current.note ?? ""),
    ].filter(Boolean),
    districts: districtsFolder,
  };
}

// ------------------------------------------------------------------ district bundle (contract.ts)
/** The largest gap, in share points, between the run's ACS district shares of each county and the D-081 block crosswalk. */
export function shareGap(lr: Record<"upper" | "lower", RunDistrict[]>, cw: Record<Chamber, Record<string, Record<string, number>>>): { max: number; pairs: number; at: string } {
  let max = 0, pairs = 0, at = "";
  for (const [runCh, appCh] of [["upper", "senate"], ["lower", "house"]] as const) {
    const seen = new Set<string>();
    for (const d of lr[runCh]) {
      for (const p of d.counties ?? []) {
        const g = Math.abs(p.share_of_county - (cw[appCh]?.[d.district]?.[p.geoid] ?? 0));
        seen.add(`${d.district}|${p.geoid}`); pairs++;
        if (g > max) { max = g; at = `${appCh} ${d.district}, county ${p.geoid}`; }
      }
    }
    for (const [d, byC] of Object.entries(cw[appCh] ?? {})) for (const [geoid, v] of Object.entries(byC)) {
      if (seen.has(`${d}|${geoid}`)) continue;
      pairs++;
      if (v > max) { max = v; at = `${appCh} ${d}, county ${geoid}`; }
    }
  }
  return { max, pairs, at };
}

export const SHARE_GAP_LIMIT = 0.05;

/** D-461 (states lane): the split the run used, read from the run when it says (district_increments.share_source),
 *  otherwise the ACS district estimates (the split in cli/demographics-county.ts districtCountyShares before version 6). */
export const SPLIT_ACS = "ACS 5-year district population estimates";
export const SPLIT_BLOCKS = "2020 census block crosswalk";
export type ShareCheck = {
  split: string;
  cross_check: { sources: string; max_points: number; at: string; pairs: number; over_limit: boolean } | null;
  figures_vs_shapes: { max_points: number; at: string; over_limit: boolean } | null;
  limit_points: number;
};
const pts = (x: number) => Math.round(1000 * x) / 10;
export function acsAsRunDistricts(a: Record<"upper" | "lower", { district: string; parts: { county: string; share: number }[] }[]>): Record<"upper" | "lower", RunDistrict[]> {
  const conv = (xs: { district: string; parts: { county: string; share: number }[] }[]) => xs.map((d) => ({ district: d.district, counties: d.parts.map((p) => ({ geoid: p.county, share_of_county: p.share })), variants: {}, panel_note: null, panel_note_with_reform: null }));
  return { upper: conv(a.upper), lower: conv(a.lower) };
}
export function shareCheck(run: AnyRec, lr: Record<"upper" | "lower", RunDistrict[]>, crosswalk: Record<Chamber, Record<string, Record<string, number>>> | null,
  acs: Record<"upper" | "lower", RunDistrict[]> | null): ShareCheck {
  const src = (run.district_increments as AnyRec | undefined)?.share_source;
  const split = typeof src === "string" && src ? src : SPLIT_ACS;
  // the ACS rows: read from the data directory when given, else the run's own shares when the run split by them
  const acsRows = acs ?? (split === SPLIT_ACS ? lr : null);
  const c = crosswalk && acsRows ? shareGap(acsRows, crosswalk) : null;
  const f = crosswalk ? shareGap(lr, crosswalk) : null;
  return {
    split,
    cross_check: c ? { sources: `${SPLIT_ACS} and the ${SPLIT_BLOCKS}`, max_points: pts(c.max), at: c.at, pairs: c.pairs, over_limit: c.max > SHARE_GAP_LIMIT } : null,
    figures_vs_shapes: f ? { max_points: pts(f.max), at: f.at, over_limit: f.max > SHARE_GAP_LIMIT } : null,
    limit_points: 100 * SHARE_GAP_LIMIT,
  };
}

/** D-205: the run file's per-district increments (cli/district-increments.ts). */
type RunDistrictInc = { district: string; homes_added_five_year: Record<string, { reached: boolean; homes_added_five_year: Summary | null }>;
  balance_2027_2031?: Record<string, Summary> };
export type RunDistrictIncrements = { decision: string; scenarios: string[]; checks: { districts_sum_to_state_per_draw: Record<string, boolean>; districts_not_reached: Record<string, string[]> };
  lower: RunDistrictInc[]; upper: RunDistrictInc[]; limits: string[] };

/** One choice's district figures from its own run's district_increments: the district's own percentiles (D-205), the
 *  detached ADUs alone for an all-types headline, and the run-file pointer (the balance is not assessed, D-246). */
export function districtFigures(run: AnyRec, scenario: string): { districts: Record<Chamber, Record<string, Summary>>; detail: Record<Chamber, Record<string, DistrictDetail>>; perDraw: boolean } {
  const di = run.district_increments as RunDistrictIncrements | undefined;
  if (!di) throw new Error(`run ${run.run_id}: no district_increments (D-205); rerun it with the current cli/run.ts`);
  if (!di.scenarios.includes(scenario)) throw new Error(`run ${run.run_id}: district_increments has no ${scenario}`);
  const detachedId = scenario === "adu_all_types" && di.scenarios.includes("adu_benchmark") ? "adu_benchmark" : null;
  const esc = (x: string) => x.replace(/~/g, "~0").replace(/\//g, "~1");
  const districts = { house: {}, senate: {} } as Record<Chamber, Record<string, Summary>>;
  const detail = { house: {}, senate: {} } as Record<Chamber, Record<string, DistrictDetail>>;
  let perDraw = true;
  for (const [runCh, appCh] of [["upper", "senate"], ["lower", "house"]] as const) {
    if (di[runCh].length === 0) continue; // D-460: a one-chamber legislature (Nebraska): no districts, nothing to check
    perDraw &&= di.checks.districts_sum_to_state_per_draw[`${runCh}:${scenario}`] === true;
    di[runCh].forEach((d, i) => {
      const h = d.homes_added_five_year[scenario];
      if (!h) throw new Error(`run ${run.run_id}: ${runCh} district ${d.district} has no ${scenario}`);
      const det = detachedId ? d.homes_added_five_year[detachedId] : undefined;
      districts[appCh][d.district] = h.reached && h.homes_added_five_year ? h.homes_added_five_year : { p10: 0, p50: 0, p90: 0 };
      // D-246: the shortage balance is not assessed, so it is not carried (the manifest says why).
      detail[appCh][d.district] = { reached: h.reached, source: `/district_increments/${runCh}/${i}/homes_added_five_year/${esc(scenario)}`,
        ...(detachedId ? { detached: det?.reached ? det.homes_added_five_year : null } : {}) };
    });
  }
  return { districts, detail, perDraw };
}

/** The district view's note for a bill that excludes places: its reach reading (D-204) stated with the exclusion, and
 *  what the district figures do there (D-205: districts wholly inside show "not reached", partly inside get the outside share). */
export function exclusionNote(sd: { bill: string; reach_reading?: string }, places: string[], counties: Record<string, AnyRec>, names: Record<string, string>, experiment?: string): string {
  const nm = (code: string): string => names[code.split(":")[0]!] ?? code;
  const none = Object.entries(counties).filter(([, v]) => v.homes_reached === 0).map(([g]) => g);
  const munis = [...new Set(places.map((p) => p.split(":")[0]!))];
  return `${sd.bill} does not reach ${munis.length} municipalities (${munis.map(nm).join(", ")})${sd.reach_reading ? `: ${sd.reach_reading}` : ""}.`
    + `${none.length ? ` No homes in ${none.map(nm).join(", ")} are reached under that reading.` : ""}`
    + " Districts wholly inside those municipalities show 0 homes (not reached by the bill, D-241); districts partly inside them get only a share of the homes outside, "
    + (experiment === "E-181" ? "split by where homes were built outside those municipalities (E-181)." : "split by the population outside those municipalities.");
}

/** The run's within-county district split (district_increments.allocation_uncertainty), or null when it has none. */
export function allocationOf(run: AnyRec): { experiment: string; decision?: string } | null {
  const a = (run.district_increments as AnyRec | undefined)?.allocation_uncertainty as AnyRec | undefined;
  return a?.experiment ? { experiment: String(a.experiment), ...(a.decision ? { decision: String(a.decision) } : {}) } : null;
}

/** D-271: the district note, from the split the runs carry. A split with no wording here stops the build rather than
 *  publish a note that describes another method. */
export function districtNote(alloc: { experiment: string; decision?: string } | null): string {
  const tail = "so each range is the district's own and districts add to the state total in every draw; district medians do not add to the state median.";
  if (!alloc) return `District figures (D-205): each county's added homes, draw by draw, shared out to its districts by population (ACS), ${tail} Homes are spread over a county's people, not placed where lots or transit are.`;
  // D-519: the same string as every other surface (app/lib/select.ts)
  if (alloc.experiment === "E-181") return `District figures (D-205; split ${alloc.experiment}${alloc.decision ? `, ${alloc.decision}` : ""}): ${DISTRICT_SPLIT} ${DISTRICT_SPLIT_LIMIT}`;
  throw new Error(`no district note for the within-county split ${alloc.experiment}: add its wording to districtNote (app/scripts/build-bundles.ts)`);
}

/** D-246: the district shortage balance is shown as "not assessed", never as a figure or a count. */
export const NOT_ASSESSED_BALANCE = {
  measure: "District shortage balance 2027 to 2031 (household growth against new homes)",
  reason: "Not assessed: the five-year market balance failed its registered sanity check (D-246), so no district balance and no count of districts short of homes is shown.",
};

export type DistrictDrawsDoc = { run_id: string; draws: number; scenarios: string[]; series: Record<"upper" | "lower", Record<string, Record<string, number[]>>> };

/** D-271: one paired difference (choice a minus choice b) per district, from the two runs' district draws
 *  (cli/run.ts GLASSBOX_DISTRICT_DRAWS). Refused unless each file is its run's and reproduces the run's district ranges,
 *  and the two runs share their baseline (the same draws). */
export function pairedDifference(s: StateConfig, x: { id: string; a: string; b: string }, runs: Record<string, { run: AnyRec }>, answers: AnswersFile,
  drawsFor: (runKey: string) => DistrictDrawsDoc | null) {
  const side = (id: string) => {
    const ch = answers.choices.find((c) => c.id === id);
    if (!ch) throw new Error(`${s.abbr} difference ${x.id}: no choice ${id}`);
    const run = runs[ch.run]!.run;
    const doc = drawsFor(ch.run);
    if (!doc) throw new Error(`${s.abbr} difference ${x.id}: run ${ch.run} has no district draws file (rerun it with GLASSBOX_DISTRICT_DRAWS=${ch.scenario}, or build with --run)`);
    if (doc.run_id !== run.run_id) throw new Error(`${s.abbr} difference ${x.id}: district draws file is from run ${doc.run_id}, not ${run.run_id}`);
    const di = run.district_increments as RunDistrictIncrements;
    for (const runCh of ["upper", "lower"] as const) for (const d of di[runCh]) {
      const v = doc.series[runCh]?.[ch.scenario]?.[d.district];
      if (!v || v.length !== doc.draws) throw new Error(`${s.abbr} difference ${x.id}: no ${ch.scenario} draws for ${runCh} district ${d.district} in run ${ch.run}`);
      const want = d.homes_added_five_year[ch.scenario]?.homes_added_five_year;
      const got = range(v);
      if (want && (["p10", "p50", "p90"] as const).some((k) => Math.abs(Math.round(got[k]) - want[k]) > 1))
        throw new Error(`${s.abbr} difference ${x.id}: run ${ch.run}'s district draws do not reproduce ${runCh} ${d.district}`);
    }
    return { ch, run, doc };
  };
  const A = side(x.a), B = side(x.b);
  for (const runCh of ["upper", "lower"] as const) {
    const ka = Object.keys(A.doc.series[runCh]?.[A.ch.scenario] ?? {}).sort().join(","), kb = Object.keys(B.doc.series[runCh]?.[B.ch.scenario] ?? {}).sort().join(",");
    if (ka !== kb) throw new Error(`${s.abbr} difference ${x.id}: the two runs' ${runCh} districts differ`);
  }
  if (A.doc.draws !== B.doc.draws || JSON.stringify(A.run.baseline?.five_year_total) !== JSON.stringify(B.run.baseline?.five_year_total))
    throw new Error(`${s.abbr} difference ${x.id}: the two runs do not share their draws (draw count or baseline differs)`);
  const districts = { house: {}, senate: {} } as Record<Chamber, Record<string, Summary>>;
  for (const [runCh, appCh] of [["upper", "senate"], ["lower", "house"]] as const) {
    for (const [d, va] of Object.entries(A.doc.series[runCh]![A.ch.scenario]!)) {
      const vb = B.doc.series[runCh]![B.ch.scenario]![d]!;
      const r = range(Float64Array.from(va, (y, i) => y - vb[i]!));
      districts[appCh][d] = { p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) };
    }
  }
  const billOf = (id: string) => s.districts!.scenarios.find((sc) => sc.choice === id)?.bill ?? id;
  return { id: x.id, a: x.a, b: x.b, label: `${billOf(x.a)} minus ${billOf(x.b)}`, run_ids: [String(A.run.run_id), String(B.run.run_id)],
    method: `Draw by draw, the district's homes under ${billOf(x.a)} minus its homes under ${billOf(x.b)}, both runs on the same draws (same seed and baseline); range and median of the ${A.doc.draws} paired differences. Positive: more homes under ${billOf(x.a)}.`,
    districts };
}

/** D-519: what the run's district shares of each county were built from (district_increments.share_source, D-461). */
export function shareWords(run: AnyRec): string {
  const src = (run.district_increments as AnyRec | undefined)?.share_source;
  return src === "2020 census block crosswalk" ? "2020 census block populations, by legislative district"
    : typeof src === "string" && src.startsWith("ACS") ? "ACS county parts, by legislative district" : "by legislative district";
}

export function buildDistricts(s: StateConfig, runs: Record<string, { run: AnyRec }>, answers: AnswersFile, created: string, shapes: { dir: string; countyShares: Record<Chamber, Record<string, Record<string, number>>> } | null,
  drawsFor: (runKey: string) => DistrictDrawsDoc | null = () => null, acs: Record<"upper" | "lower", RunDistrict[]> | null = null) {
  const d = s.districts!;
  const geo = runs[d.run]!.run as AnyRec & RunWithLongRange;
  const lr = geo.long_range_context?.districts as Record<"upper" | "lower", RunDistrict[]> | undefined;
  if (!lr) throw new Error(`${s.abbr}: run ${d.run} has no district shares (long_range_context.districts)`);
  const scenarios: ScenarioDef[] = [];
  const state_total: Record<string, Summary> = {};
  const districts: Record<Chamber, Record<string, Record<string, Summary>>> = { house: {}, senate: {} };
  const detail: Record<Chamber, Record<string, Record<string, DistrictDetail>>> = { house: {}, senate: {} };
  let perDraw = true;
  const runIds = new Set<string>();
  for (const sd of d.scenarios) {
    const ch = answers.choices.find((c) => c.id === sd.choice);
    if (!ch) throw new Error(`${s.abbr} districts: no choice ${sd.choice}`);
    // D-488 (sigma lane, found by the regeneration): a result the run publishes no figure for (for example transit where the
    // state's rail stations have no coordinates, D-448) has no district figures either, so it is left out of the district bundle
    if (!ch.conditions.typical) continue;
    const run = runs[ch.run]!.run;
    const ref = answers.runs[ch.run]!;
    runIds.add(ref.run_id);
    scenarios.push({ id: sd.choice, bill: sd.bill, ...(sd.chamber_of_origin ? { chamber_of_origin: sd.chamber_of_origin } : {}), label: ch.label, ...(ch.stand_in ? { stand_in: ch.stand_in } : {}), measure: "Homes likely to be permitted over five years, relative to current law", unit: "homes", run_id: ref.run_id, command: ref.command });
    const t = ch.conditions.typical!.five_year;
    state_total[sd.choice] = { p10: t.p10, p50: t.p50, p90: t.p90 };
    const f = districtFigures(run, ch.scenario);
    perDraw &&= f.perDraw;
    for (const appCh of ["house", "senate"] as const) for (const [id, v] of Object.entries(f.districts[appCh])) {
      (districts[appCh][id] ??= {})[sd.choice] = v;
      (detail[appCh][id] ??= {})[sd.choice] = f.detail[appCh][id]!;
    }
  }
  // Bill overlays (--exclude-places): the run shares a partly excluded county's figure out by the population outside the
  // excluded places (D-205), so districts wholly inside them show no range.
  const overlayNote = d.scenarios.map((sd) => {
    const ch = answers.choices.find((c) => c.id === sd.choice)!;
    const ex = runs[ch.run]!.run.excluded_places as AnyRec | undefined;
    if (!ex?.counties || !Array.isArray(ex.places)) return "";
    return exclusionNote(sd, ex.places as string[], ex.counties as Record<string, AnyRec>, d.names ?? {}, allocationOf(runs[ch.run]!.run)?.experiment);
  }).filter(Boolean).join(" ");
  const ref = answers.runs[d.run]!;
  // D-271: the note says how districts were split, from the runs' own allocation block (one split for every run, or none)
  const allocs = d.scenarios.map((sd) => allocationOf(runs[answers.choices.find((c) => c.id === sd.choice)!.run]!.run));
  const ids = new Set(allocs.map((x) => x?.experiment ?? ""));
  if (ids.size > 1) throw new Error(`${s.abbr} districts: the runs behind the bundle carry different district splits (${[...ids].map((x) => x || "none").join(", ")})`);
  const alloc = allocs[0] ?? null;
  const differences = (d.differences ?? []).map((x) => pairedDifference(s, x, runs, answers, drawsFor));
  // D-461 (states lane; lead decision 2026-12-10): the share gap is a disclosed cross-check, never a refusal. The model
  // splits counties to districts inside the run (cli/run.ts); the split it used is recorded, with two comparisons: the
  // ACS district estimates against the 2020 census block crosswalk (the districts lane's county_shares.json), and the
  // run's own shares against the shapes' crosswalk. Over SHARE_GAP_LIMIT either one is shown in the coverage note.
  const share_check = shareCheck(geo, lr, shapes?.countyShares ?? null, acs);
  const gap = shapes ? shareGap(lr, shapes.countyShares) : null;
  const shapeNote = shapes
    ? `District boundaries: Census TIGER/Line 2026 state legislative districts (the plans for the 2026 session; public domain), simplified for display (about 50 m; not for legal boundary use), from make districts (D-081). The county shares used here (${share_check.split === SPLIT_ACS ? "ACS, by legislative district" : share_check.split}) differ from the 2020-block crosswalk of the drawn plans by at most ${(100 * gap!.max).toFixed(1)} percentage points (${gap!.at}; ${gap!.pairs} district-county pairs).`
    : "District shapes are not in this bundle (make districts, then uv run python -m districts.app_shapes, builds them).";
  const manifest = {
    schema_version: "0.1", fixture: false, run_id: ref.run_id, model_version: ref.model_code_sha256, freeze_tag: (treeClean(ROOT, CODE_PATHS) ? freezeTagAtHead(ROOT) : null) ?? "not frozen (development run before the model freeze)", // D-229: the tag once frozen, code unchanged from it
    created, state: s.name, state_fips: s.fips, draws: null, scenarios,
    // D-271: no long-range file: its district statuses rest on the five-year balance, which is not assessed (D-246)
    files: { draws: "draws.json", ...(shapes ? { geometry: "shapes.json", districts: "districts.json" } : {}) },
    // D-241: the district split every run behind the bundle carries (all the same, or none)
    ...(alloc ? { allocation_experiment: alloc.experiment } : {}),
    note: (overlayNote ? overlayNote + " " : "") + districtNote(alloc) + " " + shapeNote,
    ...(answers.ranges ? { ranges: answers.ranges } : {}), // D-336, D-341 (none since D-345)
    // D-246: measures shown as "not assessed", never as a value
    not_assessed: [NOT_ASSESSED_BALANCE],
    share_check,
    ...(differences.length ? { differences: differences.map(({ districts: _d, ...x }) => x) } : {}),
  };
  // D-460 (states lane): a one-chamber legislature (Nebraska) has no districts in the run's other chamber; that chamber is
  // left out and the manifest declares the bundle unicameral (lib/loader.ts checks exactly one chamber)
  for (const ch of ["house", "senate"] as const) if (Object.keys(districts[ch]).length === 0) { delete (districts as Partial<typeof districts>)[ch]; delete (detail as Partial<typeof detail>)[ch]; }
  const chambers = Object.keys(districts);
  if (chambers.length === 0) throw new Error(`${s.abbr}: the run has no districts in either chamber`);
  if (chambers.length === 1) (manifest as Record<string, unknown>).unicameral = true;
  return { manifest, draws: { mode: "summaries", state_total, districts, detail, per_draw_check: { run_id: [...runIds].join(", "), passed: perDraw, source: "/district_increments/checks/districts_sum_to_state_per_draw" },
    ...(differences.length ? { differences: Object.fromEntries(differences.map((x) => [x.id, x.districts])) } : {}) } };
}

// ------------------------------------------------------------------ main
async function main(): Promise<void> {
  const args = process.argv.slice(2);
  const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as BundlesConfig;
  const oi = args.indexOf("--only");
  if (oi >= 0 && (!args[oi + 1] || args[oi + 1]!.startsWith("--"))) throw new Error("--only needs a list of state abbreviations, e.g. --only PA,NH");
  const only = oi >= 0 ? args[oi + 1]!.toUpperCase().split(",") : undefined;
  const states = planStates(cfg, loadMaskedStates(join(ROOT, "validation", "no_inspection.json")), only);
  if (args.includes("--labels-only")) {
    // lane f6/headline: rewrite only the label texts of each choice in the committed answers.json (read_first,
    // sensitivity_note, already_law); the runs did not change, so every figure is kept as it is
    const rules = JSON.parse(readFileSync(join(ROOT, "app", "display_rules.json"), "utf8")) as DisplayRules;
    for (const s of states) {
      const f = join(ROOT, cfg.out_dir, s.abbr.toLowerCase(), "answers.json");
      if (!existsSync(f)) continue;
      const a = JSON.parse(readFileSync(f, "utf8")) as AnswersFile;
      for (const c of a.choices) {
        const m = (rules.confidence.validation.mechanisms as Record<string, { sensitivity_note?: string }>)[c.mechanism];
        c.read_first = readFirst(c.mechanism);
        c.sensitivity_note = sensitivityFor(m?.sensitivity_note ?? null, s.fips);
        // D-556: whether the run takes the state's law off this result is read from the run itself
        const rf = join(runFolder(cfg, s, c.run), `run_${s.fips}.json`);
        const credited = c.kind === "reform" && existsSync(rf) ? creditsCurrentLaw(scenarioBlock(JSON.parse(readFileSync(rf, "utf8")) as AnyRec, c.scenario)) : false;
        if (c.kind === "reform" && !existsSync(rf)) throw new Error(`${s.abbr} choice ${c.id}: run file ${rf} not found (needed to know whether the run credits current law)`);
        c.already_law = alreadyLaw(s.abbr, s.name, c.mechanism, c.kind, credited);
      }
      writeFileSync(f, deadBills(JSON.stringify(a)) + "\n");
      console.log(`${s.abbr}: label texts rewritten in ${f}`);
    }
    return;
  }
  if (args.includes("--lenses-only")) {
    // D-410: rewrite only each choice's Five Lenses line in the committed answers.json (the lens bundle changed, the
    // runs did not); every other field is kept as it is
    for (const s of states) {
      const f = join(ROOT, cfg.out_dir, s.abbr.toLowerCase(), "answers.json");
      if (!existsSync(f)) continue;
      const a = JSON.parse(readFileSync(f, "utf8")) as AnswersFile;
      const byId = new Map(choicesFor(cfg, s).map((c) => [c.id, c]));
      for (const c of a.choices) { const cc = byId.get(c.id); if (!cc) throw new Error(`${s.abbr}: choice ${c.id} is not in the config`); c.lenses = lensesFor(s.abbr, cc); }
      writeFileSync(f, deadBills(JSON.stringify(a)) + "\n");
      console.log(`${s.abbr}: lens lines rewritten in ${f}`);
    }
    return;
  }
  // D-424: GLASSBOX_BUILD_DATE pins the build date (the freeze regeneration sets it), so a rebuild is byte for byte
  const created = process.env.GLASSBOX_BUILD_DATE ?? new Date().toISOString().slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(created)) throw new Error(`GLASSBOX_BUILD_DATE ${created}: use YYYY-MM-DD`);
  const outRoot = join(ROOT, cfg.out_dir);
  for (const s of states) {
    const runs: Record<string, { run: AnyRec; json: string }> = {};
    for (const [key, own] of Object.entries(runsFor(s))) {
      const extra = [...(cfg.run_flags ?? []), ...own];
      const folder = runFolder(cfg, s, key);
      const file = join(folder, `run_${s.fips}.json`);
      if (!existsSync(file) && args.includes("--run")) {
        // D-271: a run behind a paired district difference also writes its district draws
        const paired = (s.districts?.differences ?? []).flatMap((x) => [x.a, x.b]).map((id) => choicesFor(cfg, s).find((c) => c.id === id)).filter((c) => c?.run === key).map((c) => c!.scenario);
        const r = spawnSync("node", ["cli/run.ts", "--state", s.fips, ...extra, "--out-dir", folder], { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"], env: { ...process.env, ...(paired.length ? { GLASSBOX_DISTRICT_DRAWS: paired.join(",") } : {}) } });
        if (r.status !== 0) throw new Error(`${s.abbr} run ${key} failed`);
      }
      if (!existsSync(file)) throw new Error(`${s.abbr} run ${key}: ${file} missing (run with --run, or: node cli/run.ts --state ${s.fips} ${extra.join(" ")} --out-dir ${folder})`);
      const json = readFileSync(file, "utf8");
      const run = JSON.parse(json) as AnyRec;
      // A run left over from before a flag was added would silently lack its block: refuse it.
      const absent = missingRunFlags(String(run.reproduce?.command ?? ""), extra);
      if (absent.length) throw new Error(`${s.abbr} run ${key}: ${file} was not made with ${absent.join(", ")} (delete it and rerun with --run)`);
      runs[key] = { run, json };
    }
    const folder = s.abbr.toLowerCase();
    const final = join(outRoot, folder);
    const dir = join(outRoot, `.${folder}-building`); // written in full, then swapped in, so a failed build keeps the old bundle
    rmSync(dir, { recursive: true, force: true });
    mkdirSync(dir, { recursive: true });
    // D-432: no internal planning reference (win plan items, work phases, lane names) in any shown string
    const answers = stripPlanningDeep(buildAnswers(cfg, s, runs, created, s.districts ? "districts" : null, loadLabelInputs(cfg, s.abbr)));
    // D-336: every run behind a bundle carries the same range layer, and a labelled layer's label goes with every range the
    // app shows. D-345: production runs use freeze-3's ranges everywhere (one range model) and carry no ranges block, so
    // the bundle carries no ranges label; a mix of labelled and unlabelled runs is refused.
    const layers = [...new Set(Object.values(runs).map((r) => { const g = r.run.baseline?.ranges;
      return g ? JSON.stringify({ decision: g.decision, label: g.label, ...(g.sum_note ? { sum_note: g.sum_note } : {}) }) : "none"; }))];
    if (layers.length !== 1) throw new Error(`${s.abbr}: the runs behind the bundle use different range layers (${layers.join(" / ")})`);
    if (layers[0] !== "none") answers.ranges = JSON.parse(layers[0]!) as { decision: string; label: string; sum_note?: string };
    // D-460 (states lane), Paul's rulings of 2026-12-10: missing middle, fees, parking and transit never lead and are never
    // ranked; transit is never called the largest effect; every state the rollout adds carries the labels lane's labels.
    const ruled = rulingsProblems(answers as unknown as Parameters<typeof rulingsProblems>[0], { requireLabels: !EARLIER_STATES.has(s.abbr) });
    if (ruled.length) throw new Error(`${s.abbr}: bundle refused under Paul's rulings of 2026-12-10:\n  ${ruled.join("\n  ")}`);
    writeFileSync(join(dir, "answers.json"), deadBills(JSON.stringify(answers)) + "\n");
    if (s.districts) {
      const sd = s.districts.shapes ? join(ROOT, s.districts.shapes) : null;
      const haveShapes = !!sd && existsSync(join(sd, "shapes.json")) && existsSync(join(sd, "districts.json")) && existsSync(join(sd, "county_shares.json"));
      if (sd && !haveShapes) console.warn(`${s.abbr}: no district shapes in ${s.districts.shapes} (make districts, then uv run python -m districts.app_shapes --state ${s.abbr}); the map page will say so`);
      const shapes = haveShapes ? { dir: sd!, countyShares: (JSON.parse(readFileSync(join(sd!, "county_shares.json"), "utf8")) as { chambers: Record<Chamber, Record<string, Record<string, number>>> }).chambers } : null;
      // D-461 (states lane): the ACS district rows for the cross-check, read from the data directory when it is there
      const acs = shapes && existsSync(join(ROOT, "data/processed/acs5_households_age.parquet")) ? acsAsRunDistricts(await districtCountyShares(join(ROOT, "data/processed"), s.fips)) : null;
      const drawsFor = (key: string): DistrictDrawsDoc | null => {
        const f = join(runFolder(cfg, s, key), `district_draws_${s.fips}.json`);
        return existsSync(f) ? JSON.parse(readFileSync(f, "utf8")) as DistrictDrawsDoc : null;
      };
      const b = buildDistricts(s, runs, answers, created, shapes, drawsFor, acs);
      mkdirSync(join(dir, "districts"), { recursive: true });
      if (shapes) for (const f of ["shapes.json", "districts.json"]) copyFileSync(join(shapes.dir, f), join(dir, "districts", f));
      writeFileSync(join(dir, "districts", "manifest.json"), JSON.stringify(stripPlanningDeep(b.manifest)) + "\n");
      writeFileSync(join(dir, "districts", "draws.json"), JSON.stringify(b.draws) + "\n");
    }
    // D-424: swap in only what this script writes (answers.json, districts/). The state folder also holds the bundles
    // other builders write (fiscal, levers, combined bills, funnel, Pencils, places, lens bundle, workspace, state panel),
    // which a whole-folder swap deleted, so a freeze regeneration could not keep them and the bundles in one pass.
    mkdirSync(final, { recursive: true });
    for (const name of ["answers.json", "districts"]) {
      rmSync(join(final, name), { recursive: true, force: true });
      if (existsSync(join(dir, name))) renameSync(join(dir, name), join(final, name));
    }
    rmSync(dir, { recursive: true, force: true });
    console.log(`${s.abbr}: ${answers.choices.length} choices, runs ${Object.values(answers.runs).map((r) => r.run_id).join(", ")}${s.districts ? ", district bundle" : ""}`);
  }
  // D-460 (states lane): the index lists every state with an answer bundle, with its coverage label from its folder's files
  writeFileSync(join(outRoot, "index.json"), JSON.stringify(buildIndex(ROOT)) + "\n");
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) await main();
