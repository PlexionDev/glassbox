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
 *         homeowners_insurance_county}.parquet.
 */

import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import type { HazardProfile } from "../model/index.ts";

export const HAZARD_TABLES = [
  "hazard_flood_county",
  "hazard_seismic_county",
  "climate_zone_county",
  "hud_zones_county",
  "flood_insurance_county",
  "homeowners_insurance_county",
];

export type ProfileMap = Map<string, HazardProfile>;

const num = (x: unknown) => (x == null ? null : Number(x));
const MIN_POLICIES = 10; // smaller cells are suppressed upstream; state rows fill in

async function read<T>(dir: string, table: string): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${table}.parquet`) })) as unknown as T[];
}

export function unknownProfile(geoid: string): HazardProfile {
  return { geoid, wind: null, aShare: null, vShare: null, seismic: null, snow: null, climateZone: null, premiumIndex: null, flood: {} };
}

export async function loadHazardProfiles(dir: string): Promise<ProfileMap> {
  const out: ProfileMap = new Map();
  const get = (g: string) => out.get(g) ?? out.set(g, unknownProfile(g)).get(g)!;

  for (const r of await read<{ geoid: string; hud_wind_zone: unknown; hud_roof_zone: string | null; hvhz: boolean }>(dir, "hud_zones_county")) {
    const h = get(r.geoid);
    const zone = num(r.hud_wind_zone);
    h.wind = r.hvhz ? "hvhz" : zone != null && zone >= 2 ? "debris" : zone == null ? null : "none";
    h.snow = r.hud_roof_zone === "North" ? "heavy" : r.hud_roof_zone === "Middle" ? "moderate" : r.hud_roof_zone ? "none" : null;
  }
  for (const r of await read<{ geoid: string; a_share: unknown; vzone_share: unknown }>(dir, "hazard_flood_county")) {
    const h = get(r.geoid);
    h.aShare = num(r.a_share);
    h.vShare = num(r.vzone_share);
  }
  for (const r of await read<{ geoid: string; irc_sdc: string | null }>(dir, "hazard_seismic_county")) {
    const sdc = r.irc_sdc ?? "";
    get(r.geoid).seismic = sdc.startsWith("E") ? "E" : sdc.startsWith("D") ? "D" : sdc ? "none" : null;
  }
  for (const r of await read<{ geoid: string; iecc_zone: unknown }>(dir, "climate_zone_county")) get(r.geoid).climateZone = num(r.iecc_zone);

  const ho = await read<{ geoid: string; premium_per_policy_2022: unknown }>(dir, "homeowners_insurance_county");
  const national = num(ho.find((r) => r.geoid === "00000")?.premium_per_policy_2022);
  if (national) for (const r of ho) if (r.geoid !== "00000" && num(r.premium_per_policy_2022)) get(r.geoid).premiumIndex = num(r.premium_per_policy_2022)! / national;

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
