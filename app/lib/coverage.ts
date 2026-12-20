import { DISTRICT_SPLIT_LINE, showDistrictCaveat } from "./select.ts";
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
  /** The A, B or C data grade (dataGradeOf below), worked out from the same folder. */
  grade?: DataGrade;
}

// ---------------------------------------------------------------- data grade (D-535)

export type Grade = "A" | "B" | "C";
/**
 * One kind of local data and whether it sits under the state's figures: "n/a" where it cannot apply, "held" where the
 * records it needs include permit outcomes held back for future tests of the model (not shown before those tests run).
 */
export interface GradeLayer { id: string; label: string; status: "yes" | "no" | "held" | "n/a"; detail: string;
  /** demofix: true for a local data input the grade counts (permits, parcels, laws); false for what the results cover
   *  (district figures, benchmark figures), shown beside the grade but never counted as data. */
  counted: boolean }
export interface DataGrade { grade: Grade; missing: number; layers: GradeLayer[] }

/**
 * The grading rule in plain words, shown with every grade. Decided before any state was graded; it counts files and
 * records, never a figure's size, so it says how much local data sits under a state, never anything about the state.
 */
export const GRADE_RULE =
  "The data grade counts five kinds of local data that can go into a state's figures: each county's own permit history, for all but at most one county in twenty; " +
  "eligible lots counted from county parcel records, in at least one county; a list of the state's housing laws already in force; " +
  "the state's year-by-year permit records in the workspace; and permit records for towns, below the county. " +
  "A: all but at most one are used. B: all but two are used. C: three or more are not used. " +
  "Where a state's permit records by year or for towns include outcomes held back for future tests of the model, they are not used and count as not used; " +
  "each state's table says, from its own files, which kinds are used and which are held. " +
  "District figures and figures for the five contest benchmarks are results, not data, so they are shown beside the grade and not counted in it. " +
  "The grade describes the data under the figures, not the state, its laws or its housing market.";

export const GRADE_WORDS: Record<Grade, string> = {
  A: "broad coverage of input types",
  B: "some local input types are used",
  C: "few local input types are used",
};

/** What the grade reads from a state's bundle folder (build-index.ts collects it; no figure is read). */
export interface GradeFacts {
  abbr: string;
  coverage: Coverage;
  /** Counties whose current-law path is fitted from their own permit history, of all the state's counties. */
  counties: { fitted: number; of: number } | null;
  /** Counties whose eligible lots come from county parcel records (null when the bundle does not say). */
  parcelCounties: number | null;
  /** bundles/<st>/baseline_laws.json: the state's housing laws already in force. */
  lawLedger: boolean;
  /** bundles/<st>/history.json: year-by-year permit history in the workspace. */
  history: boolean;
  /** Town-level files (pencils/municipality or places/municipality). */
  towns: number;
}

/** Why a held kind is not shown (D-535; coordinator ruling): never called missing data. */
export const HELD_DETAIL = "not shown: the permit records it comes from include outcomes held back for future tests of the model";

/**
 * On every state page but Pennsylvania's (D-535; coordinator ruling): what stays Pennsylvania only, and why. f7/audit
 * item 5: what is held is read from the state's own grade layers (the same record the grade table shows), so a state
 * whose town permit records are in its files (New Hampshire) is never told they are held.
 */
export function paOnlyNote(name: string, g?: DataGrade | null): string {
  const held = g ? g.layers.filter((l) => l.counted && l.status === "held").map((l) => l.id) : ["history", "towns"];
  const words = held.map((id) => (id === "history" ? "permit history by year" : id === "towns" ? "town permit records" : id));
  const list = words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
  return `Live levers and figures for specific bills are made for Pennsylvania only, so ${name} shows its published figures for the available benchmarks.` +
    (held.length ? ` ${list[0]!.toUpperCase()}${list.slice(1)} ${held.length === 1 ? "is" : "are"} not used for ${name}: the permit records ${held.length === 1 ? "it comes" : "they come"} from include outcomes held back for future tests of the model.` : "");
}

export function gradeFromMissing(missing: number): Grade {
  return missing <= 1 ? "A" : missing === 2 ? "B" : "C";
}

export function dataGradeOf(f: GradeFacts): DataGrade {
  const need = CHAMBER_NOTES[f.abbr]?.chambers ?? ["house", "senate"];
  const c = f.coverage;
  const layers: GradeLayer[] = [];
  const yes = (b: boolean): "yes" | "no" => (b ? "yes" : "no");
  const share = f.counties && f.counties.of > 0 ? f.counties.fitted / f.counties.of : 0;
  layers.push({ id: "county_permits", counted: true, label: "Each county's own permit history", status: yes(!!f.counties && share >= 0.95),
    detail: f.counties ? `${f.counties.fitted} of ${f.counties.of} counties fitted from their own Census permit history` : "not recorded in the bundle" });
  layers.push({ id: "parcel_lots", counted: true, label: "Eligible lots from county parcel records", status: yes((f.parcelCounties ?? 0) > 0),
    detail: f.parcelCounties === null ? "not recorded in the bundle" : f.parcelCounties > 0 ? `${f.parcelCounties} ${f.parcelCounties === 1 ? "county" : "counties"} counted from parcel records; the rest estimated from Census housing counts` : "no county counted from parcel records; lots estimated from Census housing counts" });
  layers.push({ id: "law_ledger", counted: true, label: "The state's housing laws already in force", status: yes(f.lawLedger),
    detail: f.lawLedger ? "listed, with what each adds to the current-law path where a stored run exists" : "no list of the state's laws yet; the path carries them only through its permit trend" });
  const districtsApply = need.length > 0;
  const districtsMet = districtsApply && need.every((ch) => c.chambers.includes(ch)) && !c.missing.some((m) => /district shapes/.test(m));
  layers.push({ id: "districts", counted: false, label: need.length === 1 ? "Senate district figures with district maps" : "House and Senate district figures with district maps",
    status: districtsApply ? yes(districtsMet) : "n/a", detail: districtsApply ? (districtsMet ? "every district, with its map" : "missing for at least one chamber") : (c.districts_note ?? "no legislative districts") });
  layers.push({ id: "benchmarks", counted: false, label: "Figures for all five contest benchmarks", status: yes(c.scenarios.with_figures.length === BENCHMARKS.length),
    detail: `${c.scenarios.with_figures.length} of ${BENCHMARKS.length} benchmarks with figures` });
  // Pennsylvania is the development state: its permit rows were already seen. Elsewhere the yearly and town-level permit
  // rows include outcomes held back for future tests (sealed, locked and masked rows), so they are held, not built.
  const held = f.abbr !== "PA";
  layers.push({ id: "history", counted: true, label: "Year-by-year permit records in the workspace", status: f.history ? "yes" : held ? "held" : "no",
    detail: f.history ? "every year since 1990, by building type, for the state, its counties and districts"
      : held ? HELD_DETAIL : "the workspace shows five-year figures only" });
  layers.push({ id: "towns", counted: true, label: "Permit records for towns, below the county", status: f.towns > 0 ? "yes" : held ? "held" : "no",
    detail: f.towns > 0 ? `${f.towns.toLocaleString("en-US")} towns and places` : held ? HELD_DETAIL : "county and district figures only" });
  // demofix: only local data inputs count; district and benchmark figures are results the state's page covers, not data
  const missing = layers.filter((l) => l.counted && (l.status === "no" || l.status === "held")).length;
  return { grade: gradeFromMissing(missing), missing, layers };
}

/** "Data grade B: 3 of 5 kinds of local data used" (only the counted kinds). */
export function gradeShort(g: DataGrade): string {
  const applies = g.layers.filter((l) => l.counted && l.status !== "n/a").length;
  return `Data grade ${g.grade}: ${applies - g.missing} of ${applies} kinds of local data used`;
}

/** demofix: what the grade is based on, in plain words: the counted kinds used and those not used. */
export function basisText(g: DataGrade): string {
  const c = g.layers.filter((l) => l.counted && l.status !== "n/a");
  const used = c.filter((l) => l.status === "yes").map((l) => l.label.toLowerCase());
  const not = c.filter((l) => l.status !== "yes").map((l) => `${l.label.toLowerCase()}${l.status === "held" ? " (held for testing)" : ""}`);
  const list = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join("; ")} and ${xs[xs.length - 1]}`);
  return `${used.length ? `uses ${list(used)}` : "uses none of the counted kinds"}${not.length ? `; does not use ${list(not)}` : ""}`;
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
  allocationExperiment?: string;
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
  // The adopted district allocation predates the block-share comparison.
  // Missing share checks alone do not establish use of the older ACS split.
  const adopted = have.length > 0 && !f.shareCheck && !showDistrictCaveat({ allocation_experiment: f.allocationExperiment });
  const method = adopted ? DISTRICT_SPLIT_LINE : districtMethodNote(have.length > 0, f.shareCheck);
  const districtsNote = [note, method].filter(Boolean).join(" ") || null;
  const shareNote = f.shareCheck && method ? method : null;
  return { level, label: LEVEL_LABEL[level], scenarios: { with_figures: withFigures, missing: absent }, chambers: need.filter((c) => have.includes(c)), districts_note: districtsNote, ...(shareNote ? { share_note: shareNote } : {}), missing };
}

/** Preserve the published coverage code for reproducibility. The label in the UI
 * reports actual availability, since even a "complete" bundle can lack results. */
export function coverageLabel(c: Coverage): string {
  if (c.level === "not yet") return c.label;
  const count = `${c.scenarios.with_figures.length} of ${BENCHMARKS.length} benchmarks`;
  return c.level === "partial" ? `Partial, ${count}` : count;
}

export function coverageText(c: Coverage | undefined | null): string {
  if (!c) return LEVEL_LABEL["not yet"];
  const missing = c.missing.slice();
  for (const absent of c.scenarios.missing) {
    const name = BENCHMARKS.find((b) => b.id === absent.id)?.label ?? absent.id;
    if (!missing.some((m) => m.includes(absent.reason.replace(/\.$/, "")))) missing.push(`${name} benchmark: ${absent.reason}`);
  }
  const details = missing.length
    ? missing.map((m) => m.replace(/\.$/, "")).join(". ")
    : `Current-law path, ${c.chambers.length ? "district figures, " : ""}public budgets and state data`;
  const base = `${coverageLabel(c)}. ${details}.`;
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
/** Include results available and data coverage as separate facts in each state menu. */
export function menuName(s: { name: string; coverage?: Coverage | null; grade?: DataGrade | null }): string {
  const g = s.grade ? `, data grade ${s.grade.grade}` : "";
  return s.coverage ? `${s.name} (${coverageLabel(s.coverage).toLowerCase()}${g})` : s.name;
}
/** "49 states and the District of Columbia", from a list of abbreviations. */
export function statesCount(abbrs: string[]): string {
  const dc = abbrs.includes("DC"), n = abbrs.length - (dc ? 1 : 0);
  return `${n} ${n === 1 ? "state" : "states"}${dc ? " and the District of Columbia" : ""}`;
}
