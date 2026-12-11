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
 * Inputs/outputs: strings in, plain values out; the text never leaves the browser (hashing is local).
 */
export interface StoredBillText { policy: string; number: string; pn: string; source: string; sha256: string;
  /** Paul's ruling (bills/rules status.outcome): "died at the end of the 2025 to 2026 session; analyzed as a proposal" */
  outcome: string | null }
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
  const lines = text.normalize("NFKC").replace(/\r/g, "").split("\n")
    .map((l) => l.replace(/^\s*p\d+\s+l\d+:\s?/, "").replace(PDF_FOOTER, " "));
  return stripMarginNumbers(lines).join("\n")
    // a word broken at a line wrap ("dwell-" then "ing"), then any hyphen inside a word: formatting, not wording
    .replace(/(\p{L})-[ \t]*\n\s*(\p{L})/gu, "$1$2")
    .replace(/(\p{L})-(\p{L})/gu, "$1$2")
    .replace(NUMBER_PHRASE, " ")
    .replace(PN_PHRASE, " ")
    .replace(/[‘’]/g, "'").replace(/[“”]/g, "\"").replace(/[‐-―]/g, "-")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

export async function sha256Hex(s: string): Promise<string> {
  const d = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** The stored bill this text is, or null: the normalized text's hash must match exactly and the text must name that bill's number. */
export async function matchStoredBill(text: string, f: BillTextsFile | null): Promise<StoredBillText | null> {
  if (!f || !text.trim()) return null;
  const h = await sha256Hex(normalizeBillText(text));
  const hit = f.bills.find((b) => b.sha256 === h);
  return hit && billNumbersIn(text).includes(hit.number) ? hit : null;
}

export const sameBillLine = (number: string): string => `This is ${number}'s text; this is its reviewed answer.`;
/** The bill's outcome line, exactly as Paul ruled; a dead bill is never called pending. */
export const outcomeLine = (b: StoredBillText): string | null => (b.outcome ? `${b.number} ${b.outcome}.` : null);
