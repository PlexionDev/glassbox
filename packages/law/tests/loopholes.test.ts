/**
 * Loophole finder (LAW-MOTOR-BUILD.md §5, §10): library seeded with documented cases, every case and closing clause
 * found verbatim in official text; the scan of HB 2186 and SB 1346; estimates reproduce from the run IDs; no number
 * outside an R14 anchor; neutral, banned-word-free wording; masked states refused.
 */

import "./masked-fixture.ts"; // D-284: masking machinery tested on the fixture list
import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots } from "../src/cli.ts";
import { checkLeverSettings, toModelCommand } from "../src/contract.ts";
import { estimates, library, loopholeRecords, PENDING, runSettings, scan, type BillNo, type Finding } from "../src/loopholes.ts";
import { DISCLAIMER, durabilityDocument, estimatesExtract, estimatesHtml, reportHtml, verifyExtract } from "../src/loophole_report.ts";
import { validate } from "../src/jsonschema.ts";
import { SNAPSHOT_SCHEMA } from "../src/corpus.ts";
import { textFailures } from "../tools/rules.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SNAPS = loadSnapshots(true);
const LIB = library(SNAPS);
const FIND = { "HB 2186": scan("HB 2186", SNAPS, LIB), "SB 1346": scan("SB 1346", SNAPS, LIB) } as Record<BillNo, Finding[]>;
const status = (b: BillNo) => Object.fromEntries(FIND[b].map((f) => [f.category, f.status]));
const range = (p10: number, p50: number, p90: number) => ({ p10, p50, p90 });
const RUNS = {
  hb2186: { run_id: "aaaaaaaaaaaa", state_fips: "42", reproduce: { command: "make setup && make data && node cli/run.ts --state 42 --adu-headline all_types", model_code_sha256: "99eac08e40e383d7" },
    adu_all_types_scenario: { increment_vs_baseline: { five_year_total: range(4000, 7000, 11000) } } },
  sb1346: { run_id: "bbbbbbbbbbbb", state_fips: "42", reproduce: { command: "make setup && make data && node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types", model_code_sha256: "99eac08e40e383d7" },
    adu_all_types_scenario: { increment_vs_baseline: { five_year_total: range(3900, 6800, 10700) } }, approval_clock_scenario: { increment_vs_baseline: { five_year_total: range(20, 80, 210) } } },
};

test("library: twelve categories (slow review split in two; reclassification, non-adoption, reasonable regulation; D-201), each case and closing clause verbatim in official enacted text, honest grades", () => {
  assert.equal(LIB.length, 12);
  for (const e of LIB) {
    if (!e.cases.length) { assert.match(e.no_case!, /No documented case found/); assert.equal(e.grade, null); continue; }
    assert.ok(["strong", "limited"].includes(e.grade!), e.id);
    for (const r of [...e.cases, ...e.closing]) { assert.ok(r.enacted && r.quote.split(/\s+/).length < 15, r.source); }
    assert.ok(e.closing.length > 0 || e.no_closing, `${e.id} has closing clauses or says it has none`);
  }
  assert.equal(LIB.find((e) => e.id === "utility")!.cases.length, 0);
  for (const r of loopholeRecords(LIB, "2026-10-18")) assert.deepEqual(validate({ $defs: SNAPSHOT_SCHEMA["$defs"], $ref: "#/$defs/loophole" } as never, r), []);
});

test("a case whose quote is not in the cited clause is refused", () => {
  const broken = structuredClone(SNAPS); const c = broken.flatMap((s: any) => s.records.clause).find((x: any) => x.id === "MT:MCA:76-2-345:MCA 76-2-345 (2)");
  c.text = "nothing to see";
  assert.throws(() => library(broken), /quote not in/);
});

test("scan: HB 2186 and SB 1346 provisions against the twelve categories", () => {
  assert.deepEqual(status("HB 2186"), { fees: "open", design_size: "partly open", owner_occupancy: "closed", parking: "closed", review_type: "partly open", decision_deadline: "open", utility: "open", str_deed: "open", reclassification: "open", non_adoption: "partly open", reasonable_regulation: "closed", coverage: "partly open" });
  assert.deepEqual(status("SB 1346"), { fees: "partly open", design_size: "partly open", owner_occupancy: "closed", parking: "closed", review_type: "partly open", decision_deadline: "partly open", utility: "partly open", str_deed: "open", reclassification: "open", non_adoption: "partly open", reasonable_regulation: "open", coverage: "open" });
  assert.match(FIND["SB 1346"].find((f) => f.category === "reasonable_regulation")!.detail, /subject to reasonable regulation/);
  // Slow review split (D-201): SB 1346's deadline applies only with an existing house, and the land-development
  // conflict the reach check flags keeps both review findings partly open.
  const dl = FIND["SB 1346"].find((f) => f.category === "decision_deadline")!;
  assert.match(dl.detail, /603\.2\(b\)/); assert.match(dl.detail, /only where a house already exists/); assert.match(dl.detail, /Subdivision and land development review \(MPC 107\)/);
  assert.match(FIND["SB 1346"].find((f) => f.category === "review_type")!.detail, /^Addressed by PN 1747 Section 603\.2\(b\)\. Partly open while the reach check flags/);
  assert.match(FIND["HB 2186"].find((f) => f.category === "str_deed")!.detail, /private deed restrictions/);
  assert.equal(LIB.find((e) => e.id === "coverage")!.grade, "limited");
});

test("scan patterns need a negation: a clause that permits the practice does not close it", () => {
  const snaps = structuredClone(SNAPS);
  const cl = snaps[0].records.clause.filter((c: any) => c.source.endsWith(":HB2186") && c.source_version === "PN 3373");
  for (const c of cl) c.text = c.text.replace(/may not require owner-occupancy requirements/g, "may require owner-occupancy requirements")
    .replace(/Additional off-street parking shall not be required/g, "Additional off-street parking shall be required")
    .replace(/may not require those off-street parking spaces/g, "may require those off-street parking spaces");
  const st = Object.fromEntries(scan("HB 2186", snaps, LIB).map((f) => [f.category, f.status]));
  assert.equal(st.owner_occupancy, "open"); assert.equal(st.parking, "open");
});

test("estimates: the two runs are the bills' own commands; numbers follow from the runs and reproduce from the run IDs", () => {
  const docs = runSettings(SNAPS[0]);
  for (const d of Object.values(docs)) assert.deepEqual(checkLeverSettings(d), []);
  assert.equal(toModelCommand(docs.hb2186), "node cli/run.ts --state 42 --adu-headline all_types");
  assert.equal(toModelCommand(docs.sb1346), "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types");
  const ests = estimates(FIND, RUNS, LIB);
  assert.deepEqual(ests.map((e) => [e.bill, e.category, e.p10, e.p50, e.p90]), [["HB 2186", "decision_deadline", 20, 80, 210], ["SB 1346", "coverage", 100, 200, 300]]);
  const ext = estimatesExtract(ests, RUNS, "2026-10-18");
  assert.deepEqual(verifyExtract(ext, RUNS), []);
  const tampered = structuredClone(ext); tampered.estimates[1].p50 += 1;
  assert.ok(verifyExtract(tampered, RUNS).length > 0);
  const other = structuredClone(RUNS); other.sb1346.run_id = "cccccccccccc";
  assert.ok(verifyExtract(ext, other).some((e) => /run ID/.test(e)), "a different run does not reproduce the estimate");
});

test("estimates page: every number is an R14 anchor; wording neutral and free of banned words", () => {
  const ext = estimatesExtract(estimates(FIND, RUNS, LIB), RUNS, "2026-10-18");
  const page = estimatesHtml(ext, LIB, "docs/generated/runs/x.json");
  const visible = page.html.replace(/<span class="[nk]"[^>]*>[^<]*<\/span>/g, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");
  assert.ok(!/\d/.test(visible), visible.match(/.{0,40}\d.{0,40}/)?.[0] ?? "");
  const report = reportHtml(LIB, FIND, page.body, estimates(FIND, RUNS, LIB), "2026-10-18");
  assert.ok(report.includes(page.body), "the report embeds the checked page verbatim");
  assert.deepEqual(textFailures(report.replace(/"[^"]*"/g, " ").replace(/<[^>]+>/g, " "), "report", true), []);
  assert.match(report, /Not legal advice/); assert.ok(report.includes(DISCLAIMER));
});

test("golden loophole findings and library are byte-stable (fixture snapshots)", () => {
  const now = JSON.stringify({ library: LIB, findings: FIND, records: loopholeRecords(LIB, SNAPS[0].snapshot_date) }, null, 1) + "\n";
  const golden = join(PKG, "fixtures/loopholes/pa_loopholes_golden.json");
  if (process.env.GLASSBOX_LAW_ACCEPT_GOLDEN === "1") writeFileSync(golden, now);
  assert.equal(now, readFileSync(golden, "utf8"));
});

test("HB 2185 (D-274): scanned for the general categories, golden findings; no estimate from the ADU runs", () => {
  const f = scan("HB 2185", SNAPS, LIB);
  assert.equal(f.length, LIB.length);
  const now = JSON.stringify({ findings: f }, null, 1) + "\n";
  const golden = join(PKG, "fixtures/loopholes/pa_hb2185_loopholes_golden.json");
  if (process.env.GLASSBOX_LAW_ACCEPT_GOLDEN === "1") writeFileSync(golden, now);
  assert.equal(now, readFileSync(golden, "utf8"));
  assert.match(f.find((x) => x.category === "coverage")!.detail, /project reading \(D-228\)/);
  const all = { ...FIND, "HB 2185": f } as Record<BillNo, Finding[]>;
  assert.ok(estimates(all, RUNS, LIB).every((e) => e.bill !== "HB 2185"));
  const report = reportHtml(LIB, all, null, [], "2026-10-18");
  assert.match(report, /<h2>HB 2185 \(PN 2841\)<\/h2>\n<p>Not assessed for middle housing/);
  assert.deepEqual(textFailures(report.replace(/"[^"]*"/g, " ").replace(/<[^>]+>/g, " "), "report", true), []);
});

test("masked states (D-157) and runs from another command are refused", () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-loop-"));
  try {
    const cli = join(PKG, "src/cli.ts");
    const run = (hb: any, sb: any) => {
      writeFileSync(join(dir, "hb.json"), JSON.stringify(hb)); writeFileSync(join(dir, "sb.json"), JSON.stringify(sb));
      try { execFileSync(process.execPath, [cli, "loopholes", "--fixture", "--run-hb", join(dir, "hb.json"), "--run-sb", join(dir, "sb.json"), "--out", join(dir, "out")], { stdio: "pipe" }); return ""; }
      catch (e: any) { return String(e.stderr); }
    };
    assert.match(run({ ...RUNS.hb2186, state_fips: "53" }, RUNS.sb1346), /masked/);
    assert.match(run({ ...RUNS.hb2186, reproduce: { ...RUNS.hb2186.reproduce, command: "node cli/run.ts --state 42 --adu-headline all_types --set x=1" } }, RUNS.sb1346), /not made by/);
    assert.equal(run(RUNS.hb2186, RUNS.sb1346), "");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("estimates carry a pending flag and a two-sided bias list; conflicting biases read 'direction uncertain' (D-201)", async () => {
  const { statusText } = await import("../src/loopholes.ts");
  const ests = estimates(FIND, RUNS, LIB);
  assert.ok(ests.length === 2 && ests.every((e) => e.pending && e.pending_inputs.length > 0));
  for (const e of ests) {
    assert.ok(e.biases.some((b) => b.direction === "low") && e.biases.some((b) => b.direction === "high"), JSON.stringify(e.biases));
    assert.equal(e.direction, "direction uncertain");
    assert.equal(statusText(e), "direction uncertain; pending rerun");
  }
  // The high side lists the open loopholes the model does not price for that bill.
  const hb = ests.find((e) => e.bill === "HB 2186")!;
  assert.ok(hb.biases.some((b) => b.direction === "high" && /^Fees set high enough to stop projects \(open\)/.test(b.reason)));
  assert.ok(!PENDING.inputs.rowhouse_attached_lots.landed && !PENDING.inputs.clock_all_adu_types.landed, "flip these only when the inputs are merged");
  const landed = structuredClone(PENDING); for (const v of Object.values(landed.inputs) as any[]) v.landed = true;
  // A flag alone never relabels a number: the runs must show the inputs.
  const today = structuredClone(RUNS) as any;
  today.sb1346.approval_clock_scenario.target = "ADU benchmark (detached ADUs)"; today.hb2186.adu_all_types_scenario.limits = "rowhouse lots are not eligible";
  assert.ok(estimates(FIND, today, LIB, landed).every((e) => e.pending));
  const rerun = structuredClone(RUNS) as any;
  rerun.hb2186.approval_clock_scenario = { target: "every ADU type", increment_vs_baseline: { five_year_total: { p10: 30, p50: 120, p90: 300 } } };
  // With the inputs in, the low side is gone; the open loopholes still push high.
  assert.ok(estimates(FIND, rerun, LIB, landed).every((e) => !e.pending && e.direction === "biased high"));
});

test("durability document for the briefs: schema-valid; the committed copy matches the schema", () => {
  const schema = JSON.parse(readFileSync(join(PKG, "schemas/durability-comparison.schema.json"), "utf8"));
  const doc = durabilityDocument(LIB, FIND, estimates(FIND, RUNS, LIB), "2026-10-18", "0.0.0");
  assert.deepEqual(validate(schema, doc), []);
  assert.deepEqual(doc.differences.map((d: any) => [d.label.split(" ")[0], d.wider.bill, d.wider.status, d.narrower_status]),
    [["Fees", "HB 2186", "open", "partly open"], ["No", "HB 2186", "open", "partly open"], ["Utility", "HB 2186", "open", "partly open"], ["Open-ended", "SB 1346", "open", "closed"], ["Partial-coverage", "SB 1346", "open", "partly open"]]);
  assert.equal(doc.differences.find((d: any) => d.label.startsWith("Partial")).caveat, "home-rule question for counsel");
  assert.ok(doc.estimates.every((e: any) => e.direction === "direction uncertain" && e.pending === true && e.biases.length > 1));
  assert.ok(doc.too_high.some((x: any) => x.bill === "HB 2186" && /^Fees set high/.test(x.label)));
  const committed = join(PKG, "../../docs/generated/runs/pa_durability.json");
  if (existsSync(committed)) assert.deepEqual(validate(schema, JSON.parse(readFileSync(committed, "utf8"))), []);
});

test("evidence wording (D-201): cases are practices other states' legislatures have since prohibited; the grade travels with each row", () => {
  const doc = durabilityDocument(LIB, FIND, estimates(FIND, RUNS, LIB), "2026-10-18", "0.0.0");
  assert.ok(doc.rows.every((r: any) => typeof r.grade === "string" && r.grade.length > 0));
  assert.equal(doc.rows.find((r: any) => r.id === "utility").grade, "no documented case");
  const html = reportHtml(LIB, FIND, null, [], "2026-10-18");
  assert.match(html, /Official records \(practices other states' legislatures have since prohibited\):/);
  assert.match(html, /Evidence grade: limited\./);
});


test("Pennsylvania prevalence from the local implementation tracker (D-201), when the file is present", { skip: !existsSync(join(PKG, "../../assumptions/local_implementation/42.json")) && "tracker not beside the package" }, async () => {
  const { prevalencePA } = await import("../src/loopholes.ts");
  const prev = prevalencePA(JSON.parse(readFileSync(join(PKG, "../../assumptions/local_implementation/42.json"), "utf8")));
  for (const k of ["owner_occupancy", "parking", "review_type", "non_adoption", "design_size"]) assert.ok(prev[k]!.known <= prev[k]!.tracked && prev[k]!.with <= prev[k]!.known, k);
  assert.deepEqual(prevalencePA(null), {});
  const html = reportHtml(LIB.map((e) => (prev[e.id] ? { ...e, prevalence_pa: prev[e.id] } : e)), FIND, null, [], "2026-10-18");
  assert.match(html, /Pennsylvania prevalence: \d+ of \d+ tracked municipalities whose rule is known require owner occupancy or limit occupants to family/);
});

test("coverage-gap pair (D-201): SB 1346's clock must not change the all-types block the gap reads", async () => {
  const { clockIndependence } = await import("../src/loopholes.ts");
  const docs = runSettings(SNAPS[0]);
  assert.equal(toModelCommand(docs.sb1346_noclock), "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --adu-headline all_types");
  const noclock = { ...RUNS.sb1346, run_id: "cccccccccccc", reproduce: { ...RUNS.sb1346.reproduce, command: "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --adu-headline all_types" } };
  assert.deepEqual(clockIndependence(RUNS.sb1346, noclock), []);
  const moved = structuredClone(noclock) as any; moved.adu_all_types_scenario.increment_vs_baseline.five_year_total.p50 += 1;
  assert.match(clockIndependence(RUNS.sb1346, moved).join(";"), /all-types p50/);
  const other = { ...noclock, reproduce: { ...noclock.reproduce, command: "node cli/run.ts --state 42 --adu-headline all_types" } };
  assert.match(clockIndependence(RUNS.sb1346, other).join(";"), /differ by more than --approval-clock/);
  const committed = join(PKG, "../../docs/generated/runs/pa_durability.json");
  if (existsSync(committed)) assert.match(JSON.parse(readFileSync(committed, "utf8")).coverage_pairing.checked, /only by --exclude-places/);
});
