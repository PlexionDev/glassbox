/**
 * Plain words on screen, codes in the sources view (Phase F staffer readability).
 *
 * What: plainCodes() turns a sentence written for the record (decision and experiment numbers such as D-287 or E-181,
 *       the Rules Gate's R14, "freeze-3", "L0 to L8", "Part A") into plain words for the screen; codesIn() lists the
 *       codes a sentence used, and RECORD_NAMES names the record each points to, so the sources view shows that name. Nothing about a
 *       number changes: digits that are figures are left alone (a code is a letter, a hyphen and two or three digits).
 *       En and em dashes become "to" between figures and a comma elsewhere (lib/workspace.ts plainText).
 * Inputs/outputs: strings; no I/O.
 */
import { plainText } from "./workspace.ts";

/**
 * Internal planning references (D-432): the win plan's item numbers (N4, W8a, K12), its work phases ("Phase B"), and
 * lane or branch names (f5/polish). None of them means anything to a reader; the screen never shows them.
 */
export const PLANNING = /\bwin plan\b|\b[NWK]\d{1,2}[a-z]?\b|\bPhase [A-Z]\b|\bf\d\/[a-z][\w-]*|\bpermit-f\d\w*/;
const PLANNING_G = new RegExp(PLANNING.source, "g");

/** stripPlanning on every string of a bundle (the builders call it before they write; identifiers carry no planning reference). */
export function stripPlanningDeep<T>(x: T): T {
  if (typeof x === "string") return stripPlanning(x) as T;
  if (Array.isArray(x)) return x.map(stripPlanningDeep) as T;
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, stripPlanningDeep(v)])) as T;
  return x;
}

/** Plain words in place of the planning references, then the references themselves removed. Nothing else changes. */
export function stripPlanning(s: string): string {
  if (!PLANNING.test(s)) return s;
  let t = s
    .replace(/\bno study in K12, or found in the W1 search, estimates\b/g, "no study we reviewed estimates")
    .replace(/\bno study in K12 estimates\b/g, "no study we reviewed estimates")
    .replace(/\blocally in K12\b/g, "locally in the studies reviewed")
    .replace(/\bwin plan\s+[NWK]\d{1,2}[a-z]?(?:\s+shown)?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?(?:\s+shown)?)*/g, "")
    .replace(/\bon the Phase [A-Z] live path\b/g, "on the live path")
    .replace(/\s*\(Phase [A-Z]\)/g, "")
    .replace(/[,;]?\s*\bPhase [A-Z]\b/g, "")
    .replace(/\s*\(\s*[NWK]\d{1,2}[a-z]?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?)*\s*\)/g, "")
    .replace(PLANNING_G, "");
  for (let i = 0; i < 2; i++) {
    t = t.replace(/\(\s*[,;:]*\s*\)/g, "").replace(/\(\s*[,;]\s*/g, "(").replace(/\s*[,;]\s*\)/g, ")")
      .replace(/\s+([,;:.])/g, "$1").replace(/ {2,}/g, " ");
  }
  return t.trim();
}

const CODE = /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b/g;
/**
 * D-433: each decision, experiment or test code a sources view meets, as the plain name of the record it points to
 * (written from that record's row in docs/DECISIONS.md or validation/experiments.json, rendered as docs/EXPERIMENTS.md;
 * tests/app/no-codes-on-screen.test.ts checks that every code the shipped bundles and screens carry has a name here and
 * that its record exists). The bundles keep the codes verbatim; the screen shows these names instead.
 */
type RecordKind = "decision record" | "experiment record" | "test record" | "rule";
const DEC = "docs/DECISIONS.md", EXP = "docs/EXPERIMENTS.md";
const d = (name: string) => ({ kind: "decision record" as RecordKind, name, file: DEC });
const e = (name: string) => ({ kind: "experiment record" as RecordKind, name, file: EXP });
const t = (name: string, file = EXP) => ({ kind: "test record" as RecordKind, name, file });
export const RECORD_NAMES: Record<string, { kind: RecordKind; name: string; file: string }> = {
  "D-043": d("eligible-lot count, first version scope"),
  "D-045": d("missing middle counts only lots zoned for single-family homes alone"),
  "D-048": d("demand layer: the share of new homes the market absorbs"),
  "D-076": d("ADU types: the detached benchmark and an all-types variant"),
  "D-081": d("state legislative districts for every state"),
  "D-083": d("rule for scoring blind tests"),
  "D-084": d("the inconclusive rule for effect estimates"),
  "D-092": d("Pennsylvania bills encoded clause by clause"),
  "D-093": d("bill inputs: municipal exclusions and market parking"),
  "D-099": d("Portland retrocast, scored once"),
  "D-102": d("sealing filter for the Portland and Austin cases"),
  "D-126": d("single-stair lever: the cost channel only"),
  "D-150": d("baseline centring correction"),
  "D-157": d("the no-inspection rule (since lifted)"),
  "D-168": d("cycle-signal series stopped before the freeze"),
  "D-169": d("the economy choice (typical, expansion, downturn)"),
  "D-173": d("the downturn stress path for ADU, missing-middle and transit-area effects"),
  "D-174": d("rules for odds and confidence labels"),
  "D-175": d("HB 2186 run with every ADU type it allows"),
  "D-181": d("monthly permits as a state drift, rejected"),
  "D-193": d("market sentiment data"),
  "D-205": d("homes added by House and Senate district"),
  "D-223": d("missing-middle caution beside the headline"),
  "D-228": d("fixes before the freeze, including the held alternative estimate"),
  "D-229": d("fixes before the model freeze"),
  "D-232": d("Spokane figures kept sealed until scored"),
  "D-237": d("the Five Lenses"),
  "D-241": d("transit data, blank outputs and district range uncertainty"),
  "D-246": d("market balance measure"),
  "D-258": d("nothing made public without a written request"),
  "D-269": d("district split by where homes were built, registered"),
  "D-271": d("display fixes before the freeze, including odds only for back-tested results"),
  "D-276": d("starter-bill floor clause"),
  "D-285": d("approved calibration card"),
  "D-287": d("missing-middle Census-basis sensitivity note"),
  "D-288": d("shared-lot rules for combined results"),
  "D-291": d("knowledge-base plans"),
  "D-292": d("approved shared-lot accounting"),
  "D-318": d("yearly figures from the simulated futures"),
  "D-319": d("the next-version eligible-lot stack"),
  "D-320": d("workspace yearly figures and next-version funnel"),
  "D-332": d("fourth model freeze scored once: not adopted"),
  "D-334": d("three rulings, including the eligible-lot stack test deferred"),
  "D-336": d("range layer adopted for ranges only"),
  "D-337": d("2026 permits check registered"),
  "D-339": d("2026 permits check: earlier exposure accepted"),
  "D-341": d("range layer narrowed to county ranges"),
  "D-345": d("county ranges back on one range model"),
  "D-346": d("missing-middle uptake refit run on development data"),
  "D-347": d("missing-middle uptake refit stopped"),
  "D-349": d("map and scoping"),
  "D-350": d("levers and results"),
  "D-352": d("district report and other generated documents"),
  "D-353": d("Indiana, Kansas and Oklahoma added"),
  "D-354": d("fiscal effects by level of government (data and calculation)"),
  "D-355": d("fiscal method fixes after the first public-finance review"),
  "D-356": d("fiscal method fixes after the second public-finance review"),
  "D-357": d("the public budgets panel and output sections"),
  "D-359": d("the If the market turns panel (economies side by side, market conditions now)"),
  "D-360": d("display text beside answers, ranges and reach"),
  "D-361": d("charts and generated documents"),
  "D-362": d("accuracy record and reproducibility records"),
  "D-364": d("accuracy panel fixes"),
  "D-366": d("no en or em dashes on screen"),
  "D-367": d("combined pending bills"),
  "D-371": d("release checks for generated documents"),
  "D-373": d("lever evidence register"),
  "D-383": d("parking per home lever"),
  "D-385": d("by-right approval and design standards levers"),
  "D-387": d("levers wired into the model and the app"),
  "D-388": d("local opt-out lever"),
  "D-391": d("homes the bill allows and homes that fit, by area"),
  "D-392": d("the funnel display"),
  "D-395": d("funnel data in the build"),
  "D-396": d("lever review fixes"),
  "D-397": d("the Five Lenses for every area"),
  "D-398": d("lot-room check on fresh Minnesota counties, scored once: passed"),
  "D-400": d("lever review"),
  "D-401": d("county permit office rows in the Pencils measure"),
  "D-402": d("public budgets by House and Senate district"),
  "D-404": d("New Hampshire public budget inputs"),
  "D-405": d("current model version regeneration, model side"),
  "D-410": d("Five Lenses number format"),
  "D-414": d("the Five Lenses at lever settings"),
  "D-416": d("public budgets for Oklahoma and New Hampshire"),
  "D-417": d("public budgets, second round"),
  "D-427": d("test record page"),
  "D-428": d("records brought up to the current model version"),
  "D-429": d("display fixes from the review panel"),
  "D-431": d("held re-tuned missing-middle alternative rerun"),
  "D-432": d("plain words on screen"),
  "D-433": d("national map and plain record names"),
  "D-441": d("ranges widened where back-tests that ran into a bust found them too narrow"),
  "E-043": e("recession stress path"),
  "E-053": e("ADU other-types variant"),
  "E-054": e("detached ADU benchmark refit"),
  "E-055": e("why a city's combined median exceeds its parts"),
  "E-058": e("baseline back-test, corrected"),
  "E-074": e("missing-middle re-tuned alternative"),
  "E-080": e("permit shot clocks lever"),
  "E-082": e("permit-duration spread"),
  "E-083": e("SB 1346 permit clock for ADUs"),
  "E-084": e("Kansas deemed-approval clause"),
  "E-086": e("single-stair buildings lever"),
  "E-094": e("long-range household growth context"),
  "E-100": e("ADU transfer factor by state and county type"),
  "E-101": e("fees per new home"),
  "E-106": t("California ADU year-to-year term, waiting"),
  "E-108b": e("baseline bias over the housing cycle"),
  "E-134": e("economy choice"),
  "E-135": e("downturn stress label"),
  "E-136": e("county property-tax rates and insurance in the pencil test"),
  "E-172": e("district range uncertainty, not adopted"),
  "E-181": e("districts split by where homes were built"),
  "E-182": t("Raleigh, scored once", DEC),
  "E-183": t("Grand Rapids, scored once", DEC),
  "E-184": t("builder economics rebuild check, retired unscored"),
  "E-185": e("eligible-lot stack test (not scored)"),
  "E-186": t("hybrid parcel approach check, waiting"),
  "E-188": t("fourth model freeze, scored once"),
  "E-189": t("2026 county permits check, scored once"),
  "E-191": e("missing-middle uptake refit (stopped)"),
  "E-192": t("lot-room check on fresh Minnesota counties, scored once"),
  "E-193": t("Pencils check, waiting"),
  "E-194": t("Market lens balance against later rent growth, scored once"),
  "E-196": t("Spokane, scored once"),
  "E-197": t("October 2026 permits check, waiting", DEC),
  "E-200": t("range widening calibrated on past back-tests, October 2026 check waiting", DEC),
  R13: { kind: "rule", name: "the Rules Gate's privacy keyword check", file: "RULES-GATE.md" },
  R14: { kind: "rule", name: "the Rules Gate's number check", file: "RULES-GATE.md" },
  R16: { kind: "rule", name: "the Rules Gate's document length limits", file: "RULES-GATE.md" },
  R19: { kind: "rule", name: "the Rules Gate's copy guide", file: "RULES-GATE.md" },
};

/** "test record: Spokane, scored once (docs/EXPERIMENTS.md)": the record a code points to, with its file. */
export function recordLabel(code: string): string {
  const r = RECORD_NAMES[code];
  if (r) return `${r.kind}: ${r.name} (${r.file})`;
  return code.startsWith("E-") ? `an experiment record (${EXP})` : code.startsWith("R") ? "a Rules Gate rule (RULES-GATE.md)" : `a decision record (${DEC})`;
}

/** A source line for the screen: each code replaced by its record's plain name; the file paths and everything else unchanged. */
export function namedCodes(s: string): string;
export function namedCodes(s: string | null | undefined): string | undefined;
export function namedCodes(s: string | null | undefined): string | undefined {
  return s == null ? undefined : s.replace(CODE, (c) => `[${recordLabel(c)}]`);
}

export function codesIn(s: string): string[] {
  return [...new Set(s.match(CODE) ?? [])];
}

export function plainCodes(s: string): string {
  let t = stripPlanning(plainText(s))
    .replace(/\(E-181 location basis\)/g, "(by where homes were built)")
    .replace(/the E-181 location basis/g, "where homes were built")
    // D-429: freeze-3 is an earlier frozen version, not the current one (lib/freeze.ts names the current one)
    .replace(/\bmodel-freeze-3\b/g, "the third model freeze")
    .replace(/\bfreeze-3's\b/g, "the third model freeze's")
    .replace(/\bmodel freeze 3\b/gi, "the third model freeze")
    .replace(/\bfreeze-3\b/g, "the third model freeze")
    .replace(/\bL0 to L8\b/g, "the nine steps")
    .replace(/\bL8\b/g, "the last step")
    .replace(/\bL([0-7])\b/g, "step $1")
    .replace(/\bPart A\b/g, "the eligible-lot study")
    .replace(/\s*\([^()]*\b[\w/.-]+\.(?:json|md|py|ts|yaml)\b[^()]*\)/g, "")
    .replace(/\s*\(PIT [0-9.]+\)/g, "")
    .replace(/\bPIT [0-9.]+\b/g, "")
    .replace(/\bsee\s+(?=(?:[DE]-\d{2,3}|R1\d)\b)/g, "")
    .replace(CODE, "");
  // tidy what the codes leave behind
  for (let i = 0; i < 3; i++) {
    t = t.replace(/\(\s*(?:and|amendment\s*\d*)?\s*[,;:]*\s*\)/g, "")
      .replace(/\(\s*[,;]\s*/g, "(")
      .replace(/\s*[,;]\s*\)/g, ")")
      .replace(/\(\s+/g, "(").replace(/\s+\)/g, ")")
      .replace(/,\s*,/g, ",").replace(/;\s*;/g, ";")
      .replace(/\s+([,;:.])/g, "$1")
      .replace(/[,;:]+(?=\.|$)/g, "")
      .replace(/ {2,}/g, " ").trim();
  }
  return t.replace(/^\s*[:,;]\s*/, "").trim();
}

/** True when a visible sentence still carries an internal code or planning reference (the browser check and tests use it). */
export function hasCode(s: string): boolean {
  return /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b|\bL[0-8]\b|freeze-3/.test(s) || PLANNING.test(s);
}

/**
 * D-441 (coordinator ruling 1): the plain sentence on how often the state 80% ranges held the real count in back-tests
 * whose windows ran into the 2006 to 2011 downturn, by window and by the state's building pace at the start. `fig` gives
 * each figure's shown text and `share` its value (0 to 1) for the rounded phrase; the state ranges are not widened.
 */
export function stateCoverageText(fig: (id: string) => string, share: (id: string) => number | null): string {
  const s = share("state_fast_y2_6");
  const rough = s === null ? "" : s < 0.4 ? " (less than half the time)" : s <= 0.6 ? " (about half the time)" : s < 0.75 ? " (about two times in three)" : "";
  return `How often the state ranges held the real count: in past back-tests whose five years ran into the 2006 to 2011 downturn, the state 80% range held it ${fig("state_fast_y1_5")} of the time over years one to five and ${fig("state_fast_y2_6")} over years two to six${rough} where the state had been building faster than its long-run pace, and ${fig("state_other_y1_5")} and ${fig("state_other_y2_6")} where it had not. When it missed, the real count was usually below the range. The state ranges are not widened for this: a widening fitted to those back-tests made the ranges too wide on other years, so it was not used.`;
}

