/**
 * F4 levers adu_per_lot and owner_occupancy (group H, D-384; register levers/f4/levers_f4.yaml, design
 * docs/F4-LEVER-DESIGN.md 4.1 and 4.2): the register's checks on model/src/aduRules.ts and the lot ledger
 * (model/src/siteInventory.ts), and the official-settings guard for the D-288 ledger and the D-367 combined bills.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { adoptionIncrement, aduTypesOnOneLedger, runLedger, LOT_STATUSES, validateAssumptions, type AdoptionInputs, type AssumptionFile, type LotAction, type LotCell } from "../../model/index.ts";
import {
  ADU_RULES_DISCLOSURE, ADU_RULES_PARAMS, ASSUMPTION_DRIVEN_LABEL, OWNER_RULE_READINGS, aduPerLotIncrement, aduRulesEvidenceLabel, ownerRuleFactor, ownerRuleFactors,
  secondAduAction, secondAduIncrement, secondUnitFactor, secondUnitFactorDraws,
} from "../../model/src/aduRules.ts";
import { FROZEN_D, FROZEN_Y, aduTypesCase, aduTypesParts, comboLedgerCase, digest } from "./adu-rules-ledger-frozen.ts";

const Y = 5;
const ai: AdoptionInputs = { eligibleLots: 80000, pPencil: 0.35, matureAnnualUptake: 0.04, rampYears: 3, demandAbsorption: 0.9, capacityLimiter: 1, substitutionShare: 0.2, netNewUnits: 1 };
const close = (a: number, b: number, rel = 1e-12) => assert.ok(Math.abs(a - b) <= rel * Math.max(1, Math.abs(b)), `${a} vs ${b}`);

// ---------------------------------------------------------------- official settings: the published ledger figures

test("official settings: the D-367 combined-bills ledger and the D-288 all-ADU-types ledger are bit for bit the pre-change figures", () => {
  // Digests taken on origin/f5/build (a6e01dda) before any group H change (tests/model/adu-rules-ledger-frozen.ts).
  assert.equal(comboLedgerCase(true, true), "bf9bdc379f3a72f4717ff16eee19eab5c5ddb4db5e1e4a63df1aaf75bfc56057", "ADU types + missing middle on one ledger moved");
  assert.equal(comboLedgerCase(false, true), "75b1f3bccd1260433434ddfc9ae9b4c14becb522c68fa4ba72b35c163180cc5b", "ADU types on the combined-bills ledger moved");
  assert.equal(comboLedgerCase(true, false), "55c4e17e3b50d8d25c66e721d266606a8188f2aa6fe5257f3ecfb241d3f81d70", "missing middle on the combined-bills ledger moved");
  assert.equal(aduTypesCase(), "128a8d68400a354eee4ae9d9bf080a8147d2a5400def8efe55257af9af521b92", "all-ADU-types headline ledger moved");
  // the same with the levers passed at their official settings: one ADU per lot, owner factor exactly 1
  const parts = aduTypesParts();
  const flat = (m: Map<string, Float64Array[][]>) => parts.flatMap((p) => m.get(p.name)!.flat());
  const ones = parts[0]!.inputs.map(() => new Float64Array(FROZEN_D).fill(1));
  assert.equal(digest(flat(aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 1 }))), aduTypesCase());
  assert.equal(digest(flat(aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 1, ownerFactor: ones }))), aduTypesCase());
  assert.equal(digest(flat(aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 1, ownerFactor: ownerRuleFactors("barred", [{}, {}], new Map(), FROZEN_D) }))), aduTypesCase());
});

test("official settings: one ADU per lot is adoptionIncrement itself and 'barred' is exactly 1", () => {
  assert.deepEqual(aduPerLotIncrement(ai, Y, 1), adoptionIncrement(ai, Y));
  assert.deepEqual(aduPerLotIncrement(ai, Y, 1, 0.3), adoptionIncrement(ai, Y), "the factor is ignored at setting 1");
  assert.equal(ownerRuleFactor("barred", 0.4, 1, 1, 0.15), 1);
  assert.equal(ownerRuleFactor("barred", undefined, 0.5, 0.5, 0), 1, "barred reads no county input");
  for (const f of ownerRuleFactors("barred", [{ renterShareDetached: 0.3 }, {}], new Map(), 7)) assert.ok(f.every((x) => x === 1));
  assert.equal(aduRulesEvidenceLabel("adu_per_lot", 1), undefined);
  assert.equal(aduRulesEvidenceLabel("owner_occupancy", "barred"), undefined);
});

// ---------------------------------------------------------------- adu_per_lot

test("adu_per_lot: 0 gives zero; 2 >= 1 every year; rate 0 or California share 1 makes 2 equal 1", () => {
  assert.deepEqual(aduPerLotIncrement(ai, Y, 0), [0, 0, 0, 0, 0]);
  const one = aduPerLotIncrement(ai, Y, 1), two = aduPerLotIncrement(ai, Y, 2, secondUnitFactor(0.08, 0.1));
  for (let t = 0; t < Y; t++) assert.ok(two[t]! >= one[t]!, `year ${t + 1}`);
  assert.ok(two.reduce((a, b) => a + b) > one.reduce((a, b) => a + b), "a positive rate adds homes");
  assert.deepEqual(aduPerLotIncrement(ai, Y, 2, secondUnitFactor(0, 0.1)), one);
  assert.deepEqual(aduPerLotIncrement(ai, Y, 2, secondUnitFactor(0.3, 1)), one);
  assert.equal(secondUnitFactor(0.08, 0.1), 0.08 * 0.9);
  assert.throws(() => aduPerLotIncrement(ai, Y, 3 as 1), /0, 1 or 2/);
  assert.throws(() => secondUnitFactor(-0.1, 0), /between 0 and 1/);
  assert.throws(() => secondUnitFactor(0.1, 1.2), /between 0 and 1/);
});

test("adu_per_lot: the second-unit increment by hand (start-of-year lots with one ADU x first hazard x factor)", () => {
  const f = 0.072, h = (t: number) => 0.35 * 0.9 * 0.04 * Math.min(1, t / 3);
  let rem = 80000, one = 0;
  const want: number[] = [];
  for (let t = 1; t <= Y; t++) { const a = rem * h(t), b = one * h(t) * f; rem -= a; one += a - b; want.push(b * 0.8); }
  secondAduIncrement(ai, Y, f).forEach((x, i) => close(x, want[i]!));
  assert.equal(secondAduIncrement(ai, Y, f)[0], 0, "no lot holds an ADU before year one");
});

test("adu_per_lot: ADUs never exceed 2 x lots, even at every hazard 1", () => {
  const all: AdoptionInputs = { ...ai, pPencil: 1, matureAnnualUptake: 1, rampYears: 0, demandAbsorption: 1, substitutionShare: 0, eligibleLots: 1000 };
  const adus = aduPerLotIncrement(all, Y, 2, 1).reduce((a, b) => a + b);
  assert.ok(adus <= 2 * 1000 + 1e-9, `${adus}`);
  close(adus, 2000);
});

test("adu_per_lot on the lot ledger: one type with its second unit reproduces aduPerLotIncrement; lots conserved; AA only from A", () => {
  const cells: LotCell[] = [{ id: "room", lots: 80000, attrs: ["room"] }, { id: "noroom", lots: 15000, attrs: ["lot"] }];
  const first: LotAction = { lever: "detached", transitions: { U: "A" }, requires: ["room"], perLot: 0.35 * 0.9, matureAnnualUptake: 0.04, rampYears: 3, netNewUnits: 1, substitutionShare: 0.2 };
  const f = secondUnitFactor(0.08, 0.1);
  const r = runLedger(cells, [first, secondAduAction(first, f)], Y);
  const got = r.homes.get("detached")!.map((x, t) => x + r.homes.get("detached#second")![t]!);
  aduPerLotIncrement(ai, Y, 2, f).forEach((x, t) => close(got[t]!, x));
  assert.ok(LOT_STATUSES.includes("AA"));
  for (const [k, c] of cells.entries()) for (const s of r.status[k]!.byYear) {
    close(LOT_STATUSES.reduce((a, y) => a + s[y], 0), c.lots);
    for (const y of LOT_STATUSES) assert.ok(s[y] >= 0);
    assert.equal(s.S + s.SA + s.M, 0);
  }
  assert.equal(r.status[1]!.byYear.at(-1)!.AA, 0, "lots without room never take a detached second unit");
  assert.throws(() => secondAduAction({ ...first, transitions: { U: "M" } }, f), /not a first-ADU action/);
});

test("adu_per_lot on the all-ADU-types ledger: 0 gives zero, 2 >= 1 in every county, year and draw, factor 0 makes them equal", () => {
  const parts = aduTypesParts();
  const one = aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D);
  const zero = aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 0 });
  const fac = Float64Array.from({ length: FROZEN_D }, (_, d) => secondUnitFactor(0.02 + 0.01 * d, 0.1));
  const two = aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 2, secondUnitFactor: fac });
  const twoAt0 = aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 2, secondUnitFactor: new Float64Array(FROZEN_D) });
  let added = 0;
  for (const p of parts) one.get(p.name)!.forEach((c, i) => c.forEach((y, t) => y.forEach((x, d) => {
    assert.equal(zero.get(p.name)![i]![t]![d], 0);
    const b = two.get(p.name)![i]![t]![d]!;
    assert.ok(b >= x - 1e-9 * Math.max(1, x), `${p.name} county ${i} year ${t} draw ${d}`);
    added += b - x;
    assert.equal(twoAt0.get(p.name)![i]![t]![d], x);
  })));
  assert.ok(added > 0);
  assert.throws(() => aduTypesOnOneLedger(parts, FROZEN_Y, FROZEN_D, { aduPerLot: 2 }), /second-unit factor/);
});

// ---------------------------------------------------------------- owner_occupancy

test("owner_occupancy: 'towns may require' <= 'barred'; renter share 0 and drag 0 make them equal; full rule leaves rented lots adding nothing", () => {
  for (const r of [0, 0.1, 0.45, 1]) for (const a of [0.3, 0.55, 0.85]) for (const b of [0.5, 0.75, 1]) for (const g of [0, 0.15]) {
    const x = ownerRuleFactor("towns may require", r, a, b, g);
    assert.ok(x <= 1 && x >= 0, `${x}`);
  }
  assert.equal(ownerRuleFactor("towns may require", 0, 0.85, 1, 0), 1);
  close(ownerRuleFactor("towns may require", 0.3, 1, 1, 0), 0.7); // only owner-occupied lots (1 − renter share) remain
  close(ownerRuleFactor("towns may require", 0.3, 0.55, 0.75, 0.1), 1 - 0.55 * (0.3 * 0.75 + 0.7 * 0.1));
  assert.throws(() => ownerRuleFactor("towns may require", undefined, 0.55, 0.75, 0), /renter share/);
  assert.throws(() => ownerRuleFactor("towns may require", 0.3, 1.2, 0.75, 0), /between 0 and 1/);
  // on the ledger: may-require <= barred in every county, year and draw; renter share 0 equal
  const parts = aduTypesParts();
  const D = FROZEN_D, cnt = parts[0]!.inputs.length;
  const params = new Map([["f4_owner_rule_adopting_share", new Float64Array(D).fill(0.55)], ["adu_owner_rule_blocks_share", new Float64Array(D).fill(0.75)], ["f4_owner_rule_owner_lot_drag", new Float64Array(D).fill(0)]]);
  const barred = aduTypesOnOneLedger(parts, FROZEN_Y, D);
  const may = aduTypesOnOneLedger(parts, FROZEN_Y, D, { aduPerLot: 1, ownerFactor: ownerRuleFactors("towns may require", [{ renterShareDetached: 0.25 }, { renterShareDetached: 0.4 }], params, D) });
  const noRent = aduTypesOnOneLedger(parts, FROZEN_Y, D, { aduPerLot: 1, ownerFactor: ownerRuleFactors("towns may require", Array.from({ length: cnt }, () => ({ renterShareDetached: 0 })), params, D) });
  for (const p of parts) barred.get(p.name)!.forEach((c, i) => c.forEach((y, t) => y.forEach((x, d) => {
    assert.ok(may.get(p.name)![i]![t]![d]! <= x);
    assert.equal(noRent.get(p.name)![i]![t]![d], x);
  })));
  assert.equal(aduRulesEvidenceLabel("owner_occupancy", "towns may require"), ASSUMPTION_DRIVEN_LABEL);
  assert.equal(aduRulesEvidenceLabel("adu_per_lot", 2), ASSUMPTION_DRIVEN_LABEL);
  assert.equal(aduRulesEvidenceLabel("adu_per_lot", 0), undefined);
});

test("owner_occupancy readings reported separately: Pennsylvania 7 of 20 owner-only (12 family-only left to HB 2186 6305(11)); New Hampshire 179 of 227", () => {
  const pa = JSON.parse(readFileSync("assumptions/local_implementation/42.json", "utf8")) as { municipalities: { adu: { status: string; occupancy: string } }[] };
  const recorded = pa.municipalities.filter((m) => ["adopted", "partial"].includes(m.adu.status) && ["owner_required", "family_only", "none"].includes(m.adu.occupancy));
  assert.equal(recorded.length, OWNER_RULE_READINGS.pa_tracker.recorded);
  assert.equal(recorded.filter((m) => m.adu.occupancy === "owner_required").length, OWNER_RULE_READINGS.pa_tracker.ownerOnly);
  assert.equal(recorded.filter((m) => m.adu.occupancy === "family_only").length, OWNER_RULE_READINGS.pa_tracker.familyOnly);
  assert.equal(OWNER_RULE_READINGS.pa_tracker.share, 7 / 20);
  const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  assert.equal(scen.parameters.find((q) => q.id === "nh_adu_owner_occupancy_share")!.value, OWNER_RULE_READINGS.nh_survey.share);
  assert.equal(Math.round((179 / 227) * 100) / 100, OWNER_RULE_READINGS.nh_survey.share);
});

// ---------------------------------------------------------------- parameters against the register

type RegInput = { id: string; central: number | null; range: [number, number] | null; label_assumption_driven?: boolean };
type RegLever = { id: string; inputs: RegInput[]; disclosure: { limit: string; bias: string } };
const register = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: RegLever[] };
const lever = (id: string) => register.levers.find((l) => l.id === id)!;

test("adu_rules.yaml validates and every value and range is the register's (D-373)", () => {
  const file = parse(readFileSync(ADU_RULES_PARAMS, "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(file, "adu_rules.yaml"), []);
  const ids = file.parameters.map((q) => q.id).sort();
  assert.deepEqual(ids, ["f4_ca_second_unit_share", "f4_owner_rule_adopting_share", "f4_owner_rule_owner_lot_drag", "f4_second_adu_relative_rate"]);
  for (const q of file.parameters) {
    const reg = [...lever("adu_per_lot").inputs, ...lever("owner_occupancy").inputs].find((x) => x.id === q.id)!;
    assert.equal(q.value, reg.central, q.id);
    const dist = q.distribution as { min: number; max: number; mode: number };
    assert.deepEqual([dist.min, dist.max], reg.range, q.id);
    assert.equal(dist.mode, reg.central, `${q.id}: the register's centre is the mode`);
  }
  // the blocked share stays the existing parameter, with the register's range
  const scen = parse(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  const blocks = scen.parameters.find((q) => q.id === "adu_owner_rule_blocks_share")!;
  const reg = lever("owner_occupancy").inputs.find((x) => x.id === "adu_owner_rule_blocks_share")!;
  assert.equal(blocks.value, reg.central);
  assert.deepEqual([(blocks.distribution as { min: number }).min, (blocks.distribution as { max: number }).max], reg.range);
});

test("Seattle counts give the register's second-ADU rate and range", () => {
  const reg = lever("adu_per_lot").inputs.find((x) => x.id === "f4_second_adu_relative_rate")!;
  assert.equal(Math.round((28 / 353) * 100) / 100, reg.central);
  assert.equal(Math.round((18 / 798) * 100) / 100, reg.range![0]);
  assert.equal(Math.round((182 / 598) * 100) / 100, reg.range![1]);
  assert.equal(16 + 165 + 1, 182, "two-ADU lots: 32 ADUs as two AADUs, 330 as AADU plus DADU, 2 as more than one DADU");
  assert.equal(167 + 249 + 16 + 165 + 1, 598, "lots without a pre-existing ADU");
});

test("disclosures, bias and the assumption-driven inputs are the register's", () => {
  for (const id of ["adu_per_lot", "owner_occupancy"] as const) {
    const l = lever(id);
    assert.equal(ADU_RULES_DISCLOSURE[id].limit, l.disclosure.limit);
    assert.equal(ADU_RULES_DISCLOSURE[id].bias, l.disclosure.bias);
    assert.deepEqual([...ADU_RULES_DISCLOSURE[id].assumptionDriven], l.inputs.filter((x) => x.label_assumption_driven).map((x) => x.id));
  }
});

test("secondUnitFactorDraws reads the levers' draws", () => {
  const p = new Map([["f4_second_adu_relative_rate", Float64Array.from([0.02, 0.08, 0.3])], ["f4_ca_second_unit_share", Float64Array.from([0, 0.1, 0.3])]]);
  assert.deepEqual([...secondUnitFactorDraws(p)], [0.02, 0.08 * 0.9, 0.3 * 0.7]);
  assert.throws(() => secondUnitFactorDraws(new Map()), /no draws/);
});
