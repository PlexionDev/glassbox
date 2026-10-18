/**
 * Calibrate the cost floor to observed building (D-061).
 *
 * What:   Fits the multiplier on land cost and builder profit (vg_land_profit_multiplier) so that
 *         estimated single-family building — the share of projects that pencil (log-normal spread σ
 *         around the county's value-to-cost ratio) × single-family lots × an uptake level — matches
 *         observed single-family permits in counties that build steadily. Not a zero-gap target:
 *         places can carry a gap and still build some homes; the fit asks how much.
 * Split:  candidate counties are locked by the cross-validation rule (family value_gap_calibration,
 *         ~20%, salted hash of the GEOID, D-057); the multiplier and level are fitted on the rest,
 *         with hide-one-county errors; `--final` scores the locked counties once (before and after).
 * Usage:  node cli/calibrate-cost.ts            (tuning; writes validation/value_gap_calibration.json)
 *         node cli/calibrate-cost.ts --final    (scores the locked set once)
 */

import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { COUNTY_TYPE_THRESHOLDS, densityClass, normalCdf, poolTaxRates, stateTrend, statePremiums, valueGap, type AssumptionFile, type Draws, type InsuranceTrend, type ValueGapCounty } from "../model/index.ts";
import { dropSealed } from "./sealed.ts";

const DATA = "data/processed";
const FINAL_FILE = "validation/final_value_gap_calibration.json";
const SALT = "permit-locked-test-2026-10-15"; // the D-057 lock salt (unchanged by the rename, on purpose)
const FAMILY = "value_gap_calibration";
const GRID = Array.from({ length: 101 }, (_, i) => i * 0.02); // multiplier 0.00–2.00
const YEARS = [2020, 2021, 2022, 2023, 2024];

const lockedByRule = (unit: string) => parseInt(createHash("sha256").update(`${SALT}|${FAMILY}|${unit}`).digest("hex").slice(0, 12), 16) / 16 ** 12 < 0.2;

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null ? 0 : Number(x));

async function main(): Promise<void> {
  const final = process.argv.includes("--final");
  const validate = process.argv.includes("--validate");
  const files = ["scenarios", "value_gap", "hazards"].map((f) => parseYaml(readFileSync(`assumptions/${f}.yaml`, "utf8")) as AssumptionFile);
  const central: Draws = new Map(files.flatMap((f) => f.parameters.map((p) => [p.id, Float64Array.of(p.value)] as const)));
  const elig = parseYaml(readFileSync("assumptions/eligibility.yaml", "utf8")) as AssumptionFile;
  const kOf = (cls: string) => elig.parameters.find((p) => p.id === `eligible_k_${cls}`)!.value;
  let sigma = central.get("yield_dispersion")![0]!; // varied only by --sigma-check
  const rates = await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]);
  const treasury = (rates.filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((a, b) => Number(b.year) - Number(a.year))[0]!.ust_10y_pct ?? 4) / 100;

  // D-087: sealed county-years (validation/sealed_county_years.json) are dropped at load; a county missing any year
  // of 2020–2024 is not "steady" (as before, when a missing year counted as 0), so sealed counties leave the fit whole.
  const permits = dropSealed(await read<{ geoid: string; year: number; units_1: unknown; value_1: unknown }>("permits_county_annual", ["geoid", "year", "units_1", "value_1"])).rows;
  type Acs = { geoid: string; units_1_detached: number | null; housing_units: number | null; median_value_usd: number | null; median_value_built_2020_later_usd: number | null;
    median_household_income_usd: number | null; household_income_p60_usd: number | null; household_income_p80_usd: number | null; median_real_estate_taxes_usd: number | null; occupied: number | null;
    median_real_estate_taxes_usd_moe: number | null; median_value_usd_moe: number | null };
  const acsRows = await read<Acs>("acs5_housing", ["geoid", "units_1_detached", "housing_units", "median_value_usd", "median_value_built_2020_later_usd",
    "median_household_income_usd", "household_income_p60_usd", "household_income_p80_usd", "median_real_estate_taxes_usd", "occupied", "median_real_estate_taxes_usd_moe", "median_value_usd_moe"]);
  const acs = new Map(acsRows.map((r) => [r.geoid, r]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const classOf = (g: string) => { const l = land.get(g) ?? 0; return densityClass(l > 0 ? (acs.get(g)?.housing_units ?? 0) / l : 0, COUNTY_TYPE_THRESHOLDS); };
  // E-136 (D-176): the same pooled tax rates and brought-forward insurance as the production value gap (central values).
  const fixedVg = (id: string) => central.get(id)![0]!;
  const taxPool = poolTaxRates(acsRows.filter((r) => r.geoid.length === 5 && !r.geoid.startsWith("72")).map((r) => ({ geoid: r.geoid, cls: classOf(r.geoid),
    taxes: r.median_real_estate_taxes_usd, taxesMoe: r.median_real_estate_taxes_usd_moe, value: r.median_value_usd, valueMoe: r.median_value_usd_moe })),
    { k0: fixedVg("ptax_pool_k0"), tau2Floor: fixedVg("ptax_tau2_floor"), topCode: fixedVg("ptax_top_code") });
  const hoRows = await read<{ geoid: string; premium_per_policy_2022: number | null; owner_homes_weight: number | null }>("homeowners_insurance_county", ["geoid", "premium_per_policy_2022", "owner_homes_weight"]);
  const ho = new Map(hoRows.map((r) => [r.geoid, r.premium_per_policy_2022]));
  const statePremium = statePremiums(hoRows.map((r) => ({ geoid: r.geoid, premium: r.premium_per_policy_2022, weight: r.owner_homes_weight })));
  const natPremium = ho.get("00000");
  if (natPremium == null) throw new Error("homeowners_insurance_county has no national row (00000)");
  const trend = JSON.parse(readFileSync("assumptions/insurance_trend.json", "utf8")) as InsuranceTrend;

  // Counties that build steadily: single-family permits every year 2020–2024, none below 60% of their mean, mean ≥ 30.
  type Obs = { geoid: string; observed: number; lots: number; households: number; county: ValueGapCounty };
  const obs: Obs[] = [];
  for (const [g, rows] of Map.groupBy(permits.filter((r) => YEARS.includes(Number(r.year))), (r) => r.geoid)) {
    if (YEARS.some((y) => !rows.some((r) => Number(r.year) === y))) continue;
    const units = YEARS.map((y) => num(rows.find((r) => Number(r.year) === y)?.units_1));
    const mean = units.reduce((a, b) => a + b, 0) / units.length;
    const a = acs.get(g), l = land.get(g) ?? 0;
    if (mean < 30 || Math.min(...units) < 0.6 * mean || !a?.units_1_detached || !a.median_value_built_2020_later_usd || !a.median_value_usd || !(l > 0)) continue;
    const val = rows.reduce((s, r) => s + num(r.value_1), 0) / Math.max(1, rows.reduce((s, r) => s + num(r.units_1), 0));
    const density = (a.housing_units ?? 0) / l;
    const cls = density >= 750 ? "urban" : density >= 75 ? "suburban" : "rural";
    obs.push({
      geoid: g, observed: mean, lots: a.units_1_detached, households: a.occupied ?? 0,
      county: {
        hardCostPerHome: val, feesPerHome: Float64Array.of(central.get("fees_per_unit_pa_now")![0]!),
        medianValue: a.median_value_usd, newHomeValue: a.median_value_built_2020_later_usd, medianHouseholdIncome: a.median_household_income_usd ?? 0,
        incomeP60: a.household_income_p60_usd ?? 0, incomeP80: a.household_income_p80_usd ?? 0,
        propertyTaxRate: taxPool.rates.get(g)?.rate ?? fixedVg("ptax_reference_rate"),
        homeownersInsurance: Float64Array.of((ho.get(g) ?? statePremium.get(g.slice(0, 2)) ?? natPremium) * Math.exp(stateTrend(trend, g.slice(0, 2)).mean)),
        vacantOther: 0, vacantOtherEarlier: 0, yearsBetweenVintages: 0, pre1940: 0,
      },
    });
    void kOf(cls);
  }
  // Lock (append-only, same rule as pipeline/crossval.py); record the candidate units for the lock file.
  writeFileSync("validation/value_gap_calibration_units.json", JSON.stringify({ family: FAMILY, units: obs.map((o) => o.geoid).sort() }) + "\n");
  const tune = obs.filter((o) => !lockedByRule(o.geoid)), locked = obs.filter((o) => lockedByRule(o.geoid));

  // Share that pencils at multiplier m: value-to-cost log-normal around the county ratio (σ, D-051).
  const pencil = (o: Obs, m: number) => {
    const p = new Map(central); p.set("vg_land_profit_multiplier", Float64Array.of(m));
    const r = valueGap(o.county, p, treasury, 1);
    return normalCdf(Math.log(r.valueCeiling[0]! / r.costFloor[0]!) / sigma);
  };
  const cache = new Map<string, number>();
  const P = (o: Obs, m: number) => { const k = `${o.geoid}|${m}|${sigma}`; if (!cache.has(k)) cache.set(k, pencil(o, m)); return cache.get(k)!; };
  const level = (os: Obs[], m: number) => os.reduce((s, o) => s + o.observed, 0) / os.reduce((s, o) => s + P(o, m) * o.lots, 0);
  const nll = (os: Obs[], m: number) => { const A = level(os, m); return os.reduce((s, o) => { const mu = A * P(o, m) * o.lots; return s + mu - (mu > 0 ? o.observed * Math.log(mu) : 0); }, 0); };
  const fit = (os: Obs[]) => GRID.reduce((b, m) => { const v = nll(os, m); return v < b.v ? { m, v } : b; }, { m: NaN, v: Infinity }).m;
  const err = (o: Obs, os: Obs[], m: number) => Math.log((o.observed + 0.5) / (level(os, m) * P(o, m) * o.lots + 0.5));
  const mae = (xs: number[]) => xs.reduce((s, x) => s + Math.abs(x), 0) / xs.length;

  if (process.argv.includes("--attribution")) {
    // Stage B1: stage values behind each steady county's hide-one building estimate (multiplier 1, σ central):
    // estimate = level A (refit without the county) × share that pencils × single-family lots. Locked counties are left out.
    const rows = tune.map((o) => {
      const rest = tune.filter((q) => q !== o);
      const A = level(rest, 1);
      return { geoid: o.geoid, observed: Number(o.observed.toFixed(1)), lots: o.lots, households: o.households, p_pencil: Number(P(o, 1).toFixed(4)),
        level: Number(A.toPrecision(4)), estimate: Number((A * P(o, 1) * o.lots).toFixed(1)), log_miss: Number(err(o, rest, 1).toFixed(3)) };
    });
    writeFileSync("validation/diagnostics/building_attribution_rows.json", JSON.stringify({ method: "steady counties (tuning only), multiplier 1, σ central; log_miss = log((observed + 0.5) / (estimate + 0.5))", rows }) + "\n");
    console.log(`${rows.length} counties`);
    return;
  }
  if (process.argv.includes("--sigma-check")) {
    // E-037 check: across σ's range, refit the level on tuning counties (multiplier 1) and compare estimated with
    // observed single-family permits in steadily building counties (Allegheny, York), plus hide-one error overall.
    const named = ["42003", "42133"];
    const rows = [0.35, 0.57, 0.71, 0.97, 1.2, 1.5, 2.0].map((s) => {
      sigma = s;
      const A = level(tune, 1);
      const counties = Object.fromEntries(named.map((g) => {
        const o = obs.find((x) => x.geoid === g);
        if (!o) return [g, "not a steadily building county"];
        if (lockedByRule(g)) return [g, "locked test county (not scored)"];
        return [g, { observed_per_year: Math.round(o.observed), estimated_per_year: Math.round(A * P(o, 1) * o.lots), share_that_pencils: Number(P(o, 1).toFixed(3)) }];
      }));
      return { sigma: s, level: Number(A.toPrecision(3)), tuning_hide_one_mae: Number(mae(tune.map((o) => err(o, tune.filter((q) => q !== o), 1))).toFixed(3)), counties };
    });
    writeFileSync("validation/sigma_building_check.json", JSON.stringify({ method: "multiplier fixed at 1; level A refit on tuning counties at each σ; estimate = A × P_pencil(σ) × single-family lots; observed = mean single-family permits 2020–2024 (E-037)", tuning_counties: tune.length, rows }, null, 1) + "\n");
    console.log(JSON.stringify(rows, null, 1));
    return;
  }
  if (validate) {
    // Validation of the descriptive value gap (D-061): locked counties, multiplier fixed at 1, scored once.
    const VALIDATION_FILE = "validation/final_value_gap_validation.json";
    if (existsSync(VALIDATION_FILE)) throw new Error(`${VALIDATION_FILE} exists: the locked counties have been scored once`);
    const rows = locked.map((o) => {
      const r = valueGap(o.county, central, treasury, 1);
      return { geoid: o.geoid, gapShare: r.gap[0]! / r.valueCeiling[0]!, rate: (1000 * o.observed) / Math.max(1, o.households) };
    });
    const rank = (xs: number[]) => { const idx = xs.map((x, i) => [x, i] as const).sort((a, b) => a[0] - b[0]); const r = new Array<number>(xs.length); idx.forEach(([, i], k) => (r[i] = k)); return r; };
    const spearman = (x: number[], y: number[]) => { const rx = rank(x), ry = rank(y), n = x.length; return 1 - (6 * rx.reduce((s, v, i) => s + (v - ry[i]!) ** 2, 0)) / (n * (n * n - 1)); };
    const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)]! : NaN; };
    const withGap = rows.filter((x) => x.gapShare > 0), noGap = rows.filter((x) => x.gapShare <= 0);
    const quart = [0.25, 0.5, 0.75].map((q) => [...rows].sort((a, b) => a.gapShare - b.gapShare)[Math.floor(q * (rows.length - 1))]!.gapShare);
    const byQuartile = [0, 1, 2, 3].map((k) => median(rows.filter((x) => (k === 0 || x.gapShare > quart[k - 1]!) && (k === 3 || x.gapShare <= quart[k]!)).map((x) => x.rate)));
    const out = {
      description: "Descriptive value gap vs observed single-family building, locked counties never used in any fit, scored once (D-061)",
      counties: rows.length,
      spearman_gap_share_vs_permits_per_1000_households: Number(spearman(rows.map((x) => x.gapShare), rows.map((x) => x.rate)).toFixed(3)),
      median_permits_per_1000_households: { value_gap: Number(median(withGap.map((x) => x.rate)).toFixed(2)), no_value_gap: Number(median(noGap.map((x) => x.rate)).toFixed(2)), n_value_gap: withGap.length, n_no_value_gap: noGap.length },
      median_permits_by_gap_quartile_low_to_high: byQuartile.map((x) => Number(x.toFixed(2))),
      gap_share_quartile_cuts: quart.map((x) => Number(x.toFixed(3))),
    };
    writeFileSync(VALIDATION_FILE, JSON.stringify(out, null, 1) + "\n");
    console.log(JSON.stringify(out, null, 1));
    return;
  }
  const mHat = fit(tune);
  // Diagnostics: lots only (the gap ignored) and lots × growth in housing stock as exposure.
  const lotsOnly = tune.map((o) => { const rest = tune.filter((q) => q !== o); const A = rest.reduce((s, q) => s + q.observed, 0) / rest.reduce((s, q) => s + q.lots, 0); return Math.log((o.observed + 0.5) / (A * o.lots + 0.5)); });
  const rank = (xs: number[]) => { const idx = xs.map((x, i) => [x, i] as const).sort((a, b) => a[0] - b[0]); const r = new Array<number>(xs.length); idx.forEach(([, i], k) => (r[i] = k)); return r; };
  const spearman = (x: number[], y: number[]) => { const rx = rank(x), ry = rank(y), n = x.length; const d2 = rx.reduce((s, v, i) => s + (v - ry[i]!) ** 2, 0); return 1 - (6 * d2) / (n * (n * n - 1)); };
  const ratio = tune.map((o) => Math.log((P(o, 1) + 1e-9)));
  const perLot = tune.map((o) => Math.log(o.observed / o.lots));
  const diagnostics = { lots_only_hide_one_mae: Number(mae(lotsOnly).toFixed(3)), spearman_pencil_share_vs_permits_per_lot: Number(spearman(ratio, perLot).toFixed(3)) };
  const hideOne = (fixed?: number) => tune.map((o) => { const rest = tune.filter((q) => q !== o); return err(o, rest, fixed ?? fit(rest)); });
  const before = hideOne(1), after = hideOne();
  const result = {
    method: "Poisson fit of mean single-family permits 2020–2024 in steadily building counties to A × P_pencil(value ceiling ÷ cost floor; σ) × single-family lots, over the land-and-profit multiplier m (grid 0–2) with A profiled out; hide-one-county errors log((actual + 0.5) / (estimate + 0.5)) (D-061)",
    counties: { candidates: obs.length, tuning: tune.length, locked: locked.length },
    multiplier: Number(mHat.toFixed(2)),
    tuning_hide_one_mae: { before_multiplier_1: Number(mae(before).toFixed(3)), after: Number(mae(after).toFixed(3)) },
    diagnostics,
    locked: "scored once with --final",
  };
  if (final) {
    if (existsSync(FINAL_FILE)) throw new Error(`${FINAL_FILE} exists: the locked counties have been scored once`);
    const score = (m: number) => Number(mae(locked.map((o) => err(o, tune, m))).toFixed(3));
    writeFileSync(FINAL_FILE, JSON.stringify({ description: "Locked value-gap calibration counties, scored once (D-061)", locked_counties: locked.length, mae_before_multiplier_1: score(1), mae_after: score(mHat), multiplier: mHat }, null, 1) + "\n");
  }
  writeFileSync("validation/value_gap_calibration.json", JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify(result, null, 1));
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
