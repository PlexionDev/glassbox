/**
 * D-381 (coordinator ruling 1): district allocation under county-subdivision exclusions. placeSplitShares accepts
 * 10-digit county subdivision codes, using the frozen 2020 block to county subdivision map, so a district wholly inside
 * excluded municipalities gets no share; with only 7-digit places (today's SB 1346 runs) the map is never read.
 */
import { strict as assert } from "node:assert";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { placeSplitShares } from "../../cli/district-increments.ts";

const BLOCKS = "data/processed/districts/sld_block_assignment.parquet";
const skip = !existsSync(BLOCKS) && "no block assignment";
const SB1346 = [{ place: "4260000", county: "42101" }, { place: "4261000", county: "42003" }];
const total = (m?: Map<string, number>) => [...(m?.values() ?? [])].reduce((a, b) => a + b, 0);

test("only Philadelphia and Pittsburgh excluded: the block map is not read, and their county subdivision codes give identical shares", { skip }, async () => {
  // A missing map path proves today's code path never opens it (it would throw if read).
  const places = await placeSplitShares("data/processed", SB1346, "data/frozen/census_cousub_reach/does_not_exist.parquet");
  assert.deepEqual(places, await placeSplitShares("data/processed", SB1346));
  const parts = await placeSplitShares("data/processed", [{ place: "4210160000", county: "42101" }, { place: "4200361000", county: "42003" }]);
  assert.deepEqual(parts, places);
});

test("a district wholly inside excluded municipalities gets 0; the county's outside shares still sum to one", { skip }, async () => {
  // Lower district 018 lies in Bucks County (42017), in Bensalem township (05616) and Hulmeville borough
  // (36192), by its 2020 populated blocks.
  const ex = [{ place: "4201705616", county: "42017" }, { place: "4201736192", county: "42017" }];
  const { outside, inside } = await placeSplitShares("data/processed", ex);
  assert.equal(outside.lower.get("42017")!.get("018") ?? 0, 0);
  assert.ok(Math.abs(total(outside.lower.get("42017")) - 1) < 1e-9);
  assert.ok(Math.abs(total(outside.upper.get("42017")) - 1) < 1e-9);
  assert.ok((inside.lower.get("42017")!.get("018") ?? 0) > 0);
  // Excluding only one of the two leaves the district a positive share.
  const half = await placeSplitShares("data/processed", [ex[0]!]);
  assert.ok((half.outside.lower.get("42017")!.get("018") ?? 0) > 0);
});

test("malformed or mismatched codes are refused", async () => {
  await assert.rejects(placeSplitShares("data/processed", [{ place: "4201705616", county: "42003" }]), /neither a 7-digit place/);
  await assert.rejects(placeSplitShares("data/processed", [{ place: "42017056", county: "42017" }]), /neither a 7-digit place/);
});
