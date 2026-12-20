// SPDX-License-Identifier: Apache-2.0
/**
 * Walk the freeze-6 trend calculation through earlier permit and rate histories.
 * Only the current-year parity check has access to production calibration inputs.
 * Run from a fixture-built Glassbox root. See design.md for scope and estimands.
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const path = name => pathToFileURL(resolve(name)).href;
const bytes = name => readFileSync(name);
const json = name => JSON.parse(bytes(name));
const sha = data => createHash("sha256").update(data).digest("hex");
const total = values => values.reduce((a,b) => a+b, 0);
const years = (start,end) => Array.from({length:end-start+1}, (_,i) => start+i);
const states = {PA:["42",67], NH:["33",10], RI:["44",5]};
const code = "f8f9e6babeabb1b4";
const first = 2000, last = 2025;
const model = name => import(path("model/src/" + name + ".ts"));
const require = createRequire(resolve("package.json"));
const { parse } = require("yaml");
const { asyncBufferFromFile, parquetReadObjects } = await import(path(require.resolve("hyparquet")));
const { alignCounties, estimatePersistence, runBaseline } = await model("baseline");
const { conditionMultipliers, applyConditions } = await model("conditions");
const { param } = await model("assumptions");
const { drawParameters, get } = await model("params");
const { quantiles } = await model("stats");

const base = parse(bytes("assumptions/baseline.yaml").toString());
const scenarios = parse(bytes("assumptions/scenarios.yaml").toString());
const v = id => param(base,id).value;
const fit = v("fit_window_years"), start = v("start_level_years"), horizon = v("horizon_years");
const offset = v("horizon_start_year") - last;
const draws = v("draws"), seed = v("seed");
const scratch = process.env.GLASSBOX_REHEARSAL;
const processed = scratch ? resolve(scratch,"data/processed") : "data/processed";
assert.deepEqual([fit,start,offset,horizon,draws,seed],[15,3,2,5,5000,20261014]);
assert.equal(v("range_model_d336"),0);
assert.equal(v("range_model_e200"),0);
const src = readdirSync("model/src").filter(f => f.endsWith(".ts")).sort();
const fullHash = sha(Buffer.concat(src.map(f => bytes("model/src/" + f))));
assert.equal(fullHash.slice(0,16),code,"Different model version");
assert.deepEqual(json("validation/no_inspection.json").states, [], "Review access restrictions first");
const hashes = {};
for (const name of ["assumptions/baseline.yaml","assumptions/scenarios.yaml","cli/run.ts"]) {
  hashes[name] = sha(bytes(name));
}
async function read(table, columns) {
  const book = json(processed + "/provenance.json");
  assert.equal(book.mode, "fixtures", "Run only on the offline fixture build");
  const file = processed + "/" + table + ".parquet";
  const source = book.sources.find(r => r.table === table);
  assert.ok(source?.files?.length && source.files.every(f => f.fixture), "Expected fixture table " + table);
  const key = "data/processed/" + table + ".parquet";
  hashes[key] = sha(bytes(file));
  assert.equal(hashes[key],source.output_sha256,key);
  return parquetReadObjects({file:await asyncBufferFromFile(file), columns});
}

// Inspect geography keys alone before opening the permit count column. A different
// build (including any state with a named seal) requires separate access review.
export function checkFixtureStates(keys) {
  const allowedFixture = ["06","09","12","24","33","41","42","44"];
  assert.ok(keys.length && keys.every(k => allowedFixture.includes(k)), "Unreviewed permit geography");
  assert.ok(Object.values(states).every(([k]) => keys.includes(k)), "Missing study geography");
}

export async function histories() {
  const keys = await read("permits_county_annual",["state_fips"]);
  checkFixtureStates(keys.map(r => r.state_fips));
  const permits = await read("permits_county_annual",["state_fips","geoid","year","units_total"]);
  const rates = await read("treasury_yields_annual",["year","partial_year","ust_10y_pct"]);
  return {
    permits: permits.filter(r => Object.values(states).some(([id]) => id === r.state_fips))
      .map(r => ({geoid:r.geoid, year:Number(r.year), units:r.units_total == null ? null : Number(r.units_total)})),
    rates: rates.filter(r => !r.partial_year && r.ust_10y_pct != null)
      .map(r => ({year:Number(r.year), pct:Number(r.ust_10y_pct)}))
  };
}

// Refuse to shrink a comparison panel on account of missing reporting.
function panel(rows, state, from, through, geography) {
  // The national diagnostic passes one reviewed state and its stable county count.
  const [id,n] = geography ?? states[state];
  assert.ok(/^\d{2}$/.test(id) && !["26","30","37","53"].includes(id), "Unapproved geography");
  const subset = rows.filter(r => r.geoid.startsWith(id) && r.year >= from && r.year <= through);
  const ids = [...new Set(subset.map(r => r.geoid))].sort();
  assert.equal(ids.length, n, "Unexpected county count");
  const seen = new Set();
  for (const r of subset) {
    const key = r.geoid + "/" + r.year;
    assert.ok(/^\d{5}$/.test(r.geoid) && Number.isInteger(r.year), "Bad county or year");
    assert.ok(Number.isSafeInteger(r.units) && r.units >= 0, "Missing or invalid permits");
    assert.ok(!seen.has(key), "Duplicate permit row");
    seen.add(key);
  }
  assert.equal(seen.size,n*(through-from+1),"Incomplete county panel");
  return {ids,subset};
}

const p = drawParameters([scenarios], ["share_penciling_now","yield_dispersion",
  "risk_premium_small_builder","rate_passthrough"], draws, seed);

// Discard all later years before fitting or generating any benchmarks.
export function simulate(data, state, cutoff, rangeErrors) {
  assert.ok(Number.isInteger(cutoff) && cutoff >= first+fit-1 && cutoff <= last);
  assert.ok(!rangeErrors || cutoff === last, "Contemporary pool refused in historical run");
  const {ids,subset} = panel(data.permits,state,cutoff-fit+1,cutoff,data.geography);
  const {input,excluded} = alignCounties(subset.map(r => ({...r,name:r.geoid})),fit);
  assert.deepEqual(excluded,[]);
  assert.deepEqual(input.years,years(cutoff-fit+1,cutoff));
  const rates = data.rates.filter(r => r.year > cutoff-start && r.year <= cutoff)
    .sort((a,b) => a.year-b.year);
  assert.deepEqual(rates.map(r => r.year),years(cutoff-start+1,cutoff),"Incomplete rate window");
  assert.ok(rates.every(r => Number.isFinite(r.pct)));

  // Mirrors cli/run.ts runBase for the typical economy. No jobs, credit or stress shocks.
  const {rho} = estimatePersistence(input,fit);
  const hw = v("mean_reversion_halfwidth");
  const damping = param(base,"trend_damping");
  const raw = runBaseline(input,{
    horizonYears:horizon, firstReportYear:cutoff+offset, fitWindowYears:fit,
    startLevelYears:start, trendDamping:{value:damping.value,distribution:damping.distribution},
    shockCapLog:v("shock_cap_log"), draws, seed, centre:"mean",
    persistence:{value:rho,distribution:{type:"uniform",min:Math.max(0,rho-hw),max:Math.min(1,rho+hw)}},
    anchor:{weight:v("anchor_weight"),poolingK:v("anchor_pooling_k")},
    rangeErrors, rangeIndependence:v("range_independence")
  },{keepCountyYearDraws:true});
  assert.deepEqual(raw.bridgeYears,[cutoff+1]);
  assert.deepEqual(raw.years,years(cutoff+2,cutoff+6));
  const mult = conditionMultipliers({
    treasuryStart:total(rates.map(r => r.pct))/start/100,
    treasuryPath:Array(horizon).fill(rates.at(-1).pct/100+v("treasury_10y_shift_pp")/100),
    costToValueDrift:v("cost_to_value_drift_pct")/100,
    yearsToFirstReport:offset+(start-1)/2
  },{shareNow:get(p,"share_penciling_now"),sigma:get(p,"yield_dispersion"),
    premium:get(p,"risk_premium_small_builder"),passThrough:get(p,"rate_passthrough")});
  const result = applyConditions(raw,mult);
  const {p10,p50,p90} = result.state.total;
  assert.ok(0 <= p10 && p10 <= p50 && p50 <= p90 && Number.isFinite(p90));
  const trailing = n => total(input.counties.map(c => total(c.units.slice(-n)))) / n * horizon;
  return {state,cutoff,ids, fitYears:raw.fitYears, bridge:raw.bridgeYears[0], reported:raw.years,
    rho,treasury10yPct:rates.at(-1).pct, p10,p50,p90, lastYear:trailing(1), mean3:trailing(3),
    mean5:trailing(5), quantiles:quantiles(result.stateTotalDraws)};
}

export function score(forecast,permits,geography) {
  const {ids,quantiles:unused,...row} = forecast;
  const {subset,ids:actualIds} = panel(permits,row.state,row.reported[0],row.reported.at(-1),geography);
  assert.deepEqual(actualIds,ids,"Target counties differ from training counties");
  const actual = total(subset.map(r => r.units));
  return {...row, actual, inclusion:actual < row.p10 ? "below" : actual > row.p90 ? "above" : "inside"};
}

export function summarize(rows) {
  const n = rows.length;
  const observed = total(rows.map(r => r.actual));
  assert.ok(n && observed>0);
  const metrics = field => {
    const errors = rows.map(r => r[field]-r.actual);
    const absolute = total(errors.map(Math.abs));
    return {mae:absolute/n, bias:total(errors)/n, wapePct:100*absolute/observed};
  };
  const count = x => rows.filter(r => r.inclusion === x).length;
  return {n, inside:count("inside"), below:count("below"), above:count("above"),
    meanWidth:total(rows.map(r => r.p90-r.p10))/n,
    p50:metrics("p50"), lastYear:metrics("lastYear"), mean3:metrics("mean3"), mean5:metrics("mean5")};
}

// Separate, unscored wiring check, using current ACS, land and range inputs only here.
async function parity(data) {
  const acs = await read("acs5_housing",["geoid","housing_units"]);
  const land = await read("county_land_area",["geoid","land_sqmi"]);
  const landSqMiles = new Map(land.map(r => [r.geoid,Number(r.land_sqmi)]));
  const {countyTypeLookup} = await model("eligibility");
  const type = countyTypeLookup(acs.filter(r => /^(42|33)/.test(r.geoid)).map(r => ({
    geoid:r.geoid, housingUnits:Number(r.housing_units), landSqmi:landSqMiles.get(r.geoid)
  })),true);
  const pool = "validation/baseline_range_errors.json";
  hashes[pool] = sha(bytes(pool));
  const errors = Object.fromEntries(Object.entries(json(pool).by_type)
    .map(([name,r]) => [name,Float64Array.from(r.errors)]));
  const checks = {};
  for (const state of ["PA","NH"]) {
    const dir = scratch ? resolve(scratch,state.toLowerCase()) : "outputs";
    const cli = json(dir + "/run_"+states[state][0]+".json");
    assert.equal(cli.reproduce.model_code_sha256,code);
    const trend = state === "NH" ? cli.baseline_laws.trend : cli.baseline;
    const result = simulate(data,state,last,g => errors[type(g)]);
    const rounded = Object.fromEntries(Object.entries(result.quantiles).map(([k,v]) => [k,Math.round(v)]));
    assert.deepEqual(result.reported,cli.forecast_years);
    assert.equal(Object.keys(rounded).length,19);
    assert.deepEqual(rounded,trend.five_year_total.quantiles,"Unmatched CLI trend for " + state);
    checks[state] = {offlineRun:cli.run_id, years:result.reported, matchingQuantiles:19,
      trendBeforeLaws:[rounded.p10,rounded.p50,rounded.p90]};
  }
  return checks;
}

export async function run() {
  const data = await histories();
  const cutoffs = years(first+fit-1,last-offset-horizon+1);
  const forecasts = Object.keys(states).flatMap(s => cutoffs.map(y => simulate(data,s,y)));
  const rows = forecasts.map(f => score(f,data.permits));
  const primary = rows.filter(r => r.state !== "RI");
  const summary = {
    PA_NH:summarize(primary),
    PA_NH_endpoints:summarize(primary.filter(r => r.cutoff===cutoffs[0] || r.cutoff===cutoffs.at(-1))),
    ...Object.fromEntries(Object.keys(states).map(s => [s,summarize(rows.filter(r => r.state===s))]))
  };
  const current = await parity(data);
  return {scope:"Retrospective trend core only. Frozen later-informed settings. No E-036 or law adjustments in historical runs.",
    modelSha256:fullHash, draws,seed,countyCounts:Object.fromEntries(Object.entries(states).map(([s,x]) => [s,x[1]])),
    summary,rows,currentParityOnly:current,sha256:hashes};
}

if (import.meta.main) {
  const out = await run();
  console.log(JSON.stringify(out,(_,v) => typeof v==="number" ? Number(v.toFixed(6)) : v,2));
}
