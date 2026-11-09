// Odds and confidence display rules (app/display_rules.json, D-174): the published cutoffs, how the three
// confidence inputs combine, and that the methods text states the same cutoffs as the committed config.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { chanceAbove, confidenceLabel, dataGrade, lowestGrade, odds, rangeGrade, thresholdText, validationGrade, type AnswersFile, type Choice, type DisplayRules, type Quant, type RetrocastRow } from "../../app/lib/answers.ts";
import { ledgerTier, loadLabelInputs, type BundlesConfig } from "../../app/scripts/build-bundles.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const rules = JSON.parse(readFileSync(join(ROOT, "app", "display_rules.json"), "utf8")) as DisplayRules;
const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as BundlesConfig;
const q = (p10: number, p50: number, p90: number): Quant => ({ p10, p50, p90 });

test("published cutoffs: range width 1.5 and 3, threshold 1% of current law, lowest of three", () => {
  assert.equal(rules.confidence.range.high_max_ratio, 1.5);
  assert.equal(rules.confidence.range.medium_max_ratio, 3);
  assert.equal(rules.odds.meaningful.share_of_current_law, 0.01);
  assert.equal(rules.confidence.combine, "lowest");
  assert.deepEqual(rules.confidence.levels, ["high", "medium", "low"]);
});

test("range grade at and around each cutoff", () => {
  assert.equal(rangeGrade(rules, q(100, 120, 150)).grade, "high");
  assert.equal(rangeGrade(rules, q(100, 120, 151)).grade, "medium");
  assert.equal(rangeGrade(rules, q(100, 200, 300)).grade, "medium");
  assert.equal(rangeGrade(rules, q(100, 200, 301)).grade, "low");
  assert.equal(rangeGrade(rules, q(0, 2, 5)).grade, "low");
  assert.equal(rangeGrade(rules, q(-3, 2, 5)).ratio, null);
});

test("data grade: ledger tier, lowered by eligible-lot confidence only for reforms that count eligible lots", () => {
  assert.equal(dataGrade(rules, "T1", "parking", null).grade, "high");
  assert.equal(dataGrade(rules, "T2", "fees", null).grade, "high");
  assert.equal(dataGrade(rules, "T3", "parking", null).grade, "medium");
  assert.equal(dataGrade(rules, "T4", "fees", null).grade, "low");
  assert.equal(dataGrade(rules, "R", "fees", null).grade, "low");
  assert.equal(dataGrade(rules, "T1", "adu", { high: 5, medium: 5 }).grade, "high"); // 50% high
  assert.equal(dataGrade(rules, "T1", "adu", { high: 4, medium: 6 }).grade, "medium");
  assert.equal(dataGrade(rules, "T2", "tod", { high: 1, medium: 4, low: 5 }).grade, "medium"); // 50% high or medium
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 1, medium: 3, low: 6 }).grade, "low");
  assert.equal(dataGrade(rules, "T4", "adu", { high: 10 }).grade, "low"); // never above the ledger tier
  assert.throws(() => dataGrade(rules, "T9", "adu", { high: 1 }), /no grade for data tier/);
  assert.throws(() => dataGrade(rules, "T2", "adu", null), /no county eligible-lot confidence/);
});

test("validation grade: against = low; all agreeing, none conclusive = medium; conclusive and none against = high", () => {
  const rows = (xs: [string, boolean, boolean][]): RetrocastRow[] => xs.map(([c, conclusive, agrees]) => ({ case: c, conclusive, agrees_descriptively: agrees }));
  const adu = rules.confidence.validation.mechanisms.adu!.retrocasts;
  assert.equal(validationGrade(rules, "adu", rows(adu.map((c) => [c, false, true])), []).grade, "medium");
  assert.equal(validationGrade(rules, "adu", rows(adu.map((c, i) => [c, i === 0, true])), []).grade, "high");
  assert.equal(validationGrade(rules, "adu", rows(adu.map((c, i) => [c, true, i !== 0])), []).grade, "low");
  assert.equal(validationGrade(rules, "parking", [], []).grade, "low");
  assert.equal(validationGrade(rules, "single_stair", [], [{ file: "levers/single_stair.yaml", out_of_sample: "confirmed (2 of 3)" }]).grade, "medium");
  assert.equal(validationGrade(rules, "single_stair", [], [{ file: "levers/single_stair.yaml", out_of_sample: "not confirmed" }]).grade, "low");
  assert.throws(() => validationGrade(rules, "adu", [], []), /not in validation\/humming.json/);
  assert.throws(() => validationGrade(rules, "unknown_kind", [], []), /no validation entry/);
});

test("the label is the lowest grade; one weak input lowers it", () => {
  assert.equal(lowestGrade(["high", "high", "high"]), "high");
  assert.equal(lowestGrade(["high", "medium", "high"]), "medium");
  assert.equal(lowestGrade(["high", "medium", "low"]), "low");
  const a = { display_rules: rules, forecast_years: [2026, 2027, 2028, 2029, 2030] } as unknown as AnswersFile;
  const c = (data: "high" | "medium" | "low", validation: "high" | "medium" | "low", five: Quant) => ({
    conditions: { typical: { five_year: five, baseline_five_year: q(900, 1000, 1100) } },
    confidence_inputs: { data: { grade: data, reason: "d" }, validation: { grade: validation, reason: "v" } },
  }) as unknown as Choice;
  assert.equal(confidenceLabel(a, c("high", "high", q(100, 120, 140)), "typical")!.level, "high");
  assert.equal(confidenceLabel(a, c("high", "medium", q(100, 120, 140)), "typical")!.level, "medium");
  assert.equal(confidenceLabel(a, c("high", "high", q(10, 120, 140)), "typical")!.level, "low");
  assert.equal(confidenceLabel(a, c("high", "high", q(10, 120, 140)), "expansion"), null);
  // Odds: any homes = above zero; meaningful = above 1% of the current-law median (here 10).
  const grid: Quant = { ...q(5, 12, 30), quantiles: { p05: -2, p10: 5, p50: 12, p90: 30, p95: 40 } };
  const o = odds(a, c("high", "high", grid), "typical")!;
  assert.equal(o.threshold, 10);
  assert.deepEqual(o.any, chanceAbove(grid, 0));
  assert.ok(o.any.p > o.meaningful.p);
  assert.match(thresholdText(a, c("high", "high", grid), "typical")!, /^at least 10 more homes over 2026 to 2030 than under current law, which is 1% of the 1,000 homes likely to be permitted under current law, or about 5% of one average year's permits$/);
});

test("every configured choice maps to a mechanism with a validation entry; the inputs load from the committed files", () => {
  for (const s of cfg.states) {
    for (const c of [...(s.choices ?? cfg.default_choices), ...(s.extra_choices ?? [])]) {
      const m = rules.confidence.validation.scenario_mechanism[c.scenario];
      assert.ok(m, `${s.abbr} ${c.id}: ${c.scenario} has no mechanism`);
      assert.ok(rules.confidence.validation.mechanisms[m], `${m} has no validation entry`);
    }
    const li = loadLabelInputs(cfg, s.abbr);
    assert.match(li.tier, /^(T[1-4]|R)$/);
    for (const m of Object.keys(rules.confidence.validation.mechanisms)) validationGrade(rules, m, li.retrocasts, li.levers); // every listed case exists
  }
  assert.equal(ledgerTier([{ state: "PA", tool_runs_at: "T3" }], "PA"), "T3");
  assert.equal(ledgerTier([{ state: "AL", tool_runs_at: "T3 (pending terms)" }], "AL"), "T3");
  assert.throws(() => ledgerTier([], "PA"), /no row for PA/);
});

test("the methods text publishes the same cutoffs as the committed config", () => {
  const doc = readFileSync(join(ROOT, "docs", "MODEL_AND_ASSUMPTIONS.md"), "utf8");
  const sec = doc.slice(doc.indexOf("**How to read the odds and confidence labels"));
  assert.ok(sec.length > 100, "section present");
  for (const s of ["1% of the homes likely to be permitted under current law", "up to 1.5 times", "up to 3 times", "the lowest of three grades", "T1 or T2", "T3", "T4 or R", "app/display_rules.json"]) assert.ok(sec.includes(s), s);
});
