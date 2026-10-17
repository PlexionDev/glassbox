/** Sealed county-years (D-087): the TypeScript list is the same file as pipeline/sealed.py's, applied from the first sealed year. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { dropSealed, isSealed, sealedRules } from "../../cli/sealed.ts";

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
