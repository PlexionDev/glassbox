/**
 * The same-bill check for a pasted bill (upload lane; lead decision on Paul's ruling that a stored bill's figure never
 * stands in for a different bill): a stored Pennsylvania bill's reviewed answer shows for pasted text only when the text,
 * normalized, hashes exactly to that bill's stored text AND the text names that bill's number. Anything else keeps the
 * no-figure rule. Matching settings never count.
 *
 * What: normalizeBillText strips the source files' page and line tags ("p1 l7:"), the bill-number and printer's-number
 *       phrases (checked separately), unifies quotes and dashes, lowercases and collapses whitespace. billNumbersIn finds
 *       the House and Senate bill numbers a text names. matchStoredBill hashes the normalized text (SHA-256, Web Crypto)
 *       and looks it up in bundles/pa/bill_texts.json (app/scripts/bill-text-hashes.ts writes it from bills/sources).
 * Inputs/outputs: strings in, plain values out; the text never leaves the browser (hashing is local).
 */
export interface StoredBillText { policy: string; number: string; pn: string; source: string; sha256: string }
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

export function normalizeBillText(text: string): string {
  return text.normalize("NFKC")
    .replace(/\bp\d+\s+l\d+:\s?/g, " ")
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
