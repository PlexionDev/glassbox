// D-427: the test record page's data is the builder's output from the committed records (rebuild with
// node app/scripts/build-scorecard.ts); its result words are the three the page shows with equal weight; nothing on
// the page carries an internal code, a dash or a banned word.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parse } from "yaml";
import { buildScorecard } from "../../app/scripts/build-scorecard.ts";
import { dateText, figureText, parseScorecard, resultOf, tally } from "../../app/lib/scorecard.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const committed = parseScorecard(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/scorecard.json"), "utf8")));
// the Rules Gate's R19 banned-copy patterns (tools/rules/config.yaml), the one list tools/rules_check.py and
// tools/brief_check.py scorecard_problems also read
const RULES = parse(readFileSync(join(ROOT, "tools/rules/config.yaml"), "utf8")) as { banned_copy_patterns: string[]; banned_copy_case_sensitive?: string[] };
const BANNED = [...RULES.banned_copy_patterns.map((p) => new RegExp(p, "i")), ...(RULES.banned_copy_case_sensitive ?? []).map((p) => new RegExp(p))];

test("the committed test record is the builder's output from the committed records", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(buildScorecard())), committed);
});

test("results are Pass, Fail or Not enough evidence; scored and waiting tests are told apart", () => {
  assert.equal(resultOf("PASS"), "Pass");
  assert.equal(resultOf("FAIL (D-083)"), "Fail");
  assert.equal(resultOf("INSUFFICIENT EVIDENCE"), "Not enough evidence");
  assert.throws(() => resultOf("inconsistent"));
  assert.equal(dateText("7412bb7e 2026-10-23T21:08:27-04:00"), "October 23, 2026");
  const n = tally(committed);
  assert.equal(n.scored, n.Pass + n.Fail + n["Not enough evidence"]);
  assert.ok(n.Fail >= 1 && n.Pass >= 1 && n.waiting >= 1);
  for (const t of committed.tests) assert.equal(t.status === "scored", t.result !== null, t.key);
});

test("no shown text carries an internal code, an en or em dash, or a banned word", () => {
  assert.doesNotMatch(committed.fresh_cases.text, /[\u2013\u2014]|\b[DE]-\d/);
  for (const k of committed.fresh_cases.keys) assert.equal(committed.tests.find((t) => t.key === k)?.result?.text, committed.fresh_cases.result, k);
  for (const t of committed.tests) {
    const shown = [t.name, t.asked, t.takeaway, t.caveat ?? "", t.fixed_note ?? "", t.read_note ?? "", t.result?.text ?? "", t.fixed?.text ?? "", t.read?.text ?? "",
      ...t.figures.flatMap((g) => [g.label, figureText(g)]), ...(t.explain ? [t.explain.label, figureText(t.explain)] : [])];
    for (const s of shown) {
      assert.doesNotMatch(s, /\b[DE]-\d/, `${t.key}: ${s}`);
      assert.doesNotMatch(s, /[–—]/, `${t.key}: ${s}`);
      for (const rx of BANNED) assert.doesNotMatch(s, rx, `${t.key}: ${s}`);
    }
  }
});
