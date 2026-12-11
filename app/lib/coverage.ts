/**
 * Coverage labels (D-460 (states lane); Paul, 2026-12-10: "i need these 46 working"): one label per state, worked out
 * from facts in its committed bundle folder, never set by hand.
 *
 * What: coverageOf() reads what a state's folder holds (answer bundle, district bundle and shapes, public budgets,
 *       state data panel) and returns complete, partial or not yet, with the plain list of what is missing and why.
 *       The State menu, the national map and the reading panel show the label and the list as stored in
 *       bundles/index.json (app/scripts/build-index.ts writes it).
 * Rules (decided before any state was built):
 *   complete  answer bundle with the current-law path and at least three of the five benchmark scenarios with figures,
 *             district figures for every chamber the state has (with district shapes), public budgets and the state
 *             data panel;
 *   partial   an answer bundle, but something above is missing (each missing piece is named);
 *   not yet   no answer bundle (held-back states carry their own label).
 * Inputs/outputs: plain JSON values; no I/O.
 */

export type CoverageLevel = "complete" | "partial" | "not yet";

export interface Coverage {
  level: CoverageLevel;
  /** The words shown beside the state's name: "Complete", "Partial" or "Not yet". */
  label: string;
  /** Benchmark scenarios with figures, and those without (each with its reason). */
  scenarios: { with_figures: string[]; missing: { id: string; reason: string }[] };
  /** Chambers with district figures; districts_note says why a chamber is absent (DC, Nebraska). */
  chambers: string[];
  districts_note: string | null;
  /** D-461 (states lane): a share cross-check over the limit, in plain words; shown in the coverage text. */
  share_note?: string | null;
  /** Each missing piece in plain words (empty when complete). */
  missing: string[];
}

export interface IndexState {
  abbr: string; name: string; fips: string; folder: string; districts: boolean;
  coverage?: Coverage;
}

/** A state with no bundle: held back (Montana) or not built yet. */
export interface IndexHeld { abbr: string; name: string; level: "not yet"; label: string; reason: string }

export interface CoverageIndex {
  states: IndexState[];
  /** Jurisdictions without a bundle, each with its reason (D-460). */
  not_covered?: IndexHeld[];
}

/** The five contest benchmarks by choice id, in the order the contest lists them. */
export const BENCHMARKS: { id: string; label: string; scenarios: string[] }[] = [
  { id: "adu", label: "ADU", scenarios: ["adu_benchmark", "adu_all_types"] }, { id: "middle", label: "Missing middle", scenarios: ["missing_middle_benchmark"] },
  { id: "tod", label: "Transit-oriented", scenarios: ["tod_benchmark"] }, { id: "parking", label: "Parking", scenarios: ["parking_benchmark"] },
  { id: "fees", label: "Fees", scenarios: ["fee_benchmark"] },
];
/** The contest asks for the baseline plus three of the five benchmarks. */
export const MIN_SCENARIOS = 3;

export const LEVEL_LABEL: Record<CoverageLevel, string> = { complete: "Complete", partial: "Partial", "not yet": "Not yet" };

/** States whose legislature has fewer than two chambers of districts, and why (stated on screen). */
export const CHAMBER_NOTES: Record<string, { chambers: string[]; note: string }> = {
  DC: { chambers: [], note: "The District of Columbia has no state legislature, so there are no House or Senate districts. Figures are for the District as a whole; its eight council wards are not shown as legislative districts." },
  NE: { chambers: ["senate"], note: "Nebraska has one chamber (the Legislature, 49 districts), shown as the Senate; there is no House." },
};

/** Pennsylvania's data panels are its workspace pages (places, levers, lenses), so it carries no state_panel.json. */
export const PANEL_IN_WORKSPACE = new Set(["PA"]);

export interface FolderFacts {
  abbr: string;
  answers: { choices: { id: string; scenario: string; not_available?: string; conditions: { typical?: unknown } }[]; context: { baseline_five_year: unknown } } | null;
  /** Chambers with district figures in draws.json (house, senate), or null when there is no district bundle. */
  districtChambers: string[] | null;
  shapes: boolean;
  fiscal: boolean;
  statePanel: boolean;
  /** D-461 (states lane): the district manifest's share_check (absent in bundles published before it). */
  shareCheck?: ShareCheckFacts | null;
}

/** The district manifest's record of how counties were split to districts and the two cross-checks (build-bundles.ts). */
export interface ShareCheckFacts {
  split: string;
  cross_check: { sources: string; max_points: number; at: string; over_limit: boolean } | null;
  figures_vs_shapes: { max_points: number; at: string; over_limit: boolean } | null;
  limit_points: number;
}

/**
 * D-461 (states lane; lead decision 2026-12-10): how district figures were split, and any cross-check gap over the
 * limit, in plain words. A district bundle published before the share check says it was split by the ACS district
 * estimates, the method before the 2020 census block split. Never a refusal: the gap is shown, not hidden.
 */
export function districtMethodNote(districts: boolean, sc: ShareCheckFacts | null | undefined): string | null {
  if (!districts) return null;
  if (!sc) return "District figures here were split from counties by the ACS district population estimates, the method used when this state was published; a split by the 2020 census blocks replaces it when the state is next rebuilt.";
  const out: string[] = [];
  if (sc.cross_check?.over_limit) out.push(`Cross-check: the ACS district estimates and the 2020 census blocks place each county's people in districts differently, by up to ${sc.cross_check.max_points} share points (${sc.cross_check.at}); the figures use the ${sc.split}.`);
  if (sc.figures_vs_shapes?.over_limit) out.push(`The district figures (split by the ${sc.split}) and the drawn district shapes differ by up to ${sc.figures_vs_shapes.max_points} share points (${sc.figures_vs_shapes.at}).`);
  return out.length ? out.join(" ") : null;
}

export function coverageOf(f: FolderFacts): Coverage {
  const need = CHAMBER_NOTES[f.abbr]?.chambers ?? ["house", "senate"];
  const note = CHAMBER_NOTES[f.abbr]?.note ?? null;
  const missing: string[] = [];
  const withFigures: string[] = [], absent: { id: string; reason: string }[] = [];
  for (const b of BENCHMARKS) {
    // a benchmark is covered by any choice on its scenario (Pennsylvania's bills carry the ADU and parking scenarios)
    const all = f.answers?.choices.filter((x) => b.scenarios.includes(x.scenario)) ?? [];
    const c = all.find((x) => !x.not_available && x.conditions.typical) ?? all[0];
    if (c && !c.not_available && c.conditions.typical) withFigures.push(b.id);
    else absent.push({ id: b.id, reason: c?.not_available ?? (f.answers ? "not in this state's run" : "no answer bundle") });
  }
  if (!f.answers) {
    return { level: "not yet", label: LEVEL_LABEL["not yet"], scenarios: { with_figures: [], missing: absent }, chambers: [], districts_note: note, missing: ["No answer bundle yet."] };
  }
  if (!f.answers.context?.baseline_five_year) missing.push("No current-law path.");
  if (withFigures.length < MIN_SCENARIOS) missing.push(`Only ${withFigures.length} of the five benchmark scenarios have figures (the contest asks for three).`);
  for (const a of absent) missing.push(`${BENCHMARKS.find((b) => b.id === a.id)!.label} benchmark: no figure (${a.reason.replace(/\.$/, "")}).`);
  const have = f.districtChambers ?? [];
  const lacking = need.filter((c) => !have.includes(c));
  if (lacking.length) missing.push(`No district figures for the ${lacking.map((c) => (c === "house" ? "House" : "Senate")).join(" or ")}.`);
  if (need.length && have.length && !f.shapes) missing.push("No district shapes, so the district map cannot draw this state.");
  if (!f.fiscal) missing.push("No public budgets panel.");
  if (!f.statePanel && !PANEL_IN_WORKSPACE.has(f.abbr)) missing.push("No state data panel.");
  // A missing benchmark alone (three or more present) keeps a state complete only when every other piece is there.
  const blocking = missing.filter((m) => !/ benchmark: no figure /.test(m));
  const level: CoverageLevel = blocking.length ? "partial" : "complete";
  const method = districtMethodNote(have.length > 0, f.shareCheck);
  const districtsNote = [note, method].filter(Boolean).join(" ") || null;
  const shareNote = f.shareCheck && method ? method : null;
  return { level, label: LEVEL_LABEL[level], scenarios: { with_figures: withFigures, missing: absent }, chambers: need.filter((c) => have.includes(c)), districts_note: districtsNote, ...(shareNote ? { share_note: shareNote } : {}), missing };
}

/** "Complete", or "Partial: no public budgets panel; ..." for a hover or a reading panel. */
export function coverageText(c: Coverage | undefined | null): string {
  if (!c) return LEVEL_LABEL["not yet"];
  const base = c.missing.length ? `${c.label}: ${c.missing.map((m) => m.replace(/\.$/, "")).join("; ")}.` : `${c.label}: current-law path, ${c.scenarios.with_figures.length} of 5 benchmarks, district figures${c.chambers.length ? "" : " (none: see the note)"}, public budgets and state data.`;
  return c.share_note ? `${base} ${c.share_note}` : base;
}

/** The abbreviations of states with their own pages (an answer bundle), from the index. */
export function statesWithPages(index: CoverageIndex | null | undefined): string[] {
  return (index?.states ?? []).map((s) => s.abbr);
}

/** Whether a listed state has a state data panel (the state page lists these). */
export function hasStatePanel(s: IndexState): boolean {
  return !PANEL_IN_WORKSPACE.has(s.abbr) && !!s.coverage && !s.coverage.missing.some((m) => /state data panel/.test(m));
}
/** The bundle folder holding the state's public budgets (fiscal.json), or null when it has none. */
export function fiscalFolderOf(abbr: string, index: CoverageIndex | null | undefined, known: Record<string, string> = {}): string | null {
  if (known[abbr]) return known[abbr]!;
  const s = index?.states.find((x) => x.abbr === abbr);
  return s?.coverage && !s.coverage.missing.some((m) => /public budgets/.test(m)) ? s.folder : null;
}
/** The menu text for a state: its name and coverage label ("Georgia (complete)"). */
export function menuName(s: IndexState): string {
  return s.coverage ? `${s.name} (${s.coverage.label.toLowerCase()})` : s.name;
}
/** "49 states and the District of Columbia", from a list of abbreviations. */
export function statesCount(abbrs: string[]): string {
  const dc = abbrs.includes("DC"), n = abbrs.length - (dc ? 1 : 0);
  return `${n} ${n === 1 ? "state" : "states"}${dc ? " and the District of Columbia" : ""}`;
}
