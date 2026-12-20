/**
 * Evidence behind the reform figures (D-532): the bundle app/public/bundles/evidence.json, written by
 * pipeline/evidence_tables.py from committed records only. The Methods and evidence page shows all four tables, the
 * test record page shows the pooled calibration and the baseline against the naive rule, and each bill's checkable page
 * shows the track record for its kind of reform. Nothing here computes a model figure; the copy below holds no number.
 */
import type { Choice } from "./answers.ts";
import { RANGE_CHANCE } from "./knownFacts.ts";
import { reformOutcome } from "./labReforms.ts";

export interface Study {
  source_file: string; study_id: string; study: string; title: string | null; link: string | null;
  place: string | null; years: string | null; design: string; comparison_group: string;
  estimate: number | null; units: string | null; measured_effect: string; range: string; range_kind: string | null;
  transfer: string; grade: string;
}
export interface ModelParam { file: string; id: string; label: string; central: number; low: number | null; high: number | null; units: string; evidence_kind: string }
export interface Lever {
  id: string; name: string; bills: string[]; model_parameters: ModelParam[];
  central_kind: string; central_kind_plain: string; central_is_raw_post_reform_rate: boolean; central_plain: string;
  studies: Study[]; own_estimates: { case: string; text: string; source: string }[];
  grade: string; grade_why: string;
  model_vs_published?: { model_label: string; model_central: number; model_low: number; model_high: number; published_group: string; published_n: number; published_median: number; published_low: number; published_high: number; source: string; note?: string };
}
export interface Quant3 { p10: number; p50: number; p90: number }
export interface CalRow {
  case: string; name: string; family: string; role: string; role_plain: string; held_out: boolean; years: string; quantity: string;
  forecast: Quant3; actual: number; ratio_actual_to_middle: number; inside_80: boolean; inside_50: boolean | null;
  range_score: number | null; no_reform_range_score: number | null; reform_range_beat_no_reform_range: boolean | null;
  verdict?: string; settings: string; source: string;
}
export interface CalGroup { label: string; cases: number; median_ratio: number; inside_80: number; within_factor_1_5: number; beat_no_reform_range: number; compared_with_no_reform_range: number }
export interface BaseRow { level: string; window: string; forecasts: number; metric: string; model: number; naive: number; gain: number; verdict: string; source: string; note: string }
export interface Headline {
  headline: string; scenario_label: string | null; glassbox_p10: number; glassbox_p50: number; glassbox_p90: number; run_id: string;
  published_by: string | null; published_date: string | null; published_link: string | null; published: string;
  comparable_five_year: number | null; ratio: number | null; gap_kind: string; gap_explained: string; source: string;
}
export interface ReformRate {
  choice: string; label: string; run: string; five_year_p50: number; final_year_p50: number; eligible_lots: number;
  model_rate_final_year: number; rate_units: string; gap_explained: string; source: string;
  outside: { study: string; place: string; years: string; rate: number; units: string; source: string }[];
}
export interface EvidenceFile {
  schema_version: string; about: string; sources: Record<string, string>;
  effects: { about: string; grades: Record<string, string>; levers: Lever[] };
  calibration: { about: string; ratio_rule: string; range_rule: string; important: string; rows: CalRow[]; groups: CalGroup[]; families: CalGroup[];
    locked_adu: { name: string; result_as_recorded: string; rule_as_recorded: string; actual_over_estimate: number | null; source: string; note: string }; adu_reading?: string };
  baseline: { about: string; naive_rule: string; rows: BaseRow[]; reading: string; headline_check: { plain: string; p50: number; run_id: string; source: string } };
  outside: { about: string; panel_retrieved: string; headlines: Headline[]; reform_rates: ReformRate[] };
}

export function parseEvidence(raw: unknown): EvidenceFile {
  const o = raw as Partial<EvidenceFile> | null;
  if (!o || !o.effects?.levers?.length || !o.calibration?.rows?.length || !o.baseline?.rows?.length || !o.outside?.headlines) throw new Error("evidence bundle is incomplete");
  return o as EvidenceFile;
}

/** Which recorded cases count as "this kind of reform" for a bill's mechanism. */
export const FAMILY_OF: Record<string, string> = { adu: "ADU", missing_middle: "Missing middle", parking: "Parking", fees: "Fees" };
/** The lever row in the measured-effects table for a bill's mechanism. */
export const LEVER_OF: Record<string, string> = { adu: "adu", missing_middle: "missing_middle", parking: "parking", fees: "fees", tod: "transit" };

export function trackRecord(f: EvidenceFile, mechanism: string): { rows: CalRow[]; group: CalGroup | null } {
  const fam = FAMILY_OF[mechanism];
  if (!fam) return { rows: [], group: null };
  return { rows: f.calibration.rows.filter((r) => r.family === fam), group: f.calibration.families.find((g) => g.label === fam) ?? null };
}

export const int = (n: number) => Math.round(n).toLocaleString("en-US");
export const dp = (n: number, d = 2) => n.toFixed(d);
export const yesNo = (b: boolean | null) => (b === null ? "not recorded" : b ? "yes" : "no");

/** Plain words for the ratio: above 1 the model ran low, below 1 it ran high. */
export function ratioWords(r: number): string {
  if (r >= 0.9 && r <= 1.1) return "close";
  return r < 1 ? "model ran high" : "model ran low";
}

export const METHODS_TITLE = "Methods and evidence";
export const METHODS_LEAD = "What stands behind each reform figure, how such forecasts have done when scored, whether the no-reform baseline beats a simple rule, and how the headlines compare with outside estimates. Every table is copied from records already in the project's repository; none of it changes a figure the app shows.";
export const REBUILD = "uv run --frozen python -m pipeline.evidence_tables";
export const NEXT_STEPS_TITLE = "Next steps, to be tested before adoption";
export const NEXT_STEPS_INTRO = "Ideas only. None is in the model, none changes a figure, and each would be registered and tested on evidence it was not built from before it could be adopted.";
export const NEXT_STEPS = [
  "Reform effects that move with the economy by one stated rule.",
  "County responses to a reform that differ for measured reasons, such as land that cannot be built on and how strict local rules are.",
  "Land and rent feedback, so that part of a fee or parking saving goes into land prices and combined bills come out smaller than the sum of their parts.",
  "Central values for each reform drawn from the measured-effects table on this page.",
  "The centre of the range for how strongly ADU uptake rises with local home values.",
  "The stated share of ADUs that replace a home that would have been built anyway, which sits at the edge of its own range.",
  "For missing middle: the Portland rate the figure starts from, the share of lots where such a project pays its way, and the years it takes to ramp up.",
  "The share of the housing stock near transit over five years.",
  "Three inputs whose ranges run only one way by design: local ADU rules already in force that are not known, how the no-reform baseline responds to job growth, and how it responds to tighter lending.",
  "Record a checksum of the assumption files' full text in each run's reproduce block, so a test can show, without rerunning the model, that a published run still matches the files it was made from.",
];
export const NEXT_STEPS_CHECK = "Each of these inputs would be checked against outside evidence before any change.";

/** The bills with a one-page check (app/bill-check/), in the order the guided answer lists them; a test checks they are
 *  exactly the bill choices in the Pennsylvania bundle. */
export const BILLS: { id: string; label: string }[] = [
  { id: "hb2186", label: "HB 2186 (House ADU bill)" },
  { id: "sb1346", label: "SB 1346 (Senate ADU bill)" },
  { id: "hb2185", label: "HB 2185 (missing middle)" },
  { id: "hb2155", label: "HB 2155 (parking minimums)" },
];

/** The figure sentence: the middle estimate first, then the range in the site's range words. */
export function figureSentence(c: Choice): string | null {
  const q = c.conditions.typical?.five_year;
  if (!q) return null;
  return `About ${int(q.p50)} homes over five years, relative to current law. Between ${int(q.p10)} and ${int(q.p90)} ${RANGE_CHANCE}.`;
}

/** The held-out group of the pooled calibration, as the methods page's summary table shows it. */
export const HELD_OUT_GROUP = "Held out or blind only (not used in tuning)";
/** The screen uses plain numbers and documents use references to the same scorecard. */
export function heldOutParts<T>(f: EvidenceFile, group: CalGroup, at: (key: "cases" | "beat_no_reform_range" | "compared_with_no_reform_range") => T): (string | T)[] {
  const scored = (f.calibration.rows ?? []).flatMap(row =>
    row.held_out && row.range_score != null && row.no_reform_range_score != null
      ? [{ score: row.range_score, baseline_score: row.no_reform_range_score }] : []);
  const lower = scored.filter(row => row.score < row.baseline_score);
  const allClose = scored.length === group.compared_with_no_reform_range &&
    lower.length > 0 && lower.length === group.beat_no_reform_range && lower.every(row => reformOutcome(row) === "tie");
  return ["Track record: in ", at("cases"), " past reforms kept out of the model's tuning, the permit range had a lower error score than assuming no effect in ", at("beat_no_reform_range"), " of ",
    ...(group.compared_with_no_reform_range === group.cases ? ["them"] : ["the ", at("compared_with_no_reform_range"), " compared"]),
    allClose ? ". Each improvement was below one percent and counts as a tie." : ". Differences below one percent count as ties."];
}
export function heldOutLine(f: EvidenceFile | null): string | null {
  const g = f?.calibration.groups.find(x => x.label === HELD_OUT_GROUP);
  return f && g ? heldOutParts(f, g, key => g[key]).join("") : null;
}

export function trackSentence(f: EvidenceFile, mechanism: string): string {
  const { group } = trackRecord(f, mechanism);
  if (!group) return "No past reform of this kind has been forecast and scored, so there is no track record to show.";
  return `Past reforms of this kind forecast and scored so far: ${group.cases}. The actual count fell inside the forecast range in ${group.inside_80} of them; the middle of the actual-over-forecast ratios is ${dp(group.median_ratio)} (below one means the model ran high). The reform part of the range beat the model's own no-reform range in ${group.beat_no_reform_range} of ${group.compared_with_no_reform_range}.${mechanism === "adu" && f.calibration.adu_reading ? ` ${f.calibration.adu_reading}` : ""}`;
}

