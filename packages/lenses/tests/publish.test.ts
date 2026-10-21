/**
 * The published lens results (V6): docs/generated/runs/<abbr>_lenses.json, read by the briefs and the app as data.
 * Outcome words carry no digits (numbers travel as values), every state-level result has its strip and bottleneck,
 * every effect and impact number equals its run's value, and the document reviews the runs the briefs publish.
 */

import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { publishDoc } from "../src/cli.ts";
import { reviewBottleneck, type ChangesMap } from "../src/bottleneck.ts";
import { reviewLenses, type Block, type Product } from "../src/lenses.ts";
import { publicImpact } from "../src/impact.ts";
import { loadRegister } from "../src/thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const CFG = readJson(join(PKG, "results.json")) as { products: Record<string, Product> };
const RUN = readJson(join(PKG, "fixtures/run/synthetic_run_42.json"));
const LAW = { reach: readJson(join(PKG, "fixtures/law/reach.json")), loopholes: readJson(join(PKG, "fixtures/law/loopholes.json")), durability: null };

test("publishDoc: state-level results only, digit-free outcomes, strip, bottleneck, options and impact", () => {
  const reg = loadRegister();
  const b: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" };
  const rs = reviewLenses(RUN, LAW, reg, b, CFG.products).map((r) => ({ ...r, bottleneck: reviewBottleneck(r, [], readJson(join(PKG, "changes.json")) as ChangesMap, new Map()),
    ...(r.geography.level === "state" ? { impact: publicImpact(RUN, b, r) } : {}) }));
  const doc = publishDoc("42", reg, { t: RUN.run_id }, rs);
  assert.equal(doc.results.length, 1);
  const r = doc.results[0]!;
  assert.deepEqual(r.strip.map((x) => x.lens), ["rules", "site", "market", "money", "builder"]);
  for (const x of [...r.strip.map((s) => s.outcome), ...r.checks.map((c) => String(c.outcome))]) assert.ok(!/\d/.test(x), x);
  assert.ok(r.checks.every((c) => typeof c.source === "string" && c.source_kind.length > 0));
  assert.ok(r.impact && r.impact.homes_added);
  assert.deepEqual(doc.runs, [{ key: "t", run_id: RUN.run_id }]);
});

for (const [abbr, fips] of [["pa", "42"], ["nh", "33"]] as const) {
  const f = join(ROOT, "docs/generated/runs", `${abbr}_lenses.json`);
  test(`${abbr}_lenses.json reviews the runs the briefs publish, and carries every state-level result`, { skip: !existsSync(f) && "not published" }, () => {
    const doc = readJson(f);
    assert.equal(doc.state_fips, fips);
    for (const { key, run_id } of doc.runs) {
      const ext = join(ROOT, "docs/generated/runs", `${key}.json`);
      if (existsSync(ext)) assert.equal(readJson(ext).run_id, run_id, `${key}: rerun make lenses-publish`);
    }
    for (const r of doc.results) {
      assert.equal(r.strip.length, 5, r.id);
      assert.ok(r.bottleneck.lens === null || r.strip.find((s: { lens: string }) => s.lens === r.bottleneck.lens).outcome === "red", r.id);
      assert.ok(r.impact, r.id);
    }
  });
}
