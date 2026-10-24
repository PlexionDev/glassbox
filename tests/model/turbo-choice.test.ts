// D-240 (turbocharger T2): Paul's three zoning categories, the nested choice and the capacity limits follow the memo's rules.
import "../fixtures/no-inspection-fixture.ts"; // D-284: masking machinery tested on the fixture rule
import { strict as assert } from "node:assert";
import { spawnSync } from "node:child_process";
import { test } from "node:test";
import { CELLS, OPTIONS } from "../../turbo/src/options.ts";
import { BPS_TYPE, CHOICE_OPTIONS, FLEX, NESTS, allowedSets, capScale, categoryOfStatus, fixedCategory, growthQuantiles, inChoiceShare, nestedShares, netHomes } from "../../turbo/src/choice.ts";

const lam = { keep: 0.75, build: 0.75, build_1_4: 0.6, build_5p: 0.6 };
const sum = (o: Record<string, number>) => Object.values(o).reduce((a, b) => a + b, 0);

test("5+ units on an ordinary single-family lot are category 1 (zero odds) unless a rezoning marker is measured", () => {
  for (const o of ["units_5_19", "units_20p"] as const) {
    assert.equal(fixedCategory(o)!.cat, 1);
    assert.equal(fixedCategory(o, true)!.cat, 2);
  }
  for (const o of ["do_nothing", "rehab", "new_sf", "new_sf_rent", "new_sf_owner"] as const) assert.equal(fixedCategory(o)!.cat, 3);
  for (const f of FLEX) assert.equal(fixedCategory(f), null);
  for (const set of allowedSets({ adu: 1, lot_split: 1, duplex: 1, fourplex: 1 })) {
    assert.ok(!set.allowed.has("units_5_19") && !set.allowed.has("units_20p"));
  }
});

test("statuses map to categories; category 2 has no odds, so it is out of the choice set; unknown runs both ways", () => {
  assert.equal(categoryOfStatus("adopted"), 3);
  assert.equal(categoryOfStatus("partial"), 2);
  assert.equal(categoryOfStatus("not_adopted"), 2);
  assert.equal(categoryOfStatus("unknown"), "unknown");
  const mix = { cat3: 2, cat2: 3, unknown: 5 };
  assert.equal(inChoiceShare(mix, "unknown_as_relief"), 0.2);
  assert.equal(inChoiceShare(mix, "unknown_as_by_right"), 0.7);
});

test("allowed sets cover every combination with weights summing to 1", () => {
  const sets = allowedSets({ adu: 0.3, lot_split: 0.5, duplex: 0, fourplex: 1 });
  assert.ok(Math.abs(sets.reduce((a, x) => a + x.w, 0) - 1) < 1e-12);
  assert.ok(sets.every((x) => x.allowed.has("fourplex") && !x.allowed.has("duplex") && x.allowed.has("do_nothing")));
  assert.equal(sets.length, 4);
});

test("nested shares sum to 1, exclude disallowed and no-margin options, and favour higher margins", () => {
  const m = { do_nothing: 0, rehab: -0.2, new_sf: -0.1, new_sf_rent: null, duplex: 0.1, fourplex: -0.3, units_5_19: 0.5 };
  const P = nestedShares(m, (o) => o !== "units_5_19", 0.2, lam);
  assert.ok(Math.abs(sum(P) - 1) < 1e-12);
  assert.equal(P.units_5_19, undefined);
  assert.equal(P.new_sf_rent, undefined);
  assert.ok(P.duplex! > P.new_sf! && P.new_sf! > P.fourplex!);
  // only do nothing: all lots keep
  assert.deepEqual(nestedShares({ do_nothing: 0, new_sf: null }, () => true, 0.2, lam), { do_nothing: 1 });
  // λ = 1 is a plain logit
  const P1 = nestedShares({ do_nothing: 0, new_sf: -0.2, duplex: 0.1 }, () => true, 0.2, { keep: 1, build: 1, build_1_4: 1, build_5p: 1 });
  const z = 1 + Math.exp(-1) + Math.exp(0.5);
  assert.ok(Math.abs(P1.do_nothing! - 1 / z) < 1e-12 && Math.abs(P1.duplex! - Math.exp(0.5) / z) < 1e-12);
  // a wider spread flattens shares
  const sharp = nestedShares({ do_nothing: 0, new_sf: -0.2 }, () => true, 0.1, lam), flat = nestedShares({ do_nothing: 0, new_sf: -0.2 }, () => true, 0.4, lam);
  assert.ok(flat.new_sf! > sharp.new_sf!);
});

test("the three-level tree matches a hand calculation and refuses scales out of order", () => {
  const sc = { keep: 1, build: 0.8, build_1_4: 0.5, build_5p: 0.5 };
  const P = nestedShares({ do_nothing: 0, new_sf: -0.2, units_5_19: 0.1 }, () => true, 0.2, sc);
  const a = Math.exp((0.5 * -2) / 0.8), b = Math.exp((0.5 * 1) / 0.8), Ib = Math.log(a + b), pb = Math.exp(0.8 * Ib) / (1 + Math.exp(0.8 * Ib));
  assert.ok(Math.abs(P.do_nothing! - (1 - pb)) < 1e-12);
  assert.ok(Math.abs(P.new_sf! - pb * a / (a + b)) < 1e-12);
  assert.ok(Math.abs(P.units_5_19! - pb * b / (a + b)) < 1e-12);
  assert.throws(() => nestedShares({ do_nothing: 0 }, () => true, 0.2, { keep: 1, build: 0.5, build_1_4: 0.8, build_5p: 0.5 }), /out of order/);
});

test("nests cover every choice option once, and the owner-commissioned home is outside the choice", () => {
  const all = Object.values(NESTS).flat();
  assert.equal(new Set(all).size, all.length);
  assert.deepEqual([...CHOICE_OPTIONS].sort(), OPTIONS.filter((o) => o !== "new_sf_owner").sort());
  assert.equal(BPS_TYPE.lot_split, "u1"); // BPS counts townhouses and splits as 1-unit
});

test("net homes: replacement removes the old home; ADU and lot split keep it; vacant lots add every unit", () => {
  const vac = CELLS.find((c) => c.existing === "vacant")!, occ = CELLS.find((c) => c.existing === "occupied_later")!;
  assert.equal(netHomes("duplex", occ, 2), 1);
  assert.equal(netHomes("duplex", vac, 2), 2);
  assert.equal(netHomes("adu", occ, 1), 1);
  assert.equal(netHomes("lot_split", occ, 1), 1);
  assert.equal(netHomes("do_nothing", occ, 0), 0);
});

test("caps scale in proportion and only when bound; growth quantiles skip small prior years", () => {
  assert.equal(capScale(100, 150), 1);
  assert.equal(capScale(200, 50), 0.25);
  assert.equal(capScale(0, 0), 1);
  const rows = [{ geoid: "a", year: 2000, u: 100 }, { geoid: "a", year: 2001, u: 150 }, { geoid: "a", year: 2002, u: 120 },
    { geoid: "b", year: 2000, u: 2 }, { geoid: "b", year: 2001, u: 40 }];
  const gq = growthQuantiles(rows, () => "all", 1, 10);
  assert.equal(gq.all!.n, 2);
  assert.ok(Math.abs(gq.all!.q - 0.5) < 1e-12);
});

test("the T2 runner refuses a masked state before reading data", () => {
  const r = spawnSync("node", ["cli/turbo-t2.ts", "--state", "37"], { encoding: "utf8" });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /no-inspection rule/);
});
