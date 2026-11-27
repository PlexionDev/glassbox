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
 * Final:  --final-test <out.json> (D-229, freeze checklist item 11, run by `make final-accuracy` only): refuses until the
 *         freeze tag exists (an annotated model-freeze-<n> tag on HEAD), before any data is read; then fits the adopted
 *         method on the tuning rows exactly as above and scores it ONCE on the D-082 final test set (the 21 hold-out
 *         counties in 2020–2023 and every California county in 2024–2025; validation/locked_test_set.json), under the
 *         rule stated in advance there (adu_uptake_final_rule). It writes only <out.json>, never sigma_calibration.json.
 * Usage:  node cli/calibrate-sigma.ts   (after `make data`)
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { aduFinalTestRows, assertAduTuningRows, loadAduFinalTest } from "./adu-lock.ts";
import { requireFreezeTag } from "./freeze-tag.ts";
import { existsSync } from "node:fs";
import { parseArgs } from "node:util";
import { dropSealed } from "./sealed.ts";
import { parse as parseYaml } from "yaml";
import { aduPrototype, makeRng, medianHomeDensity, param, proForma, roomShareCentral, type AssumptionFile } from "../model/index.ts";

const DATA = "data/processed";
const TUNING_YEARS = [2022, 2023];
const SIGMA_GRID = Array.from({ length: 191 }, (_, i) => 0.1 + i * 0.01); // 0.10–2.00 (E-037)
const BOOTSTRAP = 1000;

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? 0 : Number(x));
const isTuningCounty = (name: string) => parseInt(createHash("sha1").update(name).digest("hex").slice(0, 8), 16) % 3 !== 0;

const { values: cliOpts } = parseArgs({ options: { "final-test": { type: "string" } } });

async function main(): Promise<void> {
  const FINAL_OUT = cliOpts["final-test"];
  const freezeTag = FINAL_OUT ? requireFreezeTag("calibrate-sigma --final-test (the locked ADU set, D-082)") : undefined; // before any data is read
  if (FINAL_OUT && (process.env.GLASSBOX_SIGMA_EXPOSURE || process.env.GLASSBOX_SIGMA_LEVEL || process.env.GLASSBOX_UPTAKE_COVARIATES))
    throw new Error("--final-test scores the adopted method only: unset GLASSBOX_SIGMA_EXPOSURE, GLASSBOX_SIGMA_LEVEL and GLASSBOX_UPTAKE_COVARIATES");
  if (FINAL_OUT && existsSync(FINAL_OUT)) throw new Error(`${FINAL_OUT} exists: the locked ADU set is scored once (D-057, D-082)`);
  const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  const bench = parseYaml(readFileSync("assumptions/benchmarks.yaml", "utf8")) as AssumptionFile;
  const c = (id: string) => param(scen, id).value;

  const permitsRaw = await read<{ state_fips: string; geoid: string; county_name: string; year: number; units_1: unknown; value_1: unknown }>(
    "permits_county_annual", ["state_fips", "geoid", "county_name", "year", "units_1", "value_1"]);
  const permits = dropSealed(permitsRaw).rows.filter((r) => r.state_fips === "06"); // D-151: sealed dropped (California only)
  const acs = new Map((await read<{ geoid: string; units_1_detached: number | null; median_gross_rent_usd: number | null; housing_units: number | null; built_1939_earlier: number | null; year_built_total: number | null;
    median_value_usd: number | null; median_household_income_usd: number | null; owner_1_detached: number | null }>(
    "acs5_housing", ["geoid", "units_1_detached", "median_gross_rent_usd", "housing_units", "built_1939_earlier", "year_built_total", "median_value_usd", "median_household_income_usd", "owner_1_detached"])).map((r) => [r.geoid, r]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  // Lot room (D-046, validated model): ADUs need a lot with room, as in the scenario itself.
  const roomCoef = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const roomCoef3 = [...roomCoef, 0, 0].slice(0, 3) as [number, number, number];
  const USE_ROOM = process.env.GLASSBOX_SIGMA_EXPOSURE === "room"; // tested and rejected (D-057 uptake iteration 1)
  const BY_CLASS = process.env.GLASSBOX_SIGMA_LEVEL === "class"; // uptake level per county type: tested (D-057 uptake iteration 2), not adopted pending review
  // Uptake type: urban / not urban by the tract holding the county's median home (E-019, E-021); county-wide density as fallback.
  const tracts = Map.groupBy((await read<{ geoid: string; land_sqmi: number; housing_units: number | null }>("tract_housing", ["geoid", "land_sqmi", "housing_units"])), (t) => t.geoid);
  const densityClass = (geoid: string) => {
    const a = acs.get(geoid)!, l = land.get(geoid) ?? 0;
    let d = a.housing_units && l > 0 ? a.housing_units / l : 0;
    d = medianHomeDensity((tracts.get(geoid) ?? []).map((t) => ({ housingUnits: t.housing_units ?? 0, landSqmi: t.land_sqmi }))) ?? d;
    return d >= 750 ? "urban" : "not urban"; // two uptake types (E-021)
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

  // cov: candidate explanations for uptake beyond the pro forma (Stage A experiments; logs, not used by the adopted fit).
  type Obs = { county: string; geoid: string; year: number; permits: number; sfd: number; rent: number; scaler: number; cls: string; cov: Record<string, number> };
  const roomOf = (geoid: string) => {
    const a = acs.get(geoid)!, l = land.get(geoid) ?? 0;
    return a.housing_units && l > 0 && a.year_built_total ? roomShareCentral(a.housing_units / l, (a.built_1939_earlier ?? 0) / a.year_built_total, roomCoef3) : 1;
  };
  const all: Obs[] = [];
  for (const r of adu) {
    const k = byName.get(r.county_name);
    const a = k ? acs.get(k.geoid) : undefined;
    if (!k || !a?.units_1_detached || !a.median_gross_rent_usd) continue;
    const cov = {
      rent: Math.log(a.median_gross_rent_usd), home_value: Math.log(a.median_value_usd || a.median_gross_rent_usd * 200),
      income: Math.log(a.median_household_income_usd || 1), owner_share: Math.log(Math.max(0.01, (a.owner_1_detached ?? 0) / a.units_1_detached)),
      size: Math.log(a.units_1_detached), cost: Math.log(k.scaler),
    };
    all.push({ county: r.county_name, geoid: k.geoid, year: Number(r.year), permits: num(r.adu_permits), sfd: a.units_1_detached * (USE_ROOM ? roomOf(k.geoid) : 1), rent: a.median_gross_rent_usd, scaler: k.scaler, cls: densityClass(k.geoid), cov });
  }
  const tuning = assertAduTuningRows(all.filter((o) => isTuningCounty(o.county) && TUNING_YEARS.includes(o.year)).map((o) => ({ ...o, county_name: o.county })), "calibrate-sigma tuning rows");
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

  // Uptake also scales with home value (E-011 → adopted in E-015): level(type) × P_pencil × exposure × exp(β·x),
  // x = log home value; β fitted on the counties in use (grid −2…4). Shared by the adopted fit and the experiments.
  const BETA = Array.from({ length: 61 }, (_, i) => -2 + i * 0.1);
  const pc = new Map<string, number>();
  const pen = (o: Obs, s: number) => { const k = `${o.county}|${o.year}|${s.toFixed(2)}`; let v = pc.get(k); if (v === undefined) { v = pencil(o, s); pc.set(k, v); } return v; };
  const covLevels = (obs: Obs[], sig: number, b: number, x: (o: Obs) => number) => {
    const nu = new Map<string, number>(), de = new Map<string, number>();
    for (const o of obs) { nu.set(o.cls, (nu.get(o.cls) ?? 0) + o.permits); de.set(o.cls, (de.get(o.cls) ?? 0) + pen(o, sig) * o.sfd * Math.exp(b * x(o))); }
    return (o: Obs) => (de.get(o.cls) ? nu.get(o.cls)! / de.get(o.cls)! : 0);
  };
  const fitBeta = (obs: Obs[], sig: number, x: (o: Obs) => number) => {
    let bestB = 0, bestV = Infinity;
    for (const b of BETA) {
      const A = covLevels(obs, sig, b, x);
      let v = 0;
      for (const o of obs) { const mu = A(o) * pen(o, sig) * o.sfd * Math.exp(b * x(o)); v += mu - (mu > 0 ? o.permits * Math.log(mu) : 0); }
      if (v < bestV) { bestV = v; bestB = b; }
    }
    return bestB;
  };
  // E-018: value relative to the exposure-weighted average of the same county type, from the counties in use.
  const typeCentered = (obs: Obs[], key: string) => {
    const mean = new Map<string, number>();
    for (const cls of new Set(obs.map((o) => o.cls))) {
      const os = obs.filter((o) => o.cls === cls);
      mean.set(cls, os.reduce((s, o) => s + o.sfd * o.cov[key]!, 0) / os.reduce((s, o) => s + o.sfd, 0));
    }
    return (o: Obs) => o.cov[key]! - (mean.get(o.cls) ?? 0);
  };

  // Hide-one-county test (D-057): refit σ and the level A without each tuning county, then estimate its permits.
  const hideOne = counties.map((cn) => {
    const rest = tuning.filter((o) => o.county !== cn);
    // The adopted method (D-051, D-057, E-015): σ from the single-level fit, uptake level per county type, home-value
    // term with β fitted without the county.
    const sig = best(rest);
    const homeValue = typeCentered(rest, "home_value");
    const b = fitBeta(rest, sig, homeValue);
    const A = covLevels(rest, sig, b, homeValue);
    const own = tuning.filter((o) => o.county === cn);
    const actual = own.reduce((s, o) => s + o.permits, 0);
    const estimated = own.reduce((s, o) => s + A(o) * pen(o, sig) * o.sfd * Math.exp(b * homeValue(o)), 0);
    // Stage values behind the estimate (error attribution, docs/TUNING-PROGRAM.md §1): estimate = Σ years level × value term × P_pencil × exposure.
    const o0 = own[0]!;
    const stages = { exposure_sf_detached: Math.round(o0.sfd), p_pencil: Number((own.reduce((s, o) => s + pen(o, sig), 0) / own.length).toFixed(4)),
      uptake_level: Number((A(o0) * Math.exp(b * homeValue(o0))).toFixed(5)), beta_without: Number(b.toFixed(1)), years: own.length, rent: o0.rent,
      cost_scaler: Number(o0.scaler.toFixed(3)), home_value: Math.round(Math.exp(o0.cov.home_value!)) };
    return { county: cn, class: own[0]!.cls, sigma_without: Number(sig.toFixed(2)), actual, estimated: Math.round(estimated), log_error: Number(Math.log((actual + 0.5) / (estimated + 0.5)).toFixed(3)), stages };
  });
  const absErr = hideOne.map((h) => Math.abs(h.log_error)).sort((a, b) => a - b);
  // E-200 C4 gate (D-441; validation/registrations/e200_registration.json changes.C4_within_county_spread.gate), committed
  // before it is run: the adopted hide-one-county method with the statewide σ (off) against σ × r_c, r_c the county's
  // within-county spread of rents and values over the national mean (validation/e200/county_yield_spread.json), on the
  // same tuning rows; errors per county-year, paired. C4 stays on only if the on arm is no worse: mean |log error| not
  // higher by more than 0.02, nor by more than 2 standard errors of the paired difference. Scored once: refuses if the
  // result file exists. Writes validation/e200/c4_gate.json only (never sigma_calibration.json).
  if (process.env.GLASSBOX_SIGMA_COUNTY_SPREAD === "gate") {
    const GATE_OUT = "validation/e200/c4_gate.json";
    if (existsSync(GATE_OUT)) throw new Error(`${GATE_OUT} exists: the C4 gate is scored once`);
    const spread = JSON.parse(readFileSync("validation/e200/county_yield_spread.json", "utf8")) as { s_bar: number; counties: Record<string, { r: number }> };
    const rOf = (o: Obs) => spread.counties[o.geoid]?.r ?? 1;
    const arm = (scaled: boolean) => {
      const cache = new Map<string, number>();
      const pf = (o: Obs, sg: number) => { const k = `${o.county}|${o.year}|${sg.toFixed(2)}`; let v = cache.get(k); if (v === undefined) { v = pencil(o, scaled ? sg * rOf(o) : sg); cache.set(k, v); } return v; };
      const lv = (obs: Obs[], sg: number) => { let n0 = 0, d0 = 0; for (const o of obs) { n0 += o.permits; d0 += pf(o, sg) * o.sfd; } return n0 / d0; };
      const nl = (obs: Obs[], sg: number) => { const A = lv(obs, sg); return obs.reduce((t, o) => { const mu = A * pf(o, sg) * o.sfd; return t + mu - (mu > 0 ? o.permits * Math.log(mu) : 0); }, 0); };
      const bst = (obs: Obs[]) => SIGMA_GRID.reduce((b, sg) => { const v = nl(obs, sg); return v < b.v ? { s: sg, v } : b; }, { s: NaN, v: Infinity }).s;
      const cl = (obs: Obs[], sg: number, b: number, x: (o: Obs) => number) => {
        const nu = new Map<string, number>(), de = new Map<string, number>();
        for (const o of obs) { nu.set(o.cls, (nu.get(o.cls) ?? 0) + o.permits); de.set(o.cls, (de.get(o.cls) ?? 0) + pf(o, sg) * o.sfd * Math.exp(b * x(o))); }
        return (o: Obs) => (de.get(o.cls) ? nu.get(o.cls)! / de.get(o.cls)! : 0);
      };
      const fb = (obs: Obs[], sg: number, x: (o: Obs) => number) => {
        let bestB = 0, bestV = Infinity;
        for (const b of BETA) { const A = cl(obs, sg, b, x); let v = 0; for (const o of obs) { const mu = A(o) * pf(o, sg) * o.sfd * Math.exp(b * x(o)); v += mu - (mu > 0 ? o.permits * Math.log(mu) : 0); } if (v < bestV) { bestV = v; bestB = b; } }
        return bestB;
      };
      return counties.flatMap((cn) => {
        const rest = tuning.filter((o) => o.county !== cn);
        if (BY_CLASS) throw new Error("the C4 gate uses the adopted single-level σ fit");
        const sg = bst(rest), hv = typeCentered(rest, "home_value"), b = fb(rest, sg, hv), A = cl(rest, sg, b, hv);
        return tuning.filter((o) => o.county === cn).map((o) => {
          const est = A(o) * pf(o, sg) * o.sfd * Math.exp(b * hv(o));
          return { county: cn, year: o.year, r: rOf(o), sigma_without: Number(sg.toFixed(2)), actual: o.permits, estimated: Number(est.toFixed(2)), log_error: Math.log((o.permits + 0.5) / (est + 0.5)) };
        });
      });
    };
    const off = arm(false), on = arm(true);
    // the off arm must be the adopted hide-one test: its county totals equal the hide-one estimates above
    for (const h of hideOne) {
      const e = off.filter((x) => x.county === h.county).reduce((t, x) => t + x.estimated, 0);
      if (Math.abs(Math.round(e) - h.estimated) > 1) throw new Error(`C4 gate: the off arm does not reproduce the adopted hide-one estimate for ${h.county}`);
    }
    const d = on.map((x, i) => Math.abs(x.log_error) - Math.abs(off[i]!.log_error));
    const n = d.length, D = d.reduce((a, b) => a + b, 0) / n;
    const se = Math.sqrt(d.reduce((a, b) => a + (b - D) ** 2, 0) / (n - 1) / n);
    const meanAbs = (xs: { log_error: number }[]) => xs.reduce((t, x) => t + Math.abs(x.log_error), 0) / xs.length;
    const worse = D > 0.02 || (D > 0 && D > 2 * se);
    mkdirSync("validation/e200", { recursive: true });
    writeFileSync(GATE_OUT, JSON.stringify({
      experiment: "E-200", decision: "D-441", change: "C4_within_county_spread", label: "California hide-one-county check of sigma, C4 on against off (the registered gate); tuning rows only, scored once",
      rule: "on stays only if mean |log error| per county-year is not higher than off's by more than 0.02 and not by more than 2 SE of the paired difference",
      county_years: n, counties: counties.length, mean_abs_log_error_off: Number(meanAbs(off).toFixed(4)), mean_abs_log_error_on: Number(meanAbs(on).toFixed(4)),
      paired_difference: Number(D.toFixed(4)), paired_se: Number(se.toFixed(4)), worse, pass: !worse,
      r_listed_for: on.filter((x) => spread.counties[tuning.find((o) => o.county === x.county)!.geoid]).length, s_bar: spread.s_bar,
      rows: off.map((x, i) => ({ county: x.county, year: x.year, r: on[i]!.r, actual: x.actual, estimated_off: x.estimated, estimated_on: on[i]!.estimated,
        log_error_off: Number(x.log_error.toFixed(4)), log_error_on: Number(on[i]!.log_error.toFixed(4)) })),
    }, null, 1) + "\n");
    console.log(`C4 gate: ${worse ? "FAIL (worse)" : "PASS (no worse)"}; written to ${GATE_OUT}`);
    return;
  }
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
      method: "refit σ, the per-type levels and the home-value β (value relative to the county type, E-018) without the county, estimate its 2022–2023 ADU permits; error = log((actual + 0.5) / (estimated + 0.5)) (D-057, E-015)",
      method_tested: "σ from the single-level fit without the county; uptake level per county type (rural / suburban / urban) × (home value)^β, both without the county — the method the ADU scenario uses (β drawn from its range there)",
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
  // D-229 (item 11): the one-time score on the D-082 final test set, with the adopted method fitted on every tuning row.
  if (FINAL_OUT) {
    const lockDoc = JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { adu_uptake_final_rule?: { band: [number, number] } };
    const rule = lockDoc.adu_uptake_final_rule;
    if (!rule) throw new Error("validation/locked_test_set.json has no adu_uptake_final_rule: the pass rule is stated before scoring (D-229)");
    if ((rule as { approved?: { before_scoring?: boolean } }).approved?.before_scoring !== true)
      throw new Error("adu_uptake_final_rule has no approval recorded before scoring (D-232)");
    const spec = loadAduFinalTest();
    const test = aduFinalTestRows(all.map((o) => ({ ...o, county_name: o.county })), spec);
    const homeValue = typeCentered(tuning, "home_value");
    const b = fitBeta(tuning, sigmaHat, homeValue);
    const A = covLevels(tuning, sigmaHat, b, homeValue);
    const est = (o: Obs) => A(o) * pen(o, sigmaHat) * o.sfd * Math.exp(b * homeValue(o));
    const rowsOut = test.map((o) => ({ county: o.county, year: o.year, class: o.cls, actual: o.permits, estimated: Number(est(o).toFixed(1)) }));
    const obs = rowsOut.reduce((a, r) => a + r.actual, 0), estT = rowsOut.reduce((a, r) => a + r.estimated, 0);
    const ratio = estT > 0 ? obs / estT : NaN;
    const byCounty = [...Map.groupBy(rowsOut, (r) => r.county)].map(([county, rs]) => {
      const a = rs.reduce((x, r) => x + r.actual, 0), e = rs.reduce((x, r) => x + r.estimated, 0);
      return { county, class: rs[0]!.class, county_years: rs.length, actual: a, estimated: Math.round(e), log_error: Number(Math.log((a + 0.5) / (e + 0.5)).toFixed(3)) };
    });
    const med = (xs: number[]) => { const v = [...xs].sort((p, q) => p - q); return v.length ? v[Math.floor(v.length / 2)]! : null; };
    // Coverage from the raw HCD rows (not the filtered ones): every final-test county-year in the table is scored or
    // listed with the reason it could not be.
    const scored = new Set(rowsOut.map((r) => `${r.county}|${r.year}`));
    const rawFinal = aduFinalTestRows(adu.map((r) => ({ ...r, county_name: String(r.county_name).replace(/ County$/, ""), year: Number(r.year) })), spec);
    const dropped = rawFinal.filter((r) => !scored.has(`${r.county_name}|${r.year}`)).map((r) => {
      const k = byName.get(r.county_name), a = k ? acs.get(k.geoid) : undefined;
      return { county: r.county_name, year: r.year, reason: !k ? "no county permit valuation (cost scaler)" : !a?.units_1_detached ? "no ACS single-family detached count" : "no ACS median gross rent" };
    });
    const yearsPresent = [...new Set(rawFinal.map((r) => r.year))].sort();
    writeFileSync(FINAL_OUT, JSON.stringify({
      decision: "D-229 (item 11; the D-082 set)", freeze_tag: freezeTag, rule,
      method: "the adopted ADU uptake method (σ from the single-level fit, uptake level per county type, home-value β; E-015, D-051, D-057) fitted on every tuning row, then estimated for each final-test county-year; nothing is refitted on the test rows",
      test_set: { counties: spec.counties, years: spec.years, all_counties_years: spec.allCountiesYears, county_years_scored: rowsOut.length,
        county_years_in_the_table: rawFinal.length, years_in_the_table: yearsPresent, not_scored: dropped,
        every_test_county_year_in_the_data_scored: dropped.length === 0 },
      sigma: Number(sigmaHat.toFixed(2)), beta: Number(b.toFixed(1)),
      pooled: { actual: obs, estimated: Math.round(estT), observed_over_estimated: Number(ratio.toFixed(3)) },
      pass: Number.isFinite(ratio) && ratio >= rule.band[0] && ratio <= rule.band[1],
      by_county: byCounty, median_log_error: med(byCounty.map((r) => r.log_error)), median_abs_log_error: med(byCounty.map((r) => Math.abs(r.log_error))),
      hide_one_county_typical_abs_log_error_for_comparison: absErr[Math.floor(absErr.length / 2)],
    }, null, 1) + "\n");
    console.log(`locked ADU set scored once: ${rowsOut.length} county-years -> ${FINAL_OUT}`);
    return;
  }
  // Stage A experiments (docs/TUNING-PROGRAM.md): GLASSBOX_UPTAKE_COVARIATES=rent,home_value,... tests each candidate
  // explanation alone: uptake = level(type) × P_pencil(σ) × exposure × exp(β·x), β fitted on the tuning counties
  // without the held-out one (σ as adopted). Compared with the adopted method county by county (paired), so the
  // one-standard-error rule can be applied. Writes validation/experiments/uptake_covariates.json; the adopted
  // calibration above is untouched.
  const covList = (process.env.GLASSBOX_UPTAKE_COVARIATES ?? "").split(",").filter(Boolean);
  if (covList.length) {
    const adopted = new Map(hideOne.map((h) => [h.county, h.log_error]));
    const report: Record<string, unknown> = {};
    for (const name of covList) {
      const x = (o: Obs) => o.cov[name]!;
      const betaAll = fitBeta(tuning, sigmaHat, x);
      const rows = counties.map((cn) => {
        const rest = tuning.filter((o) => o.county !== cn);
        const sig = best(rest);
        const b = fitBeta(rest, sig, x);
        const nu = new Map<string, number>(), de = new Map<string, number>();
        for (const o of rest) { nu.set(o.cls, (nu.get(o.cls) ?? 0) + o.permits); de.set(o.cls, (de.get(o.cls) ?? 0) + pen(o, sig) * o.sfd * Math.exp(b * x(o))); }
        const own = tuning.filter((o) => o.county === cn);
        const actual = own.reduce((s, o) => s + o.permits, 0);
        const est = own.reduce((s, o) => s + (nu.get(o.cls)! / de.get(o.cls)!) * pen(o, sig) * o.sfd * Math.exp(b * x(o)), 0);
        const e = Math.log((actual + 0.5) / (est + 0.5));
        return { county: cn, class: own[0]!.cls, beta_without: Number(b.toFixed(1)), log_error: Number(e.toFixed(3)), improvement: Math.abs(adopted.get(cn)!) - Math.abs(e) };
      });
      const abs = rows.map((r) => Math.abs(r.log_error)).sort((a, b) => a - b);
      const d = rows.map((r) => r.improvement);
      const mean = d.reduce((a, b) => a + b, 0) / d.length;
      const se = Math.sqrt(d.reduce((a, b) => a + (b - mean) ** 2, 0) / (d.length - 1) / d.length);
      const byClass = Object.fromEntries([...Map.groupBy(rows, (r) => r.class)].map(([k, rs]) => {
        const a = rs.map((r) => r.log_error).sort((u, v) => u - v);
        return [k, { n: a.length, median_log_error: a[Math.floor(a.length / 2)] }];
      }));
      report[name] = {
        beta_all_tuning: Number(betaAll.toFixed(1)),
        typical_abs_log_error: abs[Math.floor(abs.length / 2)], typical_miss_factor: Number(Math.exp(abs[Math.floor(abs.length / 2)]!).toFixed(2)),
        mean_abs_improvement_vs_adopted: Number(mean.toFixed(3)), se: Number(se.toFixed(3)),
        beats_adopted_by_more_than_one_se: mean > se,
        beta_range_without_one: [Math.min(...rows.map((r) => r.beta_without)), Math.max(...rows.map((r) => r.beta_without))],
        by_class: byClass, counties: rows.map(({ improvement, ...r }) => ({ ...r, improvement: Number(improvement.toFixed(3)) })),
      };
      console.log(`${name}: β ${betaAll.toFixed(1)}, typical miss ×${Math.exp(abs[Math.floor(abs.length / 2)]!).toFixed(2)}, mean |error| improvement ${mean.toFixed(3)} ± ${se.toFixed(3)} (SE)`);
    }
    const adoptedAbs = [...adopted.values()].map(Math.abs).sort((a, b) => a - b);
    mkdirSync("validation/experiments", { recursive: true });
    writeFileSync("validation/experiments/uptake_covariates.json", JSON.stringify({
      method: "hide-one-county on the 34 California tuning counties × 2022–2023; uptake = level(type) × P_pencil(σ) × single-family homes × exp(β·x); σ and levels refit without the county; paired comparison with the adopted method (one-SE rule, docs/TUNING-PROGRAM.md §0.5)",
      adopted: { typical_abs_log_error: adoptedAbs[Math.floor(adoptedAbs.length / 2)], typical_miss_factor: Number(Math.exp(adoptedAbs[Math.floor(adoptedAbs.length / 2)]!).toFixed(2)) },
      candidates: report,
    }, null, 1) + "\n");
    return;
  }
  writeFileSync("validation/sigma_calibration.json", JSON.stringify(result, null, 1) + "\n");
  console.log(`σ = ${result.sigma} (bootstrap 80% range ${result.sigma_bootstrap_p10}–${result.sigma_bootstrap_p90}); tuning: ${counties.length} counties × ${TUNING_YEARS.join(", ")} (${tuning.length} observations); held out: ${heldCounties.length} counties + 2024–2025`);
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
