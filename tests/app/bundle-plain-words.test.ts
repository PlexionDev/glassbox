// Every file the app serves from app/public/bundles reads in plain words: no JavaScript object was ever turned into
// text as "[object Object]" (HB 2155's parking step once read "[object Object] required, [object Object] built
// anyway" because the run writes those counts as a range). No network.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { perHome } from "../../app/scripts/build-bundles.ts";

const BUNDLES = join(import.meta.dirname, "..", "..", "app", "public", "bundles");

test("no file under app/public/bundles contains \"[object Object]\"", () => {
  const files = readdirSync(BUNDLES, { recursive: true, withFileTypes: true }).filter((d) => d.isFile());
  assert.ok(files.length > 10, "the bundles were found");
  const bad = files.map((d) => join(d.parentPath, d.name)).filter((p) => readFileSync(p).includes("[object Object]"));
  assert.deepEqual(bad, []);
});

test("the parking step reads the run's per-home counts in plain words, whether a number or a range", () => {
  assert.equal(perHome({ p10: 1.1, p50: 1.5, p90: 1.9 }), "1.5 (range 1.1 to 1.9)");
  assert.equal(perHome(1.04), "1.04");
  assert.equal(perHome({ p50: 0 }), "0");
  assert.equal(perHome(undefined), "not recorded");
  for (const v of [{}, null, "x", { p50: "1" }]) assert.doesNotMatch(perHome(v), /object/);
  const pa = JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8")) as { choices: { id: string; math?: { steps: { label: string; value: string }[] } }[] };
  const step = pa.choices.find((c) => c.id === "hb2155")?.math?.steps.find((s) => s.label.startsWith("Parking spaces required"));
  assert.equal(step?.value, "1.5 (range 1.1 to 1.9) required; 1.04 (range 0.76 to 1.34) built anyway");
});
