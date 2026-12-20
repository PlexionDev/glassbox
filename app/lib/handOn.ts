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
import { ADU_TOTAL_METHOD, ADU_TOTAL_SCOPE, RANGE_CHANCE } from "./knownFacts.ts";
import { formatCount } from "./stats.ts";
import { resultLabel, type LockedAdu } from "./resultLabels.ts";
import { DISTRICT_CAVEAT, DISTRICT_SPLIT_LIMIT } from "./select.ts";
import type { Outline, Marker } from "./briefLocator.ts";
import type { OnePage, PageBlock } from "./onePage.ts";
import { REACH_READINGS } from "./scope.ts";
import { workspaceLink, type PolicyId } from "./workspace.ts";

export interface ShareArea {
  /** Unmodified district or county key from the selected map feature, never guessed from its label. */
  id?: string;
  marker?: Marker;
  /** Scope depends on a legal reading. Withhold a numeric verdict and its chart. */
  uncertainReach?: boolean;
  /** Whether the source manifest calls for the legacy district uncertainty warning. */
  caution?: boolean;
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
  /** f7/audit item 4: the track-record sentence the card shows beside an ADU "likely high" label (evidence.ts heldOutLine). */
  evidence?: string | null;
  area?: ShareArea | null;
  workspace?: boolean;
  outline?: Outline;
  /** Same pooled test record displayed beside the result, read from the evidence file. */
  track?: string | null;
  /** The address of the card on the tool's public site (the link back); null when the build has no public address. */
  link: string | null;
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

/** demofix: a local address (this computer, a dev server) never prints on a page handed to others. */
export const LOCAL_HOST = /^(?:localhost|127(?:\.\d{1,3}){3}|0\.0\.0\.0|\[::1?\]|[\w.-]+\.localhost)$/i;
/** The link a printed page may show: an http(s) address whose host is not local, else null (no link line). */
export function printableLink(link: string | null | undefined): string | null {
  if (!link) return null;
  try { const u = new URL(link); return /^https?:$/.test(u.protocol) && !LOCAL_HOST.test(u.hostname) ? link : null; } catch { return null; }
}
/** The public address of this view: the build's configured public site (VITE_PUBLIC_URL) plus the page path and query; null when none is configured. */
export function publicLink(publicUrl: string | undefined, base: string, pathname: string, search: string): string | null {
  if (!publicUrl) return null;
  const rest = pathname.startsWith(base) ? pathname.slice(base.length) : pathname.replace(/^\//, "");
  return printableLink(`${publicUrl.replace(/\/+$/, "")}/${rest}${search}`);
}

/**
 * Reconstruct the public result from the selection itself. Never pass through this tab's
 * address, which might contain a private draft, unrelated area or stale search settings.
 * An unconfigured build can print links only when served on the official HTTPS origin.
 */
export function resultLink(x: Pick<ShareInput, "answers" | "choice" | "area" | "economy" | "workspace">, publicUrl?: string, origin?: string): string | null {
  const site = publicUrl || (origin === "https://glassbox.org" || origin === "https://www.glassbox.org" ? origin : "");
  if (!site) return null;
  try {
    const root = new URL(site);
    if (!["https://glassbox.org", "https://www.glassbox.org"].includes(root.origin)
      || root.username || root.password || root.search || root.hash || root.pathname !== "/") return null;
    if (x.workspace) {
      if (x.area && !x.area.id) return null;
      const geo = x.area ? (x.area.level === "counties" ? "county" : x.area.level) + ":" + x.area.id : "state";
      const p = new URLSearchParams({ state: x.answers.state_abbr, geo, policy: x.choice.id });
      if (x.economy !== "typical") p.set("economy", x.economy);
      return publicLink(root.href, "/", "/workspace/", "?" + p.toString());
    }
    const p = new URLSearchParams({ state: x.answers.state_abbr, bill: x.choice.id });
    if (x.economy !== "typical") p.set("economy", x.economy);
    if (x.area) {
      if (!x.area.id) return null;
      p.set("level", x.area.level);
      p.set("area", x.area.id);
    }
    return publicLink(root.href, "/", "/", "?" + p.toString());
  } catch { return null; }
}

/** Rebuild only supported document selections. Never fall back to a different bill or area. */
export function reportQuery({ answers, choice, area, economy }: Pick<ShareInput, "answers" | "choice" | "area" | "economy">): string | null {
  if (answers.state_abbr !== "PA" || (area && (!area.id || !area.q || area.uncertainReach))) return null;
  const link = workspaceLink("PA", choice.id, economy);
  if (!link?.carried) return null;
  const params = new URLSearchParams(link.query);
  if (area) params.set("geo", (area.level === "counties" ? "county" : area.level) + ":" + area.id);
  return "?" + params.toString();
}

/** The share card's page, or null when the choice has no figure under this economy. */
export function shareCard(x: ShareInput): OnePage | null {
  const { answers: a, choice: c, economy: e } = x;
  const r = quantFor(c, e);
  if (!r && !c.not_available) return null;
  const period = periodLabel(a.forecast_years);
  const upper = c.mechanism === "missing_middle";
  const econ = e === "typical" ? "" : `, under ${e === "expansion" ? "an" : "a"} ${e} economy`;
  const blocks: PageBlock[] = [];
  blocks.push({ kind: "kicker", text: `Glassbox Housing | ${a.state}${x.area ? ` | ${x.area.name}` : ""}` });
  blocks.push({ kind: "title", text: c.label });
  if (x.billStatus) blocks.push({ kind: "status", text: x.billStatus });
  if (c.already_law) blocks.push({ kind: "status", text: c.already_law });
  if (c.not_available) {
    blocks.push({ kind: "text", text: c.not_available });
  } else {
    const label = resultLabel(c, x.adu);
    if (label) blocks.push({ kind: "label", text: label.text });
    // Share the same track record as the on-screen ADU label, once per document.
    const record = x.evidence ?? x.track;
    if (label?.kind === "likely_high" && record) blocks.push({ kind: "small", text: record });
    const state = r!.five_year;
    const lead = (place: string, q: Quant) => upper
      ? `The model's figure, read as an upper end: about ${formatCount(q.p50)} added homes in ${place} over five years (${period}), relative to current law${econ}.`
      : `About ${formatCount(q.p50)} added homes in ${place} over five years (${period}), relative to current law${econ}.`;
    if (x.area) {
      if (x.area.uncertainReach) {
        blocks.push({ kind: "figure", text: `${x.area.name} has uncertain reach under ${subjectName(c)}.` });
        blocks.push({ kind: "text", text: "The model excludes this area under its reading of the bill. Legislative counsel should confirm whether the bill applies here." });
      } else if (x.area.q) {
        blocks.push({ kind: "figure", text: lead(x.area.name, x.area.q) });
        blocks.push({ kind: "range", text: between(x.area.q) });
      } else {
        blocks.push({ kind: "figure", text: `Not reached by ${subjectName(c)}: 0 added homes in ${x.area.name}.` });
      }
      blocks.push({ kind: "text", text: `Statewide, ${a.state}: about ${formatCount(state.p50)} added homes, between ${formatCount(state.p10)} and ${formatCount(state.p90)} ${RANGE_CHANCE}.` });
      blocks.push({ kind: "text", text: `Under current law, about ${formatCount(r!.baseline_five_year.p50)} homes are likely to be permitted statewide over those years.` });
      if (x.area.level !== "counties") {
        blocks.push({ kind: "text", text: x.area.members.length
          ? `Represented in the ${chamberWord(x.area.level)} by ${x.area.members.join(" and ")}${x.area.membersAsOf ? ` (official record as of ${isoDay(x.area.membersAsOf)})` : ""}.`
          : `Member details for ${x.area.name} are unavailable in this copy.` });
      }
      if (!x.area.uncertainReach && x.area.q && x.area.level !== "counties") {
        const note = x.area.caution === false ? DISTRICT_SPLIT_LIMIT : `${DISTRICT_CAVEAT}.`;
        blocks.push({ kind: "small", text: note });
      }
    } else {
      blocks.push({ kind: "figure", text: lead(a.state, state) });
      blocks.push({ kind: "range", text: between(state) });
      blocks.push({ kind: "text", text: `Under current law, about ${formatCount(r!.baseline_five_year.p50)} homes are likely to be permitted over the same years, between ${formatCount(r!.baseline_five_year.p10)} and ${formatCount(r!.baseline_five_year.p90)} ${RANGE_CHANCE}.` });
    }
  }
  const scope = c.scenario === "adu_all_types"
    ? ADU_TOTAL_SCOPE + " " + ADU_TOTAL_METHOD
    : "The baseline uses the Census Bureau's survey of building permits.";
  blocks.push({ kind: "small", text: `The estimates count homes authorized by permits. ${scope} Completions, rents and affordability are outside the estimate. Glassbox makes no voting recommendation.` });
  const run = a.runs[c.run];
  const runIds = [...new Set([run?.run_id, x.area?.runId].filter((v): v is string => !!v))];
  const model = run?.model_code_sha256 ?? null;
  blocks.push({ kind: "footer", text: `Source: Glassbox Housing, an open model of housing legislation. Published run ${runIds.join(" and ") || "not recorded"}${model ? `, model code ${model}` : ""}${x.modelVersion ? ` (${x.modelVersion})` : ""}.` });
  // Only verified, restorable scenarios get clickable links and a QR. A legacy caller
  // can also supply a public state index as a source, never a raw tab or draft URL.
  const source = printableLink(x.link) ? new URL(x.link!) : null;
  const link = resultLink(x, undefined, source?.origin);
  if (link) {
    blocks.push({ kind: "footer", text: `Made ${dateText(x.made)}. Open this result` });
    blocks.push({ kind: "footer", text: link });
  } else {
    const stateIndex = source?.protocol === "https:" && !source.username && !source.password
      && source.pathname === "/" && source.searchParams.get("state") === a.state_abbr
      ? `${source.origin}/?state=${encodeURIComponent(a.state_abbr)}` : null;
    blocks.push({ kind: "footer", text: `Made ${dateText(x.made)} with Glassbox. Every figure opens to its calculation, assumptions and sources in the tool.` });
    blocks.push({ kind: "footer", text: `No public link to this selection. Reopen the place, policy and economy shown above${stateIndex ? " at " + stateIndex : "."}` });
  }
  const values = r && !c.not_available && !x.area?.uncertainReach ? (x.area ? x.area.q : r.five_year) : null;
  return {
    title: `Glassbox: ${c.label}, ${x.area ? `${x.area.name}, ` : ""}${a.state}`, blocks,
    brief: { link, outline: x.outline, marker: x.area?.marker, economy: e, values, demoted: resultLabel(c, x.adu)?.kind === "demoted", type: "result" },
  };
}

/** A file name for the card: glassbox-pa-sb1346-senate-district-9. */
export function shareFileName(x: Pick<ShareInput, "answers" | "choice" | "area">): string {
  const s = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return ["glassbox", s(x.answers.state_abbr), s(x.choice.id), ...(x.area ? [s(x.area.name)] : [])].join("-");
}

// ---------------------------------------------------------------- what a reporter will ask (senator item 4)

export interface QA { q: string; a: string }
const sentences = (s: string, n: number) => (s.match(/[^.!?]+[.!?]+(?=\s|$)/g) ?? [s]).slice(0, n).join(" ").trim();
const AREA_SUM = "District totals add up to the state total in each simulated future. The middle estimate for each district can come from a different future, so those estimates need not add up.";
const RENTS = "No. A permit does not tell us the rent, sale price or who can afford the home.";

/**
 * Three to five short questions a member is likely to get about this result, each answered in two sentences at most,
 * in plain words drawn from what the result shows (its figures, label, reach reading and status), never more than it
 * says: no percentile, run ID or limit number. An area adds its own figure and why district figures do not add up.
 */
function allQuestions(x: Omit<ShareInput, "made" | "link">): QA[] {
  const { answers: a, choice: c, economy: e } = x;
  const r = quantFor(c, e);
  const who = c.kind === "bill" ? subjectName(c) : "this reform";
  const out: QA[] = [];
  if (c.not_available || !r) return c.not_available ? [{ q: "Why is there no figure?", a: sentences(c.not_available, 2) }] : [];
  const period = periodLabel(a.forecast_years);
  const upper = c.mechanism === "missing_middle";
  const q = r.five_year;
  if (x.area) {
    out.push(x.area.uncertainReach
      ? { q: `Does ${who} apply in ${x.area.name}?`, a: "Its reach is uncertain. The model excludes this area under its reading of the bill. Ask legislative counsel to confirm." }
      : x.area.q
      ? { q: `How would ${who} affect permits in ${x.area.name}?`, a: `About ${formatCount(x.area.q.p50)} more homes over five years (${period}) than under current law${upper ? ", read as an upper end" : ""}. ${between(x.area.q)}` }
      : { q: `How would ${who} affect permits in ${x.area.name}?`, a: `The model assumes ${who} does not reach ${x.area.name}, so it counts no additional homes there.` });
  } else {
    out.push({ q: `How would ${who} affect permits?`, a: `About ${formatCount(q.p50)} more homes in ${a.state} over five years (${period}) than under current law${upper ? ", read as an upper end" : ""}. ${between(q)}` });
  }
  const checked: Record<string, string> = {
    adu: x.adu ? `Once, on ADU permits held back from all tuning: actual permits came in at about ${x.adu.ratio} times the estimate. So read the figure as likely high; no reform case forecast before its outcome was known has passed yet.`
      : "Once, on ADU permits held back from all tuning: actual permits came in below the estimate. So read the figure as likely high.",
    missing_middle: "Yes, and it ran high. Treat the figure as an upper end; the real effect is likely lower.",
    fees: "Its response to a fee cut fails its check against published studies. That is why it is shown as a scenario only.",
    parking: "No: there is no past reform to test against. That is why it is shown as a scenario only.",
    tod: "No: there is no past reform to test against, and the one direct US study found no effect. That is why it is shown as a scenario only.",
  };
  out.push({ q: "Has the model been checked on this kind of reform?", a: checked[c.mechanism] ?? (c.back_tested === false
    ? "Not yet: no past reform isolates it, so only the range is shown, with no odds."
    : "Its method was checked against past reforms; the test record lists every case, failures first.") });
  if (x.area?.q && x.area.level !== "counties") out.push({ q: "Why don't the district figures add up to the state figure?", a: AREA_SUM });
  if (x.billStatus) out.push({ q: "Is this bill still alive?", a: `${x.billStatus.replace(/\.?$/, ".")} The figure shows the bill as printed, for a reintroduced or similar bill.` });
  const share = c.reach_note ? /about (\d+(?:\.\d+)?%) of the statewide estimate/.exec(c.reach_note)?.[1] : null;
  if (c.reach_note) out.push({ q: "Does it reach every town?", a: share
    ? `Not with certainty: about ${share} of the statewide figure comes from municipalities where its reach is uncertain. Whether it reaches them is a question for counsel.`
    : "Not with certainty: part of the statewide figure comes from municipalities where its reach is uncertain. Whether it reaches them is a question for counsel." });
  else if (a.state_abbr === "PA" && REACH_READINGS[c.id as PolicyId]) {
    const covers = REACH_READINGS[c.id as PolicyId]!.modelled === "covered";
    out.push({ q: "Does it cover Philadelphia and Pittsburgh?", a: covers
      ? "In the project's reading, yes, and their homes are in the figure. Whether the cities' charters yield is a question for counsel."
      : "In the project's reading, no, so none of their homes are counted. Whether it reaches them is a question for counsel." });
  }
  if (c.mechanism === "adu" && c.kind === "bill" && a.choices.filter((y) => y.mechanism === "adu" && y.kind === "bill").length > 1) {
    out.push({ q: "Can the two ADU bills' figures be added together?", a: "No. In the model they reach mostly the same lots, so passing both adds little beyond either one." });
  }
  out.push({ q: "Does it say what the new homes will rent for?", a: RENTS });
  if (!x.area) out.push({ q: `What happens without ${who}?`, a: `About ${formatCount(r.baseline_five_year.p50)} homes are likely to be permitted over the same years under current law. ${between(r.baseline_five_year)}` });
  return out;
}

export function reporterQuestions(x: Omit<ShareInput, "made" | "link">): QA[] {
  return allQuestions(x).slice(0, 5);
}

/**
 * The printable hearing brief (senator item 1): the share card for the state or a district, with three likely questions
 * and short answers (reporterQuestions, after the figure question the card already answers), the run ID in the footer.
 */
export function hearingBrief(x: ShareInput): OnePage | null {
  const card = shareCard(x);
  if (!card) return null;
  const questions = allQuestions(x).slice(1);
  if (questions.length) questions.push({
    q: "Can I subtract the two middle estimates to get the change?",
    a: "No. The model compares the policy with current law in each simulated future, then takes the middle of those changes. Subtracting two separate middle estimates can give a different answer.",
  });
  // Keep the questions specific to the hearing. The lead already states bill status
  // and calibration, so give legal scope priority over repeating those statements.
  const repeats = (item: QA) => /^(Has the model|Is this bill|What happens without)/.test(item.q);
  const qs = [...questions.filter(item => !repeats(item)), ...questions.filter(repeats)].slice(0, 3);
  const at = card.blocks.findIndex((b) => b.kind === "small" && b.text.startsWith("The estimates count"));
  const add: PageBlock[] = qs.length ? [{ kind: "heading", text: qs.length === 3 ? "Three likely questions" : "Questions for the hearing" }, ...qs.flatMap((q): PageBlock[] => [{ kind: "q", text: q.q }, { kind: "a", text: q.a }])] : [];
  const blocks = [...card.blocks.slice(0, at), ...add, ...card.blocks.slice(at)];
  blocks[0] = { kind: "kicker", text: `Hearing brief | ${blocks[0]!.text}` };
  return { title: `Hearing brief: ${card.title.replace(/^Glassbox: /, "")}`, blocks, brief: { ...card.brief!, type: "hearing" } };
}
