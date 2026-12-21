import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parseEvidence } from "../../app/lib/evidence.ts";
import { comparison, labels, labFiles, labRange, loadLab, localInputs, stressDisplay } from "../../app/lib/evidenceLab.ts";
import { compareHistory, studyAreas } from "../../app/lib/labHistory.ts";
import { reformOutcome, reformRecord, reformTally } from "../../app/lib/labReforms.ts";
import { resultLabel } from "../../app/lib/resultLabels.ts";
import { formatCount } from "../../app/lib/stats.ts";

const read = (file: string) => JSON.parse(readFileSync(
  new URL("../../app/public/bundles/" + file, import.meta.url), "utf8")) as unknown;
const lab = loadLab(parseEvidence(read(labFiles.research)), read(labFiles.forecasts),
  read(labFiles.comparisons), read(labFiles.record), read(labFiles.lots));

test("the lab uses published cautions and rounded forecasts without changing the source counts", () => {
  const parking = lab.choices.find(row => row.id === "hb2155")!;
  assert.match(resultLabel(parking.choice)!.text, /no past reform to test against/);
  assert.equal(labels.fees, "Fee benchmark");
  const lead = lab.choices[0]!;
  assert.equal(lead.id, "hb2186");
  const { q, currentLaw } = comparison(lead, "typical");
  assert.equal(labRange(q), "between 3,900 and 13,500 in four of every five of the model's simulated futures");
  assert.equal(formatCount(q.p50), "7,500");
  assert.equal(labRange(currentLaw), "between 120,000 and 169,000 in four of every five of the model's simulated futures");
  assert.equal(formatCount(currentLaw.p50), "138,000");
  assert.deepEqual([q.p10, q.p50, q.p90, currentLaw.p50], [3872, 7501, 13477, 138064]);
});

test("each policy offers readable, distinct settings and plain reasons for the input rating", () => {
  for (const record of lab.choices) {
    const reason = localInputs(record.choice.confidence_inputs.data.reason);
    assert.doesNotMatch(reason, /T3|county patchwork/);
    const shown = record.sensitivity.map(s => Object.values(stressDisplay(s)).join(" "));
    assert.equal(new Set(shown).size, shown.length);
    for (const text of shown) {
      assert.doesNotMatch(text, /σ|normal draw|prior|mean_1|median_1|county variation|[DE]-\d{3}|\d\.\d{3}|NaN|undefined/i);
    }
  }
});

test("compare both directions to the no-effect score and leave exact test records unchanged", () => {
  for (const score of [991, 1000, 1009]) assert.equal(reformOutcome({ score, baseline_score: 1000 }), "tie");
  assert.equal(reformOutcome({ score: 990, baseline_score: 1000 }), "win");
  assert.equal(reformOutcome({ score: 1010, baseline_score: 1000 }), "loss");
  assert.equal(reformOutcome({ score: 0, baseline_score: 0 }), "tie");
  const { cases } = lab.exhibit;
  assert.deepEqual(reformTally(cases), { n: 8, wins: 0, losses: 4, ties: 4 });
  assert.equal(reformRecord(cases.filter(c => c.family === "ADU")), "0 wins, 1 loss and 3 ties");
  for (const gap of [-8, -49]) {
    const row = cases.find(c => c.difference === gap)!;
    assert.equal(reformOutcome(row), "tie");
    assert.equal(row.result, "win");
  }
});

test("the full history coverage percentage is based on the same 282 test windows", () => {
  const history = compareHistory(studyAreas(lab.checks)!, "all", "all")!;
  assert.equal(history.leaders[0]!.key, "lastYear");
  assert.deepEqual([history.inside, history.total, Math.round(100 * history.inside / history.total)], [181, 282, 64]);
});

test("National results round Kansas home counts for display and retain the exact record", () => {
  const national = read("current_checks.json") as {national: {states: {name: string; q: {baseline: number[]}}[]}};
  const raw = national.national.states.find(row => row.name === "Kansas")!.q.baseline;
  assert.deepEqual(raw.map(formatCount), ["45,700", "56,300", "75,700"]);
  assert.deepEqual(raw, [45683, 56330, 75660]);
});
