/**
 * Lever opt_out (D-373 section 4.11, D-388): whole municipalities of the frozen county-subdivision table opt out in a
 * seeded order weighted toward towns that restrict ADUs today, until a share of the reached single-family lots is out;
 * an opted-out town keeps the floor share. Each check states what a wrong result would look like.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  makeRng,
  municipality,
  optOutExclusions,
  reachExclusions,
  reformReach,
  restrictiveTowns,
  validateAssumptions,
  wholeMunicipalities,
  type AssumptionFile,
  type CountyHomes,
  type ExcludedPlace,
  type MunicipalPart,
  type OptOutSetting,
  type Reach,
} from "../../model/index.ts";
import { placeSplitShares } from "../../cli/district-increments.ts";

const csv = (path: string) => {
  const [head, ...rows] = readFileSync(path, "utf8").trim().split("\n");
  const cols = head!.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i]!, v])));
};
const parts: MunicipalPart[] = csv("data/frozen/census_cousub_reach/cousub_reach_pa.csv").map((r) => ({
  geoid: r.geoid!, pop2020: Number(r.pop_2020), landSqM: Number(r.aland_m2), sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all),
}));
const counties: CountyHomes = new Map(csv("data/frozen/census_cousub_reach/cousub_reach_county_pa.csv")
  .map((r) => [r.county!, { sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all) }]));
const COUNTIES = [...counties.keys()];
const tracker = JSON.parse(readFileSync("assumptions/local_implementation/42.json", "utf8")) as { municipalities: { geoid: string; sf_detached: number; adu: { status: string } }[] };
const RESTRICTIVE = restrictiveTowns(tracker.municipalities);
// The published SB 1346 exclusion (bills/definitions/sb1346.json), with the ACS place counts the CLI reads.
const SB1346: ExcludedPlace[] = [
  { place: "4260000", county: "42101", placeSfDetached: 63292, countySfDetached: 63292, placeHousingUnits: 748270, countyHousingUnits: 748270 },
  { place: "4261000", county: "42003", placeSfDetached: 70572, countySfDetached: 373731, placeHousingUnits: 161908, countyHousingUnits: 606827 },
];
const SB_PLACES = SB1346.map((e) => e.place);
const reachOf = (m: Map<string, Reach>, c: string) => m.get(c) ?? { lots: 1, units: 1, places: [] };
const opt = (share: number, floor = 0, restrictiveWeight = 2, restrictive: ReadonlySet<string> = RESTRICTIVE): OptOutSetting => ({ share, floor, restrictiveWeight, restrictive });
const sfOf = new Map<string, number>();
for (const p of parts) sfOf.set(municipality(p.geoid), (sfOf.get(municipality(p.geoid)) ?? 0) + p.sfDetached);

test("restrictive towns: tracker ADU status not_adopted or partial only (33 municipalities); adopted and unknown are not weighted", () => {
  assert.equal(RESTRICTIVE.size, 33);
  for (const t of tracker.municipalities) {
    assert.equal(RESTRICTIVE.has(municipality(t.geoid)), t.adu.status === "not_adopted" || t.adu.status === "partial", t.geoid);
  }
  const whole = wholeMunicipalities(parts);
  for (const r of RESTRICTIVE) assert.ok(whole.has(r), `${r} is not a municipality of the frozen table`);
});

test("official 'no opt-out' and share 0 add nothing: the SB 1346 reach is reproduced bit for bit", () => {
  const sb = reformReach(SB1346);
  for (const setting of ["none", opt(0), opt(0, 0.2)] as OptOutSetting[]) {
    const r = optOutExclusions(parts, counties, setting, makeRng(7), SB_PLACES);
    assert.deepEqual(r.rows, []);
    const both = reformReach([...SB1346, ...r.rows]);
    assert.deepEqual([...both.keys()], [...sb.keys()]);
    for (const c of sb.keys()) {
      assert.ok(Object.is(both.get(c)!.lots, sb.get(c)!.lots) && Object.is(both.get(c)!.units, sb.get(c)!.units), c);
    }
  }
  assert.deepEqual(optOutExclusions(parts, counties, opt(0), makeRng(1)).rows, []);
});

test("share 1 with floor 0 gives zero reach in every county, for lots and homes, with or without SB 1346", () => {
  for (const withSb of [false, true]) {
    const r = optOutExclusions(parts, counties, opt(1), makeRng(3), withSb ? SB_PLACES : []);
    const reach = reformReach([...(withSb ? SB1346 : []), ...r.rows]);
    for (const c of COUNTIES) assert.deepEqual([reachOf(reach, c).lots, reachOf(reach, c).units], [0, 0], `${c} (SB 1346 ${withSb})`);
    assert.equal(r.municipalities.length, 2560 - (withSb ? 2 : 0));
  }
  // Municipalities with homes but no single-family detached homes, ordered last (tiny odds), still opt out at share 1,
  // so the homes reach is zero too.
  const noLots = new Set([...sfOf].filter(([, v]) => v === 0).map(([m]) => m));
  assert.ok(noLots.size >= 2);
  const last = optOutExclusions(parts, counties, opt(1, 0, 1e-12, noLots), makeRng(3));
  for (const m of noLots) assert.ok(last.municipalities.includes(m), m);
  const lastReach = reformReach(last.rows);
  for (const c of COUNTIES) assert.equal(reachOf(lastReach, c).units, 0, c);
  // Floor f leaves exactly f of every county's lots.
  const half = reformReach(optOutExclusions(parts, counties, opt(1, 0.5), makeRng(3)).rows);
  for (const c of COUNTIES) assert.ok(Math.abs(reachOf(half, c).lots - 0.5) < 1e-12 && Math.abs(reachOf(half, c).units - 0.5) < 1e-12, c);
});

test("reach is non-increasing in the share (the opted-out set only grows) and non-decreasing in the floor", () => {
  const grid = [0, 0.05, 0.125, 0.25, 0.375, 0.5, 0.7, 0.9, 1];
  for (const seed of [1, 2, 42]) {
    for (const withSb of [false, true]) {
      let prev: { reach: Map<string, Reach>; set: Set<string> } | undefined;
      for (const s of grid) {
        const r = optOutExclusions(parts, counties, opt(s), makeRng(seed), withSb ? SB_PLACES : []);
        const reach = reformReach([...(withSb ? SB1346 : []), ...r.rows]);
        const set = new Set(r.municipalities);
        if (prev) {
          for (const m of prev.set) assert.ok(set.has(m), `seed ${seed}: ${m} opted out at a lower share but not at ${s}`);
          for (const c of COUNTIES) {
            assert.ok(reachOf(reach, c).lots <= reachOf(prev.reach, c).lots + 1e-15 && reachOf(reach, c).units <= reachOf(prev.reach, c).units + 1e-15, `${c} rose at share ${s}`);
          }
        }
        prev = { reach, set };
      }
    }
    let prevF: Map<string, Reach> | undefined;
    for (const f of [0, 0.1, 0.2, 0.35, 0.5, 1]) {
      const reach = reformReach(optOutExclusions(parts, counties, opt(0.4, f), makeRng(seed)).rows);
      if (prevF) for (const c of COUNTIES) assert.ok(reachOf(reach, c).lots >= reachOf(prevF, c).lots - 1e-15, `${c} fell at floor ${f}`);
      prevF = reach;
    }
  }
});

test("the share taken is the setting, by whole municipalities: at least the target, short of it without the last town", () => {
  const total = parts.reduce((t, p) => t + p.sfDetached, 0);
  for (const seed of [1, 9]) {
    for (const s of [0.125, 0.25, 0.375, 0.7]) {
      for (const withSb of [false, true]) {
        const r = optOutExclusions(parts, counties, opt(s), makeRng(seed), withSb ? SB_PLACES : []);
        const reached = total - (withSb ? 63292 + 70572 : 0);
        assert.equal(r.reachedSfDetached, reached);
        assert.ok(r.optedOutSfDetached >= s * reached, `${s}: below the target`);
        const last = sfOf.get(r.municipalities.at(-1)!)!;
        assert.ok(r.optedOutSfDetached - last < s * reached, `${s}: one town more than needed`);
        // The rows hold exactly the opted-out homes, statewide.
        assert.equal(r.rows.reduce((t, e) => t + e.placeSfDetached, 0), r.optedOutSfDetached);
        if (withSb) for (const m of SB_PLACES) assert.ok(!r.municipalities.includes(m), `${m} counted twice`);
      }
    }
  }
});

test("whole municipalities opt out: every county part of an opted-out municipality is in the rows, and no part is listed twice", () => {
  const multi = [...wholeMunicipalities(parts)].filter(([, m]) => m.parts > 1).map(([k]) => k);
  assert.equal(multi.length, 12);
  // Put the 12 multi-county municipalities first (huge odds) so they are all selected.
  const r = optOutExclusions(parts, counties, opt(0.01, 0, 1e12, new Set(multi)), makeRng(5));
  for (const m of multi) assert.ok(r.municipalities.includes(m), m);
  const set = new Set(r.municipalities);
  const expected = parts.filter((p) => set.has(municipality(p.geoid))).map((p) => p.geoid).sort();
  assert.deepEqual(r.rows.map((e) => e.place).sort(), expected);
  assert.equal(new Set(r.rows.map((e) => e.place)).size, r.rows.length);
  assert.doesNotThrow(() => reformReach(r.rows));
});

test("nesting with reach_population: municipalities already out are skipped, so reformReach never sees a part twice", () => {
  const reach = reachExclusions(parts, counties, { minPopulation: 5000 }, SB_PLACES);
  const out = [...SB_PLACES, ...new Set(reach.map((e) => municipality(e.place)))];
  const r = optOutExclusions(parts, counties, opt(0.5), makeRng(11), out);
  const all = reformReach([...SB1346, ...reach, ...r.rows]);
  const before = reformReach([...SB1346, ...reach]);
  for (const c of COUNTIES) assert.ok(reachOf(all, c).lots <= reachOf(before, c).lots + 1e-15, c);
  for (const e of r.rows) assert.ok(!out.includes(municipality(e.place)), e.place);
});

test("restrictive towns opt out more often as their odds rise; at odds 1 they opt out as often as any town", () => {
  const freq = (w: number) => {
    let hits = 0, n = 0;
    for (let seed = 1; seed <= 300; seed++) {
      const set = new Set(optOutExclusions(parts, counties, opt(0.25, 0, w), makeRng(seed)).municipalities);
      for (const m of RESTRICTIVE) { n++; if (set.has(m)) hits++; }
    }
    return hits / n;
  };
  const f1 = freq(1), f2 = freq(2), f4 = freq(4);
  assert.ok(f1 < f2 && f2 < f4, `restrictive opt-out frequency ${f1} ${f2} ${f4} should rise with the odds`);
  // Equal odds: the order is uniform over towns, so each town's chance is about the share of towns taken.
  let taken = 0;
  for (let seed = 1; seed <= 300; seed++) taken += optOutExclusions(parts, counties, opt(0.25, 0, 1), makeRng(seed)).municipalities.length;
  const perTown = taken / 300 / 2560;
  assert.ok(Math.abs(f1 - perTown) < 0.05, `odds 1: restrictive ${f1} against ${perTown} for any town`);
});

test("same seed gives the same towns; another seed gives others; the order does not depend on the share", () => {
  const a = optOutExclusions(parts, counties, opt(0.25), makeRng(42)).municipalities;
  assert.deepEqual(optOutExclusions(parts, counties, opt(0.25), makeRng(42)).municipalities, a);
  assert.notDeepEqual(optOutExclusions(parts, counties, opt(0.25), makeRng(43)).municipalities, a);
  const b = optOutExclusions(parts, counties, opt(0.5), makeRng(42)).municipalities;
  assert.deepEqual(b.slice(0, a.length), a);
  // Nor on the places already excluded: with SB 1346 the towns come in the same order, Philadelphia and Pittsburgh left out.
  const all = optOutExclusions(parts, counties, opt(1), makeRng(42)).municipalities.filter((m) => !SB_PLACES.includes(m));
  assert.deepEqual(optOutExclusions(parts, counties, opt(1), makeRng(42), SB_PLACES).municipalities, all);
});

test("bad settings are refused", () => {
  const rng = makeRng(1);
  assert.throws(() => optOutExclusions(parts, counties, opt(1.2), rng), /share/);
  assert.throws(() => optOutExclusions(parts, counties, opt(-0.1), rng), /share/);
  assert.throws(() => optOutExclusions(parts, counties, opt(0.2, 1.5), rng), /floor/);
  assert.throws(() => optOutExclusions(parts, counties, opt(0.2, 0, 0), rng), /restrictiveWeight/);
  assert.throws(() => optOutExclusions(parts, counties, opt(0.2, 0, 2, new Set(["4299999"])), rng), /not a municipality/);
  assert.throws(() => optOutExclusions(parts, counties, opt(0.2), rng, ["4200361000"]), /not a municipality/);
  assert.throws(() => restrictiveTowns([{ geoid: "4261000", adu: { status: "partial" } }]), /10-digit/);
});

test("assumptions/levers/opt_out.yaml validates and its values equal the register's centrals and ranges", () => {
  const reg0 = (parse(readFileSync("levers/f4/levers_f4.yaml", "utf8")) as { levers: { id: string; disclosure: { limit: string }; inputs: { id: string; central: number; range: number[] }[]; user_settings: { id: string; range: number[] }[] }[] })
    .levers.find((l) => l.id === "opt_out")!;
  const file = parse(readFileSync("assumptions/levers/opt_out.yaml", "utf8")) as AssumptionFile & {
    evidence_label: string; settings: { official: string; user_settings: { id: string; central: number; range: number[] }[]; sensitivities: { id: string; central: number; range: number[] }[] } };
  assert.deepEqual(validateAssumptions(file, "opt_out.yaml"), []);
  assert.equal(file.evidence_label, "assumption-driven: shows direction, not size");
  const f2 = file as unknown as { disclosure: string; selection_seeds: string[] };
  assert.ok(f2.disclosure.startsWith(reg0.disclosure.limit), "the register's disclosure comes first");
  assert.ok(f2.disclosure.includes("does not include which towns opt out"));
  assert.equal(f2.selection_seeds.length, 3);
  assert.equal(file.settings.official, "none");
  const reg = reg0;
  assert.deepEqual(file.parameters.map((p) => p.id).sort(), reg.inputs.map((i) => i.id).sort());
  const ranged = [...file.settings.user_settings, ...file.settings.sensitivities];
  for (const i of reg.inputs) {
    assert.equal(file.parameters.find((p) => p.id === i.id)!.value, i.central, i.id);
    const s = ranged.find((x) => x.id === i.id)!;
    assert.deepEqual([s.central, s.range], [i.central, i.range], i.id);
  }
  assert.deepEqual(file.settings.user_settings.map((u) => [u.id, u.range]), reg.user_settings.map((u) => [u.id, u.range]));
});

const BLOCKS = "data/processed/districts/sld_block_assignment.parquet";
test("district split: districts wholly inside opted-out municipalities get no share (D-381's 10-digit path)", { skip: !existsSync(BLOCKS) && "no block assignment" }, async () => {
  // Lower district 018 lies in Bensalem township (4201705616) and Hulmeville borough (4201736192), Bucks County, by its
  // 2020 populated blocks (tests/model/reach-population-districts.test.ts). Give them overwhelming odds and a share
  // equal to their homes, so exactly they opt out.
  const two = new Set(["4205616", "4236192"]);
  const share = (sfOf.get("4205616")! + sfOf.get("4236192")!) / parts.reduce((t, p) => t + p.sfDetached, 0);
  const r = optOutExclusions(parts, counties, opt(share, 0, 1e12, two), makeRng(1));
  assert.deepEqual([...r.municipalities].sort(), [...two].sort());
  const { outside } = await placeSplitShares("data/processed", [...SB1346, ...r.rows].map((e) => ({ place: e.place, county: e.county })));
  assert.equal(outside.lower.get("42017")!.get("018") ?? 0, 0);
  const total = (m?: Map<string, number>) => [...(m?.values() ?? [])].reduce((a, b) => a + b, 0);
  assert.ok(Math.abs(total(outside.lower.get("42017")) - 1) < 1e-9);
  // The SB 1346 counties keep today's shares.
  const today = await placeSplitShares("data/processed", SB1346);
  assert.deepEqual(outside.lower.get("42003"), today.outside.lower.get("42003"));
  assert.deepEqual(outside.upper.get("42101"), today.outside.upper.get("42101"));
});

test("HB 2185's district reading (districtShare above 0) is refused with an opt-out; other reach settings are not", () => {
  assert.throws(() => optOutExclusions(parts, counties, opt(0.25), makeRng(1), [], { hb2185Homes: 2, districtShare: 0.5 }), /district reading/);
  assert.doesNotThrow(() => optOutExclusions(parts, counties, opt(0.25), makeRng(1), [], { hb2185Homes: 2, districtShare: 0 }));
  assert.doesNotThrow(() => optOutExclusions(parts, counties, opt(0.25), makeRng(1), [], { minPopulation: 5000 }));
  assert.deepEqual(optOutExclusions(parts, counties, "none", makeRng(1), [], { hb2185Homes: 2, districtShare: 0.5 }).rows, []);
});

test("district split with a floor: an opted-out town keeps the floor share of its districts' allocation (coordinator ruling 2)", { skip: !existsSync(BLOCKS) && "no block assignment" }, async () => {
  const two = ["4201705616", "4201736192"]; // Bensalem township and Hulmeville borough, Bucks County; lower district 018 lies wholly in them
  const at = (w?: number) => placeSplitShares("data/processed", [...SB1346, ...two.map((place) => ({ place, county: "42017", ...(w === undefined ? {} : { weight: w }) }))]);
  // Floor 0 (weight 1) is today's full exclusion, bit for bit.
  const full = await at();
  assert.deepEqual(await at(1), full);
  // No opt-out: a weight so small that 1 minus it is 1 in floating point leaves the county's whole-population shares.
  const none = await at(Number.MIN_VALUE);
  const sb = await placeSplitShares("data/processed", SB1346);
  const outsideDistrict = [...none.outside.lower.get("42017")!.keys()].find((d) => d !== "018" && !(full.inside.lower.get("42017")!.get(d)! > 0))!;
  assert.ok(outsideDistrict);
  for (const f of [0.1, 0.2, 0.5]) {
    const s = await at(1 - f);
    const o = s.outside.lower.get("42017")!;
    // Relative to a district wholly outside the towns, district 018 gets f times its share without opt-out.
    const got = o.get("018")! / o.get(outsideDistrict)!;
    const want = f * none.outside.lower.get("42017")!.get("018")! / none.outside.lower.get("42017")!.get(outsideDistrict)!;
    assert.ok(Math.abs(got / want - 1) < 1e-12, `floor ${f}: ${got} against ${want}`);
    const total = (m?: Map<string, number>) => [...(m?.values() ?? [])].reduce((a, b) => a + b, 0);
    assert.ok(Math.abs(total(o) - 1) < 1e-9 && Math.abs(total(s.inside.lower.get("42017")) - 1) < 1e-9);
    // Philadelphia's and Pittsburgh's shares are unchanged.
    for (const ch of ["upper", "lower"] as const) for (const c of ["42003", "42101"]) {
      assert.deepEqual(s.outside[ch].get(c), sb.outside[ch].get(c));
      assert.deepEqual(s.inside[ch].get(c), sb.inside[ch].get(c));
    }
  }
  assert.equal(full.outside.lower.get("42017")!.get("018") ?? 0, 0);
  // Two weights in one county: the inside shares are the towns' own, weighted by weight x 2020 population.
  const popOf = (g: string) => parts.find((p) => p.geoid === g)!.pop2020;
  // Northampton and Middletown townships, Bucks County: both have population in lower district 142.
  const [b, h] = ["4201754688", "4201749120"];
  const inB = (await placeSplitShares("data/processed", [{ place: b!, county: "42017" }])).inside.lower.get("42017")!;
  const inH = (await placeSplitShares("data/processed", [{ place: h!, county: "42017" }])).inside.lower.get("42017")!;
  const [w1, w2] = [0.9, 0.3];
  const mixed = (await placeSplitShares("data/processed", [{ place: b!, county: "42017", weight: w1 }, { place: h!, county: "42017", weight: w2 }])).inside.lower.get("42017")!;
  const den = w1 * popOf(b!) + w2 * popOf(h!);
  for (const d of new Set([...inB.keys(), ...inH.keys()])) {
    const want = (w1 * popOf(b!) * (inB.get(d) ?? 0) + w2 * popOf(h!) * (inH.get(d) ?? 0)) / den;
    assert.ok(Math.abs((mixed.get(d) ?? 0) - want) < 1e-12, `inside share of ${d}`);
    assert.ok(want > 0);
  }
});

test("partial district weights are refused on 7-digit places, outside (0, 1], or twice with different values", async () => {
  await assert.rejects(placeSplitShares("data/processed", [{ place: "4260000", county: "42101", weight: 0.5 }]), /10-digit/);
  await assert.rejects(placeSplitShares("data/processed", [{ place: "4201705616", county: "42017", weight: 0 }]), /\(0, 1\]/);
  await assert.rejects(placeSplitShares("data/processed", [{ place: "4201705616", county: "42017", weight: 1.2 }]), /\(0, 1\]/);
  await assert.rejects(placeSplitShares("data/processed", [{ place: "4201705616", county: "42017", weight: 0.5 }, { place: "4201705616", county: "42017", weight: 0.4 }]), /two different weights/);
});
