/**
 * Lot fit for the F4 levers setbacks and max_stories (D-382; D-373 register, docs/F4-LEVER-DESIGN.md 4.3 and 4.5).
 * Each test names the wrong result it would catch.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters, pencilAfterCostRatio, validateAssumptions, type AssumptionFile, type Draws } from "../../model/index.ts";
import { roomShareWithSetbacks } from "../../model/src/eligibility.ts";
import {
  LOT_BINS_ACRES, OFFICIAL_SETBACKS, OFFICIAL_STORIES, SETBACK_SETTINGS, aduSetbacks, binsForClass, buildingFitAt, geometryAt,
  homesOnLot, homesThatFit, setbackRoomFactor, setbackRoomFactorDraws, shareAtLeast, smallestLotForAdu, storiesFactor, storiesFactorDraws, storyCostFactor, storyCostShare, storyCostShareDraws, homesPerProject, chooseStoryForm,
  type LotGeometry,
} from "../../model/src/lotFit.ts";
import { sample, type Distribution } from "../../model/src/rng.ts";

const FILE = parse(readFileSync("assumptions/levers/lot_fit.yaml", "utf8")) as AssumptionFile;
const IDS = FILE.parameters.map((p) => p.id);
const CENTRAL: Draws = new Map(FILE.parameters.map((p) => [p.id, Float64Array.of(p.value)]));
const N = 2000;
const DRAWS = drawParameters([FILE], IDS, N, 1);
const CLASSES = ["rural", "suburban", "urban"] as const;
const BILL = "4 ft side and rear for ADUs (HB 2186, SB 1346)" as const;
const NONE = "no side or rear setback for the ADU" as const;

test("lot_fit.yaml validates and matches the D-373 register's central values and ranges (catches a drifted input)", () => {
  assert.deepEqual(validateAssumptions(FILE, "lot_fit.yaml"), []);
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; inputs: { id: string; central: number | null; range: [number, number] | null }[] }[] };
  const inputs = reg.levers.filter((l) => l.id === "setbacks" || l.id === "max_stories").flatMap((l) => l.inputs).filter((i) => typeof i.central === "number");
  const byId = new Map(FILE.parameters.map((p) => [p.id, p]));
  let n = 0;
  for (const i of inputs) {
    if (i.id === "ss_cost_saving_share") continue; // read from assumptions/levers/single_stair.yaml, checked below
    const p = byId.get(i.id);
    assert.ok(p, `${i.id} missing from lot_fit.yaml`);
    assert.equal(p.value, i.central, i.id);
    // D-384: a ranged new input is the shared two-piece uniform type with its central value as the median (D-386).
    const d = p.distribution;
    if (i.range![0] === i.range![1]) assert.equal(d.type, "fixed", i.id);
    else {
      assert.equal(d.type, "two_piece_uniform", i.id);
      if (d.type === "two_piece_uniform") { assert.deepEqual([d.min, d.max], i.range, i.id); assert.equal(d.median, p.value, i.id); }
    }
    n++;
  }
  assert.equal(n, 13);
  const ss = parse(readFileSync("assumptions/levers/single_stair.yaml", "utf8")) as AssumptionFile;
  const stair = ss.parameters.find((p) => p.id === "ss_cost_saving_share")!;
  assert.equal(stair.value, 0.095);
  assert.deepEqual([(stair.distribution as { min: number }).min, (stair.distribution as { max: number }).max], [0.06, 0.13]);
  assert.ok(!IDS.includes("ss_cost_saving_share"), "the second-stair share is read from single_stair.yaml, not repeated");
});

test("shareAtLeast mirrors pipeline/lot_size_cap_bins.py share_at_least (catches a TS and Python split)", () => {
  // Values printed by the Python function for the same bins (the 'missing' key is ignored by both).
  const bins = { lt_0115: 10, b0115_025: 30, b025_1: 25, b1_10: 20, ge_10: 5, missing: 99 };
  const want: [number, number][] = [[3000, 0.9242432763627878], [5009, 0.8888943952964248], [6000, 0.8114316526076681],
    [6498.3866769659335, 0.7771790168602678], [10000, 0.5921542604174111], [20000, 0.4337505491742805], [50000, 0.26447063705504864], [1e6, 0.035504881726874306]];
  for (const [t, s] of want) assert.ok(Math.abs(shareAtLeast(bins, t) - s) < 1e-12, `${t}: ${shareAtLeast(bins, t)} vs ${s}`);
  assert.equal(LOT_BINS_ACRES.length, 5);
  // The uniform sensitivity shape gives a different share inside a bin and the same share at an edge.
  assert.notEqual(shareAtLeast(bins, 6000, "uniform"), shareAtLeast(bins, 6000));
  assert.ok(Math.abs(shareAtLeast(bins, 0.25 * 43560, "uniform") - shareAtLeast(bins, 0.25 * 43560)) < 1e-12);
});

test("geometry of T: closed form at central values (house width binds, 51.0 ft, about 6,498 sq ft) and for a depth-bound lot", () => {
  const g = geometryAt(CENTRAL, 0);
  const t = smallestLotForAdu(OFFICIAL_SETBACKS, g);
  assert.equal(t.binding, "house width");
  const w = Math.sqrt(1200 / 1.25) + 20;
  assert.ok(Math.abs(t.widthFt - w) < 1e-9 && Math.abs(t.sqft - 2.5 * w * w) < 1e-6);
  assert.equal(Math.round(t.sqft), 6498);
  // A long, narrow lot with a small house: depth binds; T = r ((F + q sqrt(H/q) + e + sqrt(A) + r_a) / r)^2.
  const deep: LotGeometry = { ...g, houseFootprint: 800, houseAspect: 2, localSideSetback: 5, localRearSetback: 30, lotDepthToWidth: 1.5, frontSetback: 40 };
  const depth = (rear: number) => 40 + 2 * Math.sqrt(400) + 10 + Math.sqrt(600) + rear;
  const tl = smallestLotForAdu(OFFICIAL_SETBACKS, deep), tb = smallestLotForAdu(BILL, deep), tn = smallestLotForAdu(NONE, deep);
  assert.equal(tl.binding, "depth");
  assert.ok(Math.abs(tl.sqft - 1.5 * (depth(30) / 1.5) ** 2) < 1e-6);
  assert.ok(Math.abs(tb.sqft - 1.5 * (depth(4) / 1.5) ** 2) < 1e-6, "the cap lowers only the ADU rear setback");
  assert.ok(Math.abs(tn.sqft - 1.5 * (depth(0) / 1.5) ** 2) < 1e-6);
  // The cap never raises a local setback below the cap, and touches only the ADU.
  assert.deepEqual(aduSetbacks(BILL, { ...g, localSideSetback: 3, localRearSetback: 2 }), { side: 3, rear: 2 });
  assert.deepEqual(aduSetbacks(BILL, g), { side: 4, rear: 4 });
});

test("setbacks: official g = 1; the bill setting gives g = 1 exactly at central values (a build giving another value fails)", () => {
  for (const cls of CLASSES) {
    const bins = binsForClass(CENTRAL, cls, 0), g = geometryAt(CENTRAL, 0);
    assert.equal(setbackRoomFactor(bins, OFFICIAL_SETBACKS, g), 1);
    assert.equal(setbackRoomFactor(bins, BILL, g), 1);
    assert.equal(setbackRoomFactor(bins, NONE, g), 1, "house width binds even with no ADU setback");
    for (const v of setbackRoomFactorDraws(DRAWS, cls, OFFICIAL_SETBACKS, N)) assert.equal(v, 1);
  }
});

test("setbacks across draws: g(bill) >= 1, above 1 only where an ADU setback binds; smaller setbacks never lower g", () => {
  let above = 0;
  for (const cls of CLASSES) {
    const gb = setbackRoomFactorDraws(DRAWS, cls, BILL, N), gn = setbackRoomFactorDraws(DRAWS, cls, NONE, N);
    for (let d = 0; d < N; d++) {
      const binding = smallestLotForAdu(OFFICIAL_SETBACKS, geometryAt(DRAWS, d)).binding;
      assert.ok(gb[d]! >= 1, `draw ${d}`);
      if (gb[d]! > 1) { above++; assert.notEqual(binding, "house width", `draw ${d}: g > 1 while the house width binds`); }
      if (binding === "house width") assert.equal(gb[d], 1);
      assert.ok(gn[d]! >= gb[d]!, `draw ${d}: no setback below the 4 ft cap`);
    }
  }
  assert.ok(above > 0, "the cap opens lots in some draws (depth-bound lots)");
  // A sweep of the cap from 15 ft down to 0: T never rises.
  for (let d = 0; d < 200; d++) {
    const g = geometryAt(DRAWS, d);
    let prev = Infinity;
    for (let cap = 15; cap >= 0; cap -= 0.5) {
      const t = smallestLotForAdu(BILL, { ...g, billSetbackCap: cap }).sqft;
      assert.ok(t <= prev + 1e-9, `draw ${d} cap ${cap}`);
      prev = t;
    }
  }
});

test("eligibility: official setting leaves every room-share draw identical; g x room never exceeds 1; input unchanged", () => {
  const room = Float64Array.from({ length: N }, (_, d) => (d % 97) / 96);
  const before = Float64Array.from(room);
  const same = roomShareWithSetbacks(room, setbackRoomFactorDraws(DRAWS, "suburban", OFFICIAL_SETBACKS, N));
  for (let d = 0; d < N; d++) assert.ok(Object.is(same[d], room[d]), `draw ${d}`);
  const out = roomShareWithSetbacks(room, setbackRoomFactorDraws(DRAWS, "suburban", NONE, N));
  for (let d = 0; d < N; d++) assert.ok(out[d]! <= 1 && out[d]! >= room[d]!, `draw ${d}`);
  assert.deepEqual(room, before);
  assert.throws(() => roomShareWithSetbacks(room, new Float64Array(3)));
});

test("max_stories: homes per lot non-decreasing in stories, never above homes per lot; floor area <= stories x lot x coverage", () => {
  for (let d = 0; d < 300; d++) {
    for (const u of [2, 4, 6]) {
      const b = buildingFitAt(DRAWS, d, u);
      for (let i = 0; i <= 60; i++) {
        const lot = 1000 * Math.exp((i / 60) * Math.log(4356)); // 1,000 sq ft to 100 acres
        let prev = -1;
        for (const s of [1, 2, 3, 4, 5, 6]) {
          const h = homesOnLot(lot, s, b);
          assert.ok(h.homes >= prev && h.homes <= u && Number.isInteger(h.homes), `draw ${d} lot ${lot} stories ${s}`);
          assert.ok(h.floorArea <= s * lot * b.coverage + 1e-9, `draw ${d} lot ${lot} stories ${s}: floor area`);
          prev = h.homes;
        }
      }
      const bins = binsForClass(DRAWS, "rural", d);
      const f = [1, 2, 3, 4].map((s) => homesThatFit(bins, s, b, 50));
      for (let k = 1; k < f.length; k++) assert.ok(f[k]! >= f[k - 1]! && f[k]! <= u, `draw ${d}: f ${f}`);
    }
  }
});

test("max_stories: official factor is exactly 1 in every draw; 4 stories >= 1 >= 1 story; a tiny lot fits nothing", () => {
  const units = new Float64Array(N).fill(4);
  for (const cls of CLASSES) {
    for (const v of storiesFactorDraws(DRAWS, cls, OFFICIAL_STORIES, units, N)) assert.equal(v, 1);
    const bins = binsForClass(CENTRAL, cls, 0), b = buildingFitAt(CENTRAL, 0, 4);
    assert.equal(storiesFactor(bins, 3, b), 1);
    assert.ok(storiesFactor(bins, 4, b) >= 1 && storiesFactor(bins, 1, b) < 1 && storiesFactor(bins, 2, b) <= 1);
  }
  // Central values. A 1,000 sq ft lot is 20 ft by 50 ft: two 10 ft side setbacks leave no width, so nothing fits.
  const b = buildingFitAt(CENTRAL, 0, 4);
  assert.deepEqual(homesOnLot(1000, 3, b), { homes: 0, footprint: 0, floorArea: 0 });
  // A 10,000 sq ft lot is 63.2 ft by 158.1 ft; the envelope (43.2 x 123.1 = 5,325 sq ft) exceeds coverage (3,500 sq ft),
  // so 1 story holds floor(3,500 / 1,004) = 3 homes and 3 stories hold min(4, 10) = 4.
  assert.equal(homesOnLot(10000, 1, b).footprint, 0.35 * 10000);
  assert.equal(homesOnLot(10000, 1, b).homes, 3);
  assert.equal(homesOnLot(10000, 3, b).homes, 4);
  // A 4,000 sq ft lot is 40 ft by 100 ft: with the principal building's 25 ft rear setback the envelope is
  // 20 x (100 - 25 - 25) = 1,000 sq ft, below coverage 1,400, so 2 stories hold 1 home and 3 stories hold 2.
  assert.ok(Math.abs(homesOnLot(4000, 2, b).footprint - 1000) < 1e-9);
  assert.equal(homesOnLot(4000, 2, b).homes, 1);
  assert.equal(homesOnLot(4000, 3, b).homes, 2);
  // The building uses the principal rear setback, never the ADU's (coordinator ruling, D-382).
  const swapped: Draws = new Map(CENTRAL);
  swapped.set("f4_local_rear_setback_ft", Float64Array.of(4));
  assert.deepEqual(buildingFitAt(swapped, 0, 4), b);
  assert.equal(b.rearSetback, 25);
});

test("storyCostFactor: 1 up to 3 stories; above 3, 1 + s x (premium + second stair), the stair skipped where single_stair covers the height", () => {
  for (const st of [1, 2, 3]) assert.equal(storyCostFactor(st, null, 0.03, 0.095, 1), 1);
  assert.equal(storyCostFactor(4, null, 0.03, 0.095, 1), 1 + 0.03 + 0.095);
  assert.equal(storyCostFactor(4, null, 0.03, 0.095, 0.5), 1 + 0.5 * (0.03 + 0.095));
  assert.equal(storyCostFactor(4, null, 0.03, 0.095, 0), 1, "no project uses the height: no cost");
  assert.equal(storyCostFactor(4, 4, 0.03, 0.095, 1), 1 + 0.03);
  assert.equal(storyCostFactor(4, 6, 0.03, 0.095, 1), 1 + 0.03);
  assert.equal(storyCostFactor(5, 4, 0.03, 0.095, 1), 1 + 0.03 + 0.095, "a 4-story single-stair rule does not cover 5 stories");
  assert.ok(storyCostFactor(4, null, 0.03, 0.095, 0.4) > storyCostFactor(4, 4, 0.03, 0.095, 0.4));
});

test("F1: s, the share of projects that gain homes from a 4th story, by hand on one-bin lots and in [0, 1] across draws", () => {
  const b = buildingFitAt(CENTRAL, 0, 4);
  // Every lot 0.25 to 1 acre (10,890 to 43,560 sq ft): coverage gives at least 3,811 sq ft of footprint, 3 stories
  // already hold the 4 homes allowed, so a 4th story adds none: s = 0.
  assert.equal(storyCostShare({ b025_1: 1 }, 4, b), 0);
  // With 6 homes allowed, some 0.115 to 0.25 acre lots gain a home from a 4th story; check s against a direct count.
  const b6 = buildingFitAt(CENTRAL, 0, 6);
  const bins = { b0115_025: 1 };
  let num = 0, den = 0;
  for (let i = 0; i < 400; i++) {
    const a = Math.exp(Math.log(0.115) + ((i + 0.5) * (Math.log(0.25) - Math.log(0.115))) / 400) * 43560;
    const t = homesOnLot(a, 4, b6).homes;
    if (t < 2) continue;
    den++;
    if (t > homesOnLot(a, 3, b6).homes) num++;
  }
  assert.ok(num > 0 && num < den);
  assert.ok(Math.abs(storyCostShare(bins, 4, b6) - num / den) < 1e-12);
  assert.equal(storyCostShare(bins, 3, b6), 0);
  for (const cls of CLASSES) {
    const units = Float64Array.from({ length: 200 }, (_, d) => 2 + (d % 5));
    for (const v of storyCostShareDraws(DRAWS, cls, 4, units, 200)) assert.ok(v >= 0 && v <= 1);
    for (const v of storyCostShareDraws(DRAWS, cls, 3, units, 200)) assert.equal(v, 0);
  }
});

test("F2: homes per project = min(u x k, maxUnits); never above the building's largest size, equal to u at k = 1", () => {
  assert.equal(homesPerProject(4, 1, 6), 4);
  assert.equal(homesPerProject(6, 1.006, 6), 6);
  assert.equal(homesPerProject(4, 0.85, 6), 4 * 0.85);
  for (let d = 0; d < 200; d++) {
    for (const u of [2, 4, 6]) {
      const b = buildingFitAt(DRAWS, d, u);
      for (const st of [1, 2, 4]) {
        const k = storiesFactor(binsForClass(DRAWS, "suburban", d), st, b);
        const h = homesPerProject(u, k, 6);
        assert.ok(h <= 6 && h <= u * k + 1e-12 && h >= 0, `draw ${d} u ${u} stories ${st}: ${h}`);
      }
    }
  }
});

test("every setbacks setting is handled; settings and official values are the register's", () => {
  const reg = parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; settings: { official: unknown; values: unknown[] } }[] };
  const sb = reg.levers.find((l) => l.id === "setbacks")!.settings, ms = reg.levers.find((l) => l.id === "max_stories")!.settings;
  assert.deepEqual([...SETBACK_SETTINGS], sb.values);
  assert.equal(OFFICIAL_SETBACKS, sb.official);
  assert.equal(OFFICIAL_STORIES, ms.official);
  const g = geometryAt(CENTRAL, 0);
  for (const s of SETBACK_SETTINGS) assert.ok(smallestLotForAdu(s, g).sqft > 0);
  assert.throws(() => aduSetbacks("other" as never, g));
});

test("D-384 draws: two-piece uniform puts half the mass on each side of the central value; lot_fit draws follow it", () => {
  // The shared sampler (model/src/rng.ts): u below 0.5 maps onto the lower half, u at or above 0.5 onto the upper half.
  const at = (u: number, dist: Distribution) => sample(dist, Number.NaN, () => u);
  assert.equal(at(0, { type: "two_piece_uniform", min: 15, median: 25, max: 35 }), 15);
  assert.equal(at(0.25, { type: "two_piece_uniform", min: 15, median: 25, max: 35 }), 20);
  assert.equal(at(0.5, { type: "two_piece_uniform", min: 15, median: 25, max: 35 }), 25);
  assert.equal(at(0.75, { type: "two_piece_uniform", min: 4, median: 10, max: 35 }), 22.5);
  const bad = { ...FILE, parameters: [{ ...FILE.parameters[0]!, value: 1, distribution: { type: "two_piece_uniform" as const, min: 5, median: 1, max: 9 } }] };
  assert.ok(validateAssumptions(bad, "bad").length > 0, "a median outside its range is refused");
  const big = drawParameters([FILE], IDS, 20000, 7);
  let ranged = 0;
  for (const p of FILE.parameters) {
    const x = big.get(p.id)!;
    const t = p.distribution;
    if (t.type === "fixed") { assert.ok(x.every((v) => v === p.value), `${p.id}: fixed`); continue; }
    assert.equal(t.type, "two_piece_uniform", p.id);
    if (t.type !== "two_piece_uniform") continue;
    ranged++;
    const below = x.filter((v) => v < p.value).length / x.length, above = x.filter((v) => v > p.value).length / x.length;
    assert.ok(x.every((v) => v >= t.min && v <= t.max), `${p.id}: inside its range`);
    if (t.min < p.value) assert.ok(Math.abs(below - 0.5) < 0.02, `${p.id}: ${below} below central`);
    if (t.max > p.value) assert.ok(Math.abs(above - 0.5) < 0.02, `${p.id}: ${above} above central`);
  }
  assert.equal(ranged, 12, "every ranged lot_fit input is a two-piece uniform");
});

test("height is optional: with the better of the 3-story and taller forms, missing-middle output is non-decreasing in stories", () => {
  // Synthetic pro forma: the share that pencils moves with the cost ratio as in runMissingMiddleBenchmark
  // (pencilAfterCostRatio); output per lot = pencil x (homes per project - 1).
  let biteWithoutChoice = 0;
  for (const p0 of [0.05, 0.2, 0.5, 0.8]) for (const sigma of [0.3, 0.6, 1.5]) for (const premium of [0, 0.03, 0.1]) for (const stair of [0.06, 0.13])
    for (const u of [2, 4, 6]) for (const cls of CLASSES) {
      const b = buildingFitAt(CENTRAL, 0, u), bins = binsForClass(CENTRAL, cls, 0);
      const form = (st: number) => ({
        pencil: pencilAfterCostRatio(p0, 1 / storyCostFactor(st, null, premium, stair, 1), sigma),
        homesPerProject: homesPerProject(u, storiesFactor(bins, st, b), 6),
      });
      const official = form(3);
      let prev = -Infinity;
      for (const st of [1, 2, 3, 4]) {
        const f = chooseStoryForm(st, official, form(st));
        const out = f.pencil * (f.homesPerProject - 1);
        assert.ok(out >= prev - 1e-12, `p0 ${p0} sigma ${sigma} premium ${premium} stair ${stair} u ${u} ${cls}: ${st} stories ${out} < ${prev}`);
        prev = out;
        if (st === 4) {
          const raw = form(4), off = official.pencil * (official.homesPerProject - 1);
          if (raw.pencil * (raw.homesPerProject - 1) < off - 1e-12) biteWithoutChoice++;
          assert.ok(out >= off - 1e-12);
        }
      }
    }
  assert.ok(biteWithoutChoice > 0, "without the choice some 4-story cases fall below 3 stories (the rule is needed)");
  // At 3 stories or fewer the setting's own form is used; above, a tie goes to the taller form.
  assert.deepEqual(chooseStoryForm(2, { pencil: 0.5, homesPerProject: 4 }, { pencil: 0.5, homesPerProject: 3 }), { pencil: 0.5, homesPerProject: 3, usesHeight: false });
  assert.deepEqual(chooseStoryForm(4, { pencil: 0.5, homesPerProject: 4 }, { pencil: 0.5, homesPerProject: 4.2 }), { pencil: 0.5, homesPerProject: 4.2, usesHeight: true });
  assert.deepEqual(chooseStoryForm(4, { pencil: 0.5, homesPerProject: 4 }, { pencil: 0.4, homesPerProject: 5 }), { pencil: 0.5, homesPerProject: 4, usesHeight: false });
});
