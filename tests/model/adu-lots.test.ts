/** D-440 (E-199): attached one-family lots, the house-size limit and the conversion hazard scope (cli/adu-lots.ts). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { hazardAddOns, type AduLedgerInputs, type HazardProfile } from "../../model/index.ts";
import { ADU_SIZE_CAPS, attachedLotShares, capBindsShare, conversionHazardParams, shareBelow, sizeCapKeep, withLotShares, type HomeStock } from "../../cli/adu-lots.ts";

const BANDS = [[0, 500], [500, 750], [750, 1000], [1000, 1500], [1500, 2000], [2000, 2500], [2500, 3000], [3000, 4000], [4000, 6000]] as const;
const stock = (shares: number[], extra: Partial<HomeStock> = {}): HomeStock => ({ bandsSqft: BANDS, bandShares: shares, basement: 0.8, garage: 0.4, lotGeEighthAcre: 0.1, ...extra });
const even = stock([0.1, 0.1, 0.1, 0.2, 0.2, 0.1, 0.1, 0.05, 0.05]);

test("share below a floor area is the band shares, linear within a band, from 0 to 1", () => {
  assert.equal(shareBelow(even, 0), 0);
  assert.ok(Math.abs(shareBelow(even, 1000) - 0.3) < 1e-12);
  assert.ok(Math.abs(shareBelow(even, 1250) - 0.4) < 1e-12);
  assert.equal(shareBelow(even, 7000), 1);
  let prev = 0;
  for (let x = 0; x <= 6000; x += 50) { const s = shareBelow(even, x); assert.ok(s >= prev - 1e-12); prev = s; }
});

test("the size limit binds below twice the unit, never on an exempt type, and only lowers a lot share", () => {
  const hb = ADU_SIZE_CAPS.hb2186, sb = ADU_SIZE_CAPS.sb1346;
  // 600 sq ft unit: a municipality may cap it where the house is under 1,200 sq ft
  assert.ok(Math.abs(capBindsShare(even, 600, hb, "detached") - shareBelow(even, 1200)) < 1e-12);
  // HB 2186 exempts a whole basement or attic floor: only the basement share (0.8 here) is exempt; main-floor units take the cap
  assert.ok(Math.abs(capBindsShare(even, 550, hb, "interior_conversion_or_junior_adu") - 0.2 * shareBelow(even, 1100)) < 1e-12);
  assert.equal(capBindsShare({ ...even, basement: 1 }, 550, hb, "interior_conversion_or_junior_adu"), 0);
  assert.ok(Math.abs(capBindsShare(even, 550, sb, "interior_conversion_or_junior_adu") - shareBelow(even, 1100)) < 1e-12); // SB 1346: no exemption
  assert.equal(capBindsShare(even, 900, hb, "attached_addition"), 1); // above the 850 sq ft floor every house may cap it
  for (const b of [0, 0.3, 1]) for (const t of [0, 0.24, 1]) { const k = sizeCapKeep(b, t); assert.ok(k >= 0 && k <= 1); }
  assert.equal(sizeCapKeep(0.4, 0), 1);
  assert.throws(() => sizeCapKeep(1.2, 0.5));
});

test("attached-lot shares keep the detached lots' convertible fraction and stay within 0 to 1", () => {
  const det = stock([0, 0, 0, 0, 0, 1, 0, 0, 0], { basement: 0.8, garage: 0.75, lotGeEighthAcre: 0.9 });
  const att = stock([0, 0, 0, 1, 0, 0, 0, 0, 0], { basement: 0.8, garage: 0.375, lotGeEighthAcre: 0.1 });
  const s = attachedLotShares(att, det, 0.3, 0.4);
  assert.ok(Math.abs(s.interior - 0.3) < 1e-12); // same basement share: same as detached
  assert.ok(Math.abs(s.garage - 0.2) < 1e-12); // half the garages: half the detached share
  assert.equal(s.room, 0.1);
  const big = attachedLotShares(att, det, 5, 5);
  assert.ok(big.interior <= 1 && big.garage <= 1);
});

test("the committed AHS shares are complete for Pennsylvania's counties and each geography's bands sum to 1", () => {
  const f = JSON.parse(readFileSync("assumptions/adu_lot_stock.json", "utf8"));
  assert.equal(Object.keys(f.county_geography_pa).length, 67);
  for (const [g, kinds] of Object.entries(f.geographies) as [string, Record<string, { floor_area_band_shares: number[] }>][]) {
    for (const [k, r] of Object.entries(kinds)) {
      const tot = r.floor_area_band_shares.reduce((a, b) => a + b, 0);
      assert.ok(Math.abs(tot - 1) < 1e-4, `${g} ${k}: bands sum to ${tot}`);
    }
  }
  assert.ok(f.geographies.div_metro.attached && f.geographies.div_metro.detached, "the fallback geography has both kinds");
});

test("a conversion leaves out the structural and snow add-ons and keeps flood, cold and wildfire", () => {
  const h: HazardProfile = { geoid: "x", wind: "debris", aShare: 0.1, vShare: 0, seismic: "D", snow: "heavy", climateZone: 6, wildfire: "high", wildfireExposedShare: 0.2, premiumIndex: 1, flood: {}, notes: [] };
  const ids = ["wind_debris", "wind_hvhz", "wind_special", "seismic_d", "seismic_e", "snow_moderate", "snow_heavy", "flood_a", "flood_v", "cold_cz5", "cold_cz6", "cold_cz78", "wildfire_moderate", "wildfire_high"];
  const p = new Map<string, Float64Array>(ids.map((k, i) => [`hz_${k}_adu`, Float64Array.of(0.01 * (i + 1))]));
  p.set("hz_flood_new_building_share", Float64Array.of(1));
  const full = hazardAddOns(h, "adu", p, 0).total, conv = hazardAddOns(h, "adu", conversionHazardParams(p), 0).total;
  const v = (k: string) => p.get(`hz_${k}_adu`)![0]!;
  const kept = 0.1 * v("flood_a") + v("cold_cz6") + 0.2 * v("wildfire_high");
  assert.ok(Math.abs(conv - kept) < 1e-12);
  assert.ok(Math.abs(full - (Math.max(v("wind_debris"), v("seismic_d")) + v("snow_heavy") + kept)) < 1e-12);
});

test("the conversion view reads through the source map and replaces only the dropped add-ons", () => {
  const read: string[] = [];
  class Traced extends Map<string, Float64Array> { override get(id: string) { read.push(id); return super.get(id); } }
  const p = new Traced([["hz_seismic_d_adu", Float64Array.of(0.01)], ["hz_flood_a_adu", Float64Array.of(0.04)]]);
  const c = conversionHazardParams(p);
  assert.deepEqual([...c.get("hz_seismic_d_adu")!], [0]);
  assert.deepEqual([...c.get("hz_flood_a_adu")!], [0.04]);
  assert.equal(c.get("hz_missing_adu"), undefined);
  assert.deepEqual(read, ["hz_seismic_d_adu", "hz_flood_a_adu", "hz_missing_adu"]);
  assert.deepEqual([...p.get("hz_seismic_d_adu")!], [0.01], "the source is unchanged");
});

test("ledger lot shares are replaced per county and draw, and refused outside 0 to 1", () => {
  const L = { base: Float64Array.of(1, 1), core: Float64Array.of(10, 10), lotShare: Float64Array.of(0.3, 0.3), perLot: Float64Array.of(0.1, 0.1), uptake: Float64Array.of(0.02, 0.02),
    rampYears: Float64Array.of(3, 3), substitution: Float64Array.of(0.1, 0.1), netNewUnits: Float64Array.of(1, 1), lawShare: Float64Array.of(0, 0), needsYardRoom: false } as AduLedgerInputs;
  const out = withLotShares([L], [Float64Array.of(0.2, 0.25)]);
  assert.deepEqual([...out[0]!.lotShare], [0.2, 0.25]);
  assert.deepEqual([...L.lotShare], [0.3, 0.3], "the input is unchanged");
  assert.throws(() => withLotShares([L], [Float64Array.of(1.2, 0.2)]));
  assert.throws(() => withLotShares([L, L], [Float64Array.of(0.2, 0.2)]));
});
