/**
 * F4 lever single_stair (D-373, D-379): the Pennsylvania what-if rows of SINGLE_STAIR_VARIANTS at 4, 5 and 6 stories.
 * Checks from levers/f4/levers_f4.yaml: "off" is official and gives no increment; the six statute rows are identical
 * in terms and in every output value; channel A (cost, the headline per D-126) at 4 <= 5 <= 6 stories in every county
 * and draw; channel B never enters channel A; channel A never exceeds the small-apartment flow times the uplift.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  SINGLE_STAIR_LEVER_DISCLOSURE, SINGLE_STAIR_LEVER_OFFICIAL, SINGLE_STAIR_LEVER_SETTINGS, SINGLE_STAIR_STATUTE_VARIANTS,
  SINGLE_STAIR_VARIANTS, runSingleStair, singleStairEffect, singleStairLeverVariant,
  type CountyContext, type Draws, type SingleStairTerms, type SingleStairVariant,
} from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
const BASE: Record<string, number | number[]> = {
  ss_cost_saving_share: [0.06, 0.09, 0.11, 0.13], ss_small_building_share: [0.08, 0.128, 0.15, 0.235], ss_midrise_share: [0.2, 0.4, 0.5, 0.7],
  ss_share_4_stories: [0.35, 0.45, 0.5, 0.6], ss_share_5_stories: [0.2, 0.25, 0.3, 0.35], ss_small_lot_gain: [0, 0.05, 0.08, 0.25],
  ss_local_option_adoption_share: [0.05, 0.2, 0.3, 0.6], ss_co_scope_share_urban: 0.5, ss_co_scope_share_suburban: 0.1, ss_co_scope_share_rural: 0,
  ss_noncombustible_share: [0.1, 0.2, 0.3, 0.4], ss_ramp_years: [2, 3, 4, 5],
  land_share_of_cost: [0.1, 0.2, 0.25, 0.3], share_penciling_now: [0.3, 0.45, 0.5, 0.6], yield_dispersion: [0.29, 0.57, 1, 2],
};
const params = (over: Record<string, number | number[]> = {}): Draws =>
  new Map(Object.entries({ ...BASE, ...over }).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
const years = [2027, 2028, 2029, 2030, 2031];
const counties: CountyContext[] = (["urban", "suburban", "rural"] as const).map((k, i) => ({
  geoid: `0000${i}`, name: `T${i}`, sfDetached: 1e5, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.1 + 0.1 * i, densityClass: k, absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]),
  reformReach: { lots: 1, units: 0.7 + 0.1 * i },
}));
const baseline = counties.map((_, i) => years.map((_, h) => fill(500 + 100 * i + 10 * h)));
const run = (variant: SingleStairVariant, p = params(), terms?: SingleStairTerms) =>
  runSingleStair({ counties, baselineCountyYear: baseline, variant, terms, years, draws: D, params: p });
const hash = (x: unknown) => createHash("sha256").update(JSON.stringify(x, (_k, v) => v instanceof Float64Array ? Array.from(v) : v)).digest("hex");

type Lever = { id: string; settings: { official: string; values: (string | number)[] }; disclosure: { limit: string; bias: string } };
const lever = (parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: Lever[] }).levers.find((l) => l.id === "single_stair")!;

test("settings match the register: off (official), 4, 5, 6; disclosure text and bias as registered", () => {
  assert.ok(lever, "single_stair in levers/f4/levers_f4.yaml");
  assert.deepEqual([...SINGLE_STAIR_LEVER_SETTINGS], lever.settings.values);
  assert.equal(SINGLE_STAIR_LEVER_OFFICIAL, "off");
  assert.ok(lever.settings.official.startsWith("off"), lever.settings.official);
  assert.equal(SINGLE_STAIR_LEVER_DISCLOSURE, lever.disclosure.limit);
  assert.equal(lever.disclosure.bias, "unknown");
});

test("off is current law: no row, and the three-story limit (today's IBC) gives zero homes in every county, year and draw", () => {
  assert.equal(singleStairLeverVariant("off"), null);
  for (const v of ["pa_whatif_4", "pa_whatif_5", "pa_whatif_6"] as const) {
    const r = run(v, params(), { ...SINGLE_STAIR_VARIANTS[v], maxStories: 3 as SingleStairTerms["maxStories"] });
    assert.ok(r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u === 0))), v);
    assert.ok(r.costChannel.stateTotalDraws.every((x) => x === 0) && r.smallLotChannel.stateTotalDraws.every((x) => x === 0), v);
  }
  assert.throws(() => singleStairLeverVariant(7 as never), /off, 4, 5 or 6/);
});

test("settings 4, 5, 6 pick statewide Pennsylvania rows with no statute id and any construction type", () => {
  for (const s of [4, 5, 6] as const) {
    const v = singleStairLeverVariant(s)!;
    assert.equal(v, `pa_whatif_${s}`);
    const t = SINGLE_STAIR_VARIANTS[v];
    assert.equal(t.maxStories, s);
    assert.equal(t.coverage, "statewide");
    assert.equal(t.noncombustibleOnly, false);
    assert.deepEqual(t.register, []);
    assert.match(t.label, /Pennsylvania has no single-stair bill in the library/);
  }
});

test("the six statute rows are unchanged in terms and in every output value (pinned from the pre-lever code)", () => {
  assert.deepEqual([...SINGLE_STAIR_STATUTE_VARIANTS], ["mt_sb213", "nh_sb282", "co_hb1273", "tn_sb2834", "tx_sb2835", "id_h706"]);
  assert.deepEqual(Object.keys(SINGLE_STAIR_VARIANTS), [...SINGLE_STAIR_STATUTE_VARIANTS, "pa_whatif_4", "pa_whatif_5", "pa_whatif_6"]);
  const six = Object.fromEntries(SINGLE_STAIR_STATUTE_VARIANTS.map((v) => [v, SINGLE_STAIR_VARIANTS[v]]));
  assert.equal(createHash("sha256").update(JSON.stringify(six)).digest("hex"), "1640184b97a9c1a3c7f12a2599c1a0c0ae40f6f8dec6c2f9007f5103d5baa59a");
  const pinned: Record<string, string> = {
    mt_sb213: "f1dc109228573f75396313484cff44ff194039dac8eb561b7c379487c0831c17",
    nh_sb282: "771b248f6acfd7fb005838e0b3a14d9a3ef334c24c2dba2d06eac3ca5bdce810",
    co_hb1273: "9ba5a356cfa4cc79d7ec830e92d3baaafe9f9318adf3f4bc0a53f793122066b6",
    tn_sb2834: "a6f8c86c90b87b8e6658c22b03e5674e9578128dad79e9e8f88af923ab839d40",
    tx_sb2835: "bc54c1b11938af989c8248b0ad3f8de17d7934264f30a037f71bb2401d180f73",
    id_h706: "7bf09d9e38768bc38cd7951d6e4f4f408cc3b40299acdd2cd83e8727b9dc99fd",
  };
  for (const v of SINGLE_STAIR_STATUTE_VARIANTS) assert.equal(hash(run(v)), pinned[v], `${v}: output changed`);
});

test("no new mechanism: the Pennsylvania rows equal the statewide statute rows with the same story limit", () => {
  const same = (a: SingleStairVariant, b: SingleStairVariant) => {
    const x = run(a), y = run(b);
    assert.deepEqual(x.countyYearDraws, y.countyYearDraws, `${a} vs ${b}`);
    assert.deepEqual(x.costChannel.countyYearDraws, y.costChannel.countyYearDraws, `${a} vs ${b} cost`);
  };
  same("pa_whatif_6", "mt_sb213");
  same("pa_whatif_4", "nh_sb282");
});

test("channel A (the headline) at 4 <= 5 <= 6 stories in every county, year and draw, and strictly higher with a saving", () => {
  for (const p of [params(), params({ ss_share_4_stories: 0.6, ss_share_5_stories: 0.35 }), params({ ss_share_4_stories: 0.35, ss_share_5_stories: 0.2 })]) {
    const [a4, a5, a6] = ([4, 5, 6] as const).map((s) => run(singleStairLeverVariant(s)!, p).costChannel.countyYearDraws!);
    for (let i = 0; i < counties.length; i++) for (let h = 0; h < years.length; h++) for (let d = 0; d < D; d++) {
      assert.ok(a4![i]![h]![d]! <= a5![i]![h]![d]! + 1e-12, `4 <= 5, county ${i} year ${h} draw ${d}`);
      assert.ok(a5![i]![h]![d]! <= a6![i]![h]![d]! + 1e-12, `5 <= 6, county ${i} year ${h} draw ${d}`);
      assert.ok(a4![i]![h]![d]! < a6![i]![h]![d]!, `6 > 4 when some flow is at 5-6 stories, county ${i} year ${h} draw ${d}`);
    }
  }
});

test("channel B never enters the headline: channel A is unchanged by the small-lot gain, and the total is A + B", () => {
  const lo = params({ ss_small_lot_gain: 0 }), hi = params({ ss_small_lot_gain: 0.25 });
  for (const s of [4, 5, 6] as const) {
    const v = singleStairLeverVariant(s)!;
    const a = run(v, lo), b = run(v, hi);
    assert.deepEqual(a.costChannel.countyYearDraws, b.costChannel.countyYearDraws, `${v}: small-lot gain moved channel A`);
    assert.ok(b.smallLotChannel.stateTotalDraws.every((x) => x > 0), `${v}: channel B reported apart`);
    for (let d = 0; d < D; d++) {
      assert.ok(Math.abs(b.costChannel.stateTotalDraws[d]! + b.smallLotChannel.stateTotalDraws[d]! - b.stateTotalDraws[d]!) < 1e-9, v);
      assert.ok(b.costChannel.stateTotalDraws[d]! < b.stateTotalDraws[d]!, `${v}: headline excludes channel B`);
    }
  }
});

test("channel A never exceeds the small-apartment flow times the largest uplift; never negative", () => {
  const p = params();
  const eff = singleStairEffect(p, D);
  const maxUp = Math.max(...eff.uplift);
  for (const s of [4, 5, 6] as const) {
    const r = run(singleStairLeverVariant(s)!, p);
    for (let i = 0; i < counties.length; i++) for (let h = 0; h < years.length; h++) for (let d = 0; d < D; d++) {
      const flow = baseline[i]![h]![d]! * counties[i]!.shareMultiUnit * p.get("ss_small_building_share")![d]!;
      const a = r.costChannel.countyYearDraws![i]![h]![d]!;
      assert.ok(a >= 0, `negative, ${s} stories`);
      assert.ok(a <= flow * eff.uplift[d]! + 1e-9, `above flow × own-draw uplift, ${s} stories county ${i} year ${h} draw ${d}`);
      assert.ok(a <= flow * maxUp + 1e-9, `above flow × largest uplift, ${s} stories`);
    }
  }
});
