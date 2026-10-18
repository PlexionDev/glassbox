// Guided-answer helpers (app/lib/answers.ts) and the committed state bundles (PA, NH).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { answerSentence, chanceAbove, confidenceLabel, confidenceSentence, derivedSteps, formatChance, oddsSentences, oddsThreshold, parseAnswers, whyLine, type AnswersFile, type Quant } from "../../app/lib/answers.ts";

const BUNDLES = join(import.meta.dirname, "..", "..", "app", "public", "bundles");
const grid: Quant = { p10: 20, p50: 50, p90: 80, quantiles: Object.fromEntries(Array.from({ length: 19 }, (_, i) => [`p${String((i + 1) * 5).padStart(2, "0")}`, (i + 1) * 5])) };

test("chance above a threshold reads the quantile grid", () => {
  assert.deepEqual(chanceAbove(grid, 50), { p: 0.5, bound: "exact" });
  assert.ok(Math.abs(chanceAbove(grid, 72.5).p - 0.275) < 1e-9);
  assert.equal(formatChance(chanceAbove(grid, 1)), "over 95%");
  assert.equal(formatChance(chanceAbove(grid, 99)), "under 5%");
  assert.equal(formatChance(chanceAbove(grid, 72.5)), "about 30%");
});

test("meaningful threshold is a share of the current-law median", () => {
  assert.equal(oddsThreshold({ p10: 1, p50: 138620, p90: 2 }, 0.01), 1386);
});

for (const st of ["pa", "nh"]) {
  test(`${st} bundle: every choice has a typical result, run and reproduce command`, () => {
    const a: AnswersFile = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, st, "answers.json"), "utf8")));
    assert.equal(a.fixture, false);
    for (const c of a.choices) {
      const s = answerSentence(a, c, "typical")!;
      assert.match(s, /80% range [\d,]+ to [\d,]+, median [\d,]+/);
      assert.match(s, /relative to current law/);
      assert.doesNotMatch(s, /will build/i);
      const o = oddsSentences(a, c, "typical")!;
      assert.match(o.any, /^Chance it adds any homes \(more than zero over \d{4}–\d{4}, relative to current law\): (about|over|under) \d+%\.$/);
      assert.match(o.meaningful, /^Chance it clears the meaningful threshold: (about|over|under) \d+%\. The threshold is at least [\d,]+ more homes over \d{4}–\d{4} than under current law, which is 1% of the [\d,]+ homes likely to be permitted under current law, or about 5% of one average year's permits\.$/);
      assert.match(confidenceSentence(a, c, "typical")!, /^Confidence: (high|medium|low), the lowest of three grades/);
      assert.equal(confidenceLabel(a, c, "typical")!.inputs.length, 3);
      assert.equal(derivedSteps(a, c, "typical").length, 7);
      for (const e of ["expansion", "downturn"] as const) if (c.conditions[e]) assert.ok(oddsSentences(a, c, e)!.meaningful.includes(`in ${e === "expansion" ? "an" : "a"} ${e} economy`));
      assert.match(a.runs[c.run]!.command, /node cli\/run\.ts --state \d\d/);
      assert.match(a.runs[c.run]!.run_id, /^[0-9a-f]{12}$/);
    }
    assert.ok(a.limits.some((l) => l.startsWith("Supply alone is not an affordability policy")));
    assert.ok(a.context.manufactured_placed_five_year, "manufactured placements on their own line");
  });
}

test("PA SB 1346 keeps its 14-day clause on a separate line and flags its sensitivity basis", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8")));
  const sb = a.choices.find((c) => c.id === "sb1346")!;
  assert.deepEqual(sb.separate_lines.map((l) => l.id), ["approval_clock"]);
  assert.match(a.runs[sb.run]!.command, /--approval-clock pa_sb1346/);
  assert.match(whyLine(sb)!, /without this bill's overlay/);
  assert.match(sb.separate_lines[0]!.steps[0]!.source!, /approval_clock_scenario/);
  const manifest = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "manifest.json"), "utf8")) as { note: string };
  assert.match(manifest.note, /SB 1346 does not reach 2 municipalities/);
});

test("PA HB 2186 (its own bill run, D-175): no stand-in label; the ADU types it allows are separate lines, split by type", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8")));
  const hb = a.choices.find((c) => c.id === "hb2186")!;
  assert.equal(hb.stand_in, null);
  assert.equal(a.choices.filter((c) => c.stand_in).length, 0);
  assert.doesNotMatch(a.runs[hb.run]!.command, /--exclude-places/); // no municipality excluded
  assert.match(hb.description, /on the reading taken/);
  assert.deepEqual(hb.separate_lines.map((l) => l.id), ["adu_garage_conversion", "adu_interior_conversion", "adu_attached_addition", "adu_all_types"]);
  const [garage, interior, attached, all] = hb.separate_lines;
  assert.match(garage!.steps[0]!.source!, /adu_types_variant\.components\.garage_conversion/);
  assert.match(all!.steps[0]!.source!, /adu_types_variant\.all_types_five_year_total/);
  // The all-types median sits above the detached headline and below the sum of every part's 90th percentile.
  const head = hb.conditions.typical!.five_year;
  assert.ok(all!.five_year.p50 > head.p50 && all!.five_year.p50 < head.p90 + garage!.five_year.p90 + interior!.five_year.p90 + attached!.five_year.p90);
  const manifest = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "manifest.json"), "utf8")) as { scenarios: { id: string; stand_in?: string }[] };
  assert.equal(manifest.scenarios.find((s) => s.id === "hb2186")!.stand_in, undefined);
  assert.doesNotMatch(JSON.stringify(a), /stand-in: ADU benchmark/);
});

test("committed bundles carry the three economies (E-134) and the economy block's limits", () => {
  for (const st of ["pa", "nh"]) {
    const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, st, "answers.json"), "utf8")));
    assert.deepEqual(a.economies_available, ["typical", "expansion", "downturn"]);
    assert.ok(a.economy_limits.some((l) => /does not forecast the housing cycle/.test(l)));
    for (const c of a.choices.filter((x) => x.scenario !== "single_stair_scenario")) {
      const t = c.conditions.typical!, x = c.conditions.expansion!, d = c.conditions.downturn!;
      assert.ok(d.baseline_five_year.p50 < t.baseline_five_year.p50 && t.baseline_five_year.p50 < x.baseline_five_year.p50, `${st} ${c.id} baselines ordered`);
      // ADU, missing-middle and TOD increments do not read the baseline (E-134): the same under expansion; under downturn
      // they carry the E-043 recession stress path and its label (E-135, D-173); parking and fees move with the baseline.
      if (["adu_benchmark", "missing_middle_benchmark", "tod_benchmark"].includes(c.scenario)) {
        assert.equal(x.five_year.p50, t.five_year.p50);
        assert.ok(x.same_as_typical && !d.same_as_typical);
        assert.equal(d.stress_label, "downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship");
        assert.ok(d.five_year.p50 <= t.five_year.p50, `${st} ${c.id} downturn stress not higher`);
        // the chance of any added homes does not change by grid resolution alone (review, D-174)
        assert.equal(oddsSentences(a, c, "expansion")!.any, oddsSentences(a, c, "typical")!.any);
      }
      else assert.ok(d.five_year.p50 < t.five_year.p50 && t.five_year.p50 < x.five_year.p50, `${st} ${c.id} increments ordered`);
    }
  }
});

test("NH single-stair headline is cost-only, with site feasibility apart", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "nh", "answers.json"), "utf8")));
  const ss = a.choices.find((c) => c.id === "single_stair")!;
  assert.equal(ss.cost_only, true);
  assert.match(answerSentence(a, ss, "typical")!, /cost saving alone/);
  assert.ok(ss.separate_lines.some((l) => l.id === "site_feasibility"));
});

test("literature-based figures carry the literature benchmark label", () => {
  for (const st of ["pa", "nh"]) {
    const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, st, "answers.json"), "utf8")));
    for (const c of a.choices) if (c.literature) assert.equal(c.literature.label, "literature benchmark");
  }
});
