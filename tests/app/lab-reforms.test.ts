import assert from "node:assert/strict";
import { test } from "node:test";
import { compareChanges, example, permitCount } from "../../app/lib/labReforms.ts";

test("hypothetical example separates the common change from the reform area change", () => {
  assert.deepEqual(compareChanges(example), {
    reform: 400, comparison: 250, withoutReform: 1250, gap: 150,
  });
});

test("a comma is valid only as a thousands separator and missing counts stay missing", () => {
  assert.equal(permitCount(" 1,250,000 "), 1250000);
  assert.equal(permitCount("000"), 0);
  for (const input of ["", " ", "-2", "+4", "8.5", "1e3", "1,2", "1,,000", "1 200", "9".repeat(17)]) {
    assert.equal(permitCount(input), null);
    for (const period of ["before", "after"] as const) {
      for (const field of ["reform", "comparison"] as const) {
        const values = { ...example, [period]: { ...example[period], [field]: input } };
        assert.equal(compareChanges(values), null);
      }
    }
  }
});

test("declines and zero permit counts retain the sign of both differences", () => {
  const before = { reform: "75", comparison: "120" };
  assert.deepEqual(compareChanges({ before, after: { reform: "0", comparison: "100" } }), {
    reform: -75, comparison: -20, withoutReform: 55, gap: -55,
  });
  assert.deepEqual(compareChanges({ before, after: { reform: "0", comparison: "45" } }), {
    reform: -75, comparison: -75, withoutReform: 0, gap: 0,
  });
  assert.deepEqual(compareChanges({ before, after: { reform: "25", comparison: "0" } }), {
    reform: -50, comparison: -120, withoutReform: -45, gap: 70,
  });
});

test("the change between two before periods is independent of any later observation", () => {
  const earlier = { reform: "700", comparison: "800" };
  assert.equal(compareChanges({ before: earlier, after: example.before })?.gap, 100);
  assert.equal(compareChanges(example)?.gap, 150);
});
