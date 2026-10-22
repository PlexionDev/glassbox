/**
 * New Hampshire (LAW-MOTOR-BUILD.md L7; D-197): the L4-L6 contracts applied to New Hampshire, on the committed
 * fixture snapshots. Starter bills in New Hampshire's form (golden, byte-stable), every §4e check passing, settings
 * driving text and lever settings; the durability scan and estimate of the two starter bills; the reach and conflict
 * check (no class excluded, home rule procedural only).
 */

import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots, nhTargets, reachResultsNH, starterFor } from "../src/cli.ts";
import { checkLeverSettings, toModelCommand } from "../src/contract.ts";
import { docx } from "../src/docx.ts";
import { library, starterEstimates, starterRunSettings } from "../src/loopholes.ts";
import { starterEstimatesExtract, starterEstimatesHtml, verifyStarterExtract } from "../src/loophole_report.ts";
import { appendixHtml, billBlocks, billHtml } from "../src/render.ts";
import { buildNHStarterBill, checkNHStarterBill, paragraphOf } from "../src/starter_nh.ts";
import type { Kind } from "../src/starter.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SNAPS = loadSnapshots(true, "NH");
const NH = SNAPS[0];
const sha = (b: Buffer | string) => createHash("sha256").update(b).digest("hex");
const norm = (s: string) => s.replace(/\s+/g, " ").trim();
const NOTE = "Impact: not computed in this file; the PDF carries the impact appendix from one model run.";
const accept = process.env.GLASSBOX_LAW_ACCEPT_GOLDEN === "1";

for (const kind of ["adu", "missing_middle"] as Kind[]) {
  test(`golden NH ${kind} starter bill is byte-stable; every §4e check passes`, () => {
    const { bill, checks } = starterFor("NH", kind, {}, SNAPS);
    const now = { bill, checks, docx_sha256: sha(docx(billBlocks(bill, checks, NOTE), bill.header_footer)), html_sha256: sha(billHtml(bill, checks, NOTE, null)) };
    const golden = join(PKG, "fixtures/starter", `nh_${kind}_golden.json`);
    if (accept) writeFileSync(golden, JSON.stringify(now, null, 1) + "\n");
    assert.deepEqual(now, JSON.parse(readFileSync(golden, "utf8")), "rerun with GLASSBOX_LAW_ACCEPT_GOLDEN=1 only for an intended change");
    // A cross-act transplant is a question for counsel (D-201): flagged, never failed.
    // Questions for counsel (D-201) are flagged, never failed: cross-act transplants, reverse cross-references, RSA 674:73.
    assert.ok(checks.every((c) => c.status === "pass" || (c.status === "pending" && /number validator/.test(c.check)) || (c.status === "flag" && /cross-act|reverse cross-references|674:73|conflict treatment/.test(c.check))), JSON.stringify(checks));
  });
}

test("NH form: title, enacting clause, numbered sections, one amending line each, effective date per RSA 14:9-a", () => {
  const b = buildNHStarterBill("adu", {}, SNAPS);
  assert.equal(b.title, "relative to accessory dwelling units.");
  assert.deepEqual(b.parts.map((p) => p.label), ["1", "2", "3", "4", "5"]);
  assert.equal(b.parts[3]!.lead, "New Paragraph; Accessory Dwelling Units; Minimum Standards. Amend RSA 674:72 by inserting after paragraph XIII the following new paragraph:");
  assert.match(b.parts[0]!.lead, /^Accessory Dwelling Units; Parking\. Amend RSA 674:72, IV to read as follows:$/);
  assert.match(b.parts[2]!.lead, /Amend RSA 674:72 by inserting after paragraph XII the following new paragraph:$/);
  assert.equal(b.parts.at(-1)!.lead, "Effective Date. This act shall take effect 60 days after its passage.");
  const html = billHtml(b, checkNHStarterBill(b, NH), NOTE, null);
  assert.ok(html.includes("Be it Enacted by the Senate and House of Representatives in General Court convened:"));
  assert.ok(!/<u>/.test(html), "New Hampshire marks added words in bold italics, not underline");
  const mm = buildNHStarterBill("missing_middle", {}, SNAPS);
  assert.match(mm.parts[0]!.lead, /Amend RSA 674 by inserting after section 84 the following new subdivision:$/);
  assert.ok(mm.parts[0]!.paras.some((p) => p.text.startsWith("674:85 Definitions. As used in this subdivision:")));
});

test("amended paragraphs keep current law verbatim, mark removed words, and add only library text", () => {
  const b = buildNHStarterBill("adu", {}, SNAPS);
  const sec = NH.records.statute_section.find((s: any) => s.section === "674:72");
  const iv = b.parts[0]!.paras[0]!;
  const old = paragraphOf(sec.text, "IV")!.replace(/^IV\. /, "");
  assert.equal(norm(iv.marks!.filter((m) => m.mark !== "added").map((m) => m.text).join("").replace(/^IV\. /, "")), norm(old), "kept + removed = the current paragraph");
  assert.ok(iv.marks!.filter((m) => m.mark === "removed").every((m) => /parking/i.test(m.text)) && !/parking/i.test(iv.text));
  const vi = b.parts[1]!.paras[0]!;
  assert.equal(norm(vi.marks!.find((m) => m.mark === "removed")!.text), norm(paragraphOf(sec.text, "VI")!.replace(/^VI\. /, "")));
  const lib = new Map(SNAPS.flatMap((s: any) => s.records.clause).map((c: any) => [c.id, norm(c.text)]));
  assert.ok(lib.get(b.provenance[1]!.clause)!.includes(norm(vi.marks!.find((m) => m.mark === "added")!.text)), "the added words are the clause's");
  assert.deepEqual(b.provenance.map((r) => [r.provision, r.state, r.tier]), [["no_added_parking", "NH", "same state, enacted"], ["owner_occupancy_ban", "ME", "other state, enacted; transplanted from the Maine Revised Statutes (LD 1829) into RSA 674"], ["local_limits", "MT", "other state, enacted; transplanted from the Montana Code Annotated into RSA 674"],
    ["floor_clause", "NH", "template wording (project decision D-276); not official text; question for counsel"]]);
  const xiii = b.parts[2]!.paras[0]!.text;
  assert.match(xiii, /^XIII\. A municipality may not: \(a\) require that a lot .*; \(b\) assess impact fees .*; or \(c\) require a restrictive covenant .* This subparagraph \(c\) may not be construed/);
  for (const r of b.provenance) for (const a of r.adaptations) assert.ok(a.rule && typeof a.before === "string" && typeof a.after === "string");
});

test("settings drive the NH text and the lever-settings document", () => {
  const all = buildNHStarterBill("adu", {}, SNAPS);
  assert.equal(toModelCommand(all.lever_settings), "node cli/run.ts --state 33 --adu-headline all_types");
  assert.deepEqual(checkLeverSettings(all.lever_settings), []);
  const keepParking = buildNHStarterBill("adu", { include_no_added_parking: false }, SNAPS);
  assert.ok(!keepParking.parts.some((p) => p.id === "parking") && !/additional parking/.test(keepParking.parts.find((p) => p.id === "limits")!.paras[0]!.text));
  assert.equal(keepParking.lever_settings.provisions.find((p) => p.id === "owner_occupancy_ban")!.mapping, "not_modeled", "with one current-law option kept the run overstates");
  const none = buildNHStarterBill("adu", { include_no_added_parking: false, include_impact_fee_ban: false, include_covenant_ban: false }, SNAPS);
  assert.ok(!none.parts.some((p) => p.id === "limits"), "no item kept, no new paragraph");
  const mm2 = buildNHStarterBill("missing_middle", { max_units: 2, include_no_parking_minimums: false }, SNAPS);
  assert.equal(toModelCommand(mm2.lever_settings), "node cli/run.ts --state 33 --set middle_max_units=2");
  assert.ok(!/triplex|quadplex/i.test(mm2.parts[0]!.paras.map((p) => p.text).join(" ")) && mm2.title === "relative to duplex housing.");
  assert.throws(() => buildNHStarterBill("adu", { effective_days: 0 }, SNAPS), /between/);
  assert.throws(() => buildNHStarterBill("adu", { unknown: true } as never, SNAPS), /unknown setting/);
});

test("§4e checks fail on a paragraph that is not in the snapshot or a new section that already exists", () => {
  const b = buildNHStarterBill("adu", {}, SNAPS);
  const bad = structuredClone(b); bad.parts[0]!.lead = bad.parts[0]!.lead.replace("674:72, IV", "674:72, XL");
  assert.equal(checkNHStarterBill(bad, NH)[0]!.status, "fail");
  const mm = structuredClone(buildNHStarterBill("missing_middle", {}, SNAPS)); mm.parts[0]!.target = "RSA 674:72";
  assert.equal(checkNHStarterBill(mm, NH)[0]!.status, "fail");
  const snaps = structuredClone(SNAPS); const s = snaps[0].records.statute_section.find((x: any) => x.section === "674:72"); s.text = s.text.replace(/^VI\. .*$/m, "");
  assert.throws(() => buildNHStarterBill("adu", {}, snaps), /674:72, VI is not in the snapshot/);
});

test("impact appendix (NH): every number an anchor; reach line says no municipality is excluded", () => {
  const { bill, reachLimit, notes } = starterFor("NH", "adu", {}, SNAPS);
  const r = { p10: 1, p50: 2, p90: 3 };
  const counts = { central: Object.fromEntries(["lower_districts", "upper_districts", "counties"].map((k) => [k, { short_term_shortage: 1, areas: 2 }])) };
  const run = { run_id: "abcdefabcdef", reproduce: { model_code_sha256: "0123456789abcdef", command: "node cli/run.ts --state 33" }, law: { as_of: "2026-10-18" }, baseline: { five_year_total: r },
    adu_all_types_scenario: { increment_vs_baseline: { five_year_total: r } }, long_range_context: { counts: { baseline: counts, adu_benchmark: counts } } };
  const { html } = appendixHtml(bill, run, "docs/generated/runs/x.json", reachLimit, notes);
  const visible = html.replace(/<span class="[nk]"[^>]*>[^<]*<\/span>/g, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");
  assert.ok(!/\d/.test(visible), `bare digit in: ${visible.match(/.{0,30}\d.{0,30}/)?.[0]}`);
  assert.match(visible, /No municipality is excluded/);
  assert.match(visible, /already allows one accessory dwelling unit by right/);
  assert.ok(!/Philadelphia|Pittsburgh/.test(visible));
});

test("durability scan of the NH starter bills: open, partly open and closed, citing the closing paragraph", () => {
  const lib = library(SNAPS);
  const t = nhTargets(SNAPS, lib);
  const st = (k: number) => Object.fromEntries(t[k]!.findings.map((f) => [f.category, f.status]));
  assert.deepEqual(st(0), { fees: "closed", design_size: "partly open", owner_occupancy: "closed", parking: "closed", review_type: "open", decision_deadline: "open", utility: "open", str_deed: "closed",
    reclassification: "open", non_adoption: "closed", reasonable_regulation: "closed", coverage: "closed" });
  assert.deepEqual(st(1), { fees: "open", design_size: "closed", owner_occupancy: "closed", parking: "closed", review_type: "partly open", decision_deadline: "partly open", utility: "open", str_deed: "open",
    reclassification: "open", non_adoption: "closed", reasonable_regulation: "closed", coverage: "closed" });
  assert.match(t[1]!.notAssessed!, /^Not assessed for middle housing/);
  assert.match(t[1]!.findings.find((x) => x.category === "decision_deadline")!.detail, /Site plan review \(RSA 674:43\)/);
  const f = (k: number, c: string) => t[k]!.findings.find((x) => x.category === c)!;
  assert.equal(f(0, "fees").section, "RSA 674:72, XIII(b)");
  assert.equal(f(0, "str_deed").section, "RSA 674:72, XIII(c)");
  assert.equal(f(1, "parking").section, "RSA 674:86, II(g)");
  assert.equal(f(0, "design_size").section, "RSA 674:72, I (current law)", "a paragraph the bill leaves in force is cited as current law");
  assert.match(f(0, "coverage").detail, /No class of local government is outside the zoning title/);
});

test("NH estimate: slow review from the one run's clock increment, pending rerun, both bias directions; R14 anchors only", () => {
  const lib = library(SNAPS);
  const t = nhTargets(SNAPS, lib);
  const ls = starterRunSettings(t[0]!.bill);
  assert.equal(toModelCommand(ls), "node cli/run.ts --state 33 --approval-clock pa_sb1346 --adu-headline all_types");
  const run = { run_id: "0123456789ab", state_fips: "33", reproduce: { command: toModelCommand(ls), model_code_sha256: "0123456789abcdef" },
    adu_all_types_scenario: { increment_vs_baseline: { five_year_total: { p10: 30, p50: 50, p90: 90 } }, limits: "rowhouse lots not counted" },
    approval_clock_scenario: { target: "detached ADUs", increment_vs_baseline: { five_year_total: { p10: 2, p50: 9, p90: 24 } } } };
  const ests = starterEstimates(t, run, lib);
  assert.deepEqual(ests.map((e) => [e.bill, e.category, e.p50, e.pending, e.direction]), [["Starter bill: Accessory dwelling units", "decision_deadline", 9, true, "direction uncertain"]]);
  const ext = starterEstimatesExtract(ests, { nh_adu: run }, NH.snapshot_date);
  assert.deepEqual(verifyStarterExtract(ext, { nh_adu: run }), []);
  assert.ok(verifyStarterExtract({ ...ext, estimates: [{ ...ext.estimates[0], p50: 10 }] }, { nh_adu: run }).length > 0);
  const { html } = starterEstimatesHtml(ext, lib, "docs/generated/runs/nh_loopholes.json", "New Hampshire", "No digits here.");
  const visible = html.replace(/<span class="[nk]"[^>]*>[^<]*<\/span>/g, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");
  assert.ok(!/\d/.test(visible), `bare digit in: ${visible.match(/.{0,30}\d.{0,30}/)?.[0]}`);
});

test("NH reach and conflict check: every class reached, home rule procedural; conflicts with confidence; no preemption expected", () => {
  const [adu, mm] = reachResultsNH(SNAPS);
  for (const r of [adu!, mm!]) {
    assert.equal(r.reach.status, "pass");
    assert.deepEqual(r.reach.excluded, []);
    assert.ok(r.reach.rows.some((x) => /home rule charter/.test(x.local_government_class) && x.covered === "y" && /RSA 49-B:1/.test(x.basis)));
    assert.equal(r.preemption.status, "absent, not expected");
    assert.ok(r.conflicts.every((c) => ["low", "medium"].includes(c.confidence)));
  }
  assert.deepEqual(mm!.conflicts.map((c) => [c.id, c.status]), [["nh_site_plan_multifamily", "flagged"], ["nh_subdivision_condominium", "flagged"], ["nh_planning_board_deadline", "flagged"],
    ["nh_density_power", "context"], ["nh_onsite_parking", "context"]]);
  const golden = join(PKG, "fixtures/reach/nh_starters_reach_golden.json");
  if (accept) writeFileSync(golden, JSON.stringify([adu, mm], null, 1) + "\n");
  assert.deepEqual(JSON.parse(JSON.stringify([adu, mm])), JSON.parse(readFileSync(golden, "utf8")));
});

test("New Hampshire missing middle: § 603(g) carried by default; omitted parts logged; a dropped construction clause fails (D-201)", async () => {
  const { buildNHStarterBill, NH_TEMPLATES } = await import("../src/starter_nh.ts");
  const { loadSnapshots } = await import("../src/cli.ts");
  const S = loadSnapshots(true, "NH");
  const b = buildNHStarterBill("missing_middle", {}, S);
  assert.ok(b.parts.flatMap((p) => p.paras.map((x) => x.text)).some((t) => /^[IVX]+\. Nothing in this section shall be construed to affect a municipality's authority/.test(t)));
  assert.deepEqual(b.omitted.filter((o) => o.effect === "limits").map((o) => o.source), ["HB 2185 PN 2841 § 602(b)", "HB 2185 PN 2841 § 602(c)", "HB 2185 PN 2841 § 602(d)"]);
  const t = structuredClone(NH_TEMPLATES);
  const ns = t.bills.missing_middle.sections[0].new_sections[1];
  ns.provisions = ns.provisions.filter((p: any) => p.id !== "construction");
  assert.throws(() => buildNHStarterBill("missing_middle", {}, S, t), /§ 603\(g\) is left out with no logged setting/);
  const adu = buildNHStarterBill("adu", {}, S);
  assert.deepEqual(adu.omitted.map((o) => o.source), ["b", "c", "d", "f", "g", "h"].map((l) => `MCA 76-2-345 (2)(${l})`));
});

test("New Hampshire transplant: terms carried or mapped to RSA 672:10, references re-pointed to paragraphs (D-201)", async () => {
  const { buildNHStarterBill, checkNHStarterBill } = await import("../src/starter_nh.ts");
  const { loadSnapshots } = await import("../src/cli.ts");
  const S = loadSnapshots(true, "NH");
  const b = buildNHStarterBill("missing_middle", { include_planning_agency_review: true, include_proof_of_concurrency: true }, S);
  const text = b.parts.flatMap((p) => p.paras.map((x) => x.text)).join(" ");
  assert.match(text, /permitted under RSA 674:86, I\. /);
  assert.match(text, /a proposed development permitted under paragraph I and the impact/);
  assert.match(text, /"Application" means a proposed subdivision application[^.]*under this subdivision\./);
  assert.ok(!/this chapter|section 602|subsection \(a\)/.test(text));
  const c = checkNHStarterBill(b, S[0]).find((x) => x.check.startsWith("cross-act"))!;
  assert.equal(c.status, "flag");
  assert.match(c.detail, /"Municipality" mapped to RSA 672:10 "Municipality"/);
});


test("NH §4e (D-201): RSA 674:73 conforming amendment flagged; reverse cross-references listed", () => {
  const b = buildNHStarterBill("adu", {}, SNAPS);
  const checks = checkNHStarterBill(b, NH);
  const c = checks.find((x) => /674:73/.test(x.check))!;
  assert.equal(c.status, "flag");
  assert.match(c.detail, /applies RSA 674:72, IV through IX to detached ADUs; the bill changes or adds XIII/);
  assert.match(checks.find((x) => /reverse cross-references/.test(x.check))!.detail, /RSA 674:73 cites RSA 674:72, IV through IX/);
  const none = buildNHStarterBill("adu", { include_no_added_parking: false, include_impact_fee_ban: false, include_covenant_ban: false }, SNAPS);
  assert.equal(checkNHStarterBill(none, NH).find((x) => /674:73/.test(x.check))!.status, "pass", "only VI changed: inside IV through IX");
});


test("floor clause (D-276): NH reach check states it; the durability scan closes non-adoption by it", () => {
  const lib = library(SNAPS);
  const t = nhTargets(SNAPS, lib);
  for (const k of [0, 1]) assert.match(t[k]!.findings.find((x) => x.category === "non_adoption")!.detail, /^Addressed by RSA 674:(72, XIV|86, V)/);
});
