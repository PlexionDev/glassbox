// D-537 (four of five judges: figures such as 8,232 are false precision): home counts shown to people are rounded by one
// rule (app/lib/stats.ts roundHomes), the same rule as the briefs (pipeline/briefs.py fmt_homes) and the number check
// (tools/brief_check.py rule "homes"). Checked here: the rule at and around every step boundary; that the TypeScript and
// Python sides agree on a spread of values; that the rule's text names the same steps; that counts that are not modelled
// homes (dollars, numbers of places, simulated futures) stay unrounded; and that R14 refuses a figure shown finer or
// coarser than the rule.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { formatCount, formatWhole, homesStep, roundHomes, ROUNDING_RULE } from "../../app/lib/stats.ts";
import { exactWords } from "../../app/lib/fiscal.ts";
import { NATIONAL_CLASSES } from "../../app/lib/national.ts";
import { show } from "../../app/lib/outputs/doc.ts";

const ROOT = join(import.meta.dirname, "..", "..");

test("the display rule: whole under 100, nearest 10 under 1,000, nearest 100 under 100,000, then three significant figures", () => {
  const cases: [number, string][] = [
    [0, "0"], [-0.4, "0"], [7, "7"], [49.5, "50"], [99, "99"], [99.6, "100"], [104, "100"], [123, "120"], [995, "1,000"],
    [1049, "1,000"], [8232, "8,200"], [4563, "4,600"], [14143, "14,100"], [99949, "99,900"], [99960, "100,000"],
    [138620, "139,000"], [169533, "170,000"], [1234567, "1,230,000"], [-2345, "-2,300"], [-8232, "-8,200"],
  ];
  for (const [v, want] of cases) assert.equal(formatCount(v), want, String(v));
  assert.equal(homesStep(8232), 100);
  assert.equal(homesStep(512), 10);
  assert.equal(homesStep(250000), 1000);
  assert.equal(roundHomes(4550), 4600, "half rounds away from zero");
  assert.equal(roundHomes(-4550), -4600, "and the same below zero");
});

test("the rule in words names the same steps and the 8,232 example", () => {
  for (const w of ["nearest 10", "nearest 100", "three significant figures", "8,232 is shown as 8,200", "full precision"]) assert.ok(ROUNDING_RULE.includes(w), w);
  assert.equal(formatCount(8232), "8,200");
  assert.equal(formatCount(138620), "139,000");
  const methods = readFileSync(join(ROOT, "docs", "MODEL_AND_ASSUMPTIONS.md"), "utf8");
  assert.ok(methods.includes("**How figures are rounded (D-537).**"), "the methods page states the rule");
  assert.ok(methods.includes("8,232 is shown as 8,200; 138,620 as 139,000"));
});

test("TypeScript, the briefs and the number check round the same way", () => {
  const vals = [0, 3, 99.5, 100.4, 455, 999.4, 999.5, 1000, 8232, 12345, 99949, 99950, 100049, 138620, 999499, 999500, 1234567, -45, -8232, -138620];
  const py = `
import json, sys
sys.path.insert(0, ".")
from tools.brief_check import round_homes, check_rule
from pipeline.briefs import fmt_homes
vals = json.loads(sys.argv[1])
print(json.dumps({"round": [round_homes(v) for v in vals], "fmt": [fmt_homes(v).replace("\\u2212", "-") for v in vals],
                  "check": [check_rule("homes", fmt_homes(v).replace("\\u2212", "-"), v) for v in vals]}))`;
  const out = JSON.parse(execFileSync("uv", ["run", "--frozen", "python", "-c", py, JSON.stringify(vals)], { cwd: ROOT, encoding: "utf8" })) as { round: number[]; fmt: string[]; check: (string | null)[] };
  vals.forEach((v, i) => {
    assert.equal(out.round[i], roundHomes(v), `round ${v}`);
    assert.equal(out.fmt[i], formatCount(v), `text ${v}`);
    assert.equal(out.check[i], null, `R14 accepts ${v}`);
  });
});

test("R14 refuses a home count shown finer or coarser than the rule", () => {
  const py = `
import json, sys
sys.path.insert(0, ".")
from tools.brief_check import check_rule
print(json.dumps([check_rule("homes", t, v) for t, v in [("8,232", 8232), ("8,000", 8232), ("8,200", 8232), ("139,000", 138620), ("138,600", 138620), ("140,000", 138620), ("8,200.0", 8232)]]))`;
  const r = JSON.parse(execFileSync("uv", ["run", "--frozen", "python", "-c", py], { cwd: ROOT, encoding: "utf8" })) as (string | null)[];
  assert.deepEqual(r.map((x) => x === null), [false, false, true, true, false, false, false]);
});

test("counts that are not modelled homes stay unrounded", () => {
  assert.equal(formatWhole(8232), "8,232");
  assert.equal(exactWords({ q: [1234, 5678, 91011] } as Parameters<typeof exactWords>[0]), "P10 1,234, P50 5,678, P90 91,011 dollars");
  assert.deepEqual(NATIONAL_CLASSES.map((c) => c.label), ["Under 25,000", "25,000 to 49,999", "50,000 to 99,999", "100,000 to 249,999", "250,000 or more"]);
  // generated documents: "int" and "exact" stay exact (counts of counties, years); "homes" rounds
  assert.equal(show("int", 8232), "8,232");
  assert.equal(show("exact", 9876), formatWhole(9876));
  assert.equal(show("homes", 8232), "8,200");
});
