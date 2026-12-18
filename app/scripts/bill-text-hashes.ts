/**
 * Writes app/public/bundles/pa/bill_texts.json: for each Pennsylvania bill Glassbox encoded and reviewed, the SHA-256 of
 * its stored text (bills/sources) after app/lib/billText.ts normalizeBillText, so the upload can tell the bill's own text
 * from anything else (upload lane). Hashes only: no bill text is copied into the app. No network.
 * Run: node app/scripts/bill-text-hashes.ts [--check]
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parse } from "yaml";
import { normalizeBillText, sentenceTexts } from "../lib/billText.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const BILLS: [string, string, string, string][] = [
  ["hb2186", "HB 2186", "3373", "bills/sources/HB2186_PN3373.txt"],
  ["sb1346", "SB 1346", "1747", "bills/sources/SB1346_PN1747.txt"],
  ["hb2185", "HB 2185", "2841", "bills/sources/HB2185_PN2841.txt"],
  ["hb2155", "HB 2155", "2789", "bills/sources/HB2155_PN2789.txt"],
];
const out = {
  about: "SHA-256 of each reviewed Pennsylvania bill's text after normalization (app/scripts/bill-text-hashes.ts). A pasted text shows that bill's reviewed answer only when its normalized hash matches and it names no other bill's number instead. sentences: the first 16 hex digits of the SHA-256 of each normalized sentence, so a near copy is weighed against the bill it copies.",
  normalization: "app/lib/billText.ts normalizeBillText: page and line tags, the PDF's margin line numbers, page footers and margin arrows, hyphens at line wraps and inside words, bill and printer's number phrases removed; quotes and dashes unified; lowercased; whitespace collapsed, with no space before punctuation",
  bills: BILLS.map(([policy, number, pn, source]) => {
    const status = (parse(readFileSync(join(ROOT, "bills", "rules", `${policy}.yaml`), "utf8")) as { status?: { outcome?: string; source_url?: string } }).status;
    // the session the printing belongs to, from the official record's address (".../bills/2025/hb2186": the 2025 to 2026 session)
    const y = Number(/\/bills\/(\d{4})\//.exec(status?.source_url ?? "")?.[1] ?? Number.NaN);
    return { policy, number, pn, source, sha256: createHash("sha256").update(normalizeBillText(readFileSync(join(ROOT, source), "utf8"))).digest("hex"),
      ...(Number.isFinite(y) ? { session: `${y} to ${y + 1}` } : {}),
      // Paul's ruling: the bill's outcome in his exact words, from its rules file (bills/rules/<bill>.yaml status.outcome)
      outcome: status?.outcome ?? null,
      // r7fix: a short hash of each normalized sentence, so a near copy pasted without its bill number is still recognized
      sentences: [...new Set(sentenceTexts(readFileSync(join(ROOT, source), "utf8")).map((t) => createHash("sha256").update(t.toLowerCase()).digest("hex").slice(0, 16)))] };
  }),
};
const path = join(ROOT, "app", "public", "bundles", "pa", "bill_texts.json");
const text = JSON.stringify(out, null, 1) + "\n";
if (process.argv.includes("--check")) {
  if (readFileSync(path, "utf8") !== text) { console.error("bill_texts.json is stale; run node app/scripts/bill-text-hashes.ts"); process.exit(1); }
  console.log("bill_texts.json matches bills/sources");
} else { writeFileSync(path, text); console.log(`wrote ${path}`); }
