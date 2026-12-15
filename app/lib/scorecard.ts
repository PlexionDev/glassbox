/**
 * Test record (D-427): every pre-registered test of the model that has been scored once, passes and fails alike, plus
 * the registered tests still waiting for their data. Contract for app/public/bundles/scorecard.json
 * (app/scripts/build-scorecard.ts) and the helpers that put it on screen.
 *
 * What: each test carries its plain name, the question it asked, the result (read from the committed result file and
 *       mapped to Pass, Fail or Not enough evidence by `resultOf`), its key figures, a one-line takeaway, the dates the
 *       forecast was fixed and the answer was read, and the repository paths of its result and registration files.
 *       Every figure, result and date names its source file (with the file's SHA-256) and JSON Pointer; the Rules
 *       Gate's number check (tools/brief_check.py scorecard_problems) re-reads each one and fails on any difference.
 *       Nothing here is computed from a model run.
 * Inputs/outputs: plain JSON values; no I/O.
 */

export type Shown = "Pass" | "Fail" | "Not enough evidence";
export type PartRule = "int" | "pct" | "dp2" | "quote" | "bool" | "year";
/** One anchored value: the text shown, the source key, the JSON Pointer and the rule that ties the text to the value. */
export interface Part { src: string; ptr: string; rule: PartRule; dp?: number; text: string }
/** A key figure: a label (fixed copy, no figures) and a template whose {0}, {1}, ... are filled with its parts' text. */
export interface Figure { label: string; template: string; parts: Part[] }
export interface Anchor { src: string; ptr: string; raw: unknown; text: string }
export interface ScoreFile { role: "result" | "registration" | "record" | "forecast"; path: string }
export interface ScoreTest {
  key: string;
  name: string;
  asked: string;
  status: "scored" | "waiting";
  result: (Anchor & { text: Shown }) | null;
  figures: Figure[];
  /** Why the result came out as it did, in plain words with anchored figures (optional). */
  explain?: Figure;
  takeaway: string;
  caveat?: string;
  fixed: Anchor | null;
  read: Anchor | null;
  /** Shown when a record holds no date (fixed copy, no figures). */
  fixed_note?: string;
  read_note?: string;
  fingerprint: Anchor | null;
  files: ScoreFile[];
}
/**
 * D-429: a test written down in advance that has no score: still waiting on something it needs, or retired without one.
 * Its status and registration date are anchored to its row in the experiments register; the reason is fixed copy with
 * no figures.
 */
export interface RegisteredTest {
  key: string;
  name: string;
  status: Anchor & { text: RegisteredStatus };
  registered: Anchor;
  reason: string;
  files: ScoreFile[];
}
export type RegisteredStatus = "Registered, not yet scored" | "Retired, never scored" | "Closed, never scored";
/** The status shown for a register row's decision word. */
export function registeredStatus(raw: unknown): RegisteredStatus {
  const s = String(raw ?? "").trim().toLowerCase();
  if (s === "pending") return "Registered, not yet scored";
  if (s.startsWith("retired unscored")) return "Retired, never scored";
  if (s.startsWith("closed unscored")) return "Closed, never scored";
  throw new Error(`scorecard: ${JSON.stringify(raw)} is not an unscored decision`);
}
export interface ScorecardFile {
  schema_version: string; decision: string; about: string;
  sources: Record<string, { path: string; sha256: string }>;
  tests: ScoreTest[];
  /** D-429: registered tests with no score (absent in files built before it). */
  registered?: RegisteredTest[];
  /** A line about the fresh reform cases (blind city cases scored once); `keys` are the tests it rests on, each checked to carry `result`. */
  fresh_cases: { keys: string[]; result: Shown; text: string };
}

/** The result shown for a stored verdict: the same three words for every test, whatever the record's own wording. */
export function resultOf(raw: unknown): Shown {
  if (raw === true) return "Pass";
  if (raw === false) return "Fail";
  const s = String(raw ?? "").trim().toLowerCase();
  if (s.startsWith("pass")) return "Pass";
  if (s.startsWith("fail")) return "Fail";
  if (s.startsWith("insufficient evidence") || s.startsWith("too few")) return "Not enough evidence";
  throw new Error(`scorecard: no result word for ${JSON.stringify(raw)}`);
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** The first calendar date stored in a string, in words ("November 7, 2026"). */
export function dateText(raw: unknown): string {
  const m = /(\d{4})-(\d{2})-(\d{2})/.exec(String(raw ?? ""));
  if (!m) throw new Error(`scorecard: no date in ${JSON.stringify(raw)}`);
  return `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}`;
}

/** The text a part shows for its stored value under its rule. */
export function partText(v: unknown, rule: PartRule, dp = 0): string {
  if (rule === "bool") { if (typeof v !== "boolean") throw new Error("scorecard: bool rule on a non-boolean"); return v ? "Yes" : "No"; }
  if (typeof v !== "number") throw new Error(`scorecard: ${rule} rule on a non-number`);
  if (rule === "int") return Math.round(v).toLocaleString("en-US");
  if (rule === "dp2") return v.toFixed(2);
  if (rule === "year") return String(v);
  if (rule === "pct") return `${(100 * v).toFixed(dp)}%`;
  throw new Error(`scorecard: rule ${rule} needs the stored string`);
}

/** A figure's shown line: its template filled with its parts. */
export function figureText(f: Figure): string {
  return f.template.replace(/\{(\d+)\}/g, (_, i: string) => f.parts[Number(i)]!.text);
}

export function parseScorecard(x: unknown): ScorecardFile {
  const d = x as ScorecardFile;
  if (!d || typeof d !== "object" || d.schema_version?.split(".")[0] !== "0" || !Array.isArray(d.tests) || !d.sources) throw new Error("scorecard.json: not a test record file (schema 0.x)");
  return d;
}

/** Counts of each result among the scored tests, and the number waiting. */
export function tally(f: ScorecardFile): Record<Shown, number> & { waiting: number; scored: number } {
  const t = { Pass: 0, Fail: 0, "Not enough evidence": 0, waiting: 0, scored: 0 };
  for (const x of f.tests) {
    if (x.status === "waiting" || !x.result) { t.waiting++; continue; }
    t.scored++; t[x.result.text]++;
  }
  return t;
}

export const FILE_LABEL: Record<ScoreFile["role"], string> = {
  result: "Result", registration: "Registration (written before scoring)", record: "Published record", forecast: "Forecast, fixed before scoring",
};
/** demofix: a file's paths carry internal test numbers, so the screen shows plain words; the path is the link target and the copy button's text. */
export const FILE_LINK_TEXT = "open the file in the code repository";
export const FILE_COPY_TEXT = "Copy file path";
/** What "Check it yourself" shows for a file: plain words only, never the path. */
export const fileShown = (x: ScoreFile): string => `${FILE_LABEL[x.role]}: ${FILE_LINK_TEXT}`;
