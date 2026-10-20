/**
 * Reach wording guard (Paul, 2026-10-18; D-197): every generated text that describes a bill's reach (the reach check,
 * the bill briefs, the starter-bill flags and appendix, the durability report and comparison) agrees with the reach
 * records: SB 1346 / the MPC excludes Philadelphia and Pittsburgh; HB 2186 / Title 53 covers both. Wording that says
 * an MPC amendment "extends" to or "covers" first- or second-class cities fails. New Hampshire's reach records plug
 * into the same check.
 */

import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots, reachResults, reachResultsNH, starterFor } from "../src/cli.ts";
import { library, scan, scanStarter, type BillNo } from "../src/loopholes.ts";
import { reportHtml, starterReportHtml } from "../src/loophole_report.ts";
import { reachHtml } from "../src/reach.ts";
import { subjects, wordingErrors, type Subject } from "../src/reach_wording.ts";
import { appendixHtml, billHtml } from "../src/render.ts";
import { NH_TEMPLATES } from "../src/starter_nh.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const PA = loadSnapshots(true, "PA");
const NH = loadSnapshots(true, "NH");
const SUBS_PA = subjects(PA[0]);
const SUBS_NH = subjects(NH[0]);
const MPC = "SB 1346 / the MPC", T53 = "HB 2186 / Title 53", T53C6 = "HB 2185 / Title 53 Chapter 6";
const fallbackFor = (subs: Subject[], name: string) => subs.find((s) => new RegExp(s.names.source).test(name))?.id ?? null;

/** A run file with every field the appendix reads (numbers only matter as anchors). */
function run(kind: "adu" | "missing_middle") {
  const r = { p10: 1, p50: 2, p90: 3 };
  const counts = { central: Object.fromEntries(["lower_districts", "upper_districts", "counties"].map((k) => [k, { short_term_shortage: 1, areas: 2 }])) };
  return { run_id: "abcdefabcdef", reproduce: { model_code_sha256: "0123456789abcdef", command: "node cli/run.ts" }, law: { as_of: "2026-10-18" }, baseline: { five_year_total: r },
    adu_all_types_scenario: { increment_vs_baseline: { five_year_total: r } }, scenarios: [{ scenario: "adu_benchmark" }, { scenario: "missing_middle_benchmark", increment_vs_baseline: { five_year_total: r } }],
    long_range_context: { counts: { baseline: counts, adu_benchmark: counts, missing_middle_benchmark: counts } }, _kind: kind };
}

test("the reach records say what the briefs must: SB 1346 excludes both cities, HB 2186 covers both", () => {
  const mpc = SUBS_PA.find((s) => s.id === MPC)!, t53 = SUBS_PA.find((s) => s.id === T53)!;
  for (const city of ["Philadelphia", "Pittsburgh"]) {
    assert.ok(mpc.notReached.some((n) => n.label === city) && !mpc.reached.some((n) => n.label === city), `MPC record: ${city} excluded`);
    assert.ok(t53.reached.some((n) => n.label === city) && !t53.notReached.some((n) => n.label === city), `Title 53 record: ${city} covered`);
  }
  const sb = reachResults(PA).find((r) => r.target.startsWith("SB 1346"))!;
  assert.deepEqual(sb.reach.uncertain.filter((x) => /Philadelphia|Pittsburgh/.test(x) && /modeled as not reached \(project reading \(D-093\), not a court decision\)/.test(x)).length, 2);
});

test("the guard fails on wording that contradicts a reach record (and passes the correct wording)", () => {
  const bad = ["An MPC amendment extends its reach to first- and second-class cities.", "SB 1346 covers Philadelphia and Pittsburgh.",
    "The Municipalities Planning Code covers cities of the first class.", "HB 2186 excludes Pittsburgh.", "Under Title 53 the bill leaves out Philadelphia.",
    "SB 1346 is not limited: it covers Philadelphia.", "Philadelphia and Pittsburgh would gain the most homes under SB 1346.", "SB 1346 covers 1st-class cities.",
    "HB 2186 omits Philadelphia.", "HB 2186 leaves Pittsburgh outside its reach."];
  for (const b of bad) assert.ok(wordingErrors(b, SUBS_PA, null).length > 0, `not caught: ${b}`);
  assert.ok(wordingErrors("Attached lots are not counted, so the estimate is likely low, most in Philadelphia and Pittsburgh.", SUBS_PA, MPC).length > 0, "a brief about SB 1346 placing its estimate in an excluded city");
  const good = ["SB 1346 amends the Municipalities Planning Code: the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel.", "HB 2186 covers Philadelphia and Pittsburgh (Title 53 reading).",
    "It leaves out Philadelphia (a city of the first class) and Pittsburgh (a city of the second class): the Planning Code does not name them; whether \"home rule municipality\" brings them in is a question for counsel.",
    "The MPC governs cities of the second class A and third class."];
  for (const g of good) assert.deepEqual(wordingErrors(g, SUBS_PA, null), [], g);
});

test("uncertain reach rows (D-201): a statement of reach needs a hedge; the modeled reading is still enforced", () => {
  const mpc = SUBS_PA.find((s) => s.id === MPC)!, t53 = SUBS_PA.find((s) => s.id === T53)!;
  assert.deepEqual(mpc.uncertain.filter((u) => /Philadelphia|Pittsburgh/.test(u.label)).map((u) => [u.label, u.decision]), [["Philadelphia", "D-093"], ["Pittsburgh", "D-093"]]);
  assert.deepEqual(t53.uncertain.filter((u) => /Philadelphia|Pittsburgh/.test(u.label)).map((u) => u.decision), ["D-175", "D-175"]);
  for (const b of ["SB 1346 amends the Municipalities Planning Code, which does not govern Philadelphia or Pittsburgh.", "HB 2186 covers Philadelphia and Pittsburgh.",
    "The Senate version, SB 1346, amends the Municipalities Planning Code, which leaves out Philadelphia and Pittsburgh.",
    "HB 2186 covers Philadelphia, whether or not towns object.", "Philadelphia lies outside the Municipalities Planning Code.", "Pittsburgh is not subject to SB 1346.",
    "The MPC was never applied to Philadelphia.", "Philadelphia and Pittsburgh are not governed by the Municipalities Planning Code.", "SB 1346 does not apply in Philadelphia or Pittsburgh."]) {
    assert.ok(wordingErrors(b, SUBS_PA, null).some((e) => /with no (hedge|caveat)/.test(e)), `no hedge not caught: ${b}`);
  }
  assert.ok(wordingErrors("SB 1346 covers Philadelphia (project reading).", SUBS_PA, null).length > 0, "a hedge does not excuse contradicting the modeled reading");
  // D-204 review: "confirmed" fails an SB 1346 reach sentence even when the counsel caveat is there.
  for (const b of ["SB 1346 amends the Municipalities Planning Code: confirmed, the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel.",
    "Philadelphia and Pittsburgh are confirmed outside the MPC; whether \"home rule municipality\" brings them in is a question for counsel."])
    assert.ok(wordingErrors(b, SUBS_PA, null).some((e) => /never "confirmed"/.test(e)), `"confirmed" not caught: ${b}`);
  assert.deepEqual(wordingErrors("Attached lots, which the bill also covers (the model counts detached lots only), so the estimate is likely low, most in Philadelphia.", SUBS_PA, T53), [], "a place named outside a reach claim needs no hedge");
});

test("D-228: HB 2185 has its own reach rows; its cities and the classes its definition does not name need a hedge", () => {
  const h = SUBS_PA.find((s) => s.id === T53C6)!;
  assert.ok(h, "HB 2185 subject");
  for (const city of ["Philadelphia", "Pittsburgh"]) assert.ok(h.uncertain.some((u) => u.label === city), `HB 2185: ${city} uncertain`);
  assert.ok(h.uncertain.some((u) => u.label === "home rule municipality"), "HB 2185: home rule uncertain (not named)");
  assert.notDeepEqual(wordingErrors("HB 2185 covers home rule municipalities.", SUBS_PA, T53C6, "unhedged"), []);
  assert.notDeepEqual(wordingErrors("HB 2185 covers Pittsburgh.", SUBS_PA, T53C6, "unhedged city"), []);
  assert.deepEqual(wordingErrors("In the project reading HB 2185 covers home rule municipalities; whether it reaches them is a question for counsel.", SUBS_PA, T53C6, "hedged"), []);
  assert.deepEqual(wordingErrors("HB 2185 covers boroughs and townships.", SUBS_PA, T53C6, "named classes"), []);
});

test("PA bill briefs: every reach sentence agrees with the bill's reach record", { skip: !existsSync(join(ROOT, "docs/generated/pa-hb2186/brief.html")) && "no docs/generated beside the package" }, () => {
  for (const [bill, fb] of [["hb2186", T53], ["sb1346", MPC], ["hb2185", T53C6]] as const) /* D-228: every bill brief, each against its own reach rows */ for (const f of ["brief.html", "full.html"]) {
    const p = join(ROOT, "docs/generated", `pa-${bill}`, f);
    // D-204 (Paul, 2026-10-19): no sentence is held any more; every SB 1346 reach statement carries the caveat.
    assert.deepEqual(wordingErrors(readFileSync(p, "utf8"), SUBS_PA, fb, `pa-${bill}/${f}`), []);
  }
  const dur = JSON.parse(readFileSync(join(ROOT, "docs/generated/runs/pa_durability.json"), "utf8"));
  assert.deepEqual(wordingErrors(JSON.stringify(dur.differences.map((d: any) => [d.label, d.caveat ?? ""]).flat().join(". ")), SUBS_PA, null, "pa_durability.json"), []);
});

test("PA reach check, starter-bill flags and appendix, durability report: wording agrees with the reach records", () => {
  for (const r of reachResults(PA)) assert.deepEqual(wordingErrors(reachHtml([r], PA[0].snapshot_date), SUBS_PA, fallbackFor(SUBS_PA, `${r.target} ${r.statute}`), r.target), []);
  for (const kind of ["adu", "missing_middle"] as const) {
    const { bill, checks } = starterFor("PA", kind, {}, PA);
    assert.deepEqual(wordingErrors(checks.map((c) => c.detail).join("\n"), SUBS_PA, MPC, `PA ${kind} checks`), []);
    assert.deepEqual(wordingErrors(appendixHtml(bill, run(kind), "docs/generated/runs/x.json").html, SUBS_PA, MPC, `PA ${kind} appendix`), []);
    assert.deepEqual(wordingErrors(billHtml(bill, checks, "", null), SUBS_PA, MPC, `PA ${kind} bill`), []);
  }
  const lib = library(PA);
  const findings = { "HB 2186": scan("HB 2186", PA, lib), "SB 1346": scan("SB 1346", PA, lib) } as Record<BillNo, ReturnType<typeof scan>>;
  for (const b of ["HB 2186", "SB 1346"] as BillNo[]) assert.deepEqual(wordingErrors(findings[b].map((f) => f.detail).join("\n"), SUBS_PA, b === "HB 2186" ? T53 : MPC, `${b} scan`), []);
  assert.deepEqual(wordingErrors(reportHtml(lib, findings, null, [], PA[0].snapshot_date).replace(/<h2>SB 1346[\s\S]*$/, ""), SUBS_PA, T53, "report (HB 2186)"), []);
  assert.deepEqual(wordingErrors(reportHtml(lib, findings, null, [], PA[0].snapshot_date).replace(/^[\s\S]*<h2>SB 1346/, "<h2>SB 1346"), SUBS_PA, MPC, "report (SB 1346)"), []);
});

test("New Hampshire plugs in: its reach records, starter bills, reach check and durability report pass the same guard", () => {
  const nh = SUBS_NH[0]!;
  assert.equal(nh.notReached.length, 0, "the planning and zoning title excludes no class");
  assert.ok(nh.reached.some((n) => /county with unincorporated towns/.test(n.label)));
  for (const r of reachResultsNH(NH)) assert.deepEqual(wordingErrors(reachHtml([r], NH[0].snapshot_date, "New Hampshire"), SUBS_NH, nh.id, r.target), []);
  const lib = library(NH);
  for (const kind of ["adu", "missing_middle"] as const) {
    const { bill, checks, reachLimit } = starterFor("NH", kind, {}, NH);
    assert.deepEqual(wordingErrors([checks.map((c) => c.detail).join("\n"), appendixHtml(bill, run(kind), "docs/generated/runs/x.json", reachLimit).html].join("\n"), SUBS_NH, nh.id, `NH ${kind}`), []);
    assert.deepEqual(wordingErrors(scanStarter(bill, NH, lib, NH_TEMPLATES.act.reach_statute).map((f) => f.detail).join("\n"), SUBS_NH, nh.id, `NH ${kind} scan`), []);
  }
  assert.ok(starterReportHtml);
  // A New Hampshire record that excluded a class would be enforced the same way.
  const fake = structuredClone(NH[0]);
  fake.records.reach.push({ ...fake.records.reach[0], id: "NH:test", local_government_class: "city of the first class", examples: ["Testville"], covered: "n" });
  const subs = subjects(fake);
  assert.ok(wordingErrors("An amendment of RSA 674 extends to Testville.", subs, null).length > 0);
});


test("SB 1346 reach statements carry the reading from the reach rows (D-204): briefs, comparison, bill file, app, docs", async () => {
  const { mpcReading } = await import("../src/reach.ts");
  const reading = mpcReading(PA[0]);
  assert.equal(reading, 'the MPC\'s § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel');
  const mpc = SUBS_PA.find((s) => s.id === MPC)!;
  assert.ok(mpc.requiredCaveat && reading.endsWith(mpc.requiredCaveat), "the guard requires the reading's own caveat");
  for (const b of ["SB 1346 amends the Municipalities Planning Code, which in the project reading (D-093) does not govern Philadelphia or Pittsburgh.",
    "SB 1346 excludes Philadelphia and Pittsburgh (standard Planning Code reading, confirmed against the official text)."]) {
    assert.ok(wordingErrors(b, SUBS_PA, null).some((e) => /with no caveat/.test(e)), `caveat not required: ${b}`);
  }
  const dur = JSON.parse(readFileSync(join(ROOT, "docs/generated/runs/pa_durability.json"), "utf8"));
  assert.deepEqual(dur.reach_readings, [{ bill: "SB 1346", reading }]);
  const text = (f: string) => readFileSync(join(ROOT, f), "utf8").replace(/<[^>]+>/g, "").replace(/&quot;/g, '"').replace(/&#39;/g, "'");
  for (const f of ["docs/generated/pa-sb1346/brief.md", "docs/generated/pa-sb1346/full.md", "docs/generated/pa-hb2186/brief.md", "docs/POLICY_SCENARIO_COMPARISON.md",
    "docs/MODEL_AND_ASSUMPTIONS.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"]) {
    const t = text(f);
    assert.ok(t.includes(reading), `${f}: the SB 1346 reading is not stated`);
    assert.ok(!/confirmed against the official text|reading is being confirmed|standard (Planning Code )?reading/.test(t), `${f}: old wording`);
  }
  const sb = JSON.parse(readFileSync(join(ROOT, "bills/definitions/sb1346.json"), "utf8"));
  assert.ok(sb.overlay.note.includes(reading) && !/confirmed/i.test(JSON.stringify(sb)));
  for (const f of ["app/bundles.config.json", "app/public/bundles/pa/answers.json"]) {
    const app = readFileSync(join(ROOT, f), "utf8").replace(/\\"/g, '"');
    assert.ok(app.includes(`Municipalities Planning Code (${reading})`), `${f}: the app's SB 1346 description`);
  }
});

test("every surface that states SB 1346's reach passes the guard (D-204): comparison, docs, bill files, app, external benchmarks, durability pages", async () => {
  const { estimates, runSettings } = await import("../src/loopholes.ts");
  const { estimatesExtract, estimatesHtml } = await import("../src/loophole_report.ts");
  const { mpcReading } = await import("../src/reach.ts");
  const strings = (x: any): string[] => typeof x === "string" ? [x] : Array.isArray(x) ? x.flatMap(strings) : x && typeof x === "object" ? Object.values(x).flatMap(strings) : [];
  const files: [string, string][] = [];
  for (const f of ["docs/POLICY_SCENARIO_COMPARISON.md", "docs/generated/policy-scenario-comparison/comparison.html", "docs/MODEL_AND_ASSUMPTIONS.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md",
    "docs/EXTERNAL-BENCHMARKS.md", "bills/README.md", "packages/law/README.md"]) if (existsSync(join(ROOT, f))) files.push([f, readFileSync(join(ROOT, f), "utf8")]);
  for (const f of ["bills/definitions/sb1346.json", "bills/definitions/adu_hb2186_vs_sb1346.json", "app/bundles.config.json", "app/public/bundles/pa/answers.json", "app/public/bundles/pa/districts/manifest.json"])
    if (existsSync(join(ROOT, f))) files.push([f, strings(JSON.parse(readFileSync(join(ROOT, f), "utf8"))).join("\n")]);
  // D-204 review: the lever notes, bill rules, HB 2186 definition, loophole data and goldens (string values), and the model's reason strings and comments.
  // The law package has no dependencies, so YAML is read as text: folded continuation lines are joined to their value.
  const { readdirSync } = await import("node:fs");
  for (const dir of ["levers", "bills/rules"]) for (const f of readdirSync(join(ROOT, dir)).filter((x) => x.endsWith(".yaml")).sort())
    files.push([`${dir}/${f}`, readFileSync(join(ROOT, dir, f), "utf8").replace(/:\s*[>|][-+]?\s*\n/g, ": ").replace(/\n[ \t]+(?![ \t]|[\w-]+:(?:\s|$)|- |#)/g, " ").replace(/\\"/g, "\"")]);
  for (const f of ["bills/definitions/hb2186.json", "packages/law/data/loopholes.json", ...readdirSync(join(ROOT, "packages/law/fixtures/loopholes")).filter((x) => x.endsWith(".json")).map((x) => `packages/law/fixtures/loopholes/${x}`)])
    files.push([f, strings(JSON.parse(readFileSync(join(ROOT, f), "utf8"))).join("\n")]);
  // Block comments are hard-wrapped: join " * " continuation lines; string literals are unescaped.
  for (const f of ["model/src/approvalClock.ts", "model/src/exclusions.ts"])
    files.push([f, readFileSync(join(ROOT, f), "utf8").replace(/\n\s*\*(?!\/)\s?(?=\S)/g, " ").replace(/\\"/g, "\"")]);
  // Markdown paragraphs are hard-wrapped: join continuation lines so a sentence is checked whole.
  const unwrap = (t: string) => t.replace(/\n(?!\s*[-|#*>]|\s*\n|\s*\d+\.)\s*/g, " ");
  const caveatErrs = (t: string, f: string) => wordingErrors(t, SUBS_PA, null, f).filter((e) => /SB 1346 \/ the MPC/.test(e) && /with no (caveat|hedge)/.test(e));
  for (const [f, t] of files) assert.deepEqual(caveatErrs(f.endsWith(".md") ? unwrap(t) : t, f), [], f);
  // The durability report with its estimates, and the R14 estimates page.
  const lib = library(PA);
  const findings = { "HB 2186": scan("HB 2186", PA, lib), "SB 1346": scan("SB 1346", PA, lib) } as Record<BillNo, ReturnType<typeof scan>>;
  const range = (a: number, b: number, c: number) => ({ p10: a, p50: b, p90: c });
  const docs = runSettings(PA[0]);
  const runs = { hb2186: { run_id: "aaaaaaaaaaaa", state_fips: "42", reproduce: { command: `make setup && ${"node cli/run.ts --state 42 --adu-headline all_types"}`, model_code_sha256: "0" }, adu_all_types_scenario: { increment_vs_baseline: { five_year_total: range(4000, 7000, 11000) } } },
    sb1346: { run_id: "bbbbbbbbbbbb", state_fips: "42", reproduce: { command: docs.sb1346 ? "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types" : "", model_code_sha256: "0" },
      adu_all_types_scenario: { increment_vs_baseline: { five_year_total: range(3900, 6800, 10700) } }, approval_clock_scenario: { increment_vs_baseline: { five_year_total: range(20, 80, 210) } } } };
  const ests = estimates(findings, runs, lib);
  const page = estimatesHtml(estimatesExtract(ests, runs, PA[0].snapshot_date, mpcReading(PA[0])), lib, "x.json");
  assert.deepEqual(caveatErrs(page.html, "estimates page"), []);
  assert.deepEqual(caveatErrs(reportHtml(lib, findings, page.body, ests, PA[0].snapshot_date), "report"), []);
  assert.ok(page.html.replace(/&quot;/g, "\"").replace(/&#39;/g, "'").includes(mpcReading(PA[0])), "the estimates page states the reading");
});
