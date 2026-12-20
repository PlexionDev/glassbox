/**
 * What is known about a result, in three short lines (D-480, Paul's ruling of 2026-12-10, which replaces the single
 * high, medium or low label of D-174): the range, the data the result is built on, and its track record.
 *
 * What: pure wording. rangeFact() words the result's range; dataFact() words the data-tier grade's own inputs (the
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

/** Share the scope and arithmetic of all-types ADU totals across staff materials. */
export const ADU_TOTAL_SCOPE = "The bill also counts conversions and junior ADUs outside the Census baseline. Its total is a broader measure.";
export const ADU_TOTAL_METHOD = "The model calculates the total in each simulated future. Adding the two middle estimates can give a different total.";

/** The three line labels, in order. */
export const FACT_LABELS = { range: "Range", data: "Data", track: "Track record" } as const;
export type FactKey = keyof typeof FACT_LABELS;
export interface FactLine { key: FactKey; label: string; text: string }
export interface KnownFactsView { lines: FactLine[] }

/**
 * What the range (P10 to P90) is, in words: a statement about the model's own simulated futures, not a promise about real
 * outcomes. How often such ranges really held the outcome is the track record's (the measured back-test hit rate by
 * level; coordinator ruling from the judging panel, 2026-12-10, which replaced Paul's first wording, "4 in 5 chance").
 */
export const RANGE_CHANCE = "in four of every five of the model's simulated futures";

/**
 * Range words for every surface (lead's call under Paul's ruling, 2026-12-11): a range is never called "80%" on screen or
 * in a document, because back-tests show such ranges do not hold four outcomes in five everywhere. Short labels say
 * "range"; the first mention in a view or section says what it is (rangeBetween); the P10 and P90 ends are named
 * RANGE_LOW and RANGE_HIGH; back-test verdicts say RANGE_INSIDE or RANGE_OUTSIDE. Data keys keep their names.
 */
export const RANGE_LOW = "low end of the range";
export const RANGE_HIGH = "high end of the range";
export const RANGE_INSIDE = "inside the range";
export const RANGE_OUTSIDE = "outside the range";
/** "between 4,563 and 14,143 in four of every five of the model's simulated futures" (lower case; the caller adds a capital). */
export const rangeBetween = (low: string, high: string): string => `between ${low} and ${high} ${RANGE_CHANCE}`;
/**
 * Stored text copied from a committed record (the calibration card) in the range words: "80% range" and "80% ranges"
 * become "range" and "ranges". The same rule is in tools/brief_check.py (plain_range), which checks the copies.
 */
export const plainRange = (s: string): string =>
  s.replace(/\b([Aa])n 80 ?(?:%|percent) (ranges?)\b/g, "$1 $2").replace(/\b80 ?(?:%|percent) (ranges?)\b/g, "$1");
/** The short label: "range 4,563 to 14,143". */
export const rangeShort = (low: string, high: string): string => `range ${low} to ${high}`;

/** The measured back-test hit rates of the published ranges, by level, as shown (app/lib/displayFigures.ts backtests()). */
export interface Backtests {
  /** all: start years 2016, 2018 and 2019, ranges set only from outcomes known at each start (the gating row); wide: all
   *  eight start years 2010 to 2019, where the ranges of 2010 to 2014 used later outcomes (docs/REPLICATION.md's figure). */
  state: { all: string; wide: string; bust1: string; bust2: string };
  county: { all: string; bust1: string; small: string; year: string };
}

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
  baseline_state: "Back-tested against past permit history: state ranges held the real count {all} of the time in back-tests whose ranges used only what was known at each start, and {wide} across all back-tests, where some ranges used later outcomes; but only {bust1} over years one to five and {bust2} over years two to six when those years ran into a bust.",
  baseline_county: "Back-tested against past permit history: county ranges held the real count {all} of the time in back-tests whose ranges used only what was known at each start, {bust1} when the years ran into a bust, {small} for counties that permit fewer than twenty homes in five years, and {year} so far this year.",
  reform_range: "The range of added homes has no back-test of its own; the state current-law ranges it rests on held the real count {all} of the time in back-tests whose ranges used only what was known at each start ({wide} across all back-tests, where some ranges used later outcomes), but only {bust1} and {bust2} when the years ran into a bust.",
  none: "Not yet tested against a past reform of this kind.",
  lever_confirmed: "Not yet tested against a past reform of this kind; its rule passed a check on cases it was not fitted to.",
  lever_unconfirmed: "Not yet tested against a past reform of this kind, and its rule has not passed a check on cases it was not fitted to.",
  matched_one: "Checked against a past reform{cases} and matched its direction.",
  matched: "Checked against {n} past reforms{cases} and matched their direction{conclusive}.",
  open_one: "Checked against a past reform{cases}; result not yet conclusive.",
  open: "Checked against {n} past reforms{cases}; results not yet conclusive.",
  against: "Checked against {n} past reforms{cases}; in {k}{against} the change seen went the other way from the model's{tentative}.",
} as const;
/**
 * The bundles' general limit on what a range is (written by app/scripts/build-bundles.ts) promised a hit rate ("about one
 * outcome in five falls outside it"); it is shown in these words instead (no digit, so the documents quote it plainly).
 */
export const OLD_RANGE_LIMIT = "Each range is the 10th to 90th percentile of the simulated futures: about one outcome in five falls outside it.";
export const RANGE_LIMIT = "Each range spans four in five of the model's simulated futures, not a promised hit rate; the track record says how often such ranges held.";
export const plainLimit = (s: string): string => (s.trim() === OLD_RANGE_LIMIT ? RANGE_LIMIT : s);

/** Said where a figure has no graded inputs of its own. */
export const AREA_NOTE = "What is known is stated for the statewide result; this area's figure is a share of it.";
export const YOURS_NOTE = "Your settings are an untested combination: not checked against past reforms or past permit history.";

/** What the three lines are, in plain words ("About these labels" prints it; app/display_rules.json known_facts.plain). */
export const KNOWN_PLAIN = "Beside each result, three short lines say what is known about it: the range of the model's simulated futures, the data it is built on, and its track record against what really happened, including how often ranges like it held the real count in back-tests. They replace the single high, medium or low label shown before, which said little about why. They are display rules, not model outputs: they read the run's own range, the State Data Availability Ledger and the committed validation results, and change no number. Where a result is known to lean one way, such as missing middle running high, that warning is shown beside it as well.";

/** Every wording rule, in order: which line, when it applies, and the sentence (app/display_rules.json known_facts.wording). */
export const WORDING_RULES: { line: FactKey; when: string; text: string }[] = [
  { line: "range", when: "Every result: the low and high ends of its range (the 10th and 90th percentiles of the simulated futures); how often such ranges held the real count is in the track record", text: `Between {low} and {high} ${RANGE_CHANCE}.` },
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
  { line: "track", when: "Current-law baseline, where the page has no back-test figures", text: TRACK_WORDS.baseline },
  { line: "track", when: "Current-law baseline for a state: the measured hit rate of state ranges on the rolling-origin back-test (validation/humming.json criterion 1) and in back-tests that ran into a bust (validation/accuracy/e188_result.json)", text: TRACK_WORDS.baseline_state },
  { line: "track", when: "Current-law baseline for a county: the same for county ranges, for counties that permit few homes (the same file) and so far this year (validation/accuracy/e189_result.json)", text: TRACK_WORDS.baseline_county },
  { line: "track", when: "Added after every bill or reform line below, where the page has the back-test figures", text: TRACK_WORDS.reform_range },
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

/** "Between 4,583 and 14,160 in four of every five of the model's simulated futures." */
export function rangeFact(q: Pick<Quant, "p10" | "p90">): string {
  return `Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`;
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
  | { kind: "baseline"; level: "state" | "county" }
  | { kind: "none" }
  | { kind: "lever"; confirmed: boolean }
  | { kind: "retrocasts"; cases: string[]; conclusive: number; against: string[]; againstConclusive: boolean };
export interface TrackOptions {
  /** false leaves the case labels out (the generated documents, whose template text holds no digit). */
  names?: boolean;
  /** The measured back-test hit rates; with them the baseline states its own, and a reform the state ranges' it rests on. */
  backtests?: Backtests | null;
}
export function trackFact(t: TrackFacts, o: TrackOptions = {}): string {
  const bt = o.backtests ?? null;
  if (t.kind === "baseline") {
    if (!bt) return TRACK_WORDS.baseline;
    return t.level === "county" ? fill(TRACK_WORDS.baseline_county, bt.county) : fill(TRACK_WORDS.baseline_state, bt.state);
  }
  const s = reformTrack(t, o.names !== false);
  return bt ? `${s} ${fill(TRACK_WORDS.reform_range, bt.state)}` : s;
}
function reformTrack(t: Exclude<TrackFacts, { kind: "baseline" }>, names: boolean): string {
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

/**
 * r7fix (judging panel round 7: one ADU card gave two track records): where the result label carries the held-out
 * track-record line (the ADU "likely high" label, components/ResultLabel.tsx carriesHeldOut), the card's own lines leave
 * out their track line, which names the past reforms the ADU rule was tuned on, so a card gives one track record.
 */
export const withoutTrack = (f: KnownFactsView): KnownFactsView => ({ ...f, lines: f.lines.filter((l) => l.key !== "track") });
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
export function knownFacts(a: AnswersFile, c: Choice, e: Economy, o: TrackOptions = {}): KnownFactsView | null {
  if (c.not_available) return null;
  const r = c.conditions[e];
  if (!r) return null;
  return factLines(r.five_year, dataFact(dataFacts(a, c)), trackFact(trackFacts(a, c), o));
}

/** Data line for the current-law baseline: it rests on each county's own permit history (Census building permits). */
export const BASELINE_DATA = "Built on each county's own permit history (Census building permits).";
/** The three lines for the current-law baseline of a state or a county, with the measured back-test hit rates where the page has them. */
export function baselineFacts(q: Pick<Quant, "p10" | "p90">, backtests: Backtests | null = null, level: "state" | "county" = "state"): KnownFactsView {
  return factLines(q, BASELINE_DATA, trackFact({ kind: "baseline", level }, { backtests }));
}

/** A wording template split at its {placeholders}, for the generated documents (which anchor each figure). */
export function templateParts(t: string): (string | { key: string })[] {
  return t.split(/(\{\w+\})/).filter(Boolean).map((x) => (/^\{\w+\}$/.test(x) ? { key: x.slice(1, -1) } : x));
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
