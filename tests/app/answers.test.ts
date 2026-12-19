// Guided-answer helpers (app/lib/answers.ts) and the committed state bundles (PA, NH).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { answerSentence, chanceAbove, derivedSteps, formatChance, oddsSentences, oddsThreshold, parseAnswers, showsOdds, whyLine, type AnswersFile, type Quant } from "../../app/lib/answers.ts";
import { knownFacts } from "../../app/lib/knownFacts.ts";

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
      // D-561: the range in the binding words ("between X and Y in four of every five ..."), then the median
      assert.match(s, /\bbetween [\d,]+ and [\d,]+ in four of every five of the model's simulated futures\. The median is [\d,]+/);
      assert.match(s, /relative to current law/);
      assert.doesNotMatch(s, /will build/i);
      // D-228, D-271: odds lines only for a back-tested result with no held alternative estimate
      const o = oddsSentences(a, c, "typical");
      assert.equal(o === null, !showsOdds(c));
      if (o) assert.match(o.any, /^Chance it adds any homes \(more than zero over \d{4} to \d{4}, relative to current law\): (about|over|under) \d+%\.$/);
      if (o) assert.match(o.meaningful, /^Chance it clears the meaningful threshold: (about|over|under) \d+%\. The threshold is at least [\d,]+ more homes over \d{4} to \d{4} than under current law, which is 1% of the [\d,]+ homes likely to be permitted under current law, or about 5% of one average year's permits\.$/);
      // D-480: what is known, in three lines, in place of the withdrawn confidence label
      const k = knownFacts(a, c, "typical");
      assert.deepEqual(k?.lines.map((l) => l.label), ["Range", "Data", "Track record"]);
      // D-228 (Paul, C1): missing-middle choices carry the held alternative estimate and no odds steps in Show the math.
      const steps = derivedSteps(a, c, "typical");
      assert.equal(steps.length, showsOdds(c) ? 5 : 2);
      if (!showsOdds(c)) assert.ok(!steps.some((x) => /chance|threshold/i.test(x.label)));
      for (const e of ["expansion", "downturn"] as const) if (c.conditions[e] && showsOdds(c)) assert.ok(oddsSentences(a, c, e)!.meaningful.includes(`in ${e === "expansion" ? "an" : "a"} ${e} economy`));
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
  assert.deepEqual(sb.separate_lines.map((l) => l.id), ["adu_detached", "adu_garage_conversion", "adu_interior_conversion", "adu_attached_addition", "approval_clock"]);
  assert.match(a.runs[sb.run]!.command, /--approval-clock pa_sb1346/);
  assert.match(whyLine(sb)!, /without this bill's overlay|detached ADU benchmark's/);
  const clock = sb.separate_lines.find((l) => l.id === "approval_clock")!;
  assert.match(clock.steps[0]!.source!, /approval_clock_scenario/);
  assert.equal(clock.in_headline, undefined); // the 14-day clause is never inside the headline
  const manifest = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "manifest.json"), "utf8")) as { note: string };
  assert.match(manifest.note, /Districts wholly inside those municipalities show 0 homes \(not reached by the bill, D-241\)/);
  const draws = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "draws.json"), "utf8"));
  assert.equal(draws.per_draw_check.passed, true);
  assert.equal(draws.detail.house["181"].sb1346.reached, false, "a Philadelphia House district: SB 1346 shows no range (D-205)");
  assert.equal(draws.detail.house["181"].hb2186.reached, true);
});

test("PA ADU bills (D-175; Paul, 2026-10-18): headline on all ADU types, detached and each other type as lines inside it", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8")));
  assert.equal(a.choices.filter((c) => c.stand_in).length, 0);
  assert.doesNotMatch(JSON.stringify(a), /stand-in: ADU benchmark|on the reading taken/);
  const hb = a.choices.find((c) => c.id === "hb2186")!;
  assert.equal(hb.stand_in, null);
  assert.doesNotMatch(a.runs[hb.run]!.command, /--exclude-places/); // no municipality excluded
  assert.match(hb.description, /covers Philadelphia and Pittsburgh \(Title 53 reading\)/);
  for (const c of [hb, a.choices.find((x) => x.id === "sb1346")!]) {
    assert.equal(c.scenario, "adu_all_types");
    assert.match(a.runs[c.run]!.command, /--adu-headline all_types/);
    assert.deepEqual(Object.keys(c.conditions).sort(), ["downturn", "expansion", "typical"]);
    const parts = c.separate_lines.filter((l) => l.in_headline);
    assert.deepEqual(parts.map((l) => l.id), ["adu_detached", "adu_garage_conversion", "adu_interior_conversion", "adu_attached_addition"]);
    // D-292: each part is that type's homes on the shared lot inventory (D-288 runs)
    assert.match(parts[0]!.steps[0]!.source!, /adu_all_types_scenario\.parts_on_shared_lots\.detached/);
    assert.match(parts[1]!.steps[0]!.source!, /adu_all_types_scenario\.parts_on_shared_lots\.garage_conversion/);
    // The all-types headline sits above the detached part and below the sum of every part's 90th percentile.
    const head = c.conditions.typical!.five_year;
    assert.ok(head.p50 > parts[0]!.five_year.p50 && head.p50 < parts.reduce((t, l) => t + l.five_year.p90, 0));
    assert.match(c.math.steps[0]!.source!, /adu_all_types_scenario/);
    assert.match(c.decisive!.assumption, /detached ADUs' panel/); // the detached panel, labelled (review, D-175)
    assert.ok(c.literature);
  }
  const manifest = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "manifest.json"), "utf8")) as { scenarios: { id: string; stand_in?: string }[] };
  assert.equal(manifest.scenarios.find((s) => s.id === "hb2186")!.stand_in, undefined);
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
      if (["adu_benchmark", "adu_all_types", "missing_middle_benchmark", "tod_benchmark"].includes(c.scenario)) {
        assert.equal(x.five_year.p50, t.five_year.p50);
        assert.ok(x.same_as_typical && !d.same_as_typical);
        assert.equal(d.stress_label, "downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship");
        assert.ok(d.five_year.p50 <= t.five_year.p50, `${st} ${c.id} downturn stress not higher`);
        // the chance of any added homes does not change by grid resolution alone (review, D-174)
        if (showsOdds(c)) assert.equal(oddsSentences(a, c, "expansion")!.any, oddsSentences(a, c, "typical")!.any);
      }
      else assert.ok(d.five_year.p50 < t.five_year.p50 && t.five_year.p50 < x.five_year.p50, `${st} ${c.id} increments ordered`);
    }
  }
});

// D-452: New Hampshire's single-stair choice was retired (D-439: the law is already in the current-law path), so the
// published bundle no longer carries it; the cost-only headline test it had goes with it.
test("NH single-stair is not an answer choice in the published bundle", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "nh", "answers.json"), "utf8")));
  assert.ok(!a.choices.some((c) => c.id === "single_stair"));
});

test("literature-based figures carry the literature benchmark label", () => {
  for (const st of ["pa", "nh"]) {
    const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, st, "answers.json"), "utf8")));
    for (const c of a.choices) if (c.literature) assert.equal(c.literature.label, "literature benchmark");
  }
});


test("hand-patched bundle text is what the generator renders (D-204): choice descriptions and the district exclusion note", async () => {
  const { exclusionNote } = await import("../../app/scripts/build-bundles.ts");
  const cfg = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "app", "bundles.config.json"), "utf8"));
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8"))) as AnswersFile;
  const pa = cfg.states.find((s: { abbr: string }) => s.abbr === "PA");
  const configured = [...cfg.default_choices, ...(pa.choices ?? []), ...(pa.extra_choices ?? [])];
  for (const ch of a.choices) {
    const c = configured.find((x: { id: string }) => x.id === ch.id);
    if (c) assert.equal(ch.description, c.description, `${ch.id}: the bundle's description is the config's, as build-bundles copies it`);
  }
  const sd = pa.districts.scenarios.find((x: { choice: string }) => x.choice === "sb1346");
  const manifest = JSON.parse(readFileSync(join(BUNDLES, "pa", "districts", "manifest.json"), "utf8")) as { note: string; allocation_experiment?: string };
  const note = exclusionNote(sd, ["4260000:42101", "4261000:42003"], { "42101": { homes_reached: 0 }, "42003": { homes_reached: 0.8 } }, pa.districts.names, manifest.allocation_experiment);
  assert.ok(manifest.note.startsWith(note), "the committed district note is what exclusionNote renders from the config");
  assert.match(note, /whether "home rule municipality" brings them in is a question for counsel/);
});

// D-292: every published line (each choice's typical headline and every separate line, the ADU type parts on the
// shared lot inventory included) carries the full quantile set P05 to P95, with P10, P50 and P90 equal to its range.
for (const st of ["pa", "nh"]) {
  test(`${st} bundle: every published line carries the full quantile set (D-292)`, () => {
    const a: AnswersFile = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, st, "answers.json"), "utf8")));
    const levels = Array.from({ length: 19 }, (_, i) => `p${String((i + 1) * 5).padStart(2, "0")}`);
    const lines = a.choices.flatMap((c) => [{ id: `${c.id} headline`, q: c.conditions.typical!.five_year }, ...c.separate_lines.map((l) => ({ id: `${c.id} ${l.id}`, q: l.five_year }))]);
    // D-452: New Hampshire's only separate line was the retired single-stair choice's (D-439); Pennsylvania keeps its own
    if (st === "pa") assert.ok(lines.length > a.choices.length);
    for (const { id, q } of lines) {
      assert.deepEqual(Object.keys(q.quantiles ?? {}).sort(), [...levels].sort(), `${id}: quantile set`);
      assert.deepEqual([q.quantiles!.p10, q.quantiles!.p50, q.quantiles!.p90], [q.p10, q.p50, q.p90], `${id}: quantiles match the range`);
    }
  });
}
