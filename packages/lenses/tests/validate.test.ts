/**
 * Validation (LENSES-MOTOR-BUILD.md §7, V7): the consistency counts, threshold sensitivity moving each line to the ends
 * of its documented range without changing the register, and the generated report's wording.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { consistency, fragility, sensitivity, validationMarkdown, variantRegisters } from "../src/validate.ts";
import { strip } from "../src/bottleneck.ts";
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

test("the report states the approved fragility rule and passes the package's copy rules", () => {
  const md = validationMarkdown({ lenses_package_version: "x", register: "r", runs: { t: "id" }, recompute_identical: true,
    consistency: { results: 1, green_with_red_check: 0, money_green_dscr_below_1: [], builder_green_margin_below_0: [] },
    sanity: [{ case: "c", expected: "e", result: "r", outcome: "not assessed", per_lens: {}, run_id: null }], sensitivity: { results: 1, variants: [] }, usability: [], fragile: { colored: 2, fragile: 1, by_lens: { site: 1 } } });
  assert.match(md, /Fragility \(approved rule, D-244\).*1 of 2 colored lens results are fragile \(site 1\)/);
  assert.deepEqual(textFailures(md, "report"), []);
});

test("fragility (D-244): a colored lens is fragile exactly when moving a line within its range changes it; uncolored lenses never are", () => {
  const reg = loadRegister();
  const review = (r: typeof reg) => reviewLenses(RUN, LAW, r, ADU, CFG.products);
  const fr = fragility(reg, review);
  const base = review(reg);
  for (const r of base) for (const l of r.lenses) {
    const f = fr.get(r.id)![l.id];
    if (!["green", "yellow", "red"].includes(l.status)) { assert.equal(f, undefined, `${r.id} ${l.id}: uncolored lenses are never fragile`); continue; }
    // Recompute by brute force: any variant that changes this lens's status.
    const brute = variantRegisters(reg).filter((x) => x.reg).some((x) => review(x.reg!).find((y) => y.id === r.id)!.lenses.find((y) => y.id === l.id)!.status !== l.status);
    assert.equal(f!.length > 0, brute, `${r.id} ${l.id}`);
  }
  // The approved debt-coverage range (1.15–1.25) and equity share range (10–30%) are the ones varied.
  const dscr = reg.lenses.flatMap((l) => l.checks).find((c) => c.id === "money.dscr")!;
  assert.deepEqual([dscr.plausible_range.green, dscr.plausible_range.red], [[1.15, 1.25], [1.15, 1.25]]);
  assert.deepEqual(reg.parameters.find((p) => p.id === "equity_share")!.plausible_range, [0.1, 0.3]);
  assert.deepEqual(reg.lens_rules!.rules.map((r) => [r.id, r.review]), [["options_mapping", "approved"], ["most_severe_red", "approved"], ["fragile", "approved"]]);
});

test("a lens moved across a line inside its range is flagged fragile, and its strip says so", () => {
  const reg = structuredClone(loadRegister());
  // Put the lot-room green line at the fixture county's own value, inside a widened approved range.
  const rs = reviewLenses(RUN, LAW, reg, ADU, CFG.products);
  const v = rs[0]!.lenses.flatMap((l) => l.checks).find((c) => c.id === "site.lot_fit")!.value as number;
  const c = reg.lenses.flatMap((l) => l.checks).find((x) => x.id === "site.lot_fit")!;
  c.plausible_range.green = [c.rule.red as number, v + 0.01];
  const fr = fragility(reg, (r) => reviewLenses(RUN, LAW, r, ADU, CFG.products));
  assert.ok(fr.get("t.adu")!["site"]!.some((t) => t.startsWith(`${c.label} (green line)`)));
  const s = strip({ ...rs[0]!, lenses: rs[0]!.lenses.map((l) => (l.id === "site" ? { ...l, fragile: fr.get("t.adu")!["site"]! } : l)) });
  assert.match(s, /Site \w+ \(fragile\)/);
});

test("fragility: moving a line to interior points of its range finds no color change the range ends miss (monotone)", () => {
  const reg = loadRegister();
  const review = (r: typeof reg) => reviewLenses(RUN, LAW, r, ADU, CFG.products);
  const fr = fragility(reg, review);
  const base = new Map(review(reg).map((r) => [r.id, Object.fromEntries(r.lenses.map((l) => [l.id, l.status]))]));
  for (const l of reg.lenses) for (const c of l.checks) {
    if (c.rule.kind !== "numeric") continue;
    for (const b of ["green", "red"] as const) {
      const range = c.plausible_range[b];
      if (!range) continue;
      for (let k = 1; k < 6; k++) {
        const to: number = range[0] + (range[1] - range[0]) * k / 6;
        const other = c.rule[b === "green" ? "red" : "green"] as number;
        const g = b === "green" ? to : other, r = b === "red" ? to : other;
        if (c.rule.direction === "higher_is_better" ? g < r : g > r) continue;
        const reg2 = structuredClone(reg);
        reg2.lenses.flatMap((x) => x.checks).find((x) => x.id === c.id)!.rule[b] = to;
        for (const res of review(reg2)) for (const lens of res.lenses) {
          if (lens.status !== base.get(res.id)![lens.id] && ["green", "yellow", "red"].includes(base.get(res.id)![lens.id]!))
            assert.ok(fr.get(res.id)![lens.id]!.length > 0, `${res.id} ${lens.id} flips at ${c.id} ${b} ${to} but is not flagged fragile`);
        }
      }
    }
  }
});
