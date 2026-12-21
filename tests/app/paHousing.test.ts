import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { paCounty, paDisplay, paRows, paSources, type PaMetric } from "../../app/lib/paHousing.ts";

const fields = Object.keys(paSources) as PaMetric[];
const counties = Array.from({ length: 67 }, (_, i) => String(42001 + 2 * i));

test("PA has a statewide estimate and 67 complete county observations", () => {
  assert.deepEqual(Object.keys(paRows), ["42", ...counties]);
  assert.equal(fields.length, 7);
  for (const row of Object.values(paRows)) {
    assert.deepEqual(Object.keys(row), fields);
    for (const metric of fields) {
      assert.equal(row[metric].length, 2);
      assert.ok(row[metric].every(n => Number.isFinite(n) && n >= 0));
    }
    assert.ok(row.rentShare[0] <= 100);
    assert.ok(row.severe[0] <= row.renters[0]);
  }
  for (const metric of ["renters", "severe"] as const) {
    assert.equal(counties.reduce((sum, id) => sum + paCounty(id)![metric][0], 0), paRows["42"]![metric][0]);
  }
  for (const invalid of ["42", "42002", "42001x", "43001", "constructor", ""]) assert.equal(paCounty(invalid), undefined);
});

test("Butler, Allegheny and statewide values retain Census units and margins", () => {
  const butler = paCounty("42019")!;
  assert.deepEqual(paDisplay("rent", butler.rent), ["$1,041", "$35"]);
  assert.deepEqual(paDisplay("rentShare", butler.rentShare), ["26.4%", "1.1 pts"]);
  assert.deepEqual(paDisplay("severe", butler.severe), ["3,761", "422"]);
  assert.deepEqual(paCounty("42003")!.rent, [1153, 10]);
  assert.deepEqual(paRows["42"]!.rent, [1209, 5]);
  assert.deepEqual(paRows["42"]!.income, [77971, 342]);
});

const folder = process.env.PA_ACS_DIR;
if (folder) test("reproduce Pennsylvania observations from the seven Census summary files", () => {
  for (const field of fields) {
    const source = paSources[field];
    const file: Buffer = readFileSync(join(folder, basename(source.url)));
    assert.equal(createHash("sha256").update(file).digest("hex"), source.sha256, field);
    const text = file.toString("utf8");
    const header = text.slice(0, text.indexOf("\n")).trim().split("|");
    assert.equal(header[0], "GEO_ID");
    const indices = source.columns.map(column => header.indexOf(column));
    assert.ok(indices.every(index => index > 0));
    const seen = new Set<string>();
    for (const match of text.matchAll(/^(?:0400000US42|0500000US42\d{3})\|[^\r\n]+/gm)) {
      const cells = match[0].split("|");
      const code = cells[0]!.split("US")[1]!;
      assert.ok(!seen.has(code));
      seen.add(code);
      const pair = indices.map(index => {
        assert.ok(cells[index]?.trim());
        return Number(cells[index]);
      });
      assert.deepEqual(pair, paRows[code]![field], code + " " + field);
    }
    assert.deepEqual(seen, new Set(Object.keys(paRows)));
  }
});
