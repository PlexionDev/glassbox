/**
 * Loophole finder (durability report; LAW-MOTOR-BUILD.md §5; L5; D-194). Pennsylvania ADU bills, and HB 2185 (middle
 * housing; general categories only, no estimate; D-274).
 *
 * What:   library()    the twelve-category library (data/loopholes.json) resolved against the law snapshots: every case
 *                      and closing clause must exist and contain its quote; output in the §3c loophole record shape;
 *         scan()       for one bill version, each category open, partly open or closed, by the category's written
 *                      pattern on the bill's own clauses (or, for coverage, the snapshot's reach map), citing the
 *                      bill clause that closes it;
 *         runSettings() the two lever-settings documents whose runs give the estimates (the bill as written with the
 *                      14-day clock reported separately; the same with the MPC's exclusions);
 *         estimates()  homes at stake for each open loophole that has a model lever: the slow-review loophole is the
 *                      approval clock's own increment (one run; biased low for HB 2186); the coverage gap is the difference between the runs
 *                      without and with the exclusion (difference of medians; the 10th and 90th percentile
 *                      differences as an approximate range, since the runs share their draws but the run files hold
 *                      quantiles, not draws). Loopholes with no model lever are "not modeled" with a bias direction.
 * Why:    Neutral durability report: how a provision can be evaded and how other states closed it. No strategy.
 */

import { readFileSync } from "node:fs";
import { lawInputs, MODEL_PIN, PACKAGE_VERSION, type LeverSettings } from "./contract.ts";
import type { StarterBill } from "./starter.ts";
import { checkTarget } from "./reach.ts";

const LIB = JSON.parse(readFileSync(new URL("../data/loopholes.json", import.meta.url), "utf8"));
export const PENDING = JSON.parse(readFileSync(new URL("../data/pending_inputs.json", import.meta.url), "utf8"));
type Snap = { jurisdiction: { abbr: string; state_fips: string; name: string }; snapshot_date: string; records: Record<string, any[]> };
const norm = (s: string) => s.replace(/^p\d+ l\d+: /gm, "").replace(/(\w)- (?=[a-z])/g, "$1-").replace(/\s+/g, " ").trim();

export interface Ref { state: string; year: number; source: string; quote: string; enacted: boolean; kind: "clause" | "statute"; note?: string }
export interface LibraryEntry { id: string; label: string; tactic: string; mechanism: string; levers: string[]; grade: string | null; grade_reason: string;
  cases: Ref[]; closing: Ref[]; no_case?: string; no_closing?: string; model: any; bias?: string; bias_reason?: string; prevalence_pa?: Prevalence }
/** How common a practice is in Pennsylvania's tracked municipalities (assumptions/local_implementation/42.json,
 *  D-109; D-201): of those whose rule is known, how many have it. */
export interface Prevalence { with: number; known: number; tracked: number; what: string; source: string }
export const MIDDLE_NOT_ASSESSED: string = LIB.middle_housing_not_assessed;

/** Pennsylvania prevalence per category from the local implementation tracker, when the file is beside the package
 *  (the package runs without it; nothing is added then). */
export function prevalencePA(tracker: any | null): Record<string, Prevalence> {
  if (!tracker?.municipalities) return {};
  const M = tracker.municipalities as any[];
  const src = "assumptions/local_implementation/42.json (local implementation tracker, D-109)";
  const P = (with_: number, known: number, what: string): Prevalence => ({ with: with_, known, tracked: M.length, what, source: src });
  const occ = M.map((m) => m.adu?.occupancy).filter((v) => v && v !== "unknown");
  const park = M.map((m) => m.adu?.parking_spaces_required).filter((v) => v !== null && v !== undefined);
  const appr = M.map((m) => m.adu?.approval).filter((v) => ["by_right", "special_exception", "conditional_use"].includes(v));
  const stat = M.map((m) => m.adu?.status).filter((v) => v && v !== "unknown");
  return {
    owner_occupancy: P(occ.filter((v) => v === "owner_required" || v === "family_only").length, occ.length, "require owner occupancy or limit occupants to family"),
    parking: P(park.filter((v) => Number(v) >= 1).length, park.length, "require at least one added parking space"),
    review_type: P(appr.filter((v) => v !== "by_right").length, appr.length, "require a special exception or conditional use (a hearing)"),
    non_adoption: P(stat.filter((v) => v === "not_adopted").length, stat.length, "allow no ADU in the single-family districts"),
    design_size: P(M.filter((m) => m.adu?.max_size_sqft).length, M.length, "set a maximum ADU size (others unknown or none)"),
  };
}

function resolveRef(r: any, snaps: Snap[]): Ref {
  if (r.quote.trim().split(/\s+/).length >= 15) throw new Error(`quote has 15 words or more: ${r.quote}`);
  if (r.statute) {
    const sec = snaps.flatMap((s) => s.records["statute_section"] ?? []).find((x) => x.code === r.statute.code && x.section === r.statute.section);
    if (!sec) throw new Error(`statute ${r.statute.code} ${r.statute.section} not in the snapshots`);
    if (!norm(sec.text).includes(norm(r.quote))) throw new Error(`quote not in ${sec.id}: ${r.quote}`);
    return { state: r.state, year: r.year, source: sec.id, quote: r.quote, enacted: true, kind: "statute", ...(r.note ? { note: r.note } : {}) };
  }
  const c = snaps.flatMap((s) => s.records["clause"] ?? []).find((x) => x.id === r.clause);
  if (!c) throw new Error(`clause ${r.clause} not in the loaded snapshots`);
  if (!norm(c.text).includes(norm(r.quote))) throw new Error(`quote not in ${c.id}: ${r.quote}`);
  if (!c.enacted) throw new Error(`${c.id} is not enacted text`);
  return { state: c.jurisdiction, year: c.year, source: c.id, quote: r.quote, enacted: true, kind: "clause", ...(r.note ? { note: r.note } : {}) };
}

/** The library resolved against the snapshots (throws if a case or closing clause cannot be found verbatim). */
export function library(snaps: Snap[]): LibraryEntry[] {
  return LIB.categories.map((c: any) => {
    const cases = (c.cases as any[]).map((r) => resolveRef(r, snaps));
    const closing = c.closing ? (c.closing as any[]).map((r) => resolveRef(r, snaps)) : cases.filter((r) => r.kind === "clause");
    if (!cases.length && !c.no_case) throw new Error(`${c.id}: no case and no 'no documented case' statement`);
    return { id: c.id, label: c.label, tactic: c.tactic, mechanism: c.mechanism, levers: c.levers, grade: cases.length ? c.grade : null,
      grade_reason: c.grade_reason ?? (cases.length ? "Enacted prohibitions in other states are official records that legislatures acted against the practice; they do not show how often towns used it." : ""),
      cases, closing, ...(c.no_case ? { no_case: c.no_case } : {}), ...(c.no_closing ? { no_closing: c.no_closing } : {}), model: c.model, ...(c.bias ? { bias: c.bias, bias_reason: c.bias_reason } : {}) };
  });
}

/** §3c loophole records (schemas/law-snapshot.schema.json $defs/loophole) for the documented categories. */
export function loopholeRecords(lib: LibraryEntry[], date: string): any[] {
  return lib.filter((e) => e.cases.length).map((e) => ({
    id: `loophole:${e.id}`, tactic: e.label + ": " + e.tactic, evidence: e.cases.map((c) => ({ state: c.state, year: c.year, source: c.source })),
    levers: e.levers, mechanism: e.mechanism, closing_clauses: e.closing.map((c) => c.source),
    provenance: { snapshot_date: date, source_id: "palegis", source_url: "https://www.palegis.us", terms_ref: "pipeline/law/sources.json#palegis", confidence: "judgment",
      confidence_note: `curated in packages/law/data/loopholes.json; every case and closing clause is checked verbatim against the snapshots; evidence grade ${e.grade}` },
  }));
}

// --------------------------------------------------------------------------- scan (§5b)

export const BILLS = { "HB 2186": { version: "PN 3373", statute: "53 Pa.C.S. Chapter 63 as proposed by HB 2186 PN 3373" },
  "SB 1346": { version: "PN 1747", statute: "MPC as amended by SB 1346 PN 1747" },
  // Middle housing (D-274): scanned for the general categories only (MIDDLE_NOT_ASSESSED); no model lever gives it an estimate.
  "HB 2185": { version: "PN 2841", statute: "53 Pa.C.S. Chapter 6 as proposed by HB 2185 PN 2841" } } as const;
export type BillNo = keyof typeof BILLS;
export interface Finding { category: string; status: "open" | "partly open" | "closed"; detail: string; bill_clause: string | null; section?: string }

/** What a scan reads: the target's own clauses (verbatim text, with where each sits) and the reach rows of the statute
 *  it amends. */
export interface ScanTarget { name: string; clauses: { id: string; text: string; section: string }[]; reach: any[];
  /** The reach check's conflict flags for the same target (topic, statute, status), for categories that a separate
   *  approval path keeps partly open (D-201). */
  conflicts?: { topic: string; statute: string; status: string }[] }

export function scan(bill: BillNo, snaps: Snap[], lib: LibraryEntry[]): Finding[] {
  const pa = snaps[0]!;
  if (pa.jurisdiction.abbr !== "PA") throw new Error("the loophole scan of HB 2186, SB 1346 and HB 2185 needs the Pennsylvania snapshot first");
  const ver = BILLS[bill].version;
  const clauses = (pa.records["clause"] ?? []).filter((c) => c.source.endsWith(`:${bill.replace(" ", "")}`) && c.source_version === ver);
  if (!clauses.length) throw new Error(`${bill} ${ver}: no clauses in the snapshot`);
  const conflicts = checkTarget({ kind: "bill", number: bill }, snaps as any).conflicts;
  return scanTarget({ name: `${bill} ${ver}`, clauses, reach: (pa.records["reach"] ?? []).filter((r) => r.statute === BILLS[bill].statute), conflicts }, lib);
}

/** A starter bill's scan (§5b for a generated bill): its paragraphs are its clauses, together with the paragraphs of
 *  the sections it amends that stay in force unchanged (current law, marked so); its reach is the statute it amends. */
export function scanStarter(bill: StarterBill, snaps: Snap[], lib: LibraryEntry[], reachStatute: string): Finding[] {
  const home = snaps[0]!;
  const label = (t: string) => /^([IVXL]+(?:-[a-z])?)\. /.exec(t)?.[1];
  // Each paragraph sits in its part's section, or (a new subdivision) in the new section whose heading precedes it.
  const clauses = bill.parts.flatMap((p) => { let sec = p.target; return p.paras.flatMap((x, i) => {
    const head = /^(\d+(?:-[A-Z]+)?:\d+(?:-[a-z])?) /.exec(x.text);
    if (!x.clause) { if (head) sec = `RSA ${head[1]}`; return []; }
    return [{ id: `${bill.jurisdiction.abbr}:starter:${bill.bill}:${p.label}:${i + 1}`, text: x.text, section: `${sec}${label(x.text) ? `, ${label(x.text)}` : ""}` }]; }); });
  for (const p of bill.parts.filter((x) => x.kind === "amend")) {
    const sec = (home.records["statute_section"] ?? []).find((x) => `${x.code} ${x.section}` === p.target);
    if (!sec) continue;
    const replaced = new Set(bill.parts.filter((q) => q.target === p.target).flatMap((q) => q.paras.map((x) => label(x.text)).filter(Boolean)));
    let cur: { label: string; lines: string[] } | null = null; const paras: { label: string; lines: string[] }[] = [];
    for (const line of String(sec.text).split("\n")) { const l = label(line); if (l) { cur = { label: l, lines: [line] }; paras.push(cur); } else cur?.lines.push(line); }
    for (const q of paras) if (!replaced.has(q.label) && !clauses.some((c) => c.section === `${p.target}, ${q.label} (current law)`))
      clauses.push({ id: `${sec.id}:${q.label}`, text: q.lines.join(" "), section: `${p.target}, ${q.label} (current law)` });
  }
  const reach = (home.records["reach"] ?? []).filter((r) => r.statute === reachStatute);
  const conflicts = checkTarget({ kind: "starter", bill }, snaps as any).conflicts;
  return scanTarget({ name: `Starter bill: ${bill.name} (${bill.jurisdiction.name})`, clauses, reach, conflicts }, lib);
}

/** List items under a prohibition ('A municipality may not: (a) ...; (b) ...'): each item is a prohibited practice. */
function prohibitedItems(text: string): string[] {
  const m = /\b(?:may not|shall not)\b[^:.]{0,160}:\s/.exec(text);
  if (!m) return [];
  return text.slice(m.index + m[0].length).split(/;\s(?:or\s|and\s)?(?=\([a-z0-9]+\)\s)/).map((x) => x.trim());
}

export function scanTarget(t: ScanTarget, lib: LibraryEntry[]): Finding[] {
  return lib.map((e) => conflictOpen(scanOne(t, e), LIB.categories.find((c: any) => c.id === e.id).scan, t));
}

/** A category the bill closes, or partly closes, stays partly open while the reach check flags a conflict on a separate
 *  approval path (land development, site plan, subdivision) that the bill does not address (D-201). */
function conflictOpen(f: Finding, spec: any, t: ScanTarget): Finding {
  if (!spec.conflict_topics || f.status === "open") return f;
  const flagged = (t.conflicts ?? []).filter((c) => c.status === "flagged" && new RegExp(spec.conflict_topics, "i").test(c.topic));
  if (!flagged.length) return f;
  const why = flagged.map((c) => `${c.topic} (${c.statute})`).join("; ");
  return { ...f, status: "partly open", detail: `${f.detail} Partly open while the reach check flags a separate approval path the bill does not address: ${why}.` };
}

function scanOne(t: ScanTarget, e: LibraryEntry): Finding {
  const clauses = t.clauses;
  {
    const spec = LIB.categories.find((c: any) => c.id === e.id).scan;
    if (spec.reach) {
      const all = t.reach;
      // An uncertain row counts as the reading the model runs (its modeled_reading, a project decision; D-201).
      const eff = (r: any) => (r.covered === "uncertain" ? r.modeled_reading : r.covered);
      const rows = all.filter((r) => /city/.test(r.local_government_class));
      if (!rows.length) throw new Error(`${t.name}: no reach rows for its statute`);
      const out = rows.filter((r) => eff(r) !== "y");
      const other = all.filter((r) => !/city/.test(r.local_government_class) && eff(r) !== "y");
      const def = clauses.find((c) => /"Municipality\.?"/.test(norm(c.text)));
      const counsel = all.some((r) => r.home_rule_caveat) ? "; home-rule question for counsel." : ".";
      const reading = (rs: any[]) => { const d = [...new Set(rs.filter((r) => r.covered === "uncertain").map((r) => r.decision))]; return d.length ? ` in the project reading (${d.join(", ")}), not a court decision` : ""; };
      if (out.length) return { category: e.id, status: "open", bill_clause: null,
        detail: `Not reached${reading(out)}: ${out.map((r) => `${r.local_government_class} (${(r.examples ?? []).join(", ")})`).join("; ")}${counsel}` };
      const none = all.find((r) => r.no_excluded_class);
      return { category: e.id, status: other.length ? "partly open" : "closed", bill_clause: def?.id ?? null,
        ...(def ? { section: `${def.section.replace(/^PN \d+ /, "")} (definition of municipality)` } : {}),
        detail: (none && !other.length ? `Reaches every class of local government (reach map): ${none.no_excluded_class}`
          : `Reaches every city class${reading(rows) || " (reach map)"}${counsel}`)
          + (other.length ? ` Not reached: ${other.map((r) => r.local_government_class).join("; ")}.` : "")
          + (all.some((r) => r.conditional) ? ` Reached only on a condition: ${all.filter((r) => r.conditional).map((r) => `${r.local_government_class}, ${r.conditional}`).join("; ")}.` : "") };
    }
    if (spec.open_if) {  // a phrase whose presence leaves the category open (an allowance the text does not bound)
      const hit = clauses.find((c) => new RegExp(spec.open_if, "i").test(norm(c.text)));
      if (hit) { const sec0 = hit.section.replace(/^PN \d+ /, ""); return { category: e.id, status: "open", bill_clause: hit.id, section: sec0, detail: `Open: ${spec.open_note} (${hit.section}).` }; }
      return { category: e.id, status: "closed", bill_clause: null, detail: `Closed: ${spec.closed_note}.` };
    }
    const where = (c: any, rx: string) => { const t = norm(c.text); const i = t.search(new RegExp(rx, "i")); const sub = [...t.slice(0, i).matchAll(/(?:^|[.:;-]\s|;\s(?:or|and)\s|--)\(([a-z0-9]+)\)\s/g)].pop(); return `${c.section}${sub && !c.section.endsWith(`(${sub[1]})`) ? `(${sub[1]})` : ""}`; };
    // A prohibited practice named as an item of a 'may not:' list closes the category like a sentence would.
    const itemHit = spec.closed_item_if ? clauses.find((c) => prohibitedItems(norm(c.text)).some((x) => new RegExp(spec.closed_item_if, "i").test(x))) : undefined;
    const hit = clauses.find((c) => new RegExp(spec.closed_if, "i").test(norm(c.text))) ?? itemHit;
    const hitRx = hit && hit === itemHit && !new RegExp(spec.closed_if, "i").test(norm(hit.text)) ? spec.closed_item_if : spec.closed_if;
    const part = spec.partly_if ? clauses.find((c) => new RegExp(spec.partly_if, "i").test(norm(c.text))) : undefined;
    const extra = spec.note_if && clauses.some((c) => new RegExp(spec.note_if, "i").test(norm(c.text))) ? ` ${spec.note_if_text}` : "";
    // Where the bill both limits a practice and still allows caps of the same kind (design rules limited, size caps
    // allowed), the category is partly open, as for a bill that only allows the caps.
    const sec = (c: any, rx: string) => ({ section: where(c, rx).replace(/^PN \d+ /, "") });
    if (hit && part && spec.partly_overrides) return { category: e.id, status: "partly open", bill_clause: hit.id, ...sec(hit, hitRx),
      detail: `Partly addressed: ${spec.closed_note} by ${where(hit, hitRx)}; ${spec.partly_note} (${where(part, spec.partly_if)}).${extra}` };
    if (hit) return { category: e.id, status: "closed", bill_clause: hit.id, ...sec(hit, hitRx), detail: `Addressed by ${where(hit, hitRx)}.${extra}` };
    if (part) return { category: e.id, status: "partly open", bill_clause: part.id, ...sec(part, spec.partly_if), detail: `Partly addressed by ${where(part, spec.partly_if)}: ${spec.partly_note}.${extra}` };
    return { category: e.id, status: "open", bill_clause: null, detail: `Not addressed in the bill's text.${extra}` };
  }
}

// --------------------------------------------------------------------------- runs and estimates (§5c)

const EXCLUDE = "4260000:42101,4261000:42003";

/** The two runs, each a bill's own overlay command (existing model options; no new model input): HB 2186 as written
 *  (every municipality reached) and SB 1346 as written (the MPC's exclusions, with its 14-day deemed approval reported
 *  as a separate increment). The model applies the 14-day clock only with the MPC's exclusions (its pa_sb1346 variant
 *  is the SB 1346 clause), so the slow-review estimate for HB 2186 comes from the SB 1346 run: biased low. */
export function runSettings(pa: Snap, snaps: Snap[] = [pa]): Record<"hb2186" | "sb1346" | "sb1346_noclock", LeverSettings> {
  const base = (opts: Record<string, string>, provisions: LeverSettings["provisions"]): LeverSettings => ({
    schema_version: 1, kind: "glassbox.lever_settings", law_package_version: PACKAGE_VERSION,
    jurisdiction: { state_fips: pa.jurisdiction.state_fips, name: pa.jurisdiction.name }, source: { kind: "manual", snapshot_date: pa.snapshot_date },
    provisions, model_inputs: { set: [], options: opts }, model_pin: { model_code_sha256: MODEL_PIN.model_code_sha256, integration_commit: MODEL_PIN.integration_commit },
    law_inputs: lawInputs(snaps) });
  const adu = { id: "adu_by_right", lever: "adu_by_right", mapping: "option" as const, description: "ADUs by right, headlined on all ADU types (D-175)." };
  const clock = { id: "deadline_closed", lever: "permit_shot_clocks", mapping: "option" as const, description: "The 14-day ADU deemed approval (pa_sb1346), reported as its own increment." };
  return {
    hb2186: base({ "adu-headline": "all_types" }, [adu]),
    sb1346: base({ "exclude-places": EXCLUDE, "approval-clock": "pa_sb1346", "adu-headline": "all_types" },
      [adu, clock, { id: "coverage_gap_used", lever: "adu_by_right", mapping: "option", description: "Coverage gap as written: the Planning Code's definition does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (--exclude-places)." }]),
    // The coverage-gap pair check (D-201): SB 1346's run without the clock, to show the all-types block the gap reads
    // does not depend on --approval-clock, so the two runs differ, for that block, only by --exclude-places.
    sb1346_noclock: base({ "exclude-places": EXCLUDE, "adu-headline": "all_types" },
      [adu, { id: "coverage_gap_used", lever: "adu_by_right", mapping: "option", description: "SB 1346's run without the deemed-approval clock, to check the coverage-gap pair (D-201)." }]),
  };
}

export const ALL_TYPES = "/adu_all_types_scenario/increment_vs_baseline/five_year_total";

/** The coverage gap subtracts HB 2186's run from SB 1346's, which also carries --approval-clock. Errors unless SB 1346's
 *  run without the clock (its command otherwise the same) has the same all-types block: then the pair differs, for the
 *  block the gap reads, only by --exclude-places (D-201). Quantiles both runs hold are compared too. */
export function clockIndependence(withClock: any, withoutClock: any): string[] {
  const errs: string[] = [];
  const cmd = (r: any) => String(r?.reproduce?.command ?? "").split("node cli/run.ts ").pop()!.trim();
  if (cmd(withClock).replace(/\s*--approval-clock \S+/, "") !== cmd(withoutClock) || !/--approval-clock /.test(cmd(withClock)))
    errs.push(`the runs' commands differ by more than --approval-clock: "${cmd(withClock)}" and "${cmd(withoutClock)}"`);
  const a = get(withClock, ALL_TYPES), b = get(withoutClock, ALL_TYPES);
  if (!a || !b) return [...errs, "a run has no all-types block"];
  for (const q of ["p10", "p50", "p90"]) if (a[q] !== b[q]) errs.push(`all-types ${q}: ${a[q]} with the clock, ${b[q]} without`);
  for (const k of Object.keys(a.quantiles ?? {})) if (k in (b.quantiles ?? {}) && a.quantiles[k] !== b.quantiles[k]) errs.push(`all-types ${k}: differs with the clock`);
  return errs;
}
export const CLOCK = "/approval_clock_scenario/increment_vs_baseline/five_year_total";
const get = (o: any, ptr: string) => ptr.split("/").slice(1).reduce((a, k) => (a == null ? undefined : a[k]), o);

/** One known bias of an estimate (D-201): "low" (a limit of the runs that leaves homes out) or "high" (a loophole the
 *  bill leaves open that the model does not price, so homes counted may not be built). */
export interface Bias { direction: "low" | "high"; reason: string }
export type Direction = "biased low" | "biased high" | "direction uncertain" | "no known bias";
export interface Estimate { bill: string; category: string; kind: "clock_increment" | "difference_of_runs"; run_ids: string[]; p10: number; p50: number; p90: number; note: string;
  pending: boolean; pending_inputs: string[]; biases: Bias[]; direction: Direction }

/** The net direction of a list of biases: both ways is "direction uncertain", never a one-sided label. */
export function directionOf(b: Bias[]): Direction {
  const lo = b.some((x) => x.direction === "low"), hi = b.some((x) => x.direction === "high");
  return lo && hi ? "direction uncertain" : lo ? "biased low" : hi ? "biased high" : "no known bias";
}
/** How an estimate's status is printed: its direction, and "pending rerun" while an input it needs has not landed. */
export const statusText = (e: { direction: Direction; pending: boolean }) => `${e.direction}${e.pending ? "; pending rerun" : ""}`;

/** Why a pending input biases an estimate low (data/pending_inputs.json keys). */
const LOW_REASON: Record<string, string> = {
  clock_all_adu_types: "the deemed-approval clock is applied only to detached ADUs and only where the Planning Code reaches",
  rowhouse_attached_lots: "rowhouse and attached single-family lots are not eligible ADU lots in the model",
};
/** Loopholes the bill leaves open (open or partly open) whose library bias is "over" and that the model does not
 *  price: each pushes the estimate too high. */
export function highBiases(findings: Finding[], lib: LibraryEntry[]): Bias[] {
  return findings.filter((f) => f.status !== "closed").flatMap((f) => {
    const e = lib.find((x) => x.id === f.category)!;
    // Bill-level: each open loophole the model does not price can push any of the bill's estimates high (D-201).
    return !e.model && e.bias === "over" ? [{ direction: "high" as const, reason: `${e.label} (${f.status}): a bill-level loophole not priced by the model` }] : [];
  });
}
const biasesFor = (pendingInputs: string[], findings: Finding[], lib: LibraryEntry[]): { pending: boolean; pending_inputs: string[]; biases: Bias[]; direction: Direction } => {
  const lows = [...new Set(pendingInputs.map((p) => p.split(" ")[0]!))].map((k) => ({ direction: "low" as const, reason: LOW_REASON[k] ?? k }));
  const biases = [...lows, ...highBiases(findings, lib)];
  return { pending: pendingInputs.length > 0, pending_inputs: pendingInputs, biases, direction: directionOf(biases) };
};

/** Inputs an estimate still waits on (data/pending_inputs.json): while any has not landed, the estimate is marked
 *  "pending rerun", with each input listed as a low bias. */
export function pendingFor(category: string, pending = PENDING): string[] {
  return Object.entries(pending.inputs as Record<string, { landed: boolean; needed_by: string[] }>).filter(([, v]) => !v.landed && v.needed_by.includes(category)).map(([k]) => k);
}
/** An estimate is current only when its inputs have landed AND the runs it reads show them: the deemed-approval clock
 *  applied beyond detached ADUs in a run without the MPC exclusions (decision deadline), and rowhouse and attached lots no
 *  longer listed as a limit of the all-types runs (both estimates). A flag alone never relabels a number. */
export function runsShowInputs(category: string, runs: { hb2186: any; sb1346: any }): string[] {
  const missing: string[] = [];
  // Only HB 2186's own run (its command checked against its lever settings by the caller) counts as its reach.
  const clockRun = runs.hb2186?.approval_clock_scenario && !/--exclude-places/.test(runs.hb2186.reproduce?.command ?? "") ? runs.hb2186 : undefined;
  if (category === "decision_deadline" && (!clockRun || /detached/i.test(String(clockRun.approval_clock_scenario.target ?? ""))))
    missing.push("clock_all_adu_types (no run applies the deemed-approval clock to every ADU type under HB 2186's reach)");
  // The run files carry no structured list of eligible lot types; the all-types limits text is the only record.
  if ([runs.hb2186, runs.sb1346].some((r) => /rowhouse/i.test(String(r?.adu_all_types_scenario?.limits ?? ""))))
    missing.push("rowhouse_attached_lots (the all-types runs still list rowhouse and attached lots as not counted)");
  return missing;
}
const tag = (category: string, pending: any, runs: { hb2186: any; sb1346: any }, findings: Finding[], lib: LibraryEntry[]) => {
  const flagged = pendingFor(category, pending);
  const p = flagged.length ? flagged : runsShowInputs(category, runs);  // inputs marked landed must also show in the runs
  return biasesFor(p, findings, lib);
};

/** Homes at stake for the open, modeled loopholes; checks that each run file is the one its lever settings describe. */
export function estimates(findings: Partial<Record<BillNo, Finding[]>>, runs: { hb2186: any; sb1346: any }, lib: LibraryEntry[], pending = PENDING): Estimate[] {
  const out: Estimate[] = [];
  // The runs are the two ADU bills'; HB 2185's findings (middle housing) have no model lever and no estimate (D-274).
  for (const bill of (Object.keys(findings) as BillNo[]).filter((b) => b !== "HB 2185")) {
    for (const f of findings[bill]!) {
      const m = lib.find((e) => e.id === f.category)!.model;
      // Modeled only where the loophole is fully open (a partly open coverage row, such as counties, is not the
      // cities' exclusion the run models).
      if (f.status !== "open" || !m) continue;
      if (m.kind === "approval_clock") {
        // The clock under the bill's own reach once a run applies it there; until then SB 1346's run (MPC reach).
        const src = bill === "HB 2186" && get(runs.hb2186, CLOCK) ? runs.hb2186 : runs.sb1346;
        const r = get(src, CLOCK);
        if (!r) throw new Error("run file has no approval_clock_scenario");
        out.push({ bill, category: f.category, kind: "clock_increment", run_ids: [src.run_id], p10: r.p10, p50: r.p50, p90: r.p90,
          note: "Homes a 14-day deemed approval adds (the clock's own increment, summed draw by draw): the homes at stake while review time stays open. Two limits push it low for HB 2186: the model applies the clock only where the MPC reaches (the reach check states the Planning Code reading and its question for counsel), and only to detached ADUs (the benchmark), not the other ADU types.",
          ...tag(f.category, pending, runs, findings[bill]!, lib) });
      }
      if (m.kind === "exclusion") {
        const a = get(runs.hb2186, ALL_TYPES), b = get(runs.sb1346, ALL_TYPES);
        out.push({ bill, category: f.category, kind: "difference_of_runs", run_ids: [runs.hb2186.run_id, runs.sb1346.run_id], p10: a.p10 - b.p10, p50: a.p50 - b.p50, p90: a.p90 - b.p90,
          note: "All-types ADU increment with every municipality reached minus the same under the Planning Code's reach, as the reach check reads it with its question for counsel (the pair differs, for this block, only by the exclusion: SB 1346's clock does not change it). The range has no stated coverage level. The middle value is the difference of the two medians; the range is the difference of the 10th and 90th percentiles of the two runs, which share their draws (an approximation: the run files hold quantiles, not draws). Rowhouse and twin lots are not eligible ADU lots in the model, which pushes the figure low, most in Philadelphia.",
          ...tag(f.category, pending, runs, findings[bill]!, lib) });
      }
    }
  }
  return out;
}

// --------------------------------------------------------------------------- starter bills (New Hampshire, L7)

/** The run behind the starter-bill estimates: the ADU starter bill's own lever settings plus the model's only ADU
 *  approval clock (the 14-day clause of Pennsylvania SB 1346, variant pa_sb1346), which the model applies statewide as a
 *  what-if outside Pennsylvania and reports as its own increment: the homes a deemed approval adds, i.e. the homes at
 *  stake while review time stays open. */
export function starterRunSettings(adu: StarterBill): LeverSettings {
  const ls = structuredClone(adu.lever_settings);
  ls.provisions.push({ id: "deadline_closed_what_if", lever: "permit_shot_clocks", mapping: "option",
    description: "What-if: the model's ADU deemed-approval clock (pa_sb1346) applied statewide and reported as its own increment; the bill itself has no deadline." });
  ls.model_inputs.options["approval-clock"] = "pa_sb1346";
  return ls;
}

/** Inputs a starter-bill estimate still waits on: the flags (data/pending_inputs.json), and what its run shows (the
 *  clock applied to detached ADUs only; rowhouse and attached lots not counted). */
export function starterPending(category: string, run: any, pending = PENDING): string[] {
  const flagged = pendingFor(category, pending);
  if (flagged.length) return flagged;
  const out: string[] = [];
  if (category === "decision_deadline" && /detached/i.test(String(run?.approval_clock_scenario?.target ?? ""))) out.push("clock_all_adu_types (the run applies the deemed-approval clock to detached ADUs only)");
  if (/rowhouse/i.test(String(run?.adu_all_types_scenario?.limits ?? ""))) out.push("rowhouse_attached_lots (the run lists rowhouse and attached lots as not counted)");
  return out;
}

/** Homes at stake for the open loopholes of ADU starter bills that the model can estimate (slow review: the clock's
 *  own increment). Middle-housing targets have no modeled loophole (the clock covers ADU pro formas only). */
export function starterEstimates(targets: { name: string; kind: "adu" | "missing_middle"; findings: Finding[] }[], run: any, lib: LibraryEntry[], pending = PENDING): Estimate[] {
  const out: Estimate[] = [];
  for (const t of targets) {
    if (t.kind !== "adu") continue;
    for (const f of t.findings) {
      const m = lib.find((e) => e.id === f.category)!.model;
      if (f.status !== "open" || m?.kind !== "approval_clock") continue;
      const r = get(run, CLOCK);
      if (!r) throw new Error("run file has no approval_clock_scenario");
      const p = starterPending(f.category, run, pending);
      out.push({ bill: t.name, category: f.category, kind: "clock_increment", run_ids: [run.run_id], p10: r.p10, p50: r.p50, p90: r.p90,
        note: "Homes a deemed approval adds (the clock's own increment, summed draw by draw): the homes at stake while review time stays open. The model's only ADU clock is Pennsylvania SB 1346's clause, applied statewide as a what-if, to detached ADUs only.",
        ...biasesFor(p, t.findings, lib) });
    }
  }
  return out;
}
