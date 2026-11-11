// D-396 minor 2: --opt-out-share and --floor-credit (and the weight and seed) are refused without an opt-out at any value,
// the official value included; --floor-credit is refused without --opt-out floor. The refusal comes before any data is read.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { join } from "node:path";
import { test } from "node:test";

const ROOT = join(import.meta.dirname, "..", "..");
const run = (...args: string[]) => spawnSync(process.execPath, ["cli/run.ts", "--state", "42", ...args], { cwd: ROOT, encoding: "utf8" });

test("opt-out companions without an opt-out are refused at any value", () => {
  for (const args of [["--opt-out-share", "0.25"], ["--opt-out-share", "0.5"], ["--floor-credit", "0.2"], ["--floor-credit", "0.1"], ["--opt-out", "none", "--opt-out-share", "0.25"], ["--opt-out-seed", "1"], ["--opt-out-weight", "2"]]) {
    const r = run(...args);
    assert.notEqual(r.status, 0, args.join(" "));
    assert.match(r.stderr, /only with --opt-out no-floor or floor/, args.join(" "));
  }
  for (const v of ["0.2", "0.3"]) {
    const r = run("--opt-out", "no-floor", "--floor-credit", v);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /--floor-credit: only with --opt-out floor/);
  }
});
