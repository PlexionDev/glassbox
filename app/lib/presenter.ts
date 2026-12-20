/**
 * Committee-room presenter mode (D-537, second judging round: senator and house member): one result per screen in big
 * type, the member's district highlighted, keyboard and clicker navigation, light theme, the cards' own labels and
 * range wording.
 *
 * What: slidesFor() turns a state's answer bundle, its district figures and the presenter's picks into plain slide data
 *       (every figure a stored one rounded by the display rule, lib/stats.ts formatCount; every label the cards' own,
 *       lib/resultLabels.ts; the range in the cards' words, lib/knownFacts.ts); keyAction() maps a key from a keyboard
 *       or a presentation clicker to a move. The page (src/components/Presenter.tsx) only lays these out.
 * Inputs/outputs: plain values; no I/O. Tests: tests/app/presenter.test.ts.
 */
import { publishedDistrict } from "./publishedDistrict.ts";
import type { WorkspaceFile } from "./workspace.ts";
import { reachOf, uncertainReachText } from "./scope.ts";
import type { AnswersFile, Choice, Quant, Economy } from "./answers.ts";
import { periodLabel } from "./answers.ts";
import { formatCount, ROUNDING_RULE } from "./stats.ts";
import { RANGE_CHANCE, RANGE_LIMIT } from "./knownFacts.ts";
import { headlineEligible, resultLabel, SCENARIO_NOTE, isDemoted, type LockedAdu, type ResultLabel } from "./resultLabels.ts";

export type Chamber = "house" | "senate";

/** bundles/<st>/districts/draws.json, as far as presenter mode reads it: per chamber, district and result, the range. */
export interface DistrictDraws {
  detail?: Partial<Record<Chamber, Record<string, Record<string, { reached?: boolean }>>>>;
  districts: Partial<Record<Chamber, Record<string, Record<string, Pick<Quant, "p10" | "p50" | "p90">>>>> }

export interface DistrictPick { chamber: Chamber; id: string; name: string; member?: string | null }

export interface ResultSlide {
  kind: "result";
  id: string;
  title: string;
  /** Said before any number (Paul's rulings of 2026-12-10): the scenario label or the ADU "likely high" label. */
  label: ResultLabel | null;
  scenario: string | null;
  died: string | null;
  /** "About 8,200 more homes" */
  big: string;
  /** "statewide in Pennsylvania over 2027 to 2031, relative to current law" */
  what: string;
  /** "Between 4,600 and 14,100 in four of every five of the model's simulated futures." */
  range: string;
  district: { name: string; big: string; range: string } | null;
  /** Why no district figure, when there is none. */
  districtNote: string | null;
}
export interface TitleSlide { kind: "title"; title: string; subtitle: string; member: string | null; note: string }
export interface CloseSlide { kind: "close"; title: string; lines: string[] }
export type Slide = TitleSlide | ResultSlide | CloseSlide;

/** Cite the displayed result, independent of selection and presentation order.
 * Intro and reading notes apply to the whole deck and carry no single run. */
export function slideRunId(a: Pick<AnswersFile, "choices" | "runs">, slide: Slide): string | null {
  if (slide.kind !== "result") return null;
  const choice = a.choices.find((c) => c.id === slide.id);
  return choice ? a.runs[choice.run]?.run_id || null : null;
}

/** The results in show order: the lead (the ADU bills, which lead) first, then the rest in bundle order. */
export function orderedChoices(a: AnswersFile): Choice[] {
  const shown = a.choices.filter((c) => !c.not_available && c.conditions.typical?.five_year);
  const lead = shown.filter((c) => c.mechanism === "adu" && headlineEligible(c));
  return [...lead, ...shown.filter((c) => !lead.includes(c))];
}

const between = (q: Pick<Quant, "p10" | "p90">) => `Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`;
const about = (n: number, word: string) => `About ${formatCount(n)} ${word}`;

export interface SlidesInput {
  answers: AnswersFile;
  picks: string[];
  draws: DistrictDraws | null;
  workspace?: WorkspaceFile | null;
  economy?: Economy;
  district: DistrictPick | null;
  adu: LockedAdu | null;
  died: (choiceId: string) => string | null;
}

export function slidesFor(i: SlidesInput): Slide[] {
  const a = i.answers;
  const period = periodLabel(a.forecast_years);
  const d = i.district;
  const economy = i.economy ?? "typical";
  const chosen = orderedChoices(a).filter((c) => i.picks.includes(c.id) && c.conditions[economy]?.five_year);
  const slides: Slide[] = [{
    kind: "title",
    title: `Housing bills and reforms in ${a.state}`,
    subtitle: d ? `${d.name}, and the state` : "Statewide",
    member: d?.member ?? null,
    note: `Homes likely to be permitted over ${period}, relative to current law. Every figure is rounded and comes with its range.`,
  }];
  for (const c of chosen) {
    const q = c.conditions[economy]!.five_year;
    const local = d && publishedDistrict(i.workspace, a, c, economy, d.chamber, d.id);
    const summary = d && economy === "typical" && i.draws?.districts[d.chamber]?.[d.id]?.[c.id];
    const reach = local ? local.reach : d && summary && a.state_abbr === "PA"
      ? reachOf(c.id, { reached: i.draws?.detail?.[d.chamber]?.[d.id]?.[c.id]?.reached }) : null;
    const dq = reach ? null : local?.q ?? summary;
    slides.push({
      kind: "result", id: c.id, title: c.label,
      label: resultLabel(c, i.adu), scenario: isDemoted(c) ? SCENARIO_NOTE : null, died: c.kind === "bill" ? i.died(c.id) : null,
      big: about(q.p50, "more homes"),
      what: `statewide in ${a.state} over ${period}, relative to current law (${economy} economy)`,
      range: between(q),
      district: d && dq ? { name: d.name, big: about(dq.p50, dq.p50 === 1 ? "more home" : "more homes"), range: between(dq) } : null,
      districtNote: !d || dq ? null : reach === "uncertain" ? `${d.name} has ${uncertainReachText(c.id)}.`
        : reach === "not_reached" ? `The model treats ${d.name} as outside the scope of this reform.`
        : `No district figure is available for this result under the selected economy. The figure shown is statewide.`,
    });
  }
  slides.push({
    kind: "close",
    title: "How to read these figures",
    lines: [
      `Each figure is the middle of the model's simulated futures; the range holds the result ${RANGE_CHANCE}.`,
      RANGE_LIMIT,
      ROUNDING_RULE,
      "District figures allocate county results to districts. Local ranges may understate uncertainty. The middle district estimates need not add up to the state estimate.",
      "Every figure, its source file and the command that remakes it are on the result's card in the app.",
    ],
  });
  return slides;
}

export type Move = "next" | "prev" | "first" | "last" | "exit" | "fullscreen" | null;

/**
 * A key from a keyboard or a presentation clicker. Clickers send PageDown and PageUp (most), the arrow keys, or
 * period/b (blank screen, read here as nothing); a few send F5 or Escape for their "start" button.
 */
export function keyAction(key: string): Move {
  switch (key) {
    case "ArrowRight": case "ArrowDown": case "PageDown": case " ": case "Spacebar": case "Enter": case "n": case "N":
      return "next";
    case "ArrowLeft": case "ArrowUp": case "PageUp": case "Backspace": case "p": case "P":
      return "prev";
    case "Home": return "first";
    case "End": return "last";
    case "Escape": return "exit";
    case "f": case "F": case "F5": return "fullscreen";
    default: return null;
  }
}

export const step = (at: number, n: number, m: Move): number =>
  m === "next" ? Math.min(n - 1, at + 1) : m === "prev" ? Math.max(0, at - 1) : m === "first" ? 0 : m === "last" ? n - 1 : at;

// ---------------------------------------------------------------- the district outline (equirectangular, for display)

type Ring = number[][];
interface Feature { properties: { district: string; chamber: string; name?: string }; geometry: { type: "Polygon" | "MultiPolygon"; coordinates: Ring[] | Ring[][] } }
export interface Shapes { features: Feature[] }
export interface Outline { w: number; h: number; paths: { id: string; d: string }[] }

/** One chamber's district outlines as SVG paths (longitude scaled by the cosine of the middle latitude). */
export function outline(shapes: Shapes, chamber: Chamber, width = 1000): Outline {
  const fs = shapes.features.filter((f) => f.properties.chamber === chamber);
  const polys = (f: Feature): Ring[][] => (f.geometry.type === "Polygon" ? [f.geometry.coordinates as Ring[]] : (f.geometry.coordinates as Ring[][]));
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const f of fs) for (const p of polys(f)) for (const r of p) for (const [x, y] of r) { x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!); }
  if (!fs.length) return { w: width, h: 1, paths: [] };
  const k = Math.cos(((y0 + y1) / 2) * Math.PI / 180);
  const s = width / ((x1 - x0) * k);
  const h = Math.ceil((y1 - y0) * s);
  const pt = (x: number, y: number) => `${((x - x0) * k * s).toFixed(1)},${((y1 - y) * s).toFixed(1)}`;
  return {
    w: width, h,
    paths: fs.map((f) => ({ id: f.properties.district, d: polys(f).map((p) => p.map((r) => `M${r.map(([x, y]) => pt(x!, y!)).join("L")}Z`).join("")).join("") })),
  };
}
