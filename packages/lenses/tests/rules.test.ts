// The lenses package's rules check (tools/rules.ts): passes on the repo, and catches what it exists for.

import { strict as assert } from "node:assert";
import { dirname, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { run, textFailures } from "../tools/rules.ts";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const j = (...p: string[]) => p.join("");

test("the package and docs/LENSES-*.md pass", () => {
  assert.deepEqual(run(ROOT), []);
});

test("banned words, other email addresses and non-neutral wording are caught", () => {
  assert.ok(textFailures(j("an eng", "ine for lenses"), "x").some((e) => /banned word/.test(e)));
  assert.ok(textFailures(j("it pre", "dicts votes"), "x").some((e) => /banned word/.test(e)));
  assert.ok(textFailures(j("write to someone", String.fromCharCode(64), "example.com"), "x").some((e) => /email/.test(e)));
  assert.deepEqual(textFailures(j("paul", String.fromCharCode(64), "plexion.com"), "x"), []);
  assert.ok(textFailures(j("a swing ", "district list"), "x").some((e) => /not neutral/.test(e)));
});
