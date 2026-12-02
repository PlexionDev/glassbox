/**
 * D-447 (Paul, 2026-12-01): rail stops come from the NTD Facility Inventory, stations with map coordinates only. Runs
 * offline on the committed samples (the pipeline's fixture mode builds rail_stops and rail_station_coverage from
 * data/sample/ntd_facility_rail_stations), then short Pennsylvania runs:
 *   1. as built: Pennsylvania's transit scenario shows figures again, with the address-only stations counted as left out;
 *   2. Pennsylvania's stations made address only (none with coordinates): the reason, null figures, never 0;
 *   3. Pennsylvania made a state with no rail station in the inventory: the behaviour from before the withdrawal (a zero is
 *      a zero, no reason line).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { RAIL_NOT_AVAILABLE, railAddressOnly } from "../../cli/withdrawn-inputs.ts";

type Range = { p10: number; p50: number; p90: number } | null;
type Tod = { scenario: string; not_available?: string; rail_stops?: string; limits?: string[]; station_area_homes: number | null;
  rail_station_coverage?: { stations: number; with_coordinates: number; address_only_left_out: number };
  increment_vs_baseline: { five_year_total: Range }; counties: { geoid: string; five_year_total: Range; not_available?: string }[] };

const root = mkdtempSync(join(tmpdir(), "ntd-rail-"));
test.after(() => rmSync(root, { recursive: true, force: true }));

function build(): string {
  const data = spawnSync("uv", ["run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", join(root, "data")], { encoding: "utf8" });
  assert.equal(data.status, 0, data.stderr);
  return join(root, "data", "processed");
}

/** A copy of the fixture tables with Pennsylvania's rail stops removed and its coverage row rewritten (or dropped). */
function variant(processed: string, name: string, pa: "address_only" | "address_only_bus" | "no_rail"): string {
  const dir = join(root, name);
  cpSync(processed, dir, { recursive: true });
  const py = `
import polars as pl, sys
d, mode = sys.argv[1], sys.argv[2]
r = pl.read_parquet(f"{d}/rail_stops.parquet")
r.filter(pl.col("state_fips") != "42").write_parquet(f"{d}/rail_stops.parquet", compression="snappy")
c = pl.read_parquet(f"{d}/rail_station_coverage.parquet")
c = c.filter(pl.col("state_fips") != "42") if mode == "no_rail" else c.with_columns(
    with_coordinates=pl.when(pl.col("state_fips") == "42").then(0).otherwise(pl.col("with_coordinates")),
    address_only=pl.when(pl.col("state_fips") == "42").then(pl.col("stations")).otherwise(pl.col("address_only")))
c.write_parquet(f"{d}/rail_station_coverage.parquet", compression="snappy")
if mode == "address_only_bus":  # frequent bus stops in Philadelphia: a bus-only figure exists but must not be shown
    b = pl.read_parquet(f"{d}/frequent_bus_stops.parquet")
    add = pl.DataFrame({"feed_id": [1, 1, 1], "ntd_id": ["30019"] * 3, "provider": ["test"] * 3, "state": ["PA"] * 3, "licence": ["test"] * 3,
                        "stop_id": ["a", "b", "c"], "stop_name": ["a", "b", "c"], "lat": [39.9526, 39.9600, 39.9700], "lon": [-75.1652, -75.1500, -75.1400],
                        "am_departures": [12, 12, 12], "pm_departures": [12, 12, 12], "service_date": ["20261001"] * 3}, schema=b.schema)
    pl.concat([b, add]).write_parquet(f"{d}/frequent_bus_stops.parquet", compression="snappy")
`;
  const r = spawnSync("uv", ["run", "--frozen", "python", "-c", py, dir, pa], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  return dir;
}

function tod(data: string, out: string): Tod {
  const r = spawnSync(process.execPath, ["cli/run.ts", "--state", "42", "--draws", "200", "--sensitivity", "skip", "--data-dir", data, "--out-dir", join(root, out)], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const run = JSON.parse(readFileSync(join(root, out, "run_42.json"), "utf8")) as { scenarios: Tod[] };
  return run.scenarios.find((s) => s.scenario === "tod_benchmark")!;
}

test("the rule: rail missing only when the inventory lists stations and none has coordinates (Colorado and Ohio in the samples)", () => {
  assert.equal(railAddressOnly({ stations: 78, withCoordinates: 0 }), true);
  assert.equal(railAddressOnly({ stations: 363, withCoordinates: 344 }), false, "Pennsylvania: a partial gap, figures kept");
  assert.equal(railAddressOnly(undefined), false, "no rail station listed: not missing");
  const rows = JSON.parse(readFileSync("data/sample/ntd_facility_rail_stations/xne5_rail_stations.json", "utf8")) as { state?: string; latitude?: string }[];
  for (const st of ["CO", "OH"]) {
    const mine = rows.filter((r) => r.state === st);
    assert.ok(mine.length > 0 && mine.every((r) => r.latitude === undefined), `${st}: stations listed, none with coordinates`);
  }
});

test("NTD rail stations: Pennsylvania shows transit figures; a state with stations by address only shows the reason; a state with no rail keeps a zero", { timeout: 300_000 }, () => {
  const processed = build();

  const pa = tod(processed, "pa");
  assert.equal(pa.not_available, undefined, "Pennsylvania has rail stops again: no reason line");
  assert.equal(pa.rail_stops, undefined);
  assert.ok(pa.increment_vs_baseline.five_year_total!.p50 > 0, "a transit figure above zero");
  assert.ok((pa.station_area_homes ?? 0) > 0);
  assert.ok(pa.counties.every((c) => c.five_year_total !== null && c.not_available === undefined), "every county has a figure");
  const cov = pa.rail_station_coverage!;
  assert.ok(cov.with_coordinates > 0 && cov.address_only_left_out > 0 && cov.stations === cov.with_coordinates + cov.address_only_left_out);
  assert.match(pa.limits![0]!, new RegExp(`^${cov.address_only_left_out} of this state's ${cov.stations} rail stations .* street address only`));
  assert.doesNotMatch(JSON.stringify(pa.limits), /[\u2013\u2014]|\b[DER]-\d/, "plain words: no dashes, no codes");

  const none = tod(variant(processed, "address-only", "address_only"), "pa-address-only");
  assert.equal(none.not_available, RAIL_NOT_AVAILABLE);
  assert.equal(none.rail_stops, "missing");
  assert.equal(none.increment_vs_baseline.five_year_total, null, "no figure, no range, no 0");
  assert.equal(none.station_area_homes, null);
  assert.ok(none.counties.every((c) => c.five_year_total === null && c.not_available === RAIL_NOT_AVAILABLE));
  const line = none.limits![0]!;
  assert.ok(line.startsWith(RAIL_NOT_AVAILABLE) && /street address only/.test(line), line);

  // D-448: Paul's ruling covers any state in Pennsylvania's position: with frequent bus stops present, still no figure
  const bus = tod(variant(processed, "address-only-bus", "address_only_bus"), "pa-address-only-bus");
  assert.equal(bus.not_available, RAIL_NOT_AVAILABLE, "no bus-only figure in a state whose rail stops are all missing");
  assert.equal(bus.increment_vs_baseline.five_year_total, null);
  assert.equal(bus.station_area_homes, null);
  assert.ok(bus.counties.every((c) => c.five_year_total === null && c.not_available === RAIL_NOT_AVAILABLE));

  const noRail = tod(variant(processed, "no-rail", "no_rail"), "pa-no-rail");
  assert.equal(noRail.not_available, undefined, "no rail system: the behaviour from before the withdrawal, no reason line");
  assert.equal(noRail.rail_station_coverage, undefined);
  assert.deepEqual([noRail.increment_vs_baseline.five_year_total!.p10, noRail.increment_vs_baseline.five_year_total!.p90], [0, 0], "no bus or rail stop: a zero is a zero");
});
