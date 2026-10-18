import { strict as assert } from "node:assert";
import { dirname, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { impactSection } from "../src/contract.ts";
import { run, sourceFailures, textFailures } from "../tools/rules.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const j = (...p: string[]) => p.join("");

test("law rules pass on the package and its acquisition code", () => {
  assert.deepEqual(run(ROOT), []);
});

test("law rules catch banned words, other emails and non-neutral data", () => {
  assert.equal(textFailures(j("the forecasting eng", "ine"), "x", false).length, 1);
  assert.equal(textFailures(j("un", "guaran", "teed and non", "sma", "rt"), "x", false).length, 2, "matched inside words");
  assert.equal(textFailures(j("someone", String.fromCharCode(64), "example.org"), "x", false).length, 1);
  assert.equal(textFailures(j("paul", String.fromCharCode(64), "plexion.com"), "x", false).length, 0);
  assert.equal(textFailures(j("swing ", "districts to persua", "de"), "x", true).length, 2);
  assert.equal(textFailures(j("swing ", "districts"), "x", false).length, 0, "neutrality applies to data only");
});

test("generated impact text uses no banned word", () => {
  assert.deepEqual(textFailures(impactSection(null).join("\n"), "impact", true), []);
});

test("terms must be recorded before a source is used", () => {
  assert.ok(sourceFailures({ sources: [{ id: "x", access: "automated" }] }, "s").some((f) => /terms_url/.test(f)));
  const limited = { id: "y", publisher: "p", terms_url: "u", terms_checked: "d", terms_summary: "t", robots_url: "r", robots_checked: "d", robots_result: "disallow", access: "limited", downloads: ["z"] };
  assert.ok(sourceFailures({ sources: [limited] }, "s").some((f) => /limited_reason/.test(f)));
  assert.ok(sourceFailures({ sources: [limited] }, "s").some((f) => /lists downloads/.test(f)));
});
