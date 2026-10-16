/** County types for baseline range widths (E-036, D-072): one rule for production runs, as-of runs and the refit
 *  back-test — the same homes and land give the same type whichever path reads them. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse } from "yaml";
import { COUNTY_TYPE_THRESHOLDS, countyTypeLookup, type AssumptionFile } from "../../model/index.ts";

test("county-type thresholds equal eligibility.yaml's density classes", () => {
  const elig = parse(readFileSync("assumptions/eligibility.yaml", "utf8")) as AssumptionFile;
  const v = (id: string) => elig.parameters.find((p) => p.id === id)!.value;
  assert.equal(COUNTY_TYPE_THRESHOLDS.suburbanFrom, v("density_suburban_from"));
  assert.equal(COUNTY_TYPE_THRESHOLDS.urbanFrom, v("density_urban_from"));
});

test("production (ACS + land maps) and harness (homes-and-land table) give the same type for the same inputs", () => {
  const counties = [
    { geoid: "42003", hu: 589681, land: 730.1 }, { geoid: "42001", hu: 30000, land: 518 }, { geoid: "42005", hu: 10000, land: 650 },
    { geoid: "09110", hu: 75 * 400, land: 400 }, { geoid: "09120", hu: 750 * 10, land: 10 }, { geoid: "41000", hu: 0, land: 0 },
  ];
  // Production path: ACS homes and the land table, typed over every county either one holds.
  const acs = new Map(counties.map((c) => [c.geoid, c.hu]));
  const land = new Map(counties.map((c) => [c.geoid, c.land]));
  const production = countyTypeLookup([...new Set([...acs.keys(), ...land.keys()])].map((g) => ({ geoid: g, housingUnits: acs.get(g) ?? 0, landSqmi: land.get(g) ?? 0 })));
  // Harness path: the as-of build's county_housing_units rows, strict.
  const harness = countyTypeLookup(counties.map((c) => ({ geoid: c.geoid, housingUnits: c.hu, landSqmi: c.land })), true);
  for (const c of counties) assert.equal(harness(c.geoid), production(c.geoid), c.geoid);
  assert.deepEqual(counties.map((c) => production(c.geoid)), ["urban", "rural", "rural", "suburban", "urban", "rural"]); // thresholds inclusive
  assert.equal(production("99999"), "rural"); // production: no row ⇒ rural (as before)
  assert.throws(() => harness("99999"), /no homes-and-land row/); // harness: no row ⇒ error, never a silent rural
});

// On a real as-of build (skipped when none is present): every county of the as-of ACS gets the type production code
// would give it from the same folder's ACS and land tables.
const ASOF = "data/asof/smoke_pittsburgh_2016";
test("as-of build: harness types equal production types for the same inputs and as-of date", { skip: !existsSync(`${ASOF}/county_housing_units.parquet`) }, async () => {
  const read = async <T>(t: string, cols: string[]) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${ASOF}/${t}.parquet`), columns: cols })) as unknown as T[];
  const acsRows = await read<{ geoid: string; summary_level: string; housing_units: number | null }>("acs5_housing", ["geoid", "summary_level", "housing_units"]);
  const acs = new Map(acsRows.map((r) => [r.geoid, r.housing_units ?? 0]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const production = countyTypeLookup([...new Set([...acs.keys(), ...land.keys()])].map((g) => ({ geoid: g, housingUnits: acs.get(g) ?? 0, landSqmi: land.get(g) ?? 0 })));
  const harness = countyTypeLookup((await read<{ geoid: string; housing_units: number; land_sqmi: number }>("county_housing_units", ["geoid", "housing_units", "land_sqmi"]))
    .map((r) => ({ geoid: r.geoid, housingUnits: r.housing_units, landSqmi: r.land_sqmi })), true);
  const counties = acsRows.filter((r) => r.summary_level === "050").map((r) => r.geoid);
  assert.ok(counties.length > 100);
  const differ = counties.filter((g) => harness(g) !== production(g));
  assert.deepEqual(differ, []);
});
