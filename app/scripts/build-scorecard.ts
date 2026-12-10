/**
 * Builds the test record page's data (D-427): app/public/bundles/scorecard.json.
 *
 * What: for every pre-registered test of the model scored once (passes and fails alike) and the registered tests still
 *       waiting for their data, copies from the committed result, registration and scoring-start files the result, the
 *       key figures, the date the forecast was fixed and the date the answer was read, each with its JSON Pointer and
 *       rule; the plain question, takeaway and caveat are fixed copy here, with no figures in them. Each source's
 *       SHA-256 is recorded. The Rules Gate's number check (tools/brief_check.py scorecard_problems) re-reads every
 *       anchor and fails on any difference. Nothing is computed; no sealed or locked file is read (the blind tests,
 *       the held-back ADU check and the held-out reforms are read from the approved calibration card, which the
 *       workspace's accuracy panel already shows).
 * Run:  node app/scripts/build-scorecard.ts
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ROOT } from "./lever-grid.ts";
import { dateText, partText, registeredStatus, resultOf, type Anchor, type Figure, type PartRule, type RegisteredTest, type ScoreFile, type ScoreTest, type ScorecardFile } from "../lib/scorecard.ts";

export const SOURCES = {
  card: "validation/calibration_card.json",
  e181: "validation/district_allocation_e181.json",
  e181reg: "validation/registrations/e181_registration.json",
  e188: "validation/accuracy/e188_result.json",
  e188reg: "validation/accuracy/e188_registration.json",
  e188start: "validation/accuracy/e188_scoring_started.json",
  e189: "validation/accuracy/e189_result.json",
  e189reg: "validation/registrations/e189_registration.json",
  e189start: "validation/accuracy/e189_scoring_started.json",
  e192: "validation/accuracy/e192/result.json",
  e192reg: "validation/registrations/e192_registration.json",
  e192start: "validation/accuracy/e192_scoring_started.json",
  e194: "validation/accuracy/e194/result.json",
  e194reg: "validation/registrations/e194_registration.json",
  e194start: "validation/accuracy/e194_scoring_started.json",
  e196: "validation/accuracy/e196/result.json",
  e196reg: "validation/registrations/e196_registration.json",
  e196fc: "validation/accuracy/e196/forecast.json",
  register: "validation/experiments.json",
  // D-441: the C4 gate (county spread of project returns), scored once on the California tuning counties
  c4: "validation/e200/c4_gate_record.json",
  c4reg: "validation/registrations/e200_registration.json",
  // Paul's ruling M1 (2026-12-10): the Montana reserve registered as a forward test of the frozen version
  e201reg: "validation/registrations/e201_registration.json",
  e201lock: "validation/accuracy/e201/forecast_lock.json",
} as const;
type Src = keyof typeof SOURCES;

type P = [Src, string, PartRule, number?, string?];
interface FigSpec { label: string; template: string; parts: P[] }
interface Spec {
  key: string; name: string; asked: string; status: "scored" | "waiting";
  result?: [Src, string]; figures: FigSpec[]; explain?: FigSpec; takeaway: string; caveat?: string;
  fixed?: [Src, string]; read?: [Src, string]; fixed_note?: string; read_note?: string;
  fingerprint?: [Src, string]; files: [ScoreFile["role"], string][];
}

const BLIND = "/fresh_cases/cases";
const CARD_FILE: [ScoreFile["role"], string] = ["record", SOURCES.card];
/** The Montana forward test's row in the experiments register: its registration fingerprint is anchored there. */
const E201_ROW = (JSON.parse(readFileSync(join(ROOT, SOURCES.register), "utf8")) as { experiments: { id: string }[] }).experiments.findIndex((e) => e.id === "E-201");

// Newest result first; the waiting test last. Copy holds no figures: every number on the page is an anchored part.
export const SPEC: Spec[] = [
  {
    key: "E-200", name: "County spread of project returns: California counties held out one at a time",
    asked: "Does letting the spread of project returns vary by county, using the spread of rents and home values across each county's neighborhoods, estimate California counties' ADU permits better than one statewide spread?",
    status: "scored", result: ["c4", "/readings/result"],
    figures: [
      { label: "County years compared", template: "{0} ({1} counties)", parts: [["c4", "/readings/county_years", "int"], ["c4", "/readings/counties", "int"]] },
      { label: "Typical size of the miss, one statewide spread against a spread by county (lower is better)", template: "{0} against {1}", parts: [["c4", "/readings/mean_abs_log_error_off", "dp2"], ["c4", "/readings/mean_abs_log_error_on", "dp2"]] },
    ],
    explain: { label: "Why it failed", template: "With a spread by county the typical miss grew from {0} to {1}, by more than the {2} the rule written in advance allows.", parts: [["c4", "/readings/mean_abs_log_error_off", "dp2"], ["c4", "/readings/mean_abs_log_error_on", "dp2"], ["c4", "/readings/margin", "dp2"]] },
    takeaway: "The model keeps one spread of project returns for every county in a state; the county version is not used.",
    caveat: "Checked on California's tuning counties only, which earlier fits had already used.",
    fixed: ["c4reg", "/registered"], read: ["c4", "/scored_utc"], fingerprint: ["c4", "/registration_sha256"],
    files: [["result", SOURCES.c4], ["registration", SOURCES.c4reg]],
  },
  {
    key: "E-196", name: "Spokane, Washington: homes in two to four unit buildings after the city's rule change",
    asked: "Before any outcome was read, how many homes in buildings of two to four units would Spokane permit after it allowed them on lots zoned for single homes?",
    status: "scored", result: ["e196", "/readings/result"],
    figures: [
      { label: "Years counted", template: "{0} to {1}", parts: [["e196fc", "/forecast_quantity/years/0", "year"], ["e196fc", "/forecast_quantity/years/1", "year"]] },
      { label: "Forecast, 80% range", template: "{0} to {1} homes, middle estimate {2}", parts: [["e196fc", "/forecast_80pct/p10", "int"], ["e196fc", "/forecast_80pct/p90", "int"], ["e196fc", "/forecast_80pct/p50", "int"]] },
      { label: "Actual", template: "{0} homes", parts: [["e196", "/readings/actual", "int"]] },
      { label: "Inside the 80% range; inside the 50% range", template: "{0}; {1}", parts: [["e196", "/readings/inside_80pct", "bool"], ["e196", "/readings/inside_50pct", "bool"]] },
      { label: "Range score (lower is better), against a plain no reform range", template: "{0} against {1}", parts: [["e196", "/readings/d083/interval_score_80", "int"], ["e196", "/readings/d083/distribution_benchmark_interval_scores_80/no_reform_baseline_distribution", "int"]] },
    ],
    explain: { label: "Why it failed", template: "Both of its ranges held the actual {0} homes, and its middle estimate, {1}, was closer than the no reform middle estimate, {2}. But its range was wider, so it scored {3} against the no reform range's {4} (lower is better), and the rule written in advance required it to score better.", parts: [["e196", "/readings/actual", "int"], ["e196fc", "/forecast_80pct/p50", "int"], ["e196fc", "/benchmarks/no_reform_baseline_median/value", "int"], ["e196", "/readings/d083/interval_score_80", "int"], ["e196", "/readings/d083/distribution_benchmark_interval_scores_80/no_reform_baseline_distribution", "int"]] },
    takeaway: "The count landed inside both ranges and nearer the reform estimate, but the range was too wide to beat a plain no reform range. Treat city results for this kind of reform as wide and uncertain.",
    caveat: "Scored on part of the five year forecast window, so it shows direction and rough size only. One city is one case.",
    fixed: ["e196reg", "/registered"], read: ["e196", "/scored_utc"], fingerprint: ["e196", "/registration_sha256"],
    files: [["result", SOURCES.e196], ["forecast", SOURCES.e196fc], ["registration", SOURCES.e196reg]],
  },
  {
    key: "E-194", name: "Counties short on homes and later rent growth",
    asked: "Did counties the model marked as short on homes see faster rent growth afterwards than the other counties?",
    status: "scored", result: ["e194", "/readings/result"],
    figures: [
      { label: "Window: homes, then rents", template: "{0} to {1}, then {2} to {3}", parts: [["e194", "/readings/app_sentence", "quote", 0, "2012"], ["e194", "/readings/app_sentence", "quote", 0, "2017"], ["e194", "/readings/app_sentence", "quote", 0, "2017"], ["e194", "/readings/app_sentence", "quote", 0, "2022"]] },
      { label: "Counties marked short on homes; other counties", template: "{0}; {1}", parts: [["e194", "/readings/n_shortage", "int"], ["e194", "/readings/n_other", "int"]] },
      { label: "Middle real rent growth afterwards: short counties, other counties", template: "{0}, {1}", parts: [["e194", "/readings/reported_not_gating/median_growth/shortage", "pct", 1], ["e194", "/readings/reported_not_gating/median_growth/other", "pct", 1]] },
    ],
    takeaway: "Counties flagged as short on homes did not see faster rent growth afterwards. Do not read the shortage flag as a sign of coming rent increases.",
    caveat: "Three states, one past window that includes the pandemic years.",
    fixed: ["e194reg", "/registered"], read: ["e194start", "/started_utc"], fingerprint: ["e194", "/unlock/registration_sha256"],
    files: [["result", SOURCES.e194], ["registration", SOURCES.e194reg]],
  },
  {
    key: "E-192", name: "Lot room for ADUs and small multi home buildings in counties never used to set the model",
    asked: "In Minnesota counties never used to set the model, does the model's share of single family lots big enough for the reform match lot sizes measured from parcel records?",
    status: "scored", result: ["e192", "/readings/result"],
    figures: [
      { label: "Counties with usable parcel data", template: "{0}", parts: [["e192", "/readings/thresholds/adu/components/F2_n/value", "int"]] },
      { label: "Counties inside the 80% range: ADU lot size; two to four home lot size", template: "{0}; {1}", parts: [["e192", "/readings/thresholds/adu/components/F2_coverage/value", "pct", 0], ["e192", "/readings/thresholds/mm/components/F2_coverage/value", "pct", 0]] },
    ],
    takeaway: "The lot size step behind ADU and missing middle results held up on counties it had never seen.",
    caveat: "One state, and few of its counties had usable parcel data.",
    fixed: ["e192reg", "/registered"], read: ["e192start", "/started_utc"], fingerprint: ["e192", "/unlock/registration_sha256"],
    files: [["result", SOURCES.e192], ["registration", SOURCES.e192reg]],
  },
  {
    key: "E-189", name: "This year's county permit ranges against this year's permits so far",
    asked: "Did the county ranges for this year hold the actual permits issued so far this year in about eight counties in ten?",
    status: "scored", result: ["e189", "/readings/protocol_v2_result"],
    figures: [
      { label: "Months of this year counted", template: "{0}", parts: [["e189", "/month", "int"]] },
      { label: "Counties scored", template: "{0}", parts: [["e189", "/rows/county", "int"]] },
      { label: "Counties inside the wider 80% ranges that were being tried", template: "{0}", parts: [["e189", "/county/arms/d336/coverage80", "pct", 1]] },
      { label: "Counties inside the published 80% ranges", template: "{0}", parts: [["e189", "/county/arms/freeze3/coverage80", "pct", 1]] },
    ],
    takeaway: "One partial year cannot settle it. The wider ranges held more counties than an 80% range should, so they were dropped and the published county ranges were kept.",
    caveat: "Not fully blind: the wider ranges were chosen after an earlier test's result was known.",
    fixed: ["e189reg", "/registered"], read: ["e189start", "/started_utc"], fingerprint: ["e189", "/registration_sha256"],
    files: [["result", SOURCES.e189], ["registration", SOURCES.e189reg]],
  },
  {
    key: "E-188", name: "An upgraded no reform baseline against the published one",
    asked: "Does an upgraded baseline (what counties build with no reform) beat the published one on county permits from start years that had never been scored?",
    status: "scored", result: ["e188", "/verdict"],
    figures: [
      { label: "Start years", template: "{0} to {1}", parts: [["e188", "/inputs/y1_5/origins/0", "year"], ["e188", "/inputs/y1_5/origins/9", "year"]] },
      { label: "County rows scored, years one to five", template: "{0}", parts: [["e188", "/gate_result/G1/y1_5/rows", "int"]] },
      { label: "Gain in the county range score, years one to five", template: "{0}", parts: [["e188", "/gate_result/G1/y1_5/gain", "pct", 1]] },
      { label: "Gain in the county range score, years two to six", template: "{0}, not clearly above zero", parts: [["e188", "/gate_result/G1/y2_6/gain", "pct", 1]] },
    ],
    takeaway: "The upgrade was not adopted. The app keeps the published baseline.",
    caveat: "Some pass rules were changed after early development results were seen, before this score; the result file lists each change. Its checks on state totals were not blind.",
    fixed: ["e188reg", "/registered"], read: ["e188start", "/started_utc"], fingerprint: ["e188", "/registration_sha256"],
    files: [["result", SOURCES.e188], ["registration", SOURCES.e188reg]],
  },
  {
    key: "register_v2_episodes", name: "Past reforms held out of all tuning",
    asked: "For past state and city reforms kept out of all tuning, did the homes actually permitted fall inside the model's 80% ranges?",
    status: "scored", result: ["card", "/register_v2_episodes/label"],
    figures: [
      { label: "Inside the 80% range", template: "{0} of {1}", parts: [["card", "/register_v2_episodes/inside_80pct", "int"], ["card", "/register_v2_episodes/scored", "int"]] },
      { label: "Cases needed for a verdict", template: "{0}", parts: [["card", "/register_v2_episodes/minimum_for_a_v2_verdict", "int"]] },
    ],
    takeaway: "Most landed inside their ranges and one, Utah's ADU law, fell below. There are too few cases to call the ranges proven.",
    fixed_note: "When the model was frozen, before these outcomes were scored", read_note: "Scored once afterwards; the published record stores no date",
    files: [CARD_FILE, ["result", "validation/revision1/frozen_episode_scores.json"]],
  },
  {
    key: "locked_adu", name: "ADU permits held back from all tuning",
    asked: "Do the model's ADU permit estimates match actual counts that were held back from all tuning, within the band registered in advance?",
    status: "scored", result: ["card", "/locked_test_set/adu_uptake/result"],
    figures: [
      { label: "Actual permits divided by the model's estimate", template: "{0}, registered band {1} to {2}", parts: [["card", "/locked_test_set/adu_uptake/result", "quote", 0, "0.688"], ["card", "/locked_test_set/adu_uptake/rule", "quote", 0, "0.5"], ["card", "/locked_test_set/adu_uptake/rule", "quote", 0, "2.0"]] },
    ],
    takeaway: "ADU estimates passed but ran high, so ADU results may lean high.",
    fixed_note: "Before the held back counts were opened", read: ["card", "/locked_test_set/scored_on"],
    files: [CARD_FILE],
  },
  {
    key: "E-183", name: "Grand Rapids, Michigan: blind test of a city zoning reform",
    asked: "Before the outcome was known, how many homes in buildings of two to four units would Grand Rapids permit after its Housing NOW zoning changes?",
    status: "scored", result: ["card", `${BLIND}/1/verdict`],
    figures: [
      { label: "Years counted", template: "{0} to {1}", parts: [["card", `${BLIND}/1/scored_years/0`, "year"], ["card", `${BLIND}/1/scored_years/4`, "year"]] },
      { label: "Forecast, 80% range", template: "{0} to {1} homes, middle estimate {2}", parts: [["card", `${BLIND}/1/forecast_80pct/p10`, "int"], ["card", `${BLIND}/1/forecast_80pct/p90`, "int"], ["card", `${BLIND}/1/forecast_80pct/p50`, "int"]] },
      { label: "Actual", template: "{0} homes", parts: [["card", `${BLIND}/1/actual`, "int"]] },
      { label: "Range score (lower is better), against a plain no reform range", template: "{0} against {1}", parts: [["card", `${BLIND}/1/proper_scores/interval_score_80`, "int"], ["card", `${BLIND}/1/benchmark_interval_scores_80/no_reform_baseline_distribution`, "int"]] },
    ],
    takeaway: "The actual count fell inside the range near its low end, and a plain no reform range scored better. The forecast ran high.",
    fixed: ["card", `${BLIND}/1/prereg_commit`], read: ["card", `${BLIND}/1/scored_at`], fingerprint: ["card", `${BLIND}/1/prereg_commit`],
    files: [CARD_FILE],
  },
  {
    key: "E-182", name: "Raleigh, North Carolina: blind test of a city zoning reform",
    asked: "Before the outcome was known, how many homes in buildings of two to four units would Raleigh permit after its missing middle zoning changes?",
    status: "scored", result: ["card", `${BLIND}/0/verdict`],
    figures: [
      { label: "Years counted", template: "{0} to {1}", parts: [["card", `${BLIND}/0/scored_years/0`, "year"], ["card", `${BLIND}/0/scored_years/4`, "year"]] },
      { label: "Forecast, 80% range", template: "{0} to {1} homes, middle estimate {2}", parts: [["card", `${BLIND}/0/forecast_80pct/p10`, "int"], ["card", `${BLIND}/0/forecast_80pct/p90`, "int"], ["card", `${BLIND}/0/forecast_80pct/p50`, "int"]] },
      { label: "Actual", template: "{0} homes", parts: [["card", `${BLIND}/0/actual`, "int"]] },
    ],
    takeaway: "Far fewer homes were permitted than even the low end of the range. City missing middle results may run high.",
    fixed: ["card", `${BLIND}/0/prereg_commit`], read: ["card", `${BLIND}/0/scored_at`], fingerprint: ["card", `${BLIND}/0/prereg_commit`],
    files: [CARD_FILE],
  },
  {
    key: "E-181", name: "Splitting each county's new homes among House and Senate districts",
    asked: "Is splitting a county's new homes among districts by where homes were built before at least as good as splitting by population, on places scored once?",
    status: "scored", result: ["e181", "/score/pass"],
    figures: [
      { label: "Start years", template: "{0} to {1}", parts: [["e181", "/score/origins/0", "year"], ["e181", "/score/origins/1", "year"]] },
      { label: "Range score (lower is better): new split, population split", template: "{0}, {1}", parts: [["e181", "/score/metrics/all_types_rows/candidate/wis", "dp2"], ["e181", "/score/metrics/all_types_rows/benchmark/wis", "dp2"]] },
      { label: "Places inside the 80% range with the new split", template: "{0}", parts: [["e181", "/score/metrics/all_types_rows/candidate/coverage_80", "pct", 1]] },
      { label: "Pennsylvania districts where the Senate ADU bill adds more homes than the House ADU bill", template: "{0} of {1}", parts: [["e181", "/score/d229/count", "int"], ["e181", "/score/d229/districts_compared", "int"]] },
    ],
    takeaway: "The district figures in this app use the split that passed.",
    caveat: "Judged with each county's actual total given, so it tests the split among districts, not the county totals.",
    fixed: ["e181reg", "/registered"], read: ["e181", "/adopted_on"], fingerprint: ["e181", "/score/registration_sha256"],
    files: [["result", SOURCES.e181], ["registration", SOURCES.e181reg]],
  },
  {
    key: "E-197", name: "This year's county and state ranges against October's permits",
    asked: "Do the frozen model's ranges for this year hold the county and state permit counts for October, once the Census Bureau posts them?",
    status: "waiting", figures: [],
    takeaway: "Waiting for the October figures. The result will be shown here, pass or fail.",
    files: [["registration", "validation/registrations/e197_registration.json"]],
  },
  {
    key: "E-201", name: "Montana: the frozen model's five year forecast with and without its duplex and backyard home laws",
    asked: "Will the homes Montana actually permits over five years fall inside the frozen model's forecast range with its duplex law, and above its middle forecast without the laws?",
    status: "waiting",
    figures: [
      { label: "Years forecast", template: "{0} to {1}, homes permitted in all building types", parts: [["e201reg", "/window/years/0", "year"], ["e201reg", "/window/years/1", "year"]] },
      { label: "Why Montana was held in reserve", template: "Both laws were to take effect on {0}, but a court order blocked them until {1}. By the newest published permit counts the laws had been in force for about one full year, too short to judge a five year forecast, so Montana's results were kept sealed as an unseen test for the version of the model that goes to legislators.", parts: [["e201reg", "/plain/held_in_reserve", "quote", 0, "January 1, 2024"], ["e201reg", "/plain/held_in_reserve", "quote", 0, "September 3, 2024"]] },
      { label: "Pass bar, fixed before any outcome exists", template: "Pass if the actual count falls inside the forecast's 80% range with the duplex law and is above the middle forecast without the laws; fail if it falls below that range, or above it by more than the most the backyard home law adds in the model; above the range within that allowance, or inside it but not above that middle forecast, is not enough evidence, because both laws are in force but the model cannot run them together. A separate check asks whether the count falls inside the 80% range with neither law.", parts: [] },
      { label: "Can be scored from", template: "{0}, once the Census Bureau has published its yearly permit counts for the last year", parts: [["e201reg", "/plain/when_scorable", "quote", 0, "June 1, 2032"]] },
      { label: "Forecast fingerprint and lock date", template: "Empty until the forecast is locked at the product freeze, before the code goes public", parts: [] },
    ],
    takeaway: "Registered and waiting for data. The forecast is locked at the product freeze; the result will be shown here, pass or fail.",
    caveat: "One state over one stretch of years: a pass shows the forecast was consistent with what happened, not the size of the laws' effect.",
    fingerprint: ["register", `/experiments/${E201_ROW}/registration_sha256`],
    files: [["registration", SOURCES.e201reg], ["forecast", SOURCES.e201lock]],
  },
];

/**
 * D-429: tests written down in advance with no score, each found by its id in the experiments register
 * (validation/experiments.json), its status and registration date read from its row. The reason is fixed copy, with no
 * figures: what the test waits on, or why it was retired.
 */
export const REGISTERED: { key: string; name: string; reason: string }[] = [
  { key: "E-193", name: "Pencils: whether the builder layer's pencil share shows where two to four unit buildings were permitted this year",
    reason: "Its rules are fixed and committed in draft; its last judgment values and a dry run are added before this year's place permit files are read, and then it is scored once." },
  { key: "E-186", name: "Part C: parcel by parcel estimates against the lot class method in the usable Pennsylvania counties",
    reason: "It is scored once, only after the rebuilt builder layer passes its own checks; until then it stays unscored, and it is report only, so it can never count as a pass." },
  { key: "E-106", name: "California ADU permits: a county by county year to year variation term",
    reason: "It may be scored only on the held back California county years, after the frozen model has been scored on them once; it has not been run." },
  { key: "E-184", name: "Builder economics rebuild: the earlier builder test",
    reason: "Retired without a score: its test years had already been read by a scored test, so it could no longer be a fresh test. The builder check moved to the Pencils test." },
];

/** The fresh reform cases: cities whose reform was forecast blind and scored once. The line is shown only as true:
 *  the builder and the Rules Gate check that each listed test's committed result is the one stated. */
const FRESH = { keys: ["E-196", "E-183", "E-182"], result: "Fail" as const, text: "No fresh reform case has passed yet: Raleigh, Grand Rapids and Spokane, each forecast before its outcome was known, all failed." };

export function at(doc: unknown, ptr: string): unknown {
  let x = doc as Record<string, unknown>;
  for (const t of ptr.split("/").slice(1)) {
    x = (x as Record<string, unknown>)?.[t.replace(/~1/g, "/").replace(/~0/g, "~")] as Record<string, unknown>;
    if (x === undefined) throw new Error(`pointer ${ptr} not found`);
  }
  return x;
}

export function buildScorecard(): ScorecardFile {
  const sources: ScorecardFile["sources"] = {};
  const docs: Partial<Record<Src, unknown>> = {};
  for (const [k, path] of Object.entries(SOURCES) as [Src, string][]) {
    const buf = readFileSync(join(ROOT, path));
    sources[k] = { path, sha256: createHash("sha256").update(buf).digest("hex") };
    docs[k] = JSON.parse(buf.toString("utf8"));
  }
  const anchor = (a: [Src, string] | undefined, f: (raw: unknown) => string): Anchor | null => {
    if (!a) return null;
    const raw = at(docs[a[0]], a[1]);
    return { src: a[0], ptr: a[1], raw, text: f(raw) };
  };
  const fp = (raw: unknown) => String(raw).slice(0, 12);
  const tests: ScoreTest[] = SPEC.map((s) => {
    const result = anchor(s.result, (raw) => resultOf(raw)) as ScoreTest["result"];
    const fig = (f: FigSpec): Figure => ({ label: f.label, template: f.template, parts: f.parts.map(([src, ptr, rule, dp, q]) => {
      const v = at(docs[src], ptr);
      if (rule === "quote") { if (typeof v !== "string" || !q || !v.includes(q)) throw new Error(`${s.key}: ${q} not in ${ptr}`); return { src, ptr, rule, text: q }; }
      if (rule === "year") { if (!Number.isInteger(v)) throw new Error(`${s.key}: ${ptr} is not a year`); return { src, ptr, rule, text: String(v) }; }
      return { src, ptr, rule, ...(dp !== undefined ? { dp } : {}), text: partText(v, rule, dp) };
    }) });
    const figures: Figure[] = s.figures.map(fig);
    // a file joins the record only once it is in this tree (a waiting test's registration may sit on another branch)
    const files = s.files.filter(([, p]) => existsSync(join(ROOT, p))).map(([role, path]) => ({ role, path }));
    return {
      key: s.key, name: s.name, asked: s.asked, status: s.status, result, figures, ...(s.explain ? { explain: fig(s.explain) } : {}), takeaway: s.takeaway, ...(s.caveat ? { caveat: s.caveat } : {}),
      fixed: anchor(s.fixed, dateText), read: anchor(s.read, dateText),
      ...(s.fixed_note ? { fixed_note: s.fixed_note } : {}), ...(s.read_note ? { read_note: s.read_note } : {}),
      fingerprint: anchor(s.fingerprint, fp), files,
    };
  });
  for (const k of FRESH.keys) if (tests.find((t) => t.key === k)?.result?.text !== FRESH.result) throw new Error(`fresh cases: ${k} is not ${FRESH.result}`);
  const rows = (docs.register as { experiments: { id: string; registration?: string }[] }).experiments;
  const registered: RegisteredTest[] = REGISTERED.map((r) => {
    const i = rows.findIndex((x) => x.id === r.key);
    if (i < 0) throw new Error(`registered: ${r.key} is not in ${SOURCES.register}`);
    const reg = rows[i]!.registration;
    return {
      key: r.key, name: r.name,
      status: anchor(["register", `/experiments/${i}/decision`], (raw) => registeredStatus(raw)) as RegisteredTest["status"],
      registered: anchor(["register", `/experiments/${i}/registered`], dateText)!,
      reason: r.reason,
      files: [["record", SOURCES.register] as const, ...(reg && existsSync(join(ROOT, reg)) ? [["registration", reg] as const] : [])].map(([role, path]) => ({ role, path })),
    };
  });
  return {
    schema_version: "0.1", decision: "D-427",
    about: "Every pre-registered test of the model scored once, passes and fails alike, and the registered tests waiting for data (app/scripts/build-scorecard.ts): each result, figure and date copied from a committed file with its JSON Pointer and rule, checked by the Rules Gate's number check.",
    sources, tests,
    fresh_cases: FRESH,
    registered,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildScorecard();
  writeFileSync(join(ROOT, "app", "public", "bundles", "scorecard.json"), JSON.stringify(doc) + "\n");
  console.log(`wrote app/public/bundles/scorecard.json: ${doc.tests.length} tests`);
}
