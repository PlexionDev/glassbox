// SPDX-License-Identifier: Apache-2.0
// Verify the offline replay against raw BPS fields, cutoff mutations and saved output.
// The caller loads the repository's network blocker. See README.md.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { checkFixtureStates, histories, run, simulate, score, summarize } from "./walk.mjs";

const saved = JSON.parse(readFileSync(new URL("evidence.json",import.meta.url)));
const data = await histories();

test("only demo and sensitivity counties enter the panel and unexpected geography fails closed",() => {
  const active = [...new Set(data.permits.map(r => r.geoid.slice(0,2)))].sort();
  assert.deepEqual(active,["33","42","44"]);
  for (const key of ["26","30","37","53","99"]) {
    assert.throws(() => checkFixtureStates([...active,key]),/Unreviewed permit geography/);
  }
});

test("every PA, NH and RI county total agrees with the raw imputed BPS columns",() => {
  const raw = new Map();
  for (let year = 2000; year <= 2025; year++) {
    const file = "data/sample/census_bps_county/co"+year+"a.txt";
    for (const line of readFileSync(file,"utf8").split(/\r?\n/)) {
      if (!/^\d{4},(42|33|44),/.test(line)) continue;
      // Only these fixtures have been checked for a simple 30-field layout.
      const columns = line.split(",");
      assert.equal(columns.length,30);
      assert.equal(Number(columns[0]),year);
      const key = columns[1]+columns[2]+"/"+year;
      assert.ok(!raw.has(key));
      const units = [7,10,13,16].map(i => {
        assert.match(columns[i].trim(),/^\d+$/);
        return Number(columns[i]);
      });
      raw.set(key,units.reduce((a,b) => a+b));
    }
  }
  assert.equal(raw.size,82*26);
  for (const r of data.permits) {
    const key = r.geoid+"/"+r.year;
    assert.equal(r.units,raw.get(key),key);
    raw.delete(key);
  }
  assert.equal(raw.size,0);
});

test("bridge and future observations can change the score but never the forecast",() => {
  const a = simulate(data,"NH",2019);
  assert.deepEqual(a.fitYears,[2005,2019]);
  assert.equal(a.bridge,2020);
  assert.deepEqual(a.reported,[2021,2022,2023,2024,2025]);
  const changed = structuredClone(data);
  for (const r of changed.permits) if (r.year>2019) r.units += 100;
  for (const r of changed.rates) if (r.year>2019) r.pct += 10;
  assert.deepEqual(simulate(changed,"NH",2019),a);
  assert.equal(score(a,changed.permits).actual-score(a,data.permits).actual,5*10*100);
  const annual = year => data.permits.filter(r => r.geoid.startsWith("33") && r.year === year)
    .reduce((t,r) => t+r.units,0);
  assert.equal(a.lastYear,5*annual(2019));
  assert.equal(a.mean3,(annual(2019)+annual(2018)+annual(2017))/3*5);
  assert.equal(a.mean5,[2015,2016,2017,2018,2019].map(annual).reduce((x,y)=>x+y));
  const missing = data.permits.filter(r => r.year!==2021);
  assert.throws(() => score(a,missing),/Incomplete county/);
});

test("refuse calibration leakage, duplicate permits, missing observations and rate gaps",() => {
  assert.throws(() => simulate(data,"NH",2019,()=>[]),/pool refused/);
  const row = data.permits.find(r => r.geoid.startsWith("33") && r.year===2018);
  const duplicate = [...data.permits,row];
  assert.throws(() => simulate({...data,permits:duplicate},"NH",2019),/Duplicate/);
  const missing = data.permits.filter(r => r!==row);
  assert.throws(() => simulate({...data,permits:missing},"NH",2019),/Incomplete county/);
  const rates = data.rates.filter(r => r.year!==2019);
  assert.throws(() => simulate({...data,rates},"NH",2019),/rate window/);
});

test("signed error and aggregate WAPE use the intended denominators",() => {
  const mock = (actual,x) => ({actual,p50:x,lastYear:x,mean3:x,mean5:x,
    p10:x-10,p90:x+10,inclusion:"inside"});
  const s = summarize([mock(20,30),mock(80,74)]);
  assert.deepEqual(s.p50,{mae:8,bias:2,wapePct:16});
  assert.equal(s.meanWidth,20);
});

test("all historical forecasts, metrics and both contemporary parity checks repeat",async () => {
  const result = await run();
  assert.equal(result.rows.length,18);
  assert.equal(result.summary.PA_NH.n,12);
  assert.equal(result.summary.PA_NH_endpoints.n,4);
  // Build-specific CLI run identifiers and physical Parquet checksums can vary.
  for (const key of ["rows","summary"]) {
    assert.deepEqual(JSON.parse(JSON.stringify(result[key],(_,v) =>
      typeof v==="number" ? Number(v.toFixed(6)) : v)),saved[key]);
  }
  for (const state of ["PA","NH"]) {
    const c = result.currentParityOnly[state];
    assert.equal(c.matchingQuantiles,19);
    assert.deepEqual(c.trendBeforeLaws,saved.currentParityOnly[state].trendBeforeLaws);
  }
});
