/**
 * Group I (D-388): the frozen district-allocation cases that tests/model/opt-out-districts.test.ts checks bit for bit
 * with no opt-out. The digests in DIGESTS_PRE_I were taken by running these same cases on cli/district-increments.ts as
 * it stood on origin/f5/build before any group I change (a03347c4; unchanged at f92b0240), so a change that moves today's district split
 * (placeSplitShares or districtIncrements) fails the test. Inputs: the 2020 blocks (data/processed/districts), the frozen
 * county subdivision table and the adopted Pennsylvania E-181 file; county draws are seeded and synthetic.
 */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { makeRng } from "../../model/index.ts";

type Mod = {
  placeSplitShares: (dir: string, exclude: { place: string; county: string }[]) => Promise<{ outside: Shares; inside: Shares }>;
  districtIncrements: (a: any) => Record<string, unknown>;
};
type Shares = Record<"upper" | "lower", Map<string, Map<string, number>>>;

const DIR = "data/processed";
const C = ["42003", "42017", "42091", "42101"];
const BASIS = [{ place: "4260000", county: "42101" }, { place: "4261000", county: "42003" }];
const PARTS = [{ place: "4201705616", county: "42017" }, { place: "4200302928", county: "42003" }];
export const SPLIT_LISTS: Record<string, { place: string; county: string }[]> = { basis: BASIS, parts: PARTS, both: [...BASIS, ...PARTS] };
export const SETUPS = ["none:hb2186", "none:sb1346", "e176:hb2186", "e176:sb1346", "e181:hb2186", "e181:sb1346"] as const;

const sharesJson = (s: Shares) => JSON.stringify((["lower", "upper"] as const).map((ch) => [...s[ch]].sort(([a], [b]) => (a < b ? -1 : 1))
  .map(([c, m]) => [c, [...m].sort(([a], [b]) => (a < b ? -1 : 1)).map(([d, w]) => [d, Buffer.from(Float64Array.of(w).buffer).toString("hex")])])));
const sha = (s: string) => createHash("sha256").update(s).digest("hex");

/** Digest of each placeSplitShares list's outside and inside shares (every value as its IEEE bytes). */
export async function splitDigests(m: Mod): Promise<Record<string, string>> {
  const out: Record<string, string> = {};
  for (const [k, list] of Object.entries(SPLIT_LISTS)) { const r = await m.placeSplitShares(DIR, list); out[k] = sha(sharesJson(r.outside) + sharesJson(r.inside)); }
  return out;
}

/** Digest of districtIncrements's output and every district draw (IEEE bytes) for each of the six setups. */
export async function incrementDigests(m: Mod): Promise<Record<string, string>> {
  const muni = (readFileSync("data/frozen/census_cousub_reach/cousub_reach_pa.csv", "utf8").trim().split("\n").slice(1)
    .map((r) => r.split(",")[0]!)).filter((g) => C.includes(g.slice(0, 5)));
  // Whole-county 2020 population shares: every county subdivision of the four counties excluded, read from `inside`.
  const whole = (await m.placeSplitShares(DIR, muni.map((place) => ({ place, county: place.slice(0, 5) })))).inside;
  const shares: Record<"lower" | "upper", { district: string; parts: { county: string; share: number }[] }[]> = { lower: [], upper: [] };
  for (const ch of ["lower", "upper"] as const) {
    const ds = new Map<string, { county: string; share: number }[]>();
    for (const c of C) for (const [d, w] of whole[ch].get(c) ?? []) if (w > 0) (ds.get(d) ?? ds.set(d, []).get(d)!).push({ county: c, share: w });
    shares[ch] = [...ds].sort(([a], [b]) => (a < b ? -1 : 1)).map(([district, parts]) => ({ district, parts }));
  }
  const D = 40, rng = makeRng(3);
  const draws = C.map(() => [Float64Array.from({ length: D }, () => 10 + 100 * rng()), Float64Array.from({ length: D }, () => 5 + 50 * rng())]);
  const sb = await m.placeSplitShares(DIR, BASIS);
  const e181 = JSON.parse(readFileSync("validation/district_allocation_e181/42.json", "utf8"));
  const allocs: Record<string, unknown> = {
    none: undefined,
    e176: { seed: 1, kappa: () => 3, zeroLogit: () => [0.4, -0.8], experiment: "E-176" },
    e181: { seed: 42, kappa: () => 0, experiment: "E-181", e181: { counties: new Map(Object.entries(e181.counties)), grids: (c: string) => e181.grids[c] ?? e181.grids.all } },
  };
  const out: Record<string, string> = {};
  for (const setup of SETUPS) {
    const [alloc, kind] = setup.split(":") as [string, "hb2186" | "sb1346"];
    const scen = ["adu_all_types", "fee_benchmark", "tod_benchmark"].map((id) => ({ id, exclusionApplies: id !== "tod_benchmark", counties: C.map((geoid) => ({ geoid })),
      countyYearDraws: C.map((c, i) => (kind === "sb1346" && c === "42101" && id !== "tod_benchmark" ? draws[i]!.map((y) => new Float64Array(y.length)) : draws[i]!)) }));
    const sink: string[] = [];
    const res = m.districtIncrements({ shares, outside: sb.outside, exclude: kind === "sb1346" ? BASIS : [], scenarios: scen, draws: D,
      ...(allocs[alloc] ? { allocation: allocs[alloc] } : {}),
      ...(kind === "hb2186" ? { split: { reach: new Map([["42003", { lots: 1 - 70572 / 373731, units: 1 - 161908 / 606827 }], ["42101", { lots: 0, units: 0 }]]), inside: sb.inside } } : {}),
      drawsSink: (ch: string, id: string, d: string, v: Float64Array) => sink.push(`${ch}|${id}|${d}|${Buffer.from(Float64Array.from(v).buffer).toString("hex")}`) });
    out[setup] = sha(JSON.stringify(res) + sink.join("\n"));
  }
  return out;
}

/** Taken with cli/district-increments.ts as on origin/f5/build before group I (a03347c4; the file is unchanged at
 *  f92b0240), by running splitDigests and incrementDigests on that file. */
export const DIGESTS_PRE_I: { split: Record<string, string>; increments: Record<string, string> } = {
  split: {
    "basis": "300f8500afcd98e795adc3a227834bb565ec4183a39e04a145b9495b7ea58c3c",
    "parts": "a3d7d546a916366a0fde4796b637b45bc874bda94fdeaea191b937ef8f94d8cb",
    "both": "8f17eaeba316c2e33cf05a029c6b7525ce7c27a3084876d2c70fdf5d6318d259",
  },
  increments: {
    "none:hb2186": "941866a9929415929930c01467257ead3f48106dfd4e8e98d3b237c5676b1da7",
    "none:sb1346": "fadf130b5730da5f1af906c5c36aa3cbfbad31ae08944c9bba0154bfb3119c4a",
    "e176:hb2186": "c1f9eaf50739a19c2f07ccc2d9e4de40772806e8eb909bd7353a307afe6f5f3e",
    "e176:sb1346": "4912c279d1b43dfd370f9ee0260e1e8c6c84b4c87cde108ab87cd2e8d52f88eb",
    "e181:hb2186": "29e83aef7f5bea38ce11fd348310d04835f4d8c0d0dbcb631e4de236425826f0",
    "e181:sb1346": "e92cfd00cab4544f9108c2cf363484bacb4bfcf9b277079f59cb01b0b4de367e",
  },
};
