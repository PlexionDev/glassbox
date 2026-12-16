// D-538: the two new pages' data and words. What better data would buy (bundles/data_value.json) leads with Kansas and
// rounds what it shows; the forecast log (bundles/forecast_log.json) scores nothing today, never lists Montana, and words
// a miss exactly like a hit. Nothing either page shows carries a code, a dash or a banned word.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parse } from "yaml";
import { afterLawWords, parseDataValue, percentWords, rangeShort, restWords } from "../../app/lib/dataValue.ts";
import { benchmarkWords, parseForecastLog, rangeWords, resultWords, roundShown, statusLine, type LogItem } from "../../app/lib/forecastLog.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as unknown;
const dv = parseDataValue(J("app/public/bundles/data_value.json"));
const fl = parseForecastLog(J("app/public/bundles/forecast_log.json"));
const RULES = parse(readFileSync(join(ROOT, "tools/rules/config.yaml"), "utf8")) as { banned_copy_patterns: string[]; banned_copy_case_sensitive?: string[] };
const BANNED = [...RULES.banned_copy_patterns.map((p) => new RegExp(p, "i")), ...(RULES.banned_copy_case_sensitive ?? []).map((p) => new RegExp(p))];
const CODE = /\b[DER]-\d{2,4}[a-z]?\b/;
const DASH = /[–—]/;

function clean(where: string, s: string | null | undefined) {
  if (!s) return;
  assert.doesNotMatch(s, CODE, `${where}: ${s}`);
  assert.doesNotMatch(s, DASH, `${where}: ${s}`);
  for (const b of BANNED) assert.doesNotMatch(s, b, `${where}: ${s}`);
}

test("what better data would buy: Kansas leads; every shown string is plain", () => {
  assert.equal(dv.states[0]!.abbr, "KS");
  clean("method", dv.method); clean("cost note", dv.cost_note); clean("check", dv.kansas_check?.text);
  for (const s of dv.states) for (const r of s.rows) {
    for (const t of [r.sentence, r.label, r.read_first, r.status, afterLawWords(r), restWords(r), rangeShort(r.range)]) clean(`${s.abbr} ${r.choice}`, t);
    if (r.best) for (const t of [r.best.name, r.best.measure, r.best.borrowed, r.best.collector, r.best.with, r.best.cost, rangeShort(r.best.range)]) clean(`${s.abbr} ${r.choice}`, t);
  }
});

test("what better data would buy: shown figures are rounded", () => {
  assert.equal(roundShown(8232), 8200);
  assert.equal(roundShown(138620), 139000);
  assert.equal(roundShown(324), 320);
  assert.equal(roundShown(1234567), 1230000);
  assert.equal(rangeShort({ p10: 4612, p50: 8232, p90: 14107 }), "4,600 to 14,100");
  assert.equal(percentWords(0.21), "about 20%");
  assert.equal(percentWords(0.01), "under 5%");
  for (const s of dv.states) for (const r of s.rows) assert.doesNotMatch(r.sentence, /\d,\d\d[1-9]\b/, `${s.abbr} ${r.choice}: unrounded figure in ${r.sentence}`);
});

test("forecast log: nothing scored today, Montana never listed, waiting words plain", () => {
  assert.equal(fl.summary.scored, 0);
  assert.ok(fl.summary.items > 0);
  assert.ok(!fl.states.some((s) => s.abbr === "MT"));
  clean("status", statusLine(fl)); clean("held back", fl.held_back); clean("not here", fl.not_here);
  for (const s of fl.states) for (const v of s.versions) for (const it of v.items) {
    assert.equal(it.status, "waiting");
    clean(s.abbr, resultWords(it)); clean(s.abbr, rangeWords(it.forecast_q)); clean(s.abbr, it.quantity);
  }
});

test("forecast log: a miss is worded exactly like a hit", () => {
  const base: LogItem = { pointer: "/baseline/five_year_total", quantity: "q", year: null, years: [2027], forecast_q: [100, 200, 300], due: "2028-06",
    status: "scored", actual: 250, actual_source: "x", scored_at: "2028-07-01", inside_80: true, wis_log: 0.1, benchmark_q: [210, 210, 210], benchmark_wis_log: 0.2 };
  const hit = resultWords(base);
  const miss = resultWords({ ...base, actual: 900, inside_80: false });
  assert.equal(hit, "Inside its range: actual 250");
  assert.equal(miss, "Outside its range: actual 900");
  assert.match(benchmarkWords(base), /closer than the three-year average rule/);
  assert.match(benchmarkWords({ ...base, wis_log: 0.3 }), /further off than/);
});

test("the data-value page and table keep each state's configured reform order: never a ranking, transit never first", () => {
  for (const s of dv!.states) {
    const configured = (J(`app/public/bundles/${s.abbr.toLowerCase()}/answers.json`) as { choices: { id: string }[] }).choices.map((c) => c.id);
    const shown = s.rows.map((r) => r.choice);
    assert.deepEqual(shown, configured.filter((c) => shown.includes(c)), s.abbr);
    assert.notEqual(shown[0], "tod", s.abbr);
  }
  // the page renders rows as stored, with no sort anywhere on the way
  for (const f of ["app/lib/dataValue.ts", "app/src/components/DataValue.tsx"]) {
    const src = readFileSync(join(ROOT, f), "utf8");
    assert.doesNotMatch(src, /\.sort\(|toSorted\(/, f);
  }
  assert.match(readFileSync(join(ROOT, "app/src/components/DataValue.tsx"), "utf8"), /s\.rows\.map\(/);
});
