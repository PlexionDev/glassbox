/** Scenario increments: economic invariants (CLAUDE.md §4.6) and ramp behaviour. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { adoptionIncrement, costChangeIncrement, makeRng, ramp, type AdoptionInputs } from "../../model/index.ts";

const base: AdoptionInputs = {
  eligibleLots: 100000,
  pPencil: 0.3,
  matureAnnualUptake: 0.01,
  rampYears: 3,
  demandAbsorption: 0.9,
  capacityLimiter: 1,
  substitutionShare: 0.1,
  netNewUnits: 1,
};

test("ramp reaches maturity after rampYears", () => {
  assert.deepEqual([1, 2, 3, 4].map((t) => ramp(t, 3)), [1 / 3, 2 / 3, 1, 1]);
  assert.equal(ramp(1, 0), 1);
});

test("hand-checked first year", () => {
  // 100,000 × 0.3 × 0.9 × 1 × 0.01 × (1/3) = 90 projects; × 1 unit × 0.9 = 81 homes
  assert.ok(Math.abs(adoptionIncrement(base, 5)[0]! - 81) < 1e-9);
});

test("invariant: no eligible lots ⇒ no new homes", () => {
  assert.deepEqual(adoptionIncrement({ ...base, eligibleLots: 0 }, 5), [0, 0, 0, 0, 0]);
});

test("invariant: projects never exceed eligible lots, even with extreme uptake", () => {
  const rng = makeRng(3);
  for (let i = 0; i < 2000; i++) {
    const inp: AdoptionInputs = {
      eligibleLots: rng() * 1e5, pPencil: rng(), matureAnnualUptake: rng(), rampYears: Math.floor(rng() * 5),
      demandAbsorption: rng(), capacityLimiter: rng(), substitutionShare: 0, netNewUnits: 1,
    };
    const total = adoptionIncrement(inp, 5).reduce((a, b) => a + b, 0);
    assert.ok(total <= inp.eligibleLots + 1e-6 && total >= 0);
  }
});

test("invariant: more penciling, absorption or uptake never lowers output", () => {
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
  const b = sum(adoptionIncrement(base, 5));
  assert.ok(sum(adoptionIncrement({ ...base, pPencil: 0.4 }, 5)) >= b);
  assert.ok(sum(adoptionIncrement({ ...base, demandAbsorption: 1 }, 5)) >= b);
  assert.ok(sum(adoptionIncrement({ ...base, matureAnnualUptake: 0.02 }, 5)) >= b);
  assert.ok(sum(adoptionIncrement({ ...base, substitutionShare: 0.5 }, 5)) <= b);
});

test("shares outside 0–1 are rejected", () => {
  assert.throws(() => adoptionIncrement({ ...base, pPencil: 1.2 }, 5), /pPencil/);
  assert.throws(() => adoptionIncrement({ ...base, substitutionShare: -0.1 }, 5), /substitutionShare/);
});

test("invariant: a cost cut (higher P_pencil) never reduces output; no change ⇒ zero", () => {
  const rng = makeRng(5);
  for (let i = 0; i < 2000; i++) {
    const before = 0.01 + rng() * 0.98;
    const after = before + (1 - before) * rng();
    const inc = costChangeIncrement({ baselineUnits: [100, 200, 300, 400, 500], pPencilBefore: before, pPencilAfter: after, rampYears: 2, demandAbsorption: rng() });
    assert.ok(inc.every((x) => x >= -1e-9));
  }
  const same = costChangeIncrement({ baselineUnits: [100, 100], pPencilBefore: 0.4, pPencilAfter: 0.4, rampYears: 1, demandAbsorption: 1 });
  assert.deepEqual(same, [0, 0]);
});

test("cost change: hand-checked uplift and zero-baseline case", () => {
  // P 0.2 → 0.3 is +50%; year 1 at half ramp: 1,000 × 0.5 × 0.5 × 1 = 250
  const inc = costChangeIncrement({ baselineUnits: [1000, 1000], pPencilBefore: 0.2, pPencilAfter: 0.3, rampYears: 2, demandAbsorption: 1 });
  assert.ok(Math.abs(inc[0]! - 250) < 1e-9 && Math.abs(inc[1]! - 500) < 1e-9);
  assert.deepEqual(costChangeIncrement({ baselineUnits: [5], pPencilBefore: 0, pPencilAfter: 0.5, rampYears: 1, demandAbsorption: 1 }), [0]);
});
