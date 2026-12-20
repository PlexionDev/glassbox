// SPDX-License-Identifier: Apache-2.0
/**
 * One sequential worker. Apply the existing walk.mjs frozen trend calculation to
 * balanced panels in the original archive, and retain only jurisdiction totals.
 * See national-design.md. No production range pool, law, or policy outcome fits.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { simulate, score } from "./walk.mjs";

const origins = [2014,2015,2016,2017,2018,2019];
const sha = name => createHash("sha256").update(readFileSync(name)).digest("hex");
const pins = {
  "assumptions/baseline.yaml":"b46d5bdc7f043f3ceace4e0318903e5b644207b3ca0bb6e4de277403ae48275f",
  "assumptions/scenarios.yaml":"45d79b17cffd4a18cec03d9c0fe5bc471bc1b970520e5cf71eacd0121947a656"
};

export function load(root) {
  for (const [name, hash] of Object.entries(pins)) assert.equal(sha(name),hash,"Changed " + name);
  const adapter = fileURLToPath(new URL("./national_inputs.py",import.meta.url));
  const input = execFileSync(process.env.GLASSBOX_PYTHON || "python3",["-B",adapter,resolve(root)],{
    maxBuffer:8*1024*1024, encoding:"utf8", env:{...process.env,POLARS_MAX_THREADS:"1"}
  });
  const {states,rates,sha256} = JSON.parse(input);
  assert.equal(Object.keys(states).length,47);
  return {states,rates,sha256:{...sha256,...pins}};
}

export function panel(input,state) {
  assert.ok(!["MI","MT","WA","NC"].includes(state),"Excluded state");
  const {coverage, permits} = input.states[state];
  const {fips,retained} = coverage;
  assert.ok(!["26","30","37","53"].includes(fips),"Excluded geography");
  assert.equal(permits.length,retained*26);
  assert.ok(permits.every(([key]) => key.startsWith(fips) && !key.endsWith("000")));
  return {permits:permits.map(([geoid,year,units]) => ({geoid,year,units})),
    rates:input.rates,geography:[fips,retained]};
}

export function replay(input,state) {
  const data = panel(input,state);
  const forecasts = origins.map(y => simulate(data,state,y));
  return forecasts.map(f => {
    const {state,cutoff,p10,p50,p90,actual,inclusion,lastYear,mean3,mean5} =
      score(f,data.permits,data.geography);
    return {state,cutoff,p10,p50,p90,actual,inclusion,lastYear,mean3,mean5};
  });
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  if (args[0] === "--archive") args.shift();
  assert.equal(args.length,1,"Expected --archive PATH to the extracted Glassbox replication archive");
  const input = load(args[0]);
  const coverage = {};
  const rows = [];
  for (const [state,entry] of Object.entries(input.states)) {
    coverage[state] = entry.coverage;
    rows.push(...replay(input,state));
    process.stderr.write(state + " completed\n");
  }
  const output = {scope:"Revised-history diagnostic. Retained counties only. No range calibration or law adjustments.",
    model:"f8f9e6babeabb1b4",draws:5000,seed:20261014,coverage,rows,sha256:input.sha256};
  console.log(JSON.stringify(output));
}
