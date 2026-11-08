// E-191 (D-346): the candidate arm changes one setting only and is never stamped production (cli/e191-candidate.ts).
import { test } from "node:test";
import assert from "node:assert/strict";
import { applyE191, E191_LABEL, e191Distribution, e191Settings, parseE191Rate } from "../../cli/e191-candidate.ts";
import { OVERRIDE_LABEL } from "../../cli/override-settings.ts";

const files = () => [
  { version: "scenarios-1", parameters: [
    { id: "mm_portland_rate_per_1000", value: 2, distribution: { type: "triangular", min: 1, mode: 2, max: 4 } },
    { id: "mm_share_penciling_portland", value: 0.05, distribution: { type: "uniform", min: 0.01, max: 0.2 } },
  ] },
  { version: "baseline-1", parameters: [{ id: "start_level_years", value: 3 }] },
];

test("absent flag: no candidate", () => {
  assert.equal(parseE191Rate(undefined), undefined);
});

test("the rate must be a plain number inside the E-191 grid", () => {
  assert.equal(parseE191Rate("0.3"), 0.3);
  assert.equal(parseE191Rate("4"), 4);
  for (const bad of ["0.01", "5", "-1", "abc", "1e-1", ""]) assert.throws(() => parseE191Rate(bad), /e191-mm-rate/);
});

test("only mm_portland_rate_per_1000 changes, to production's shape at mode r", () => {
  const f = files();
  applyE191(f, 0.5);
  assert.deepEqual(f[0]!.parameters[0], { id: "mm_portland_rate_per_1000", value: 0.5, distribution: { type: "triangular", min: 0.25, mode: 0.5, max: 1 } });
  assert.deepEqual(f[0]!.parameters[1], files()[0]!.parameters[1]);
  assert.deepEqual(f[1], files()[1]);
  assert.deepEqual(e191Distribution(2), { type: "triangular", min: 1, mode: 2, max: 4 });
});

test("a rate that is not production's shape (an overlay changed it) is refused", () => {
  const f = files();
  f[0]!.parameters[0] = { id: "mm_portland_rate_per_1000", value: 4, distribution: { type: "triangular", min: 1, mode: 4, max: 12 } };
  assert.throws(() => applyE191(f, 1), /not production's/);
});

test("the stamp is never production, and an override run cannot also be a candidate", () => {
  const s = e191Settings({ status: "production", case_facts: ["parking_spaces_required_per_unit"] }, 0.3);
  assert.equal(s.status, E191_LABEL);
  assert.notEqual(s.status, "production");
  assert.deepEqual(s.case_facts, ["parking_spaces_required_per_unit"]);
  assert.throws(() => e191Settings({ status: OVERRIDE_LABEL, replaced: ["x"], added: [], pinned: [], reason: "r", decision: "D-252" }, 0.3), /production settings only/);
});
