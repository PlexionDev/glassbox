/**
 * Calibrate σ — how much project returns vary within a county (D-051).
 *
 * What:   Fits σ (the log-normal spread of project yields that turns yields
 *         into the share of projects that pencil) to California's county ADU
 *         permit rates, on a TUNING subset of counties and years, and writes
 *         the split so the held-out part stays untouched for the Phase 3
 *         retrocast (validation/sigma_calibration.json).
 * Why:    σ was a judgment parameter and the top driver of the ADU and fee
 *         results. Across California counties, ADU rates per single-family
 *         home should follow each county's share of ADUs that pencil, and how
 *         steeply they follow it identifies σ.
 * Method: expected permits(county, year) = A × P_c(σ) × single-family homes,
 *         where P_c comes from the ADU pro forma at central assumptions (local
 *         rent, local cost scaler); A is the overall uptake level. Fit by
 *         Poisson likelihood (handles counties with few permits), σ on a grid
 *         0.10–1.20; uncertainty by resampling tuning counties (1,000 times).
 * Split:  tuning = two thirds of counties (fixed by a hash of the county name,
 *         not by results) × report years 2022–2023; held out for Phase 3 =
 *         the other third of counties (all years) and every county in 2024–2025.
 * Usage:  node cli/calibrate-sigma.ts   (after `make data`)
 */

import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { aduPrototype, makeRng, param, proForma, roomShareCentral, type AssumptionFile } from "../model/index.ts";

const DATA = "data/processed";
const TUNING_YEARS = [2022, 2023];
const SIGMA_GRID = Array.from({ length: 111 }, (_, i) => 0.1 + i * 0.01);
const BOOTSTRAP = 1000;

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? 0 : Number(x));
const isTuningCounty = (name: string) => parseInt(createHash("sha1").update(name).digest("hex").slice(0, 8), 16) % 3 !== 0;

async function main(): Promise<void> {
  const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  const bench = parseYaml(readFileSync("assumptions/benchmarks.yaml", "utf8")) as AssumptionFile;
  const c = (id: string) => param(scen, id).value;

  const permits = (await read<{ state_fips: string; geoid: string; county_name: string; year: number; units_1: unknown; value_1: unknown }>(
    "permits_county_annual", ["state_fips", "geoid", "county_name", "year", "units_1", "value_1"])).filter((r) => r.state_fips === "06");
  const acs = new Map((await read<{ geoid: string; units_1_detached: number | null; median_gross_rent_usd: number | null; housing_units: number | null; built_1939_earlier: number | null; year_built_total: number | null }>(
    "acs5_housing", ["geoid", "units_1_detached", "median_gross_rent_usd", "housing_units", "built_1939_earlier", "year_built_total"])).map((r) => [r.geoid, r]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  // Lot room (D-046, validated model): ADUs need a lot with room, as in the scenario itself.
  const roomCoef = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const roomCoef3 = [...roomCoef, 0, 0].slice(0, 3) as [number, number, number];
  const USE_ROOM = process.env.GLASSBOX_SIGMA_EXPOSURE === "room"; // tested and rejected (D-057 uptake iteration 1)
  const BY_CLASS = process.env.GLASSBOX_SIGMA_LEVEL === "class"; // uptake level per county type: tested (D-057 uptake iteration 2), not adopted pending review
  const densityClass = (geoid: string) => {
    const a = acs.get(geoid)!, l = land.get(geoid) ?? 0;
    const d = a.housing_units && l > 0 ? a.housing_units / l : 0;
    return d >= 750 ? "urban" : d >= 75 ? "suburban" : "rural";
  };
  const adu = await read<{ county_name: string; year: number; adu_permits: unknown }>("ca_adu_county_year", ["county_name", "year", "adu_permits"]);
  const rates = (await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]))
    .filter((r) => !r.partial_year && r.ust_10y_pct != null);
  const treasury = (y: number) => (rates.find((r) => Number(r.year) === y)?.ust_10y_pct ?? 4) / 100;

  // County cost scaler: recent 1-unit permit valuation per home ÷ California's.
  const recent = permits.filter((r) => Number(r.year) >= 2021);
  const val = (rows: typeof recent) => rows.reduce((s, r) => s + num(r.value_1), 0) / Math.max(1, rows.reduce((s, r) => s + num(r.units_1), 0));
  const caVal = val(recent);
  const byName = new Map<string, { geoid: string; scaler: number }>();
  for (const [geoid, rows] of Map.groupBy(recent, (r) => r.geoid)) {
    const name = rows[0]!.county_name.replace(/ County$/, "");
    const v = val(rows);
    byName.set(name, { geoid, scaler: Number.isFinite(v) && v > 0 ? v / caVal : 1 });
  }

  type Obs = { county: string; year: number; permits: number; sfd: number; rent: number; scaler: number; cls: string };
  const roomOf = (geoid: string) => {
    const a = acs.get(geoid)!, l = land.get(geoid) ?? 0;
    return a.housing_units && l > 0 && a.year_built_total ? roomShareCentral(a.housing_units / l, (a.built_1939_earlier ?? 0) / a.year_built_total, roomCoef3) : 1;
  };
  const all: Obs[] = [];
  for (const r of adu) {
    const k = byName.get(r.county_name);
    const a = k ? acs.get(k.geoid) : undefined;
    if (!k || !a?.units_1_detached || !a.median_gross_rent_usd) continue;
    all.push({ county: r.county_name, year: Number(r.year), permits: num(r.adu_permits), sfd: a.units_1_detached * (USE_ROOM ? roomOf(k.geoid) : 1), rent: a.median_gross_rent_usd, scaler: k.scaler, cls: densityClass(k.geoid) });
  }
  const tuning = all.filter((o) => isTuningCounty(o.county) && TUNING_YEARS.includes(o.year));
  const proto = aduPrototype(param(bench, "adu_min_size_sqft").value);

  const pencil = (o: Obs, sigma: number) => proForma(
    proto,
    { rentPerUnitMonthly: o.rent * c("adu_rent_to_median_ratio"), hardCostPerSqft: c("adu_all_in_cost_per_sqft_ca") * o.scaler, landCostPerProject: 0 },
    { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: 0, opexAndVacancyShare: c("opex_vacancy_share") },
    { treasury10y: treasury(o.year), riskPremium: c("risk_premium_small_builder"), constructionRate: treasury(o.year) + c("construction_rate_spread"),
      constructionMonths: c("adu_construction_months"), yieldDispersion: sigma },
  ).pPencil;

  // Poisson negative log-likelihood with the level A profiled out (closed form).
  // Uptake level A, profiled out in closed form — one per county type when BY_CLASS.
  const levels = (obs: Obs[], sigma: number, byClass = BY_CLASS) => {
    const key = (o: Obs) => (byClass ? o.cls : "all");
    const num = new Map<string, number>(), den = new Map<string, number>();
    for (const o of obs) {
      num.set(key(o), (num.get(key(o)) ?? 0) + o.permits);
      den.set(key(o), (den.get(key(o)) ?? 0) + pencil(o, sigma) * o.sfd);
    }
    const all = [...num.values()].reduce((a, b) => a + b, 0) / [...den.values()].reduce((a, b) => a + b, 0);
    return (o: Obs) => { const d = den.get(key(o)); return d ? num.get(key(o))! / d : all; };
  };
  const nll = (obs: Obs[], sigma: number) => {
    const A = levels(obs, sigma);
    return obs.reduce((s, o) => { const mu = A(o) * pencil(o, sigma) * o.sfd; return s + mu - (mu > 0 ? o.permits * Math.log(mu) : 0); }, 0);
  };
  const best = (obs: Obs[]) => SIGMA_GRID.reduce((b, s) => { const v = nll(obs, s); return v < b.v ? { s, v } : b; }, { s: NaN, v: Infinity }).s;

  const sigmaHat = best(tuning);
  const counties = [...new Set(tuning.map((o) => o.county))];
  const rng = makeRng(20261015);
  const boot: number[] = [];
  for (let b = 0; b < BOOTSTRAP; b++) {
    const pick = counties.map(() => counties[Math.floor(rng() * counties.length)]!);
    boot.push(best(pick.flatMap((cn) => tuning.filter((o) => o.county === cn))));
  }
  boot.sort((a, b) => a - b);
  const atEdge = boot.filter((s) => s >= SIGMA_GRID.at(-1)! - 1e-9).length / boot.length;
  const q = (f: number) => boot[Math.round(f * (boot.length - 1))]!;
  const profile = SIGMA_GRID.filter((_, i) => i % 5 === 0).map((s) => ({ sigma: Number(s.toFixed(2)), neg_log_likelihood: Number(nll(tuning, s).toFixed(1)) }));

  // Hide-one-county test (D-057): refit σ and the level A without each tuning county, then estimate its permits.
  const hideOne = counties.map((cn) => {
    const rest = tuning.filter((o) => o.county !== cn);
    // The adopted method (D-051, D-057): σ from the single-level fit, uptake level per county type.
    const sig = best(rest);
    const A = levels(rest, sig, true);
    const own = tuning.filter((o) => o.county === cn);
    const actual = own.reduce((s, o) => s + o.permits, 0);
    const estimated = own.reduce((s, o) => s + A(o) * pencil(o, sig) * o.sfd, 0);
    return { county: cn, class: own[0]!.cls, sigma_without: Number(sig.toFixed(2)), actual, estimated: Math.round(estimated), log_error: Number(Math.log((actual + 0.5) / (estimated + 0.5)).toFixed(3)) };
  });
  const absErr = hideOne.map((h) => Math.abs(h.log_error)).sort((a, b) => a - b);
  const heldCounties = [...new Set(all.map((o) => o.county))].filter((cn) => !isTuningCounty(cn)).sort();
  const result = {
    method: "Poisson fit of California county ADU permits to A × P_pencil(σ) × single-family detached homes; σ grid 0.10–1.20; county bootstrap (D-051)",
    data_terms: "HCD APR (data.ca.gov): no restrictions on public use; written confirmation requested",
    split: {
      tuning_counties: counties.sort(),
      tuning_years: TUNING_YEARS,
      held_out_for_phase3: { counties_all_years: heldCounties, all_counties_years: [2024, 2025] },
      rule: "county in tuning set iff sha1(county name) mod 3 ≠ 0 — fixed in advance, not chosen by results",
    },
    tuning_observations: tuning.length,
    sigma: Number(sigmaHat.toFixed(2)),
    sigma_bootstrap_p10: Number(q(0.1).toFixed(2)),
    sigma_bootstrap_p50: Number(q(0.5).toFixed(2)),
    sigma_bootstrap_p90: Number(q(0.9).toFixed(2)),
    bootstrap_share_at_grid_top: Number(atEdge.toFixed(3)),
    sigma_bootstrap_p75: Number(q(0.75).toFixed(2)),
    profile,
    hide_one_county: {
      method: "refit σ and the per-type levels without the county, estimate its 2022–2023 ADU permits; error = log((actual + 0.5) / (estimated + 0.5)) (D-057)",
      method_tested: "σ from the single-level fit without the county; uptake level per county type (rural / suburban / urban) without the county — the method the ADU scenario uses",
      typical_abs_log_error: absErr[Math.floor(absErr.length / 2)],
      by_class: Object.fromEntries([...Map.groupBy(hideOne, (h) => h.class)].map(([k, hs]) => {
        const a = hs.map((h) => h.log_error).sort((x, y) => x - y);
        return [k, { n: a.length, median_log_error: a[Math.floor(a.length / 2)], typical_abs: [...a].map(Math.abs).sort((x, y) => x - y)[Math.floor(a.length / 2)] }];
      })),
      p90_abs_log_error: absErr[Math.round(0.9 * (absErr.length - 1))],
      sigma_range_without_one: [Math.min(...hideOne.map((h) => h.sigma_without)), Math.max(...hideOne.map((h) => h.sigma_without))],
      counties: hideOne,
    },
    note: "Held-out counties and years were not used for fitting or scoring here; Phase 3 scores the method on them.",
  };
  writeFileSync("validation/sigma_calibration.json", JSON.stringify(result, null, 1) + "\n");
  console.log(`σ = ${result.sigma} (bootstrap 80% range ${result.sigma_bootstrap_p10}–${result.sigma_bootstrap_p90}); tuning: ${counties.length} counties × ${TUNING_YEARS.join(", ")} (${tuning.length} observations); held out: ${heldCounties.length} counties + 2024–2025`);
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
