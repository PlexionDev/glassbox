// D-461 (lead decision): district shares of each county from the 2020 block assignment (cli/demographics-county.ts
// districtCountyShares), not the ACS county parts, which follow the district lines of the ACS geography.
import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { districtCountyShares } from "../../cli/demographics-county.ts";

const DATA = "data/processed";
const BLOCKS = `${DATA}/districts/sld_block_assignment.parquet`;
const skip = !existsSync(BLOCKS) && "no block assignment";
type Shares = Awaited<ReturnType<typeof districtCountyShares>>;
const flat = (s: Shares, ch: "upper" | "lower") => new Map(s[ch].flatMap((d) => d.parts.map((p) => [`${d.district}|${p.county}`, p.share] as const)));

test("Perkins County, Nebraska: 1,153 people in Senate 042 and 1,705 in Senate 044", { skip }, async () => {
  const s = await districtCountyShares(DATA, "31");
  const part = (d: string) => s.upper.find((x) => x.district === d)!.parts.find((p) => p.county === "31135")!;
  assert.equal(part("042").pop, 1153);
  assert.equal(part("044").pop, 1705);
  assert.ok(Math.abs(part("042").share - 1153 / 2858) < 1e-12 && Math.abs(part("044").share - 1705 / 2858) < 1e-12);
  assert.equal(s.lower.length, 0); // one chamber
});

test("every county's shares add to 1 in each chamber, in every state with districts", { skip }, async () => {
  for (const st of ["42", "33", "28", "09", "26", "35", "31", "11", "20"]) {
    const s = await districtCountyShares(DATA, st);
    for (const ch of ["upper", "lower"] as const) {
      const sum = new Map<string, number>();
      for (const d of s[ch]) for (const p of d.parts) sum.set(p.county, (sum.get(p.county) ?? 0) + p.share);
      for (const [c, v] of sum) assert.ok(Math.abs(v - 1) < 1e-9, `${st} ${ch} ${c}: ${v}`);
    }
  }
});

test("Pennsylvania: the same district and county pairs as the ACS parts; a county wholly in one district is unchanged; the rest move only by the ACS rows' own sampling gaps", { skip }, async () => {
  const old = JSON.parse(readFileSync("tests/fixtures/pa_acs_district_shares_v5.json", "utf8")).chambers as Record<"upper" | "lower", Record<string, Record<string, number>>>;
  const s = await districtCountyShares(DATA, "42");
  for (const ch of ["upper", "lower"] as const) {
    const now = flat(s, ch);
    const was = new Map(Object.entries(old[ch]).flatMap(([d, cs]) => Object.entries(cs).map(([c, v]) => [`${d}|${c}`, v] as const)));
    assert.deepEqual([...now.keys()].sort(), [...was.keys()].sort(), ch);
    for (const [k, v] of was) {
      if (v === 1) assert.equal(now.get(k), 1, `${ch} ${k}`);
      assert.ok(Math.abs(now.get(k)! - v) < 0.02, `${ch} ${k}: ${v} -> ${now.get(k)}`);
    }
  }
});
