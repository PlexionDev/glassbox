/**
 * What is known about a result, in three short lines (D-480, Paul's ruling of 2026-12-10, which replaces the single
 * high, medium or low label of D-174): the range, the data the result is built on, and its track record.
 *
 * What: pure wording. rangeFact() words the result's 80% range; dataFact() words the data-tier grade's own inputs (the
 *       State Data Availability Ledger tier and, for reforms that count eligible lots, how many counties have lot
 *       counts from county parcel records, and whether the single-family zoning share is borrowed or assumed);
 *       trackFact() words the validation grade's own inputs (the retrocasts for this kind of reform in
 *       validation/humming.json criterion 5 with their labels, or the lever's out-of-sample check, criterion 8), and
 *       for the current-law baseline its back-test. The adapters (dataFacts, trackFacts) read those inputs back from
 *       the grades and reasons the answer bundle already stores, so no bundle, grade or number changes.
 * Why:  a reader trusts what they can check. A lone "low confidence" said nothing about why; these lines say what the
 *       result rests on. The wording rules are published in app/display_rules.json (known_facts), which the
 *       "About these labels" panel prints; tests/app/known-facts.test.ts holds the two in step.
 * Inputs/outputs: plain values; no I/O.
 */
import { formatCount } from "./stats.ts";
import type { AnswersFile, Choice, Economy, Quant } from "./answers.ts";

/** The three line labels, in order. */
export const FACT_LABELS = { range: "Range", data: "Data", track: "Track record" } as const;
export type FactKey = keyof typeof FACT_LABELS;
export interface FactLine { key: FactKey; label: string; text: string }
export interface KnownFactsView { lines: FactLine[] }

/** The chance an 80% range holds the outcome, in the words Paul approved. */
export const RANGE_CHANCE = "4 in 5 chance";

// ---------------------------------------------------------------- wording (the rules app/display_rules.json publishes)

/** Data line for reforms that do not count eligible lots: the ledger tier, in the ledger's own terms. */
export const TIER_WORDS: Record<string, string> = {
  T1: "Built on statewide parcel and zoning maps.",
  T2: "Built on statewide parcel or land-use maps; no statewide zoning map.",
  T3: "Built on county parcel data where counties publish it; no statewide map.",
  T4: "Built on national data and statewide averages; no usable state parcel data.",
  R: "Built on national data and statewide averages; the state's own parcel data are restricted.",
};
/** Data line for reforms that count eligible lots (ADU, missing middle, transit-oriented): where the lot counts come from. */
export const LOT_WORDS = {
  all: "Built on county parcel data in every county.",
  most: "Built on county parcel data in most counties; estimated from Census housing counts in the rest.",
  few: "Built mostly on statewide averages; county parcel data in only a few counties.",
  none: "Built on statewide averages: lot counts are estimated from Census housing counts, not county parcel data.",
} as const;
/** Added to the data line where the single-family-only zoning share is not measured (missing middle). */
export const ZONING_WORDS = {
  borrowed: "The single-family zoning share is borrowed from similar places, not measured.",
  assumed_most: "Single-family zoning is assumed, not measured, in most counties.",
  assumed_some: "Single-family zoning is assumed, not measured, in some counties.",
} as const;
/** Track record lines. {n} is a count in words, {cases} the retrocasts' labels, {against} those that went the other way. */
export const TRACK_WORDS = {
  baseline: "Back-tested against past permit history.",
  baseline_coverage: "Back-tested against past permit history: in back-tests that ran into a bust, the state 80% range held the real count {coverage} of the time over years one to five.",
  none: "Not yet tested against a past reform of this kind.",
  lever_confirmed: "Not yet tested against a past reform of this kind; its rule passed a check on cases it was not fitted to.",
  lever_unconfirmed: "Not yet tested against a past reform of this kind, and its rule has not passed a check on cases it was not fitted to.",
  matched_one: "Checked against a past reform{cases} and matched its direction.",
  matched: "Checked against {n} past reforms{cases} and matched their direction{conclusive}.",
  open_one: "Checked against a past reform{cases}; result not yet conclusive.",
  open: "Checked against {n} past reforms{cases}; results not yet conclusive.",
  against: "Checked against {n} past reforms{cases}; in {k}{against} the change seen went the other way from the model's{tentative}.",
} as const;
/** Said where a figure has no graded inputs of its own. */
export const AREA_NOTE = "What is known is stated for the statewide result; this area's figure is a share of it.";
export const YOURS_NOTE = "Your settings are an untested combination: not checked against past reforms or past permit history.";

/** What the three lines are, in plain words ("About these labels" prints it; app/display_rules.json known_facts.plain). */
export const KNOWN_PLAIN = "Beside each result, three short lines say what is known about it: the range it likely falls in, the data it is built on, and its track record against what really happened. They replace the single high, medium or low label shown before, which said little about why. They are display rules, not model outputs: they read the run's own range, the State Data Availability Ledger and the committed validation results, and change no number. Where a result is known to lean one way, such as missing middle running high, that warning is shown beside it as well.";

/** Every wording rule, in order: which line, when it applies, and the sentence (app/display_rules.json known_facts.wording). */
export const WORDING_RULES: { line: FactKey; when: string; text: string }[] = [
  { line: "range", when: "Every result: the low and high ends of its 80% range (the 10th and 90th percentiles of the simulated futures)", text: "Likely between {low} and {high} (4 in 5 chance)." },
  { line: "data", when: "Current-law baseline", text: "Built on each county's own permit history (Census building permits)." },
  { line: "data", when: "ADU, missing-middle and transit-oriented results, with lot counts from county parcel records in every county the model fits", text: LOT_WORDS.all },
  { line: "data", when: "The same, in at least half of the counties", text: LOT_WORDS.most },
  { line: "data", when: "The same, in fewer than half but at least one", text: LOT_WORDS.few },
  { line: "data", when: "The same, in none", text: LOT_WORDS.none },
  { line: "data", when: "Parking, fee and single-stair results, State Data Availability Ledger tier T1", text: TIER_WORDS.T1! },
  { line: "data", when: "The same, ledger tier T2", text: TIER_WORDS.T2! },
  { line: "data", when: "The same, ledger tier T3", text: TIER_WORDS.T3! },
  { line: "data", when: "The same, ledger tier T4", text: TIER_WORDS.T4! },
  { line: "data", when: "The same, ledger tier R (restricted)", text: TIER_WORDS.R! },
  { line: "data", when: "Added for missing middle where the single-family-only zoning share is borrowed from similar places in more than half of the counties", text: ZONING_WORDS.borrowed },
  { line: "data", when: "Added for missing middle where that share is assumed in more than half of the counties", text: ZONING_WORDS.assumed_most },
  { line: "data", when: "Added for missing middle where that share is assumed in some counties", text: ZONING_WORDS.assumed_some },
  { line: "track", when: "Current-law baseline", text: TRACK_WORDS.baseline },
  { line: "track", when: "Current-law baseline, typical economy, where the page has the back-test figure", text: TRACK_WORDS.baseline_coverage },
  { line: "track", when: "No past reform of this kind has been re-run (validation/humming.json, criterion 5)", text: TRACK_WORDS.none },
  { line: "track", when: "A policy lever with no past reform, whose check on cases it was not fitted to is confirmed (criterion 8)", text: TRACK_WORDS.lever_confirmed },
  { line: "track", when: "The same, not confirmed", text: TRACK_WORDS.lever_unconfirmed },
  { line: "track", when: "Past reforms re-run, all matching the model's direction, none conclusive", text: TRACK_WORDS.open },
  { line: "track", when: "Past reforms re-run, at least one conclusively matching the model's direction and none against it", text: TRACK_WORDS.matched },
  { line: "track", when: "Past reforms re-run, at least one where the change seen went the other way", text: TRACK_WORDS.against },
];

const WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
/** A small count in words (template text carries no digit in the generated documents). */
export function countWord(n: number): string {
  if (!Number.isInteger(n) || n < 0 || n >= WORDS.length) throw new Error(`known facts: no word for ${n}`);
  return WORDS[n]!;
}
const fill = (t: string, v: Record<string, string>) => t.replace(/\{(\w+)\}/g, (_, k: string) => v[k] ?? "");

/** "Likely between 4,583 and 14,160 (4 in 5 chance)." */
export function rangeFact(q: Pick<Quant, "p10" | "p90">): string {
  return `Likely between ${formatCount(q.p10)} and ${formatCount(q.p90)} (${RANGE_CHANCE}).`;
}

/** The data-tier grade's inputs: the ledger tier, the counties with lot counts from county parcel records, zoning. */
export interface DataFacts {
  tier: string;
  /** For reforms that count eligible lots: counties whose lot counts come from county parcel records, of those the model fits. */
  lots: { parcel: number; of: number } | null;
  /** Where the single-family-only zoning share is not measured in the counties the model fits. */
  zoning: { kind: "borrowed" | "assumed"; n: number; of: number } | null;
}
export function dataFact(d: DataFacts): string {
  let s: string;
  if (d.lots) {
    if (!(d.lots.of > 0)) throw new Error("known facts: lot counts with no counties");
    const share = d.lots.parcel / d.lots.of;
    s = share >= 1 ? LOT_WORDS.all : share >= 0.5 ? LOT_WORDS.most : d.lots.parcel > 0 ? LOT_WORDS.few : LOT_WORDS.none;
  } else {
    const t = TIER_WORDS[d.tier];
    if (!t) throw new Error(`known facts: no wording for data tier ${d.tier}`);
    s = t;
  }
  if (d.zoning && d.zoning.n > 0) {
    s += ` ${d.zoning.kind === "borrowed" ? ZONING_WORDS.borrowed : d.zoning.n / d.zoning.of > 0.5 ? ZONING_WORDS.assumed_most : ZONING_WORDS.assumed_some}`;
  }
  return s;
}

/** The validation grade's inputs (or the baseline's back-test). Case names are the retrocast labels as published. */
export type TrackFacts =
  | { kind: "baseline"; coverage: string | null }
  | { kind: "none" }
  | { kind: "lever"; confirmed: boolean }
  | { kind: "retrocasts"; cases: string[]; conclusive: number; against: string[]; againstConclusive: boolean };
/** names: false leaves the case labels out (the generated documents, whose template text holds no digit). */
export function trackFact(t: TrackFacts, o: { names?: boolean } = {}): string {
  const names = o.names !== false;
  if (t.kind === "baseline") return t.coverage ? fill(TRACK_WORDS.baseline_coverage, { coverage: t.coverage }) : TRACK_WORDS.baseline;
  if (t.kind === "none") return TRACK_WORDS.none;
  if (t.kind === "lever") return t.confirmed ? TRACK_WORDS.lever_confirmed : TRACK_WORDS.lever_unconfirmed;
  const n = t.cases.length;
  if (n === 0) return TRACK_WORDS.none;
  const cases = names ? ` (${t.cases.join("; ")})` : "";
  if (t.against.length > 0) {
    return fill(TRACK_WORDS.against, { n: countWord(n), cases, k: countWord(t.against.length), against: names ? ` (${t.against.join("; ")})` : "", tentative: t.againstConclusive ? "" : ", though not conclusively" });
  }
  if (t.conclusive > 0) {
    if (n === 1) return fill(TRACK_WORDS.matched_one, { cases });
    return fill(TRACK_WORDS.matched, { n: countWord(n), cases, conclusive: t.conclusive < n ? `, conclusively in ${countWord(t.conclusive)}` : "" });
  }
  return n === 1 ? fill(TRACK_WORDS.open_one, { cases }) : fill(TRACK_WORDS.open, { n: countWord(n), cases });
}

/** The three lines, in order. */
export function factLines(range: Pick<Quant, "p10" | "p90">, data: string, track: string): KnownFactsView {
  return { lines: [
    { key: "range", label: FACT_LABELS.range, text: rangeFact(range) },
    { key: "data", label: FACT_LABELS.data, text: data },
    { key: "track", label: FACT_LABELS.track, text: track },
  ] };
}

// ---------------------------------------------------------------- adapters: the grades the bundle already stores

const LOTS = /eligible-lot counts at high confidence in (\d+) of (?:the )?(\d+) counties/;
const BORROWED = /zoning share borrowed from similar places, not measured locally, in (\d+) of (?:the )?(\d+) counties/;
const ASSUMED = /zoning assumed, not measured, in (\d+) of (?:the )?(\d+) counties/;

/** The data-tier grade's inputs, read back from the stored grade reason (app/lib/answers.ts dataGrade wrote it). */
export function dataFacts(a: AnswersFile, c: Choice): DataFacts {
  const r = c.confidence_inputs.data.reason;
  const lotMech = a.display_rules.confidence.data.eligible_lot_mechanisms.includes(c.mechanism);
  const m = LOTS.exec(r);
  if (lotMech && !m) throw new Error(`known facts: ${a.state_abbr} ${c.id} counts eligible lots but its data reason gives no county count`);
  const b = BORROWED.exec(r), s = ASSUMED.exec(r);
  return {
    tier: a.data_tier,
    lots: lotMech && m ? { parcel: Number(m[1]), of: Number(m[2]) } : null,
    zoning: b ? { kind: "borrowed", n: Number(b[1]), of: Number(b[2]) } : s ? { kind: "assumed", n: Number(s[1]), of: Number(s[2]) } : null,
  };
}

const AGAINST = /^in (.+?) the observed direction differed from the model's( \(not conclusive\))?/;
const CONCLUSIVE = /^(\d+) of (\d+) retrocasts/;
/** The validation grade's inputs, read back from the bundle's rules (the retrocasts per kind of reform) and stored grade. */
export function trackFacts(a: AnswersFile, c: Choice): TrackFacts {
  const v = a.display_rules.confidence.validation;
  const m = v.mechanisms[c.mechanism];
  if (!m) throw new Error(`known facts: no validation entry for ${c.mechanism}`);
  const g = c.confidence_inputs.validation;
  if (m.retrocasts.length > 0) {
    const cases = m.retrocasts.map((id) => v.retrocast_labels[id] ?? id);
    if (g.grade === "low") {
      const x = AGAINST.exec(g.reason);
      if (!x) throw new Error(`known facts: ${c.id} is graded low with retrocasts but its reason names none against the model`);
      return { kind: "retrocasts", cases, conclusive: 0, against: cases.filter((l) => x[1]!.includes(l)), againstConclusive: !x[2] };
    }
    if (g.grade === "high") {
      const x = CONCLUSIVE.exec(g.reason);
      if (!x) throw new Error(`known facts: ${c.id} is graded high but its reason gives no conclusive count`);
      return { kind: "retrocasts", cases, conclusive: Number(x[1]), against: [], againstConclusive: false };
    }
    return { kind: "retrocasts", cases, conclusive: 0, against: [], againstConclusive: false };
  }
  if (m.lever_file) return { kind: "lever", confirmed: g.grade !== "low" };
  return { kind: "none" };
}

/** The three lines for a bill or reform under one economy; null where the run has no result (or no figure at all). */
export function knownFacts(a: AnswersFile, c: Choice, e: Economy, o: { names?: boolean } = {}): KnownFactsView | null {
  if (c.not_available) return null;
  const r = c.conditions[e];
  if (!r) return null;
  return factLines(r.five_year, dataFact(dataFacts(a, c)), trackFact(trackFacts(a, c), o));
}

/** Data line for the current-law baseline: it rests on each county's own permit history (Census building permits). */
export const BASELINE_DATA = "Built on each county's own permit history (Census building permits).";
/** The three lines for the current-law baseline; coverage is the generated back-test figure, where the page has it. */
export function baselineFacts(q: Pick<Quant, "p10" | "p90">, coverage: string | null = null): KnownFactsView {
  return factLines(q, BASELINE_DATA, trackFact({ kind: "baseline", coverage }));
}

/** The stored grade reasons for the details view, with the grade words taken out (no high, medium or low label). */
export function plainReason(reason: string): string {
  return reason
    .replace(/\bdata tier (T[1-4]|R) in the State Data Availability Ledger \((?:high|medium|low)\)/, (_, t: string) => `the State Data Availability Ledger rates the state's parcel, zoning and land-use data ${t} (${TIER_NAMES[t] ?? t})`)
    .replace(/\beligible-lot counts at high confidence in (\d+) of (?:the )?(\d+) counties(?: the model fits)? and at medium in (\d+) \((?:high|medium|low)\)/,
      (_, h: string, n: string, m: string) => `eligible-lot counts from county parcel records in ${h} of the ${n} counties the model fits, estimated within a tested error (or counted with caveats) in ${m}, and roughly estimated in the other ${Number(n) - Number(h) - Number(m)}`)
    .replace(/\b(\d+) of (\d+) counties\b/g, "$1 of the $2 counties the model fits")
    .replace(/\s*\(lowered one step, to (?:high|medium|low)\)/g, "")
    .replace(/\s*\((?:high|medium|low)\)/g, "");
}
const TIER_NAMES: Record<string, string> = { T1: "statewide parcels and zoning", T2: "statewide parcels or land use, no zoning", T3: "county patchwork", T4: "national data only", R: "restricted, so national data are used" };
