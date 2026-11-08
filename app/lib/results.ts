/**
 * Results in words (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8; Phase F): the answer sentence, confidence in plain
 * words, the funnel stages the model outputs, the three-part story and the Five Lenses, for the area and policy in scope.
 *
 * What: sentences assembled from stored figures only (each P10, P50, P90 as read; formatCount adds the thousands
 *       separator). A stage or part the model does not output says "not available"; an option with no evidence-based
 *       estimate says "not yet available". Neutral wording: results describe likely homes, never a vote.
 * Inputs/outputs: plain values; no I/O.
 */
import type { AnswersFile, Choice, Economy } from "./answers.ts";
import { confidenceLabel } from "./answers.ts";
import { plainCodes } from "./plain.ts";
import { formatCount } from "./stats.ts";

export type Q = [number, number, number];
export type ResultKind = "official" | "exact" | "approximate" | "none";

export function answerLine(o: { policy: string | null; based?: string | null; q: Q | null; current: Q | null; area: string; period: string; kind: ResultKind; economy: Economy; reason?: string | null }): string {
  const econ = o.economy === "typical" ? "" : ` under ${o.economy === "expansion" ? "an expansion" : "a downturn"}`;
  if (!o.policy) {
    return o.current
      ? `If nothing changes, about ${formatCount(o.current[1])} homes are likely to be permitted in ${o.area} over five years (${o.period}), between ${formatCount(o.current[0])} and ${formatCount(o.current[2])}${econ}.`
      : `If nothing changes: the five-year path for ${o.area} is not available.`;
  }
  const who = o.kind === "official" ? o.policy : `Your policy, based on ${o.based ?? o.policy},`;
  if (!o.q) return `${who} added homes in ${o.area}: not available${o.reason ? ` (${o.reason})` : ""}.`;
  const about = o.kind === "approximate" ? "approximately" : "about";
  return `${who} would likely add ${about} ${formatCount(o.q[1])} homes in ${o.area} over five years (${o.period}), between ${formatCount(o.q[0])} and ${formatCount(o.q[2])}, relative to current law${econ}.`;
}

/** Confidence in plain words: graded for the statewide official result only (the display rules, D-174). */
export function confidencePlain(a: AnswersFile, c: Choice | null, e: Economy, o: { state: boolean; kind: ResultKind }): string {
  if (!c) return "";
  if (o.kind !== "official") return "Confidence: not graded. Your settings are an untested combination.";
  if (!o.state) return "Confidence is graded for the statewide result; this area's figure is a share of it.";
  const k = confidenceLabel(a, c, e);
  if (!k) return "Confidence: not available for this economy.";
  const weakest = k.inputs.filter((x) => x.grade === k.level).map((x) => PLAIN_INPUT[x.input]);
  return `Confidence: ${k.level}. It is the lowest of three checks (how wide the range is, how good the data are, and how past reforms came out); ${weakest.join(" and ")} ${weakest.length > 1 ? "set" : "sets"} it.`;
}
const PLAIN_INPUT = { range: "the range width", data: "the data", validation: "the checks against past reforms" } as const;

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
  const middle = c.mechanism === "missing_middle" || !!c.headline_caution || !!c.sensitivity_note;
  const short = middle ? MIDDLE_SHORT : c.conditions[e]?.stress_label ? STRESS_SHORT : c.stand_in ? STAND_IN_SHORT
    : full.length === 1 && full[0]!.length <= 120 && !/\d/.test(full[0]!) ? full[0]! : "Caveats apply to this figure.";
  return { short, full };
}

export interface Stage { id: "unlocked" | "fits" | "pencils" | "built"; label: string; plain: string; value: string | null; q: Q | null; src: string; why: string | null }
/**
 * The funnel (Section 8.2) wired to what the published model outputs: the eligible lots the policy reaches (the first
 * stage; homes allowed on them are not a separate output) and likely built (the five-year added homes). Fits and pencils
 * are not separate outputs of the published model, so they say "not available"; the next-version eligible-lot study
 * (not validated) is shown below them in the funnel card.
 */
export function funnelStages(o: { lots: { q: Q | null; text: string | null; src: string }; built: { q: Q | null; src: string }; policy: string | null; district: boolean }): Stage[] {
  const na = "not available";
  return [
    { id: "unlocked", label: "Unlocked", plain: "Lots where the policy allows new homes", value: o.lots.text, q: o.lots.q, src: o.lots.src,
      why: o.lots.q || o.lots.text ? "Eligible single-family lots. Homes allowed on them are not a separate output of the model." : o.district ? `${na} for districts (lots are counted by county)` : na },
    { id: "fits", label: "Fits", plain: "Lots where the homes physically fit", value: null, q: null, src: "", why: `${na}: the published model does not report this stage on its own. The eligible-lot study below has a next-version estimate, not validated.` },
    { id: "pencils", label: "Pencils", plain: "Where the homes make financial sense", value: null, q: null, src: "", why: `${na}: the published model weighs costs and returns inside its single calculation and does not report this stage on its own.` },
    { id: "built", label: "Likely built", plain: "Homes likely to be permitted over five years", value: null, q: o.built.q, src: o.built.src, why: o.policy ? (o.built.q ? null : na) : "choose a policy" },
  ];
}

/** The three-part story (Section 8.3): only figures that exist; the rest is marked. */
export function storyLines(o: { policy: string | null; lotsText: string | null; built: Q | null; area: string; kind: ResultKind }): string[] {
  if (!o.policy) return ["Choose a policy to see its story."];
  const one = o.lotsText
    ? `${o.policy} applies to ${o.lotsText} in ${o.area}. How many homes the law allows on them is not a separate output of the model.`
    : `${o.policy}: the lots it unlocks in ${o.area} are not available as a separate figure.`;
  const two = o.built
    ? `Factoring in adoption, costs and past reforms, about ${formatCount(o.built[1])} are likely to be built (${formatCount(o.built[0])} to ${formatCount(o.built[2])})${o.kind === "official" ? "" : ", under your assumptions"}.`
    : "The likely number built is not available for this area and setting.";
  const three = "Options shown to increase this (grants, tax abatements, the residential code, pre-approved plans): not yet available, because no option has a response estimate from published evidence and a real program cost in the model yet.";
  return [one, two, three];
}

/** The Five Lenses strip as stored (Rules, Site, Market, Money, Builder), with plain readings of the colours. */
export interface Lens { name: string; outcome: string; plain: string }
const COLOR: Record<string, string> = { red: "a barrier", yellow: "a partial barrier", green: "clear" };
export function lensItems(c: Choice | null): { lenses: Lens[]; bottleneck: string } | null {
  if (!c?.lenses) return null;
  const lenses = c.lenses.strip.split(/\s*·\s*/).map((part) => {
    const [name, ...rest] = part.trim().split(" ");
    const outcome = rest.join(" ");
    const col = Object.keys(COLOR).find((k) => outcome.startsWith(k));
    const plain = col ? `${COLOR[col]}${/\((.+)\)/.test(outcome) ? ` (${/\((.+)\)/.exec(outcome)![1]})` : ""}` : /uncolored/.test(outcome) ? "not graded yet (interim)" : outcome;
    return { name: name!, outcome, plain };
  });
  return { lenses, bottleneck: plainCodes(c.lenses.bottleneck) };
}
