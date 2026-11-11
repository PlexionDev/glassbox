/**
 * Lever opt_out (D-388), coordinator rulings on the district path: districtIncrements takes the opt-out through its own
 * `optOut` argument, end to end on Pennsylvania's 2020 blocks and the adopted E-181 file. Bucks (42017), Allegheny
 * (42003, Pittsburgh a basis place) and Philadelphia (42101, a basis place that is its county). Each check states what
 * a wrong result would look like.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { districtIncrements, E181_OPT_OUT_NOTE, optOutOutsideShares, placeSplitShares, type PlaceShares, type Shares } from "../../cli/district-increments.ts";
import * as DI from "../../cli/district-increments.ts";
import { DIGESTS_PRE_I, incrementDigests, splitDigests } from "./opt-out-district-frozen.ts";
import { makeRng, municipality, optOutExclusions, reformReach, type CountyHomes, type ExcludedPlace, type MunicipalPart } from "../../model/index.ts";

const BLOCKS = "data/processed/districts/sld_block_assignment.parquet";
const skip = !existsSync(BLOCKS) && "no block assignment";
const DIR = "data/processed";
const csv = (path: string) => {
  const [head, ...rows] = readFileSync(path, "utf8").trim().split("\n");
  const cols = head!.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i]!, v])));
};
const parts: MunicipalPart[] = csv("data/frozen/census_cousub_reach/cousub_reach_pa.csv").map((r) => ({
  geoid: r.geoid!, pop2020: Number(r.pop_2020), landSqM: Number(r.aland_m2), sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all),
}));
const countyRows = csv("data/frozen/census_cousub_reach/cousub_reach_county_pa.csv");
const counties: CountyHomes = new Map(countyRows.map((r) => [r.county!, { sfDetached: Number(r.sf_detached), housingUnits: Number(r.homes_all) }]));
const countyPop = new Map(countyRows.map((r) => [r.county!, Number(r.pop_2020)]));
const SB1346: ExcludedPlace[] = [
  { place: "4260000", county: "42101", placeSfDetached: 63292, countySfDetached: 63292, placeHousingUnits: 748270, countyHousingUnits: 748270 },
  { place: "4261000", county: "42003", placeSfDetached: 70572, countySfDetached: 373731, placeHousingUnits: 161908, countyHousingUnits: 606827 },
];
const BASIS = SB1346.map((e) => ({ place: e.place, county: e.county }));
const C3 = ["42003", "42017", "42101"];
const D = 60;
const e181File = JSON.parse(readFileSync("validation/district_allocation_e181/42.json", "utf8"));
const allocation = { seed: 42, kappa: () => 0, experiment: "E-181",
  e181: { counties: new Map(Object.entries(e181File.counties)) as any, grids: (cls: string) => e181File.grids[cls] ?? e181File.grids.all } };
const rng = makeRng(9);
const yearDraws = () => [Float64Array.from({ length: D }, () => 50 + 500 * rng())];
const DRAWS = new Map(C3.map((c) => [c, yearDraws()]));
const scenarios = (zero: string[] = []) => ["adu_all_types", "fee_benchmark", "tod_benchmark"].map((id) => ({ id, exclusionApplies: id !== "tod_benchmark",
  counties: C3.map((geoid) => ({ geoid })), countyYearDraws: C3.map((c) => (zero.includes(c) ? [new Float64Array(D)] : DRAWS.get(c)!)) }));
const sfOf = new Map<string, number>();
for (const p of parts) sfOf.set(municipality(p.geoid), (sfOf.get(municipality(p.geoid)) ?? 0) + p.sfDetached);
const stateSf = parts.reduce((t, p) => t + p.sfDetached, 0);

let setup: Promise<{ shares: Shares; none: PlaceShares; sb: { outside: PlaceShares; inside: PlaceShares } }> | undefined;
const base = () => (setup ??= (async () => {
  // Whole-county 2020 population shares: one part per county at a weight so small that 1 minus it is 1.
  const none = (await placeSplitShares(DIR, C3.map((c) => ({ place: parts.find((p) => p.geoid.startsWith(c))!.geoid, county: c, weight: Number.MIN_VALUE })))).outside;
  const shares: Shares = { lower: [], upper: [] };
  for (const ch of ["lower", "upper"] as const) {
    const ds = new Map<string, { county: string; share: number }[]>();
    for (const c of C3) for (const [d, w] of none[ch].get(c)!) if (w > 0) (ds.get(d) ?? ds.set(d, []).get(d)!).push({ county: c, share: w });
    shares[ch] = [...ds].sort(([a], [b]) => (a < b ? -1 : 1)).map(([district, ps]) => ({ district, parts: ps }));
  }
  return { shares, none, sb: await placeSplitShares(DIR, BASIS) };
})());

/** HB 2186-style run (reaches Philadelphia and Pittsburgh, split by D-229) or SB 1346-style (excludes them). */
const run = async (kind: "hb2186" | "sb1346", opt?: { rows: ExcludedPlace[]; floor: number }, zero: string[] = []) => {
  const { shares, sb } = await base();
  const sink = new Map<string, Float64Array>();
  const reached = kind === "hb2186" ? BASIS : [];
  const optOut = opt && { rows: opt.rows, floor: opt.floor, basisPlaces: reached.map((b) => b.place),
    outside: await optOutOutsideShares(DIR, opt.rows, opt.floor, [...(kind === "sb1346" ? BASIS : []), ...reached]) };
  const reach = reformReach(SB1346);
  const out = districtIncrements({ shares, outside: sb.outside, exclude: kind === "sb1346" ? BASIS : [], scenarios: scenarios(zero), draws: D, allocation,
    ...(kind === "hb2186" ? { split: { reach: new Map([...reach].map(([g, r]) => [g, { lots: r.lots, units: r.units }])), inside: sb.inside } } : {}),
    ...(optOut ? { optOut } : {}), drawsSink: (ch, id, d, v) => sink.set(`${ch}|${id}|${d}`, Float64Array.from(v)) }) as any;
  return { out, sink };
};
/** Exactly the municipalities `towns` opt out (overwhelming odds, a share just under their homes). */
const optOf = (towns: string[], floor: number, already: string[] = []) => {
  const lots = towns.reduce((t, m) => t + sfOf.get(m)!, 0);
  const reachedLots = stateSf - already.reduce((t, m) => t + sfOf.get(m)!, 0);
  const r = optOutExclusions(parts, counties, { share: (lots - 0.5) / reachedLots, floor, restrictiveWeight: 1e300, restrictive: new Set(towns) }, makeRng(1), already);
  assert.deepEqual([...r.municipalities].sort(), [...towns].sort());
  return r.rows;
};
const allTrue = (o: Record<string, boolean>) => Object.entries(o).every(([, v]) => v);
const sums = (out: any) => {
  assert.ok(allTrue(out.checks.districts_sum_to_state_per_draw), "districts do not add to the state draw by draw");
  assert.ok(allTrue(out.allocation_uncertainty.districts_sum_to_county_per_draw), "districts do not add to their counties draw by draw");
};
const total = (c: string) => DRAWS.get(c)![0]!;
const sumsOk = (out: any) => allTrue(out.checks.districts_sum_to_state_per_draw) && allTrue(out.allocation_uncertainty.districts_sum_to_county_per_draw);

test("no opt-out: today's output bit for bit (an empty opt-out list changes nothing but its own note)", { skip }, async () => {
  for (const kind of ["hb2186", "sb1346"] as const) {
    const a = await run(kind), b = await run(kind, { rows: [], floor: 0 });
    const { opt_out, ...rest } = b.out;
    assert.equal(opt_out.counties.length, 0);
    assert.deepEqual(rest, a.out);
    assert.deepEqual([...b.sink.keys()], [...a.sink.keys()]);
    for (const [k, v] of a.sink) assert.ok(v.every((x, d) => Object.is(x, b.sink.get(k)![d])), k);
    assert.equal(a.out.allocation_uncertainty.not_applied, undefined);
  }
});

test("Bucks: lower district 018 gets 0 at floor 0 and its floor share at floor f; E-181 not applied there, unchanged elsewhere", { skip }, async () => {
  const { none } = await base();
  const towns = ["4205616", "4236192"]; // Bensalem township, Hulmeville borough; district 018 lies wholly in them
  const pIn = towns.reduce((t, m) => t + parts.filter((p) => municipality(p.geoid) === m).reduce((s, p) => s + p.pop2020, 0), 0) / countyPop.get("42017")!;
  const today = await run("hb2186");
  for (const f of [0, 0.2, 0.5]) {
    const { out, sink } = await run("hb2186", { rows: optOf(towns, f), floor: f });
    sums(out);
    assert.equal(out.allocation_uncertainty.not_applied, E181_OPT_OUT_NOTE);
    assert.deepEqual(out.allocation_uncertainty.not_applied_counties, ["42017"]);
    const v = sink.get("lower|adu_all_types|018")!;
    // 2020 population shares outside the towns, theirs counted at f: share = f x (share without opt-out) / (1 - (1 - f) x pIn)
    const want = (f * none.lower.get("42017")!.get("018")!) / (1 - (1 - f) * pIn);
    for (let d = 0; d < D; d++) assert.ok(Math.abs(v[d]! - want * total("42017")[d]!) < 1e-9 * total("42017")[d]!, `floor ${f}, draw ${d}`);
    if (f === 0) assert.equal(out.lower.find((r: any) => r.district === "018").homes_added_five_year.adu_all_types.reached, false);
    // TOD is not reached by exclusions: its E-181 split in Bucks is today's
    for (const [k, w] of today.sink) if (k.includes("|tod_benchmark|")) assert.ok(w.every((x, d) => Object.is(x, sink.get(k)![d])), k);
    // Districts with no Bucks part are today's, bit for bit, for every scenario
    for (const r of today.out.lower.filter((x: any) => !x.parts.some((p: any) => p.geoid === "42017"))) {
      for (const id of ["adu_all_types", "fee_benchmark"]) { const k = `lower|${id}|${r.district}`; assert.ok(today.sink.get(k)!.every((x, d) => Object.is(x, sink.get(k)![d])), k); }
    }
  }
});

test("HB 2186 with Allegheny towns opted out: Pittsburgh's homes stay in its own districts, none leak into opted-out districts", { skip }, async () => {
  const { sb } = await base();
  const fPgh = 1 - 70572 / 373731; // D-229: Allegheny's lots outside Pittsburgh
  const today = await run("hb2186");
  // Every Allegheny municipality but Pittsburgh opts out at floor 0: the county's homes all go to Pittsburgh's districts.
  const others = [...new Set(parts.filter((p) => p.geoid.startsWith("42003")).map((p) => municipality(p.geoid)))].filter((m) => m !== "4261000");
  const all = await run("hb2186", { rows: optOf(others, 0), floor: 0 });
  sums(all.out);
  const inside = sb.inside.lower.get("42003")!;
  for (const r of all.out.lower.filter((x: any) => x.parts.some((p: any) => p.geoid === "42003"))) {
    const v = all.sink.get(`lower|adu_all_types|${r.district}`)!;
    const onlyAllegheny = r.parts.every((p: any) => p.geoid === "42003");
    if (onlyAllegheny) for (let d = 0; d < D; d++) assert.ok(Math.abs(v[d]! - (inside.get(r.district) ?? 0) * total("42003")[d]!) < 1e-9 * total("42003")[d]!, `district ${r.district}`);
  }
  // One large Allegheny town opts out at floor 0.3: the outside mass is (fPgh - its excluded lot share) / (1 - that share).
  const town = others.sort((a, b) => sfOf.get(b)! - sfOf.get(a)!)[0]!;
  const rows = optOf([town], 0.3);
  const eo = rows.reduce((t, e) => t + e.placeSfDetached, 0) / 373731;
  const mass = (fPgh - eo) / (1 - eo);
  const one = await run("hb2186", { rows, floor: 0.3 });
  sums(one.out);
  const pghOnly = [...inside.keys()].filter((d) => !(sb.outside.lower.get("42003")!.get(d)! > 0) && one.out.lower.find((r: any) => r.district === d).parts.every((p: any) => p.geoid === "42003"));
  assert.ok(pghOnly.length > 0);
  for (const d of pghOnly) {
    const v = one.sink.get(`lower|adu_all_types|${d}`)!;
    for (let k = 0; k < D; k++) assert.ok(Math.abs(v[k]! - (1 - mass) * inside.get(d)! * total("42003")[k]!) < 1e-9 * total("42003")[k]!, `Pittsburgh district ${d}`);
  }
  // Districts outside Pittsburgh take the outside mass by the opt-out shares (the town's blocks at the floor share).
  const optOutside = (await optOutOutsideShares(DIR, rows, 0.3, BASIS)).lower.get("42003")!;
  let checked = 0;
  for (const r of today.out.lower.filter((x: any) => x.parts.every((p: any) => p.geoid === "42003") && !(inside.get(x.district)! > 0))) {
    const v = one.sink.get(`lower|adu_all_types|${r.district}`)!;
    for (let k = 0; k < D; k++) assert.ok(Math.abs(v[k]! - mass * (optOutside.get(r.district) ?? 0) * total("42003")[k]!) < 1e-9 * total("42003")[k]!, `outside district ${r.district}`);
    checked++;
  }
  assert.ok(checked > 5);
});

test("Philadelphia opts out (HB 2186): its districts take the county's homes by Philadelphia's own shares; zero homes give zero; Bucks untouched", { skip }, async () => {
  const { sb } = await base();
  const today = await run("hb2186");
  for (const f of [0, 0.4]) {
    const { out, sink } = await run("hb2186", { rows: optOf(["4260000"], f), floor: f });
    sums(out);
    for (const r of out.lower.filter((x: any) => x.parts.every((p: any) => p.geoid === "42101"))) {
      const v = sink.get(`lower|adu_all_types|${r.district}`)!;
      for (let d = 0; d < D; d++) assert.ok(Math.abs(v[d]! - (sb.inside.lower.get("42101")!.get(r.district) ?? 0) * total("42101")[d]!) < 1e-9 * total("42101")[d]!, r.district);
    }
    for (const [k, w] of today.sink) if (k.startsWith("lower|") && out.lower.find((r: any) => r.district === k.split("|")[2]).parts.every((p: any) => p.geoid === "42017")) assert.ok(w.every((x, d) => Object.is(x, sink.get(k)![d])), k);
  }
  // At floor 0 the run's county increment is 0 (reach 0): every Philadelphia district then shows 0 and nothing throws.
  const z = await run("hb2186", { rows: optOf(["4260000"], 0), floor: 0 }, ["42101"]);
  sums(z.out);
  for (const r of z.out.lower.filter((x: any) => x.parts.every((p: any) => p.geoid === "42101"))) assert.equal(r.homes_added_five_year.adu_all_types.reached, false);
});

test("SB 1346 with an Allegheny town opted out: Pittsburgh stays excluded (its districts 0), nothing throws, sums hold", { skip }, async () => {
  const { sb } = await base();
  const others = [...new Set(parts.filter((p) => p.geoid.startsWith("42003")).map((p) => municipality(p.geoid)))].filter((m) => m !== "4261000");
  const town = others.sort((a, b) => sfOf.get(b)! - sfOf.get(a)!)[0]!;
  // SB 1346 leaves Philadelphia out, so its county increment is 0 (reach 0), as in the real run.
  const before = await run("sb1346", undefined, ["42101"]);
  assert.ok(sumsOk(before.out), "today's SB 1346 allocation adds up");
  const { out, sink } = await run("sb1346", { rows: optOf([town], 0, ["4260000", "4261000"]), floor: 0 }, ["42101"]);
  sums(out);
  // Allegheny's districts take its homes by the opt-out shares: outside Pittsburgh, the town's blocks removed.
  const optOutside = (await optOutOutsideShares(DIR, optOf([town], 0, ["4260000", "4261000"]), 0, BASIS)).lower.get("42003")!;
  let checked = 0;
  for (const r of before.out.lower.filter((x: any) => x.parts.every((p: any) => p.geoid === "42003"))) {
    const v = sink.get(`lower|adu_all_types|${r.district}`)!;
    for (let k = 0; k < D; k++) assert.ok(Math.abs(v[k]! - (optOutside.get(r.district) ?? 0) * total("42003")[k]!) < 1e-9 * total("42003")[k]!, `district ${r.district}`);
    checked++;
  }
  assert.ok(checked > 5);
  const pgh = [...sb.inside.lower.get("42003")!.keys()].filter((d) => !(sb.outside.lower.get("42003")!.get(d)! > 0));
  for (const d of pgh) {
    const r = out.lower.find((x: any) => x.district === d);
    if (r.parts.every((p: any) => p.geoid === "42003")) assert.equal(r.homes_added_five_year.adu_all_types.reached, false, d);
  }
});

test("opt-out shares are refused at floor 1, and a county with opted-out towns but no opt-out shares is refused", { skip }, async () => {
  const rows = optOf(["4205616"], 0);
  await assert.rejects(optOutOutsideShares(DIR, rows, 1, []), /\[0, 1\)/);
  const { shares, sb } = await base();
  assert.throws(() => districtIncrements({ shares, outside: sb.outside, exclude: [], scenarios: scenarios(), draws: D,
    optOut: { rows, floor: 0, basisPlaces: [], outside: { lower: new Map(), upper: new Map() } } }), /no opt-out shares/);
});

test("no opt-out: placeSplitShares and districtIncrements reproduce the pre-group-I digests (six setups: no allocation, E-176, E-181; HB 2186- and SB 1346-style)", { skip }, async () => {
  assert.deepEqual(await splitDigests(DI), DIGESTS_PRE_I.split);
  assert.deepEqual(await incrementDigests(DI), DIGESTS_PRE_I.increments);
});
