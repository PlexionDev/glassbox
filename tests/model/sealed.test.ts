/** Sealed county-years (D-087): the TypeScript list is the same file as pipeline/sealed.py's, applied from the first sealed year. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { dropSealed, isSealed, nationalTotals, regionalTotals, sealedRules, stateTotals } from "../../cli/sealed.ts";

test("sealed rules: Wake/Durham 2021, Kent 2018, Spokane County 2022, Montana 2024", () => {
  const r = sealedRules();
  assert.deepEqual(Object.fromEntries(r.map((x) => [x.prefix, x.from])), { "37183": 2021, "37063": 2021, "26081": 2018, "53063": 2022, "30": 2024 });
  assert.ok(isSealed("26081", 2018, r) && !isSealed("26081", 2017, r));
  assert.ok(isSealed("30031", 2024, r) && !isSealed("30031", 2023, r));
  // Place ids (state + BPS id) are not county FIPS: only state-wide seals apply.
  assert.ok(!isSealed("37183", 2022, r, true) && isSealed("30123", 2024, r, true));
  const d = dropSealed([{ geoid: "37183", year: 2020 }, { geoid: "37183", year: 2021 }, { geoid: "42003", year: 2024 }], r);
  assert.equal(d.dropped, 1);
  assert.deepEqual(d.rows.map((x) => x.year), [2020, 2024]);
});

const cy = [
  { geoid: "26081", year: 2017, u: 1 }, { geoid: "26081", year: 2019, u: 1e9 }, { geoid: "26001", year: 2019, u: 3 },
  { geoid: "37183", year: 2020, u: 5 }, { geoid: "37183", year: 2021, u: 1e9 }, { geoid: "06001", year: 2019, u: 7 }, { geoid: "30031", year: 2024, u: 1e9 },
];

test("D-151: national, state and regional aggregates exclude sealed county-years by default", () => {
  const n = nationalTotals(cy, (r) => r.u);
  assert.deepEqual(Object.fromEntries(n.totals), { "2017": 1, "2019": 10, "2020": 5 });
  assert.equal(n.dropped, 3);
  assert.deepEqual(Object.fromEntries(stateTotals(cy, (r) => r.u).totals), { "26|2017": 1, "26|2019": 3, "37|2020": 5, "06|2019": 7 });
  const g = regionalTotals(cy, { "26": "midwest", "37": "south", "06": "west", "30": "west" }, (r) => r.u);
  assert.deepEqual(Object.fromEntries(g.totals), { "midwest|2017": 1, "midwest|2019": 3, "south|2020": 5, "west|2019": 7 });
});

test("D-151: opting out of the seal needs a reason and is logged", () => {
  assert.throws(() => nationalTotals(cy, (r) => r.u, { includeSealed: true }), /explicit reason/);
  const dir = mkdtempSync(join(tmpdir(), "seal-")), log = join(dir, "optouts.jsonl");
  const n = nationalTotals(cy, (r) => r.u, { includeSealed: true, reason: "test: reproduce a pre-D-087 file", logPath: log });
  assert.equal(n.dropped, 0);
  assert.ok(n.totals.get("2019")! > 1e9);
  const rec = JSON.parse(readFileSync(log, "utf8").trim().split("\n").at(-1)!);
  assert.equal(rec.what, "national aggregate");
  assert.ok(rec.reason.startsWith("test:"));
});
