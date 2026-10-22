// D-275 (A3): the fresh-case option without the ADU component (cli/fresh-no-adu.ts) is allowed only for its one use.
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { freshWithoutAdu, noAduStamp } from "../../cli/fresh-no-adu.ts";

const fresh = ["raleigh_missing_middle_2021", "grand_rapids_housing_now_2018"];
const base = { flag: true, asOf: true, caseId: fresh[0], freshIds: fresh, aduTableStatus: "truncated_current" };

test("off unless asked for", () => {
  assert.deepEqual(freshWithoutAdu({ ...base, flag: false }), { on: false, equivalenceTest: false });
});

test("on for a fresh as-of case whose California ADU table is truncated_current", () => {
  assert.deepEqual(freshWithoutAdu(base), { on: true, equivalenceTest: false });
  assert.deepEqual(freshWithoutAdu({ ...base, caseId: fresh[1] }), { on: true, equivalenceTest: false });
});

test("refuses a live run, a tuning case, and a table published before the cutoff (strict ADU rate is possible)", () => {
  assert.throws(() => freshWithoutAdu({ ...base, asOf: false }), /as-of retrocast/);
  assert.throws(() => freshWithoutAdu({ ...base, caseId: undefined }), /as-of retrocast/);
  assert.throws(() => freshWithoutAdu({ ...base, caseId: "mpls_2040_2019" }), /not a fresh case/);
  assert.throws(() => freshWithoutAdu({ ...base, aduTableStatus: "real_time" }), /truncated_current/);
  assert.throws(() => freshWithoutAdu({ ...base, aduTableStatus: undefined }), /missing/);
});

test("the equivalence test names one tuning case, never a fresh case, and is stamped", () => {
  const d = freshWithoutAdu({ ...base, caseId: "mpls_2040_2019", aduTableStatus: "real_time", equivalenceTest: "mpls_2040_2019" });
  assert.deepEqual(d, { on: true, equivalenceTest: true });
  assert.ok("equivalence_test" in noAduStamp(d));
  assert.throws(() => freshWithoutAdu({ ...base, equivalenceTest: fresh[0] }), /never a fresh case/);
  assert.throws(() => freshWithoutAdu({ ...base, caseId: "mpls_2040_2019", equivalenceTest: "austin_home_2023" }), /that run's case/);
  assert.ok(!("equivalence_test" in noAduStamp(freshWithoutAdu(base))));
  assert.equal(noAduStamp(freshWithoutAdu(base)).status, "omitted");
});
