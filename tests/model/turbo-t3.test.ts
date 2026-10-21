// D-240 / E-174 (turbocharger T3): constants reproduce a county's own mix; scores and the D-211 check follow the registration.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { CHOICE_OPTIONS } from "../../turbo/src/choice.ts";
import { applyLogNoise, calibrate, clusteredMean, intervalScore80, keySeed, logError, noWorse, remapK, unitsByType, type CellDraw } from "../../turbo/src/t3.ts";

const allowed = (o: string) => o !== "adu" && o !== "units_5_19" && o !== "units_20p";
const m = (x: Partial<Record<string, number | null>>) => CHOICE_OPTIONS.map((o) => (o in x ? x[o]! : null));
const cells: CellDraw[] = [
  { deciding: 1000, margins: m({ do_nothing: 0, rehab: -0.3, new_sf: -0.2, new_sf_rent: -0.4, lot_split: -0.5, duplex: -0.6, fourplex: -0.8 }), units: CHOICE_OPTIONS.map((o) => (o === "duplex" ? 2 : o === "fourplex" ? 4 : o === "do_nothing" ? 0 : 1)) },
  { deciding: 300, margins: m({ do_nothing: 0, new_sf: 0.1, duplex: -0.2, fourplex: null }), units: CHOICE_OPTIONS.map((o) => (o === "duplex" ? 2 : o === "fourplex" ? 4 : o === "do_nothing" ? 0 : 1)) },
];

test("calibrated constants reproduce each type's target units at several nest scales", () => {
  for (const [s, l, r] of [[0.1, 0.5, 0.5], [0.2, 0.75, 0.75], [0.4, 1, 1]] as const) {
    const lam = { keep: l, build: l, build_1_4: l * r, build_5p: l * r };
    const target = { u1: 40, u2: 3, u34: 0.8 };
    const cal = calibrate(cells, target, allowed, s, lam);
    assert.ok(cal.converged, `s ${s} λ ${l}`);
    const u = unitsByType(cells, cal.alpha, allowed, s, lam);
    for (const t of ["u1", "u2", "u34"] as const) assert.ok(Math.abs(u[t] / target[t] - 1) < 1e-3, `${t} ${u[t]}`);
  }
});

test("a zero target is floored, and an extra constant reaches an option outside the scored types", () => {
  const lam = { keep: 0.75, build: 0.75, build_1_4: 0.5, build_5p: 0.5 };
  const cal = calibrate(cells, { u1: 10, u2: 0, u34: 0 }, allowed, 0.2, lam);
  const u = unitsByType(cells, cal.alpha, allowed, 0.2, lam);
  assert.ok(Math.abs(u.u2 - 0.05) < 1e-3 && Math.abs(u.u34 - 0.05) < 1e-3);
  const withAdu = cells.map((c) => ({ ...c, margins: c.margins.map((x, i) => (CHOICE_OPTIONS[i] === "adu" ? -0.1 : x)) }));
  const a = unitsByType(withAdu, cal.alpha, () => true, 0.2, lam, { adu: 2 }), b = unitsByType(withAdu, cal.alpha, () => true, 0.2, lam);
  assert.ok(a.adu > b.adu && b.adu > 0);
});

test("80% interval score and log error on log(units + 1)", () => {
  assert.equal(intervalScore80(10, 5, 20), Math.log(21) - Math.log(6));
  assert.ok(Math.abs(intervalScore80(2, 5, 20) - (Math.log(21) - Math.log(6) + 10 * (Math.log(6) - Math.log(3)))) < 1e-12);
  assert.ok(Math.abs(logError(9, 4) - Math.log(2)) < 1e-12);
});

test("D-211 no-worse: margin and the 2-SE guard", () => {
  const cl = ["a", "a", "b", "b", "c", "c"];
  assert.ok(noWorse([1, 1, 1, 1, 1, 1], [1, 1, 1, 1, 1, 1], cl, 0.01, true).pass);
  assert.ok(!noWorse([1.2, 1.2, 1.2, 1.2, 1.2, 1.2], [1, 1, 1, 1, 1, 1], cl, 0.01, true).pass); // beyond the 1% margin
  // inside a loose margin but consistently worse: the guard fails it
  assert.ok(!noWorse([1.05, 1.051, 1.049, 1.05, 1.052, 1.048], [1, 1, 1, 1, 1, 1], cl, 0.5, true).pass);
  const cm = clusteredMean([1, 3, 1, 3], ["a", "a", "b", "b"]);
  assert.equal(cm.mean, 2);
  assert.equal(cm.clusters, 2);
});

test("the registration names no masked state and is committed before results", () => {
  const pre = JSON.parse(readFileSync("validation/turbo/t3_prereg.json", "utf8")) as { national: { states: string; origins: number[] }; pass_through_test: { origins: number[] } };
  assert.match(pre.national.states, /except WA 53, NC 37, MI 26, MT 30/);
  assert.ok(pre.pass_through_test.origins.every((o) => o + 3 <= 2021)); // outcome windows end by 2021 (§9.4a)
  const src = readFileSync("cli/turbo-t3.ts", "utf8");
  assert.match(src, /filter\(\(s\) => !masked\.has\(s\)\)/); // the runner drops masked states before running any
  const r = spawnSync("git", ["log", "--format=%H", "--diff-filter=A", "--", "validation/turbo/t3_prereg.json"], { encoding: "utf8" });
  const results = spawnSync("git", ["log", "--format=%H", "--diff-filter=A", "--", "validation/turbo/t3_results.json"], { encoding: "utf8" });
  if (results.stdout.trim()) { // results committed: the registration must be in an earlier commit
    const order = spawnSync("git", ["merge-base", "--is-ancestor", r.stdout.trim().split("\n").at(-1)!, results.stdout.trim().split("\n").at(-1)!], { encoding: "utf8" });
    assert.equal(order.status, 0);
  }
});

test("noise on log(y + 1), seeded streams, k remap and the vacant-lot count", () => {
  assert.ok(Math.abs(applyLogNoise(0, Math.log(3)) - 2) < 1e-12);
  assert.equal(applyLogNoise(5, -10), 0);
  assert.equal(keySeed("a|b"), keySeed("a|b"));
  assert.notEqual(keySeed("a|b"), keySeed("a|c"));
  for (const k of [0.5, 0.6, 0.75, 0.9, 1.0]) assert.ok(Math.abs(remapK(k, 0.75) - k) < 1e-12);
  assert.ok(Math.abs(remapK(0.75, 0.875) - 0.75) > 0.01 && remapK(0.75, 0.875) > 0.75 && remapK(0.75, 0.625) < 0.75);
  assert.ok(Math.abs(remapK(0.5, 0.875) - 0.5) < 1e-12 && Math.abs(remapK(1, 0.625) - 1) < 1e-12);
  const lam = { keep: 0.75, build: 0.75, build_1_4: 0.5, build_5p: 0.5 };
  const v = unitsByType([{ ...cells[1]!, vacant: true }], { u1: 0, u2: 0, u34: 0 }, allowed, 0.2, lam);
  assert.ok(v.vacantFree > 0 && v.vacantFree < 300);
  assert.throws(() => unitsByType([{ ...cells[1]!, margins: cells[1]!.margins.map((x, i) => (CHOICE_OPTIONS[i] === "units_5_19" ? 0.5 : x)) }], { u1: 0, u2: 0, u34: 0 }, () => true, 0.2, lam), /5\+ units/);
});

test("T3 diagnosis item 1: the county anchor is applied: origin flows by type equal the county's own targets, owner channel included", async () => {
  const { calibrateWithOwner } = await import("../../turbo/src/t3.ts");
  const lam = { keep: 0.75, build: 0.75, build_1_4: 0.5, build_5p: 0.5 };
  const vac = [{ ...cells[0]!, vacant: true }, cells[1]!];
  for (const owner of [0, 5, 500]) {
    const targets = { u1: 30, u2: 4, u34: 1.2 };
    const { cal, own } = calibrateWithOwner(vac, targets, owner, 0.2, lam, allowed);
    const u = unitsByType(vac, cal.alpha, allowed, 0.2, lam);
    assert.ok(cal.converged, `owner ${owner}`);
    if (owner < targets.u1) assert.ok(Math.abs((u.u1 + own) / targets.u1 - 1) < 1e-3, `1-unit ${u.u1 + own}`);
    else assert.ok(u.u1 + own > targets.u1); // T3's floored case: the owner channel alone exceeds the county's 1-unit history, so the anchor cannot hold
    assert.ok(Math.abs(u.u2 / targets.u2 - 1) < 1e-3 && Math.abs(u.u34 / targets.u34 - 1) < 1e-3);
  }
});

test("T3b registration: second look disclosed, same exclusions, brake fixed before registration", () => {
  const pre = JSON.parse(readFileSync("validation/turbo/t3b_prereg.json", "utf8")) as { second_look: string; national: { states: string }; brake: { comps_full_per_1000: number | null }; experiment: string };
  assert.equal(pre.experiment, "E-178");
  assert.match(pre.second_look, /second look/);
  assert.match(pre.national.states, /except WA 53, NC 37, MI 26, MT 30/);
  assert.ok(typeof pre.brake.comps_full_per_1000 === "number" && pre.brake.comps_full_per_1000 > 0);
  assert.match(readFileSync("cli/turbo-t3b.ts", "utf8"), /filter\(\(s\) => !masked\.has\(s\)\)/);
});
