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
// Require the first period in p.a. so the Pennsylvania abbreviation stays a place.
const PER_YEAR = /\b(?:a|per|each|every) (?:year|yr)\b|\b(?:annual(?:ly)?|yearly|per annum|p\.\s*a)\b|\/\s*(?:yr|year)\b/i;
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
  const rest = t.replace(BILL, " ").replace(DISTRICT, " ").replace(/\b\d+[ -]years?\b/gi, " ");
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
  const state = [...ALL_STATES].sort((x, y) => y.name.length - x.name.length).find((s) => new RegExp(`\\b${s.name}\\b`, "i").test(t))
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

/** A claim about a different outcome, place or period cannot be checked against a statewide five-year total.
 * This is a conservative text screen. It never supplies an estimate or guesses a local share. */
export interface ClaimIssue {
  reason: "place" | "time" | "annual" | "measure" | "ambiguous";
  message: string;
  district?: { chamber: "house" | "senate"; id: string };
}

const DISTRICT = /\b(house|senate)(?:\s+legislative)?\s+district\s*(?:no\.?\s*|#\s*)?(\d{1,3})\b/i;
const LOCAL = /\b(?:districts?|city|cities|boroughs?|municipalit(?:y|ies)|towns?|townships?|count(?:y|ies)|neighbou?rhoods?|precincts?|zip codes?|metro area|locally|Pittsburgh|Philadelphia|Doylestown)\b|\b(?:HD|SD)[ #\-]?\d+\b/i;
// Match the type of home being counted, without rejecting a reform such as single-family zoning.
const SUBTYPE = /\b(?:(?:(?:single|multi)[ ‐‑-]?family|detached|attached|junior|interior|garage|basement) (?:accessory )?(?:homes?|houses?|housing|units?|dwellings?|apartments?|adus?)|jadus?|conversions?)\b/i;
const BOUND = /(?:\b(?:more than|less than|fewer than|at least|at most|up to|as many as|as few as|a (?:minimum|maximum) of) |[<>≤≥]=?\s*)\d|\b(?:over|under) (?!\d+[ -]years?\b|\d{4}\s*(?:to|through|[-\u2013\u2014])\s*\d{4}\b)\d/i;

// Match the unit attached to the count. A proposal can mention lots while still giving a permit estimate.
const SITE_COUNT = /\b\d[\d,]*(?:\.\d+)?\s*(?:k|m|thousand|million)?(?:\s+(?:new|vacant|existing|eligible|additional|residential|single-family|zoned)){0,3}[\s-]*(?:lots?|parcels?|propert(?:y|ies)|acres?|building permits?|square[ -](?:feet|foot|meters?)|sq\.?\s*(?:ft|m)|ft²)(?!\w)/i;
const NEGATED_COUNT = /\b(?:not|never|cannot|(?:wo|would|could|does|do|did|ca|should)n['’]t)\s+(?:(?:actually|likely|necessarily)\s+)?(?:add|create|allow|permit|generate|yield|produce|deliver|result in)\b|\b(?:prevent|block|destroy|demolish)(?:s|ed|es|ing)?\s+(?:(?:the )?(?:construction|creation|development) of )?(?:about |roughly )?\d/i;

/** Must run even when a user picks a result manually. Confirmation applies only to a repeated annual rate. */
export function claimIssue(text: string, p: ParsedClaim, a: AnswersFile, pick = "auto", repeat = false): ClaimIssue | null {
  const t = text.trim().replace(/\s+/g, " ");
  const years = a.forecast_years;
  const period = periodLabel(years);
  const single = { reason: "ambiguous", message: "Check one count, one policy and one state at a time. Enter a single estimate rather than a range." } as const;
  const billNames = [...t.matchAll(BILL)];
  if (billNames.length > 1) return single;
  // Remove each state once before testing for smaller areas. The order matters for West Virginia and DC.
  let rest = t.replace(BILL, " ");
  const states = new Set<string>();
  for (const s of [...ALL_STATES].sort((x, y) => y.name.length - x.name.length)) {
    const word = new RegExp(`\\b${s.name}\\b`, "gi");
    if (word.test(rest)) { states.add(s.abbr); rest = rest.replace(word, "STATE"); }
  }
  for (const m of rest.matchAll(/\b[A-Z]{2}\b/g)) {
    if (!["IN", "OK", "ME"].includes(m[0]) && ALL_STATES.some((s) => s.abbr === m[0])) states.add(m[0]);
  }
  if (states.size > 1 || (p.state && p.state.abbr !== a.state_abbr)) return single;
  rest = rest.replace(new RegExp(`\\b${a.state_abbr}\\b`, "g"), "STATE");
  const district = DISTRICT.exec(rest);
  const localName = /\b(?:in|across|throughout|within|near|outside|around|homes? (?:to|for))\s+(?!(?:the\s+)?(?:STATE|state|statewide|state of|total|all|five|one|a|an|each|every|year|typical|this|that|new|additional|more|extra|housing|homes?|units?|permits?|[\d,]+|first|last|next|single|two|three|four|six|seven|eight|nine|ten|downturn|expansion|recession)\b)[a-z]/i;
  // Treat unrecognised place names conservatively, including "in [town]" without a city suffix.
  if (LOCAL.test(rest) || localName.test(rest)) {
    return { reason: "place", message: "This sounds like a local claim. Only statewide results are checked here. Use the district or town view to verify the place and the permit count.",
      ...(district && a.state_abbr === "PA" ? { district: { chamber: district[1]!.toLowerCase() === "house" ? "house" : "senate", id: district[2]!.padStart(3, "0") } } : {}) };
  }
  if (BOUND.test(rest) || /\d(?:\s*(?:k|m|thousand|million))?\s*(?:\+|or (?:more|less|fewer)\b)/i.test(rest))
    return { reason: "ambiguous", message: "This claim gives a limit. Enter a single estimate to compare with the published range." };
  if (SITE_COUNT.test(rest))
    return { reason: "measure", message: "This count describes land, floor space or permit documents. Enter the additional homes permitted instead." };
  if (NEGATED_COUNT.test(rest))
    return { reason: "measure", message: "This wording disputes an increase or describes homes prevented. Enter a positive estimate of additional homes permitted to check the published range." };
  if (SUBTYPE.test(rest))
    return { reason: "measure", message: "This claim names a specific housing type. The checker compares the full count of homes permitted for the selected result." };
  if (/\b(?:fall(?:s|ing)?|fell|drop(?:s|ped|ping)?|decreas\w*|declin\w*|reduces?|reduced|reduction in|los[est]+|lost|loss|fewer|less|minus|negative|down by|remove[sd]?)\b|(?:^|[\s(])[-\u2212]\s*\d/i.test(rest))
    return { reason: "measure", message: "This may describe a decrease. A negative change cannot be checked as a positive count. Verify the direction in the published result." };
  if (/\b(?:affordable|subsidized|low[- ]income|market[- ]rate|rentals?|vacancies|owners?|jobs?|people|residents?|households?|beds?|permits? (?:issued|filed)|permit (?:applications?|documents?)|starts?|complet(?:e[sd]?|ions?)|built|occupied|zoned|capacity|already|produced|built out|percent|dollars?)\b|[$%]/i.test(rest))
    return { reason: "measure", message: "This measure may differ from permitted homes. The checker cannot verify subsets, affordability, completions or observed outcomes. Enter the number of homes permitted." };
  const choice = pick === "auto" ? !!(p.bill || p.mechanism) : pick !== "baseline";
  if ((p.bill && pick !== "auto" && p.bill !== pick) || (p.baseline && choice) ||
      (pick !== "auto" && p.mechanism && !matchTargets(a, p).some((x) => x.id === pick)))
    return { reason: "ambiguous", message: "The result you picked differs from the one in the claim. Choose the matching result or revise the text." };
  if ((choice && /\b(?:in total|total (?:homes|units|permits)|(?:homes|units|permits) total|all (?:new )?homes|including (?:the )?baseline|under current law)\b/i.test(rest)) ||
      (!choice && pick === "baseline" && /\b(?:add(?:s|ed|itional)?|extra|more)\b/i.test(rest)))
    return { reason: "measure", message: "Check the total under current law or the additional homes due to the proposed change. These are different measures." };
  if (/\b(?:downturn|expansion|recession|boom)\b/i.test(rest))
    return { reason: "measure", message: "The claim specifies different economic conditions. Open Compare and select those conditions to check this figure." };
  const dates = [...rest.matchAll(/\b(?:19|20)\d{2}\b(?!\s*(?:(?:new|additional|more) )?(?:homes?|houses?|units?|apartments?|permits?|adus?)\b)/gi)].map((v) => Number(v[0]));
  const validDates = !dates.length || (dates.length === 1 && dates[0] === years.at(-1) && /\b(?:by|through)\s+(?:the end of )?\d{4}\b/i.test(rest))
    || (dates.length === 2 && dates[0] === years[0] && dates[1] === years.at(-1));
  const spans = [...rest.matchAll(/\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty)[ -]years?\b/gi)];
  if (!validDates || spans.some((s) => (s[1]!.toLowerCase() === "five" ? 5 : Number(s[1])) !== years.length)
    || /\b(?:in|over|within|during|for) (?:a|the first) year\b|\b(?:(?:next|this|last|first|single) year|months?|monthly|decades?|weeks?|quarterly|daily|weekly)\b/i.test(rest))
    return { reason: "time", message: `The published result covers ${period}. A claim for another period or a single year needs a matching result. No comparison was made.` };
  const counts = rest.replace(/\b(?:19|20)\d{2}\b(?!\s*(?:homes?|units?|houses?|apartments?|adus?|permits?)\b)/gi, " ")
    .replace(/\b\d+[ -]years?\b/gi, " ").match(/\d[\d,]*(?:\.\d+)?/g) ?? [];
  if (counts.length > 1 || (p.number !== null && (!Number.isSafeInteger(p.number) || p.number < 0))) return single;
  if (p.number !== null && p.perYear && !repeat)
    return { reason: "annual", message: `This is an annual rate. The published result covers ${period}. Compare only if you meant the same amount every year for all ${years.length} years.` };
  return null;
}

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
  if (r <= 0) return "none of";
  if (r < 0.095) return r < .001 ? "less than 0.1% of" : `about ${Math.round(1000 * r) / 10}% of`;
  if (r <= 0.5) return `about one ${["", "", "half", "third", "quarter", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"][Math.min(10, Math.round(1 / r))] ?? "tenth"} of`;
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
  if (!q || !Number.isFinite(i.claim) || i.claim < 0) return null;
  const years = a.forecast_years.length || 5;
  const compared = i.perYear ? i.claim * years : i.claim;
  if (!Number.isSafeInteger(compared)) return null;
  const period = periodLabel(a.forecast_years);
  const what = t.choice ? `additional homes permitted under ${t.choice.label} in ${a.state}, ${period}, relative to current law` : `homes permitted in ${a.state} under current law, ${period}`;
  const where = whereIn(compared, q);
  const name = t.choice ? t.label : lowerFirst(t.label);
  // the claim is the user's own number: shown as typed (whole), never rounded into something they did not say
  const shown = formatWhole(compared);
  const atMiddle = compared === roundHomes(q.p50) || compared === q.p50;
  const verdict = {
    below: `${shown} is below Glassbox's range for ${name}.`,
    low_edge: `${shown} is at the low end of Glassbox's range for ${name}.`,
    inside: `${shown} is inside Glassbox's range for ${name}, ${atMiddle ? "at" : compared < q.p50 ? "below" : "above"} its displayed middle estimate.`,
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
    holds.push(q.p50 > 0
      ? `For ${shown} to hold, the result would have to be ${ratioWords(compared, q.p50)} the middle estimate (${formatCount(q.p50)}), beyond the ${where === "above" ? "high" : "low"} end of the range.`
      : `The published middle estimate is ${formatCount(q.p50)}. A ratio to this value would be misleading.`);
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
    if (c?.sensitivity_measure && !c.sensitivity_measure.same_as_headline) {
      holds.push(`The sensitivity checks cover only ${lowerFirst(c.sensitivity_measure.label)}. They cannot establish what would move the total for this claim.`);
    } else if (c && c.assumptions.length && q.p50 > 0) {
      const base = q.p50;
      const top = [...c.assumptions].sort((x, y) => y.swing - x.swing).slice(0, 3);
      for (const s of top) {
        const best = where === "above" ? Math.max(s.result_at_low, s.result_at_high) : Math.min(s.result_at_low, s.result_at_high);
        const end = best === s.result_at_high ? "high" : "low";
        holds.push(`${s.label} (${s.evidence}): at the ${end} end of its range the median is ${formatCount(best)}, ${ratioWords(best, base)} the median as configured.`);
      }
      const reach = (where === "above" ? Math.max : Math.min)(...top.map((s) => (where === "above" ? Math.max(s.result_at_low, s.result_at_high) : Math.min(s.result_at_low, s.result_at_high)) / base));
      const need = compared / q.p50;
      holds.push(where === "above"
        ? (reach >= need ? `One of these settings at the end of its range moves the median about as far as ${shown} needs, so the claim rests on that setting being at its extreme.` : `No one of these settings, even at the end of its range, moves the median as far as ${shown} needs; several would have to sit at their extremes together, or the claim measures something else.`)
        : (reach <= need ? `One of these settings at the end of its range moves the median about as far down as ${shown} needs, so the claim rests on that setting being at its extreme.` : `No one of these settings, even at the end of its range, moves the median as far down as ${shown} needs; several would have to sit at their extremes together, or the claim measures something else.`));
    }
    // other published results whose range holds the number
    const others = targets(a).filter((x) => x.id !== t.id).filter((x) => { const qx = quantOf(a, x, "typical"); return qx && compared >= qx.p10 && compared <= qx.p90; });
    holds.push(others.length
      ? `Other published results for ${a.state} whose range holds ${shown}: ${others.map((x) => x.label).join("; ")}. The number may describe one of these instead.`
      : `No other statewide result checked here for ${a.state} has a range that holds ${shown}.`);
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
