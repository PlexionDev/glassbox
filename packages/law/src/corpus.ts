/**
 * Law snapshot checks (LAW-MOTOR-BUILD.md §3c, §3d, §10): schema, citations, provenance and coverage tier.
 *
 * What:   checkSnapshot(doc) -> errors (empty = valid):
 *           schema       the one schema for every jurisdiction (schemas/law-snapshot.schema.json);
 *           citations    every cited section exists in the snapshot and its quote (under 15 words) occurs in that
 *                        section's text (whitespace-normalised); a citation with code "bill" names a bill version
 *                        ("SB 1346 PN 1747") and is checked against that version's text; every bill version's
 *                        "amends" entry exists in the snapshot;
 *           provenance   every record names a source listed in the snapshot; records from an automated source carry
 *                        a document checksum and retrieval time (statutes, bills); nothing comes from a source marked
 *                        not_used, and a limited source backs only records marked limited;
 *           coverage     the stored tier equals coverageTier(items) (§3d), and no item claims "present" without the
 *                        records to back it (statute sections, enacted clauses or bills, present drafting rules covering
 *                        every core type (CORE_DRAFTING),
 *                        reach rows for the classes the state's own law excludes, or a cited row saying it
 *                        excludes none);
 *           integrity    each section's and bill version's text matches its text_sha256; every record's snapshot date is
 *                        the snapshot's.
 * Why:    The corpus is acquired at run time; these checks make every snapshot verifiable offline.
 * Inputs: a parsed snapshot document. Output: string[]. No I/O.
 */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { MASKED_ABBR } from "./contract.ts";
import { validate, type Schema } from "./jsonschema.ts";

export const SNAPSHOT_SCHEMA = JSON.parse(readFileSync(new URL("../schemas/law-snapshot.schema.json", import.meta.url), "utf8")) as Schema;

type Item = { status: "present" | "partial" | "limited" | "not_collected"; note: string };
type Citation = { code: string; section: string; quote?: string };
type Prov = { snapshot_date: string; source_id: string; document_sha256?: string; retrieved_at?: string; terms_ref: string };
interface Snapshot {
  sources: { id: string; access: string }[];
  records: {
    statute_section: { id: string; code: string; section: string; text: string; provenance: Prov }[];
    bill: { id: string; number: string; versions: { version: string; text?: string; amends?: string[] }[]; provenance: Prov }[];
    drafting_rule: { id: string; status: string; citation?: Citation; provenance: Prov }[];
    reach: { id: string; citation?: Citation; caveat_citation?: Citation; provenance: Prov }[];
    clause: { id: string; provenance: Prov }[];
    loophole: { id: string; provenance: Prov }[];
  };
  coverage: { tier: string; items: Record<string, Item> };
}

const norm = (s: string) => s.replace(/^p\d+ l\d+: /gm, "").replace(/\s+/g, " ").trim();

/** §3d: Full = zoning-enabling statutes, enacted reforms, drafting rules and reach map all present; Partial = some of
 *  them; Bills only = introduced bills and none of them; Limited = nothing (blocked by terms or access). */
export function coverageTier(items: Record<string, Item>): "full" | "partial" | "bills_only" | "limited" {
  const four = ["zoning_enabling_statutes", "enacted_reforms", "drafting_rules", "reach_map"].map((k) => items[k]?.status);
  if (four.every((s) => s === "present")) return "full";
  if (four.some((s) => s === "present" || s === "partial")) return "partial";
  const bills = items["introduced_bills"]?.status;
  return bills === "present" || bills === "partial" ? "bills_only" : "limited";
}

/** Errors in the citations of a snapshot (cited section missing, quote not found, quote too long). */
export function citationErrors(doc: Snapshot): string[] {
  const errs: string[] = [];
  const sections = new Map(doc.records.statute_section.map((s) => [`${s.code}|${s.section}`, norm(s.text)]));
  const versions = new Map<string, string>(doc.records.bill.flatMap((b) => b.versions.map((v): [string, string] => [`${b.number} ${v.version}`, norm(v.text ?? "")])));
  const check = (c: Citation | undefined, where: string) => {
    if (!c) return;
    const body = c.code === "bill" ? versions.get(c.section) : sections.get(`${c.code}|${c.section}`);
    if (body === undefined) { errs.push(`${where}: cites ${c.code} ${c.section}, which is not in the snapshot`); return; }
    if (!c.quote) return;
    if (c.quote.trim().split(/\s+/).length >= 15) errs.push(`${where}: quote has 15 words or more`);
    if (!body.includes(norm(c.quote))) errs.push(`${where}: quote not found in ${c.code} ${c.section}: "${c.quote}"`);
  };
  for (const r of doc.records.drafting_rule) {
    // 101 Pa. Code: no text is stored (its host bars automated and agent access), so a rule citing it must be one the project lead
    // entered from personal reading, and its citation is accepted without a snapshot check.
    if (r.citation?.code === "101 Pa. Code") {
      if ((r as { entered_by?: string }).entered_by !== "the project lead from personal reading") errs.push(`${r.id}: cites 101 Pa. Code, which only rules entered by the project lead from personal reading may do`);
      continue;
    }
    check(r.citation, r.id);
  }
  for (const r of doc.records.reach) {
    check(r.citation, r.id); check(r.caveat_citation, `${r.id} (caveat)`);
    // An uncertain row says what the model runs and which project decision chose it (D-201).
    const u = r as unknown as { covered: string; modeled_reading?: string; decision?: string };
    if (u.covered === "uncertain" && (!u.modeled_reading || !u.decision)) errs.push(`${r.id}: coverage uncertain without a modeled reading and its decision`);
  }
  for (const b of doc.records.bill) for (const v of b.versions) for (const a of v.amends ?? []) {
    const i = a.lastIndexOf(" ");
    if (!sections.has(`${a.slice(0, i)}|${a.slice(i + 1)}`)) errs.push(`${b.id} ${v.version}: amends ${a}, which is not in the snapshot`);
  }
  return errs;
}

/** Errors in provenance completeness (§3c: every record has snapshot date, source, terms reference, confidence). */
export function provenanceErrors(doc: Snapshot): string[] {
  const errs: string[] = [];
  const access = new Map(doc.sources.map((s) => [s.id, s.access]));
  const all: [string, { id: string; provenance: Prov; status?: string }[]][] = Object.entries(doc.records) as never;
  for (const [kind, recs] of all) for (const r of recs) {
    const p = r.provenance;
    const a = access.get(p.source_id);
    if (!a) { errs.push(`${r.id}: source ${p.source_id} is not listed in the snapshot's sources`); continue; }
    if (p.terms_ref !== `pipeline/law/sources.json#${p.source_id}`) errs.push(`${r.id}: terms_ref does not point at its source`);
    if (a === "not_used") errs.push(`${r.id}: comes from ${p.source_id}, which is not used`);
    if (a === "limited" && r.status !== "limited" && !(r as { entered_by?: string }).entered_by) errs.push(`${r.id}: a limited source backs a record not marked limited`);
    if (a === "automated" && (kind === "statute_section" || kind === "bill") && (!p.document_sha256 || !p.retrieved_at)) errs.push(`${r.id}: no document checksum or retrieval time`);
  }
  return errs;
}

/** Rule types a jurisdiction's drafting rules must cover to count as present (§3a); limited records may stay listed. */
export const CORE_DRAFTING = ["effective_date", "severability", "definitions", "amendment_marking", "title", "format"];

const sha = (t: string) => createHash("sha256").update(t, "utf8").digest("hex");

/** Items that claim "present" without records behind them, and text or date mismatches. */
export function integrityErrors(doc: Snapshot & { snapshot_date: string }): string[] {
  const errs: string[] = [];
  const r = doc.records;
  for (const s of r.statute_section) if (sha(s.text) !== (s as unknown as { text_sha256: string }).text_sha256) errs.push(`${s.id}: text does not match text_sha256`);
  for (const b of r.bill) for (const v of b.versions) if (v.text !== undefined && sha(v.text) !== (v as unknown as { text_sha256: string }).text_sha256) errs.push(`${b.id} ${v.version}: text does not match text_sha256`);
  for (const recs of Object.values(r)) for (const x of recs as { id: string; provenance: Prov }[]) {
    if (x.provenance.snapshot_date !== doc.snapshot_date) errs.push(`${x.id}: snapshot date ${x.provenance.snapshot_date}, snapshot is ${doc.snapshot_date}`);
  }
  const it = doc.coverage.items;
  const claim = (k: string, ok: boolean, why: string) => { if (it[k]?.status === "present" && !ok) errs.push(`coverage ${k} claims present but ${why}`); };
  claim("zoning_enabling_statutes", r.statute_section.length > 0, "no statute sections");
  claim("enacted_reforms", (r.clause as unknown as { enacted: boolean }[]).some((c) => c.enacted) || (r.bill as unknown as { enacted?: boolean }[]).some((b) => b.enacted === true), "no enacted clause or bill");
  claim("introduced_bills", r.bill.some((b) => b.versions.length > 0), "no bill versions");
  const covered = new Set(r.drafting_rule.filter((d) => d.status === "present").map((d) => (d as unknown as { rule_type: string }).rule_type));
  claim("drafting_rules", CORE_DRAFTING.every((t) => covered.has(t)), `present rules do not cover ${CORE_DRAFTING.filter((t) => !covered.has(t)).join(", ")}`);
  // Present: the classes the state's own law excludes are recorded, or (a state that excludes none) a cited row says so.
  claim("reach_map", r.reach.length > 0 && r.reach.some((x) => (x as unknown as { covered: string }).covered === "n" || !!(x as unknown as { no_excluded_class?: string }).no_excluded_class),
    "no reach rows, or none records an excluded class (or that the state excludes none)");
  return errs;
}

type Clause = { id: string; text: string; source: string; source_version?: string; year: number; enacted: boolean; jurisdiction: string; lever: string | null; provenance: Prov };

/** Clause provenance (§10 "every clause has a source"): the source record exists in the snapshot, the clause text
 *  occurs in it verbatim (whitespace-normalised), the clause carries that record's document checksum, its enacted
 *  flag matches the source (bills) and its state is the snapshot's; masked states (D-157) carry no lever mapping. */
export function clauseErrors(doc: Snapshot & { jurisdiction: { abbr: string }; snapshot_date: string }, masked: string[] = MASKED_ABBR): string[] {
  const errs: string[] = [];
  const secs = new Map(doc.records.statute_section.map((s) => [s.id, s]));
  const bills = new Map(doc.records.bill.map((b) => [b.id, b as typeof b & { enacted?: boolean }]));
  for (const c of doc.records.clause as unknown as Clause[]) {
    const sec = secs.get(c.source);
    const bill = bills.get(c.source);
    if (!sec && !bill) { errs.push(`${c.id}: source ${c.source} is not a record in the snapshot`); continue; }
    let body: string | undefined; let sha: string | undefined;
    if (sec) { body = sec.text; sha = sec.provenance.document_sha256; }
    else {
      const v = c.source_version ? bill!.versions.find((x) => x.version === c.source_version) : bill!.versions.length === 1 ? bill!.versions[0] : undefined;
      if (!v) { errs.push(`${c.id}: names no version of ${c.source}`); continue; }
      body = v.text; sha = (v as unknown as { document_sha256: string }).document_sha256;
      if (bill!.enacted !== undefined && bill!.enacted !== c.enacted) errs.push(`${c.id}: enacted ${c.enacted}, but its source says ${bill!.enacted}`);
    }
    if (!body || !norm(body).includes(norm(c.text))) errs.push(`${c.id}: text not found verbatim in ${c.source}`);
    if (c.provenance.document_sha256 !== sha) errs.push(`${c.id}: document checksum differs from its source's`);
    if (!(c.year >= 1900 && c.year <= Number(doc.snapshot_date.slice(0, 4)))) errs.push(`${c.id}: year ${c.year} outside 1900..snapshot year`);
    if (c.jurisdiction !== doc.jurisdiction.abbr) errs.push(`${c.id}: jurisdiction ${c.jurisdiction} in a ${doc.jurisdiction.abbr} snapshot`);
    if (masked.includes(c.jurisdiction) && c.lever !== null) errs.push(`${c.id}: lever mapping on a D-157 state`);
  }
  return errs;
}

export function checkSnapshot(doc: unknown): string[] {
  const errs = validate(SNAPSHOT_SCHEMA, doc);
  if (errs.length) return errs;
  const d = doc as Snapshot;
  const tier = coverageTier(d.coverage.items);
  return [...citationErrors(d), ...provenanceErrors(d), ...integrityErrors(d as Snapshot & { snapshot_date: string }), ...clauseErrors(d as Snapshot & { jurisdiction: { abbr: string }; snapshot_date: string }), ...(tier === d.coverage.tier ? [] : [`coverage tier ${d.coverage.tier}, but the items give ${tier}`])];
}
