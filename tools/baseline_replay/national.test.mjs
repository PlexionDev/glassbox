// SPDX-License-Identifier: Apache-2.0
/** Independent checks for the national trend replay. Archive checks run when
 * GLASSBOX_ARCHIVE names the original extracted archive. No network or tuning. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { load, panel, replay } from "./national.mjs";
import { checkArchiveRows, describe, nationalReport } from "./national_report.mjs";
import { simulate, score } from "./walk.mjs";

const read = name => JSON.parse(readFileSync(new URL("./"+name,import.meta.url)));
const receipt = read("national-windows.json");
const sample = read("evidence.json");

test("missing, duplicate, or restricted panels and residual codes cannot enter",() => {
  const copy = structuredClone(receipt);
  checkArchiveRows(copy);
  const sparse = {...copy,rows:copy.rows.slice(1)};
  assert.throws(() => checkArchiveRows(sparse));
  const duplicated = {...copy,rows:[copy.rows[0],...copy.rows.slice(0,-1)]};
  assert.throws(() => checkArchiveRows(duplicated));
  for (const fips of ["26","30","37","53"]) {
    copy.coverage.PA.fips=fips;
    assert.throws(() => checkArchiveRows(copy));
    assert.throws(() => panel({states:{ZZ:{coverage:{fips}}}},"ZZ"),/Excluded/);
  }
  const fake = {coverage:{fips:"42",retained:1},permits:Array(26).fill(["42000",2000,1])};
  assert.throws(() => panel({states:{PA:fake}},"PA"));
});

test("weighted and equal state estimates, sign, and inclusion have separate meanings",() => {
  const mock = (state,actual,x) => ({state,actual,p50:x,lastYear:actual+1,mean3:x,mean5:x,
    p10:x-2,p90:x+2,inclusion:actual<x-2 ? "below" : actual>x+2 ? "above" : "inside"});
  const s = describe([mock("X",10,15),mock("Y",90,81)]);
  assert.equal(s.p50.wapePct,14);
  assert.equal(s.p50.equalStateWapePct,30);
  assert.equal(s.p50.signedPct,-4);
  assert.equal(s.trendMinusPersistencePctOfObserved,-6);
  assert.deepEqual([s.p50.low,s.p50.high,s.inside,s.below,s.above],[1,1,0,1,1]);
});

test("original sample replicates to six decimals with the archive",() => {
  const {counts} = nationalReport(receipt,sample);
  assert.equal(counts.priorWindows,18);
  assert.deepEqual(counts.discrepancies,[]);
});

test("summary and predeclared subsets reconcile",() => {
  const report = nationalReport(receipt,sample);
  assert.deepEqual(report,read("national-summary.json"));
  const {counts,summary:s} = report;
  assert.equal(counts.reference,counts.retained+counts.absent+counts.incomplete);
  assert.equal(s.endpoints.n,94);
  assert.equal(s.states.n,46*6);
  assert.equal(s.intact.n+s.partial.n,s.all.n);
  assert.equal(s.prior.n+s.beyondPrior.n,s.all.n);
  assert.equal(s.abovePersistence.n+s.belowPersistence.n+(s.equalPersistence?.n??0),s.all.n);
  const rows = receipt.rows;
  const observed = rows.reduce((total,r) => total+r.actual,0);
  const abs = rows.reduce((total,r) => total+Math.abs(r.actual-r.p50),0);
  assert.ok(Math.abs(s.all.p50.wapePct-100*abs/observed)<1e-6);
  for (const group of Object.values(s).filter(Boolean)) {
    assert.equal(group.n,group.inside+group.below+group.above);
    assert.equal(group.n,group.p50.low+group.p50.high+group.p50.tied);
    assert.ok(Math.abs(group.p50.signedPct-group.lastYear.signedPct-group.trendMinusPersistencePctOfObserved)<2e-6);
  }
});

const archive = process.env.GLASSBOX_ARCHIVE;
test("every outcome and simple benchmark rebuilds from the filtered original", {skip:!archive},() => {
  const input = load(archive);
  // Both manifest wordings have already passed independent input validation.
  const {"MANIFEST.json":manifest, ...checks} = input.sha256;
  const {"MANIFEST.json":original, ...saved} = receipt.sha256;
  assert.match(manifest,/^[a-f0-9]{64}$/);
  assert.match(original,/^[a-f0-9]{64}$/);
  assert.deepEqual(checks,saved);
  for (const state of Object.keys(input.states)) {
    assert.deepEqual(input.states[state].coverage,receipt.coverage[state]);
    const data = panel(input,state);
    const yearSum = new Map();
    for (const {year,units} of data.permits) yearSum.set(year,(yearSum.get(year)??0)+units);
    const sumYears = (end,n) => Array.from({length:n},(_,i) => yearSum.get(end-i)).reduce((a,b) => a+b);
    assert.equal(yearSum.size,26);
    for (const row of receipt.rows.filter(r => r.state===state)) {
      assert.equal(row.actual,sumYears(row.cutoff+6,5));
      for (const [rule,n] of [["lastYear",1],["mean3",3],["mean5",5]]) {
        assert.ok(Math.abs(row[rule]-sumYears(row.cutoff,n)*5/n)<1e-7);
      }
    }
  }
  const actual = replay(input,"NH");
  assert.deepEqual(actual,receipt.rows.filter(r => r.state==="NH"));
  const d = panel(input,"DC");
  const forecast = simulate(d,"DC",2019);
  const changed = structuredClone(d);
  for (const r of changed.permits) if (r.year>=2020) r.units+=100;
  changed.rates.push({year:2020,pct:25});
  assert.deepEqual(simulate(changed,"DC",2019),forecast);
  const a = score(forecast,d.permits,d.geography);
  const b = score(forecast,changed.permits,changed.geography);
  assert.equal(b.actual-a.actual,500);
});
