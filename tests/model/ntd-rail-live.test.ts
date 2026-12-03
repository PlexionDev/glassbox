/**
 * D-448 (Paul's ruling of 2026-11-30, "Pennsylvania and any state in the same position"): Colorado and Ohio have rail
 * stations in the NTD Facility Inventory but none with map coordinates, so their transit benchmark shows the reason and
 * null figures, with no bus-only figure, at the state, in every county and in every district. Runs on the live tables
 * only (data/processed built by make data-live, with rail_station_coverage); skipped, said aloud, otherwise.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { RAIL_NOT_AVAILABLE } from "../../cli/withdrawn-inputs.ts";

const DATA = "data/processed";
const live = existsSync(`${DATA}/rail_station_coverage.parquet`) && existsSync(`${DATA}/provenance.json`)
  && (JSON.parse(readFileSync(`${DATA}/provenance.json`, "utf8")) as { mode?: string }).mode !== "fixtures";
const root = mkdtempSync(join(tmpdir(), "ntd-rail-live-"));
test.after(() => rmSync(root, { recursive: true, force: true }));

type Range = { p10: number; p50: number; p90: number } | null;
type Run = { scenarios: { scenario: string; not_available?: string; station_area_homes: number | null; limits?: string[];
  increment_vs_baseline: { five_year_total: Range }; counties: { five_year_total: Range; not_available?: string }[] }[];
  district_increments?: { lower?: { homes_added_five_year: Record<string, { homes_added_five_year: Range; not_available?: string }> }[] } };

for (const [fips, name] of [["08", "Colorado"], ["39", "Ohio"]] as const) {
  test(`${name}: rail stations by address only, so no transit figure anywhere`, { skip: live ? false : "live tables not built here (make data-live)", timeout: 300_000 }, () => {
    const r = spawnSync(process.execPath, ["cli/run.ts", "--state", fips, "--draws", "200", "--sensitivity", "skip", "--out-dir", join(root, fips)], { encoding: "utf8" });
    assert.equal(r.status, 0, r.stderr);
    const run = JSON.parse(readFileSync(join(root, fips, `run_${fips}.json`), "utf8")) as Run;
    const tod = run.scenarios.find((s) => s.scenario === "tod_benchmark")!;
    assert.equal(tod.not_available, RAIL_NOT_AVAILABLE);
    assert.equal(tod.increment_vs_baseline.five_year_total, null);
    assert.equal(tod.station_area_homes, null);
    assert.ok(tod.counties.length > 0 && tod.counties.every((c) => c.five_year_total === null && c.not_available === RAIL_NOT_AVAILABLE));
    assert.ok(tod.limits![0]!.startsWith(RAIL_NOT_AVAILABLE));
    for (const d of run.district_increments?.lower ?? []) assert.equal(d.homes_added_five_year.tod_benchmark?.homes_added_five_year ?? null, null);
  });
}
