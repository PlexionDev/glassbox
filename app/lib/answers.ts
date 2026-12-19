/**
 * State answer bundle: the contract for the guided answer, scenario comparison, Show the math and
 * editable assumptions, plus the pure helpers that turn it into on-screen text.
 *
 * What: types for app/public/bundles/<abbr>/answers.json (written by app/scripts/build-bundles.ts from
 *       committed-format run JSON, outputs/app-runs/), and helpers: chance of exceeding a threshold from
 *       the run's quantile grid (any added homes; the meaningful threshold), the data-tier and validation grades
 *       the bundle builder stores (app/display_rules.json, D-174), the guided-answer sentence and the "why" line.
 *       Since D-480 no single high, medium or low label is shown: lib/knownFacts.ts words what the grades rest on.
 * Why:  every number on screen comes from one run and carries its run ID and command (CLAUDE.md §18).
 *       The helpers compute nothing new from the model: they read quantiles the run already wrote.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { formatCount, formatWhole } from "./stats.ts";
import { plainReason, RANGE_CHANCE, RANGE_HIGH, RANGE_LOW } from "./knownFacts.ts";

export const ANSWERS_SCHEMA_MAJOR = 0;

/** Economic conditions (D-169). A run that has no economy block offers "typical" only. */
export type Economy = "typical" | "expansion" | "downturn";
export const ECONOMIES: readonly Economy[] = ["typical", "expansion", "downturn"];
export const ECONOMY_LABEL: Record<Economy, string> = { typical: "Typical", expansion: "Expansion", downturn: "Downturn" };
export const ECONOMY_FRAMING = "Compares policies under a chosen economy; it does not forecast the cycle.";
/** The plain cycle-bias disclosure shown next to the economy choice (CLAUDE.md §7 item 2, D-168). */
export const CYCLE_BIAS = "The baseline ran high in the 2005 to 2009 bust and low in the 2010s expansion.";

const ECON_KIND: Record<string, string> = { adu: "ADU", missing_middle: "missing middle", tod: "transit-oriented", parking: "parking", fees: "fee" };
/**
 * f7/audit item 1 (outside reviewer): what the comparison's ranges do under expansion or downturn, said from the cards'
 * own numbers. A card whose condition block is marked same_as_typical stays as under typical; one with a stress label
 * takes the economy's stress path; the rest move with the current-law comparison. Each group says which way its medians
 * went against typical, read from the figures, so the words never say "as under typical" where the numbers moved.
 */
export function economyCompareNote(choices: Choice[], e: Economy): string {
  if (e === "typical") return "";
  const cards = choices.filter((c) => !c.not_available && c.conditions[e] && c.conditions.typical);
  const same = cards.filter((c) => c.conditions[e]!.same_as_typical);
  const stress = cards.filter((c) => !c.conditions[e]!.same_as_typical && c.conditions[e]!.stress_label);
  const follow = cards.filter((c) => !same.includes(c) && !stress.includes(c));
  const kinds = (cs: Choice[]) => { const k = [...new Set(cs.map((c) => ECON_KIND[c.mechanism] ?? lowerFirst(c.label)))]; return k.length < 2 ? k.join("") : `${k.slice(0, -1).join(", ")} and ${k[k.length - 1]}`; };
  const cap = (s: string) => s[0]!.toUpperCase() + s.slice(1);
  const way = (cs: Choice[]) => cs.every((c) => c.conditions[e]!.five_year.p50 < c.conditions.typical!.five_year.p50) ? "lower than"
    : cs.every((c) => c.conditions[e]!.five_year.p50 > c.conditions.typical!.five_year.p50) ? "higher than" : "different from";
  const econ = ECONOMY_LABEL[e].toLowerCase();
  const out = [`Under ${econ} the current-law comparison moves for every card.`];
  if (same.length) out.push(`${cap(kinds(same))} ranges stay as under typical: they do not read the current-law comparison, and nothing in this economy changes their inputs.`);
  if (stress.length) out.push(`${cap(kinds(stress))} ranges do not read the current-law comparison either, but they take a separate ${econ} stress path (a stress assumption, not a fitted relationship), so they are ${way(stress)} under typical.`);
  if (follow.length) out.push(`${cap(kinds(follow))} ranges move with the current-law comparison, so they are ${way(follow)} under typical.`);
  out.push("Statewide ranges under this economy were not checked against the back-test and are likely too narrow. Separate lines and the sensitivity panel are from the typical economy.");
  return out.join(" ");
}

export interface Quant {
  p10: number;
  p50: number;
  p90: number;
  /** p05 … p95 in steps of 5, when the run wrote them. */
  quantiles?: Record<string, number>;
}

export interface DataVersion {
  source: string;
  version: string;
  fetched_at?: string;
  table_sha256?: string;
}

/** Reproduce block of one run (CLAUDE.md §18 item 3). */
export interface RunRef {
  run_id: string;
  command: string;
  model_code_sha256: string;
  assumptions_versions: string[];
  data_mode: string;
  data_versions: DataVersion[];
  /** SHA-256 of the run JSON the bundle was built from. */
  run_json_sha256: string;
  draws: number | null;
  sensitivity_draws: number | null;
}

/** A figure reported on its own line, never added to the headline. */
export interface SeparateLine {
  id: string;
  label: string;
  five_year: Quant;
  note: string;
  /** Its own calculation chain for Show the math. */
  steps: MathStep[];
  /** A part of the headline figure (an ADU bill's detached ADUs or another ADU type, D-175), not an extra line. */
  in_headline?: boolean;
}

export interface MathStep {
  label: string;
  value: string;
  /** Where the value comes from: an assumption id, a data source, or a run field. */
  source?: string;
}

/** One row of the precomputed sensitivity panel (tornado), from the same run. */
export interface AssumptionRow {
  id: string;
  label: string;
  /** Evidence label: sourced / derived / judgment / rule / setting. */
  evidence: string;
  low_value: number;
  high_value: number;
  result_at_low: number;
  result_at_high: number;
  swing: number;
  /** Approximate share of the result's variance (squared correlation), when the run wrote it. */
  variance_share?: number;
}

export interface LiteratureBenchmark {
  /** Always "literature benchmark" on screen. */
  label: string;
  status: string;
  reason?: string;
  evidence_grade?: Record<string, string>;
  rent_change_pct?: Quant;
  value_change_pct?: Quant;
  reading?: string;
}

/** D-429: the transit-oriented card's land-price caveat, in plain words (the same limit as lib/results.ts TOD_NOTE). */
export const TOD_LAND_PRICE = "Land prices: when the rules near a station change, land close to it often gets dearer before anyone builds, and that can leave fewer projects that pay. This estimate does not allow for that rise, which on its own pushes it high; taken with the other evidence, the net lean is unknown.";

/** D-429: the plain label for the rent and home-value ranges (their P10 to P90), the same wherever they are shown. */
export const EIGHT_IN_TEN = "8 in 10 outcomes fall in this range";

/** The rent and home-value line of the literature benchmark, with each range named in plain words; null when not estimated. */
export function literatureText(l: LiteratureBenchmark): string | null {
  if (l.status !== "estimated" || !l.rent_change_pct) return null;
  const r = (q: Quant) => `${q.p10}% to ${q.p90}% (${EIGHT_IN_TEN}; median ${q.p50}%)`;
  const reading = (l.reading ?? "").replace(/\bP10 is the larger fall, P90 the smaller\b/, "In each range the first figure is the larger fall and the second the smaller");
  return `Applying published elasticities to these added homes, relative to current law: rents change by ${r(l.rent_change_pct)}${l.value_change_pct ? `; home values by ${r(l.value_change_pct)}` : ""}.${reading ? ` ${reading}` : ""}`;
}

export interface Choice {
  id: string;
  kind: "bill" | "reform";
  label: string;
  description: string;
  /** When the figures are another scenario's, shown in place of the bill's own run (Paul, 2026-10-18 for HB 2186). */
  stand_in: string | null;
  /** Kind of reform for the validation grade (display rules scenario_mechanism). */
  mechanism: string;
  /** Data-tier and validation grades worked out when the bundle was built (the range grade depends on the economy). */
  confidence_inputs: { data: GradedInput; validation: GradedInput };
  /** Key into AnswersFile.runs. */
  run: string;
  scenario: string;
  measure: string;
  /** Headline counts the cost channel only (single-stair, D-126). */
  cost_only: boolean;
  /** D-223: a caution shown beside the headline (missing middle: likely runs high, with the Portland retrocast). */
  headline_caution?: string | null;
  /** Paul's ruling of 2026-12-10: the plain label shown before the number (ADU bills: likely high; missing middle, fees, parking
   *  and transit: not in the headline or any ranking). Set by app/scripts/build-bundles.ts readFirst(). */
  read_first?: string | null;
  /** Lane f6/headline: where the benchmark is already state law, why its figure is small, said before the label and number. */
  already_law?: string | null;
  /** D-228 (C1): an alternative estimate not adopted, shown beside the headline; when present, no odds lines are shown. */
  alternative_estimate?: string | null;
  /** D-287: the Census-basis sensitivity note (missing middle, HB 2185); revision not adopted. */
  sensitivity_note?: string | null;
  /** D-271 (Paul, 2026-10-22): false when the result's method has no back-test (no retrocast for its mechanism); then
   *  no odds or chances are shown, only the ranges. */
  back_tested?: boolean;
  /** D-228: HB 2185 only, the share of its statewide estimate from municipalities where its reach is uncertain. */
  reach_note?: string | null;
  /** D-237 (V6): the Five Lenses strip (each lens and its outcome, in order) and the bottleneck line, copied from the
   *  published lens results (docs/generated/runs/<abbr>_lenses.json); null where the choice has no lens result. */
  lenses?: { strip: string; bottleneck: string } | null;
  /** Five-year increment over current law, per economy present in the run. same_as_typical: the increment does not
   *  move with the economy (typical's result and grid are reused); stress_label: E-135's downturn stress path, where it applies. */
  /** Paul (2026-11-30): the reason this choice has no figure ("Not available yet: rail stop data missing"), shown in
   *  place of every number; null or absent when it has one. */
  not_available?: string | null;
  conditions: Partial<Record<Economy, { five_year: Quant; baseline_five_year: Quant; same_as_typical?: boolean; stress_label?: string }>>;
  by_year: Quant[];
  separate_lines: SeparateLine[];
  assumptions: AssumptionRow[];
  /** When the panel was computed on a different basis than the headline (e.g. without a bill overlay), what that basis is. */
  sensitivity_basis: string | null;
  /** D-444: the central figure of the sensitivity panel and the scenario it belongs to (the headline's, or for an
   *  all-types ADU headline the detached ADUs' line, whose panel it is); absent in bundles built before D-444. */
  sensitivity_measure?: { scenario: string; label: string; p50: number; same_as_headline: boolean } | null;
  /** The run's decisive-assumption panel: the median with that assumption pinned at listed values. */
  decisive: { assumption: string; why_decisive: string; pins: Record<string, number> } | null;
  math: { equation: string; steps: MathStep[]; notes: string[] };
  top_counties: { name: string; five_year: Quant }[];
  literature: LiteratureBenchmark | null;
  limits: string[];
}

export type Grade = "high" | "medium" | "low";
export interface GradedInput { grade: Grade; reason: string }

/** app/display_rules.json (D-174), copied into every bundle so the screen prints the cutoffs it uses. */
export interface DisplayRules {
  about: string;
  decision: string;
  odds: {
    any: { label: string; plain: string };
    meaningful: { label: string; share_of_current_law: number; plain: string; why: string };
    reading: string;
  };
  confidence: {
    levels: Grade[];
    /** D-480: "not shown" (no combined label); bundles built before it say "lowest". */
    combine: "lowest" | "not shown";
    combine_plain: string;
    range: { label: string; plain: string; high_max_ratio: number; medium_max_ratio: number; low_if_low_end_at_or_below_zero: boolean };
    data: {
      label: string; plain: string; ledger_file: string; ledger_grade: Record<string, Grade>; eligible_lot_mechanisms: string[];
      place: { plain: string; high_min_share_high: number; medium_min_share_high_or_medium: number };
    };
    validation: {
      label: string; plain: string; file: string; rules: Record<Grade, string>; retrocast_labels: Record<string, string>;
      mechanisms: Record<string, { label: string; retrocasts: string[]; lever_file?: string; note?: string }>;
      scenario_mechanism: Record<string, string>;
    };
  };
}

export interface AnswersFile {
  schema_version: string;
  fixture: false;
  state: string;
  state_abbr: string;
  state_fips: string;
  created: string;
  forecast_years: number[];
  outcome: string;
  /** Economies at least one choice has a result for; each choice lists its own in `conditions`. */
  economies_available: Economy[];
  economy_note: string;
  /** From the run's economy_conditions block (E-134): its framing, what moves with the economy, and its limits. */
  economy_limits: string[];
  /** The odds and confidence rules this bundle was built with (app/display_rules.json). */
  display_rules: DisplayRules;
  /** State Data Availability Ledger tier the confidence label used. */
  data_tier: string;
  runs: Record<string, RunRef>;
  /** D-336, D-341: a labelled range layer, with the label shown wherever a range is shown. Absent since D-345 (freeze-3 ranges everywhere). */
  ranges?: { decision: string; label: string; sum_note?: string };
  context: {
    baseline_five_year: Quant;
    manufactured_placed_five_year: Quant | null;
    manufactured_steps: MathStep[];
    manufactured_note: string | null;
  };
  choices: Choice[];
  limits: string[];
  /** Folder of the district bundle (contract.ts), when the state has one. */
  districts: string | null;
}

/** bundles/index.json; coverage and not_covered (D-460 (states lane)) come from app/lib/coverage.ts. */
export type { CoverageIndex as StateIndex } from "./coverage.ts";

// ---------------------------------------------------------------- helpers

/** Probability that the outcome exceeds x, read from the run's quantile grid (linear between grid points). */
export function chanceAbove(q: Quant, x: number): { p: number; bound: "exact" | "above" | "below" } {
  const grid: [number, number][] = Object.entries(q.quantiles ?? { p10: q.p10, p50: q.p50, p90: q.p90 })
    .map(([k, v]) => [Number(k.slice(1)) / 100, v] as [number, number])
    .filter(([p]) => Number.isFinite(p))
    .sort((a, b) => a[0] - b[0]);
  const first = grid[0]!, last = grid[grid.length - 1]!;
  if (x < first[1]) return { p: 1 - first[0], bound: "above" };
  if (x >= last[1]) return { p: 1 - last[0], bound: "below" };
  for (let i = 1; i < grid.length; i++) {
    const [pa, va] = grid[i - 1]!, [pb, vb] = grid[i]!;
    if (x < vb) {
      const t = vb === va ? 0 : (x - va) / (vb - va);
      return { p: 1 - (pa + t * (pb - pa)), bound: "exact" };
    }
  }
  return { p: 1 - last[0], bound: "below" };
}

/** "over 95%", "under 5%" or "about 70%" (nearest 5 points). */
export function formatChance(c: { p: number; bound: "exact" | "above" | "below" }): string {
  const pct = Math.round(c.p * 100);
  if (c.bound === "above") return `over ${pct}%`;
  if (c.bound === "below") return `under ${pct}%`;
  return `about ${Math.min(95, Math.max(5, Math.round(c.p * 20) * 5))}%`;
}

/** Threshold for the "meaningful" odds: a share (display rules; 1%) of the current-law median homes. */
export function oddsThreshold(baseline: Quant, share: number): number {
  return Math.round(baseline.p50 * share);
}

// ---------------------------------------------------------------- grades (display rules, D-174; worded by lib/knownFacts.ts, D-480)

const GRADE_ORDER: Record<Grade, number> = { high: 2, medium: 1, low: 0 };
export function lowestGrade(gs: Grade[]): Grade {
  return gs.reduce<Grade>((a, g) => (GRADE_ORDER[g] < GRADE_ORDER[a] ? g : a), "high");
}

/**
 * Data-tier grade (worked out when the bundle is built): the ledger tier's grade, lowered to the place-data grade
 * for reforms that count eligible lots. `place` counts the state's counties by eligible-lot confidence.
 */
/** D-360: mechanisms whose figure rests on the single-family-only zoning share; where that share is assumed, not measured, the data grade drops. */
export const ZONING_MECHANISMS = ["missing_middle"];
/** D-429: a grade one step lower (low stays low). */
export function stepDown(g: Grade): Grade {
  return g === "high" ? "medium" : "low";
}
/** D-429: the reason part that marks a zoning share borrowed from other places; zoningLine() reads it back for the screen. */
const BORROWED = /zoning share borrowed from similar places, not measured locally, in (\d+) of (?:the )?(\d+) counties/;
/**
 * D-432: a county count in a stored grade reason ("in 0 of 102 counties") counts the counties the model fits, which can
 * be fewer than the state has (Kansas: 102 of 105). Said that way on screen; reasons already worded so are left alone.
 */
export function fittedCounties(reason: string): string {
  return reason.replace(/\b(\d+) of (\d+) counties\b/g, "$1 of the $2 counties the model fits");
}
export function dataGrade(rules: DisplayRules, tier: string, mechanism: string, place: Record<string, number> | null, zoning?: { assumed: number; borrowed?: number; of: number } | null): GradedInput {
  const d = rules.confidence.data;
  const ledger = d.ledger_grade[tier];
  if (!ledger) throw new Error(`display rules: no grade for data tier ${tier}`);
  const parts = [`data tier ${tier} in the State Data Availability Ledger (${ledger})`];
  let grade: Grade = ledger;
  if (d.eligible_lot_mechanisms.includes(mechanism)) {
    const n = place ? Object.values(place).reduce((s, x) => s + x, 0) : 0;
    if (!place || n === 0) throw new Error(`display rules: ${mechanism} counts eligible lots but the run has no county eligible-lot confidence`);
    const hi = (place.high ?? 0) / n, hm = ((place.high ?? 0) + (place.medium ?? 0)) / n;
    const pg: Grade = hi >= d.place.high_min_share_high ? "high" : hm >= d.place.medium_min_share_high_or_medium ? "medium" : "low";
    grade = lowestGrade([ledger, pg]);
    parts.push(`eligible-lot counts at high confidence in ${place.high ?? 0} of the ${n} counties the model fits and at medium in ${place.medium ?? 0} (${pg})`);
  }
  // Assumed zoning (the share set to one, no range) caps the grade: low where most counties are assumed, medium where some are.
  if (ZONING_MECHANISMS.includes(mechanism) && zoning && zoning.assumed > 0 && zoning.of > 0) {
    const zg: Grade = zoning.assumed / zoning.of > 0.5 ? "low" : "medium";
    grade = lowestGrade([grade, zg]);
    parts.push(`zoning assumed, not measured, in ${zoning.assumed} of the ${zoning.of} counties the model fits (${zg})`);
  }
  // D-429: a zoning share borrowed from similar places in most counties, not measured there, lowers the grade one step.
  const borrowed = zoning?.borrowed ?? 0;
  if (ZONING_MECHANISMS.includes(mechanism) && zoning && zoning.of > 0 && borrowed / zoning.of > 0.5) {
    const zb = stepDown(grade);
    parts.push(`zoning share borrowed from similar places, not measured locally, in ${borrowed} of the ${zoning.of} counties the model fits (lowered one step, to ${zb})`);
    grade = zb;
  }
  return { grade, reason: parts.join("; ") };
}

/** D-429, D-480: the one line that says where the zoning share is borrowed, with the county count, or null. */
export function zoningLine(c: Choice): string | null {
  const m = BORROWED.exec(c.confidence_inputs.data.reason);
  return m ? `Zoning borrowed, not measured: the share of land zoned for single homes only comes from similar places in ${m[1]} of the ${m[2]} counties the model fits.` : null;
}

/** One retrocast as validation/humming.json criterion 5 lists it (only the fields read here). */
export interface RetrocastRow { case: string; conclusive: boolean; agrees_descriptively: boolean }
/** One lever as humming criterion 8 lists it (only the fields read here). */
export interface LeverRow { file: string; out_of_sample?: string | null }

/** Validation grade (worked out when the bundle is built) from the committed humming report. */
export function validationGrade(rules: DisplayRules, mechanism: string, retrocasts: RetrocastRow[], levers: LeverRow[]): GradedInput {
  const m = rules.confidence.validation.mechanisms[mechanism];
  if (!m) throw new Error(`display rules: no validation entry for mechanism ${mechanism}`);
  const cases = m.retrocasts.map((id) => {
    const r = retrocasts.find((x) => x.case === id);
    if (!r) throw new Error(`display rules: retrocast ${id} (${mechanism}) is not in validation/humming.json`);
    return r;
  });
  const lever = m.lever_file ? levers.find((l) => l.file === m.lever_file) : undefined;
  if (m.lever_file && !lever) throw new Error(`display rules: lever ${m.lever_file} is not in validation/humming.json`);
  if (cases.length > 0) {
    const name = (id: string) => rules.confidence.validation.retrocast_labels?.[id] ?? id;
    const list = cases.map((c) => name(c.case)).join("; ");
    const against = cases.filter((c) => !c.agrees_descriptively);
    const conclusive = cases.filter((c) => c.conclusive);
    if (against.length > 0) return { grade: "low", reason: `in ${against.map((c) => name(c.case)).join("; ")} the observed direction differed from the model's${against.some((c) => c.conclusive) ? "" : " (not conclusive)"} (retrocasts for ${m.label}: ${list})` };
    if (conclusive.length > 0) return { grade: "high", reason: `${conclusive.length} of ${cases.length} retrocasts for ${m.label} pass the effect gate (D-084) and none goes against the model (${list})` };
    return { grade: "medium", reason: `all ${cases.length} retrocasts for ${m.label} agree with the model's direction, none yet conclusive (${list})` };
  }
  if (lever) {
    const ok = /^confirmed/i.test(lever.out_of_sample ?? "");
    return { grade: ok ? "medium" : "low", reason: `no retrocast for ${m.label}; its lever's out-of-sample check is ${ok ? "confirmed" : "not confirmed"} (${m.lever_file})` };
  }
  return { grade: "low", reason: `no retrocast for ${m.label} yet${m.note ? `. ${m.note}` : ""}` };
}

// ---------------------------------------------------------------- odds (display rules, D-174)

/** Both chances under one economy: any added homes (increment above zero) and the meaningful threshold. */
export function odds(a: AnswersFile, c: Choice, e: Economy) {
  const r = quantFor(c, e);
  if (!r) return null;
  const threshold = oddsThreshold(r.baseline_five_year, a.display_rules.odds.meaningful.share_of_current_law);
  return { any: chanceAbove(r.five_year, 0), meaningful: chanceAbove(r.five_year, threshold), threshold, baseline_median: r.baseline_five_year.p50 };
}

/** The meaningful threshold in plain words, with the state's numbers. */
export function thresholdText(a: AnswersFile, c: Choice, e: Economy): string | null {
  const o = odds(a, c, e);
  if (!o) return null;
  const share = a.display_rules.odds.meaningful.share_of_current_law;
  const pct = (x: number) => `${Math.round(x * 1000) / 10}%`;
  return `at least ${formatCount(o.threshold)} more homes over ${periodLabel(a.forecast_years)} than under current law, which is ${pct(share)} of the ${formatCount(o.baseline_median)} homes likely to be permitted under current law${e === "typical" ? "" : ` in ${e === "expansion" ? "an" : "a"} ${e} economy`}, or about ${pct(share * Math.max(1, a.forecast_years.length))} of one average year's permits`;
}

export function periodLabel(years: number[]): string {
  return years.length ? `${years[0]} to ${years[years.length - 1]}` : "the five years";
}

export function quantFor(c: Choice, e: Economy): { five_year: Quant; baseline_five_year: Quant } | null {
  return c.conditions[e] ?? null;
}

/** A sentence as text and figures; each figure links to Show the math on screen. */
export type Part = string | { figure: string; label: string };
export const partsText = (ps: Part[]): string => ps.map((p) => (typeof p === "string" ? p : p.figure)).join("");

/** The guided answer in one sentence: range first, median, baseline in the same sentence, economy named. */
export function answerParts(a: AnswersFile, c: Choice, e: Economy): Part[] | null {
  const under = c.kind === "bill" ? `${a.state} ${c.label}` : `the ${lowerFirst(c.label)} in ${a.state}`;
  const standIn = c.stand_in ? ` (${c.stand_in})` : "";
  // Paul (2026-11-30): no figure at all, only the reason (never a 0 or a range).
  if (c.not_available) return [`Additional homes under ${under}${standIn}: ${c.not_available}.`];
  const r = quantFor(c, e);
  if (!r) return null;
  const q = r.five_year;
  const what = c.cost_only ? "Additional homes likely to be permitted from the cost saving alone" : "Additional homes likely to be permitted";
  return [
    `${what} over ${periodLabel(a.forecast_years)} under ${under}${standIn}, relative to current law: range `,
    { figure: formatCount(q.p10), label: `${RANGE_LOW} (P10)` }, " to ", { figure: formatCount(q.p90), label: `${RANGE_HIGH} (P90)` },
    ", median ", { figure: formatCount(q.p50), label: "median (P50)" },
    `, under ${ECONOMY_LABEL[e].toLowerCase()} economic conditions (the result falls inside the range ${RANGE_CHANCE}).`,
  ];
}

export function answerSentence(a: AnswersFile, c: Choice, e: Economy): string | null {
  const p = answerParts(a, c, e);
  return p ? partsText(p) : null;
}

/** D-228, D-271: odds are shown only for a back-tested result with no held alternative estimate. */
export function showsOdds(c: Choice): boolean {
  return c.back_tested !== false && !c.alternative_estimate;
}

/** The two odds lines, in plain words, with the threshold written out. */
export function oddsSentences(a: AnswersFile, c: Choice, e: Economy): { any: string; meaningful: string } | null {
  if (!showsOdds(c)) return null;
  const o = odds(a, c, e);
  if (!o) return null;
  const rules = a.display_rules.odds;
  return {
    any: `${rules.any.label} (more than zero over ${periodLabel(a.forecast_years)}, relative to current law): ${formatChance(o.any)}.`,
    meaningful: `${rules.meaningful.label}: ${formatChance(o.meaningful)}. The threshold is ${thresholdText(a, c, e)}.`,
  };
}

/** D-444: the sensitivity panel's central figure and what it measures; the headline when the bundle predates the field. */
export function sensitivityMeasure(c: Choice): { label: string; p50: number; sameAsHeadline: boolean } | null {
  if (c.sensitivity_measure) return { label: c.sensitivity_measure.label, p50: c.sensitivity_measure.p50, sameAsHeadline: c.sensitivity_measure.same_as_headline };
  const p50 = c.conditions.typical?.five_year.p50;
  return p50 === undefined ? null : { label: c.label, p50, sameAsHeadline: true };
}

/** The "why" line: the assumption with the largest swing in the precomputed panel, stated on the panel's own measure
 *  (D-444: for an all-types ADU headline the panel is the detached ADUs', so its median is the detached one). */
export function whyLine(c: Choice): string | null {
  const top = [...c.assumptions].sort((x, y) => y.swing - x.swing)[0];
  if (!top) return c.decisive ? `Why: ${c.decisive.why_decisive}.` : null;
  const k = sensitivityMeasure(c);
  const of = k && !k.sameAsHeadline ? `for ${lowerFirst(k.label)}, part of the headline, the median (${formatCount(k.p50)})` : "the median";
  // the panel's own basis note, where it was computed without this bill's overlay (SB 1346's municipal exclusions)
  const basis = c.sensitivity_basis && /without/.test(c.sensitivity_basis) ? " (from a sensitivity panel computed without this bill's overlay)" : "";
  return `Why: ${of} moves most with ${lowerFirst(top.label)} (${top.evidence}); with it at the low end of its range that median is ${formatCount(top.result_at_low)}, at the high end ${formatCount(top.result_at_high)}${basis}.`;
}

function lowerFirst(s: string): string {
  return /^[A-Z][a-z]/.test(s) ? s[0]!.toLowerCase() + s.slice(1) : s;
}

/** Show-the-math steps for what the app derives from the run's quantiles (odds) and what the data and track-record
 *  lines rest on (the stored grade reasons, with the grade words taken out: D-480). */
export function derivedSteps(a: AnswersFile, c: Choice, e: Economy): MathStep[] {
  const r = quantFor(c, e);
  const o = odds(a, c, e);
  if (!r || !o) return [];
  const rules = a.display_rules;
  const share = rules.odds.meaningful.share_of_current_law;
  const grid = r.five_year.quantiles ? "the 5th to 95th percentile grid of the result" : "the result's 10th, 50th and 90th percentiles (this economy's block carries no finer grid)";
  const src = e === "typical" || c.conditions[e]?.same_as_typical ? "increment_vs_baseline.five_year_total.quantiles" : `economy_conditions.conditions.${e}.increments_five_year.${c.scenario}`;
  const read = (ch: ReturnType<typeof chanceAbove>) => `${formatChance(ch)}, read from ${grid} with straight-line steps between grid points${ch.bound === "exact" ? "" : "; beyond the grid only a bound is given"}`;
  // D-228 (Paul, C1): no odds for missing-middle results; the held alternative estimate is shown instead.
  // D-271 (Paul, 2026-10-22): no odds for a result that is not back-tested.
  const oddsSteps: MathStep[] = !showsOdds(c) ? [] : [
    { label: `${rules.odds.any.label} (display rule: the chance the result is above zero)`, value: read(o.any), source: src },
    { label: `Meaningful threshold (display rule: ${Math.round(share * 1000) / 10}% of the current-law median over the five years)`, value: `${Math.round(share * 1000) / 10}% × ${formatWhole(o.baseline_median)} = ${formatWhole(o.threshold)} (unrounded, as the run file holds them)`, source: e === "typical" ? "baseline.five_year_total.p50" : `economy_conditions.conditions.${e}.baseline_five_year.p50` },
    { label: rules.odds.meaningful.label, value: read(o.meaningful), source: src },
  ];
  return [
    ...oddsSteps,
    { label: "What the data line rests on", value: plainReason(c.confidence_inputs.data.reason), source: `${rules.confidence.data.ledger_file}; run JSON eligible_lots.counties[].confidence` },
    { label: "What the track record line rests on", value: plainReason(c.confidence_inputs.validation.reason), source: rules.confidence.validation.file },
  ];
}

/**
 * f7/audit item 2 (outside reviewer): under expansion or downturn, the trace leads with the selected economy's own
 * figures: its quantiles as the run file holds them, the field they are read from, and how each is rounded for the
 * screen, so a reader gets from the raw value to the shown figure without the typical economy's chain.
 */
export function economyTraceSteps(a: AnswersFile, c: Choice, e: Economy): MathStep[] {
  const r = c.conditions[e];
  if (e === "typical" || !r) return [];
  const i = a.choices.indexOf(c);
  const econ = ECONOMY_LABEL[e].toLowerCase();
  const base = `bundles/${a.state_abbr.toLowerCase()}/answers.json#/choices/${i}/conditions/${e}`;
  const runField = r.same_as_typical ? "increment_vs_baseline.five_year_total (the typical result, reused: this reform does not move with the economy)" : `economy_conditions.conditions.${e}.increments_five_year.${c.scenario}`;
  const shown = (q: Quant) => [["10th percentile", q.p10], ["median", q.p50], ["90th percentile", q.p90]].map(([w, v]) => `${w} ${formatWhole(v as number)}, shown as ${formatCount(v as number)}`).join("; ");
  return [
    { label: `Result under the ${econ} economy: added homes over five years, relative to current law (raw, as the run file holds it)`, value: shown(r.five_year), source: `${base}/five_year, from the run JSON ${runField}` },
    { label: `Current law under the ${econ} economy (raw)`, value: shown(r.baseline_five_year), source: `${base}/baseline_five_year, from the run JSON economy_conditions.conditions.${e}.baseline_five_year` },
    { label: "Rounding from raw to shown", value: "home counts under 1,000 to the nearest 10, under 100,000 to the nearest 100, above that to three significant figures (the rounding rule under About these labels)", source: "app/lib/stats.ts roundHomes" },
    ...(r.stress_label ? [{ label: `What the ${econ} economy changes for this reform`, value: r.stress_label, source: `${base}/stress_label` }] : []),
  ];
}

/**
 * The reproduce line on the comparison page (lane f6/headline, after the second judging round). The run's own command
 * starts with make data-live, which refreshes the data rather than remaking the published figures (README, "The live
 * command"), so it is not offered as the way to reproduce them. Pennsylvania and New Hampshire get the offline route
 * docs/REPLICATION.md documents; other states say plainly that they have no offline route yet and where their published
 * figures are kept. The model command itself is shown without the data step.
 */
export const OFFLINE_REPRODUCE = "make setup && make data && make app && make repro-check";
export const OFFLINE_STATES = ["42", "33"] as const;
const LIVE_PREFIX = /^make setup && make data-live && /;
export function reproduceLine(r: RunRef, fips?: string): string {
  const model = r.command.replace(LIVE_PREFIX, "");
  if (model === r.command) return `Run ${r.run_id}: ${r.command}`;
  if (fips && (OFFLINE_STATES as readonly string[]).includes(fips)) return `Run ${r.run_id}. Reproduce the published figures offline (docs/REPLICATION.md): ${OFFLINE_REPRODUCE}. The model command for this run: ${model}.`;
  return `Run ${r.run_id}: ${model}. This state has no offline route yet: its inputs are the live tables, which publishers have since revised, so a fresh download does not give the published figures; those are kept in validation/repro/quantiles/ (docs/REPLICATION.md).`;
}

/** Light structural check of an answers file; throws with a reason. */
export function parseAnswers(raw: unknown): AnswersFile {
  const o = raw as Partial<AnswersFile> | null;
  if (!o || typeof o !== "object") throw new Error("answers: not an object");
  const major = Number(String(o.schema_version ?? "").split(".")[0]);
  if (major !== ANSWERS_SCHEMA_MAJOR) throw new Error(`answers: schema ${String(o.schema_version)} is not supported`);
  if (!Array.isArray(o.choices) || o.choices.length === 0) throw new Error("answers: no choices");
  if (!o.runs || typeof o.runs !== "object") throw new Error("answers: no runs");
  for (const c of o.choices) {
    if (!o.runs[c.run]) throw new Error(`answers: choice ${c.id} names run ${c.run}, which is not listed`);
    if (c.not_available) {
      if (c.conditions && Object.keys(c.conditions).length) throw new Error(`answers: choice ${c.id} is not available but carries a result`);
      continue;
    }
    if (!c.conditions?.typical) throw new Error(`answers: choice ${c.id} has no typical-economy result`);
    const q = c.conditions.typical.five_year;
    if (!(q.p10 <= q.p50 && q.p50 <= q.p90)) throw new Error(`answers: choice ${c.id} has P10 > P50 or P50 > P90`);
  }
  if (!o.economies_available?.includes("typical")) throw new Error("answers: typical economy missing");
  const dr = o.display_rules;
  if (!Array.isArray(o.economy_limits) || typeof o.data_tier !== "string") throw new Error("answers: economy_limits or data_tier missing (rebuild the bundle)");
  if (!dr || typeof dr.odds?.meaningful?.share_of_current_law !== "number" || !dr.confidence?.range || !["lowest", "not shown"].includes(dr.confidence.combine)) throw new Error("answers: display rules missing or not recognised");
  for (const c of o.choices) if (!c.confidence_inputs?.data?.grade || !c.confidence_inputs?.validation?.grade) throw new Error(`answers: choice ${c.id} has no confidence inputs`);
  return o as AnswersFile;
}
