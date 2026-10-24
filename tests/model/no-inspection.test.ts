// D-157 no-inspection rule: golden summaries, status files and printed lines never carry a masked state's numbers;
// cli/run.ts suppresses its terminal summary for masked states unless a logged override is set.
import "../fixtures/no-inspection-fixture.ts"; // D-284: masking machinery tested on the fixture rule
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { changedFields, needsMasking, parseRun, resultLines, rewrittenGolden, storedSummary, summary, summaryFormat, type Run } from "../../cli/golden-lib.ts";
import { isMasked, maskedStates, maskSummary, noticeFor, OVERRIDE_ENV, suppressTerminal } from "../../cli/no-inspection.ts";

// Sentinels: distinctive numbers that survive the summary's 6-significant-digit rounding.
const S = { p50: 917_253, p10: 813_571, p90: 991_357, adu: 724_681, net: 659_413, mh: 583_917, cc: 471_239 };
const SENTINELS = Object.values(S).map(String);

function seededRun(): Run {
  const r = (p50: number) => ({ p10: p50 - 1, p50, p90: p50 + 1 });
  return {
    baseline: { five_year_total: { p10: S.p10, p50: S.p50, p90: S.p90 } },
    scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: r(S.adu) } }],
    value_gap: {
      net_homes_five_year: {
        total: r(S.net),
        manufactured_homes_placed_not_in_permit_counts: { five_year: r(S.mh) },
        total_with_manufactured_homes_placed: r(S.mh + 2),
      },
      constraint_counts: { value_gap: S.cc },
    },
    napkin_check: { ok: true },
  };
}

const leaks = (text: string): string[] => SENTINELS.filter((s) => text.includes(s));

test("the live rule is lifted (D-284) for Washington, North Carolina, Michigan and Montana", () => {
  const rule = JSON.parse(readFileSync("validation/no_inspection.json", "utf8"));
  assert.equal(rule.decision, "D-157");
  assert.match(rule.until, /fresh cases are scored/);
  assert.deepEqual(rule.states, []);
  assert.equal(rule.lifted.decision, "D-284");
  assert.deepEqual(rule.lifted.states_lifted.map((s: { fips: string }) => s.fips).sort(), ["26", "30", "37", "53"]);
  assert.deepEqual(maskedStates("validation/no_inspection.json"), []);
});

test("the fixture list holds the four test states, and matches by state or county prefix", () => {
  assert.deepEqual(maskedStates().map((s) => s.fips).sort(), ["26", "30", "37", "53"]);
  for (const f of ["53", "37", "26", "30", "53063", "37183"]) assert.ok(isMasked(f), f);
  for (const f of ["42", "33", "06", "44", "48"]) assert.ok(!isMasked(f), f);
});

test("golden: a masked state's stored summary, changed fields, status file and stdout carry no sentinel", () => {
  const sum = summary(seededRun());
  assert.ok(leaks(JSON.stringify(sum)).length > 0, "control: the raw summary holds the sentinels");
  const stored = { state_fips: "53", sha256: "x", experiment: "E-117", ...summaryFormat("53"), summary: storedSummary("53", sum) };
  assert.deepEqual(leaks(JSON.stringify(stored)), []);
  assert.ok(Object.values(stored.summary).every((v) => typeof v === "string" && v.startsWith("masked:")));
  // An old stored summary that still holds raw values (pre-rule) against a moved run: only "changed", no value.
  const moved = summary({ ...seededRun(), baseline: { five_year_total: { p10: S.p10 + 7, p50: S.p50 + 7, p90: S.p90 + 7 } } });
  for (const old of [sum, storedSummary("53", sum)]) {
    const changed = changedFields("53", old, moved);
    assert.deepEqual(Object.keys(changed).sort(), ["baseline_p10", "baseline_p50", "baseline_p90"]);
    const results = { "53": { status: "CHANGED", report: "match", changed, seconds: 1 } };
    assert.deepEqual(leaks(JSON.stringify({ mode: "live", passed: 0, total: 1, states: results })), [], "status file");
    assert.deepEqual(leaks(resultLines(results).join("\n")), [], "stdout");
  }
  // Same run, old raw summary: hashes compare equal (format-only migration finds no change).
  assert.deepEqual(changedFields("53", sum, sum), {});
  assert.deepEqual(changedFields("53", storedSummary("53", sum), sum), {});
});

test("golden: format migration (resummarize / same-hash path) hashes raw summaries, is idempotent, leaves other states alone", () => {
  const sum = summary(seededRun());
  const raw = { state_fips: "53", mode: "live", sha256: "abc", experiment: "E-117", summary: sum };
  assert.equal(needsMasking("53", raw), true);
  const once = rewrittenGolden("53", raw, sum);
  assert.deepEqual(leaks(JSON.stringify(once)), []);
  assert.equal((once as { sha256: string }).sha256, "abc");
  assert.equal(needsMasking("53", once as typeof raw), false);
  assert.deepEqual(rewrittenGolden("53", once as typeof raw, sum), once, "idempotent");
  const pa = { ...raw, state_fips: "42" };
  assert.equal(needsMasking("42", pa), false);
  assert.deepEqual(rewrittenGolden("42", pa, sum), pa);
});

test("golden: a corrupt masked run file does not quote its text in the error", () => {
  const text = `{"baseline": ${S.p50}, oops`;
  assert.throws(() => parseRun("53", text, "run output"), (e: Error) => /D-157/.test(e.message) && leaks(e.message).length === 0);
  assert.throws(() => parseRun("42", text, "run output"), SyntaxError);
});

test("golden: other states keep values (the masking is targeted)", () => {
  const sum = summary(seededRun());
  assert.deepEqual(storedSummary("42", sum), sum);
  assert.deepEqual(summaryFormat("42"), {});
  const moved = { ...sum, baseline_p50: S.p50 + 7 };
  const lines = resultLines({ "42": { status: "CHANGED", changed: changedFields("42", sum, moved), seconds: 1 } }).join("\n");
  assert.ok(lines.includes(String(S.p50)));
});

test("masked hashes depend on the state and field (no shared lookup table across states)", () => {
  const a = maskSummary("53", { baseline_p50: 1000 }), b = maskSummary("37", { baseline_p50: 1000 });
  assert.notEqual(a.baseline_p50, b.baseline_p50);
});

test("cli/run.ts: masked states suppress the terminal summary; the override is logged", () => {
  const log = join(mkdtempSync(join(tmpdir(), "noinspect-")), "overrides.jsonl");
  assert.equal(suppressTerminal("53", {}, log), true);
  assert.equal(suppressTerminal("30", { [OVERRIDE_ENV]: "  " }, log), true, "a blank reason is no override");
  assert.equal(suppressTerminal("42", {}, log), false);
  assert.equal(suppressTerminal("53", { [OVERRIDE_ENV]: "authorised scoring of the Spokane fresh case" }, log), false);
  const rec = JSON.parse(readFileSync(log, "utf8").trim());
  assert.match(rec.what, /--state 53/);
  assert.equal(rec.reason, "authorised scoring of the Spokane fresh case");
  assert.match(noticeFor("53"), /Washington.*not shown until the fresh cases are scored/);
});

test("cli/run.ts: the suppression runs after the JSON is written and before the first number is printed", () => {
  const src = readFileSync("cli/run.ts", "utf8");
  const write = src.indexOf("writeFileSync(path, JSON.stringify(out");
  const guard = src.indexOf("if (suppressTerminal(stateFips))");
  const firstNumbers = src.indexOf("Under current law, ${UNDER}, about"); // E-134: every result labelled with its economy
  const firstLog = src.indexOf("console.log(`\\nGlassbox run ${id} — state FIPS ${stateFips}, ${y0}");
  assert.ok(write > 0 && guard > write, "guard after the JSON write");
  assert.ok(firstLog > guard && firstNumbers > guard, "guard before the numeric summary");
  // The only other print in main is the Sobol panel's (path and seconds only).
  const before = src.slice(src.indexOf("async function main"), guard);
  assert.equal([...before.matchAll(/console\.log\(/g)].length, 1, "only the Sobol line prints before the guard");
  assert.equal([...before.matchAll(/console\.(error|warn|info)\(|process\.(stdout|stderr)\.write\(/g)].length, 0, "no other print before the guard");
  assert.match(src.slice(guard, guard + 400), /return;/);
});
