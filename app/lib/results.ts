/**
 * Results in words (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8; Phase F): the answer sentence, what is known about
 * it (range, data, track record; lib/knownFacts.ts, D-480), the three-part story and the Five Lenses, for the area and policy in scope.
 *
 * What: sentences assembled from stored figures only (each P10, P50, P90 as read; formatCount adds the thousands
 *       separator). Where the freeze-5 funnel and lens bundles are in the build (D-392), the workspace shows their
 *       stages and lenses (lib/funnel.ts funnelView, lensView) and the story's first line reads the homes the bill
 *       allows (D-395: the legacy funnel stages are removed; D-397: the legacy lens strip is removed, the lenses read
 *       bundles/pa/lenses). A stage or part the model does not output says "not available"; an option with no evidence-based
 *       estimate says "not yet available". Neutral wording: results describe likely homes, never a vote.
 * Inputs/outputs: plain values; no I/O.
 */
import type { AnswersFile, Choice, Economy } from "./answers.ts";
import { AREA_NOTE, RANGE_CHANCE, YOURS_NOTE, baselineFacts, factLines, knownFacts, type Backtests, type KnownFactsView } from "./knownFacts.ts";
import { plainCodes } from "./plain.ts";
import { formatCount } from "./stats.ts";

export type Q = [number, number, number];
export type ResultKind = "official" | "exact" | "approximate" | "none";

/** How a figure reads where a bill reaches no home: settled ("not reached") or a reading that is a question for counsel. */
export type Reach = "not_reached" | "uncertain" | null;
/** The range in the answer sentence: always named an 80% range, with the share of outcomes expected outside it. */
/** D-480 (judging panel): what the 80% range is, without promising how often real outcomes fall in it (the track-record line says that). */
export const OUTSIDE_RANGE = `the result falls inside it ${RANGE_CHANCE}`;
const rangePhrase = (q: Q) => `with a range of ${formatCount(q[0])} to ${formatCount(q[2])} (${OUTSIDE_RANGE})`;

export function answerLine(o: { policy: string | null; based?: string | null; q: Q | null; current: Q | null; area: string; period: string; kind: ResultKind; economy: Economy; reason?: string | null; notAvailable?: string | null; reach?: Reach; uncertainWhere?: string | null }): string {
  const econ = o.economy === "typical" ? "" : ` under ${o.economy === "expansion" ? "an expansion" : "a downturn"}`;
  if (!o.policy) {
    return o.current
      ? `If nothing changes, about ${formatCount(o.current[1])} homes are likely to be permitted in ${o.area} over five years (${o.period})${econ}, ${rangePhrase(o.current)}.`
      : `If nothing changes: the runs report no five-year path for ${o.area}.`;
  }
  const who = o.kind === "official" ? o.policy : `Your policy, based on ${o.based ?? o.policy},`;
  // Paul (2026-11-30): no figure, only the reason (rail stop data missing), never 0 or a range
  if (o.notAvailable) return `${o.policy}, added homes in ${o.area}: ${o.notAvailable}.`;
  if (o.reach === "uncertain") return `${o.policy} in ${o.area}: uncertain reach. Glassbox reads the bill as not reaching ${o.uncertainWhere ?? "this place"}, so it counts no added homes here; whether the bill reaches them is a question for counsel.`;
  if (o.reach === "not_reached") return `${o.policy} does not reach ${o.area}: no added homes in any simulated future, so there is no range.`;
  if (!o.q) return `${who} added homes in ${o.area}: no figure${o.reason ? ` (${o.reason})` : " in the runs for this area"}.`;
  const about = o.kind === "approximate" ? "approximately" : "about";
  return `${who} would likely add ${about} ${formatCount(o.q[1])} homes in ${o.area} over five years (${o.period}), relative to current law${econ}, ${rangePhrase(o.q)}.`;
}

/**
 * What is known about the result in scope (D-480, replacing the single confidence label of D-174): the three lines for
 * the statewide official result (a bill or reform, or with no policy the current-law baseline with its back-test
 * coverage where the page has the figure); a note for an area below the state or for your own settings. `range` is the
 * range the page shows beside it (the bundle's own range when absent); `facts` is null when there is nothing to say.
 */
export function knownPlain(a: AnswersFile, c: Choice | null, e: Economy, o: { state: boolean; county?: boolean; kind: ResultKind; range?: Q | null; backtests?: Backtests | null }): { facts: KnownFactsView | null; note: string | null } {
  const bt = o.backtests ?? null;
  if (c && o.kind !== "official") return { facts: null, note: YOURS_NOTE };
  // a county's current-law range was back-tested as a county range; other areas below the state were not
  if (!c && o.county && o.range) return { facts: baselineFacts({ p10: o.range[0], p90: o.range[2] }, bt, "county"), note: null };
  if (!o.state) return { facts: null, note: c || o.range ? AREA_NOTE : null };
  if (!c) return { facts: o.range ? baselineFacts({ p10: o.range[0], p90: o.range[2] }, bt) : null, note: null };
  if (c.not_available) return { facts: null, note: null };
  const k = knownFacts(a, c, e, { backtests: bt });
  if (!k) return { facts: null, note: null };
  return { facts: o.range ? factLines({ p10: o.range[0], p90: o.range[2] }, k.lines[1]!.text, k.lines[2]!.text) : k, note: null };
}

/** Caveats beside the number, in plain words (the codes stay in the sources view). */
export function caveats(c: Choice | null, e: Economy, extra: string[] = []): string[] {
  if (!c) return [];
  const out = [c.headline_caution, c.sensitivity_note, c.alternative_estimate, c.reach_note, c.stand_in ? `Stand-in: ${c.stand_in}` : null, c.conditions[e]?.stress_label, ...extra];
  return [...new Set(out.filter((x): x is string => !!x).map(plainCodes))];
}

/**
 * One short plain line beside a figure, with the full caveats one click away (Phase I caveat cleanup). The short line
 * carries no figure (so it needs no number check of its own); the full caveats are the ones caveats() returns, read as
 * stored in the answer bundle (whose figures tests/python/test_mm_caution.py checks against their records), so nothing
 * a caveat says is dropped, only folded. Order of the short line: missing middle (likely runs high), then the downturn
 * stress label, then a stand-in, else the single caveat itself when it is the only one and short.
 */
export interface CaveatSet { short: string; full: string[] }
export const MIDDLE_SHORT = "Likely high: missing-middle estimates have run high in past tests.";
export const STRESS_SHORT = "Downturn: includes a stress assumption, not a fitted relationship.";
export const STAND_IN_SHORT = "Stand-in: these figures come from another scenario's run.";
export function caveatSet(c: Choice | null, e: Economy, extra: string[] = []): CaveatSet | null {
  const full = caveats(c, e, extra);
  if (!c || !full.length) return null;
  // the missing-middle caution only: since D-480 fees, parking and transit carry a headline_caution too (their label)
  const middle = c.mechanism === "missing_middle" || !!c.sensitivity_note;
  const short = middle ? MIDDLE_SHORT : c.conditions[e]?.stress_label ? STRESS_SHORT : c.stand_in ? STAND_IN_SHORT
    : full.length === 1 && full[0]!.length <= 120 && !/\d/.test(full[0]!) ? full[0]! : "Caveats apply to this figure.";
  return { short, full };
}

/**
 * Caveats the workspace adds beside its answer (each a fixed sentence with no figure, so nothing to anchor). They sit
 * beside the stored caveats through the extra list; caveats() and caveatSet() themselves are unchanged, so the generated
 * documents that call them read as before.
 */
export const APPROVAL_NOTE = "Approval procedure is not modelled: a bill that keeps public hearings and one that makes approval automatic give the same figure, which carries the procedures of the places its rate comes from.";
export const TEARDOWN_NOTE = "Not reported: each missing-middle project replaces an existing house, and the model does not report how many homes are torn down or what happens to the households living in them.";
// One lean for transit everywhere (lane f6/headline): net lean unknown, as the Model and Assumptions Overview limit 59
// and the Policy Scenario Comparison say; the badge, the lever card and the documents no longer disagree.
export const TOD_NOTE = "Net lean unknown: the transit-oriented rate rests mostly on one citywide upzoning in a strong market, the one direct US study found no effect, and the effect ramps in with no added delay for entitlement or for land prices rising before building starts, all of which point high; five studies of upzonings near transit point low.";
export const TOD_SHORT = "Net lean unknown: some evidence points high, some low.";
export const REACH_SHORT = "Reach in Philadelphia and Pittsburgh is a question for counsel.";
export function workspaceCaveats(c: Choice | null, e: Economy, o: { reachNote?: string | null; extra?: string[] } = {}): CaveatSet | null {
  if (!c) return null;
  const mm = c.mechanism === "missing_middle";
  const extra = [...(o.extra ?? []), ...(mm ? [APPROVAL_NOTE, TEARDOWN_NOTE] : []), ...(c.mechanism === "tod" ? [TOD_NOTE] : []), ...(o.reachNote ? [o.reachNote] : [])];
  // lane f6/headline: the other estimates show in their own titled block beside the answer (lib/otherEstimates.ts)
  const set = caveatSet({ ...c, alternative_estimate: null, sensitivity_note: null }, e, extra);
  if (!set) return null;
  const middle = mm || !!c.sensitivity_note;
  const short = middle ? MIDDLE_SHORT : c.conditions[e]?.stress_label ? STRESS_SHORT : c.mechanism === "tod" ? TOD_SHORT : o.reachNote ? REACH_SHORT : set.short;
  return { short, full: set.full };
}

/** Medians do not subtract: said under every table that shows a current path, a with-policy row and an added row. */
export const MEDIANS_NOTE = "Medians do not subtract: the added-homes median is the middle of the differences between the two futures, simulated in pairs, not the with-policy median minus the current-path median. Read added homes from their own row.";
/** The reform response is nearly the same everywhere: said beside rankings and maps of added homes. */
export const UNIFORM_NOTE = "Places differ here because of their lots, size and past building. The model gives the reform nearly the same response everywhere, so the order and the shades do not show which places would respond more readily.";

/** Under the "Why this number" chain for missing middle: what the "projects that pay" term means there. */
export const MIDDLE_WHY_NOTE = "For missing middle, the share of projects that pay is used only relative to Portland: the figure is Portland's observed rate, scaled by each county's share of projects that pay compared with Portland's. On their own, no small multi-home building (two to four homes) clears the return hurdle in any Pennsylvania county, so the figure does not mean that such buildings pay off there.";

/** The three-part story (Section 8.3): only figures that exist; the rest is marked. */
export function storyLines(o: { policy: string | null; lotsText: string | null; built: Q | null; area: string; kind: ResultKind; allowed?: string | null; mechanism?: string | null; notAvailable?: string | null }): string[] {
  if (!o.policy) return ["Choose a policy to see its story."];
  if (o.notAvailable) return [`${o.policy} in ${o.area}: ${o.notAvailable}.`];
  // inventory item 7: a fee or parking policy changes costs, not which lots allow homes
  const one = o.allowed ? `Homes ${o.policy} allows in ${o.area}: ${o.allowed}.`
    : o.mechanism === "fees" || o.mechanism === "parking" ? `${o.policy} changes what a home costs to build, not which lots allow homes, so it unlocks no lots of its own in ${o.area}.`
    : o.lotsText
    ? `${o.policy} applies to ${o.lotsText} in ${o.area}. How many homes the law allows on them is not a separate output of the model.`
    : `${o.policy}: the run counts added homes only, not the lots it unlocks in ${o.area} as a separate figure.`;
  const two = o.built
    ? `Factoring in adoption, costs and past reforms, about ${formatCount(o.built[1])} additional homes are likely to be permitted (${formatCount(o.built[0])} to ${formatCount(o.built[2])})${o.kind === "official" ? "" : ", under your assumptions"}.`
    : "The run reports no likely number of additional homes permitted for this area and setting.";
  const three = "Options to increase this (grants, tax abatements, the residential code, pre-approved plans) are listed without a figure: none has a response estimate from published evidence and a program cost in the model.";
  return [one, two, three];
}

/** The Five Lenses strip as stored (Rules, Site, Market, Money, Builder), with plain readings of the colours. */
export interface Lens { name: string; outcome: string; plain: string; reads?: string }
const COLOR: Record<string, string> = { red: "a barrier", yellow: "a partial barrier", green: "clear" };
/** What a lens reads, where its name says more than it tests. */
export const LENS_READS: Record<string, string> = {
  Site: "its land test reads lot size only; slope, wetland and flood are not tested for whether a lot can be built on",
  Market: "reads demand (absorption, vacancy, homes against households); it has no test of price against cost",
};
