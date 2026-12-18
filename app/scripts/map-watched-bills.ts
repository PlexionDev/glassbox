/**
 * Bills found by the bill watch go through the same written rules as an uploaded bill (D-442; Paul's ruling: one path).
 *
 * What: for every listed bill with no final action and no definition whose printed text the watch read
 *       (bills/watch/<state>.json, text.path, git-ignored), runs app/lib/billMapper.ts mapBill on that text and writes
 *       bills/watch/mapped.json: per bill, the text's SHA-256, the proposals (lever, setting, the quoted words), and the
 *       clauses not modelled (the first 25 and the total), and the sentences the rules did not read (the first 25 and the total). The file records the mapper file's SHA-256, so a change to
 *       the rules shows as stale (python -m bills.watch check). Then `python -m bills.watch app` folds it into the app file.
 *       With --next (f7/record, bills/first_reading.py): the same for the next-session files in bills/watch/next/,
 *       written to bills/watch/next/mapped.json.
 * Run:  node app/scripts/map-watched-bills.ts [--next]   (part of make bill-watch; no network)
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parse } from "yaml";
import { mapBill } from "../lib/billMapper.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const MAPPER = "app/lib/billMapper.ts";
const sha = (s: string | Buffer) => createHash("sha256").update(s).digest("hex");
const KEEP = 25;
const DIR = process.argv.includes("--next") ? join("bills", "watch", "next") : join("bills", "watch");
// A quote that holds a phrase the Rules Gate's R13 keeps out of committed files is left to the official text (null).
const R13 = ((parse(readFileSync(join(ROOT, "tools", "rules", "config.yaml"), "utf8")) as { strategy_patterns: string[] }).strategy_patterns)
  .map((p) => new RegExp(p.replace(/\(\?i\)/g, ""), "i"));
const screened = (q: string | null) => (q && R13.some((r) => r.test(q)) ? null : q);

interface WatchBill { id: string; no_final_action: boolean; encoded: string | null; text?: { verdict: string; path?: string; sha256?: string; printers_number?: string } }
const out: { about: string; mapper: { file: string; sha256: string }; bills: Record<string, Record<string, unknown>> } = {
  about: "Watched bills mapped by the same written rules as an uploaded bill (app/scripts/map-watched-bills.ts, D-442).",
  mapper: { file: MAPPER, sha256: sha(readFileSync(join(ROOT, MAPPER))) },
  bills: {},
};
for (const st of (existsSync(join(ROOT, DIR)) ? readdirSync(join(ROOT, DIR)) : []).filter((f) => /^[a-z]{2}\.json$/.test(f)).map((f) => f.slice(0, 2)).sort()) {
  const p = join(ROOT, DIR, `${st}.json`);
  if (!existsSync(p)) continue;
  const w = JSON.parse(readFileSync(p, "utf8")) as { state: string; bills: WatchBill[] };
  const rows: Record<string, unknown> = {};
  for (const b of w.bills) {
    if (!b.no_final_action || b.encoded || b.text?.verdict !== "read" || !b.text.path) continue;
    const text = readFileSync(join(ROOT, b.text.path), "utf8");
    if (sha(text) !== b.text.sha256) throw new Error(`${b.id}: text differs from the SHA-256 the watch recorded`);
    const m = mapBill(text);
    rows[b.id] = {
      text_sha256: b.text.sha256, printers_number: b.text.printers_number ?? null, clause_count: m.clauseCount,
      proposals: m.proposals.map(({ id, rule, base, lever, value, quote, note, said }) => ({ id, rule, base, lever, value, quote: screened(quote), note, ...(said ? { said } : {}) })),
      not_modelled: m.notModelled.slice(0, KEEP).map((n) => ({ ...n, quote: screened(n.quote) })), not_modelled_total: m.notModelledTotal,
      // r6fix (D-557): the sentences the written rules did not read (the first 25, quoted in full) and the count line's totals
      sentence_count: m.sentenceCount, unread: (m.unread ?? []).slice(0, KEEP).map((u) => ({ clause: u.clause, text: screened(u.text) })), unread_total: m.unreadTotal,
    };
  }
  out.bills[w.state] = rows;
}
writeFileSync(join(ROOT, DIR, "mapped.json"), JSON.stringify(out, null, 1) + "\n");
console.log(`wrote ${DIR}/mapped.json:`, Object.entries(out.bills).map(([s, r]) => `${s} ${Object.keys(r).length}`).join(", "));
