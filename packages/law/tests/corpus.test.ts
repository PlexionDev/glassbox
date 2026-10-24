/**
 * Law snapshot tests (LAW-MOTOR-BUILD.md §10): schema, citation validator, provenance completeness and coverage tier,
 * on the committed fixture snapshot and, when one has been acquired (uv run python -m pipeline.law.pa acquire), on the
 * real Pennsylvania snapshot in data/law/pa/.
 */

import "./masked-fixture.ts"; // D-284: masking machinery tested on the fixture list
import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { readdirSync } from "node:fs";
import { checkSnapshot, citationErrors, clauseErrors, coverageTier, provenanceErrors } from "../src/corpus.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const FIXTURE = JSON.parse(readFileSync(join(PKG, "fixtures/pa/snapshot_fixture.json"), "utf8"));
const LATEST = join(ROOT, "data/law/pa/latest.json");
const clone = () => structuredClone(FIXTURE);

const REF = Object.fromEntries(readdirSync(join(PKG, "fixtures/reference")).map((f) => [f, JSON.parse(readFileSync(join(PKG, "fixtures/reference", f), "utf8"))]));

test("fixture snapshots (PA and reference states) pass schema, citation, provenance, clause and coverage checks", () => {
  assert.deepEqual(checkSnapshot(FIXTURE), []);
  assert.equal(FIXTURE.coverage.tier, "partial", "the PA fixture holds a few sections only");
  for (const [f, s] of Object.entries(REF)) assert.deepEqual(checkSnapshot(s), [], f);
  assert.equal(REF["snapshot_tx_fixture.json"].coverage.tier, "limited");
});

test("clause provenance: every clause has a source record, verbatim text, the source's checksum; no lever on masked states", () => {
  const me = REF["snapshot_me_fixture.json"];
  assert.ok(me.records.clause.length > 0 && FIXTURE.records.clause.length > 0);
  const m = (f: (s: any) => void, src = FIXTURE) => { const s = structuredClone(src); f(s); return clauseErrors(s); };
  assert.ok(m((s) => { s.records.clause[0].source = "PA:nowhere"; }).some((e) => /not a record/.test(e)));
  assert.ok(m((s) => { s.records.clause[0].year = 2099; }).some((e) => /year/.test(e)));
  assert.ok(m((s) => { s.records.clause[0].text += " invented words"; }).some((e) => /verbatim/.test(e)));
  assert.ok(m((s) => { s.records.clause[0].provenance.document_sha256 = "0".repeat(64); }).some((e) => /checksum/.test(e)));
  assert.ok(m((s) => { const c = s.records.clause.find((x: { enacted: boolean }) => x.enacted); c.enacted = false; }).some((e) => /enacted/.test(e)));
  assert.ok(m((s) => { s.jurisdiction.abbr = "WA"; for (const c of s.records.clause) c.jurisdiction = "WA"; }, me).some((e) => /D-157/.test(e)));
  const d = structuredClone(FIXTURE); delete d.records.clause[0].source; assert.ok(checkSnapshot(d).length > 0, "schema requires a source");
});

test("citation validator: a cited section missing from the snapshot, or a quote not in it, fails", () => {
  const a = clone(); a.records.reach[0].citation.section = "9999";
  assert.ok(citationErrors(a).some((e: string) => /not in the snapshot/.test(e)));
  const b = clone(); b.records.drafting_rule[0].citation.quote = "words that are not in the statute";
  assert.ok(citationErrors(b).some((e: string) => /quote not found/.test(e)));
  const c = clone(); c.records.reach.find((r: { citation?: { code: string } }) => r.citation?.code === "bill").citation.section = "SB 1346 PN 1";
  assert.ok(citationErrors(c).length > 0, "a bill version that is not in the snapshot fails");
  const d = clone(); d.records.bill[0].versions[0].amends = ["53 Pa.C.S. 9999"];
  assert.ok(citationErrors(d).some((e: string) => /amends/.test(e)));
});

test("provenance: every record names a listed source; downloads carry checksums; not-used sources back nothing", () => {
  const a = clone(); delete a.records.statute_section[0].provenance.document_sha256;
  assert.ok(provenanceErrors(a).some((e: string) => /checksum/.test(e)));
  const b = clone(); b.records.reach[0].provenance.source_id = "openstates_bulk"; b.records.reach[0].provenance.terms_ref = "pipeline/law/sources.json#openstates_bulk";
  assert.ok(provenanceErrors(b).some((e: string) => /not used/.test(e)));
  const c = clone(); c.records.statute_section[0].provenance.source_id = "nowhere";
  assert.ok(provenanceErrors(c).some((e: string) => /not listed/.test(e)));
  const d = clone(); delete d.records.bill[0].provenance; assert.ok(checkSnapshot(d).length > 0, "schema requires provenance");
});

test("integrity: tampered text, a stray date, or an item claiming present without records fail", () => {
  const a = clone(); a.records.statute_section[0].text += " x"; assert.ok(checkSnapshot(a).some((e: string) => /text_sha256/.test(e)));
  const b = clone(); b.records.reach[0].provenance.snapshot_date = "2020-01-01"; assert.ok(checkSnapshot(b).some((e: string) => /snapshot date/.test(e)));
  const c = clone(); c.records.clause = c.records.clause.filter((x: { enacted: boolean }) => !x.enacted); c.records.bill = c.records.bill.filter((b: { enacted: boolean }) => !b.enacted); assert.ok(checkSnapshot(c).some((e: string) => /claims present/.test(e)));
  const d = clone(); d.records.drafting_rule = d.records.drafting_rule.filter((r: { rule_type: string }) => r.rule_type !== "amendment_marking");
  assert.ok(checkSnapshot(d).some((e: string) => /claims present/.test(e)), "drafting rules without amendment marking cannot be present");
});

test("101 Pa. Code citations: accepted only on rules entered by the project lead from personal reading (no stored text)", () => {
  const paul = { id: "PA:pa_lrb_x", jurisdiction: "PA", rule_type: "format", value: "In the project lead's words.", status: "present", entered_by: "the project lead from personal reading",
    citation: { code: "101 Pa. Code", section: "§ 13.1" }, provenance: { ...FIXTURE.records.drafting_rule.find((r: { id: string }) => r.id === "PA:pa_lrb_drafting_manual").provenance } };
  const a = clone(); a.records.drafting_rule.push(paul); assert.deepEqual(checkSnapshot(a), []);
  const b = clone(); const p2 = structuredClone(paul) as Record<string, unknown>; delete p2.entered_by; b.records.drafting_rule.push(p2);
  assert.ok(checkSnapshot(b).some((e: string) => /101 Pa\. Code/.test(e) || /limited source/.test(e)));
});

test("coverage tier follows §3d", () => {
  const it = (s: string) => ({ status: s, note: "" });
  const base = { zoning_enabling_statutes: it("present"), enacted_reforms: it("present"), introduced_bills: it("present"), drafting_rules: it("present"), reach_map: it("present") };
  assert.equal(coverageTier(base as never), "full");
  assert.equal(coverageTier({ ...base, enacted_reforms: it("not_collected") } as never), "partial");
  assert.equal(coverageTier({ ...base, zoning_enabling_statutes: it("limited"), enacted_reforms: it("not_collected"), drafting_rules: it("limited"), reach_map: it("not_collected") } as never), "bills_only");
  assert.equal(coverageTier({ zoning_enabling_statutes: it("limited"), enacted_reforms: it("limited"), introduced_bills: it("limited"), drafting_rules: it("limited"), reach_map: it("limited") } as never), "limited");
  const bad = clone(); bad.coverage.tier = "full"; assert.ok(checkSnapshot(bad).some((e: string) => /coverage tier/.test(e)));
});

test("reach map: the city rows are uncertain, each with the reading the model runs (project readings D-093, D-175; D-201)", () => {
  const r = (id: string) => FIXTURE.records.reach.find((x: { id: string }) => x.id === `PA:${id}`);
  for (const c of ["city_first_class", "city_second_class"]) {
    assert.deepEqual([r(`sb1346_${c}`).covered, r(`sb1346_${c}`).modeled_reading, r(`sb1346_${c}`).decision], ["uncertain", "n", "D-093"]); assert.match(r(`sb1346_${c}`).home_rule_caveat, /counsel/);
    assert.deepEqual([r(`hb2186_${c}`).covered, r(`hb2186_${c}`).modeled_reading, r(`hb2186_${c}`).decision], ["uncertain", "y", "D-175"]);
    assert.deepEqual([r(`mpc_${c}`).covered, r(`mpc_${c}`).modeled_reading], ["uncertain", "n"]);
    assert.equal(r(`hb2186_${c}`).provenance.confidence, "project_reading");
  }
  const bad = structuredClone(FIXTURE); delete bad.records.reach.find((x: { id: string }) => x.id === "PA:hb2186_city_first_class").modeled_reading;
  assert.ok(checkSnapshot(bad).some((e) => /uncertain without a modeled reading/.test(e)));
  assert.ok(!/ruling|Paul/.test(JSON.stringify(FIXTURE)), "no personal name, and no project decision printed as a ruling, in a generated snapshot");
});

for (const st of ["wa", "or", "mt", "me", "tx", "ca"]) {
  const latest = join(ROOT, "data/law", st, "latest.json");
  test(`acquired ${st.toUpperCase()} snapshot passes every check`, { skip: !existsSync(latest) && "not acquired (uv run python -m pipeline.law.states acquire)" }, () => {
    const snap = JSON.parse(readFileSync(join(ROOT, "data/law", st, JSON.parse(readFileSync(latest, "utf8")).snapshot), "utf8"));
    assert.deepEqual(checkSnapshot(snap), []);
    assert.equal(snap.coverage.tier, ["tx", "ca"].includes(st) ? "limited" : "partial");
  });
}

test("New Hampshire fixture snapshot (L7): schema, citations, provenance; reach map with no class excluded and home rule procedural", () => {
  const snap = JSON.parse(readFileSync(new URL("../fixtures/nh/snapshot_fixture.json", import.meta.url), "utf8"));
  assert.deepEqual(checkSnapshot(snap), []);
  assert.equal(snap.coverage.tier, "partial", "the fixture holds a few sections only");
  assert.ok(snap.records.reach.every((r: any) => r.covered === "y") && snap.records.reach.some((r: any) => /49-B/.test(r.local_government_class) && r.no_excluded_class));
  assert.equal(snap.coverage.items.reach_map.status, "present");
  const types = new Set(snap.records.drafting_rule.filter((r: any) => r.status === "present").map((r: any) => r.rule_type));
  for (const t of ["effective_date", "severability", "definitions", "amendment_marking", "title", "format"]) assert.ok(types.has(t), t);
  const noReach = structuredClone(snap); for (const r of noReach.records.reach) delete r.no_excluded_class;
  assert.ok(checkSnapshot(noReach).some((e) => /reach_map claims present/.test(e)), "a reach map that excludes nothing must say so with a citation");
});

test("acquired New Hampshire snapshot passes every check (L7: Full)", { skip: !existsSync(join(ROOT, "data/law/nh/latest.json")) && "not acquired (uv run python -m pipeline.law.nh acquire)" }, () => {
  const latest = JSON.parse(readFileSync(join(ROOT, "data/law/nh/latest.json"), "utf8"));
  const snap = JSON.parse(readFileSync(join(ROOT, "data/law/nh", latest.snapshot), "utf8"));
  assert.deepEqual(checkSnapshot(snap), []);
  const chapters = new Set(snap.records.statute_section.map((s: any) => s.chapter));
  for (const c of ["672", "673", "674", "675", "676", "677"]) assert.ok(chapters.has(c), c);
  assert.ok(snap.records.bill.some((b: any) => b.enacted) && snap.records.bill.some((b: any) => !b.enacted));
  for (const b of snap.records.bill.filter((x: any) => x.enacted && /\bAmend RSA \d/.test(x.versions.at(-1).text)))
    assert.ok(snap.records.clause.some((c: any) => c.source === b.id), `${b.number}: an enacted bill that amends the RSA yields no clause`);
  assert.equal(snap.coverage.tier, "full", "statute plus enacted-bill conventions (coordinator, L7), reach map, enacted reforms");
});

test("acquired Pennsylvania snapshot passes every check", { skip: !existsSync(LATEST) && "no acquired snapshot (uv run python -m pipeline.law.pa acquire)" }, () => {
  const latest = JSON.parse(readFileSync(LATEST, "utf8"));
  const snap = JSON.parse(readFileSync(join(ROOT, "data/law/pa", latest.snapshot), "utf8"));
  assert.deepEqual(checkSnapshot(snap), []);
  const bills = new Set(snap.records.bill.map((b: { number: string }) => b.number));
  for (const n of ["HB 2186", "SB 1346", "HB 2185", "HB 2155", "HB 2109"]) assert.ok(bills.has(n), n);
  const codes = new Set(snap.records.statute_section.map((s: { code: string }) => s.code));
  for (const c of ["MPC", "53 Pa.C.S.", "1 Pa.C.S."]) assert.ok(codes.has(c), c);
  assert.equal(snap.coverage.tier, "full", "D-186: Full with 1 Pa.C.S. + observed conventions, manual limited");
  assert.match(snap.coverage.items.drafting_rules.note, /Disallow/);
});
