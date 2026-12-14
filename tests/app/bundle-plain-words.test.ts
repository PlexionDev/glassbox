// Every file the app serves from app/public/bundles reads in plain words: no JavaScript object was ever turned into
// text as "[object Object]" (HB 2155's parking step once read "[object Object] required, [object Object] built
// anyway" because the run writes those counts as a range). No network.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { dollarsPerHome, perHome } from "../../app/scripts/build-bundles.ts";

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

/** Every working step ({label, value} inside any "steps" list) of every state's answers.json. */
const workingSteps = (): { where: string; label: string; value: unknown }[] => {
  const out: { where: string; label: string; value: unknown }[] = [];
  for (const st of readdirSync(BUNDLES, { withFileTypes: true }).filter((d) => d.isDirectory())) {
    let a: unknown;
    try { a = JSON.parse(readFileSync(join(BUNDLES, st.name, "answers.json"), "utf8")); } catch { continue; }
    const walk = (o: unknown, path: string): void => {
      if (Array.isArray(o)) { o.forEach((x, i) => walk(x, `${path}[${i}]`)); return; }
      if (!o || typeof o !== "object") return;
      for (const [k, v] of Object.entries(o)) {
        if (k === "steps" && Array.isArray(v)) for (const [i, x] of v.entries()) if (x && typeof x === "object" && "value" in x) out.push({ where: `${st.name}${path}.steps[${i}]`, label: String((x as { label?: unknown }).label), value: (x as { value: unknown }).value });
        walk(v, `${path}.${k}`);
      }
    };
    walk(a, "");
  }
  return out;
};

test("every working-step value in every bundle is plain words: a string with no braces, quotes or p10/p50/p90 keys", () => {
  const steps = workingSteps();
  assert.ok(steps.length > 50, "the working steps were found");
  const bad = steps.filter((s) => typeof s.value !== "string" || /[{}"]|\bp(?:10|50|90)\b/.test(s.value)).map((s) => `${s.where} ${s.label}: ${String(s.value).slice(0, 80)}`);
  assert.deepEqual(bad, []);
});

test("the fee step's saving per home reads in dollars, whatever shape the run writes it in", () => {
  assert.equal(dollarsPerHome(25000), "$25,000");
  assert.equal(dollarsPerHome({ p10: 10000, p50: 25000, p90: 40000 }), "$25,000 (range $10,000 to $40,000)");
  assert.equal(dollarsPerHome({ urban: 30000, suburban: { p50: 20000 }, rural: null }), "urban: $30,000; suburban: $20,000");
  assert.equal(dollarsPerHome(undefined), "not recorded");
  for (const v of [{}, "x", [1]]) assert.doesNotMatch(dollarsPerHome(v), /[{}"]|object/);
  const fee = workingSteps().filter((s) => s.label === "Saving per home");
  const states = readdirSync(BUNDLES, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name).filter((n) => { try { readFileSync(join(BUNDLES, n, "answers.json")); return true; } catch { return false; } });
  assert.ok(states.length >= 5, "the state bundles were found");
  assert.deepEqual(fee.map((s) => s.where.split(".")[0]).sort(), [...states].sort(), "one fee step in each state bundle");
  for (const s of fee) assert.equal(s.value, "$25,000", s.where);
});
