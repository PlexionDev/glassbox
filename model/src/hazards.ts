/**
 * Hazard-driven construction costs and insurance (D-055).
 *
 * What:   Per county, prototype and draw: (1) a multiplier on hard
 *         construction cost for building to local hazard requirements (high
 *         wind, flood zones, seismic design category, snow loads, cold
 *         climate, wildfire), and (2) extra property and flood insurance per home per
 *         year, an operating cost.
 * Why:    The same building costs more to build and insure on the Gulf coast,
 *         in a floodplain or a seismic zone; that changes whether it pencils.
 * Method: Add-ons are shares of hard cost against a code-minimum building with
 *         no hazard (assumptions/hazards.yaml, each sourced or labeled
 *         judgment). Structural premium = max(wind, seismic) — the same
 *         bracing resists both; flood, snow and cold add. Flood applies to the
 *         share of new buildings expected in A and V zones.
 *         County costs already come from local permit valuations, which carry
 *         part of the local code cost, so only the rest is added:
 *           multiplier = ((1 + add-on here) / (1 + add-on at the reference))^(1 − s),
 *         s = share already in valuations (reference = the place a borrowed
 *         cost comes from; none when the county's own valuations are used).
 *         Insurance: the operating-cost share already covers average
 *         insurance, so only the local difference is added — national median
 *         rental premium per home (RHFS, 2023) brought to 2024 × (county
 *         homeowners premium ÷ national, both brought from 2022 to 2024 with
 *         their sourced trends, − 1) — plus expected flood insurance for
 *         buildings in A and V zones (flood is not in the average). Trends
 *         (E-136, localCosts.ts): the county's state and the nation's 2022→2024
 *         growth in owners' insurance (ACS 1-year PUMS, pooled across states),
 *         exp(mean + sd × ins_trend_z); the RHFS median takes half the national
 *         log growth (2023 → 2024). No trend (as-of runs): premiums as of 2022.
 *         Unknown hazards (no data for a county) count as none and are listed.
 */

import type { Draws } from "./params.ts";
import { get } from "./params.ts";
import type { TrendCell } from "./localCosts.ts";

export type HazardPrototype = "adu" | "middle" | "midrise";

export interface HazardProfile {
  geoid: string;
  /** "debris" = HUD wind zones II–III; "hvhz" = Florida High-Velocity Hurricane Zone (Miami-Dade, Broward);
   *  "special" = special wind region, local determination (Alaska: no open mapped design wind speed). */
  wind: "none" | "debris" | "hvhz" | "special" | null;
  /** Share of mapped land in A zones and in V zones (FEMA NFHL); null = no digital map. */
  aShare: number | null;
  vShare: number | null;
  /** freeze-5: where the county's digital flood map covers only part of its land (Westmoreland, 42129: about 2%), the
   *  mapped share of its land; the flood shares above are then of the mapped part only, so the add-on takes them over the
   *  county's land (flood land counted only where mapped, reads low), as the funnel does. Absent = fully mapped. */
  floodMapCoverage?: number;
  seismic: "none" | "D" | "E" | null;
  /** HUD roof-load zone: Middle = moderate, North = heavy. */
  snow: "none" | "moderate" | "heavy" | null;
  /** IECC climate zone number (PNNL-33270). */
  climateZone: number | null;
  /** Wildfire tier and share of homes directly exposed (USFS Wildfire Risk to Communities rasters). */
  wildfire: "none" | "moderate" | "high" | null;
  wildfireExposedShare: number | null;
  /** County homeowners premium per policy ÷ national (Treasury FIO 2022; a county Treasury lacks takes its state's
   *  owner-weighted mean, E-136); null = unknown. */
  premiumIndex: number | null;
  /** E-136: 2022→2024 log growth of homeowners premiums in the county's state and the nation (localCosts.ts);
   *  absent = no trend (premiums as of 2022, as-of runs). */
  premiumTrend?: { state: TrendCell; national: TrendCell };
  /** Median flood policy cost, A and V zones, by occupancy (OpenFEMA v3; county, else state). */
  flood: { sfA?: number; sfV?: number; twoToFourA?: number; twoToFourV?: number; fivePlusA?: number; fivePlusV?: number };
  /** How a tier was set where it differs from the primary source (shown in the math). */
  notes: string[];
}

export interface HazardLine {
  hazard: string;
  tier: string;
  addOn: number;
}

/** Add-on shares for one county, prototype and draw, with the lines behind them. */
export function hazardAddOns(h: HazardProfile, proto: HazardPrototype, p: Draws, d: number, withLines = false): { total: number; lines: HazardLine[] } {
  const v = (key: string) => get(p, `hz_${key}_${proto}`)[d]!;
  const lines: HazardLine[] = [];
  const wind = h.wind === "hvhz" ? v("wind_hvhz") : h.wind === "debris" ? v("wind_debris") : h.wind === "special" ? v("wind_special") : 0;
  const seismic = h.seismic === "E" ? v("seismic_e") : h.seismic === "D" ? v("seismic_d") : 0;
  if (withLines && (wind)) lines.push({ hazard: "wind", tier: h.wind === "special" ? "special wind region, local determination" : h.wind!, addOn: wind });
  if (withLines && (seismic)) lines.push({ hazard: "seismic", tier: `SDC ${h.seismic}`, addOn: seismic });
  const structural = Math.max(wind, seismic);
  if (withLines && (wind && seismic)) lines.push({ hazard: "wind/seismic overlap", tier: "larger of the two applies", addOn: structural - wind - seismic });
  const avoid = get(p, "hz_flood_new_building_share")[d]!;
  const cov = h.floodMapCoverage ?? 1;
  const flood = Math.min(1, (h.aShare ?? 0) * cov * avoid) * v("flood_a") + Math.min(1, (h.vShare ?? 0) * cov * avoid) * v("flood_v");
  if (withLines && (flood)) lines.push({ hazard: "flood", tier: cov < 1 ? `A ${pct(h.aShare == null ? null : h.aShare * cov)}, V ${pct(h.vShare == null ? null : h.vShare * cov)} of the county's land (digital flood map covers ${pct(cov)} of it)` : `A ${pct(h.aShare)}, V ${pct(h.vShare)} of mapped land`, addOn: flood });
  const snow = h.snow === "heavy" ? v("snow_heavy") : h.snow === "moderate" ? v("snow_moderate") : 0;
  if (withLines && (snow)) lines.push({ hazard: "snow", tier: h.snow!, addOn: snow });
  const cz = h.climateZone ?? 0;
  const cold = cz >= 7 ? v("cold_cz78") : cz === 6 ? v("cold_cz6") : cz === 5 ? v("cold_cz5") : 0;
  if (withLines && (cold)) lines.push({ hazard: "cold climate", tier: `IECC zone ${cz}`, addOn: cold });
  const exposed = h.wildfireExposedShare ?? 0;
  const fire = exposed * (h.wildfire === "high" ? v("wildfire_high") : h.wildfire === "moderate" ? v("wildfire_moderate") : 0);
  if (withLines && (fire)) lines.push({ hazard: "wildfire", tier: `${h.wildfire}, ${pct(exposed)} of homes directly exposed`, addOn: fire });
  return { total: structural + flood + snow + cold + fire, lines };
}

/** Hard-cost multiplier relative to the place the base cost comes from (see header). */
export function hazardCostMultiplier(addOnHere: number, addOnReference: number, p: Draws, d: number): number {
  const s = get(p, "hz_cost_in_valuation_share")[d]!;
  return ((1 + addOnHere) / (1 + addOnReference)) ** (1 - s);
}

/** Extra insurance per home per year (USD) beyond what the operating-cost share already covers. */
export function extraInsurancePerHome(h: HazardProfile, proto: HazardPrototype, p: Draws, d: number, unitsPerBuilding = 1): { total: number; base: number; flood: number } {
  // E-136: premiums brought from 2022 to 2024 with the sourced trends (one standard normal per draw, shared by all states).
  const t = h.premiumTrend, z = t ? get(p, "ins_trend_z")[d]! : 0;
  const gState = t ? Math.exp(t.state.mean + t.state.sd * z) : 1, gNation = t ? Math.exp(t.national.mean + t.national.sd * z) : 1;
  const rhfsTo2024 = Math.sqrt(gNation); // the RHFS medians are 2023 premiums: half the 2022→2024 log growth
  const national =
    proto === "adu" ? get(p, "ins_per_unit_1unit")[d]! * get(p, "ins_adu_incremental_share")[d]!
    : proto === "middle" ? get(p, "ins_per_unit_2_4")[d]!
    : get(p, "ins_per_unit_50plus")[d]!;
  const gradient = proto === "midrise" ? get(p, "ins_midrise_gradient_share")[d]! : 1;
  const base = h.premiumIndex == null ? 0 : national * rhfsTo2024 * ((h.premiumIndex * gState) / gNation - 1) * gradient;
  // Expected flood insurance per home: share of new buildings in A / V zones × policy cost per home.
  const avoid = get(p, "hz_flood_new_building_share")[d]!;
  const fallbackA = get(p, "ins_flood_premium_sf_a")[d]!;
  const vToA = get(p, "ins_flood_v_to_a_ratio")[d]!;
  const r24 = get(p, "ins_flood_2_4_to_sf_ratio")[d]!;
  const r5 = get(p, "ins_flood_5plus_to_sf_ratio")[d]!;
  const perHome = (sf: number, small?: number, large?: number) =>
    proto === "adu" ? sf * get(p, "ins_flood_adu_incremental_share")[d]!
    : proto === "middle" ? (small ?? sf * r24) / Math.max(1, unitsPerBuilding)
    : (large ?? sf * r5) / Math.max(1, get(p, "midrise_units_per_building")[d]!);
  const f = h.flood;
  const sfA = f.sfA ?? fallbackA;
  const cov = h.floodMapCoverage ?? 1; // freeze-5: the same share of the county's land as the add-on
  const flood =
    Math.min(1, (h.aShare ?? 0) * cov * avoid) * perHome(sfA, f.twoToFourA, f.fivePlusA) +
    Math.min(1, (h.vShare ?? 0) * cov * avoid) * perHome(f.sfV ?? sfA * vToA, f.twoToFourV, f.fivePlusV);
  return { total: base + flood, base, flood };
}

const pct = (x: number | null) => (x == null ? "unmapped" : `${(100 * x).toFixed(1)}%`);
