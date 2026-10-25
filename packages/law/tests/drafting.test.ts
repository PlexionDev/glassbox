/**
 * Drafting conventions knowledge base (GENERATORS-SPEC Part 1, Agent A; PLAN-A section 3; D-291).
 *
 * Structure check: both profiles match their schema; every count is recomputed here from the committed sample fixtures
 * (an independent implementation of pipeline/law/drafting_kb.py's field semantics) and must equal the stored count;
 * every convention holds for at least the threshold share of the compile set and of the 10 holdout bills; every
 * evidence quote is under 15 words and verbatim in its cited source segment; the sample keeps the selection rule's
 * shape (30 bills, 15 House and 15 Senate, 20 enacted, 10 holdout, evidence bills never held out); the Pennsylvania
 * starter bills (ADU, missing middle, and a custom setting) pass every applicable rule, with known gaps listed and
 * required to still fail (so the list shrinks when the generator is fixed).
 * Style check (D-291): no em dash or en dash anywhere in the knowledge base, its notes, its fixtures or generated text;
 * the official heading form (a period and two hyphens) only in generated bill text and in the statewide profile's
 * form, pattern and quote fields.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots } from "../src/cli.ts";
import { FLOOR_CAVEAT, floorText } from "../src/floor.ts";
import { validate } from "../src/jsonschema.ts";
import { buildStarterBill, HEADER_FOOTER, AI_USE, type StarterBill } from "../src/starter.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const read = (p: string) => readFileSync(join(PKG, p), "utf8");
const json = (p: string) => JSON.parse(read(p));
const SCHEMA = json("schemas/drafting-conventions.schema.json");
const PA = json("data/drafting/pa.json");
const LOCAL = json("data/drafting/pa_local.json");
const SAMPLE = json("fixtures/drafting/pa_sample.json");
const LSAMPLE = json("fixtures/drafting/pa_local_sample.json");
const LSTAT = json("fixtures/drafting/pa_local_statutes.json");
const SNAPFX = read("fixtures/pa/snapshot_fixture.json");
const DASH = /[–—]/;
const HEADING_DASH = ".--";

type Seg = Record<string, any>;
type Rec = { id: string; role?: string; chamber?: string; enacted?: boolean; target?: string; segments: Seg };

function items(seg: Seg, field: string): string[] | number {
  if (field.startsWith("count:")) return Number(seg.counts?.[field.slice(6)] ?? 0);
  if (field.startsWith("window:")) return [...(seg.windows?.[field.slice(7)] ?? [])];
  const one = (k: string) => (seg[k] ? [seg[k] as string] : []);
  const leads: string[] = seg.leads ?? [];
  const amend = leads.filter((l) => / (?:is|are) (?:amended|repealed)/.test(l));
  const sections: string[] = seg.sections ?? [];
  const f: Record<string, string[]> = { head: one("head"), head_end: one("head_end"), title: one("title"), ordaining: one("ordaining"), last_section: one("last_section"),
    leads, amend, amend_first: amend.slice(0, 1), amend_rest: amend.slice(1), sections, sections_first: sections.slice(0, 1) };
  if (!(field in f)) throw new Error(`unknown field ${field}`);
  return f[field]!;
}

function holds(seg: Seg, field: string, mode: string, pattern: string): boolean {
  const v = items(seg, field);
  if (typeof v === "number") return mode === "some" ? v > 0 : v === 0;
  const rx = new RegExp(pattern);
  if (mode === "some") return v.some((s) => rx.test(s));
  if (mode === "every") return v.length > 0 && v.every((s) => rx.test(s));
  if (mode === "none") return !v.some((s) => rx.test(s));
  if (mode === "every_not") return v.length > 0 && !v.some((s) => rx.test(s));
  throw new Error(mode);
}

function applies(r: Rec, rule: any): boolean {
  const a = rule.applies_to ?? {};
  if (a.targets && !a.targets.includes(r.target)) return false;
  if ("enacted" in a && r.enacted !== a.enacted) return false;
  return (a.requires ?? []).every((c: any) => holds(r.segments, c.field, c.mode, c.pattern));
}

function tally(recs: Rec[], rule: any, f: { field: string; mode: string; pattern: string }): Record<string, [number, number]> {
  const groups: Record<string, Rec[]> = { compile: recs.filter((r) => (r.role ?? "compile") === "compile"), holdout: recs.filter((r) => r.role === "holdout") };
  if (recs.some((r) => r.chamber)) {
    groups.compile_house = groups.compile!.filter((r) => r.chamber === "H");
    groups.compile_senate = groups.compile!.filter((r) => r.chamber === "S");
  }
  const out: Record<string, [number, number]> = {};
  for (const [g, rs] of Object.entries(groups)) {
    const app = rs.filter((r) => applies(r, rule));
    out[g] = [app.filter((r) => holds(r.segments, f.field, f.mode, f.pattern)).length, app.length];
  }
  return out;
}

const segStrings = (seg: Seg): string[] => [seg.head, seg.head_end, seg.title, seg.ordaining, seg.last_section, ...(seg.leads ?? []), ...(seg.sections ?? []),
  ...Object.values(seg.windows ?? {}).flat()].filter((x): x is string => typeof x === "string");

const BILLS: Rec[] = SAMPLE.bills;
const ORDS: Rec[] = LSAMPLE.ordinances.map((o: any) => ({ ...o, role: "compile" }));

test("both profiles match the drafting-conventions schema", () => {
  for (const [name, doc] of [["pa", PA], ["pa_local", LOCAL]] as const) assert.deepEqual(validate(SCHEMA, doc), [], name);
});

test("the sample keeps the selection rule's shape", () => {
  assert.equal(BILLS.length, 30);
  assert.equal(BILLS.filter((b) => b.chamber === "H").length, 15);
  assert.equal(BILLS.filter((b) => b.chamber === "S").length, 15);
  assert.equal(BILLS.filter((b) => b.enacted).length, 20);
  assert.equal(BILLS.filter((b) => b.role === "holdout").length, 10);
  const never = new Set(["PA:2021:Act97", "PA:2024:Act44", "PA:2026:Act58", "PA:2025-2026:SB1346:PN 1747"]);
  assert.ok(BILLS.every((b) => !(never.has(b.id) && b.role === "holdout")), "evidence bills are never held out");
  assert.deepEqual(PA.sample.bills.map((b: any) => [b.id, b.role]), BILLS.map((b) => [b.id, b.role]));
  assert.ok(ORDS.length <= 10 && ORDS.length > 0, "at most 10 ordinances (D-291)");
  for (const r of [...BILLS, ...ORDS]) for (const s of segStrings(r.segments)) assert.ok(s.length > 0, r.id);
});

test("every count is recomputed from the fixtures and every convention meets the threshold", () => {
  for (const [doc, recs] of [[PA, BILLS], [LOCAL, ORDS]] as const) {
    for (const rule of doc.rules) {
      if (rule.kind === "convention" || rule.kind === "absence") {
        const got = tally(recs, rule, rule);
        assert.deepEqual(got, rule.observed, rule.id);
        for (const g of ["compile", "holdout"]) {
          const [m, n] = got[g]!;
          if (n) assert.ok(m / n >= doc.threshold, `${rule.id}: ${g} ${m}/${n}`);
        }
        assert.ok(got.compile![1] > 0, `${rule.id}: applies to no compile bill`);
      } else if (rule.kind === "variant") {
        for (const f of rule.forms) assert.deepEqual(tally(recs, rule, f), f.observed, `${rule.id}/${f.id}`);
      } else {
        assert.equal(rule.observed, undefined, rule.id);
      }
    }
  }
});

test("evidence quotes are under 15 words and verbatim in their cited source", () => {
  const byId = new Map<string, Rec>([...BILLS, ...ORDS].map((r) => [r.id, r]));
  const statutes: Record<string, string> = Object.fromEntries(LSTAT.sections.map((s: any) => [s.id, s.opening]));
  const statuteText = (src: string): string => {
    if (src.startsWith("1 Pa.C.S.")) return SNAPFX.replace(/\\n/g, " ");
    if (src.startsWith("MPC § 609")) return statutes["PA:MPC:609"]!;
    if (src.startsWith("MPC § 610")) return statutes["PA:MPC:610"]!;
    if (src.startsWith("8 Pa.C.S.")) return statutes["PA:8PaCS:3301.1-3301.2"]!;
    throw new Error(`no statute text for ${src}`);
  };
  let n = 0;
  for (const doc of [PA, LOCAL]) for (const rule of doc.rules) {
    for (const e of [...(rule.evidence ?? []), ...(rule.forms ?? []).flatMap((f: any) => f.evidence)]) {
      n++;
      assert.ok(e.quote.split(/\s+/).length < 15, `${rule.id}: ${e.quote}`);
      const rec = byId.get(e.source);
      if (rec) assert.ok(segStrings(rec.segments).some((s) => s.includes(e.quote)), `${rule.id}: quote not verbatim in ${e.source}`);
      else assert.ok(statuteText(e.source).includes(e.quote), `${rule.id}: quote not verbatim in ${e.source}`);
      if (rec) assert.equal(rec.role ?? "compile", "compile", `${rule.id}: evidence from a holdout bill`);
    }
  }
  assert.ok(n >= 30, `only ${n} quotes`);
});

// ---------------------------------------------------------------------------------------------- starter bills

const SNAPS = loadSnapshots(true);
const STARTERS: [string, StarterBill][] = [
  ["adu", buildStarterBill("adu", {}, SNAPS)],
  ["missing_middle", buildStarterBill("missing_middle", {}, SNAPS)],
  ["adu custom (30-day deadline, no added-parking clause)", buildStarterBill("adu", { deadline_days: 30, include_no_added_parking: false }, SNAPS)],
];
const rule = (id: string) => { const r = PA.rules.find((x: any) => x.id === id); assert.ok(r, id); return r; };

/** The printed bill text as render.ts lays it out: caption, title, enacting clause, each act section. */
function billText(b: StarterBill): { head: string; leads: string[]; last: string; paras: string[] } {
  const leads = b.parts.filter((p) => p.kind !== "effective").map((p) => `${p.label} ${p.lead}`);
  const eff = b.parts.find((p) => p.kind === "effective")!;
  return { head: `AN ACT ${b.title} The General Assembly of the Commonwealth of Pennsylvania hereby enacts as follows:`, leads,
    last: `${eff.label} ${eff.lead}`, paras: b.parts.flatMap((p) => p.paras.map((x) => x.text)) };
}

// Known gaps between the starter generator and the observed conventions (REVIEW.md, G4 follow-ups). Each must still
// fail here; remove it when the generator is fixed.
const KNOWN_GAPS = new Set(["pa_title_amending_act"]);

for (const [name, bill] of STARTERS) {
  test(`starter bill (${name}) passes the statewide conventions`, () => {
    const t = billText(bill);
    const seg: Seg = { head: t.head, head_end: t.head.slice(-600), leads: t.leads, last_section: t.last, counts: {
      severability: (t.paras.join(" ").match(/severab/gi) ?? []).length,
      general_repeal: (t.paras.join(" ").match(/(?:all|any) acts? (?:and|or) parts of acts (?:are|is) (?:hereby )?repealed/gi) ?? []).length } };
    const rec: Rec = { id: name, target: "act", enacted: false, segments: seg };
    const ids = ["pa_title_amending_act", "pa_title_subject_phrase", "pa_enacting_clause", "pa_act_sections_numbered", "pa_lead_first_mention_act",
      "pa_lead_later_mention_act", "pa_lead_closing_words", "pa_effective_date_last", "pa_no_severability_clause", "pa_no_general_repealer"];
    for (const id of ids) {
      const r = rule(id);
      if (!applies(rec, r)) continue;
      const ok = holds(seg, r.field, r.mode, r.pattern);
      if (KNOWN_GAPS.has(id)) assert.equal(ok, false, `${id} now passes: remove it from KNOWN_GAPS`);
      else assert.ok(ok, `${name}: ${id}`);
    }
    // The MPC's own definition form (comma inside the quotes) in § 107.
    const defs = bill.parts.filter((p) => p.target === "MPC 107").flatMap((p) => p.paras.map((x) => x.text)).filter((x) => x.startsWith("\""));
    assert.ok(defs.length > 0 && defs.every((x) => /^"[^"]+," [a-z]/.test(x)), `${name}: MPC § 107 definition form`);
    // Floor clause (D-276) byte equal to the knowledge base form; counsel caveat equal to the package's text.
    const floor = t.paras.filter((x) => x.includes("establish minimum standards"));
    assert.equal(floor.length, 1, `${name}: one floor clause`);
    const letter = /^\(([a-z])\) /.exec(floor[0]!)![1]!;
    const heading = floor[0]!.includes("Minimum standards.--");
    assert.equal(floor[0], floorText("PA", letter, heading));
    if (heading) assert.equal(floor[0], rule("pa_floor_clause").form.replace("{letter}", letter));
  });
}

test("the counsel caveat and floor clause in the knowledge base are the package's own text", () => {
  assert.equal(rule("pa_counsel_caveat").form, FLOOR_CAVEAT);
  assert.equal(rule("pa_floor_clause").form, floorText("PA", "{letter}", true));
  const local = LOCAL.rules.find((r: any) => r.id === "pa_local_no_floor_clause");
  assert.equal(local.form, "", "no floor clause in a local ordinance (D-291)");
  assert.ok(LOCAL.rules.some((r: any) => r.id === "pa_local_solicitor_caveat" && /municipal solicitor/.test(r.form)));
});

// ---------------------------------------------------------------------------------------------- style (D-291)

test("style: no em or en dash anywhere; the heading form only in bill text", () => {
  const files = ["data/drafting/pa.json", "data/drafting/pa_local.json", "data/drafting/REVIEW.md", "data/drafting/SPOT-CHECK.md",
    "fixtures/drafting/pa_sample.json", "fixtures/drafting/pa_local_sample.json", "fixtures/drafting/pa_local_statutes.json", "schemas/drafting-conventions.schema.json"];
  for (const f of files) assert.ok(!DASH.test(read(f)), `${f}: em or en dash`);
  const prose: string[] = [];
  for (const doc of [PA, LOCAL]) for (const r of doc.rules) prose.push(r.rule);
  prose.push(read("data/drafting/REVIEW.md"), read("data/drafting/SPOT-CHECK.md"), ...LOCAL.rules.map((r: any) => r.form ?? ""), PA.coverage_note, LOCAL.coverage_note);
  for (const p of prose) assert.ok(!p.includes(HEADING_DASH), `heading form outside bill text: ${p.slice(0, 80)}`);
  const template = LOCAL.rules.find((r: any) => r.id === "pa_local_template").form as string;
  assert.ok(!/[-–—]/.test(template), "the ordinance template carries no dash of any kind");
  for (const [name, b] of STARTERS) {
    const t = billText(b);
    for (const s of [t.head, ...t.leads, t.last, ...t.paras]) assert.ok(!DASH.test(s), `${name}: em or en dash in bill text`);
    for (const s of [b.header_footer, b.ai_use, b.disclaimer ?? ""]) {
      assert.ok(!DASH.test(s), `${name}: em or en dash in prose`);
      assert.ok(!s.includes(HEADING_DASH), `${name}: heading form in prose`);
    }
  }
  assert.ok(!DASH.test(HEADER_FOOTER + AI_USE + FLOOR_CAVEAT));
});
