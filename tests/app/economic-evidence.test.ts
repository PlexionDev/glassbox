import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseEvidence } from "../../app/lib/evidence.ts";
import { parseExhibit, type Exhibit } from "../../app/lib/economicEvidence.ts";

const load = (name: string) => JSON.parse(readFileSync(
  join(import.meta.dirname, "../../app/public/bundles", name + ".json"), "utf8")) as unknown;
const evidence = parseEvidence(load("evidence"));
const fixture = () => load("economic_evidence") as Exhibit;

test("distinguish interval coverage from beating the no-effect comparison", () => {
  const d = parseExhibit(fixture(), evidence);
  assert.deepEqual([d.summary.inside, d.summary.wins, d.summary.ties, d.summary.losses], [6, 2, 1, 5]);
  assert.equal(d.summary.baseline_inside, null);
  const blind = d.cases.filter(c => c.role === "blind");
  assert.equal(blind.length, 2);
  assert.deepEqual(blind.map(c => c.baseline_score).sort((a,b) => a-b), [182, 1187]);
  assert.ok(blind.every(c => c.no_effect === null && c.baseline_inside === null));
  const paired = d.cases.filter(c => c.no_effect !== null);
  assert.equal(paired.length, 6);
  assert.equal(paired.filter(c => c.baseline_inside).length, 5);
  assert.deepEqual(d.by_outcome.map(g => g.n), [6, 2]);
  assert.ok(d.summary.leave_one_out_median_pct.every(n => n < 0));
  for (const c of d.cases) {
    const miss = Math.max(c.forecast.p10 - c.actual, c.actual - c.forecast.p90, 0);
    assert.equal(c.score, c.forecast.p90 - c.forecast.p10 + 10 * miss);
  }
});
test("only the coverage comparison has matched draws for both city settings", () => {
  const { reach, bills } = parseExhibit(fixture(), evidence);
  assert.equal(reach.draws, 5000);
  assert.deepEqual(reach.all_types.paired, [64, 185, 468]);
  assert.notEqual(reach.all_types.included[1]! - reach.all_types.excluded[1]!, reach.all_types.paired[1]);
  assert.equal(reach.clock.included, null);
  assert.equal(bills.find(b => b.id === "sb1346")!.failed, 17);
});
test("reject missing or repeated cases, altered scores, mixed models and incomplete counts", () => {
  const changes: ((d: Exhibit) => void)[] = [
    d => { d.cases.pop(); }, d => { d.cases[0] = d.cases[1]!; },
    d => { d.cases[0]!.actual++; }, d => { d.cases[1]!.score++; },
    d => { d.cases.find(c => c.role === "blind")!.baseline_score++; },
    d => { d.cases.find(c => c.role === "blind")!.no_effect = d.cases[0]!.no_effect; },
    d => { d.cases[0]!.no_effect!.forecast.p10++; }, d => { d.cases[2]!.miss++; }, d => { d.cases[3]!.baseline_score++; },
    d => { d.reach.model_code_sha256 = "stale"; }, d => { d.summary.wins++; },
    d => { d.reach.all_types.paired.reverse(); }, d => { d.bills[0]!.joint.done--; },
  ];
  for (const change of changes) {
    const d = fixture();
    change(d);
    assert.throws(() => parseExhibit(d, evidence), /does not match/);
  }
});
