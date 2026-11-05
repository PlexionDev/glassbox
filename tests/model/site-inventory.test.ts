/** Shared site inventory (P2.1; docs/P2-1-INVENTORY-DESIGN.md): the spec's five tests, exact null recovery, conservation. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { adoptionIncrement, pencilAfterCostRatio } from "../../model/index.ts";
import { composedPencil, packageHomes, packageSet, runLedger, standardCells, LOT_STATUSES, type LotAction, type LotCell } from "../../model/index.ts";

const Y = 5;
// One county-draw: 100,000 eligible lots, room 0.86 of them, single-family-only 0.75, splittable 0.3.
const cells = standardCells(100000, 86000, 0.75, 0.3);
const adu: LotAction = { lever: "adu", transitions: { U: "A" }, requires: ["room"], perLot: 0.4, matureAnnualUptake: 0.03, rampYears: 3, netNewUnits: 1, substitutionShare: 0.1 };
// One lever, two transitions: a no-yard ADU on an untouched lot (U → A) or on a split lot (S → SA).
const aduNoYard: LotAction = { lever: "adu_no_yard", transitions: { U: "A", S: "SA" }, requires: ["lot"], perLot: 0.3, matureAnnualUptake: 0.02, rampYears: 3, netNewUnits: 1, substitutionShare: 0.1 };
const middle: LotAction = { lever: "missing_middle", transitions: { U: "M" }, requires: ["room", "sf_only"], perLot: 0.05, matureAnnualUptake: 0.2, rampYears: 3, netNewUnits: 3, substitutionShare: 0.05 };
const split: LotAction = { lever: "lot_split", transitions: { U: "S" }, requires: ["split"], perLot: 0.1, matureAnnualUptake: 0.05, rampYears: 2, netNewUnits: 2, substitutionShare: 0.15 };
const sumBy = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const close = (a: number, b: number, rel = 1e-12) => assert.ok(Math.abs(a - b) <= rel * Math.max(1, Math.abs(b)), `${a} vs ${b}`);
const total = (cs: { lots: number }[]) => cs.reduce((t, c) => t + c.lots, 0);
const base = (cs: LotCell[], a: string[]) => total(cs.filter((c) => a.every((x) => c.attrs.includes(x))));

test("cells keep production's lever bases exactly, including room above lots and splits above room", () => {
  for (const [lots, room, sf, sp] of [[100000, 86000, 0.75, 0.3], [1000, 1050, 0.5, 0.2], [1000, 400, 0.5, 0.9]] as const) {
    const cs = standardCells(lots, room, sf, sp);
    close(base(cs, ["room"]), room); // lotsWithRoom: the detached-ADU base
    close(base(cs, ["room", "sf_only"]), room * sf); // missing middle: lotsWithRoom × sfOnly
    close(base(cs, ["split"]), lots * sp); // lot splits: lots × split share
    close(base(cs, ["lot"]), lots); // no-yard ADU types: lots
    for (const c of cs) assert.ok(c.lots >= 0);
  }
});

test("one lever alone reproduces adoptionIncrement (exact null recovery), with and without a delay", () => {
  for (const [a, b] of [[adu, 86000], [middle, 86000 * 0.75], [split, 30000], [aduNoYard, 100000]] as const) {
    const ref = adoptionIncrement({ eligibleLots: b, pPencil: a.perLot, matureAnnualUptake: a.matureAnnualUptake, rampYears: a.rampYears, demandAbsorption: 1, capacityLimiter: 1, substitutionShare: a.substitutionShare, netNewUnits: a.netNewUnits }, Y);
    runLedger(cells, [a], Y).homes.get(a.lever)!.forEach((x, i) => close(x, ref[i]!));
  }
  // A delayed lever (production's ls_delay_years): zeros, then adoptionIncrement over the remaining years.
  const ref = adoptionIncrement({ eligibleLots: 30000, pPencil: split.perLot, matureAnnualUptake: split.matureAnnualUptake, rampYears: split.rampYears, demandAbsorption: 1, capacityLimiter: 1, substitutionShare: split.substitutionShare, netNewUnits: split.netNewUnits }, Y - 1);
  const got = runLedger(cells, [{ ...split, delayYears: 1 }], Y).homes.get("lot_split")!;
  assert.equal(got[0], 0);
  ref.forEach((x, i) => close(got[i + 1]!, x));
});

test("repeating a policy adds nothing", () => {
  const once = runLedger(cells, [adu, middle], Y), twice = runLedger(cells, [adu, middle, adu, middle], Y);
  assert.deepEqual(packageHomes(twice, Y), packageHomes(once, Y));
  assert.equal(packageSet([adu, adu]).length, 1);
  assert.equal(packageSet([aduNoYard, { ...aduNoYard, transitions: { S: "SA", U: "A" }, requires: ["lot"] }]).length, 1);
  assert.throws(() => packageSet([adu, { ...adu, perLot: 0.5 }]), /listed twice with different settings/);
  assert.deepEqual(packageHomes(runLedger(cells, [], Y), Y), [0, 0, 0, 0, 0]);
});

test("the order of compatible policies does not matter", () => {
  const a = runLedger(cells, [adu, middle, split, aduNoYard], Y), b = runLedger(cells, [aduNoYard, split, middle, adu], Y);
  assert.deepEqual(packageHomes(a, Y), packageHomes(b, Y));
  for (const k of a.homes.keys()) assert.deepEqual(a.homes.get(k), b.homes.get(k));
  assert.equal(composedPencil(0.2, [1.1, 1.05, 0.98], 0.6), composedPencil(0.2, [0.98, 1.1, 1.05], 0.6));
});

test("shared lots: hazards add below 1 and split in proportion above it", () => {
  const one: LotCell[] = [{ id: "c", lots: 1000, attrs: ["room", "sf_only", "lot"] }];
  const k = (lever: string, h: number, to: "A" | "M"): LotAction => ({ lever, transitions: { U: to }, requires: ["room"], perLot: 1, matureAnnualUptake: h, rampYears: 0, netNewUnits: 1, substitutionShare: 0 });
  const over = runLedger(one, [k("a", 0.9, "A"), k("b", 0.3, "M")], 1);
  close(over.projects.get("a")![0]!, 750);
  close(over.projects.get("b")![0]!, 250);
  assert.equal(over.status[0]!.byYear[0]!.U, 0);
  const under = runLedger(one, [k("a", 0.6, "A"), k("b", 0.3, "M")], 1);
  close(under.projects.get("a")![0]!, 600);
  close(under.projects.get("b")![0]!, 300);
});

test("incompatible projects cannot use the same site; lots are conserved", () => {
  const big = [{ ...adu, perLot: 1, matureAnnualUptake: 0.9, rampYears: 0 }, { ...middle, perLot: 1, matureAnnualUptake: 0.9, rampYears: 0 }];
  const r = runLedger(cells, big, Y);
  for (const [i, c] of cells.entries()) {
    for (const s of r.status[i]!.byYear) {
      close(LOT_STATUSES.reduce((t, x) => t + s[x], 0), c.lots);
      for (const x of LOT_STATUSES) assert.ok(s[x] >= 0, `${x} ${s[x]}`);
    }
  }
  for (const v of r.projects.values()) for (const x of v) assert.ok(x >= 0);
  const room = base(cells, ["room"]);
  const used = sumBy(r.projects.get("adu")!) + sumBy(r.projects.get("missing_middle")!);
  assert.ok(used <= room * (1 + 1e-12), `projects ${used} exceed the ${room} lots they share`);
  // Each alone would use about every lot it can; together they cannot both.
  const alone = sumBy(runLedger(cells, [big[0]!], Y).projects.get("adu")!) + sumBy(runLedger(cells, [big[1]!], Y).projects.get("missing_middle")!);
  assert.ok(alone > room * 1.5);
});

test("lawful combinations remain possible: a lot split, then an ADU", () => {
  const both = runLedger(cells, [split, aduNoYard], Y);
  const sa = (r: ReturnType<typeof runLedger>, y: number) => r.status.reduce((t, c) => t + c.byYear[y]!.SA, 0);
  assert.equal(sa(both, 0), 0); // a lot split in year 1 cannot also take its ADU in year 1
  assert.ok(sa(both, Y - 1) > 0);
  assert.equal(sa(runLedger(cells, [aduNoYard], Y), Y - 1), 0); // no split, no split-then-ADU lot
  const s = both.status.reduce((t, c) => t + c.byYear[Y - 1]!.S + c.byYear[Y - 1]!.SA, 0);
  close(s, sumBy(both.projects.get("lot_split")!)); // a split lot that takes an ADU stays counted as split
});

test("package effects come from the combined run, not summed standalone effects", () => {
  const combined = sumBy(packageHomes(runLedger(cells, [adu, middle, split], Y), Y));
  const summed = [adu, middle, split].reduce((t, a) => t + sumBy(runLedger(cells, [a], Y).homes.get(a.lever)!), 0);
  assert.ok(combined < summed, `combined ${combined} should be below the summed ${summed} where levers share lots`);
  // Cost levers on one flow: cost ratios multiply (log-yield shifts add), so the uplifts are not added.
  const p0 = 0.3, s = 0.57, r1 = 1.06, r2 = 1.04;
  assert.equal(composedPencil(p0, [r1, r2], s), pencilAfterCostRatio(p0, r1 * r2, s));
  assert.equal(composedPencil(p0, [r1], s), pencilAfterCostRatio(p0, r1, s));
  assert.equal(composedPencil(p0, [], s), p0);
  const upliftSum = (pencilAfterCostRatio(p0, r1, s) / p0 - 1) + (pencilAfterCostRatio(p0, r2, s) / p0 - 1);
  assert.ok(composedPencil(p0, [r1, r2], s) / p0 - 1 > upliftSum); // convex in the yield shift at this pencil share
});

// D-288 (Phase B): the all-ADU-types package on one ledger, on synthetic captured inputs.
import { aduLedgerCase, aduTypesOnOneLedger, adoptionIncrement as inc, type AduLedgerInputs } from "../../model/index.ts";
const one = (x: number) => Float64Array.from([x]);
const part = (core: number, lotShare: number, perLot: number, uptake: number, yard: boolean, lawShare = 0): AduLedgerInputs => ({
  base: one(core * lotShare), core: one(core), lotShare: one(lotShare), perLot: one(perLot), uptake: one(uptake), rampYears: one(3),
  substitution: one(0.1), netNewUnits: one(1), lawShare: one(lawShare), needsYardRoom: yard });

test("all ADU types on one ledger: each type alone is its standalone run; together each lot counted once", () => {
  for (const [room, lots] of [[860, 1000], [1050, 1000]] as const) {
    const parts = [
      { name: "detached", inputs: [part(room, 1, 0.4, 0.05, true, 0.2)] },
      { name: "attached_addition", inputs: [part(room, 1, 0.3, 0.02, true)] },
      { name: "garage_conversion", inputs: [part(lots, 0.45, 0.5, 0.04, false)] },
      { name: "interior_conversion_or_junior_adu", inputs: [part(lots, 0.7, 0.3, 0.02, false)] },
    ];
    const { cells } = aduLedgerCase(parts, 0, 0);
    close(total(cells.filter((c) => c.attrs.includes("room"))), room);
    close(total(cells.filter((c) => c.attrs.includes("lot"))), lots);
    let pkg = 0, sumAlone = 0;
    const all = aduTypesOnOneLedger(parts, Y, 1);
    for (const p of parts) {
      const x = p.inputs[0]!;
      const ref = inc({ eligibleLots: x.base[0]!, pPencil: x.perLot[0]!, matureAnnualUptake: x.uptake[0]!, rampYears: 3, demandAbsorption: 1, capacityLimiter: 1, substitutionShare: 0.1, netNewUnits: 1 }, Y).map((h) => h * (1 - x.lawShare[0]!));
      const alone = aduTypesOnOneLedger([p], Y, 1).get(p.name)![0]!;
      ref.forEach((h, t) => close(alone[t]![0]!, h));
      pkg += all.get(p.name)![0]!.reduce((a, y) => a + y[0]!, 0); sumAlone += sumBy(ref);
    }
    assert.ok(pkg < sumAlone);
  }
  assert.throws(() => aduLedgerCase([{ name: "a", inputs: [part(860, 1, 0.4, 0.05, true)] }, { name: "b", inputs: [part(900, 1, 0.4, 0.05, true)] }], 0, 0), /different room base/);
});
