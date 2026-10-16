/** Demand layer v1 (D-048): bounded, monotone, neutral in healthy growing markets. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { absorption, makeRng } from "../../model/index.ts";

const p = { healthyVacancy: 0.04, vacancyResponse: 5, jobDeclineResponse: 10, floor: 0.5 };

test("healthy, growing markets absorb everything", () => {
  assert.equal(absorption({ availableVacancy: 0.03, jobGrowth: 0.01 }, p), 1);
});

test("hand-checked: 2 points excess vacancy and −1%/yr jobs", () => {
  // 1 − 5 × 0.02 − 10 × 0.01 = 0.8
  assert.ok(Math.abs(absorption({ availableVacancy: 0.06, jobGrowth: -0.01 }, p) - 0.8) < 1e-12);
});

test("invariants: bounded by the floor and 1; more vacancy or faster job loss never raises absorption", () => {
  const rng = makeRng(4);
  for (let i = 0; i < 2000; i++) {
    const v = rng() * 0.2, g = (rng() - 0.5) * 0.1;
    const a = absorption({ availableVacancy: v, jobGrowth: g }, p);
    assert.ok(a >= p.floor && a <= 1);
    assert.ok(absorption({ availableVacancy: v + rng() * 0.05, jobGrowth: g }, p) <= a + 1e-12);
    assert.ok(absorption({ availableVacancy: v, jobGrowth: g - rng() * 0.05 }, p) <= a + 1e-12);
  }
});

test("labour-force decline lowers absorption like job decline (E-038); growth or no data changes nothing", () => {
  const p = { healthyVacancy: 0.05, vacancyResponse: 5, jobDeclineResponse: 10, laborForceDeclineResponse: 7, floor: 0.3 };
  const base = absorption({ availableVacancy: 0.05, jobGrowth: 0 }, p);
  assert.equal(base, 1);
  assert.equal(absorption({ availableVacancy: 0.05, jobGrowth: 0, laborForceGrowth: 0.02 }, p), 1);
  assert.ok(Math.abs(absorption({ availableVacancy: 0.05, jobGrowth: 0, laborForceGrowth: -0.01 }, p) - 0.93) < 1e-12);
  assert.equal(absorption({ availableVacancy: 0.05, jobGrowth: 0, laborForceGrowth: -0.5 }, p), 0.3); // floor
});
