/**
 * Builds the app's state bundles from run JSON (cli/run.ts output), for the states listed in app/bundles.config.json.
 *
 * What: for each configured state, reads outputs/app-runs/<abbr>-<run>/run_<fips>.json (one folder per run the
 *       state's choices need) and writes app/public/bundles/<abbr>/answers.json (guided answer, comparison,
 *       Show the math, precomputed sensitivity panel, reproduce blocks) and, where configured, a district bundle
 *       (contract.ts: manifest.json, draws.json in summaries mode, long-range.json). Writes bundles/index.json.
 *       Copies numbers from the runs; the only arithmetic is the district allocation (below), stated on screen.
 * Why:  the app shows numbers from committed bundles only: no server, no runtime fetch outside its own origin
 *       (D-094, PRIVACY RULES §00). Adding a state is a configuration change (Paul, 2026-10-18).
 * No-inspection rule (D-157): a state listed in validation/no_inspection.json is refused before any of its runs is
 *       read, and the Vite build check (no-inspection-check.ts) refuses any bundle that names one.
 * District allocation: a district's P10 / P50 / P90 = Σ over its counties of (district's share of the county's
 *       people, ACS, from the run's long_range_context) × the county's P10 / P50 / P90. Exact for the median and the
 *       range only if counties move together; it overstates range width otherwise. The bundle is summaries-only, so
 *       the draw-by-draw sum check does not run, and the screens say so.
 * Run:  node app/scripts/build-bundles.ts [--run] [--only PA,NH]
 *       --run first runs each missing run (node cli/run.ts --state <fips> <args> --out-dir <folder>; ~1 min each).
 */
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Chamber, ScenarioDef, Summary } from "../lib/contract.ts";
import { ECONOMIES, type AnswersFile, type AssumptionRow, type Choice, type Economy, type MathStep, type Quant, type RunRef, type SeparateLine, type StateIndex } from "../lib/answers.ts";
import { longRangeFromRun, type RunDistrict, type RunWithLongRange } from "./long-range-lib.ts";
import { loadMaskedStates } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

export interface ChoiceConfig {
  id: string; kind: "bill" | "reform"; label: string; description: string; run: string; scenario: string;
  sensitivity?: string; sensitivity_basis?: string; separate_lines?: string[]; cost_only?: boolean;
  /** A bill choice's definition, bills/definitions/<bill>.json; its run's flags are that bill's overlay command (D-175). */
  bill?: string;
}
export interface StateConfig {
  fips: string; abbr: string; name: string;
  runs?: Record<string, string[]>;
  choices?: ChoiceConfig[];
  extra_choices?: ChoiceConfig[];
  districts?: { run: string; names?: Record<string, string>; scenarios: { choice: string; bill: string; chamber_of_origin: Chamber }[] };
}
export interface BundlesConfig { runs_dir: string; out_dir: string; default_choices: ChoiceConfig[]; states: StateConfig[] }

/** The states to build, in config order. Throws on a no-inspection state (D-157) or a duplicate. */
export function planStates(cfg: BundlesConfig, masked: { fips: string; abbr: string; name: string }[], only?: string[]): StateConfig[] {
  const seen = new Set<string>();
  for (const s of cfg.states) {
    if (!/^\d{2}$/.test(s.fips) || !s.abbr || !s.name) throw new Error(`bundles config: state entries need fips (2 digits), abbr and name`);
    if (seen.has(s.fips)) throw new Error(`bundles config: ${s.abbr} is listed twice`);
    seen.add(s.fips);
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
const rangeText = (x: Quant): string => `80% range ${fmt(x.p10)} to ${fmt(x.p90)}, median ${fmt(x.p50)}`;

// ADU types a bill allows beyond the detached benchmark (D-076, E-053), shown as separate lines (HB 2186's own run, D-175).
const ADU_TYPE_LINES: Record<string, { component?: string; label: string }> = {
  adu_garage_conversion: { component: "garage_conversion", label: "ADU type: garage conversions" },
  adu_interior_conversion: { component: "interior_conversion_or_junior_adu", label: "ADU type: interior conversions" },
  adu_attached_addition: { component: "attached_addition", label: "ADU type: attached additions" },
  adu_all_types: { label: "All ADU types (detached plus garage and interior conversions and attached additions, summed draw by draw)" },
};

function scenarioBlock(run: AnyRec, key: string): AnyRec | null {
  if (key === "single_stair_scenario") return run.single_stair_scenario ?? null;
  if (key === "approval_clock") return run.approval_clock_scenario ?? null;
  const t = ADU_TYPE_LINES[key];
  if (t) {
    const v = run.adu_types_variant as AnyRec | undefined;
    const f = t.component ? v?.components?.[t.component]?.five_year_total : v?.all_types_five_year_total;
    if (!f) return null;
    return { label: t.label, method: String(v!.method ?? ""), increment_vs_baseline: { five_year_total: f }, adu_type_line: true,
      what_if: "From the ADU-types variant (D-076, E-053), not the contest benchmark.",
      source_path: t.component ? `adu_types_variant.components.${t.component}.five_year_total` : "adu_types_variant.all_types_five_year_total" };
  }
  return (run.scenarios as AnyRec[] | undefined)?.find((s) => s.scenario === key) ?? null;
}

/** D-169: a run may carry results for all three economies. Accepts `economic_conditions` or `economy`, keyed by
 *  economy directly or under `conditions`; each holds `scenarios` (as in the main block) and `baseline`. */
export function economyResults(run: AnyRec, scenario: string): Partial<Record<Economy, { five_year: Quant; baseline_five_year: Quant }>> {
  const out: Partial<Record<Economy, { five_year: Quant; baseline_five_year: Quant }>> = {};
  const main = scenarioBlock(run, scenario);
  const five = q3(main?.increment_vs_baseline?.five_year_total), base = q3(run.baseline?.five_year_total);
  if (five && base) out.typical = { five_year: five, baseline_five_year: base };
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

function runRef(run: AnyRec, json: string): RunRef {
  const r = run.reproduce as AnyRec;
  return {
    run_id: run.run_id, command: r.command, model_code_sha256: r.model_code_sha256, assumptions_versions: r.assumptions_versions ?? run.assumptions_versions ?? [],
    data_mode: r.data_mode, data_versions: ((r.data_versions as AnyRec[] | undefined) ?? []).map((d) => ({ source: d.source, version: d.version, fetched_at: d.fetched_at, table_sha256: d.table_sha256 })),
    run_json_sha256: createHash("sha256").update(json).digest("hex"), draws: null, sensitivity_draws: null,
  };
}

const EQUATION = "Added homes = Σ over building types k of Eligible lots × P(project pencils) × Uptake × Homes per project × Demand absorption × Capacity limit − Homes built anyway (CLAUDE.md §4.3)";

function mathFor(run: AnyRec, sc: AnyRec, c: ChoiceConfig): Choice["math"] {
  const steps: MathStep[] = [];
  const path = c.scenario === "single_stair_scenario" ? "single_stair_scenario" : `scenarios[${c.scenario}]`;
  const five = q3(sc.increment_vs_baseline?.five_year_total)!;
  steps.push({ label: "Result: added homes over five years, relative to current law", value: rangeText(five), source: `run JSON ${path}.increment_vs_baseline.five_year_total (state draws summed draw by draw)` });
  if (five.quantiles) steps.push({ label: "Full distribution (5th to 95th percentile)", value: Object.entries(five.quantiles).map(([k, v]) => `${k.toUpperCase()} ${fmt(v)}`).join(" · "), source: `${path}.increment_vs_baseline.five_year_total.quantiles` });
  const by = (sc.increment_vs_baseline?.by_year as AnyRec[] | undefined) ?? [];
  if (by.length) steps.push({ label: "By year (80% range, median)", value: by.map((y, i) => `${run.forecast_years?.[i] ?? i + 1}: ${fmt(y.p10)}–${fmt(y.p90)}, median ${fmt(y.p50)}`).join(" · "), source: `${path}.increment_vs_baseline.by_year` });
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
    steps.push({ label: "Eligible single-family lots (sum of county central values)", value: `${fmt(sum)} across ${el.length} counties; county confidence high ${conf.high}, medium ${conf.medium}, low ${conf.low}`, source: `eligible_lots: ${String(run.eligible_lots.method).slice(0, 160)}` });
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
  if (sc.saving_per_home) steps.push({ label: "Saving per home", value: JSON.stringify(sc.saving_per_home).replace(/[{}"]/g, "").replace(/,/g, ", ").replace(/:/g, ": "), source: `${path}.saving_per_home` });
  if (sc.spaces_required_per_home !== undefined) steps.push({ label: "Parking spaces required vs built anyway, per home", value: `${sc.spaces_required_per_home} required, ${sc.spaces_built_anyway_per_home} built anyway`, source: `${path}` });
  if (sc.effect?.cost_cut_share_of_total_cost) steps.push({ label: "Cost cut as a share of total cost", value: `${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p50, 1)}% (80% range ${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p10, 1)}–${fmt(100 * sc.effect.cost_cut_share_of_total_cost.p90, 1)}%)`, source: `${path}.effect` });
  const notes = [...((sc.notes as string[] | undefined) ?? [])];
  if (typeof sc.method === "string") notes.push(`Method: ${sc.method}`);
  if (typeof sc.headline_basis === "string") notes.push(`Headline: ${sc.headline_basis}`);
  if (run.note) notes.push(run.note);
  return { equation: c.scenario === "single_stair_scenario" ? "Added homes = baseline × share in buildings of 2+ homes × share in small buildings (10–29 homes) × coverage × pencil uplift from the stair-and-corridor saving, ramped, × demand absorption (E-086, cost channel)" : EQUATION, steps, notes };
}

function assumptionsFor(run: AnyRec, key: string | undefined): AssumptionRow[] {
  if (!key) return [];
  const s = run.sensitivity?.scenarios?.[key] as AnyRec | undefined;
  if (!s?.tornado) return [];
  const share = new Map<string, number>(((s.variance?.shares as AnyRec[] | undefined) ?? []).map((x) => [x.id, x.share]));
  return (s.tornado as AnyRec[]).map((t) => ({
    id: t.id, label: t.label, evidence: t.evidence, low_value: t.low_value, high_value: t.high_value, result_at_low: t.result_at_low, result_at_high: t.result_at_high, swing: t.swing,
    ...(share.has(t.id) ? { variance_share: share.get(t.id)! } : {}),
  }));
}

function separateLines(run: AnyRec, c: ChoiceConfig, sc: AnyRec): SeparateLine[] {
  const out: SeparateLine[] = [];
  for (const k of c.separate_lines ?? []) {
    const b = scenarioBlock(run, k);
    const f = q3(b?.increment_vs_baseline?.five_year_total);
    if (b && f) out.push({ id: k, label: k === "approval_clock" ? "14-day deemed approval of ADU permits" : String(b.label ?? k), five_year: f, note: String(b.what_if ?? b.label ?? ""),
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
        ...(p.evidence_grade ? [{ label: "Evidence grade", value: typeof p.evidence_grade === "string" ? p.evidence_grade : JSON.stringify(p.evidence_grade) }] : []),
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

function limitsFor(run: AnyRec, sc: AnyRec, c: ChoiceConfig): string[] {
  const out: string[] = [];
  if (typeof sc.limits === "string") out.push(sc.limits);
  if (Array.isArray(sc.limits)) out.push(...sc.limits);
  if (typeof sc.what_if === "string") out.push(`Scope: ${sc.what_if}.`);
  const ex = run.excluded_places as AnyRec | undefined;
  if (ex?.not_applied && c.scenario !== "single_stair_scenario") for (const [k, v] of Object.entries(ex.not_applied)) out.push(`Bill overlay not applied to ${k}: ${v}.`);
  for (const l of c.separate_lines ?? []) { const b = scenarioBlock(run, l); if (typeof b?.limits === "string") out.push(b.limits); }
  return out;
}

export function buildAnswers(cfg: BundlesConfig, s: StateConfig, runs: Record<string, { run: AnyRec; json: string }>, created: string, districtsFolder: string | null): AnswersFile {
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
    choices.push({
      id: c.id, kind: c.kind, label: c.label, description: c.description, run: c.run, scenario: c.scenario,
      measure: "Homes likely to be permitted over five years, relative to current law (Census building permits)",
      cost_only: c.cost_only === true,
      conditions: economyResults(r.run, c.scenario),
      by_year: ((sc.increment_vs_baseline?.by_year as AnyRec[] | undefined) ?? []).map((y) => q3(y)!),
      separate_lines: separateLines(r.run, c, sc),
      assumptions: assumptionsFor(r.run, c.sensitivity),
      sensitivity_basis: c.sensitivity_basis ?? null,
      decisive: sc.decisive_assumption ? { assumption: String(sc.decisive_assumption.assumption), why_decisive: String(sc.decisive_assumption.why_decisive ?? ""), pins: sc.decisive_assumption.five_year_total_p50_at ?? {} } : null,
      math: mathFor(r.run, sc, c),
      top_counties: (((sc.counties ?? sc.by_county) as AnyRec[] | undefined) ?? []).map((x) => ({ name: String(x.name), five_year: q3(x.five_year_total ?? x.five_year)! })).filter((x) => x.five_year).sort((a, b) => b.five_year.p50 - a.five_year.p50).slice(0, 5),
      literature: literatureFor(r.run, c.scenario),
      limits: limitsFor(r.run, sc, c),
    });
  }
  const economies = ECONOMIES.filter((e) => choices.every((c) => c.conditions[e]));
  const mh = current.value_gap?.net_homes_five_year?.manufactured_homes_placed_not_in_permit_counts as AnyRec | undefined;
  const years = (current.forecast_years as number[]) ?? [];
  return {
    schema_version: "0.1", fixture: false, state: s.name, state_abbr: s.abbr, state_fips: s.fips, created, forecast_years: years, outcome: String(current.outcome ?? ""),
    economies_available: economies,
    economy_note: economies.length === ECONOMIES.length ? "Each economy is a separate set of simulated futures in the same run." : "Only typical conditions are in these runs: the expansion and downturn results (D-169) are not in the run JSON yet, so those choices are unavailable.",
    runs: refs,
    context: {
      baseline_five_year: q3(current.baseline?.five_year_total)!,
      manufactured_placed_five_year: q3(mh?.five_year),
      manufactured_steps: mh ? [
        { label: "This figure: manufactured homes placed over the five years (current law; not in permit counts)", value: rangeText(q3(mh.five_year)!), source: "run JSON value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts.five_year" },
        { label: "Definition", value: String(mh.definition ?? "") },
        ...(mh.shipments_per_year_2021_2025 !== undefined ? [{ label: "Shipments to the state per year, 2021–2025 mean", value: fmt(mh.shipments_per_year_2021_2025, 1), source: "Census Manufactured Housing Survey" }] : []),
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
export function allocate(shares: { geoid: string; share_of_county: number }[], counties: Map<string, Summary>): Summary {
  const out = { p10: 0, p50: 0, p90: 0 };
  for (const { geoid, share_of_county: w } of shares) {
    const c = counties.get(geoid);
    if (!c) throw new Error(`district allocation: county ${geoid} has no result`);
    out.p10 += w * c.p10; out.p50 += w * c.p50; out.p90 += w * c.p90;
  }
  const r = (x: number) => Math.round(x * 10) / 10;
  return { p10: r(out.p10), p50: r(out.p50), p90: r(out.p90) };
}

export function buildDistricts(s: StateConfig, runs: Record<string, { run: AnyRec }>, answers: AnswersFile, created: string) {
  const d = s.districts!;
  const geo = runs[d.run]!.run as AnyRec & RunWithLongRange;
  const lr = geo.long_range_context?.districts as Record<"upper" | "lower", RunDistrict[]> | undefined;
  if (!lr) throw new Error(`${s.abbr}: run ${d.run} has no district shares (long_range_context.districts)`);
  const scenarios: ScenarioDef[] = [];
  const state_total: Record<string, Summary> = {};
  const districts: Record<Chamber, Record<string, Record<string, Summary>>> = { house: {}, senate: {} };
  for (const sd of d.scenarios) {
    const ch = answers.choices.find((c) => c.id === sd.choice);
    if (!ch) throw new Error(`${s.abbr} districts: no choice ${sd.choice}`);
    const run = runs[ch.run]!.run;
    const sc = scenarioBlock(run, ch.scenario)!;
    const counties = new Map<string, Summary>((sc.counties as AnyRec[]).map((x) => [x.geoid as string, q3(x.five_year_total)!]));
    const ref = answers.runs[ch.run]!;
    scenarios.push({ id: sd.choice, bill: sd.bill, chamber_of_origin: sd.chamber_of_origin, label: ch.label, measure: "Homes likely to be permitted over five years, relative to current law", unit: "homes", run_id: ref.run_id, command: ref.command });
    const t = ch.conditions.typical!.five_year;
    state_total[sd.choice] = { p10: t.p10, p50: t.p50, p90: t.p90 };
    for (const [runCh, appCh] of [["upper", "senate"], ["lower", "house"]] as const) {
      for (const dist of lr[runCh]) (districts[appCh][dist.district] ??= {})[sd.choice] = allocate(dist.counties ?? [], counties);
    }
  }
  // Bill overlays exclude places inside counties; the run has no place-by-district shares, so flag it (review, 2026-10-18).
  const overlayNote = d.scenarios.map((sd) => {
    const ch = answers.choices.find((c) => c.id === sd.choice)!;
    const ex = runs[ch.run]!.run.excluded_places as AnyRec | undefined;
    if (!ex?.counties) return "";
    const nm = (code: string): string => d.names?.[code.split(":")[0]!] ?? code;
    const partial = Object.entries(ex.counties as Record<string, AnyRec>).filter(([, v]) => v.homes_reached > 0 && v.homes_reached < 1).map(([g]) => g);
    const none = Object.entries(ex.counties as Record<string, AnyRec>).filter(([, v]) => v.homes_reached === 0).map(([g]) => g);
    return `${sd.bill} does not reach ${(ex.places as string[]).length} municipalities (${(ex.places as string[]).map(nm).join(", ")}).${none.length ? ` Counties it does not reach at all (${none.map(nm).join(", ")}) show zero.` : ""}${partial.length ? ` In counties it reaches only in part (${partial.map(nm).join(", ")}), the county's ${sd.bill} figure, which already leaves the excluded municipality out, is spread over all of that county's districts by population, so districts inside the excluded municipality show homes the bill does not allow there and the county's other districts are understated.` : ""}`;
  }).filter(Boolean).join(" ");
  const ref = answers.runs[d.run]!;
  const manifest = {
    schema_version: "0.1", fixture: false, run_id: ref.run_id, model_version: ref.model_code_sha256, freeze_tag: "not frozen (development run before the model freeze)",
    created, state: s.name, state_fips: s.fips, draws: null, scenarios,
    files: { draws: "draws.json", long_range: "long-range.json" },
    note: (overlayNote ? overlayNote + " " : "") + "District figures allocate each county's range to its districts by population share (ACS) as if counties move together: exact for medians in that case, and it overstates range width otherwise. District medians therefore do not add to the state median. District shapes are not in this bundle (make districts builds them).",
  };
  return { manifest, draws: { mode: "summaries", state_total, districts }, longRange: longRangeFromRun(geo, null, `${s.abbr} run ${d.run}`) };
}

// ------------------------------------------------------------------ main
function main(): void {
  const args = process.argv.slice(2);
  const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as BundlesConfig;
  const oi = args.indexOf("--only");
  if (oi >= 0 && (!args[oi + 1] || args[oi + 1]!.startsWith("--"))) throw new Error("--only needs a list of state abbreviations, e.g. --only PA,NH");
  const only = oi >= 0 ? args[oi + 1]!.toUpperCase().split(",") : undefined;
  const states = planStates(cfg, loadMaskedStates(join(ROOT, "validation", "no_inspection.json")), only);
  const created = new Date().toISOString().slice(0, 10);
  const outRoot = join(ROOT, cfg.out_dir);
  const index: StateIndex = { states: [] };
  for (const s of states) {
    const runs: Record<string, { run: AnyRec; json: string }> = {};
    for (const [key, extra] of Object.entries(runsFor(s))) {
      const folder = runFolder(cfg, s, key);
      const file = join(folder, `run_${s.fips}.json`);
      if (!existsSync(file) && args.includes("--run")) {
        const r = spawnSync("node", ["cli/run.ts", "--state", s.fips, ...extra, "--out-dir", folder], { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] });
        if (r.status !== 0) throw new Error(`${s.abbr} run ${key} failed`);
      }
      if (!existsSync(file)) throw new Error(`${s.abbr} run ${key}: ${file} missing (run with --run, or: node cli/run.ts --state ${s.fips} ${extra.join(" ")} --out-dir ${folder})`);
      const json = readFileSync(file, "utf8");
      runs[key] = { run: JSON.parse(json), json };
    }
    const folder = s.abbr.toLowerCase();
    const final = join(outRoot, folder);
    const dir = join(outRoot, `.${folder}-building`); // written in full, then swapped in, so a failed build keeps the old bundle
    rmSync(dir, { recursive: true, force: true });
    mkdirSync(dir, { recursive: true });
    const answers = buildAnswers(cfg, s, runs, created, s.districts ? "districts" : null);
    writeFileSync(join(dir, "answers.json"), JSON.stringify(answers) + "\n");
    if (s.districts) {
      const b = buildDistricts(s, runs, answers, created);
      mkdirSync(join(dir, "districts"), { recursive: true });
      writeFileSync(join(dir, "districts", "manifest.json"), JSON.stringify(b.manifest) + "\n");
      writeFileSync(join(dir, "districts", "draws.json"), JSON.stringify(b.draws) + "\n");
      writeFileSync(join(dir, "districts", "long-range.json"), JSON.stringify(b.longRange) + "\n");
    }
    rmSync(final, { recursive: true, force: true });
    renameSync(dir, final);
    index.states.push({ abbr: s.abbr, name: s.name, fips: s.fips, folder, districts: !!s.districts });
    console.log(`${s.abbr}: ${answers.choices.length} choices, runs ${Object.values(answers.runs).map((r) => r.run_id).join(", ")}${s.districts ? ", district bundle" : ""}`);
  }
  if (!only) writeFileSync(join(outRoot, "index.json"), JSON.stringify(index) + "\n");
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
