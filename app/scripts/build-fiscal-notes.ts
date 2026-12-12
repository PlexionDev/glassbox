/**
 * Builds app/public/bundles/pa/fiscal_notes.json: what the housing impact note (lib/fiscalNote.ts) needs about each
 * Pennsylvania library bill beyond the published figures: number, chamber, printer's number, prime sponsor, title,
 * status, and its clauses in three plain lists (modelled or matching what the model runs, flagged for counsel, not
 * modelled), read from bills/definitions/<policy>.json; and the published notes whose layout it follows, copied from
 * validation/fiscal_note_layout.json (tools/fiscal_note_layout.py). No figure is stored here: the note reads its
 * figures from answers.json and fiscal.json in the browser.
 * Run:  node app/scripts/build-fiscal-notes.ts
 */
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import type { NoteBill, NotesFile } from "../lib/fiscalNote.ts";
import { plainDeep } from "../lib/workspace.ts";
import { ROOT } from "./lever-grid.ts";

export const NOTE_BILLS = ["hb2186", "sb1346", "hb2185", "hb2155"] as const;
const MODELLED = new Set(["encoded", "default", "structural", "set"]);

export function noteBill(policy: string): NoteBill {
  const d = JSON.parse(readFileSync(join(ROOT, "bills", "definitions", `${policy}.json`), "utf8"));
  const cl = d.clauses as { reading: string; model?: { kind?: string } }[];
  const of = (pred: (k: string) => boolean) => cl.filter((c) => pred(c.model?.kind ?? "")).map((c) => c.reading.trim());
  return plainDeep({
    policy, number: d.bill, chamber: d.chamber, printers_number: d.printers_number, sponsor: d.prime_sponsor, title: d.title,
    outcome: d.status?.outcome ?? null, status_as_of: d.status?.as_of ?? "", page: d.source?.bill_page_url ?? "",
    clauses: { total: cl.length, modelled: of((k) => MODELLED.has(k)), flagged: of((k) => k === "flag"), not_modelled: of((k) => k === "not_modeled") },
  });
}

function main() {
  const layout = JSON.parse(readFileSync(join(ROOT, "validation", "fiscal_note_layout.json"), "utf8")) as { notes: { url: string; what: string; sha256: string; read: string }[] };
  const out: NotesFile = {
    about: "Bill facts and clause lists for the housing impact note (laid out as a Pennsylvania fiscal note); figures are read from answers.json and fiscal.json.",
    layout_basis: layout.notes.map(({ url, what, sha256, read }) => ({ url, what, sha256, read })),
    bills: Object.fromEntries(NOTE_BILLS.map((p) => [p, noteBill(p)])),
  };
  writeFileSync(join(ROOT, "app", "public", "bundles", "pa", "fiscal_notes.json"), JSON.stringify(out, null, 1) + "\n");
  console.log(`fiscal_notes.json: ${NOTE_BILLS.length} bills, layout from ${out.layout_basis.length} published notes`);
}
if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
