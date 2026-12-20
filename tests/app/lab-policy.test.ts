import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ECONOMIES, type AnswersFile } from "../../app/lib/answers.ts";
import { parseEvidence } from "../../app/lib/evidence.ts";
import { triplet, type Exhibit } from "../../app/lib/economicEvidence.ts";
import { comparison, labFiles, labSelection, loadLab, options, validPolicy } from "../../app/lib/evidenceLab.ts";
import type { FunnelArea } from "../../app/lib/funnel.ts";
import type { LabChecks } from "../../app/lib/labHistory.ts";
import { plainDeep } from "../../app/lib/workspace.ts";

const read = (path: string) => JSON.parse(readFileSync(
  new URL("../../app/public/bundles/" + path, import.meta.url), "utf8")) as unknown;
const inputs = {
  research: parseEvidence(read(labFiles.research)),
  forecasts: read(labFiles.forecasts) as AnswersFile,
  history: read(labFiles.comparisons) as LabChecks,
  exhibit: read(labFiles.record) as Exhibit,
  lots: read(labFiles.lots) as FunnelArea,
};
const load = (f: typeof inputs) => loadLab(f.research, f.forecasts, f.history, f.exhibit, f.lots);

// Frozen Pennsylvania permit triplets in pa/answers.json, in typical, expansion and downturn order.
// Comparing exact entries catches e.g. assigning the local fee result to the $50,000 fee scenario.
const expected = {
  hb2186: [[3872, 7501, 13477], [3872, 7501, 13477], [2640, 5619, 10900]],
  sb1346: [[3772, 7269, 13086], [3772, 7269, 13086], [2574, 5473, 10626]],
  hb2185: [[2117, 4381, 7609], [2117, 4381, 7609], [661, 2135, 5178]],
  hb2155: [[490, 1923, 8312], [644, 2529, 10695], [281, 1107, 4712]],
  middle: [[2014, 5165, 9495], [2014, 5165, 9495], [616, 2436, 6505]],
  tod: [[2038, 7740, 20058], [2038, 7740, 20058], [676, 4554, 16003]],
  fees: [[3674, 10193, 20874], [4768, 13266, 27130], [2059, 5718, 11891]],
  fees_documented: [[701, 2031, 5130], [908, 2604, 6556], [388, 1107, 2773]],
} as const;
const baseline = [[120183, 138064, 168972], [154166, 180033, 222839], [65314, 77564, 98213]];
const runs: Record<string, string> = { hb2186: "71dffcf468e1", sb1346: "7b56d58fc3e1", hb2185: "24e73bebca91" };

test("all 24 Pennsylvania results preserve run identity, displayed percentiles and the matching current law", () => {
  assert.deepEqual(ECONOMIES, ["typical", "expansion", "downturn"]);
  assert.deepEqual([...options].sort(), Object.keys(expected).sort());
  for (const f of [inputs, plainDeep(inputs)]) {
    const data = load(f);
    assert.deepEqual(data.choices.map(c => c.id), options);
    assert.equal(data.registration.eligible_episodes, 0);
    for (const r of data.choices) {
      const reference = expected[r.id];
      assert.equal(r.run.run_id, runs[r.id] ?? "d424139f12b9");
      assert.ok(r.lever.studies.length);
      assert.equal(r.id === "tod", !r.prior);
      for (const [i, economy] of ECONOMIES.entries()) {
        const value = comparison(r, economy);
        const change: number = reference[i]![1] - reference[0][1];
        assert.deepEqual(triplet(value.q), reference[i]);
        assert.deepEqual(triplet(value.currentLaw), baseline[i]);
        assert.equal(value.change, change);
        assert.ok(Math.abs(value.deltaPct! - 100 * change / reference[0][1]) < 1e-9);
        assert.equal(value.scale, Math.max(...reference.map(q => q[2])));
      }
    }
  }
});

test("only reported all-type ADU variants and comparable sensitivity settings are selectable", () => {
  const data = load(inputs);
  const counts = { hb2186: 8, sb1346: 7, hb2185: 31, hb2155: 17, middle: 30, tod: 14, fees: 11, fees_documented: 0 };
  for (const row of data.choices) {
    assert.equal(row.sensitivity.length, counts[row.id]);
    const swings = row.sensitivity.map(t => Math.abs(t.high - t.low));
    assert.deepEqual(swings, [...swings].sort((a, b) => b - a));
    if (row.id === "hb2186" || row.id === "sb1346") {
      assert.equal(row.fitLots, row.id === "hb2186" ? 2259565 : 2184899);
      assert.equal(row.choice.sensitivity_measure?.same_as_headline, false);
      const valid = row.trials!.one_at_a_time.filter(t => t.forecast);
      assert.deepEqual(row.sensitivity.map(t => t.run).sort(), valid.map(t => t.run_id).sort());
      for (const t of row.sensitivity) {
        const source = valid.find(v => v.run_id === t.run)!;
        assert.deepEqual(t.range, source.forecast);
        assert.equal(t.low, row.trials!.published.p50);
        assert.equal(t.high, source.forecast!.p50);
      }
    } else {
      assert.equal(row.fitLots, undefined);
      for (const t of row.sensitivity) {
        assert.ok(row.choice.assumptions.some(a => a.label === t.label &&
          a.result_at_low === t.low && a.result_at_high === t.high));
      }
    }
  }
});

test("mismatched records, geography, baselines, scenario bounds and sensitivity bases fail closed", () => {
  const edits: Record<string, (f: typeof inputs) => void> = {
    "other state": f => { f.forecasts.state_abbr = "OH"; },
    "release": f => { f.history.fees.model_code_sha256 = "other"; },
    "mixed model": f => { f.forecasts.runs.current!.model_code_sha256 = "other"; },
    "bill identity": f => { f.forecasts.runs.hb2186!.run_id = "d424139f12b9"; },
    "PA table": f => { f.history.national.proposals.find(p => p.bill === "hb2186")!.q[1]!++; },
    "current law": f => { f.forecasts.choices[0]!.conditions.typical!.baseline_five_year.p50++; },
    "invalid downturn": f => { f.forecasts.choices[0]!.conditions.downturn!.five_year.p10 = -1; },
    "invalid expansion": f => { f.forecasts.choices[0]!.conditions.expansion!.baseline_five_year.p90 = NaN; },
    "baseline drift": f => { f.forecasts.choices[1]!.conditions.downturn!.baseline_five_year.p50++; },
    "capped expansion": f => { f.forecasts.choices.find(c => c.id === "hb2186")!.conditions.expansion!.five_year.p50++; },
    "expansion percentiles": f => {
      f.forecasts.choices.find(c => c.id === "hb2185")!.conditions.expansion!.five_year.quantiles!.p50!++;
    },
    "missing clock evidence": f => { f.research.effects.levers = f.research.effects.levers.filter(l => l.id !== "approval_clock"); },
    "alternate run": f => { f.exhibit.bills[0]!.one_at_a_time[0]!.delta!++; },
    "sensitivity basis": f => { f.forecasts.choices.find(c => c.id === "fees")!.sensitivity_measure!.p50++; },
    "sensitivity bound": f => { f.forecasts.choices.find(c => c.id === "middle")!.assumptions[0]!.result_at_low = -1; },
    "lot geography": f => { f.lots.id = "43"; },
    "per lot": f => { f.lots.bills.hb2186!.settings.official!.homes_per_lot!.max = 2; },
    "headline mismatch": f => { f.lots.bills.sb1346!.settings.official!.likely_built.homes.p50++; },
  };
  for (const [label, edit] of Object.entries(edits)) {
    const copy = structuredClone(inputs);
    edit(copy);
    assert.throws(() => load(copy), Error, label);
  }
});

test("query parameters select only supported choices, economies and the older bill alias", () => {
  for (const policy of options) {
    for (const economy of ECONOMIES) {
      assert.deepEqual(labSelection("?bill=" + policy + "&economy=" + economy), { policy, economy });
      assert.deepEqual(labSelection("?policy=" + policy + "&bill=middle&economy=" + economy), { policy, economy });
    }
  }
  for (const key of ["", "__proto__", "constructor", "toString", "fees ", "current", "HB2186", null]) {
    assert.equal(validPolicy(key), false);
    assert.deepEqual(labSelection("?policy=" + encodeURIComponent(String(key)) + "&economy=other"),
      { policy: "hb2186", economy: "typical" });
  }
  assert.deepEqual(labSelection(""), { policy: "hb2186", economy: "typical" });
});
