/** Single-stair buildings (E-086): closed form, coverage, story limits, directions, ranges, register verdicts. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isWithdrawn, WITHDRAWN_VARIANTS } from "../../cli/withdrawn-variants.ts";
import { parse } from "yaml";
import {
  SINGLE_STAIR_VARIANTS, addedFloorsFactor, pencilAfterCostRatio, ramp, runSingleStair, singleStairEffect, storyReach,
  validateAssumptions, type AssumptionFile, type CountyContext, type Draws, type SingleStairVariant,
} from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    ss_cost_saving_share: [0.06, 0.09, 0.11, 0.13], ss_small_building_share: [0.08, 0.128, 0.15, 0.235], ss_midrise_share: [0.2, 0.4, 0.5, 0.7],
    ss_share_4_stories: [0.35, 0.45, 0.5, 0.6], ss_share_5_stories: [0.2, 0.25, 0.3, 0.35], ss_small_lot_gain: [0, 0.05, 0.08, 0.25],
    ss_local_option_adoption_share: [0.05, 0.2, 0.3, 0.6], ss_co_scope_share_urban: 0.5, ss_co_scope_share_suburban: 0.1, ss_co_scope_share_rural: 0,
    ss_noncombustible_share: [0.1, 0.2, 0.3, 0.4], ss_ramp_years: [2, 3, 4, 5],
    land_share_of_cost: [0.1, 0.2, 0.25, 0.3], share_penciling_now: [0.3, 0.45, 0.5, 0.6], yield_dispersion: [0.29, 0.57, 1, 2], ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const county = (extra: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "00001", name: "Test", sfDetached: 100000, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.3, densityClass: "urban", absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const years = [2027, 2028, 2029, 2030, 2031];
const baseline = (n: number, perYear = 1000) => Array.from({ length: n }, () => years.map(() => fill(perYear)));
const ALL = Object.keys(SINGLE_STAIR_VARIANTS) as SingleStairVariant[];
const run = (variant: SingleStairVariant, c: CountyContext[], p = params(), terms = SINGLE_STAIR_VARIANTS[variant]) =>
  runSingleStair({ counties: c, baselineCountyYear: baseline(c.length), variant, terms, years, draws: D, params: p });

test("story reach and added floors: 3 stories reach nothing, 6 reach everything, monotone in the limit", () => {
  assert.equal(storyReach(3, 0.5, 0.3), 0);
  assert.equal(storyReach(4, 0.5, 0.3), 0.5);
  assert.ok(Math.abs(storyReach(5, 0.5, 0.3) - 0.8) < 1e-12);
  assert.equal(storyReach(6, 0.5, 0.3), 1);
  assert.equal(addedFloorsFactor(3), 0);
  assert.ok(Math.abs(addedFloorsFactor(4) - 1 / 3) < 1e-12);
  assert.equal(addedFloorsFactor(6), 1);
});

test("closed form (MT, statewide 6 stories): flow × (midrise × uplift + small-lot gain) × ramp × absorption", () => {
  const p = params(), c = county();
  const r = run("mt_sb213", [c], p);
  const g = (id: string, d: number) => p.get(id)![d]!;
  for (let d = 0; d < D; d++) {
    const cut = g("ss_cost_saving_share", d) * (1 - g("land_share_of_cost", d));
    const up = pencilAfterCostRatio(g("share_penciling_now", d), 1 / (1 - cut), g("yield_dispersion", d)) / g("share_penciling_now", d) - 1;
    const flow = 0.3 * g("ss_small_building_share", d);
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * flow * (g("ss_midrise_share", d) * up + g("ss_small_lot_gain", d)) * ramp(h + 1, g("ss_ramp_years", d)) * c.absorptionDraws![d]!;
      const got = r.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * Math.max(1, want), `draw ${d} year ${h}: ${got} vs ${want}`);
    }
  }
});

test("outputs never negative; cost cut inside the saving share; uplift ≥ 0; channels add up", () => {
  const cs = (["urban", "suburban", "rural"] as const).map((k, i) => county({ geoid: `0000${i}`, densityClass: k }));
  const p = params();
  for (const v of ALL) {
    const r = run(v, cs, p);
    assert.ok(r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0))), v);
    for (let d = 0; d < D; d++) {
      assert.ok(r.effect.costCut[d]! >= 0 && r.effect.costCut[d]! <= p.get("ss_cost_saving_share")![d]! + 1e-15, v);
      assert.ok(r.effect.uplift[d]! >= 0, v);
      assert.ok(Math.abs(r.costChannel.stateTotalDraws[d]! + r.smallLotChannel.stateTotalDraws[d]! - r.stateTotalDraws[d]!) < 1e-6, v);
    }
  }
});

test("no coverage, or no saving and no small-lot gain, gives no homes", () => {
  const rural = run("co_hb1273", [county({ densityClass: "rural" })]);
  assert.ok(rural.stateTotalDraws.every((x) => x === 0), "CO reaches no rural county");
  const zero = params({ ss_cost_saving_share: 0, ss_small_lot_gain: 0 });
  for (const v of ALL) assert.ok(run(v, [county()], zero).stateTotalDraws.every((x) => Math.abs(x) < 1e-12), v);
  const none = params({ ss_local_option_adoption_share: 0 });
  for (const v of ["tn_sb2834", "tx_sb2835", "id_h706"] as const) assert.ok(run(v, [county()], none).stateTotalDraws.every((x) => x === 0), v);
  assert.ok(run("mt_sb213", [county({ shareMultiUnit: 0 })]).stateTotalDraws.every((x) => x === 0), "no multi-unit permits, no homes");
});

test("direction: a higher story limit, a bigger saving or statewide coverage never lowers homes", () => {
  for (const v of ALL) {
    const t = SINGLE_STAIR_VARIANTS[v];
    const base = run(v, [county()]);
    for (const s of [3, 4, 5, 6] as const) {
      const r = run(v, [county()], params(), { ...t, maxStories: s as 4 | 5 | 6 });
      const up = run(v, [county()], params(), { ...t, maxStories: Math.min(6, s + 1) as 4 | 5 | 6 });
      for (let d = 0; d < D; d++) assert.ok(r.stateTotalDraws[d]! <= up.stateTotalDraws[d]! + 1e-9, `${v} ${s}`);
    }
    const big = run(v, [county()], params({ ss_cost_saving_share: [0.07, 0.1, 0.12, 0.14] }));
    for (let d = 0; d < D; d++) assert.ok(big.stateTotalDraws[d]! >= base.stateTotalDraws[d]! - 1e-9, v);
    const mt = run("mt_sb213", [county()]);
    for (let d = 0; d < D; d++) assert.ok(base.stateTotalDraws[d]! <= mt.stateTotalDraws[d]! + 1e-9, `${v} vs mt_sb213`);
  }
});

test("the effect alone: zero saving gives zero cut and zero uplift", () => {
  const e = singleStairEffect(params({ ss_cost_saving_share: 0 }), D);
  for (let d = 0; d < D; d++) { assert.equal(e.costCut[d], 0); assert.equal(e.uplift[d], 0); }
});

test("statute terms: register ids exist with verdict verified; the ROAD Act is not a variant; parameter file valid", () => {
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; claims: { verdict: string }[] }[] };
  const verdicts = new Map(reg.statutes.map((x) => [x.id, new Set(x.claims.map((c) => c.verdict))]));
  for (const [k, t] of Object.entries(SINGLE_STAIR_VARIANTS)) {
    for (const id of t.register) {
      // D-444: a withdrawn variant's register entry is gone (its text came from a refused page) and the variant is not run
      if (isWithdrawn("single-stair", k)) { assert.ok(!verdicts.has(id) && WITHDRAWN_VARIANTS["single-stair"]!.register.includes(id), `${k}: ${id}`); continue; }
      const v = verdicts.get(id);
      assert.ok(v, `${k}: ${id} not in the register`);
      assert.ok([...v].every((x) => x === "verified"), `${k}: ${id} verdicts ${[...v]}`);
    }
  }
  assert.ok(!Object.values(SINGLE_STAIR_VARIANTS).some((t) => t.register.some((id) => id.startsWith("US-"))), "federal guidelines are not law to encode");
  assert.equal(SINGLE_STAIR_VARIANTS.nh_sb282.maxStories, 4);
  assert.equal(SINGLE_STAIR_VARIANTS.co_hb1273.maxStories, 5);
  assert.equal(SINGLE_STAIR_VARIANTS.tn_sb2834.maxStories, 5, "narrower reading of 'less than six'");
  assert.equal(SINGLE_STAIR_VARIANTS.co_hb1273.noncombustibleOnly, true);
  const file = parse(readFileSync("assumptions/levers/single_stair.yaml", "utf8")) as AssumptionFile;
  assert.deepEqual(validateAssumptions(file, "single_stair.yaml"), []);
  const p = new Map(file.parameters.map((q) => [q.id, q]));
  assert.ok(p.get("ss_share_4_stories")!.distribution.type === "uniform");
  const max = (id: string) => (p.get(id)!.distribution as { max: number }).max;
  assert.ok(max("ss_share_4_stories") + max("ss_share_5_stories") <= 1, "story shares never exceed one");
});

test("closed form per coverage rule: NH (reach s4, floors 1/3), CO (urban × noncombustible; rural 0; no class throws), local option, reform reach", () => {
  const p = params();
  const g = (id: string, d: number) => p.get(id)![d]!;
  const one = (v: SingleStairVariant, c: CountyContext, cov: (d: number) => number, reach: (d: number) => number, floors: number) => {
    const r = run(v, [c], p);
    for (let d = 0; d < D; d++) {
      const cut = g("ss_cost_saving_share", d) * (1 - g("land_share_of_cost", d));
      const up = pencilAfterCostRatio(g("share_penciling_now", d), 1 / (1 - cut), g("yield_dispersion", d)) / g("share_penciling_now", d) - 1;
      const flow = c.shareMultiUnit * g("ss_small_building_share", d) * cov(d);
      const want = 1000 * flow * (g("ss_midrise_share", d) * reach(d) * up + g("ss_small_lot_gain", d) * floors) * ramp(1, g("ss_ramp_years", d))
        * c.absorptionDraws![d]! * (c.reformReach?.units ?? 1);
      assert.ok(Math.abs(r.countyYearDraws![0]![0]![d]! - want) <= 1e-9 * Math.max(1, want), `${v} draw ${d}`);
    }
  };
  one("nh_sb282", county(), () => 1, (d) => g("ss_share_4_stories", d), 1 / 3);
  one("co_hb1273", county(), (d) => 0.5 * g("ss_noncombustible_share", d), (d) => g("ss_share_4_stories", d) + g("ss_share_5_stories", d), 2 / 3);
  one("co_hb1273", county({ densityClass: "suburban" }), (d) => 0.1 * g("ss_noncombustible_share", d), (d) => g("ss_share_4_stories", d) + g("ss_share_5_stories", d), 2 / 3);
  one("tx_sb2835", county(), (d) => g("ss_local_option_adoption_share", d), () => 1, 1);
  one("mt_sb213", county({ reformReach: { lots: 1, units: 0.5 } }), () => 1, () => 1, 1);
  assert.throws(() => run("co_hb1273", [county({ densityClass: undefined })]), /density class/);
});
