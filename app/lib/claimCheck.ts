/**
 * The claim checker (D-537, the senator's "paste any number someone said" item): where a number someone said falls
 * against a result Glassbox has already published, in plain words, and what would have to be true for it to hold.
 *
 * What: parseClaim() reads a typed or pasted sentence for one number of homes, a bill or kind of reform, a state and
 *       "a year"; checkClaim() compares that number with one published result from the state's answer bundle
 *       (bundles/<st>/answers.json: the five-year range under each economy and the settings panel) and says below,
 *       inside or above the range. The "what would have to be true" lines only quote the bundle: the other economies'
 *       ranges, the settings that move the result most with the medians the run wrote at each end of their ranges, and
 *       the other published results whose range holds the number.
 * Rule: it never invents a figure and never makes a new one. Every home count it shows is a stored figure rounded by the
 *       display rule (lib/stats.ts formatCount); the only arithmetic is on the claim itself (a yearly figure times the
 *       number of years, said as such) and ratios between stored figures said in words ("about 6 times"). With no
 *       matching published result it says so and shows nothing else.
 * Inputs/outputs: plain values; no I/O. Tests: tests/app/claim-check.test.ts.
 */
import type { AnswersFile, Choice, Economy, Quant } from "./answers.ts";
import { ECONOMIES, periodLabel } from "./answers.ts";
import { formatCount, formatWhole, roundHomes } from "./stats.ts";
import { RANGE_CHANCE } from "./knownFacts.ts";
import { resultLabel, SCENARIO_NOTE, isDemoted, type LockedAdu, type ResultLabel } from "./resultLabels.ts";

// ---------------------------------------------------------------- reading the claim

export interface StateRef { abbr: string; name: string }

/** Every state and DC, to say plainly when a claim names a state with no published result here. */
export const ALL_STATES: StateRef[] = [
  ["AL", "Alabama"], ["AK", "Alaska"], ["AZ", "Arizona"], ["AR", "Arkansas"], ["CA", "California"], ["CO", "Colorado"],
  ["CT", "Connecticut"], ["DE", "Delaware"], ["DC", "District of Columbia"], ["FL", "Florida"], ["GA", "Georgia"],
  ["HI", "Hawaii"], ["ID", "Idaho"], ["IL", "Illinois"], ["IN", "Indiana"], ["IA", "Iowa"], ["KS", "Kansas"],
  ["KY", "Kentucky"], ["LA", "Louisiana"], ["ME", "Maine"], ["MD", "Maryland"], ["MA", "Massachusetts"], ["MI", "Michigan"],
  ["MN", "Minnesota"], ["MS", "Mississippi"], ["MO", "Missouri"], ["MT", "Montana"], ["NE", "Nebraska"], ["NV", "Nevada"],
  ["NH", "New Hampshire"], ["NJ", "New Jersey"], ["NM", "New Mexico"], ["NY", "New York"], ["NC", "North Carolina"],
  ["ND", "North Dakota"], ["OH", "Ohio"], ["OK", "Oklahoma"], ["OR", "Oregon"], ["PA", "Pennsylvania"], ["RI", "Rhode Island"],
  ["SC", "South Carolina"], ["SD", "South Dakota"], ["TN", "Tennessee"], ["TX", "Texas"], ["UT", "Utah"], ["VT", "Vermont"],
  ["VA", "Virginia"], ["WA", "Washington"], ["WV", "West Virginia"], ["WI", "Wisconsin"], ["WY", "Wyoming"],
].map(([abbr, name]) => ({ abbr: abbr!, name: name! }));

/** Kinds of reform, by the words people use for them; the value is the answer bundle's mechanism. */
const KIND_WORDS: [RegExp, string][] = [
  [/\b(adus?|accessory dwelling|accessory apartments?|granny flats?|in-law|backyard (?:homes?|cottages?|units?)|casitas?)\b/i, "adu"],
  [/\b(missing[- ]middle|duplex(?:es)?|triplex(?:es)?|fourplex(?:es)?|quadplex(?:es)?|two to four|2 to 4|middle housing)\b/i, "missing_middle"],
  [/\b(transit|tod|stations?|rail stops?|bus stops?)\b/i, "tod"],
  [/\b(parking)\b/i, "parking"],
  [/\b(impact fees?|fees?)\b/i, "fees"],
];
const BASELINE_WORDS = /\b(current law|no reform|without (?:any )?(?:bill|reform|change)|if nothing changes|baseline|in total|all new homes)\b/i;
const PER_YEAR = /\b(a|per|each|every) year\b|\bannual(?:ly)?\b|\byearly\b|\/\s*yr\b|\ba yr\b/i;
const BILL = /\b(H\.?\s?B\.?|S\.?\s?B\.?|House Bill|Senate Bill)\s*(\d{1,5})\b/gi;

export interface ParsedClaim {
  /** The number of homes said, or null when the text holds none. */
  number: number | null;
  /** The number's own words as typed ("50,000", "1.2 million"). */
  numberText: string | null;
  perYear: boolean;
  /** A bill id in the answer bundles' form ("hb2186"), when the text names one. */
  bill: string | null;
  billText: string | null;
  /** A kind of reform (an answer bundle mechanism), when the text names one and no bill. */
  mechanism: string | null;
  /** The text is about all homes under current law, not homes added by a reform. */
  baseline: boolean;
  /** A state the text names (any state; the page says when it has no result for it). */
  state: StateRef | null;
}

const SCALE: Record<string, number> = { k: 1e3, thousand: 1e3, m: 1e6, mil: 1e6, million: 1e6 };

/** One number of homes and what it is about, read from a typed or pasted sentence. Numbers written in words are not read. */
export function parseClaim(text: string): ParsedClaim {
  const t = text.replace(/[–—]/g, " ").replace(/\s+/g, " ").trim();
  let bill: string | null = null, billText: string | null = null;
  for (const m of t.matchAll(BILL)) {
    if (bill) break;
    const house = /^h/i.test(m[1]!.replace(/[^a-z]/gi, ""));
    bill = `${house ? "hb" : "sb"}${Number(m[2])}`;
    billText = `${house ? "HB" : "SB"} ${Number(m[2])}`;
  }
  // numbers outside bill names; a bare 19xx or 20xx is a year unless homes follow it
  const rest = t.replace(BILL, " ");
  const NUM = /(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(k\b|thousand\b|million\b|mil\b|m\b)?/gi;
  const found: { v: number; text: string; homes: boolean }[] = [];
  for (const m of rest.matchAll(NUM)) {
    const raw = m[1]!;
    const unit = (m[2] ?? "").toLowerCase();
    const after = rest.slice((m.index ?? 0) + m[0].length, (m.index ?? 0) + m[0].length + 24);
    const homes = /^\s*(?:more |new |additional |extra )?(homes?|houses?|units?|dwellings?|apartments?|adus?|permits?)\b/i.test(after);
    if (!unit && !raw.includes(",") && /^(19|20)\d\d$/.test(raw) && !homes) continue;
    const before = rest.slice(Math.max(0, (m.index ?? 0) - 1), m.index ?? 0);
    if (/^[%$]/.test(after.trimStart()) || before === "$") continue;
    const v = Number(raw.replace(/,/g, "")) * (SCALE[unit] ?? 1);
    if (Number.isFinite(v)) found.push({ v, text: m[0].trim(), homes });
  }
  const pick = found.find((f) => f.homes) ?? found[0] ?? null;
  const state = ALL_STATES.find((s) => new RegExp(`\\b${s.name}\\b`, "i").test(t))
    ?? ALL_STATES.find((s) => s.abbr !== "IN" && s.abbr !== "OK" && s.abbr !== "ME" && new RegExp(`\\b${s.abbr}\\b`).test(t.replace(BILL, " ")))
    ?? null;
  const mechanism = bill ? null : (KIND_WORDS.find(([re]) => re.test(t))?.[1] ?? null);
  return {
    number: pick ? pick.v : null, numberText: pick ? pick.text : null, perYear: PER_YEAR.test(t),
    bill, billText, mechanism, baseline: !bill && !mechanism && BASELINE_WORDS.test(t), state,
  };
}

// ---------------------------------------------------------------- the published results a claim can be checked against

/** "baseline" is the current-law path; any other id is a choice of the answer bundle. */
export interface Target { id: string; label: string; choice: Choice | null }

/** The published results of a state's answer bundle that carry a figure, current law first. */
export function targets(a: AnswersFile): Target[] {
  return [
    { id: "baseline", label: "All new homes under current law (no reform)", choice: null },
    ...a.choices.filter((c) => !c.not_available && c.conditions.typical?.five_year).map((c) => ({ id: c.id, label: c.label, choice: c })),
  ];
}

/** The results a parsed claim names in this bundle: its bill, else every result of its kind, else current law. Empty when
 *  the claim names a bill or kind the state has no published result for. */
export function matchTargets(a: AnswersFile, p: ParsedClaim): Target[] {
  const all = targets(a);
  if (p.bill) return all.filter((x) => x.id === p.bill);
  if (p.mechanism) return all.filter((x) => x.choice?.mechanism === p.mechanism);
  if (p.baseline) return all.filter((x) => x.id === "baseline");
  return [];
}

const quantOf = (a: AnswersFile, t: Target, e: Economy): Quant | null =>
  t.choice ? (t.choice.conditions[e]?.five_year ?? null) : e === "typical" ? a.context.baseline_five_year : (a.choices.find((c) => c.conditions[e]?.baseline_five_year)?.conditions[e]?.baseline_five_year ?? null);

// ---------------------------------------------------------------- the comparison

export type Where = "below" | "low_edge" | "inside" | "high_edge" | "above";

export interface ClaimResult {
  /** The number compared: the claim, or the claim times the years when it was said per year. */
  compared: number;
  where: Where;
  /** One sentence: where the number falls. */
  verdict: string;
  /** The published figure in the cards' words: middle estimate and range. */
  published: string;
  /** The result's plain label before any number (Paul's rulings of 2026-12-10), when it has one. */
  label: ResultLabel | null;
  scenario: string | null;
  /** The died line for a bill that died (from the bill-status data), when there is one. */
  died: string | null;
  /** What would have to be true for the number to hold, each line quoting the bundle. */
  holds: string[];
  /** Plain notes on what is being compared (period, area, measure, a yearly claim). */
  notes: string[];
}

/** "about 6 times" or "about 40% more" or "about 30% less": a stored ratio in words, never a home count. */
export function ratioWords(x: number, y: number): string {
  if (y <= 0) return "";
  const r = x / y;
  if (r >= 1.95) return `about ${Math.round(r)} times`;
  if (r <= 0.5) return r <= 0 ? "none of" : `about one ${["", "", "half", "third", "quarter", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"][Math.min(10, Math.round(1 / r))] ?? "tenth"} of`;
  const pct = Math.round(Math.abs(r - 1) * 10) * 10;
  return pct === 0 ? "about the same as" : `about ${pct}% ${r > 1 ? "more than" : "less than"}`;
}

function whereIn(n: number, q: Quant): Where {
  const lo = roundHomes(q.p10), hi = roundHomes(q.p90);
  if (roundHomes(n) === lo && n < q.p10) return "low_edge";
  if (roundHomes(n) === hi && n > q.p90) return "high_edge";
  if (n < q.p10) return "below";
  if (n > q.p90) return "above";
  return "inside";
}

const rangeWords = (q: Quant) => `between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}`;
const lowerFirst = (s: string) => (s ? s[0]!.toLowerCase() + s.slice(1) : s);

export interface CheckInput {
  answers: AnswersFile;
  target: Target;
  claim: number;
  perYear?: boolean;
  /** The held-back ADU test record (lib/resultLabels.ts lockedAdu), for the ADU label's figures. */
  adu?: LockedAdu | null;
  /** The died line for the target's bill (components/hero/rulings.ts diedLine), when it died. */
  died?: string | null;
}

export function checkClaim(i: CheckInput): ClaimResult | null {
  const { answers: a, target: t } = i;
  const q = quantOf(a, t, "typical");
  if (!q || !Number.isFinite(i.claim)) return null;
  const years = a.forecast_years.length || 5;
  const compared = i.perYear ? i.claim * years : i.claim;
  const period = periodLabel(a.forecast_years);
  const what = t.choice ? `homes added by ${t.choice.label} in ${a.state}, ${period}, relative to current law` : `homes permitted in ${a.state} under current law, ${period}`;
  const where = whereIn(compared, q);
  const name = t.choice ? t.label : lowerFirst(t.label);
  // the claim is the user's own number: shown as typed (whole), never rounded into something they did not say
  const shown = formatWhole(compared);
  const verdict = {
    below: `${shown} is below Glassbox's range for ${name}.`,
    low_edge: `${shown} is at the low end of Glassbox's range for ${name}.`,
    inside: `${shown} is inside Glassbox's range for ${name}, ${compared < q.p50 ? "below" : compared > q.p50 ? "above" : "at"} its middle estimate.`,
    high_edge: `${shown} is at the high end of Glassbox's range for ${name}.`,
    above: `${shown} is above Glassbox's range for ${name}.`,
  }[where];
  const published = `Glassbox's published figure: about ${formatCount(q.p50)} ${what}; ${rangeWords(q)}, typical economy.`;
  const lab = t.choice ? resultLabel(t.choice, i.adu ?? null) : null;

  const notes: string[] = [];
  if (i.perYear) notes.push(`You entered a yearly figure. Glassbox's results are totals over the ${years} years ${period}, so it is compared as ${formatWhole(i.claim)} a year for ${years} years, ${shown} in all.`);
  notes.push(t.choice
    ? `Glassbox's figure counts homes permitted statewide over ${period} because of the change, beyond those current law would bring anyway. A number for a longer period, for one city, or counting all homes built, is a different quantity.`
    : `Glassbox's figure counts all homes likely to be permitted statewide over ${period} with no reform. A number for added homes, for a longer period or for one city is a different quantity.`);
  if (t.choice?.stand_in) notes.push(`${t.choice.label}: ${t.choice.stand_in}.`);

  const holds: string[] = [];
  if (where === "inside" || where === "low_edge" || where === "high_edge") {
    holds.push(`Nothing beyond the model's own settings: ${shown} sits ${where === "inside" ? "inside" : "at the edge of"} the range its simulated futures give.`);
  } else {
    holds.push(`For ${shown} to hold, the result would have to be ${ratioWords(compared, q.p50)} the middle estimate (${formatCount(q.p50)}), beyond the ${where === "above" ? "high" : "low"} end of the range.`);
    // other economies the run publishes
    for (const e of ECONOMIES) {
      if (e === "typical") continue;
      const qe = quantOf(a, t, e);
      const same = t.choice?.conditions[e]?.same_as_typical;
      if (!qe) continue;
      if (same) { holds.push(`In ${e === "expansion" ? "an expansion" : "a downturn"} economy the run gives this result the same range as in a typical one, so that economy would not change it.`); continue; }
      const w = whereIn(compared, qe);
      holds.push(`In ${e === "expansion" ? "an expansion" : "a downturn"} economy, which the run also publishes, the range is ${formatCount(qe.p10)} to ${formatCount(qe.p90)}: ${shown} ${w === "inside" || w === "low_edge" || w === "high_edge" ? "falls inside it" : w === "above" ? "is still above it" : "is still below it"}.`);
    }
    // the settings that move it most, with the medians the run wrote at each end of their ranges
    const c = t.choice;
    if (c && c.assumptions.length) {
      const base = c.sensitivity_measure && !c.sensitivity_measure.same_as_headline ? c.sensitivity_measure.p50 : q.p50;
      const of = c.sensitivity_measure && !c.sensitivity_measure.same_as_headline ? ` (these medians are for ${lowerFirst(c.sensitivity_measure.label)}, part of the headline, whose median as configured is ${formatCount(base)})` : "";
      const top = [...c.assumptions].sort((x, y) => y.swing - x.swing).slice(0, 3);
      for (const s of top) {
        const best = where === "above" ? Math.max(s.result_at_low, s.result_at_high) : Math.min(s.result_at_low, s.result_at_high);
        const end = best === s.result_at_high ? "high" : "low";
        holds.push(`${s.label} (${s.evidence}): at the ${end} end of its range the median is ${formatCount(best)}${of}, ${ratioWords(best, base)} the median as configured.`);
      }
      const reach = Math.max(...top.map((s) => (where === "above" ? Math.max(s.result_at_low, s.result_at_high) : Math.min(s.result_at_low, s.result_at_high)) / base));
      const need = compared / q.p50;
      holds.push(where === "above"
        ? (reach >= need ? `One of these settings at the end of its range moves the median about as far as ${shown} needs, so the claim rests on that setting being at its extreme.` : `No one of these settings, even at the end of its range, moves the median as far as ${shown} needs; several would have to sit at their extremes together, or the claim measures something else.`)
        : (reach <= need ? `One of these settings at the end of its range moves the median about as far down as ${shown} needs, so the claim rests on that setting being at its extreme.` : `No one of these settings, even at the end of its range, moves the median as far down as ${shown} needs; several would have to sit at their extremes together, or the claim measures something else.`));
    }
    // other published results whose range holds the number
    const others = targets(a).filter((x) => x.id !== t.id).filter((x) => { const qx = quantOf(a, x, "typical"); return qx && compared >= qx.p10 && compared <= qx.p90; });
    holds.push(others.length
      ? `Other published results for ${a.state} whose range holds ${shown}: ${others.map((x) => x.label).join("; ")}. The number may describe one of these instead.`
      : `No other published result for ${a.state} has a range that holds ${shown}.`);
  }
  return {
    compared, where, verdict, published, label: lab, scenario: t.choice && isDemoted(t.choice) ? SCENARIO_NOTE : null,
    died: i.died ?? null, holds, notes,
  };
}

/** What the page says when there is nothing to compare with: never a figure. */
export function noMatchText(p: ParsedClaim, state: StateRef | null, covered: StateRef[]): string {
  if (p.number === null) return "No number of homes found. Type the number as digits, for example 50,000 or 50k.";
  if (state && !covered.some((s) => s.abbr === state.abbr))
    return `Glassbox has no published result for ${state.name} on this page, so there is nothing to compare ${formatWhole(p.number)} with. States with published results: ${covered.map((s) => s.name).join(", ")}.`;
  if (p.bill) return `Glassbox has no published result for ${p.billText}${state ? ` in ${state.name}` : ""}, so there is nothing to compare ${formatWhole(p.number)} with. Pick a published result below.`;
  if (p.mechanism) return `Glassbox has no published result of that kind${state ? ` for ${state.name}` : ""}, so there is nothing to compare ${formatWhole(p.number)} with. Pick a published result below.`;
  return `Which result is ${formatWhole(p.number)} about? Name a bill (for example HB 2186) or a kind of reform (ADUs, missing middle, transit, parking, fees), or pick a published result below.`;
}
