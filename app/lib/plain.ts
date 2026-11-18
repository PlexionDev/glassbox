/**
 * Plain words on screen, codes in the sources view (Phase F staffer readability).
 *
 * What: plainCodes() turns a sentence written for the record (decision and experiment numbers such as D-287 or E-181,
 *       the Rules Gate's R14, "freeze-3", "L0 to L8", "Part A") into plain words for the screen; codesIn() lists the
 *       codes a sentence used, and CODE_GLOSSARY says what each one is, so the sources view keeps them. Nothing about a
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
export const CODE_GLOSSARY: Record<string, string> = {
  "D-083": "rule for scoring blind tests",
  "D-168": "the baseline's cycle bias",
  "D-169": "the economy choice (typical, expansion, downturn)",
  "D-173": "the downturn stress path for ADU, missing-middle and transit-area effects",
  "D-174": "rules for odds and confidence labels",
  "D-181": "district split",
  "D-223": "missing-middle caution beside the headline",
  "D-228": "held alternative estimate",
  "D-271": "odds only where the method is back-tested",
  "D-285": "approved calibration card",
  "D-287": "missing-middle Census-basis sensitivity note",
  "D-292": "approved shared-lot accounting",
  "D-318": "yearly figures from the simulated futures",
  "D-319": "the next-version eligible-lot stack",
  "D-320": "workspace yearly figures and next-version funnel",
  "D-334": "eligible-lot stack test deferred",
  "D-347": "missing-middle uptake refit stopped",
  "D-349": "map and scoping",
  "D-350": "levers and results (this phase)",
  "D-354": "fiscal effects by level of government (data and calculation)",
  "D-355": "fiscal method fixes after the first public-finance review",
  "D-356": "fiscal method fixes after the second public-finance review",
  "D-357": "the public budgets panel and output sections",
  "D-359": "the If the market turns panel (economies side by side, market conditions now)",
  "E-043": "recession stress path",
  "E-074": "missing-middle re-tuned alternative",
  "E-134": "economy choice",
  "E-135": "downturn stress label",
  "E-181": "districts split by where homes were built",
  "E-185": "eligible-lot stack test (not scored)",
  "E-191": "missing-middle uptake refit (stopped)",
  R14: "the Rules Gate's number check",
};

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
