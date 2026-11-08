/**
 * The starter-bill variants document the dashboard reads (src/starter_variants.ts; dashboard Phase I): every variant
 * builds with no failed check and carries the floor clause and the counsel caveat; the dashboard's copy, where it is
 * beside the package, equals a rebuild.
 */
import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots, starterFor } from "../src/cli.ts";
import { FLOOR_CAVEAT } from "../src/floor.ts";
import { starterVariants, VARIANTS } from "../src/starter_variants.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const doc = starterVariants((k, s, sn) => starterFor("PA", k, s, sn), loadSnapshots(true, "PA")) as {
  counsel_caveat: { legal_text: string }; floor_caveat: { legal_text: string };
  variants: Record<string, { kind: string; settings: Record<string, unknown>; header: { legal_text: string }; parts: { paras: { floor: boolean }[] }[]; checks: { status: string }[]; model_command: string }>;
};

test("every variant builds, passes its checks, and carries the floor clause and the counsel caveat", () => {
  assert.equal(Object.keys(doc.variants).length, VARIANTS.length);
  assert.equal(doc.floor_caveat.legal_text, FLOOR_CAVEAT);
  assert.match(doc.counsel_caveat.legal_text, /legislative counsel/);
  for (const [id, v] of Object.entries(doc.variants)) {
    assert.ok(v.checks.every((c) => c.status !== "fail"), id);
    assert.equal(v.parts.flatMap((p) => p.paras).filter((p) => p.floor).length, 1, `${id}: one floor clause`);
    assert.match(v.header.legal_text, /legislative counsel/, id);
    assert.match(v.model_command, /^node cli\/run\.ts --state 42/, id);
  }
  assert.equal(doc.variants["mm_u2_no_parking_minimums"]!.settings.max_units, 2);
  assert.equal(doc.variants["mm_u3_parking_minimums_kept"]!.settings.include_no_parking_minimums, false);
});

test("the dashboard's copy equals a rebuild", { skip: !existsSync(join(PKG, "../../app/public/bundles/pa/bills.json")) && "dashboard not beside the package" }, () => {
  const have = readFileSync(join(PKG, "../../app/public/bundles/pa/bills.json"), "utf8");
  assert.equal(have, JSON.stringify(doc, null, 1) + "\n", "rerun: node packages/law/src/cli.ts starter-variants --out app/public/bundles/pa/bills.json");
});
