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
import { aduPrototype, makeRng, param, proForma, type AssumptionFile } from "../model/index.ts";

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
  const acs = new Map((await read<{ geoid: string; units_1_detached: number | null; median_gross_rent_usd: number | null }>(
    "acs5_housing", ["geoid", "units_1_detached", "median_gross_rent_usd"])).map((r) => [r.geoid, r]));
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

  type Obs = { county: string; year: number; permits: number; sfd: number; rent: number; scaler: number };
  const all: Obs[] = [];
  for (const r of adu) {
    const k = byName.get(r.county_name);
    const a = k ? acs.get(k.geoid) : undefined;
    if (!k || !a?.units_1_detached || !a.median_gross_rent_usd) continue;
    all.push({ county: r.county_name, year: Number(r.year), permits: num(r.adu_permits), sfd: a.units_1_detached, rent: a.median_gross_rent_usd, scaler: k.scaler });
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
  const nll = (obs: Obs[], sigma: number) => {
    const exposure = obs.map((o) => pencil(o, sigma) * o.sfd);
    const A = obs.reduce((s, o) => s + o.permits, 0) / exposure.reduce((s, e) => s + e, 0);
    return obs.reduce((s, o, i) => { const mu = A * exposure[i]!; return s + mu - (mu > 0 ? o.permits * Math.log(mu) : 0); }, 0);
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
    note: "Held-out counties and years were not used for fitting or scoring here; Phase 3 scores the method on them.",
  };
  writeFileSync("validation/sigma_calibration.json", JSON.stringify(result, null, 1) + "\n");
  console.log(`σ = ${result.sigma} (bootstrap 80% range ${result.sigma_bootstrap_p10}–${result.sigma_bootstrap_p90}); tuning: ${counties.length} counties × ${TUNING_YEARS.join(", ")} (${tuning.length} observations); held out: ${heldCounties.length} counties + 2024–2025`);
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
