/**
 * The share card (lane f7/handon, after the second judging round: house member item 3): one page a member can send to
 * the caucus without editing, from the answer card or a district card.
 *
 * What: shareCard() lays out, in this order, the place (state, and the district or county when one is picked), the
 *       bill or reform name, the bill's status line where the data has one, the plain label that comes before the number
 *       (lib/resultLabels.ts, the same label the screen shows), the figure, the range in the ruled words ("Between X and
 *       Y in four of every five of the model's simulated futures", RANGE_CHANCE), the statewide figure beside a district
 *       figure, the district's members, the district caveat, the source line with the run ID and model version, and the
 *       link back. Every figure is read from the committed bundles the screen reads (answers.json for the state, the
 *       district bundle for an area) and formatted as the screen formats it, so the page matches the card it came from.
 *       lib/onePage.ts turns the result into the PDF and the PNG.
 * Inputs/outputs: plain values; no I/O.
 */
import type { AnswersFile, Choice, Economy, Quant } from "./answers.ts";
import { periodLabel, quantFor } from "./answers.ts";
import { RANGE_CHANCE } from "./knownFacts.ts";
import { formatCount } from "./stats.ts";
import { resultLabel, type LockedAdu } from "./resultLabels.ts";
import { DISTRICT_CAVEAT } from "./select.ts";
import type { OnePage, PageBlock } from "./onePage.ts";

export interface ShareArea {
  /** "Senate District 9", "Allegheny County". */
  name: string;
  level: "house" | "senate" | "counties";
  /** The area's figure as the district card shows it; null where the bill does not reach the area. */
  q: Quant | null;
  /** Names of the area's members from the committed members record (empty for a county or when none is listed). */
  members: string[];
  /** The members record's as-of date. */
  membersAsOf?: string | null;
  /** The run the area figure comes from, when it is not the state answer's run. */
  runId?: string | null;
}
export interface ShareInput {
  answers: AnswersFile;
  choice: Choice;
  economy: Economy;
  /** The held-back ADU test (resultLabels.ts lockedAdu), for the ADU label's figures; null gives the label in words. */
  adu: LockedAdu | null;
  /** The bill's status sentence where the data has one (rulings.ts diedLine). */
  billStatus?: string | null;
  area?: ShareArea | null;
  /** The address of the card in the app (the link back). */
  link: string;
  /** The model version label (lib/freeze.ts freezeLabel or tagFor). */
  modelVersion?: string | null;
  /** The date the page is made, shown in the footer. */
  made: Date;
}

const between = (q: Quant) => `Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`;
const chamberWord = (l: ShareArea["level"]) => (l === "house" ? "House" : "Senate");
/** "the missing-middle benchmark", "SB 1346". */
export function subjectName(c: Choice): string {
  return c.kind === "bill" ? c.label.replace(/\s*\(.*\)\s*$/, "") : `the ${/^[A-Z][a-z]/.test(c.label) ? c.label[0]!.toLowerCase() + c.label.slice(1) : c.label}`;
}
const dateText = (d: Date) => d.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });
const isoDay = (s: string) => { const d = new Date(`${s}T00:00:00Z`); return Number.isNaN(d.getTime()) ? s : dateText(d); };

/** The share card's page, or null when the choice has no figure under this economy. */
export function shareCard(x: ShareInput): OnePage | null {
  const { answers: a, choice: c, economy: e } = x;
  const r = quantFor(c, e);
  if (!r && !c.not_available) return null;
  const period = periodLabel(a.forecast_years);
  const upper = c.mechanism === "missing_middle";
  const econ = e === "typical" ? "" : `, under a ${e} economy`;
  const blocks: PageBlock[] = [];
  blocks.push({ kind: "kicker", text: `Glassbox Housing · ${a.state}${x.area ? ` · ${x.area.name}` : ""}` });
  blocks.push({ kind: "title", text: c.label });
  if (x.billStatus) blocks.push({ kind: "status", text: x.billStatus });
  if (c.already_law) blocks.push({ kind: "status", text: c.already_law });
  if (c.not_available) {
    blocks.push({ kind: "text", text: c.not_available });
  } else {
    const label = resultLabel(c, x.adu);
    if (label) blocks.push({ kind: "label", text: label.text });
    const state = r!.five_year;
    const lead = (place: string, q: Quant) => upper
      ? `The model's figure, read as an upper end: about ${formatCount(q.p50)} added homes in ${place} over five years (${period}), relative to current law${econ}.`
      : `About ${formatCount(q.p50)} added homes in ${place} over five years (${period}), relative to current law${econ}.`;
    if (x.area) {
      if (x.area.q) {
        blocks.push({ kind: "figure", text: lead(x.area.name, x.area.q) });
        blocks.push({ kind: "range", text: between(x.area.q) });
      } else {
        blocks.push({ kind: "figure", text: `Not reached by ${subjectName(c)}: 0 added homes in ${x.area.name}.` });
      }
      blocks.push({ kind: "text", text: `Statewide, ${a.state}: about ${formatCount(state.p50)} added homes, between ${formatCount(state.p10)} and ${formatCount(state.p90)} ${RANGE_CHANCE}.` });
      if (x.area.level !== "counties") {
        blocks.push({ kind: "text", text: x.area.members.length
          ? `Represented in the ${chamberWord(x.area.level)} by ${x.area.members.join(" and ")}${x.area.membersAsOf ? ` (official record as of ${isoDay(x.area.membersAsOf)})` : ""}.`
          : `No current member is listed for ${x.area.name} in the official record of this build.` });
      }
      if (x.area.q) blocks.push({ kind: "small", text: `${DISTRICT_CAVEAT}: each county's added homes are shared out to its ${x.area.level === "counties" ? "parts" : "districts"} by where homes were built before, so the ${x.area.level === "counties" ? "county" : "district"} range is likely too narrow.` });
    } else {
      blocks.push({ kind: "figure", text: lead(a.state, state) });
      blocks.push({ kind: "range", text: between(state) });
      blocks.push({ kind: "text", text: `Under current law, about ${formatCount(r!.baseline_five_year.p50)} homes are likely to be permitted over the same years, between ${formatCount(r!.baseline_five_year.p10)} and ${formatCount(r!.baseline_five_year.p90)} ${RANGE_CHANCE}.` });
    }
  }
  blocks.push({ kind: "small", text: "Homes are building permits (the Census Bureau's permit survey) over five years, relative to current law. The figures do not say who can afford the homes or what they rent for. This page describes likely effects; it does not recommend a vote." });
  const run = a.runs[c.run];
  const runIds = [...new Set([run?.run_id, x.area?.runId].filter((v): v is string => !!v))];
  const model = run?.model_code_sha256 ?? null;
  blocks.push({ kind: "footer", text: `Source: Glassbox Housing, an open model of housing legislation. Published run ${runIds.join(" and ") || "not recorded"}${model ? `, model code ${model}` : ""}${x.modelVersion ? ` (${x.modelVersion})` : ""}.` });
  blocks.push({ kind: "footer", text: `Made ${dateText(x.made)}. Every figure opens to its calculation, assumptions and sources at ${x.link}` });
  return { title: `Glassbox: ${c.label}, ${x.area ? `${x.area.name}, ` : ""}${a.state}`, blocks };
}

/** A file name for the card: glassbox-pa-sb1346-senate-district-9. */
export function shareFileName(x: Pick<ShareInput, "answers" | "choice" | "area">): string {
  const s = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return ["glassbox", s(x.answers.state_abbr), s(x.choice.id), ...(x.area ? [s(x.area.name)] : [])].join("-");
}
