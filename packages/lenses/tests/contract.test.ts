/**
 * Contract tests (LENSES-MOTOR-BUILD.md §4): the lenses package imports nothing from the model or the law package,
 * neither of them imports the lenses, and the published documents the lenses read match the lenses' schemas. Checks
 * that need the model's or the law package's files read them as text and are skipped when the package runs alone.
 * The model-goldens check (byte-identical with the package present or absent) is in golden.test.ts.
 */

import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { MASKED_STATES, SCHEMAS } from "../src/inputs.ts";
import { validate, assertSupported } from "../src/jsonschema.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const MODEL_PRESENT = existsSync(join(ROOT, "cli", "run.ts")) && existsSync(join(ROOT, "model", "src"));
const LAW_PRESENT = existsSync(join(ROOT, "packages", "law", "package.json"));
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

/** Module specifiers of import / export-from / side-effect import / dynamic import / require, after comments are stripped. */
export function specifiers(src: string): string[] {
  const code = src.replace(/\/\*[\s\S]*?\*\//g, " ").replace(/(^|[^:"'`\\])\/\/[^\n]*/g, "$1");
  const rx = /(?:^|[^\w.$])(?:import|export)\s[^"'`;]*?\sfrom\s*["'`]([^"'`]+)["'`]|(?:^|[^\w.$])import\s*["'`]([^"'`]+)["'`]|\bimport\s*\(\s*["'`]([^"'`]+)["'`]|\brequire\s*\(\s*["'`]([^"'`]+)["'`]/gm;
  return [...code.matchAll(rx)].map((m) => m[1] ?? m[2] ?? m[3] ?? m[4]!).filter(Boolean);
}
const computedImport = (src: string) => /\b(?:import|require)\s*\(\s*(?!["'][^"'`$]*["']\s*\))[^)]/.test(src.replace(/\/\*[\s\S]*?\*\//g, " "));
const CODE_EXTS = [".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs", ".jsx"];

test("lenses package imports only node built-ins and its own files (no model or law internals)", () => {
  const files = walk(PKG, CODE_EXTS);
  assert.ok(files.length > 5);
  for (const f of files) {
    let src = readFileSync(f, "utf8");
    // This file holds sample import strings for the scanner test: only its header (real imports) is scanned.
    if (f === fileURLToPath(import.meta.url)) src = src.slice(0, src.indexOf("const PKG ="));
    assert.ok(!computedImport(src), `${relative(ROOT, f)} has a computed import or require`);
    for (const s of specifiers(src)) {
      if (s.startsWith("node:")) continue;
      assert.ok(s.startsWith("."), `${relative(ROOT, f)} imports a package (${s}); the lenses package has no dependencies`);
      assert.ok(resolve(dirname(f), s).startsWith(PKG + sep), `${relative(ROOT, f)} imports ${s}, outside packages/lenses (model and law internals are off limits)`);
    }
  }
});

test("model code, the app and the law package never import or name the lenses package", { skip: !MODEL_PRESENT && "model not present" }, () => {
  const ts = ["model", "cli", "app/src", "app/lib", "app/scripts", "tests", "scripts", "tools", "packages/law"].flatMap((d) => walk(join(ROOT, d), CODE_EXTS));
  assert.ok(ts.length > 20);
  for (const f of ts) {
    const src = readFileSync(f, "utf8");
    assert.ok(!/packages\/lenses|glassbox-lenses/.test(src), `${relative(ROOT, f)} names the lenses package`);
    for (const s of specifiers(src)) assert.ok(!resolve(dirname(f), s).startsWith(PKG + sep), `${relative(ROOT, f)} imports the lenses package (${s})`);
  }
  const py = ["pipeline", "bills", "adapters", "districts", "levers", "tools", "scripts"].flatMap((d) => walk(join(ROOT, d), [".py"]));
  for (const f of py) assert.ok(!/packages\/lenses|glassbox-lenses/.test(readFileSync(f, "utf8")), `${relative(ROOT, f)} references the lenses package`);
});

test("import scanner catches every import form", () => {
  const forms = ['import x from "../../model/a.ts";', 'import type { T } from "../../cli/b.ts";', 'export * from "../law/c.ts";',
    'import {\n  a, // "quoted" comment\n  b,\n} from "../../model/d.ts";', 'import "../../model/e.ts";', 'const m = await import("../../model/f.ts");',
    'const m = require("../../model/g.ts");', 'const m = await import(`../../model/h.ts`);'];
  for (const f of forms) assert.equal(specifiers(f).length, 1, f);
  assert.ok(computedImport("await import(`../${x}.ts`)") && computedImport("require(name)") && !computedImport('await import("./a.ts")'));
});

test("schemas use only keywords the validator checks", () => {
  for (const s of Object.values(SCHEMAS)) assert.doesNotThrow(() => assertSupported(s));
  assert.deepEqual(validate(SCHEMAS.run, readJson(join(PKG, "fixtures/run/synthetic_run_42.json"))), []);
  assert.deepEqual(validate(SCHEMAS.lawReach, readJson(join(PKG, "fixtures/law/reach.json"))), []);
  assert.deepEqual(validate(SCHEMAS.lawLoopholes, readJson(join(PKG, "fixtures/law/loopholes.json"))), []);
});

// Published run files of states that are not masked (D-157): the extracts in docs/generated/runs and, when
// `make golden-ci` has written them, the fixture-mode runs. Masked states' outputs are never opened here.
const MASKED = new Set(MASKED_STATES);
const publishedRuns = () => [
  ...(existsSync(join(ROOT, "docs/generated/runs")) ? readdirSync(join(ROOT, "docs/generated/runs")).filter((f) => /^(pa|nh)(_hb2185|_hb2186|_sb1346|_levers)?\.json$/.test(f)).map((f) => join(ROOT, "docs/generated/runs", f)) : []),
  ...["42", "33", "44"].filter((s) => !MASKED.has(s)).map((s) => join(ROOT, `outputs/golden/fixtures/run_${s}.json`)).filter(existsSync),
];

test("model -> lenses: every published run file of an unmasked state matches the run-file schema", { skip: !MODEL_PRESENT && "model not present" }, () => {
  const runs = publishedRuns();
  assert.ok(runs.length >= 2, "expected the PA and NH run extracts");
  for (const f of runs) {
    const doc = readJson(f);
    assert.ok(!MASKED.has(doc.state_fips), `${f}: a masked state's output must not be read here`);
    assert.deepEqual(validate(SCHEMAS.run, doc), [], relative(ROOT, f));
  }
});

test("law -> lenses: the published durability comparison matches the lenses' schema, and every field it requires is declared by the law package's schema", { skip: !LAW_PRESENT && "law package not present" }, () => {
  const f = join(ROOT, "docs/generated/runs/pa_durability.json");
  assert.deepEqual(validate(SCHEMAS.lawDurability, readJson(f)), []);
  const law = readJson(join(ROOT, "packages/law/schemas/durability-comparison.schema.json"));
  // Every field the lenses require is one the law package's own schema declares (law_inputs is declared there, not required).
  for (const r of SCHEMAS.lawDurability["required"] as string[]) assert.ok((law.required as string[]).includes(r) || Object.hasOwn(law.properties, r), `${r} is not a field of the law package's own schema`);
});

test("law -> lenses: law-package reach and loophole outputs match the lenses' schemas, if they exist", { skip: !existsSync(join(ROOT, "outputs/law")) && "no law outputs (make law-reach, make law-loopholes write them)" }, () => {
  const found = [...walk(join(ROOT, "outputs/law/reach"), [".json"]).filter((f) => f.endsWith(`${sep}reach.json`)).map((f) => [f, SCHEMAS.lawReach] as const),
    ...walk(join(ROOT, "outputs/law/loopholes"), [".json"]).filter((f) => f.endsWith(`${sep}loopholes.json`) && !f.includes(`${sep}r14${sep}`)).map((f) => [f, SCHEMAS.lawLoopholes] as const)];
  for (const [f, s] of found) assert.deepEqual(validate(s, readJson(f)), [], relative(ROOT, f));
});

test("law -> lenses: the law package's committed reach and loophole goldens match the lenses' schemas (incl. uncertain reach rows)", { skip: !LAW_PRESENT && "law package not present" }, () => {
  const item = (schema: Record<string, unknown>, def: string) => ({ $defs: schema["$defs"], $ref: `#/$defs/${def}` });
  const dir = join(ROOT, "packages/law/fixtures/reach");
  const goldens = readdirSync(dir).filter((f) => f.endsWith("_golden.json"));
  assert.ok(goldens.length >= 2);
  let uncertain = 0;
  for (const f of goldens) {
    const doc = readJson(join(dir, f));
    for (const r of Array.isArray(doc) ? doc : [doc]) {
      assert.deepEqual(validate(item(SCHEMAS.lawReach, "result"), r), [], f);
      uncertain += (r.reach.rows as { covered: string }[]).filter((x) => x.covered === "uncertain").length;
    }
  }
  assert.ok(uncertain > 0, "the goldens carry uncertain rows, so the schema is tested on them");
  const loop = readJson(join(ROOT, "packages/law/fixtures/loopholes/pa_loopholes_golden.json"));
  for (const [bill, fs] of Object.entries(loop.findings as Record<string, unknown[]>)) for (const x of fs) assert.deepEqual(validate(item(SCHEMAS.lawLoopholes, "finding"), x), [], bill);
});

test("law -> lenses: whole law-package output files (reach and loopholes, PA and NH, from the law CLI on its fixtures) match the lenses' schemas", { skip: !LAW_PRESENT && "law package not present", timeout: 120_000 }, () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-law-"));
  try {
    const law = (...a: string[]) => execFileSync(process.execPath, [join(ROOT, "packages/law/src/cli.ts"), ...a], { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
    law("reach", "--fixture", "--out", join(dir, "reach_pa"));
    law("reach", "--fixture", "--state", "nh", "--out", join(dir, "reach_nh"));
    law("loopholes", "--fixture", "--out", join(dir, "loop_pa"));
    law("loopholes", "--fixture", "--state", "nh", "--out", join(dir, "loop_nh"));
    for (const [f, s, home] of [["reach_pa/reach.json", SCHEMAS.lawReach, "PA"], ["reach_nh/reach.json", SCHEMAS.lawReach, "NH"], ["loop_pa/loopholes.json", SCHEMAS.lawLoopholes, "PA"], ["loop_nh/loopholes.json", SCHEMAS.lawLoopholes, "NH"]] as const) {
      const doc = readJson(join(dir, f));
      assert.deepEqual(validate(s, doc), [], f);
      assert.equal(doc.law_inputs[0].jurisdiction, home, `${f}: home jurisdiction first`);
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("masked-state list matches validation/no_inspection.json", { skip: !existsSync(join(ROOT, "validation/no_inspection.json")) && "model not present" }, () => {
  const repo = readJson(join(ROOT, "validation/no_inspection.json")).states.map((s: { fips: string }) => s.fips).sort();
  assert.deepEqual([...MASKED_STATES].sort(), repo);
});
