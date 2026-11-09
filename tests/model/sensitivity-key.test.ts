// D-254: the build-time sensitivity cache (cli/run.ts sensKeyFor) must be keyed to every run flag that can change a
// scenario. These source checks fail if the key stops hashing the remaining flags, or if a scenario flag is added to
// the exempt list; R14 (tools/brief_check.py panel_problems) checks the published runs themselves. Before D-254 the key left out --exclude-places and other scenario flags, so an SB 1346 bill run wrote its
// panel under the production key and the production briefs published it (E-177, parking tornado 710 instead of 1,152).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const src = readFileSync("cli/run.ts", "utf8");
const options = [...src.slice(src.indexOf("parseArgs({ options: {"), src.indexOf("\n} });", src.indexOf("parseArgs({ options: {"))).matchAll(/^\s+"?([a-z0-9-]+)"?: \{ type/gm)].map((m) => m[1]!);
const accounted = new Set([...src.match(/const SENS_KEY_ACCOUNTED = new Set\(\[([^\]]*)\]/)![1]!.matchAll(/"([a-z0-9-]+)"/g)].map((m) => m[1]!));
const key = src.slice(src.indexOf("const sensKeyFor"), src.indexOf("const sensPath"));

test("every run.ts flag is either hashed into the sensitivity key or listed as accounted for", () => {
  assert.ok(options.length > 30 && options.includes("exclude-places") && options.includes("approval-clock"), "option list parsed");
  assert.match(key, /Object\.entries\(values\)\.filter\(\(\[k\]\) => !SENS_KEY_ACCOUNTED\.has\(k\)\)/, "the key hashes the remaining flags");
  for (const f of accounted) assert.ok(options.includes(f), `${f} is a real option`);
});

test("only flags the key covers in their own form, or that cannot change the panel, are exempt", () => {
  const covered: Record<string, RegExp> = { state: /stateFips/, draws: /mainDraws/, "sensitivity-draws": /SENSITIVITY_DRAWS/, set: /pins\.map/,
    "demand-shock": /demandShock/, "credit-shock": /creditShock/, economy: /ECONOMY/ };
  const harmless = new Set(["out-dir", "data-dir", "sensitivity", "live", "ledger-dump"]); // ledger-dump (D-367) only writes files beside the run
  for (const f of accounted) {
    if (harmless.has(f)) continue;
    assert.ok(covered[f], `${f} is exempt but not covered in its own form: hash it with the other flags`);
    assert.match(key, covered[f]!, `${f} is exempt, so the key must cover it in its own form`);
  }
  for (const f of ["exclude-places", "approval-clock", "adu-headline", "middle-parking", "lot-size", "baseline-anchor", "place", "refit"]) assert.ok(!accounted.has(f), `${f} changes scenarios: it must enter the key`);
});
