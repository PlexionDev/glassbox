/**
 * Threshold register (LENSES-MOTOR-BUILD.md §2, V2): complete, consistent, traceable to the input schemas, with the
 * builder and lender judgment thresholds marked for Paul, and the readable copy generated from it.
 */

import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { SCHEMAS } from "../src/inputs.ts";
import { LENS_ORDER, loadRegister, PAUL_LENSES, present, REGISTER_PATH, registerErrors, registerMarkdown, resolves, type Register } from "../src/thresholds.ts";
import { parseYaml } from "../src/yaml.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const S = SCHEMAS as unknown as Record<string, Record<string, unknown>>;
const reg = loadRegister();
const checks = reg.lenses.flatMap((l) => l.checks.map((c) => ({ lens: l.id, c })));

test("the register passes its own checks", () => {
  assert.deepEqual(registerErrors(reg, S), []);
});

test("five lenses in project order, each with checks; the spec's example checks are all there", () => {
  assert.deepEqual(reg.lenses.map((l) => l.id), LENS_ORDER);
  const ids = checks.map((x) => x.c.id);
  for (const id of ["rules.approval_path", "rules.reach", "rules.open_loopholes", "rules.parking", "rules.parking_loophole", "site.lot_fit", "site.teardown", "site.infrastructure", "site.hazard_cost",
    "market.absorption", "market.vacancy", "market.long_range", "market.substitution", "market.price_effect", "money.loan_type", "money.dscr", "money.ltv", "money.thin_comps",
    "money.subsidy_layers", "builder.margin", "builder.vs_single_family", "builder.approval_time", "builder.code_cost_jump", "builder.capacity"]) assert.ok(ids.includes(id), id);
});

test("Paul's rulings (2026-10-20): judgment values signed off, interim money and builder checks uncolored, equity 25%, mixed marker, turbo-required checks", () => {
  for (const { lens, c } of checks) if (PAUL_LENSES.includes(lens) && c.evidence_grade === "judgment" && c.rule.kind !== "not_colored") assert.equal(c.review, "signed_off", c.id);
  assert.ok(!JSON.stringify(reg).includes("awaiting_paul"), "no item still awaits Paul");
  for (const id of ["money.dscr", "money.ltv", "builder.margin"]) assert.equal(checks.find((x) => x.c.id === id)!.c.basis.interim_view, "likely_understated", id);
  const eq = reg.parameters.find((p) => p.id === "equity_share")!;
  assert.deepEqual([eq.value, eq.plausible_range], [0.25, [0.10, 0.30]]);
  assert.equal(reg.rollup.mixed_marker.red_share_at_least, 0.10);
  for (const id of ["money.thin_comps", "builder.vs_single_family"]) assert.match(checks.find((x) => x.c.id === id)!.c.required_from_turbo ?? "", /next model freeze/, id);
  for (const id of ["money.dscr", "money.ltv"]) assert.equal(checks.find((x) => x.c.id === id)!.c.source.type, "lending_convention", id);
  const dscr = checks.find((x) => x.c.id === "money.dscr")!.c;
  assert.deepEqual([dscr.rule.green, dscr.rule.red], [1.25, 1.15], "Paul's DSCR ruling: red below HUD's 1.15, green from Freddie Mac's 1.25");
  assert.match(dscr.source.citation, /Red line = the most lenient published minimum found[\s\S]*2025-03hsgml\.pdf[\s\S]*Green line[\s\S]*conventional_forwards\.pdf/);
  assert.match(reg.ruling ?? "", /reviewer's sign-off on\s+judgment values, not expert confirmation/);
  const md = registerMarkdown(reg);
  assert.ok(!/(?<!not )expert confirmation/.test(md) && !/(?<!not )expert confirmation/.test(readFileSync(REGISTER_PATH, "utf8")), "never called expert confirmation");
  assert.match(md, /interim, likely understated/);
});

test("lending-guide citations match passing entries of the committed citation check, quotes under 15 words", { skip: !existsSync(join(ROOT, "validation/citation_checks.json")) && "model not present" }, () => {
  const rec = JSON.parse(readFileSync(join(ROOT, "validation/citation_checks.json"), "utf8"));
  const ok = new Map((rec.checks as { id: string; matched: boolean; url: string; quote: string | null }[]).map((c) => [c.id, c]));
  const sources = [...checks.map((x) => x.c.source), ...reg.parameters.map((p) => p.source)].filter((s) => s.guide_checks);
  assert.ok(sources.length >= 3);
  for (const s of sources) for (const g of s.guide_checks!) {
    const c = ok.get(g);
    assert.ok(c && c.matched, `${g} not matched in validation/citation_checks.json`);
    assert.ok(s.citation.includes(c!.url), `${g}: the citation gives the checked URL`);
    if (c!.quote) assert.ok(c!.quote.split(/\s+/).length < 15);
    for (const m of s.citation.matchAll(/\(read (\d{4}-\d{2}-\d{2})/g)) assert.equal(m[1], rec.checked, `${g}: the citation's read date is the check's date`);
  }
});

test("checks that need the turbocharger say what they use meanwhile", () => {
  const turbo = checks.filter((x) => x.c.basis.needs_turbo);
  assert.ok(turbo.length >= 6);
  for (const { c } of turbo) assert.ok(c.inputs.includes("turbo:(not adopted)") && (c.basis.interim_input || c.basis.no_input), c.id);
  for (const id of ["money.dscr", "money.ltv", "builder.margin", "builder.vs_single_family", "builder.approval_time"]) assert.ok(turbo.some((x) => x.c.id === id), id);
});

test("every literature citation is complete; only checked guide quotes are quoted", () => {
  for (const { c } of checks) {
    if (c.source.type === "literature") assert.match(c.source.citation, /\(\d{4}\).*\d+(\(\d+\))?:\s?\d+/, c.id);
    // Only a lending-guide citation may quote, and only its checked quote (under 15 words, where the guide's terms allow).
    const quoted = [...c.source.citation.matchAll(/"([^"]+)"/g)].map((m) => m[1]!);
    if (c.source.type !== "lending_convention") assert.equal(quoted.length + (/[“”]/.test(c.source.citation) ? 1 : 0), 0, `${c.id}: citations name the source; they do not quote it`);
    else if (existsSync(join(ROOT, "validation/citation_checks.json"))) {
      const rec = JSON.parse(readFileSync(join(ROOT, "validation/citation_checks.json"), "utf8")) as { checks: { id: string; quote: string | null }[] };
      const allowed = rec.checks.filter((g) => c.source.guide_checks?.includes(g.id)).map((g) => g.quote);
      for (const q of quoted) assert.ok(allowed.includes(q) && q.split(/\s+/).length < 15, `${c.id}: "${q}" is not a checked guide quote`);
    }
  }
});

test("the readable register is the generated copy", () => {
  assert.equal(readFileSync(join(ROOT, "docs/LENSES-THRESHOLDS.md"), "utf8"), registerMarkdown(reg));
});

test("register checks catch the mistakes they exist for", () => {
  const mutate = (f: (r: Register) => void) => { const r = structuredClone(reg); f(r); return registerErrors(r, S); };
  const dscr = (r: Register) => r.lenses[3]!.checks.find((c) => c.id === "money.dscr")!;
  const margin = (r: Register) => r.lenses[4]!.checks.find((c) => c.id === "builder.margin")!;
  assert.ok(mutate((r) => { margin(r).review = "proposed"; }).some((e) => /sign-off/.test(e)), "builder judgment without Paul's sign-off");
  assert.ok(mutate((r) => { dscr(r).source.citation = "Freddie Mac term sheet, 1.25x"; }).some((e) => /URL and the date/.test(e)), "lending-guide citation without URL and date");
  assert.ok(mutate((r) => { delete dscr(r).source.guide_checks; }).some((e) => /citation_checks/.test(e)), "lending-guide citation without its check");
  assert.ok(mutate((r) => { r.lenses[3]!.checks.find((c) => c.id === "money.buyer_affordability")!.basis.interim_view = "likely_understated"; }).some((e) => /interim_view/.test(e)), "interim view on a non-interim check");
  assert.ok(mutate((r) => { dscr(r).rule.green = 1.0; }).some((e) => /better side/.test(e)), "green worse than red");
  assert.ok(mutate((r) => { dscr(r).rule.green = 1.6; dscr(r).rule.red = 1.5; }).some((e) => /plausible range/.test(e)), "boundary outside its range");
  assert.ok(mutate((r) => { dscr(r).inputs[0] = "run:/value_gap/counties/*/rent_usd"; }).some((e) => /not a field/.test(e)), "input that is no published field");
  assert.ok(mutate((r) => { dscr(r).inputs[0] = "model:/internal"; }).some((e) => /no documented input/.test(e)), "input from outside the documented documents");
  assert.ok(mutate((r) => { dscr(r).basis.interim_input = null; }).some((e) => /meanwhile/.test(e)), "turbo check with no interim input");
  assert.ok(mutate((r) => { dscr(r).inputs = dscr(r).inputs.filter((i) => !i.startsWith("turbo:")); }).some((e) => /needs_turbo/.test(e)), "needs_turbo without a turbo input");
  assert.ok(mutate((r) => { dscr(r).source = { type: "literature", citation: "Someone (2020), a paper", verification: "read" }; dscr(r).evidence_grade = "sourced"; }).some((e) => /volume and pages/.test(e)), "incomplete citation");
  assert.ok(mutate((r) => { margin(r).evidence_grade = "sourced"; }).some((e) => /judgment source/.test(e)), "judgment source graded as sourced");
  assert.ok(mutate((r) => { r.lenses.reverse(); }).some((e) => /in that order/.test(e)), "lens order");
  assert.ok(mutate((r) => { r.lenses[0]!.checks[1]!.id = r.lenses[0]!.checks[0]!.id; }).some((e) => /duplicate/.test(e)), "duplicate ids");
});

test("pointer resolution follows the schemas: arrays, bill keys, products and free-form tables", () => {
  const run = S["run"]!, loop = S["lawLoopholes"]!;
  assert.ok(resolves(run, ["hazards", "counties", "*", "[product]", "cost_multiplier", "p50"]));
  assert.ok(resolves(run, ["long_range_context", "counties", "*", "[scenario]", "p_surplus_by_year", "2031"]));
  assert.ok(resolves(loop, ["findings", "[bill]", "*", "status"]));
  assert.ok(!resolves(run, ["hazards", "counties", "*", "[product]", "cost_multiplier", "p75"]));
  assert.ok(!resolves(run, ["value_gap", "counties", "geoid"]), "an array is entered with *");
});

test("the lever-library input resolves against the lever schema", { skip: !existsSync(join(ROOT, "levers/schema/lever.schema.json")) && "model not present" }, () => {
  const lever = JSON.parse(readFileSync(join(ROOT, "levers/schema/lever.schema.json"), "utf8"));
  for (const { c } of checks) for (const i of c.inputs.filter((x) => x.startsWith("lever_library:/*/")))
    assert.ok(resolves(lever, i.slice("lever_library:/*/".length).split("/")), `${c.id}: ${i}`);
});

/** The value of `- id: <id>` in an assumptions file (block form: a "value:" line under the id). */
function assumptionValue(file: string, id: string): number {
  const text = readFileSync(join(ROOT, file), "utf8");
  const m = new RegExp(`^\\s*- id: ${id}\\s*\\n(?:(?!\\s*- id:).*\\n)*?\\s+value: ([-0-9.]+)`, "m").exec(text);
  assert.ok(m, `${id} not found in ${file}`);
  return Number(m![1]);
}

test("values taken from the model are tied to its assumptions (scaled), and parameter ties hold", { skip: !existsSync(join(ROOT, "assumptions")) && "model not present" }, () => {
  let n = 0;
  for (const p of reg.parameters) for (const t of p.ties ?? []) { n++; assert.equal(+(assumptionValue(t.file!, t.id!) * (t.scale ?? 1)).toFixed(6), p.value, `${p.id} vs ${t.id}`); }
  for (const { c } of checks) for (const t of c.ties ?? []) {
    n++;
    const v = t.parameter ? reg.parameters.find((p) => p.id === t.parameter)!.value : +(assumptionValue(t.file!, t.id!) * (t.scale ?? 1)).toFixed(6);
    assert.equal((c.rule as unknown as Record<string, unknown>)[t.boundary!], v, `${c.id} ${t.boundary} vs ${t.parameter ?? t.id}`);
  }
  assert.ok(n >= 5);
  const mutated = structuredClone(reg);
  mutated.lenses[3]!.checks.find((c) => c.id === "money.ltv")!.rule.green = 0.7;
  assert.ok(registerErrors(mutated, S).some((e) => /equal parameter max_ltv/.test(e)), "a drifted parameter tie is caught");
});

test("checks that say the state extracts carry their inputs are right about it (pa.json and nh.json)", { skip: !existsSync(join(ROOT, "docs/generated/runs/pa.json")) && "model not present" }, () => {
  const exts = ["pa", "nh"].map((n) => JSON.parse(readFileSync(join(ROOT, `docs/generated/runs/${n}.json`), "utf8")));
  for (const { c } of checks) {
    if (!c.published_in) continue;
    const runIn = c.inputs.filter((i) => i.startsWith("run:")).map((i) => i.slice(4).split("/").filter(Boolean));
    const inBoth = exts.every((d) => runIn.every((seg) => present(d, seg)));
    assert.equal(inBoth, c.published_in.includes("state_extract"), `${c.id}: published_in says ${c.published_in.join(", ")}`);
  }
});

const PY = join(ROOT, ".venv/bin/python");
test("the YAML reader reads thresholds.yaml exactly as PyYAML does", { skip: !existsSync(PY) && "repo Python environment not present" }, () => {
  const py = execFileSync(PY, ["-I", "-c", "import json,sys,yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1], encoding='utf-8')), ensure_ascii=False))", REGISTER_PATH], { encoding: "utf8" });
  assert.deepEqual(parseYaml(readFileSync(REGISTER_PATH, "utf8")), JSON.parse(py));
});
