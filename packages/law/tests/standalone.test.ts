/**
 * Standalone test (LAW-MOTOR-BUILD.md §1.2): a copy of packages/law alone, with no model beside it, still checks a
 * lever-settings document, reports its status and writes "impact not computed".
 */

import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");

test("the package runs with no model present", () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-law-"));
  try {
    const copy = join(dir, "law");
    cpSync(PKG, copy, { recursive: true });
    const run = (...args: string[]) => execFileSync(process.execPath, [join(copy, "src/cli.ts"), ...args], { cwd: dir, encoding: "utf8" });
    assert.match(run("impact"), /impact not computed/);
    assert.match(run("status", "--root", dir), /model: not present/);
    assert.equal(run("levers", join(copy, "fixtures/lever-settings/pa_sb1346.json")).trim(),
      "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
