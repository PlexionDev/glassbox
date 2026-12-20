// SPDX-License-Identifier: Apache-2.0
/**
 * Summarize the national state and cutoff aggregates, with equal state and
 * volume weights, endpoint, geography, comparison and direction diagnostics.
 * Input contains no county records. Never fit or choose a forecasting rule here.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { summarize } from "./walk.mjs";

const prior = ["PA","NH","RI"];
const rules = ["p50","lastYear","mean3","mean5"];
const sum = (rows, fn) => rows.reduce((a,r) => a + fn(r),0);
const group = (rows,key) => [...new Set(rows.map(key))];
const round = value => Number(value.toFixed(6));
const percent = (a,b) => 100*a/b;

export function describe(rows) {
  const stats = summarize(rows);
  const states = group(rows,r => r.state);
  const byState = states.map(s => summarize(rows.filter(r => r.state === s)));
  const observed = sum(rows,r => r.actual);
  const modelVsLast = percent(sum(rows,r => r.p50-r.lastYear),observed);
  const out = {jurisdictions:states.length,n:rows.length,
    inside:stats.inside,below:stats.below,above:stats.above,
    inclusionPct:percent(stats.inside,rows.length),meanWidth:stats.meanWidth};
  for (const k of rules) {
    const low = rows.filter(r => r[k] < r.actual).length;
    const high = rows.filter(r => r[k] > r.actual).length;
    out[k] = {...stats[k], equalStateWapePct:sum(byState,s => s[k].wapePct)/byState.length,
      signedPct:percent(sum(rows,r => r[k]-r.actual),observed),low,high,tied:rows.length-low-high};
  }
  const less = byState.filter(s => s.p50.wapePct < s.lastYear.wapePct).length;
  const more = byState.filter(s => s.p50.wapePct > s.lastYear.wapePct).length;
  out.stateWapeVsLast = {less,more,tied:byState.length-less-more};
  out.trendMinusPersistencePctOfObserved = modelVsLast;
  assert.ok(Math.abs(out.p50.signedPct - out.lastYear.signedPct - modelVsLast) < 1e-9);
  return out;
}

export function checkArchiveRows({coverage,rows}) {
  const keys = Object.keys(coverage);
  assert.equal(keys.length,47);
  assert.equal(new Set(Object.values(coverage).map(c => c.fips)).size,47);
  assert.equal(rows.length,47*6);
  for (const k of keys) {
    const c = coverage[k];
    assert.ok(!["MI","MT","NC","WA"].includes(k) && !["26","30","37","53"].includes(c.fips));
    assert.equal(c.reference,c.retained+c.absent+c.incomplete);
    assert.ok(c.retained>0);
    assert.equal(c.intact,c.retained===c.reference && c.obsolete+c.residual===0);
    assert.deepEqual(rows.filter(r => r.state===k).map(r => r.cutoff),[2014,2015,2016,2017,2018,2019]);
  }
  for (const r of rows) {
    assert.ok(Number.isSafeInteger(r.actual) && r.actual>=0);
    assert.ok([r.p10,r.p90,...rules.map(k => r[k])].every(x => Number.isFinite(x) && x>=0));
    assert.ok(r.p10<=r.p50 && r.p50<=r.p90);
    assert.equal(r.inclusion,r.actual<r.p10 ? "below" : r.actual>r.p90 ? "above" : "inside");
  }
}

export function nationalReport(receipt, sample) {
  checkArchiveRows(receipt);
  const {coverage,rows} = receipt;
  const priorRows = rows.filter(r => prior.includes(r.state));
  assert.equal(priorRows.length,18);
  const discrepancies = [];
  for (const r of priorRows) {
    const ref = sample.rows.find(x => x.state === r.state && x.cutoff === r.cutoff);
    assert.ok(ref,"Missing sample reference");
    const changed = Object.keys(r).filter(k => (typeof r[k] === "number" ? round(r[k]) : r[k]) !== ref[k]);
    if (changed.length) discrepancies.push({state:r.state,cutoff:r.cutoff,changed});
  }
  const totals = {};
  const ids = Object.keys(coverage);
  for (const k of ["reference","retained","absent","incomplete","residual","obsolete"]) {
    totals[k] = sum(Object.values(coverage),c => c[k]);
  }
  const intact = ids.filter(k => coverage[k].intact).sort();
  const partial = ids.filter(k => !coverage[k].intact).sort();
  const counts = {eligibility:"Current Gazetteer code present once each year in 2000 to 2025",
    ...totals,intact,partial,prior,priorWindows:priorRows.length,discrepancies};
  const endpoints = rows.filter(r => [2014,2019].includes(r.cutoff));
  const states = rows.filter(r => r.state !== "DC");
  const allIntact = rows.filter(r => coverage[r.state].intact);
  const groups = {
    all:rows, endpoints, states, statesEndpoints:endpoints.filter(r => r.state !== "DC"),
    intact:allIntact, intactStates:allIntact.filter(r => r.state!=="DC"),
    intactEndpoints:endpoints.filter(r => coverage[r.state].intact),
    partial:rows.filter(r => !coverage[r.state].intact),
    prior:priorRows, beyondPrior:rows.filter(r => !prior.includes(r.state)),
    abovePersistence:rows.filter(r => r.actual>r.lastYear),
    belowPersistence:rows.filter(r => r.actual<r.lastYear),
    equalPersistence:rows.filter(r => r.actual===r.lastYear),
  };
  const summary = Object.fromEntries(Object.entries(groups).map(([k,g]) => [k,g.length ? describe(g) : null]));
  const byCutoff = Object.fromEntries(group(rows,r => r.cutoff).map(y =>
    [y,describe(rows.filter(r => r.cutoff === y))]));
  return JSON.parse(JSON.stringify({scope:receipt.scope, counts, summary, byCutoff},
    (_,v) => typeof v === "number" ? round(v) : v));
}

if (import.meta.main) {
  const windows = JSON.parse(readFileSync(process.argv[2]));
  const sample = JSON.parse(readFileSync(process.argv[3] ?? new URL("./evidence.json",import.meta.url)));
  console.log(JSON.stringify(nationalReport(windows,sample),null,2));
}
