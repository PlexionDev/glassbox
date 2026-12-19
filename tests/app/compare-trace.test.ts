import { test } from "node:test";
import assert from "node:assert/strict";
import type { AnswersFile, Choice, Quant } from "../../app/lib/answers.ts";
import { economyCompareNote, economyTraceSteps } from "../../app/lib/answers.ts";
import { conditionTrace, quantileFields, selections, sharedBaseline } from "../../app/lib/compareTrace.ts";

const q = (p10: number, p50: number, p90: number): Quant => ({p10, p50, p90});
const row = (id: string, base = 77564): Choice => ({
  id, label: id, mechanism: id, conditions: {
    typical: {five_year: q(3674, 10193, 20874), baseline_five_year: q(120183, 138064, 168972)},
    downturn: {five_year: q(2059, 5718, 11891), baseline_five_year: q(65314, base, 98213), same_as_typical: false},
  },
} as Choice);

test("comparison preserves selection order and removes duplicates and absent choices", () => {
  const choices = [row("fees"), row("adu"), row("tod"), row("parking")];
  assert.deepEqual(selections(choices, ["tod", "fees", "adu", "fees", "absent"]).map(c => c.id), ["tod", "fees", "adu"]);
});
test("a rounded match cannot combine distinct baselines", () => {
  const rows = [row("fees"),row("adu", 77565)];
  assert.equal(sharedBaseline(rows,"typical"), true);
  assert.equal(sharedBaseline(rows,"downturn"), false);
  assert.equal(sharedBaseline([],"downturn"), false);
  rows[1]!.conditions.downturn!.baseline_five_year = q(65315,77564,98213);
  assert.equal(sharedBaseline(rows,"downturn"), false);
});
test("selected economy has raw and rounded values and specific input locations", () => {
  const c = row("fees");
  const a = {state_abbr:"PA",choices:[row("adu"),c]} as AnswersFile;
  const trace = conditionTrace(a,c,"downturn");
  assert.match(trace[0]!.value,/5,718, shown as 5,700/);
  assert.match(trace[1]!.value,/77,564, shown as 77,600/);
  assert.match(trace[0]!.source!,/choices\/1\/conditions\/downturn\/five_year$/);
  assert.match(conditionTrace(a,c,"downturn",true)[0]!.source!,/downturn\/baseline_five_year$/);
  const upstream = economyTraceSteps(a, c, "downturn");
  const selected = conditionTrace(a, c, "downturn", true, upstream);
  assert.equal(selected[0], upstream[1]);
  assert.equal(selected[1], upstream[0]);
  assert.match(selected[2]!.value, /under 100 use whole numbers/);
  assert.deepEqual(conditionTrace(a,c,"expansion"),[]);
  assert.deepEqual(conditionTrace(a,row("fees"),"downturn"),[]);
  const missing = { ...c, not_available: "no figure" };
  assert.deepEqual(conditionTrace({ ...a, choices: [missing] }, missing, "downturn"), []);
});
test("stress is disclosed only when the selected bundle marks it", () => {
  const transit = row("tod");
  const c = row("fees");
  transit.conditions.downturn!.stress_label = "assumed stress";
  assert.match(economyCompareNote([transit,c],"downturn"),/separate downturn stress path/);
  assert.doesNotMatch(economyCompareNote([c],"downturn"),/stress path/);
  assert.equal(economyCompareNote([transit,c],"typical"),"");
});

test("raw references name each field of both displayed ranges, including upstream run sources", () => {
  const c = row("fees");
  const a = { state_abbr: "PA", choices: [c] } as AnswersFile;
  const steps = economyTraceSteps(a, c, "downturn");
  const base = "bundles/pa/answers.json#/choices/0/conditions/downturn";
  for (const [i, series] of ["five_year", "baseline_five_year"].entries()) {
    assert.deepEqual(quantileFields(steps[i]!.source!), ["p10", "p50", "p90"].map(key => `${base}/${series}/${key}`));
  }
  assert.deepEqual(quantileFields(steps[2]!.source!), []);
});
