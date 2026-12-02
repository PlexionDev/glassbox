/**
 * Hazard profiles per county from the pipeline tables (D-055).
 *
 * What:   Reads the hazard and insurance tables and builds one HazardProfile
 *         per county: wind tier, flood-zone land shares, seismic design
 *         category, snow tier, climate zone, homeowners premium index and
 *         flood policy costs (county, else state, else none).
 * Why:    Keeps table handling out of cli/run.ts; the model (model/src/hazards.ts)
 *         stays pure.
 * Inputs: data/processed/{hazard_flood_county, hazard_seismic_county,
 *         climate_zone_county, hud_zones_county, flood_insurance_county,
 *         homeowners_insurance_county}.parquet; optionally the E-136 insurance trend
 *         (assumptions/insurance_trend.json), attached to every profile as its
 *         state's and the nation's 2022→2024 growth.
 */

import { existsSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { stateTrend, statePremiums, type HazardProfile, type InsuranceTrend } from "../model/index.ts";
import { withdrawnTables } from "./withdrawn-inputs.ts";

export const HAZARD_TABLES = [
  "hazard_flood_county",
  "hazard_seismic_county",
  "climate_zone_county",
  "hud_zones_county",
  "flood_insurance_county",
  "homeowners_insurance_county",
  "nri_county",
  "wildfire_county",
];

export type ProfileMap = Map<string, HazardProfile>;

const num = (x: unknown) => (x == null ? null : Number(x));
const MIN_POLICIES = 10; // smaller cells are suppressed upstream; state rows fill in

/** Hazard tables not built yet (or not in a fixture run) are listed and treated as no data. */
export const missingHazardTables: string[] = [];

async function read<T>(dir: string, table: string): Promise<T[]> {
  // D-444: a withdrawn input (its source refused by the access gate, no allowed channel) is read as missing
  if (!existsSync(`${dir}/${table}.parquet`) || withdrawnTables().has(table)) {
    if (!missingHazardTables.includes(table)) missingHazardTables.push(table);
    return [];
  }
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${table}.parquet`) })) as unknown as T[];
}

export function unknownProfile(geoid: string): HazardProfile {
  return { geoid, wind: null, aShare: null, vShare: null, seismic: null, snow: null, climateZone: null, wildfire: null, wildfireExposedShare: null, premiumIndex: null, flood: {}, notes: [] };
}

export interface ProfileSettings {
  /** NRI hurricane building-loss ratio percentile above which a county counts as debris region (hz_nri_wind_upgrade_percentile). */
  windUpgradePercentile: number;
  /** NRI winter-weather building-loss ratio percentile that raises the snow tier (hz_nri_snow_bump_percentile). */
  snowBumpPercentile: number;
}

const quantile = (xs: number[], q: number) => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length ? s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))]! : Infinity;
};

/** freeze-5 (docs/f5-wiring/UF.md): counties whose digital flood map (FEMA NFHL, hazard_flood_county.mapped_area)
 *  covers under 90% of their land, with that coverage: the funnel's measure (pipeline/funnel_geo.py _flood: mapped area
 *  over the county's 2020 block land in the same square-degree units, FLOOD_FULL_COVERAGE 0.9). Pennsylvania has one,
 *  Westmoreland; other states' counties are not measured (no block land table is built for them), so they keep the
 *  share of mapped land. */
export const PARTIAL_FLOOD_MAPS: Record<string, number> = { "42129": 0.021897 };

export async function loadHazardProfiles(dir: string, settings: ProfileSettings, trend?: InsuranceTrend): Promise<ProfileMap> {
  const out: ProfileMap = new Map();
  const get = (g: string) => out.get(g) ?? out.set(g, unknownProfile(g)).get(g)!;

  for (const r of await read<{ geoid: string; hud_wind_zone: unknown; hud_roof_zone: string | null; hvhz: boolean }>(dir, "hud_zones_county")) {
    const h = get(r.geoid);
    const zone = num(r.hud_wind_zone);
    h.wind = r.hvhz ? "hvhz" : zone != null && zone >= 2 ? "debris" : zone == null ? null : "none";
    if (h.wind === null && r.geoid.startsWith("02")) {
      // Alaska: no open source of mapped design wind speeds by borough (ASCE and ICC maps are copyrighted), so
      // every borough is a special wind region with a local determination and a wide add-on range (D-055).
      h.wind = "special";
      h.notes.push("wind: special wind region, local determination (no open mapped design wind speed for Alaska); the wide range reflects uncertainty about what each local building official will require, not Miami-level hurricane risk");
    }
    h.snow = r.hud_roof_zone === "North" ? "heavy" : r.hud_roof_zone === "Middle" ? "moderate" : r.hud_roof_zone ? "none" : null;
  }
  for (const r of await read<{ geoid: string; a_share: unknown; vzone_share: unknown }>(dir, "hazard_flood_county")) {
    const h = get(r.geoid);
    h.aShare = num(r.a_share);
    h.vShare = num(r.vzone_share);
    const cov = PARTIAL_FLOOD_MAPS[r.geoid];
    if (cov !== undefined) {
      h.floodMapCoverage = cov;
      h.notes.push(`flood: the digital flood map covers ${(100 * cov).toFixed(1)}% of the county's land, so the flood shares are taken over the county's land (flood land counted only where mapped; reads low)`);
    }
  }
  for (const r of await read<{ geoid: string; irc_sdc: string | null }>(dir, "hazard_seismic_county")) {
    const sdc = r.irc_sdc ?? "";
    get(r.geoid).seismic = sdc.startsWith("E") ? "E" : sdc.startsWith("D") ? "D" : sdc ? "none" : null;
  }
  for (const r of await read<{ geoid: string; iecc_zone: unknown }>(dir, "climate_zone_county")) get(r.geoid).climateZone = num(r.iecc_zone);

  // FEMA NRI (published county values only): fill the HUD wind list's coastal gaps and the West's snow gap.
  const nri = await read<{ geoid: string; hrcn_ealr_b: unknown; wntw_ealr_b: unknown }>(dir, "nri_county");
  const hrcnCut = quantile(nri.map((r) => num(r.hrcn_ealr_b)).filter((x): x is number => x != null), settings.windUpgradePercentile);
  const wntwCut = quantile(nri.map((r) => num(r.wntw_ealr_b)).filter((x): x is number => x != null), settings.snowBumpPercentile);
  for (const r of nri) {
    const h = get(r.geoid);
    if ((h.wind === "none" || h.wind === null) && (num(r.hrcn_ealr_b) ?? -1) > hrcnCut) { h.wind = "debris"; h.notes.push("wind: debris region from NRI hurricane loss (not in HUD list)"); }
    if ((num(r.wntw_ealr_b) ?? -1) > wntwCut && h.snow !== "heavy") { h.snow = h.snow === "moderate" ? "heavy" : "moderate"; h.notes.push("snow: raised one step from NRI winter-weather loss"); }
  }

  // USFS Wildfire Risk to Communities (county figures computed from the Forest Service rasters).
  // Tier from the housing-weighted Risk to Potential Structures (0 none, 1 moderate, 2 high; adapter cut points);
  // the add-on applies to the share of homes directly or highly indirectly exposed.
  const TIERS = ["none", "moderate", "high"] as const;
  for (const r of await read<{ geoid: string; wildfire_tier: unknown; hu_share_direct_or_high: unknown }>(dir, "wildfire_county")) {
    const h = get(r.geoid), t = num(r.wildfire_tier);
    h.wildfire = t == null ? null : TIERS[t] ?? null;
    h.wildfireExposedShare = num(r.hu_share_direct_or_high);
  }

  const ho = await read<{ geoid: string; premium_per_policy_2022: unknown; owner_homes_weight: unknown }>(dir, "homeowners_insurance_county");
  const national = num(ho.find((r) => r.geoid === "00000")?.premium_per_policy_2022);
  if (national) for (const r of ho) if (r.geoid !== "00000" && num(r.premium_per_policy_2022)) get(r.geoid).premiumIndex = num(r.premium_per_policy_2022)! / national;
  // E-136: a county missing from Treasury's table takes its state's owner-weighted mean premium (pooled toward the state,
  // D-136), not the national mean; every profile carries its state's and the nation's 2022→2024 trend when one is given.
  const byState = statePremiums(ho.map((r) => ({ geoid: r.geoid, premium: num(r.premium_per_policy_2022), weight: num(r.owner_homes_weight) })));
  for (const h of out.values()) {
    const st = byState.get(h.geoid.slice(0, 2));
    if (national && h.premiumIndex == null && st) { h.premiumIndex = st / national; h.notes.push("homeowners premium: state average (county not in Treasury FIO 2022 data)"); }
    if (trend) h.premiumTrend = { state: stateTrend(trend, h.geoid.slice(0, 2)), national: trend.national };
  }

  // Flood policy costs: county cells with enough policies, else the state's row ("SS000").
  type FloodRow = { geoid: string; occupancy: string; zone_group: string; n_policies: unknown; median_policy_cost: unknown };
  const flood = (await read<FloodRow>(dir, "flood_insurance_county")).filter((r) => (num(r.n_policies) ?? 0) >= MIN_POLICIES);
  const cell = new Map(flood.map((r) => [`${r.geoid}|${r.occupancy}|${r.zone_group}`, num(r.median_policy_cost)!]));
  const key = { sfA: ["sf", "A"], sfV: ["sf", "V"], twoToFourA: ["2_4", "A"], twoToFourV: ["2_4", "V"], fivePlusA: ["5plus", "A"], fivePlusV: ["5plus", "V"] } as const;
  for (const h of out.values()) {
    for (const [k, [occ, zone]] of Object.entries(key)) {
      const v = cell.get(`${h.geoid}|${occ}|${zone}`) ?? cell.get(`${h.geoid.slice(0, 2)}000|${occ}|${zone}`);
      if (v != null) h.flood[k as keyof typeof key] = v;
    }
  }
  return out;
}
