import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compareHistory, cutoffs, studyAreas, type LabChecks } from "../../app/lib/labHistory.ts";

const fixture = () => JSON.parse(readFileSync(
  new URL("../../app/public/bundles/current_checks.json", import.meta.url), "utf8")) as LabChecks;
const bundle = fixture();
const areas = studyAreas(bundle)!;
const scores = (region: string, period: string) => compareHistory(areas, region, period)!;

test("pool absolute misses before dividing by reported permits", () => {
  const all = scores("all", "all");
  assert.deepEqual([all.areas, all.total, all.inside, all.low], [47, 282, 181, 235]);
  assert.deepEqual(all.scores.map(s => s.error.toFixed(2)), ["21.82", "19.72", "23.88", "29.50"]);
  assert.equal(all.leaders[0]?.key, "lastYear");
  assert.equal(all.single, undefined);
});

test("all coverage splits and disjoint periods match the independent study totals", () => {
  const groups = bundle.study.summary;
  for (const [area, period, ref] of [
    ["all", "all", groups.all], ["partial", "all", groups.partial], ["intact", "all", groups.intact],
    ["all", "endpoints", groups.endpoints], ["intact", "endpoints", groups.intactEndpoints],
    ...cutoffs.map(y => ["all", String(y), bundle.study.byCutoff[y]] as const)
  ] as const) {
    const selection = scores(area, period);
    assert.deepEqual([selection.total, selection.inside, selection.low], [ref.n, ref.inside, ref.p50.low]);
    for (const score of selection.scores) {
      assert.ok(Math.abs(score.error - ref[score.key].wapePct) < 1e-6);
      assert.ok(Math.abs(score.meanMiss - ref[score.key].mae) < 1e-6);
    }
  }
  const maine = scores("ME", "endpoints");
  // A residual identifier was excluded even though all current counties are present.
  assert.equal(maine.local?.retained, maine.local?.reference);
  assert.equal(maine.partial, 1);
});

test("local view shows the observed period and ranks all four rules", () => {
  const pa = scores("PA", "all");
  assert.equal(pa.low, 6);
  assert.equal(pa.leaders[0]?.key, "p50");
  const first = scores("PA", "2014");
  assert.equal(first.total, 1);
  assert.equal(first.single?.actual, 118457);
  assert.equal(first.leaders[0]?.key, "lastYear");
  assert.equal(first.scores.find(s => s.key === "lastYear")?.meanMiss, 125295 - 118457);
  assert.ok(scores("ND", "all").scale > 100);
  for (const region of ["all", "intact", "partial", ...areas.map(a => a.abbr)]) {
    for (const period of ["all", "endpoints", ...cutoffs.map(String)]) {
      const { scores: methods, total, areas: size, scale, leaders } = scores(region, period);
      assert.equal(total, size * (period === "all" ? 6 : period === "endpoints" ? 2 : 1));
      assert.ok(leaders.length > 0);
      assert.ok(methods.every(s => s.error >= 0 && s.error <= scale));
    }
  }
});

test("missing periods, repeated areas, invalid inputs and excluded geography cannot produce scores", () => {
  for (const edit of [
    (f: LabChecks) => { f.national.states[0]!.history!.rows.pop(); },
    (f: LabChecks) => { f.national.states[0]!.history!.rows[0]!.actual = 0; },
    (f: LabChecks) => { f.national.states[0]!.history!.rows[0]!.p10 = Infinity; },
    (f: LabChecks) => { f.national.states[0]!.history!.rows[0]!.mean3 = NaN; },
    (f: LabChecks) => { f.national.states.push(f.national.states[0]!); },
    (f: LabChecks) => { f.study.counts.partial[0] = "MT"; },
  ]) {
    const f = fixture();
    edit(f);
    assert.equal(studyAreas(f), null);
  }
  assert.equal(compareHistory(areas, "MI", "2018"), null);
  assert.equal(compareHistory(areas, "all", "2025"), null);
});
