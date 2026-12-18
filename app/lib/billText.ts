/**
 * The same-bill check for a pasted bill (upload lane; lead decision on Paul's ruling that a stored bill's figure never
 * stands in for a different bill): a stored Pennsylvania bill's reviewed answer shows for pasted text only when the text,
 * normalized, hashes exactly to that bill's stored text AND the text names that bill's number. Anything else keeps the
 * no-figure rule. Matching settings never count.
 *
 * What: normalizeBillText strips the source files' page and line tags ("p1 l7:"), the official PDF's margin line
 *       numbers and page footers, hyphens at line wraps and inside words, the bill-number and printer's-number phrases
 *       (checked separately), unifies quotes and dashes, lowercases and collapses whitespace. billNumbersIn finds
 *       the House and Senate bill numbers a text names. matchStoredBill hashes the normalized text (SHA-256, Web Crypto)
 *       and looks it up in bundles/pa/bill_texts.json (app/scripts/bill-text-hashes.ts writes it from bills/sources).
 *       Reader lane 2: the printed text alone (no bill number in it) matches too; a text naming only another bill does not.
 * Inputs/outputs: strings in, plain values out; the text never leaves the browser (hashing is local).
 */
export interface StoredBillText { policy: string; number: string; pn: string; source: string; sha256: string;
  /** the session the printing belongs to ("2025 to 2026"): a printer's number is unique within a session only */
  session?: string;
  /** Paul's ruling (bills/rules status.outcome): "died at the end of the 2025 to 2026 session; analyzed as a proposal" */
  outcome: string | null;
  /** r7fix: the first 16 hex digits of the SHA-256 of each normalized sentence of the printing (nearStoredBill) */
  sentences?: string[] }
export interface BillTextsFile { about: string; normalization: string; bills: StoredBillText[] }

const NUMBER_PHRASE = /\b(?:house|senate)\s+bill\s+(?:no\.?\s*|number\s+)?(\d{1,5})\b|\b([hs])\.?\s?b\.?\s?(?:no\.?\s*)?(\d{1,5})\b/gi;
const PN_PHRASE = /\bprinter'?s\s+(?:no\.?|number)\s*\d{1,5}\b|\bp\.?\s?n\.?\s?\d{1,5}\b/gi;

/** "HB 2186", "SB 1346": every House or Senate bill number the text names, in order, without repeats. */
export function billNumbersIn(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(NUMBER_PHRASE)) {
    const house = m[1] ? /^house/i.test(m[0]) : m[2]!.toLowerCase() === "h";
    const n = `${house ? "HB" : "SB"} ${Number(m[1] ?? m[3])}`;
    if (!out.includes(n)) out.push(n);
  }
  return out;
}

/**
 * Printing markup that is not wording: the margin arrows the Legislature prints beside an amended line ("<--"), and
 * empty brackets left where struck words were dropped. The bill's own words are never touched.
 */
export const PRINT_MARKUP = /<-+|-+>|\[\s*\]/g;
/** The printer's numbers a text names ("Printer's No. 3373", "PN 3373"), as digits, in order, without repeats. */
export function printersNumbersIn(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(PN_PHRASE)) { const n = String(Number(/\d{1,5}/.exec(m[0])![0])); if (!out.includes(n)) out.push(n); }
  return out;
}
/** The session years a text names ("Session of 2025"): none when it names no session. */
export const sessionYearsIn = (text: string): number[] => [...text.matchAll(/\bsession\s+of\s+(\d{4})\b/gi)].map((m) => Number(m[1]));

/** The official PDF's page footer ("20250HB2186PN3373 - 3 -"): formatting, not wording. */
const PDF_FOOTER = /\b\d{5}[HS]B\d{1,5}PN\d{1,5}\s*-\s*\d+\s*-/g;
/**
 * The PDF's margin line numbers: a leading 1 or 2 digit number counts only where it continues the margin's run (the
 * line after n is n + 1, a new page restarts at 1), and only when the text has at least five such lines. A number in the
 * middle of a sentence, or a leading number that breaks the run, is wording and stays.
 */
export function stripMarginNumbers(lines: string[]): string[] {
  const lead = /^\s*(\d{1,2})(?=\s|$)\s?/;
  const out = [...lines];
  const hits: number[] = [];
  let expected = 1;
  lines.forEach((l, i) => {
    const m = lead.exec(l);
    if (!m) return;
    const n = Number(m[1]);
    if (n === expected || n === 1) { hits.push(i); expected = n + 1; }
  });
  if (hits.length < 5) return out;
  for (const i of hits) out[i] = out[i]!.replace(lead, "");
  return out;
}

export function normalizeBillText(text: string): string {
  return keepCase(text).toLowerCase();
}
/** normalizeBillText before lowercasing (lowercasing last gives the same result): the form a differing sentence is quoted in. */
function keepCase(text: string, quote = false): string {
  const lines = text.normalize("NFKC").replace(/\r/g, "").split("\n")
    .map((l) => l.replace(/^\s*p\d+\s+l\d+:\s?/, "").replace(PDF_FOOTER, " ").replace(PRINT_MARKUP, " "));
  return stripMarginNumbers(lines).join("\n")
    // a word broken at a line wrap ("dwell-" then "ing"), then any hyphen inside a word: formatting, not wording
    .replace(/(\p{L})-[ \t]*\n\s*(\p{L})/gu, quote ? "$1-$2" : "$1$2")
    .replace(/(\p{L})-(\p{L})/gu, quote ? "$1-$2" : "$1$2")
    .replace(NUMBER_PHRASE, " ")
    .replace(PN_PHRASE, " ")
    .replace(/[‘’]/g, "'").replace(/[“”]/g, "\"").replace(/[‐-―]/g, "-")
    .replace(/\s+/g, " ")
    // reader lane 2: a space before punctuation ("6303 . Application") and the punctuation a removed number phrase leaves at
    // the start ("HB 2186, Printer's No. 3373" then the text) are spacing, not wording
    .replace(/\s+([,.;:])/g, "$1")
    .replace(/^[\s,.;:]+/, "")
    .trim();
}

export async function sha256Hex(s: string): Promise<string> {
  const d = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * The stored bill this text is, or null (reader lane 2): the normalized text's hash must match the reviewed printing's
 * exactly, and the text must not name a different bill instead (a text that names no bill number at all, such as the
 * printed text in bills/sources, is that bill's own text; one that names only another bill's number is not).
 */
export async function matchStoredBill(text: string, f: BillTextsFile | null): Promise<StoredBillText | null> {
  if (!f || !text.trim()) return null;
  const h = await sha256Hex(normalizeBillText(text));
  const hit = f.bills.find((b) => b.sha256 === h);
  if (!hit) return null;
  const named = billNumbersIn(text);
  return named.length === 0 || named.includes(hit.number) ? hit : null;
}
/**
 * A reviewed bill this text names without being its reviewed printing word for word: by its number, and by the printer's
 * number when the text gives one (then it must be the reviewed printing's, in its session). Used to say plainly that
 * Glassbox reviewed that bill and that this text differs from it; never to show that bill's figure for this text.
 */
export function namedStoredBill(text: string, f: BillTextsFile | null): { bill: StoredBillText; printing: boolean } | null {
  if (!f) return null;
  const named = billNumbersIn(text);
  const bill = f.bills.find((b) => named.includes(b.number));
  if (!bill) return null;
  const pns = printersNumbersIn(text);
  const years = sessionYearsIn(text);
  const inSession = years.length === 0 || years.some((y) => (bill.session ?? "").includes(String(y)));
  return { bill, printing: pns.includes(bill.pn) && inSession };
}

/**
 * r7fix (judging panel round 7): a text pasted without its bill number and without a bill chosen on the page is still
 * weighed against the reviewed bill it is a near copy of. Sentences are the normalized text split after a full stop or
 * semicolon; bill_texts.json holds a short hash of each reviewed printing's sentences (no bill text is copied into the
 * app). A text is a near copy when it holds at least NEAR_SHARE of a reviewed printing's distinct sentences.
 */
export const NEAR_SHARE = 0.85;
const sentencesOf = (t: string): string[] => t.split(/(?<=[.;])\s+/).map((x) => x.trim()).filter((x) => /\p{L}/u.test(x));
/** The hash bill_texts.json stores for one normalized sentence: the first 16 hex digits of its SHA-256. */
export const sentenceKey = async (s: string): Promise<string> => (await sha256Hex(s.toLowerCase())).slice(0, 16);
/** The normalized sentences of a text, each with its key and its wording before lowercasing (for quoting). */
export const sentenceTexts = (text: string): string[] => sentencesOf(keepCase(text));
/** Each sentence's key, and its wording for quoting: before lowercasing, with the bill's own hyphens kept. */
export async function sentenceKeys(text: string): Promise<{ key: string; text: string }[]> {
  const shown = sentencesOf(keepCase(text, true));
  return Promise.all(sentenceTexts(text).map(async (t, i) => ({ key: await sentenceKey(t), text: shown[i] ?? t })));
}
export interface NearBill { bill: StoredBillText; found: number; total: number; differing: string[] }
/**
 * The reviewed printing this text is a near copy of, or null: the one whose distinct sentences it holds the largest
 * share of, at least NEAR_SHARE; never one whose number the text does not name when it names another bill instead.
 * differing: the text's own sentences that are not in that printing, as written (before lowercasing).
 */
export async function nearStoredBill(text: string, f: BillTextsFile | null): Promise<NearBill | null> {
  if (!f || !text.trim()) return null;
  const mine = await sentenceKeys(text);
  const keys = new Set(mine.map((m) => m.key));
  const named = billNumbersIn(text);
  let best: NearBill | null = null;
  for (const b of f.bills) {
    if (!b.sentences?.length || (named.length > 0 && !named.includes(b.number))) continue;
    const theirs = new Set(b.sentences);
    const found = [...theirs].filter((k) => keys.has(k)).length;
    if (found / theirs.size < NEAR_SHARE || (best && found / theirs.size <= best.found / best.total)) continue;
    best = { bill: b, found, total: theirs.size, differing: mine.filter((m) => !theirs.has(m.key)).map((m) => m.text) };
  }
  return best;
}
/** Said above a near copy of a reviewed printing that names no bill number. */
export const nearBillLine = (n: NearBill): string =>
  `This text holds ${n.found} of the ${n.total} sentences of ${n.bill.number} as reviewed by Glassbox (Printer's No. ${n.bill.pn}), but it is not that printing word for word, so what follows is the written rules' reading of this text. The line above its figure says where it differs from ${n.bill.number} as reviewed.`;
/**
 * The line above both figures when a near copy's settings are the same as the reviewed bill's but its wording is not:
 * each sentence of the text that is not in the reviewed printing, quoted, then both figures.
 */
export const wordingDiffLine = (name: string, differing: string[], mine: string | null, reviewed: string | null, cardBelow = true): string =>
  `Differs from ${name} as reviewed on: the wording of ${differing.length === 1 ? "one sentence" : `${differing.length} sentences`} (${differing.map((d) => `"${d}"`).join("; ")}). The settings read from this text are the same as ${name}'s as encoded.`
  + (mine && reviewed ? ` This text: ${mine}; the bill as reviewed: ${reviewed}.` : "")
  + (cardBelow ? ` The card and the budget panel further down describe ${name} as reviewed, not this text.` : "");

/** Said above a reviewed bill's own text: it matches the printing Glassbox reviewed, and the figure is that bill's own. */
export const sameBillLine = (b: Pick<StoredBillText, "number" | "pn" | "session">): string =>
  `This text matches ${b.number} as reviewed by Glassbox (Printer's No. ${b.pn}${b.session ? `, ${b.session} session` : ""}), word for word. The figure is ${b.number}'s own published figure, the same as its answer card.`;
/** Said above a text that names a reviewed bill but is not its reviewed printing word for word. */
export const namedBillLine = (b: Pick<StoredBillText, "number" | "pn">, printing: boolean): string =>
  `This text names ${b.number}${printing ? `, Printer's No. ${b.pn}` : ""}, which Glassbox reviewed, but it is not that printing word for word, so what follows is the written rules' reading of this text. Where its settings differ from ${b.number} as reviewed, the line above its figure says where.`;

/** The bill's outcome line, exactly as Paul ruled; a dead bill is never called pending. */
export const outcomeLine = (b: StoredBillText): string | null => (b.outcome ? `${b.number} ${b.outcome}.` : null);
