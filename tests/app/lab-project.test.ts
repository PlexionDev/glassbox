import assert from "node:assert/strict";
import { test } from "node:test";
import { cashFlow, participation, projectInputs, readProject } from "../../app/lib/labProject.ts";

const example = projectInputs(false, undefined, {});
const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 0.000001, [a, b].join(" vs "));

test("amortization pays off the capitalized balance exactly once", () => {
  const inputs = { ...example, delay: "6" };
  const loan = cashFlow(inputs, true, true)!;
  near(loan.cost, 207_000);
  near(loan.borrowed, 165_600);
  near(loan.carry, 6_624);
  assert.equal(loan.annual, 8);
  let principal = 165_600 + 6_624;
  for (let i = 0; i < 360; i++) principal += principal * .08 / 12 - loan.payment;
  near(principal, 0);
  near(loan.payment + 450, loan.breakEven);
  near(1500 - loan.breakEven, loan.surplus);
  assert.ok(loan.surplus < 0);
  assert.ok(cashFlow(example, false, false)!.surplus > 0);
  assert.equal(inputs.rate, "6.5");
});

test("zero interest and cash purchases avoid spurious interest and divide-by-zero", () => {
  const zeroRate = cashFlow({ ...example, rate: "0", delay: "10" }, false, false)!;
  near(zeroRate.payment, 400);
  near(zeroRate.carry, 0);
  const cash = cashFlow({ ...example, share: "0", delay: "12" }, true, true)!;
  near(cash.payment, 0);
  near(cash.breakEven, 450);
  near(cash.surplus, 1050);
});

test("stress switches preserve original inputs and keep operating costs separate", () => {
  const original = cashFlow(example, false, false)!;
  near(cashFlow(example, true, false)!.payment, original.payment * 1.15);
  const rate = cashFlow(example, false, true)!;
  assert.ok(rate.payment > original.payment);
  near(rate.borrowed, original.borrowed);
  near(cashFlow({ ...example, delay: "12" }, false, true)!.payment, rate.payment * 1.08);
  near(cashFlow({ ...example, expenses: "800" }, false, false)!.breakEven, original.breakEven + 350);
  near(cashFlow({ ...example, rate: "9" }, false, true)!.payment, rate.payment);
});

test("permit targets round up at the project and the applicant stages", () => {
  const inputs = { ...example, success: "80", sites: "10000" };
  const result = participation(inputs, 7501)!;
  assert.equal(result.permits, 3751);
  assert.equal(result.applications, 4689);
  assert.equal(result.requiredPct, 46.89);
  assert.equal(result.possible, true);
  assert.equal(participation({ ...inputs, success: "29", homes: "1" }, 29)!.applications, 100);
  assert.equal(participation({ ...inputs, sites: "4688" }, 7501)!.possible, false);
  assert.equal(participation({ ...inputs, sites: "4689" }, 7501)!.possible, true);
});

test("physical fit defaults apply only to accessory homes and explicit edits take precedence", () => {
  assert.equal(projectInputs(false, 126, {}).sites, example.sites);
  const adu = projectInputs(true, 126, { homes: "5" });
  assert.equal(adu.homes, "1");
  assert.equal(adu.sites, "126");
  const smaller = projectInputs(true, 126, { sites: "66" });
  assert.equal(smaller.sites, "66");
  assert.equal(participation(smaller, 54)!.possible, false);
  assert.equal(participation(adu, 54)!.possible, true);
});

test("zero site or permit rate cannot support a positive target", () => {
  assert.equal(participation({ ...example, sites: "0" }, 101)!.possible, false);
  const impossible = participation({ ...example, success: "0" }, 3)!;
  assert.equal(impossible.possible, false);
  assert.equal(impossible.applications, null);
  assert.equal(impossible.requiredPct, null);
  assert.equal(participation({ ...example, success: "0", sites: "0" }, 0)!.possible, true);
});

test("invalid edits suppress only the affected worksheet", () => {
  for (const invalid of ["", "-", "-1", "8e2", "9,00", "5.255", "Infinity", "101", "NaN"])
    assert.equal(readProject("rate", invalid), null);
  assert.equal(readProject("budget", " 123,450.99 "), 123450.99);
  assert.equal(readProject("sites", "2.5"), null);
  assert.equal(readProject("delay", "1.5"), null);
  assert.equal(cashFlow({ ...example, rate: " " }, true, true), null);
  assert.equal(cashFlow({ ...example, term: "0" }, true, true), null);
  assert.equal(participation({ ...example, homes: "0" }, 1), null);
  assert.equal(participation(example, -1), null);
  assert.ok(cashFlow({ ...example, sites: "bad" }, true, true));
  assert.ok(participation({ ...example, budget: "" }, 100));
});
