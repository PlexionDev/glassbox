/**
 * Contract tests (LAW-MOTOR-BUILD.md §1.3, §10): no cross-imports between the law package and the model, and the two
 * interface documents validate in both directions. Checks that need the model's files (cli/run.ts options,
 * assumption ids, lever ids, the no-inspection list, bill overlays) read them as text and are skipped when the
 * package runs without the model present.
 */

import "./masked-fixture.ts"; // D-284: masking machinery tested on the fixture list
import { strict as assert } from "node:assert";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { checkLeverSettings, impactSection, IMPACT_NOT_COMPUTED, LEVER_SETTINGS_SCHEMA, MASKED_STATES, MODEL_OPTIONS, RUN_BUNDLE_SCHEMA, runBundleFromRunFile, toModelCommand, type LeverSettings } from "../src/contract.ts";
import { validate } from "../src/jsonschema.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const MODEL_PRESENT = existsSync(join(ROOT, "cli", "run.ts")) && existsSync(join(ROOT, "model", "src"));
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));

function walk(dir: string, exts: string[], skip: string[] = []): string[] {
  if (!existsSync(dir)) return [];
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (name === "node_modules" || name.startsWith(".") || skip.some((s) => p === s || p.startsWith(s + sep))) continue;
    if (statSync(p).isDirectory()) out.push(...walk(p, exts, skip));
    else if (exts.some((e) => name.endsWith(e))) out.push(p);
  }
  return out;
}

/** Module specifiers of import / export-from / side-effect import / dynamic import / require (string or template literal)
 *  in a TypeScript or JavaScript file, after comments are stripped. A template literal with ${} is returned as written,
 *  so it never resolves inside the package and fails the law-side check (no computed imports). */
export function specifiers(src: string): string[] {
  const code = src.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/(^|[^:"'`\\])\/\/[^\n]*/g, "$1");
  const rx = /(?:^|[^\w.$])(?:import|export)\s[^"'`;]*?\sfrom\s*["'`]([^"'`]+)["'`]|(?:^|[^\w.$])import\s*["'`]([^"'`]+)["'`]|\bimport\s*\(\s*["'`]([^"'`]+)["'`]|\brequire\s*\(\s*["'`]([^"'`]+)["'`]/gm;
  return [...code.matchAll(rx)].map((m) => m[1] ?? m[2] ?? m[3] ?? m[4]!).filter(Boolean);
}

/** Any dynamic import or require whose argument is not a plain string literal (cannot be checked statically). */
const computedImport = (src: string) => /\b(?:import|require)\s*\(\s*(?!["'][^"'`$]*["']\s*\))[^)]/.test(src.replace(/\/\*[\s\S]*?\*\//g, " "));

const CODE_EXTS = [".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs", ".jsx"];
const fixtures = readdirSync(join(PKG, "fixtures/lever-settings")).map((f) => join(PKG, "fixtures/lever-settings", f));

test("law package imports only node built-ins and its own files", () => {
  const files = walk(PKG, CODE_EXTS);
  assert.ok(files.length > 3);
  for (const f of files) {
    let src = readFileSync(f, "utf8");
    // This file holds sample import strings for the scanner test: only its header (real imports) is scanned.
    if (f === fileURLToPath(import.meta.url)) src = src.slice(0, src.indexOf("const PKG ="));
    assert.ok(!computedImport(src), `${relative(ROOT, f)} has a computed import or require`);
    for (const s of specifiers(src)) {
      if (s.startsWith("node:")) continue;
      assert.ok(s.startsWith("."), `${relative(ROOT, f)} imports a package (${s}); the law package has no dependencies`);
      const target = resolve(dirname(f), s);
      assert.ok(target.startsWith(PKG + sep), `${relative(ROOT, f)} imports ${s}, outside packages/law (model internals are off limits)`);
    }
  }
});

test("model code never imports or references the law package", { skip: !MODEL_PRESENT && "model not present" }, () => {
  const ts = ["model", "cli", "app/src", "app/lib", "app/scripts", "tests/model", "tests/app", "scripts", "tools"].flatMap((d) => walk(join(ROOT, d), CODE_EXTS));
  for (const f of ts) {
    const src = readFileSync(f, "utf8");
    assert.ok(!/packages\/law|glassbox-law/.test(src), `${relative(ROOT, f)} names the law package`);
    for (const s of specifiers(src)) assert.ok(!resolve(dirname(f), s).startsWith(PKG + sep), `${relative(ROOT, f)} imports the law package (${s})`);
  }
  const py = ["pipeline", "bills", "adapters", "districts", "levers", "tools", "scripts"].flatMap((d) => walk(join(ROOT, d), [".py"], [join(ROOT, "pipeline", "law")]));
  const rx = /^\s*(?:from\s+pipeline\.law\b|from\s+pipeline\s+import\s+[^\n]*\blaw\b|import\s+pipeline\.law\b)|packages\/law|pipeline\/law/m;
  for (const f of py) assert.ok(!rx.test(readFileSync(f, "utf8")), `${relative(ROOT, f)} references the law package`);
});

test("import scanner catches every import form", () => {
  const forms = ['import x from "../../model/a.ts";', 'import type { T } from "../../cli/b.ts";', 'export * from "../../model/c.ts";',
    'import {\n  a, // "quoted" comment\n  b,\n} from "../../model/d.ts";', 'import "../../model/e.ts";', 'const m = await import("../../model/f.ts");',
    'const m = require("../../model/g.ts");', 'const m = await import(`../../model/h.ts`);'];
  for (const f of forms) assert.equal(specifiers(f).length, 1, f);
  assert.ok(computedImport("await import(`../${x}.ts`)") && computedImport("require(name)") && !computedImport('await import("./a.ts")'));
});

test("schemas use only keywords the validator checks", () => {
  assert.deepEqual(validate(LEVER_SETTINGS_SCHEMA, readJson(fixtures[0]!)), []);
  assert.deepEqual(validate(RUN_BUNDLE_SCHEMA, runBundleFromRunFile(readJson(join(PKG, "fixtures/run-bundle/synthetic_run_42.json")))), []);
});

test("law -> model: every lever-settings fixture validates and maps to model arguments", () => {
  for (const f of fixtures) {
    const doc = readJson(f) as LeverSettings;
    assert.deepEqual(checkLeverSettings(doc), [], f);
    assert.match(toModelCommand(doc), /^node cli\/run\.ts --state \d{2}/);
  }
});

test("law -> model: invalid documents are refused", () => {
  const doc = readJson(fixtures[0]!) as Record<string, unknown>;
  const bad = (mutate: (d: Record<string, any>) => void) => { const d = structuredClone(doc) as Record<string, any>; mutate(d); return checkLeverSettings(d); };
  assert.ok(bad((d) => { d.model_inputs.options["refit"] = "x"; }).some((e) => /unexpected property refit/.test(e)), "unknown option refused");
  assert.ok(bad((d) => { d.model_inputs.options["exclude-places"] = "Philadelphia"; }).length > 0, "malformed exclusion refused");
  assert.ok(bad((d) => { d.jurisdiction.state_fips = "PA"; }).length > 0, "state must be a FIPS code");
  assert.ok(bad((d) => { d.provisions = []; }).length > 0, "at least one provision");
  assert.ok(bad((d) => { d.provisions[0].mapping = "not_modeled"; delete d.provisions[0].bias; }).some((e) => /bias/.test(e)), "not_modeled needs a bias");
  assert.ok(bad((d) => { d.model_inputs.set = [{ id: "a", value: 1 }, { id: "a", value: 2 }]; }).some((e) => /twice/.test(e)));
  for (const v of ["1 --refit x", "1;rm", "$(x)", "`x`", "1|sh", "a&b", "x>y"]) assert.ok(bad((d) => { d.model_inputs.set = [{ id: "a", value: v }]; }).length > 0, `no injection through ${v}`);
  assert.ok(bad((d) => { d.model_inputs.options["constructor"] = "x"; }).some((e) => /unexpected property constructor/.test(e)), "prototype keys are not properties");
});

test("law -> model: every option is a cli/run.ts option, every pin an assumption, every lever a library entry", { skip: !MODEL_PRESENT && "model not present" }, () => {
  const run = readFileSync(join(ROOT, "cli/run.ts"), "utf8");
  const parse = run.slice(run.indexOf("parseArgs({ options: {"), run.indexOf("} });", run.indexOf("parseArgs({ options: {")));
  for (const k of MODEL_OPTIONS) assert.match(parse, new RegExp(`(^|\\s)"?${k}"?: \\{ type: "string"`, "m"), `--${k} is not a string option of cli/run.ts`);
  const assumptions = walk(join(ROOT, "assumptions"), [".yaml"]).map((f) => readFileSync(f, "utf8")).join("\n");
  for (const f of fixtures) {
    const doc = readJson(f) as LeverSettings;
    for (const s of doc.model_inputs.set) assert.match(assumptions, new RegExp(`^\\s*- id: ${s.id}\\s*$`, "m"), `${s.id} is not in assumptions/*.yaml`);
    for (const p of doc.provisions) assert.ok(existsSync(join(ROOT, "levers", `${p.lever}.yaml`)), `lever ${p.lever} not in levers/`);
  }
});

test("law -> model: bill fixtures produce the same command as the bill layer's overlays", { skip: !MODEL_PRESENT && "model not present" }, () => {
  for (const f of fixtures) {
    const doc = readJson(f) as LeverSettings;
    const def = join(ROOT, "bills/definitions", `${doc.source!.bill!.replace(" ", "").toLowerCase()}.json`);
    if (!existsSync(def)) continue;
    assert.equal(toModelCommand(doc), readJson(def).overlay.command, f);
  }
});

test("model -> law: a run file becomes a schema-valid run-bundle reference", () => {
  const run = readJson(join(PKG, "fixtures/run-bundle/synthetic_run_42.json"));
  const ref = runBundleFromRunFile(run, readJson(fixtures[0]!));
  assert.deepEqual(validate(RUN_BUNDLE_SCHEMA, ref), []);
  assert.equal(ref.run_id, "0123456789ab");
  assert.ok(!ref.results.masked && ref.results.scenarios.map((s) => s.scenario).join(",") === "adu_benchmark,adu_all_types_scenario");
  assert.match(ref.lever_settings_sha256!, /^[0-9a-f]{64}$/);
  assert.throws(() => runBundleFromRunFile({ ...run, run_id: "not-a-run" }), /run_id/);
  assert.throws(() => runBundleFromRunFile({ ...run, baseline: {} }), /baseline/);
});

test("model -> law: a real fixture-mode run file validates, if one exists", { skip: !existsSync(join(ROOT, "outputs/golden/fixtures/run_42.json")) && "no fixture run (make golden-ci writes one)" }, () => {
  const ref = runBundleFromRunFile(readJson(join(ROOT, "outputs/golden/fixtures/run_42.json")));
  assert.deepEqual(validate(RUN_BUNDLE_SCHEMA, ref), []);
  assert.ok(!ref.results.masked && ref.results.scenarios.length >= 4);
});

test("masked states (D-157): results become a hash, never values", () => {
  const run = readJson(join(PKG, "fixtures/run-bundle/synthetic_run_42.json"));
  for (const fips of MASKED_STATES) {
    const ref = runBundleFromRunFile({ ...run, state_fips: fips, reproduce: { ...run.reproduce, command: `node cli/run.ts --state ${fips}` } });
    assert.ok(ref.results.masked);
    assert.ok(!("baseline_five_year_total" in ref.results) && !("scenarios" in ref.results), "no result value carried");
    assert.ok(impactSection(ref).join(" ").includes("D-157"));
  }
});

test("masked states (D-157): a bundle carrying values for a masked state is refused", () => {
  const ref = runBundleFromRunFile(readJson(join(PKG, "fixtures/run-bundle/synthetic_run_42.json")));
  assert.throws(() => impactSection({ ...ref, state_fips: "53", command: "node cli/run.ts --state 53" }), /D-157/);
  assert.throws(() => impactSection({ ...ref, command: "node cli/run.ts --state 44" }), /state_fips/);
  assert.doesNotThrow(() => runBundleFromRunFile({ ...readJson(join(PKG, "fixtures/run-bundle/synthetic_run_42.json")), approval_clock_scenario: null }));
});

test("masked-state list matches validation/no_inspection.json", { skip: !existsSync(join(ROOT, "validation/no_inspection.json")) && "model not present" }, () => {
  // The package's live copy (this test runs on the fixture list, D-284) against the repository rule: both empty since the lift
  const repo = readJson(join(ROOT, "validation/no_inspection.json")).states.map((s: { fips: string }) => s.fips).sort();
  assert.deepEqual(readJson(join(PKG, "masked-states.json")).states.map((s: { fips: string }) => s.fips).sort(), repo);
  assert.deepEqual([...MASKED_STATES].sort(), ["26", "30", "37", "53"], "fixture list");
});

test("standalone: no run means 'impact not computed'", () => {
  assert.deepEqual(impactSection(null), [`Impact: ${IMPACT_NOT_COMPUTED}.`]);
});

test("model pin (D-201): model/src, cli/run.ts and the assumption versions match the model in the repo; status prints each", { skip: !MODEL_PRESENT && "model not present" }, async () => {
  const { MODEL_PIN } = await import("../src/contract.ts");
  const { assumptionVersions, cliRunHash, modelCodeHash, pinStatus } = await import("../src/cli.ts");
  assert.equal(modelCodeHash(ROOT), MODEL_PIN.model_code_sha256, "model/src changed: re-run the law tests against it and re-pin");
  assert.equal(cliRunHash(ROOT), MODEL_PIN.cli_run_sha256, "cli/run.ts changed: re-run the law tests against it and re-pin");
  assert.deepEqual(assumptionVersions(ROOT), MODEL_PIN.assumptions_versions, "an assumption version changed: re-pin");
  assert.ok(pinStatus(ROOT).every((p) => p.match));
  const run = JSON.parse(readFileSync(join(PKG, "fixtures/run-bundle/synthetic_run_42.json"), "utf8"));
  const other = { ...run, reproduce: { ...run.reproduce, model_code_sha256: MODEL_PIN.model_code_sha256, assumptions_versions: ["baseline-v9"] } };
  assert.match(impactSection(runBundleFromRunFile(other)).join("\n"), /assumption versions differ from those this package was tested against/);
});

test("run bundle (D-205): per-district increments carried with their run-file pointers; schema-valid; masked states carry none", () => {
  const run = JSON.parse(readFileSync(join(PKG, "fixtures/run-bundle/synthetic_run_42.json"), "utf8"));
  const r = { p10: 1, p50: 2, p90: 3 };
  run.district_increments = { scenarios: ["adu_benchmark"], lower: [{ district: "001", homes_added_five_year: { adu_benchmark: { reached: true, homes_added_five_year: r } }, balance_2027_2031: { current_law: r, adu_benchmark: r } }],
    upper: [{ district: "01", homes_added_five_year: { adu_benchmark: { reached: false, homes_added_five_year: null } } }] };
  const ref = runBundleFromRunFile(run);
  assert.equal(validate(RUN_BUNDLE_SCHEMA, ref).length, 0, JSON.stringify(validate(RUN_BUNDLE_SCHEMA, ref)));
  const d = (ref.results as any).districts[0];
  assert.equal(d.scenario, "adu_benchmark");
  assert.deepEqual(d.rows.map((x: any) => [x.chamber, x.district, x.reached, x.pointer]), [["lower", "001", true, "/district_increments/lower/0"], ["upper", "01", false, "/district_increments/upper/0"]]);
  assert.equal(d.rows[1].homes_added_five_year, null);
  const masked = runBundleFromRunFile({ ...run, state_fips: "53", reproduce: { ...run.reproduce, command: run.reproduce.command.replace("--state 42", "--state 53") } });
  assert.ok(masked.results.masked && !("districts" in masked.results));
});
