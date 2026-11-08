/**
 * Command line of the law package (runs with or without the forecasting model present).
 *
 * What:   levers <doc.json>                        check a lever-settings document; print the model command it maps to
 *         bundle <run.json> [--levers <doc.json>] [--out <file>]   run-bundle reference from a model run file
 *         impact [<bundle.json>]                   impact section ("impact not computed" without a bundle)
 *         status                                   package version, model pin, whether a model is present and matches it
 *         starter <adu|missing_middle> [--settings s.json] [--edits e.json] [--fixture] [--run run.json] [--out dir]
 *                                                  starter bill (§4): bill.json with §4e checks, lever_settings.json,
 *                                                  model_command.txt, Word file; with --run, the impact appendix
 *                                                  (R14-checkable tree under <out>/<kind>/r14) and bill.html for the PDF
 *         loopholes [--fixture] [--run-hb run.json --run-sb run.json] [--out dir]
 *                                                  durability report for HB 2186 and SB 1346 (§5), with HB 2185 scanned
 *                                                  for the general categories (D-274): library, scan,
 *                                                  lever settings of the two estimate runs; with both runs, homes at
 *                                                  stake (R14-checkable tree under <out>/r14) and report.html
 *         reach [--fixture] [--out dir]           reach, conflict and preemption check (§6) for HB 2186, SB 1346, HB 2185
 *                                                  and the two starter bills -> reach.json, reach.html
 *         run-model <out>/<kind>                   one model run from the bill's lever-settings document (subprocess)
 *         pdf <out>/<kind>                         print bill.html and the appendix with a local permissive Chromium
 *         snapshot [<snapshot.json>] [--state nh]  check a law snapshot (schema, citations, provenance, coverage tier) and
 *                                                  print its coverage; default: the state's latest snapshot
 *                                                  (data/law/<st>/latest.json), else the committed fixture
 *         --state nh                               (starter, loopholes, reach, snapshot) New Hampshire (L7) in place of
 *                                                  Pennsylvania: starter bills in New Hampshire's form, the durability
 *                                                  report of the two starter bills (--run: its one estimate run), the
 *                                                  reach and conflict check of the starter bills
 * Why:    The law package works standalone (LAW-MOTOR-BUILD.md §1.2); the model is reached only through documents.
 * Usage:  node packages/law/src/cli.ts <command> ...
 */

import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";
import { checkSnapshot } from "./corpus.ts";
import { validate } from "./jsonschema.ts";
import { docx } from "./docx.ts";
import { appendixHtml, billBlocks, billHtml } from "./render.ts";
import { applyEdits, buildStarterBill, checkStarterBill, type Kind, type StarterBill } from "./starter.ts";
import { buildNHStarterBill, checkNHStarterBill, NH_TEMPLATES } from "./starter_nh.ts";
import { starterVariants } from "./starter_variants.ts";
import { clockIndependence, estimates, library, loopholeRecords, MIDDLE_NOT_ASSESSED, prevalencePA, runSettings, scan, scanStarter, starterEstimates, starterRunSettings, statusText, type BillNo, type Finding } from "./loopholes.ts";
import { durabilityDocument, estimatesExtract, estimatesHtml, reportHtml, starterEstimatesExtract, starterEstimatesHtml, starterReportHtml, verifyExtract, verifyStarterExtract } from "./loophole_report.ts";
import { textFailures } from "../tools/rules.ts";
import { checkTarget, mpcReading, reachHtml, type CheckResult } from "./reach.ts";
import { FLOOR_CAVEAT } from "./floor.ts";
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, statSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { checkLeverSettings, impactSection, lawInputs, lawInputsLine, MASKED_STATES, MODEL_PIN, PACKAGE_VERSION, runBundleFromRunFile, toModelArgs, toModelCommand, type LeverSettings, type RunBundleRef } from "./contract.ts";

const readJson = (p: string): unknown => JSON.parse(readFileSync(p, "utf8"));

/** SHA-256 (first 16 hex) of <root>/cli/run.ts, the model's command line (D-201 pin); null if absent. */
export function cliRunHash(root: string): string | null {
  const f = join(root, "cli", "run.ts");
  return existsSync(f) ? createHash("sha256").update(readFileSync(f)).digest("hex").slice(0, 16) : null;
}

/** The assumption file versions ('version:' of <root>/assumptions/*.yaml, sorted by file), as a run file lists them in
 *  reproduce.assumptions_versions; null if absent. */
export function assumptionVersions(root: string): string[] | null {
  const dir = join(root, "assumptions");
  if (!existsSync(dir)) return null;
  return readdirSync(dir).filter((n) => n.endsWith(".yaml")).sort().map((n) => /^version:\s*(\S+)/m.exec(readFileSync(join(dir, n), "utf8"))?.[1]).filter((v): v is string => !!v);
}

/** What the model in <root> is, against the pin: each part's value and whether it matches (D-201). */
export function pinStatus(root: string): { part: string; pinned: string; found: string | null; match: boolean }[] {
  const av = assumptionVersions(root);
  return [
    { part: "model code (model/src)", pinned: MODEL_PIN.model_code_sha256, found: modelCodeHash(root) },
    { part: "command line (cli/run.ts)", pinned: MODEL_PIN.cli_run_sha256, found: cliRunHash(root) },
    { part: "assumption versions", pinned: MODEL_PIN.assumptions_versions.join(", "), found: av ? av.join(", ") : null },
  ].map((x) => ({ ...x, match: x.found === x.pinned }));
}

/** SHA-256 (first 16 hex) of <root>/model/src/*.ts, the way a run file's model_code_sha256 is made; null if absent. */
export function modelCodeHash(root: string): string | null {
  const dir = join(root, "model", "src");
  if (!existsSync(dir)) return null;
  const h = createHash("sha256");
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(join(dir, f)));
  return h.digest("hex").slice(0, 16);
}

export function main(argv: string[]): number {
  const [cmd, ...rest] = argv;
  const { values, positionals } = parseArgs({ args: rest, allowPositionals: true, options: { levers: { type: "string" }, out: { type: "string" }, root: { type: "string" },
    settings: { type: "string" }, check: { type: "string" }, edits: { type: "string" }, fixture: { type: "boolean", default: false }, run: { type: "string" },
    "run-hb": { type: "string" }, "run-sb": { type: "string" }, "run-sb-noclock": { type: "string" }, "export-durability": { type: "boolean", default: false }, state: { type: "string", default: "pa" } } });
  const USAGE = "usage: node packages/law/src/cli.ts levers <doc.json> | bundle <run.json> [--levers <doc.json>] [--out <file>] | impact [<bundle.json>] | status [--root <repo>] | snapshot [<snapshot.json>] | starter <adu|missing_middle> [...] | starter-variants [--out <file>] [--check <file>] | pdf <dir>";
  if ((cmd === "levers" || cmd === "bundle") && !positionals[0]) { console.error(USAGE); return 2; }
  for (const f of [["levers", "bundle", "impact", "snapshot"].includes(cmd ?? "") ? positionals[0] : undefined, values.levers, values.settings, values.edits, values.run, values["run-hb"], values["run-sb"], values["run-sb-noclock"]]) if (f && !existsSync(f)) { console.error(`no such file: ${f}`); return 2; }
  if (cmd === "levers") {
    const doc = readJson(positionals[0]!);
    const errs = checkLeverSettings(doc);
    if (errs.length) { console.error(errs.join("\n")); return 1; }
    console.log(toModelCommand(doc as LeverSettings));
    return 0;
  }
  if (cmd === "bundle") {
    const ref = runBundleFromRunFile(readJson(positionals[0]!) as Record<string, unknown>, values.levers ? readJson(values.levers) as LeverSettings : undefined);
    const text = JSON.stringify(ref, null, 2) + "\n";
    if (values.out) writeFileSync(values.out, text); else process.stdout.write(text);
    return 0;
  }
  if (cmd === "impact") {
    console.log(impactSection(positionals[0] ? readJson(positionals[0]) as RunBundleRef : null).join("\n"));
    return 0;
  }
  if (cmd === "snapshot") {
    const root = resolve(values.root ?? fileURLToPath(new URL("../../../", import.meta.url)));
    const st = homeOf(values).toLowerCase();
    const latest = join(root, `data/law/${st}/latest.json`);
    const path = positionals[0] ?? (existsSync(latest) ? join(root, `data/law/${st}`, (readJson(latest) as { snapshot: string }).snapshot)
      : fileURLToPath(new URL(`../fixtures/${st}/snapshot_fixture.json`, import.meta.url)));
    const snap = readJson(path) as { jurisdiction: { name: string }; snapshot_date: string; fixture?: boolean; coverage: { tier: string; items: Record<string, { status: string; note: string }> }; records: Record<string, unknown[]> };
    const errs = checkSnapshot(snap);
    console.log(`${snap.jurisdiction.name} law snapshot ${snap.snapshot_date}${snap.fixture ? " (FIXTURE)" : ""}: ${Object.entries(snap.records).map(([k, v]) => `${v.length} ${k}`).join(", ")}`);
    console.log(`coverage: ${snap.coverage.tier}`);
    for (const [k, v] of Object.entries(snap.coverage.items)) console.log(`  ${k}: ${v.status} (${v.note})`);
    if (errs.length) { console.error(errs.join("\n")); return 1; }
    console.log("checks: schema, citations, provenance, coverage tier PASS");
    return 0;
  }
  if (cmd === "starter") {
    try { return starter(positionals[0] as Kind, values); } catch (e) { console.error(`starter: ${(e as Error).message}`); return 1; }
  }
  if (cmd === "starter-variants") {
    // Phase I of the dashboard: every starter bill the dashboard's levers can express, as one data document.
    const text = JSON.stringify(starterVariants((k, st, sn) => starterFor("PA", k, st, sn), loadSnapshots(true, "PA")), null, 1) + "\n";
    if (values.check) {
      if (!existsSync(values.check) || readFileSync(values.check, "utf8") !== text) { console.error(`${values.check} differs from a rebuild: rerun starter-variants --out ${values.check}`); return 1; }
      console.log(`starter-variants: ${values.check} is current`);
      return 0;
    }
    if (values.out) writeFileSync(values.out, text); else process.stdout.write(text);
    return 0;
  }
  if (cmd === "pdf") return printPdfs(positionals[0] ?? "") as number;
  if (cmd === "run-model") return runModel(positionals[0] ?? "");
  if (cmd === "reach") {
    try { return reach(values); } catch (e) { console.error(`reach: ${(e as Error).message}`); return 1; }
  }
  if (cmd === "loopholes") {
    try { return loopholes(values); } catch (e) { console.error(`loopholes: ${(e as Error).message}`); return 1; }
  }
  if (cmd === "health") return health(values.root ? resolve(values.root) : REPO, join(REPO, "pipeline/law/jurisdictions.json"));
  if (cmd === "status") {
    const root = resolve(values.root ?? fileURLToPath(new URL("../../../", import.meta.url)));
    const found = modelCodeHash(root);
    console.log(`law package ${PACKAGE_VERSION}; tested against the model at commit ${MODEL_PIN.integration_commit} (${MODEL_PIN.tested}):`);
    console.log(`  model code ${MODEL_PIN.model_code_sha256}; cli/run.ts ${MODEL_PIN.cli_run_sha256}; assumptions ${MODEL_PIN.assumptions_versions.join(", ")}`);
    if (found === null) { console.log("model: not present (law package runs standalone; impact not computed)"); return 0; }
    for (const p of pinStatus(root)) console.log(`model: ${p.part}: ${p.found ?? "absent"} (${p.match ? "matches the pin" : "differs from the pin"})`);
    return 0;
  }
  console.error(USAGE);
  return 2;
}



const PKG_ROOT = fileURLToPath(new URL("../", import.meta.url));
const REPO = resolve(PKG_ROOT, "../..");
/** Every jurisdiction in the L8 config (pipeline/law/jurisdictions.json), Pennsylvania and New Hampshire first. */
type Jur = { abbr: string; fips: string; name: string; adapter: string; limited?: { reason: string; evidence?: string } };
/** Read when needed: the package also runs alone, with no pipeline/law beside it (§1.2). */
const jurisdictions = (p = join(REPO, "pipeline/law/jurisdictions.json")): Jur[] => existsSync(p) ? (readJson(p) as { jurisdictions: Jur[] }).jurisdictions : [];
const states = (): string[] => [...new Set(["pa", "nh", ...jurisdictions().map((j) => j.abbr.toLowerCase()), "wa", "or", "mt", "me", "tx", "ca"])];
/** States with a full corpus adapter (home of starter bills, scans and reach checks). */
export const HOMES = ["PA", "NH"] as const;
export type Home = typeof HOMES[number];

/** A stored snapshot made before D-201, read with today's wording: no personal name, and a project decision never
 *  called a ruling (confidence "ruling" read as "project_reading", coverage "ruling" as "reading"). Its records and
 *  their hashes are otherwise untouched; the next re-pull replaces it. */
export function normalizeLegacy(snap: any): any {
  const strip = (t: string) => t.replace(/\s*\(Paul, \d{4}-\d{2}-\d{2}\)/g, " (D-186)").replace(/;\s*Paul, \d{4}-\d{2}-\d{2}/g, "").replace(/Paul, \d{4}-\d{2}-\d{2}(?: \((D-\d+)\))?:\s*/g, (_m, d) => (d ? `${d}: ` : ""))
    .replace(/;?\s*Paul's ruling (?:recorded in decision|\d{4}-\d{2}-\d{2})/g, "; project decision recorded").replace(/\bthe fallback Paul approved\b/g, "the fallback approved")
    .replace(/\bPaul from personal reading\b/g, "the project lead from personal reading").replace(/\bPaul\b/g, "the project lead").replace(/\bruling\b/g, "reading");
  // Official text (statute and bill text, quotes, titles, status entries) is never touched.
  const OFFICIAL = new Set(["text", "lines", "quote", "title", "heading", "citation", "caption", "status_history", "sponsors", "versions_text"]);
  const walk = (x: any): any => Array.isArray(x) ? x.map(walk) : x && typeof x === "object"
    ? Object.fromEntries(Object.entries(x).map(([k, v]) => [k === "ruling" ? "reading" : k, OFFICIAL.has(k) ? v : k === "confidence" && v === "ruling" ? "project_reading" : walk(v)])) : typeof x === "string" ? strip(x) : x;
  return JSON.stringify(snap).match(/Paul|ruling/) ? walk(snap) : snap;
}

/** The home state's snapshot first, then the others: the acquired snapshots (data/law/<st>/latest.json), or with
 *  --fixture the committed fixture snapshots (Pennsylvania, New Hampshire, the reference states). */
export function loadSnapshots(fixture: boolean, home: Home = "PA"): any[] {
  let out: any[] = [];
  if (fixture) {
    const ref = join(PKG_ROOT, "fixtures/reference");
    out = [readJson(join(PKG_ROOT, "fixtures/pa/snapshot_fixture.json")), readJson(join(PKG_ROOT, "fixtures/nh/snapshot_fixture.json")),
      ...readdirSync(ref).filter((f) => f.endsWith(".json")).sort().map((f) => readJson(join(ref, f)))];
  } else {
    for (const st of states()) {
      const latest = join(REPO, "data/law", st, "latest.json");
      if (existsSync(latest)) out.push(normalizeLegacy(readJson(join(REPO, "data/law", st, (readJson(latest) as { snapshot: string }).snapshot))));
    }
  }
  const i = out.findIndex((s) => s.jurisdiction.abbr === home);
  if (i < 0) throw new Error(`no ${home} law snapshot: run make law-data, or pass --fixture`);
  return [out[i], ...out.filter((_, k) => k !== i)];
}

function homeOf(v: Record<string, any>): Home {
  const st = String(v.state ?? "pa").toUpperCase();
  if (!(HOMES as readonly string[]).includes(st)) throw new Error(`--state ${v.state}: one of ${HOMES.join(", ").toLowerCase()}`);
  return st as Home;
}

/** The all-jurisdictions health check (L8; `make law-health`): offline, from the stored snapshots. For each of the 51
 *  jurisdictions in pipeline/law/jurisdictions.json: adapter, last snapshot, record counts, tier and the reason for
 *  any limit. Fails when a jurisdiction is missing from the config or has no stored snapshot, a snapshot fails the
 *  snapshot checks (schema, citations, provenance, tier), a limited jurisdiction has no recorded reason or a tier
 *  other than limited, or an adapter that downloads collected nothing. */
/** What may never be stored as statute text: pipeline/law/text_guard.json, the list the acquisition applies too. */
const guard = (root = REPO): RegExp | null => {
  const p = join(root, "pipeline/law/text_guard.json");
  if (!existsSync(p)) return null;
  const g = readJson(p) as { cut_marker: string; line_start_marker: string; forbid_extra: string };
  return new RegExp(`${g.cut_marker}|${g.line_start_marker}|${g.forbid_extra}`, "im");  // as pipeline/law/guard.py FORBID
};

export function health(root: string, config = join(root, "pipeline/law/jurisdictions.json")): number {
  const JURISDICTIONS = jurisdictions(config);
  const fails: string[] = [];
  const demotions: string[] = [];  // a changed robots or terms file (L9 re-pull): reported, the tier already limited
  // The AI-agent rule (D-198): every downloading jurisdiction needs a recorded pass (data/law/_review/ai_rule.json).
  const aiPath = join(root, "data/law/_review/ai_rule.json");
  const ai = existsSync(aiPath) ? (readJson(aiPath) as { date: string; jurisdictions: Record<string, { status: string; reasons: string[]; snapshot_date?: string; provenance_sha256?: string }> }) : null;
  const CHROME = guard(existsSync(join(root, "pipeline/law/text_guard.json")) ? root : REPO);
  // The last acquisition attempt per jurisdiction (pipeline.law.jurisdictions): a failed attempt, or one newer than
  // the stored snapshot, makes that snapshot stale.
  const stPath = join(root, "data/law/_review/acquire_status.json");
  const attempts = existsSync(stPath) ? (readJson(stPath) as { jurisdictions: Record<string, { attempt_date: string; ok: boolean; detail: string; refused_by_guard?: string }> }).jurisdictions : {};
  const notAcquired: string[] = [];  // D-270: sources the source guard refused at acquisition: shown, not failures
  const rows: string[][] = [];
  const tiers: Record<string, number> = {};
  if (JURISDICTIONS.length !== 51 || new Set(JURISDICTIONS.map((j) => j.abbr)).size !== 51 || !JURISDICTIONS.some((j) => j.abbr === "DC")) fails.push("config: 50 states and DC expected, once each");
  for (const j of JURISDICTIONS) {
    const st = j.abbr.toLowerCase();
    const latest = join(root, "data/law", st, "latest.json");
    const refusal = attempts[j.abbr]?.refused_by_guard ? `not acquired: refused by the source guard (${attempts[j.abbr]!.refused_by_guard}, ${attempts[j.abbr]!.attempt_date})` : null;
    if (!existsSync(latest) && refusal) { notAcquired.push(`${j.abbr}: ${refusal}`); rows.push([j.abbr, j.adapter, "-", "-", "-", "-", "-", "-", "not acquired", "-", refusal]); continue; }
    if (!existsSync(latest)) { fails.push(`${j.abbr}: no stored snapshot (run the acquisition)`); rows.push([j.abbr, j.adapter, "-", "-", "-", "-", "-", "-", "missing", "-", ""]); continue; }
    const snap = readJson(join(root, "data/law", st, (readJson(latest) as { snapshot: string }).snapshot)) as any;
    const errs = checkSnapshot(snap);
    if (errs.length) fails.push(`${j.abbr}: ${errs.length} snapshot check failure(s), first: ${errs[0]}`);
    const r = snap.records;
    const tier = snap.coverage.tier;
    tiers[tier] = (tiers[tier] ?? 0) + 1;
    const reason = j.adapter === "limited" ? j.limited?.reason ?? "" : Object.entries(snap.coverage.items as Record<string, { status: string; note: string }>).filter(([, v]) => v.status === "limited").map(([k, v]) => `${k}: ${v.note}`).join("; ");
    if (j.adapter === "limited" && (!j.limited?.reason || tier !== "limited")) fails.push(`${j.abbr}: limited without a reason, or tier ${tier}`);
    const demoted = snap.coverage.demoted as { date: string; reason: string; from_tier: string } | undefined;
    if (j.adapter !== "limited" && tier === "limited" && !demoted) fails.push(`${j.abbr}: adapter ${j.adapter} collected nothing`);
    if (demoted) demotions.push(`${j.abbr}: demoted on ${demoted.date} from ${demoted.from_tier}: ${demoted.reason}`);
    if (demoted && (tier !== "limited" || Object.values(r).some((v: any) => v.length))) fails.push(`${j.abbr}: a demoted snapshot must be tier limited with no records`);
    if (snap.jurisdiction.abbr !== j.abbr || snap.jurisdiction.state_fips !== j.fips) fails.push(`${j.abbr}: snapshot jurisdiction ${snap.jurisdiction.abbr}/${snap.jurisdiction.state_fips} differs from the config`);
    const at = attempts[j.abbr];
    if (at && refusal) notAcquired.push(`${j.abbr}: stored snapshot ${snap.snapshot_date} kept; the latest attempt was ${refusal}`);
    else if (at && (!at.ok || at.attempt_date > snap.snapshot_date)) fails.push(`${j.abbr}: stored snapshot ${snap.snapshot_date} is stale (last attempt ${at.attempt_date}: ${at.ok ? "newer" : at.detail})`);
    const chrome = CHROME ? r.statute_section.filter((x: any) => CHROME.test(x.text)).map((x: any) => x.id) : [];
    if (chrome.length) fails.push(`${j.abbr}: editorial notes or site text stored as statute text in ${chrome.slice(0, 3).join(", ")} (pipeline/law/text_guard.json)`);
    // The AI-agent rule's record must be for this very acquisition (its provenance file), not an earlier one.
    const rec = ai?.jurisdictions[j.abbr];
    const provPath = join(root, "data/law", st, snap.snapshot_date, "provenance.json");
    const provSha = existsSync(provPath) ? createHash("sha256").update(readFileSync(provPath)).digest("hex") : null;
    const stale = j.adapter !== "limited" && !demoted && rec && (rec.snapshot_date !== snap.snapshot_date || rec.provenance_sha256 !== provSha);
    if (stale) fails.push(`${j.abbr}: AI-agent rule record is for another acquisition (re-run pipeline.law.jurisdictions ai-check)`);
    const rule = j.adapter === "limited" || demoted ? "n/a" : stale ? "stale" : rec?.status ?? "not checked";
    if (j.adapter !== "limited" && !demoted && rule !== "pass" && rule !== "stale") fails.push(`${j.abbr}: AI-agent rule ${rule}${ai?.jurisdictions[j.abbr]?.reasons.length ? `: ${ai.jurisdictions[j.abbr]!.reasons[0]}` : " (run pipeline.law.jurisdictions ai-check)"}`);
    rows.push([j.abbr, j.adapter, snap.snapshot_date, String(r.statute_section.length), String(r.bill.length), String(r.clause.length), String(r.drafting_rule.length), String(r.reach.length), tier, rule, reason]);
  }
  console.log(["jur", "adapter", "snapshot", "sections", "bills", "clauses", "rules", "reach", "tier", "AI-agent rule", "limit reason"].join("\t"));
  for (const row of rows) console.log(row.join("\t"));
  for (const d of demotions) console.log(`DEMOTED ${d}`);
  for (const n of notAcquired) console.log(`NOT ACQUIRED ${n}`);
  console.log(`tiers: ${Object.entries(tiers).sort().map(([k, v]) => `${k} ${v}`).join(", ")} (${rows.length} jurisdictions)`);
  if (fails.length) { console.error(fails.map((f) => "FAIL " + f).join("\n")); console.log(`law-health: ${fails.length} failure(s)`); return 1; }
  console.log(`law-health: PASS (51 jurisdictions; every snapshot checked; every limit explained; AI-agent rule passed by every downloading jurisdiction, checked ${ai?.date}${notAcquired.length ? `; ${notAcquired.length} not acquired: refused by the source guard` : ""})`);
  return 0;
}

/** A starter bill for the home state (§4): Pennsylvania (L4) or New Hampshire (L7). */
export function starterFor(home: Home, kind: Kind, settings: Record<string, number | boolean>, snaps: any[]): { bill: StarterBill; checks: ReturnType<typeof checkStarterBill>; reachLimit?: string; notes?: string[] } {
  if (home === "NH") { const bill = buildNHStarterBill(kind, settings, snaps); return { bill, checks: checkNHStarterBill(bill, snaps[0]), reachLimit: NH_TEMPLATES.act.appendix_reach_limit, notes: [...(NH_TEMPLATES.act.appendix_notes?.[kind] ? [NH_TEMPLATES.act.appendix_notes[kind]] : []), FLOOR_CAVEAT] }; }
  const bill = buildStarterBill(kind, settings, snaps);
  // The appendix states the MPC reading from the reach rows, with its question for counsel (D-204).
  return { bill, checks: checkStarterBill(bill, snaps[0]), reachLimit: `The run leaves out Philadelphia and Pittsburgh: ${mpcReading(snaps[0])} (reach check).`, notes: [FLOOR_CAVEAT] };
}

/** Output folder of a starter bill: outputs/law/starter/<kind> (Pennsylvania, as since L4) or .../nh/<kind>. */
const starterDir = (home: Home, kind: Kind, out?: string) => join(out ?? join(REPO, "outputs/law/starter"), ...(home === "PA" ? [] : [home.toLowerCase()]), kind);

function starter(kind: Kind, v: Record<string, any>): number {
  if (kind !== "adu" && kind !== "missing_middle") { console.error("starter: kind is adu or missing_middle"); return 2; }
  const home = homeOf(v);
  const st = home.toLowerCase();
  const snaps = loadSnapshots(!!v.fixture, home);
  const built = starterFor(home, kind, v.settings ? readJson(v.settings) as Record<string, number | boolean> : {}, snaps);
  let bill = built.bill;
  if (v.edits) bill = applyEdits(bill, readJson(v.edits) as { part: string; find: string; replace: string }[]);
  const checks = home === "NH" ? checkNHStarterBill(bill, snaps[0]) : checkStarterBill(bill, snaps[0]);
  const dir = starterDir(home, kind, v.out);
  mkdirSync(dir, { recursive: true });
  const command = toModelCommand(bill.lever_settings);
  writeFileSync(join(dir, "lever_settings.json"), JSON.stringify(bill.lever_settings, null, 1) + "\n");
  writeFileSync(join(dir, "model_command.txt"), command + "\n");
  let note = "Impact: not computed in this file; the PDF carries the impact appendix from one model run.";
  if (v.run) {
    const run = readJson(v.run) as Record<string, any>;
    const ref = runBundleFromRunFile(run, bill.lever_settings);
    // The run must come from exactly this bill's command (the reproduce command ends with it, nothing added).
    const ran = String(run.reproduce?.command ?? "").split("node cli/run.ts ").pop();
    if (`node cli/run.ts ${ran}` !== command) throw new Error(`run file was not made by this bill's command: ${command}`);
    const r14 = join(dir, "r14");
    mkdirSync(join(r14, "docs/generated/runs"), { recursive: true }); mkdirSync(join(r14, "docs/generated", `${st}-starter-${kind}`), { recursive: true });
    const runRel = `docs/generated/runs/${st}_starter_${kind}.json`;
    writeFileSync(join(r14, runRel), JSON.stringify({ ...run, law: { as_of: bill.snapshot_date, bill: kind } }) + "\n");
    const app = appendixHtml(bill, { ...run, law: { as_of: bill.snapshot_date } }, runRel, built.reachLimit, built.notes, ref);
    writeFileSync(join(r14, "docs/generated", `${st}-starter-${kind}`, "appendix.html"), app.html);
    writeFileSync(join(dir, "bundle.json"), JSON.stringify(ref, null, 1) + "\n");
    note = `Impact: from model run ${ref.run_id} (PDF appendix).`;
    writeFileSync(join(dir, "bill.html"), billHtml(bill, checks, note, app.body));
  } else {
    writeFileSync(join(dir, "bill.html"), billHtml(bill, checks, note, null));
  }
  writeFileSync(join(dir, `${st}_${kind}_starter.docx`), docx(billBlocks(bill, checks, note), bill.header_footer));
  writeFileSync(join(dir, "bill.json"), JSON.stringify({ bill, checks }, null, 1) + "\n");
  const fails = checks.filter((c) => c.status === "fail");
  console.log(`${bill.jurisdiction.abbr} ${kind}: ${bill.parts.length} sections, ${bill.provenance.length} provisions; checks: ${checks.map((c) => c.status).join(", ")}; model command: ${command}`);
  if (fails.length) { console.error(fails.map((c) => `FAIL ${c.check}: ${c.detail}`).join("\n")); return 1; }
  return 0;
}

/** ADU bills of a state in bills/definitions (overlay state FIPS and the ADU scenario). */
export function aduBillDefinitions(fips: string): string[] {
  const dir = join(REPO, "bills/definitions");
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => f.endsWith(".json")).sort().filter((f) => {
    const d = readJson(join(dir, f)) as any;
    return d.overlay?.state_fips === fips && d.overlay?.scenario === "adu_benchmark";
  });
}

/** New Hampshire's scan targets (L7): the two starter bills (default settings); New Hampshire ADU bills in
 *  bills/definitions would be added here (none exist). */
export function nhTargets(snaps: any[], lib: ReturnType<typeof library>) {
  return (["adu", "missing_middle"] as Kind[]).map((kind) => {
    const bill = buildNHStarterBill(kind, {}, snaps);
    return { kind, bill, name: `Starter bill: ${bill.name}`, findings: scanStarter(bill, snaps, lib, NH_TEMPLATES.act.reach_statute),
      ...(kind === "missing_middle" ? { notModeled: { decision_deadline: "the model's approval clock covers ADU pro formas only, not middle housing." }, notAssessed: MIDDLE_NOT_ASSESSED } : {}) };
  });
}

function loopholesNH(v: Record<string, any>): number {
  const snaps = loadSnapshots(!!v.fixture, "NH");
  const home = snaps[0];
  const lib = library(snaps);
  const defs = aduBillDefinitions(home.jurisdiction.state_fips);
  if (defs.length) throw new Error(`New Hampshire ADU bills in bills/definitions (${defs.join(", ")}): add them to the scan targets`);
  const targets = nhTargets(snaps, lib);
  const out = v.out ?? join(REPO, "outputs/law/loopholes/nh");
  const ls = starterRunSettings(targets[0]!.bill);
  mkdirSync(join(out, "adu"), { recursive: true });
  writeFileSync(join(out, "adu", "lever_settings.json"), JSON.stringify(ls, null, 1) + "\n");
  let ests: ReturnType<typeof starterEstimates> = [];
  let body: string | null = null;
  if (v.run) {
    const run = readJson(v.run) as any;
    const want = toModelCommand(ls);
    if (`node cli/run.ts ${String(run.reproduce?.command ?? "").split("node cli/run.ts ").pop()}` !== want) throw new Error(`run file was not made by ${want}`);
    if (MASKED.includes(String(run.state_fips))) throw new Error("masked state (D-157)");
    ests = starterEstimates(targets, run, lib);
    const ext = starterEstimatesExtract(ests, { nh_adu: run }, home.snapshot_date);
    const bad = verifyStarterExtract(ext, { nh_adu: run });
    if (bad.length) throw new Error(bad.join("; "));
    const r14 = join(out, "r14/docs/generated");
    mkdirSync(join(r14, "runs"), { recursive: true }); mkdirSync(join(r14, "nh-loopholes"), { recursive: true });
    writeFileSync(join(r14, "runs/nh_loopholes.json"), JSON.stringify(ext, null, 1) + "\n");
    const page = starterEstimatesHtml(ext, lib, "docs/generated/runs/nh_loopholes.json", "New Hampshire",
      "Decision deadline (slow review): the ADU starter bill sets no decision deadline. Its estimate is the homes the model's ADU deemed-approval clock adds in the run shown below; the clock is the variant named in the run's command (a Pennsylvania Senate bill's clause), which the model applies statewide in New Hampshire as a what-if and to detached ADUs only, so the estimate is biased low. The missing-middle starter bill has a deemed-approval deadline, and the clock covers ADU pro formas only, so middle housing has no modeled loophole.");
    writeFileSync(join(r14, "nh-loopholes/estimates.html"), withInputs(page.html, snaps));
    body = page.body;
  }
  const html = starterReportHtml(lib, targets, body, ests, home.snapshot_date, "New Hampshire",
    `Scanned: the two New Hampshire starter bills (default settings). New Hampshire ADU bills in bills/definitions: none. ${FLOOR_CAVEAT} ${lawInputsLine(lawInputs(snaps))}`);
  const words = textFailures(html.replace(/"[^"]*"/g, " ").replace(/<[^>]+>/g, " "), "durability report", true);
  if (words.length) throw new Error(words.join("; "));
  writeFileSync(join(out, "report.html"), html);
  writeFileSync(join(out, "loopholes.json"), JSON.stringify({ law_package_version: PACKAGE_VERSION, snapshot_date: home.snapshot_date, law_inputs: lawInputs(snaps), library: lib,
    targets: targets.map((t) => ({ name: t.name, findings: t.findings })), bill_definitions: defs, estimates: ests }, null, 1) + "\n");
  for (const t of targets) console.log(`${t.name}: ${t.findings.map((f) => `${f.category} ${f.status}`).join("; ")}`);
  console.log(ests.length ? ests.map((e) => `${e.bill} ${e.category}: ${e.p50} (${e.p10} to ${e.p90}) homes at stake; ${statusText(e)}`).join("\n") : "homes at stake: no run loaded (impact not computed)");
  return 0;
}

function loopholes(v: Record<string, any>): number {
  if (homeOf(v) === "NH") return loopholesNH(v);
  const snaps = loadSnapshots(!!v.fixture);
  const pa = snaps[0];
  // Pennsylvania prevalence from the local implementation tracker, when it is beside the package (D-201).
  const tracker = join(REPO, "assumptions/local_implementation/42.json");
  const prev = prevalencePA(existsSync(tracker) ? readJson(tracker) : null);
  const lib = library(snaps).map((e) => (prev[e.id] ? { ...e, prevalence_pa: prev[e.id] } : e));
  const findings = { "HB 2186": scan("HB 2186", snaps, lib), "SB 1346": scan("SB 1346", snaps, lib), "HB 2185": scan("HB 2185", snaps, lib) } as Record<BillNo, Finding[]>;
  const out = v.out ?? join(REPO, "outputs/law/loopholes");
  const docs = runSettings(pa, snaps);
  for (const [k, doc] of Object.entries(docs)) { mkdirSync(join(out, k), { recursive: true }); writeFileSync(join(out, k, "lever_settings.json"), JSON.stringify(doc, null, 1) + "\n"); }
  let ests: ReturnType<typeof estimates> = [];
  let body: string | null = null;
  let pairing: { run_id: string; checked: string } | null = null;
  if (v["run-hb"] || v["run-sb"]) {
    if (!(v["run-hb"] && v["run-sb"])) throw new Error("both --run-hb and --run-sb are needed");
    const runs = { hb2186: readJson(v["run-hb"]) as any, sb1346: readJson(v["run-sb"]) as any };
    for (const k of ["hb2186", "sb1346"] as const) {
      const want = toModelCommand(docs[k]);
      if (`node cli/run.ts ${String(runs[k].reproduce?.command ?? "").split("node cli/run.ts ").pop()}` !== want) throw new Error(`${k}: run file was not made by ${want}`);
      if (MASKED.includes(String(runs[k].state_fips))) throw new Error("masked state (D-157)");
    }
    // The coverage-gap pair (D-201): SB 1346's run without the clock must give the same all-types block.
    if (v["run-sb-noclock"]) {
      const nc = readJson(v["run-sb-noclock"]) as any;
      if (`node cli/run.ts ${String(nc.reproduce?.command ?? "").split("node cli/run.ts ").pop()}` !== toModelCommand(docs.sb1346_noclock)) throw new Error(`sb1346_noclock: run file was not made by ${toModelCommand(docs.sb1346_noclock)}`);
      const bad = clockIndependence(runs.sb1346, nc);
      if (bad.length) throw new Error(`coverage-gap pair: ${bad.join("; ")}`);
      pairing = { run_id: String(nc.run_id), checked: "SB 1346's all-types block is the same with and without --approval-clock pa_sb1346, so the coverage-gap pair differs, for that block, only by --exclude-places" };
    } else if (v["export-durability"]) throw new Error("--export-durability needs --run-sb-noclock (the coverage-gap pair check)");
    ests = estimates(findings, runs, lib);
    const ext = estimatesExtract(ests, runs, pa.snapshot_date, mpcReading(pa));
    const bad = verifyExtract(ext, runs);
    if (bad.length) throw new Error(bad.join("; "));
    const r14 = join(out, "r14/docs/generated");
    mkdirSync(join(r14, "runs"), { recursive: true }); mkdirSync(join(r14, "pa-loopholes"), { recursive: true });
    writeFileSync(join(r14, "runs/pa_loopholes.json"), JSON.stringify(ext, null, 1) + "\n");
    const page = estimatesHtml(ext, lib, "docs/generated/runs/pa_loopholes.json");
    writeFileSync(join(r14, "pa-loopholes/estimates.html"), withInputs(page.html, snaps));
    body = page.body;
  }
  const html = reportHtml(lib, findings, body, ests, pa.snapshot_date, lawInputsLine(lawInputs(snaps)));
  const generated = html.replace(/"[^"]*"/g, " ").replace(/<[^>]+>/g, " ");  // quoted official text aside
  const words = textFailures(generated, "durability report", true);
  if (words.length) throw new Error(words.join("; "));
  writeFileSync(join(out, "report.html"), html);
  if (v["export-durability"]) {
    if (!ests.length) throw new Error("--export-durability needs both runs");
    const doc = { ...durabilityDocument(lib, findings, ests, pa.snapshot_date, PACKAGE_VERSION), law_inputs: lawInputs(snaps), ...(pairing ? { coverage_pairing: pairing } : {}),
      // The reading the briefs state for SB 1346's reach, from the reach rows (D-204).
      reach_readings: [{ bill: "SB 1346", reading: mpcReading(pa) }] };
    const errs = validate(readJson(join(PKG_ROOT, "schemas/durability-comparison.schema.json")) as never, doc);
    if (errs.length) throw new Error(errs.join("; "));
    writeFileSync(join(REPO, "docs/generated/runs/pa_durability.json"), JSON.stringify(doc, null, 1) + "\n");
    console.log("wrote docs/generated/runs/pa_durability.json");
  }
  writeFileSync(join(out, "loopholes.json"), JSON.stringify({ law_package_version: PACKAGE_VERSION, snapshot_date: pa.snapshot_date, law_inputs: lawInputs(snaps), library: lib,
    records: loopholeRecords(lib, pa.snapshot_date), findings, estimates: ests }, null, 1) + "\n");
  for (const b of Object.keys(findings) as BillNo[]) console.log(`${b}: ${findings[b].map((f) => `${f.category} ${f.status}`).join("; ")}`);
  console.log(ests.length ? ests.map((e) => `${e.bill} ${e.category}: ${e.p50} (${e.p10} to ${e.p90}) homes at stake`).join("\n") : "homes at stake: no runs loaded (impact not computed)");
  return 0;
}

const MASKED = MASKED_STATES; // D-157 list (masked-states.json; lifted D-284)
/** An R14 page with its law inputs in the head (not visible text, so no digit outside an anchor; D-201). */
const withInputs = (html: string, snaps: any[]) => html.replace("<head>", `<head><meta name="glassbox-law-inputs" content='${JSON.stringify(lawInputs(snaps)).replace(/'/g, "&#39;")}'>`);

/** Reach and conflict results for the three bills and the two starter bills (default settings). */
export function reachResults(snaps: any[]): CheckResult[] {
  return [checkTarget({ kind: "bill", number: "HB 2186" }, snaps), checkTarget({ kind: "bill", number: "SB 1346" }, snaps), checkTarget({ kind: "bill", number: "HB 2185" }, snaps),
    checkTarget({ kind: "starter", bill: buildStarterBill("adu", {}, snaps) }, snaps), checkTarget({ kind: "starter", bill: buildStarterBill("missing_middle", {}, snaps) }, snaps)];
}

/** Reach and conflict results for New Hampshire's two starter bills (default settings). */
export function reachResultsNH(snaps: any[]): CheckResult[] {
  return (["adu", "missing_middle"] as Kind[]).map((k) => checkTarget({ kind: "starter", bill: buildNHStarterBill(k, {}, snaps) }, snaps));
}

function reach(v: Record<string, any>): number {
  const home = homeOf(v);
  const snaps = loadSnapshots(!!v.fixture, home);
  const results = home === "NH" ? reachResultsNH(snaps) : reachResults(snaps);
  const html = reachHtml(results, snaps[0].snapshot_date, snaps[0].jurisdiction.name, lawInputsLine(lawInputs(snaps)));
  // Generated wording only: every field except the official-text quotes.
  const generated = JSON.stringify(results, (k, v) => (k === "quote" || k === "qualifier" ? undefined : v));
  const words = textFailures(generated, "reach report", true);
  if (words.length) throw new Error(words.join("; "));
  const out = v.out ?? join(REPO, "outputs/law/reach", ...(home === "PA" ? [] : [home.toLowerCase()]));
  mkdirSync(out, { recursive: true });
  writeFileSync(join(out, "reach.json"), JSON.stringify({ law_package_version: PACKAGE_VERSION, snapshot_date: snaps[0].snapshot_date, law_inputs: lawInputs(snaps), results }, null, 1) + "\n");
  writeFileSync(join(out, "reach.html"), html);
  for (const r of results) console.log(`${r.target}: reach ${r.reach.status} (not reached: ${r.reach.excluded.join("; ") || "none"}); conflicts ${r.conflicts.map((c) => `${c.id} ${c.status} (${c.confidence})`).join(", ") || "none"}; preemption ${r.preemption.status}`);
  return 0;
}

/** One model run through the documented interface: the bill's lever-settings document becomes the arguments of the
 *  model's own command line (no import of model code), run in the repository with the run file written beside the bill. */
function runModel(dir: string): number {
  const doc = readJson(join(dir, "lever_settings.json")) as LeverSettings;
  if (!existsSync(join(REPO, "cli/run.ts"))) { console.error("run-model: the model is not present; impact not computed"); return 2; }
  execFileSync(process.execPath, ["cli/run.ts", ...toModelArgs(doc), "--out-dir", resolve(dir, "run")], { cwd: REPO, stdio: ["ignore", "ignore", "inherit"] });
  console.log(`ran ${toModelCommand(doc)} -> ${join(dir, "run")}`);
  return 0;
}

/** A permissive (BSD-3) Chromium build, as pipeline/briefs.py finds it; closed-license browsers are not used. */
function chromium(): string | null {
  const caches = [join(homedir(), "Library/Caches/ms-playwright"), join(homedir(), ".cache/ms-playwright")];
  for (const c of caches) {
    if (!existsSync(c)) continue;
    for (const d of readdirSync(c).filter((x) => x.startsWith("chromium-")).sort().reverse()) {
      for (const exe of [join(c, d, "chrome-mac/Chromium.app/Contents/MacOS/Chromium"), join(c, d, "chrome-linux/chrome")]) if (existsSync(exe)) return exe;
    }
  }
  return null;
}

async function printOne(exe: string, html: string, pdf: string): Promise<void> {
  const prof = mkdtempSync(join(tmpdir(), "glassbox-law-chromium-"));
  const p = spawn(exe, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
    "--disable-component-update", "--disable-sync", "--disable-extensions", `--user-data-dir=${prof}`, "--no-pdf-header-footer", `--print-to-pdf=${pdf}`,
    "--use-mock-keychain", "--password-store=basic", // no stored credentials needed: keep macOS Chromium off the login keychain
    pathToFileURL(resolve(html)).href], { stdio: "ignore" });
  const t0 = Date.now();
  while (Date.now() - t0 < 120000) {
    if (existsSync(pdf) && readFileSync(pdf).subarray(-8).toString().includes("%%EOF")) break;
    await new Promise((r) => setTimeout(r, 250));
  }
  // Headless Chromium on macOS writes the PDF but may not exit (as in pipeline/briefs.py): stop it, wait, clean up.
  const exited = new Promise((r) => p.once("exit", r));
  p.kill();
  await Promise.race([exited, new Promise((r) => setTimeout(r, 10000))]);
  rmSync(prof, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  if (!(existsSync(pdf) && statSync(pdf).size > 0)) throw new Error(`PDF print failed: ${html}`);
}

function printPdfs(dir: string): number | Promise<number> {
  const exe = chromium();
  if (!exe) { console.error("pdf: no permissive local Chromium found (Playwright cache); Word file only"); return 2; }
  const kind = dir.replace(/\/$/, "").split("/").pop()!;
  if (kind !== "adu" && kind !== "missing_middle") { console.error("pdf: the directory must be outputs/law/starter/[nh/]<adu|missing_middle>"); return 2; }
  const st = HOMES.map((x) => x.toLowerCase()).find((x) => existsSync(join(dir, "r14/docs/generated", `${x}-starter-${kind}`, "appendix.html")));
  if (!st) { console.error("pdf: no appendix; run starter with --run first"); return 2; }
  const app = join(dir, "r14/docs/generated", `${st}-starter-${kind}`, "appendix.html");
  const jobs: [string, string][] = [[join(dir, "bill.html"), join(dir, `${st}_${kind}_starter.pdf`)], [app, app.replace(/\.html$/, ".pdf")]];
  return (async (): Promise<number> => {
    for (const [h, p] of jobs) { rmSync(p, { force: true }); await printOne(exe, h, p); }
    const rec = join(dir, "r14/docs/generated/pdf_sources.json");
    const rel = `docs/generated/${st}-starter-${kind}/appendix.pdf`;
    writeFileSync(rec, JSON.stringify({ [rel]: createHash("sha256").update(readFileSync(app)).digest("hex") }, null, 1) + "\n");
    console.log(`printed ${jobs.map(([, p]) => p).join(", ")}`);
    return 0;
  })();
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const r = main(process.argv.slice(2)) as number | Promise<number>;
  Promise.resolve(r).then((code) => { process.exitCode = code; });
}
