/**
 * Validation (LENSES-MOTOR-BUILD.md §7, V7): the consistency counts, threshold sensitivity moving each line to the ends
 * of its documented range without changing the register, and the generated report's wording.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { consistency, sensitivity, validationMarkdown } from "../src/validate.ts";
import { reviewLenses, type Block, type Product } from "../src/lenses.ts";
import { loadRegister } from "../src/thresholds.ts";
import { textFailures } from "../tools/rules.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const CFG = readJson(join(PKG, "results.json")) as { products: Record<string, Product> };
const RUN = readJson(join(PKG, "fixtures/run/synthetic_run_42.json"));
const LAW = { reach: null, loopholes: null, durability: null };
const ADU: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" };

test("consistency: no lens green with a red check; interim figures below 1 or 0 behind a green lens are counted", () => {
  const rs = reviewLenses(RUN, LAW, loadRegister(), ADU, CFG.products);
  const c = consistency(rs);
  assert.equal(c.green_with_red_check.length, 0);
  const forced = rs.map((r) => ({ ...r, lenses: r.lenses.map((l) => (l.id === "money" ? { ...l, status: "green" as const } : l)) }));
  const dscr = forced.filter((r) => { const e = r.lenses.flatMap((l) => l.checks).find((x) => x.id === "money.dscr"); return typeof e?.value === "number" && e.value < 1; }).length;
  assert.equal(consistency(forced).money_green_dscr_below_1.length, dscr);
});

test("sensitivity: every numeric line and parameter moved to both ends of its range; the register itself unchanged", () => {
  const reg = loadRegister();
  const before = JSON.stringify(reg);
  const s = sensitivity(reg, (r) => reviewLenses(RUN, LAW, r, ADU, CFG.products));
  assert.equal(JSON.stringify(reg), before);
  const numeric = reg.lenses.flatMap((l) => l.checks).filter((c) => c.rule.kind === "numeric");
  for (const c of numeric) for (const b of ["green", "red"] as const) for (const to of c.plausible_range[b] ?? [])
    if (to !== c.rule[b]) assert.ok(s.variants.some((v) => v.id === c.id && v.boundary === b && v.to === to), `${c.id} ${b} ${to}`);
  for (const p of reg.parameters) for (const to of p.plausible_range) if (to !== p.value) assert.ok(s.variants.some((v) => v.id === p.id && v.to === to), p.id);
  // Moving the value-gap red line below the fixture's gap (0.125) cannot change it; moving it above does.
  const vg = s.variants.find((v) => v.id === "builder.value_gap" && v.boundary === "red" && v.to === 0.1)!;
  assert.equal(vg.changed_lens, 0);
});

test("the report sets no fragility cut-off and passes the package's copy rules", () => {
  const md = validationMarkdown({ lenses_package_version: "x", register: "r", runs: { t: "id" }, recompute_identical: true,
    consistency: { results: 1, green_with_red_check: 0, money_green_dscr_below_1: [], builder_green_margin_below_0: [] },
    sanity: [{ case: "c", expected: "e", result: "r", outcome: "not assessed", per_lens: {}, run_id: null }], sensitivity: { results: 1, variants: [] }, usability: [] });
  assert.match(md, /No cut-off for calling a threshold fragile is set/);
  assert.deepEqual(textFailures(md, "report"), []);
});
