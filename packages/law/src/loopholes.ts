/**
 * Loophole finder (durability report; LAW-MOTOR-BUILD.md §5; L5; D-194). Pennsylvania ADU bills for now.
 *
 * What:   library()    the eight-category library (data/loopholes.json) resolved against the law snapshots: every case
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
import { MODEL_PIN, PACKAGE_VERSION, type LeverSettings } from "./contract.ts";

const LIB = JSON.parse(readFileSync(new URL("../data/loopholes.json", import.meta.url), "utf8"));
export const PENDING = JSON.parse(readFileSync(new URL("../data/pending_inputs.json", import.meta.url), "utf8"));
type Snap = { jurisdiction: { abbr: string; state_fips: string; name: string }; snapshot_date: string; records: Record<string, any[]> };
const norm = (s: string) => s.replace(/^p\d+ l\d+: /gm, "").replace(/(\w)- (?=[a-z])/g, "$1-").replace(/\s+/g, " ").trim();

export interface Ref { state: string; year: number; source: string; quote: string; enacted: boolean; kind: "clause" | "statute"; note?: string }
export interface LibraryEntry { id: string; label: string; tactic: string; mechanism: string; levers: string[]; grade: string | null; grade_reason: string;
  cases: Ref[]; closing: Ref[]; no_case?: string; no_closing?: string; model: any; bias?: string; bias_reason?: string }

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
  "SB 1346": { version: "PN 1747", statute: "MPC as amended by SB 1346 PN 1747" } } as const;
export type BillNo = keyof typeof BILLS;
export interface Finding { category: string; status: "open" | "partly open" | "closed"; detail: string; bill_clause: string | null; section?: string }

export function scan(bill: BillNo, snaps: Snap[], lib: LibraryEntry[]): Finding[] {
  const pa = snaps[0]!;
  if (pa.jurisdiction.abbr !== "PA") throw new Error("the loophole scan covers Pennsylvania bills only");
  const ver = BILLS[bill].version;
  const clauses = (pa.records["clause"] ?? []).filter((c) => c.source.endsWith(`:${bill.replace(" ", "")}`) && c.source_version === ver);
  if (!clauses.length) throw new Error(`${bill} ${ver}: no clauses in the snapshot`);
  return lib.map((e) => {
    const spec = LIB.categories.find((c: any) => c.id === e.id).scan;
    if (spec.reach) {
      const all = (pa.records["reach"] ?? []).filter((r) => r.statute === BILLS[bill].statute);
      const rows = all.filter((r) => /city/.test(r.local_government_class));
      if (!rows.length) throw new Error(`${bill}: no reach rows for its statute`);
      const out = rows.filter((r) => r.covered !== "y");
      const other = all.filter((r) => !/city/.test(r.local_government_class) && r.covered !== "y");
      const def = clauses.find((c) => /"Municipality\.?"/.test(norm(c.text)));
      if (out.length) return { category: e.id, status: "open", bill_clause: null,
        detail: `Not reached: ${out.map((r) => `${r.local_government_class} (${(r.examples ?? []).join(", ")})`).join("; ")}; home-rule question for counsel.` };
      return { category: e.id, status: other.length ? "partly open" : "closed", bill_clause: def?.id ?? null,
        ...(def ? { section: `${def.section.replace(/^PN \d+ /, "")} (definition of municipality)` } : {}),
        detail: `Reaches every city class (${rows.map((r) => r.decision).filter(Boolean)[0] ?? "reach map"}); home-rule question for counsel.`
          + (other.length ? ` Not reached: ${other.map((r) => r.local_government_class).join("; ")}.` : "") };
    }
    const where = (c: any, rx: string) => { const t = norm(c.text); const i = t.search(new RegExp(rx, "i")); const sub = [...t.slice(0, i).matchAll(/(?:^|[.:;-]\s|--)\(([a-z0-9]+)\)\s/g)].pop(); return `${c.section}${sub && !c.section.endsWith(`(${sub[1]})`) ? `(${sub[1]})` : ""}`; };
    const hit = clauses.find((c) => new RegExp(spec.closed_if, "i").test(norm(c.text)));
    const part = spec.partly_if ? clauses.find((c) => new RegExp(spec.partly_if, "i").test(norm(c.text))) : undefined;
    const extra = spec.note_if && clauses.some((c) => new RegExp(spec.note_if, "i").test(norm(c.text))) ? ` ${spec.note_if_text}` : "";
    // Where the bill both limits a practice and still allows caps of the same kind (design rules limited, size caps
    // allowed), the category is partly open, as for a bill that only allows the caps.
    const sec = (c: any, rx: string) => ({ section: where(c, rx).replace(/^PN \d+ /, "") });
    if (hit && part && spec.partly_overrides) return { category: e.id, status: "partly open", bill_clause: hit.id, ...sec(hit, spec.closed_if),
      detail: `Partly addressed: ${spec.closed_note} by ${where(hit, spec.closed_if)}; ${spec.partly_note} (${where(part, spec.partly_if)}).${extra}` };
    if (hit) return { category: e.id, status: "closed", bill_clause: hit.id, ...sec(hit, spec.closed_if), detail: `Addressed by ${where(hit, spec.closed_if)}.${extra}` };
    if (part) return { category: e.id, status: "partly open", bill_clause: part.id, ...sec(part, spec.partly_if), detail: `Partly addressed by ${where(part, spec.partly_if)}: ${spec.partly_note}.${extra}` };
    return { category: e.id, status: "open", bill_clause: null, detail: `Not addressed in the bill's text.${extra}` };
  });
}

// --------------------------------------------------------------------------- runs and estimates (§5c)

const EXCLUDE = "4260000:42101,4261000:42003";

/** The two runs, each a bill's own overlay command (existing model options; no new model input): HB 2186 as written
 *  (every municipality reached) and SB 1346 as written (the MPC's exclusions, with its 14-day deemed approval reported
 *  as a separate increment). The model applies the 14-day clock only with the MPC's exclusions (its pa_sb1346 variant
 *  is the SB 1346 clause), so the slow-review estimate for HB 2186 comes from the SB 1346 run: biased low. */
export function runSettings(pa: Snap): Record<"hb2186" | "sb1346", LeverSettings> {
  const base = (opts: Record<string, string>, provisions: LeverSettings["provisions"]): LeverSettings => ({
    schema_version: 1, kind: "glassbox.lever_settings", law_package_version: PACKAGE_VERSION,
    jurisdiction: { state_fips: pa.jurisdiction.state_fips, name: pa.jurisdiction.name }, source: { kind: "manual", snapshot_date: pa.snapshot_date },
    provisions, model_inputs: { set: [], options: opts }, model_pin: { model_code_sha256: MODEL_PIN.model_code_sha256, integration_commit: MODEL_PIN.integration_commit } });
  const adu = { id: "adu_by_right", lever: "adu_by_right", mapping: "option" as const, description: "ADUs by right, headlined on all ADU types (D-175)." };
  const clock = { id: "deadline_closed", lever: "permit_shot_clocks", mapping: "option" as const, description: "The 14-day ADU deemed approval (pa_sb1346), reported as its own increment." };
  return {
    hb2186: base({ "adu-headline": "all_types" }, [adu]),
    sb1346: base({ "exclude-places": EXCLUDE, "approval-clock": "pa_sb1346", "adu-headline": "all_types" },
      [adu, clock, { id: "coverage_gap_used", lever: "adu_by_right", mapping: "option", description: "Coverage gap as written: the MPC does not reach Philadelphia or Pittsburgh (--exclude-places)." }]),
  };
}

export const ALL_TYPES = "/adu_all_types_scenario/increment_vs_baseline/five_year_total";
export const CLOCK = "/approval_clock_scenario/increment_vs_baseline/five_year_total";
const get = (o: any, ptr: string) => ptr.split("/").slice(1).reduce((a, k) => (a == null ? undefined : a[k]), o);

export interface Estimate { bill: BillNo; category: string; kind: "clock_increment" | "difference_of_runs"; run_ids: string[]; p10: number; p50: number; p90: number; note: string;
  status: "biased low, pending rerun" | "current"; pending: string[] }

/** Inputs an estimate still waits on (data/pending_inputs.json): while any has not landed, the estimate is marked
 *  "biased low, pending rerun". */
export function pendingFor(category: string, pending = PENDING): string[] {
  return Object.entries(pending.inputs as Record<string, { landed: boolean; needed_by: string[] }>).filter(([, v]) => !v.landed && v.needed_by.includes(category)).map(([k]) => k);
}
/** An estimate is current only when its inputs have landed AND the runs it reads show them: the deemed-approval clock
 *  applied beyond detached ADUs in a run without the MPC exclusions (slow review), and rowhouse and attached lots no
 *  longer listed as a limit of the all-types runs (both estimates). A flag alone never relabels a number. */
export function runsShowInputs(category: string, runs: { hb2186: any; sb1346: any }): string[] {
  const missing: string[] = [];
  // Only HB 2186's own run (its command checked against its lever settings by the caller) counts as its reach.
  const clockRun = runs.hb2186?.approval_clock_scenario && !/--exclude-places/.test(runs.hb2186.reproduce?.command ?? "") ? runs.hb2186 : undefined;
  if (category === "slow_review" && (!clockRun || /detached/i.test(String(clockRun.approval_clock_scenario.target ?? ""))))
    missing.push("clock_all_adu_types (no run applies the deemed-approval clock to every ADU type under HB 2186's reach)");
  // The run files carry no structured list of eligible lot types; the all-types limits text is the only record.
  if ([runs.hb2186, runs.sb1346].some((r) => /rowhouse/i.test(String(r?.adu_all_types_scenario?.limits ?? ""))))
    missing.push("rowhouse_attached_lots (the all-types runs still list rowhouse and attached lots as not counted)");
  return missing;
}
const tag = (category: string, pending: any, runs: { hb2186: any; sb1346: any }) => {
  const flagged = pendingFor(category, pending);
  const p = flagged.length ? flagged : runsShowInputs(category, runs);  // inputs marked landed must also show in the runs
  return { status: (p.length ? "biased low, pending rerun" : "current") as Estimate["status"], pending: p };
};

/** Homes at stake for the open, modeled loopholes; checks that each run file is the one its lever settings describe. */
export function estimates(findings: Record<BillNo, Finding[]>, runs: { hb2186: any; sb1346: any }, lib: LibraryEntry[], pending = PENDING): Estimate[] {
  const out: Estimate[] = [];
  for (const bill of Object.keys(findings) as BillNo[]) {
    for (const f of findings[bill]) {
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
          note: "Homes a 14-day deemed approval adds (the clock's own increment, summed draw by draw): the homes at stake while review time stays open. Biased low for HB 2186 on two counts: the model applies the clock only where the MPC reaches (Philadelphia and Pittsburgh left out), and only to detached ADUs (the benchmark), not the other ADU types.",
          ...tag(f.category, pending, runs) });
      }
      if (m.kind === "exclusion") {
        const a = get(runs.hb2186, ALL_TYPES), b = get(runs.sb1346, ALL_TYPES);
        out.push({ bill, category: f.category, kind: "difference_of_runs", run_ids: [runs.hb2186.run_id, runs.sb1346.run_id], p10: a.p10 - b.p10, p50: a.p50 - b.p50, p90: a.p90 - b.p90,
          note: "All-types ADU increment with every municipality reached minus the same with Philadelphia and Pittsburgh excluded. The middle value is the difference of the two medians; the range is the difference of the 10th and 90th percentiles of the two runs, which share their draws (an approximation: the run files hold quantiles, not draws). Rowhouse and twin lots are not eligible ADU lots in the model, so the figure understates, most in Philadelphia.",
          ...tag(f.category, pending, runs) });
      }
    }
  }
  return out;
}
