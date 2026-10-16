// ADU hold-out guard (D-082, E-057): hold-out counties and final-test county-years never reach a fit.
import assert from "node:assert/strict";
import { test } from "node:test";
import { assertAduTuningRows, loadAduLock } from "../../cli/adu-lock.ts";

const lock = loadAduLock();

test("synthetic violations throw", () => {
  assert.equal(lock.counties.length, 21);
  for (const r of [{ county_name: lock.counties[0]!, year: 2022 }, { county_name: `${lock.counties[1]} County`, year: 2018 }, { county_name: "Los Angeles", year: 2024 }, { county_name: "Alameda", year: "2025" }]) {
    assert.throws(() => assertAduTuningRows([r], "synthetic", lock), /D-082/);
  }
});

test("production calibration rows pass", () => {
  const rows = [{ county_name: "Los Angeles", year: 2022 }, { county_name: "Alameda", year: 2023 }];
  assert.equal(assertAduTuningRows(rows, "production", lock), rows);
});
