/**
 * Turbocharger shared inputs (D-240): the county inputs and per-draw terms that T1's option economics use, loaded once so
 * T1 (cli/turbo-t1.ts) and T2 (cli/turbo-t2.ts) evaluate exactly the same economics. Not read by production.
 * Integrity: the caller refuses masked states before calling; sealed county-years are dropped from the permit table
 * (cli/sealed.ts); the FHFA vintage is checked against its recorded SHA-256 (D-240).
 */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { countyFeeDraws, drawParameters, get, makeRng, quantile, sample, validateAssumptions, type AssumptionFile, type FeeClass, type FeePool } from "../../model/index.ts";
import { dropSealed } from "../../cli/sealed.ts";
import { CELLS, evaluate, ownerChannelDraws, type CountyInputs, type DrawInputs } from "./options.ts";
import { layerVintage, originInfoDate, type LayerInput } from "./vintage.ts";
import { ruleIdsForUnits, rulesInForce, type RulesRegister } from "./rules.ts";

/** P1 fix 6 (D-245): the layer inputs dated by publication (turbo/assumptions/layer_input_vintages.json). */
export const layerInputs = (file = "turbo/assumptions/layer_input_vintages.json"): LayerInput[] => (JSON.parse(readFileSync(file, "utf8")) as { inputs: LayerInput[] }).inputs;

export interface T1Options { state: string; draws: number; seed: number; shift: number; dataDir: string; landFile: string;
  /** T3 (E-174): multiplies each county's FHFA land price, to carry the 2024 cross-section back to an origin year. */
  landScale?: (geoid: string) => number;
  /** T3 (E-174): counties whose permit rows must not enter the state valuation per unit (the locked demand counties). */
  excludeFromState?: Set<string> }

export const num = (x: unknown) => (x == null || x === "" ? NaN : Number(x));
export async function read<T>(dir: string, table: string): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${table}.parquet`) })) as unknown as T[];
}
export const yamlFile = (p: string) => { const f = parseYaml(readFileSync(p, "utf8")) as AssumptionFile; const e = validateAssumptions(f, p); if (e.length) throw new Error(e.join("\n")); return f; };
export const med = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? quantile(s, 0.5) : NaN; };

/** Census regions by state FIPS (Census Bureau regions and divisions). */
export const REGION_OF: Record<string, string> = Object.fromEntries([
  ...["09", "23", "25", "33", "34", "36", "42", "44", "50"].map((f) => [f, "Northeast"]),
  ...["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"].map((f) => [f, "Midwest"]),
  ...["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"].map((f) => [f, "South"]),
  ...["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"].map((f) => [f, "West"]),
]);

export async function loadT1Inputs(opt: T1Options) {
  const { state: STATE, draws: DRAWS, seed: SEED, shift: SHIFT, dataDir: DATA, landFile: LAND_FILE } = opt;
  const files = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml", "turbo/assumptions/t1_judgment.yaml"].map(yamlFile);
  const ids = files.flatMap((f) => f.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id));
  const P = drawParameters(files, ids, DRAWS, SEED);
  const fixed = (id: string) => files.flatMap((f) => f.parameters).find((p) => p.id === id)!.value;
  const SHRINK_UNITS = fixed("t1_bps_shrink_units"); // turbo/assumptions/t1_judgment.yaml
  const g = (id: string) => (P.has(id) ? get(P, id) : Float64Array.from({ length: DRAWS }, () => fixed(id)));

  // D-240: the dated FHFA vintage, checked against its recorded SHA-256 before any data is read (D-240, D-322).
  const man = JSON.parse(readFileSync("data/frozen/manifest.json", "utf8")) as { files: { file: string; sha256: string }[] };
  const entry = man.files.find((f) => f.file === LAND_FILE && (f as { source_id?: string }).source_id === "fhfa_land_county");
  if (!entry || createHash("sha256").update(readFileSync(LAND_FILE)).digest("hex") !== entry.sha256)
    throw new Error(`${LAND_FILE}: not the fhfa_land_county vintage listed in data/frozen/manifest.json, or its SHA-256 does not match (D-240)`);

  // --- county tables
  const acs = (await read<Record<string, unknown>>(DATA, "acs5_housing")).filter((r) => String(r.geoid).startsWith(STATE) && String(r.geoid).length === 5);
  const area = new Map((await read<{ geoid: string; land_sqmi: number }>(DATA, "county_land_area")).map((r) => [String(r.geoid), Number(r.land_sqmi)]));
  const permitsAll = (await read<Record<string, unknown>>(DATA, "permits_county_annual")).filter((r) => String(r.state_fips) === STATE)
    .map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }));
  const { rows: permits, dropped } = dropSealed(permitsAll);
  const lastYear = Math.max(...permits.map((r) => r.year));
  const recent = permits.filter((r) => r.year > lastYear - 3);
  const land = new Map(((await parquetReadObjects({ file: await asyncBufferFromFile(LAND_FILE) })) as Record<string, unknown>[]).map((r) => [String(r.geoid), r]));
  const rates = (await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>(DATA, "treasury_yields_annual"))
    .filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((a, b) => Number(a.year) - Number(b.year));
  const T0 = Number(rates.at(-1)!.ust_10y_pct) / 100;
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const perUnit = (rows: Record<string, unknown>[], t: string) => {
    const v = rows.reduce((a, r) => a + (num(r[`value_${t}`]) || 0), 0), u = rows.reduce((a, r) => a + (num(r[`units_${t}`]) || 0), 0);
    return { perUnit: u > 0 ? v / u : NaN, units: u };
  };
  const stateHard = Object.fromEntries(["1", "2", "34", "5p"].map((t) => [t, perUnit(opt.excludeFromState ? recent.filter((r) => !opt.excludeFromState!.has(String(r.geoid))) : recent, t).perUnit]));
  const stateInterior = med([...land.values()].filter((r) => String(r.geoid).startsWith(STATE)).map((r) => num(r.interior_sqft)));
  const stateLandSqft = med([...land.values()].filter((r) => String(r.geoid).startsWith(STATE)).map((r) => num(r.land_value_per_acre) / 43560));
  const stateLot = med([...land.values()].filter((r) => String(r.geoid).startsWith(STATE)).map((r) => num(r.lot_size_sqft)));

  const zRng = makeRng(SEED ^ 0x7a1);
  const z = Float64Array.from({ length: DRAWS }, () => sample({ type: "normal", mean: 0, sd: 1 }, 0, zRng));
  const sources: Record<string, string> = {
    medianValue: "ACS 5-year median_value_usd (data/processed/acs5_housing; 2020–2024 dollars as published, not deflated)", newHomeValue: "ACS median_value_built_2020_later_usd (null where not published: t1_new_sf_value_ratio × median value)",
    medianRent: "ACS median_gross_rent_usd", incomeMedian: "ACS median_household_income_usd", incomeP80: "ACS household_income_p80_usd", ptaxRate: "ACS median_real_estate_taxes_usd ÷ median_value_usd",
    hardPerUnit: `BPS county valuation ÷ units by structure type (Census: valuations may differ from true cost; multiplied by t1_hard_cost_vs_valuation, shown as a component), ${lastYear - 2}–${lastYear}, imputed estimates, sealed county-years dropped (${dropped} rows); each county's value shrunk toward the state's by its unit count, (u × county + ${SHRINK_UNITS} × state) ÷ (u + ${SHRINK_UNITS}); dollars of ${lastYear - 2}–${lastYear}`,
    hardPerSqft1: "BPS 1-unit valuation per unit ÷ FHFA typical interior square feet (state median where missing)",
    landPerSqft: `FHFA land value per acre ÷ 43,560 (fhfa_land_county, version 4.0 June 2024, a pooled cross-section in its own dollars, not deflated, ${LAND_FILE}, SHA-256 checked; state median where missing)`,
    roomLotSqft: "FHFA typical lot size, at least 5,000 sq ft", feePerUnit: "pooled county fee (assumptions/fees_pooled.json, E-101) at each draw",
    treasury: `10-year Treasury, ${rates.at(-1)!.year} annual average (treasury_yields_annual), plus --treasury-shift ${SHIFT}`,
  };

  const counties = acs.map((a) => {
    const geoid = String(a.geoid);
    const L = land.get(geoid);
    const cty = recent.filter((r) => r.geoid === geoid);
    // County valuation per unit shrunk toward the state's by its unit count: (u × county + 30 × state) ÷ (u + 30), so a county
    // with few units of a type (an outlier valuation) moves toward the state value.
    const hp = (t: string) => { const x = perUnit(cty, t); return x.units > 0 && Number.isFinite(x.perUnit) ? (x.units * x.perUnit + SHRINK_UNITS * stateHard[t]!) / (x.units + SHRINK_UNITS) : stateHard[t]!; };
    const density = num(a.housing_units) / (area.get(geoid) ?? NaN);
    const cls: FeeClass = density >= 750 ? "urban" : density >= 75 ? "suburban" : "rural";
    const interior = L ? num(L.interior_sqft) : stateInterior;
    return { geoid, cls, households: num(a.occupied), fee: countyFeeDraws(pool, geoid, STATE, cls, z), base: {
      geoid, medianValue: num(a.median_value_usd), newHomeValue: Number.isFinite(num(a.median_value_built_2020_later_usd)) ? num(a.median_value_built_2020_later_usd) : null,
      medianRent: num(a.median_gross_rent_usd), incomeMedian: num(a.median_household_income_usd), incomeP80: num(a.household_income_p80_usd), ptaxRate: num(a.median_real_estate_taxes_usd) / num(a.median_value_usd),
      hardPerUnit: { u1: hp("1"), u2: hp("2"), u34: hp("34"), u5p: hp("5p") },
      hardPerSqft1: hp("1") / (Number.isFinite(interior) ? interior : stateInterior),
      landPerSqft: (L && Number.isFinite(num(L.land_value_per_acre)) ? num(L.land_value_per_acre) / 43560 : stateLandSqft) * (opt.landScale ? opt.landScale(geoid) : 1),
      roomLotSqft: Math.max(5000, L && Number.isFinite(num(L.lot_size_sqft)) ? num(L.lot_size_sqft) : stateLot),
    } };
  }).filter((c) => Number.isFinite(c.base.medianValue) && Number.isFinite(c.base.medianRent));

  const drawAt = (d: number): DrawInputs => ({
    treasury: T0 + SHIFT, treasury0: T0, k: g("t1_passthrough_k")[d]!, constructionSpread: g("construction_rate_spread")[d]!,
    softCostShare: g("soft_cost_share")[d]!, opexShare: g("opex_vacancy_share")[d]!, ptaxReference: g("ptax_reference_rate")[d]!,
    parkingPerUnit: g("parking_spaces_required_per_unit")[d]!, parkingCostPerSpace: g("parking_cost_per_space")[d]!,
    aduRentRatio: g("adu_rent_to_median_ratio")[d]!, aduSqft: g("adu_min_size_sqft")[d]!, aduMonths: g("adu_construction_months")[d]!,
    approvalMonths: g("ac_permit_months_now")[d]!,
    premium: { sf_sale: g("t1_premium_sf_sale")[d]!, sf_rent: g("t1_premium_sf_rent")[d]!, adu: g("t1_premium_adu")[d]!, u2_4: g("t1_premium_2_4")[d]!, u5_19: g("t1_premium_5_19")[d]!,
      u20p: g("t1_premium_20p")[d]!, rehab: g("t1_premium_rehab")[d]! },
    months: { sf: g("t1_months_sf")[d]!, u2_4: g("t1_months_2_4")[d]!, u5_19: g("t1_months_5_19")[d]!, u20p: g("t1_months_20p")[d]!,
      rehab: g("t1_months_rehab")[d]!, sale: g("t1_months_sale")[d]! },
    rentRatio2_4: g("t1_rent_ratio_2_4")[d]!, rentRatio5p: g("t1_rent_ratio_5p")[d]!, newSfValueRatio: g("t1_new_sf_value_ratio")[d]!,
    splitValueRatio: g("t1_split_value_ratio")[d]!, demolition: g("t1_demolition_per_project")[d]!, oldHomePriceRatio: g("t1_old_home_price_ratio")[d]!,
    lots5_19: g("t1_lots_5_19")[d]!, lots20p: g("t1_lots_20p")[d]!, assemblyPremium: g("t1_assembly_premium")[d]!, elevatorPerUnit: g("t1_elevator_per_unit")[d]!,
    rehabCost: g("t1_rehab_cost")[d]!, hardVsValuation: g("t1_hard_cost_vs_valuation")[d]!,
    ownerMortgageSpread: g("t1_owner_mortgage_spread")[d]!, ownerDownShare: g("t1_owner_down_share")[d]!, ownerPaymentToIncome: g("t1_owner_payment_to_income")[d]!, rentRatioSf: g("t1_rent_ratio_sf")[d]!, contractorOpShare: g("t1_contractor_op_share")[d]!, rehabUplift: g("t1_rehab_value_uplift")[d]!, smallLotSqft: g("t1_small_lot_sqft")[d]!,
  });
  const draws = Array.from({ length: DRAWS }, (_, d) => drawAt(d));
  // P1 fix 6 (D-245): this origin's vintage label (strict only if every dated layer input was published by its information date)
  const vintage = { origin: lastYear, information_date: originInfoDate(lastYear), ...layerVintage(originInfoDate(lastYear), layerInputs()) };
  // P3 (D-248): the code, accessibility and lending rules in force at this origin (validation/rules_register.json). Recorded
  // only: no number here reads them (the model's current thresholds are compared with the register in model_thresholds).
  const register = JSON.parse(readFileSync("validation/rules_register.json", "utf8")) as RulesRegister;
  const at = rulesInForce(register, { jurisdiction: STATE, date: vintage.information_date });
  const rules = { date: vintage.information_date, in_force: at.inForce.map((r) => r.id), unknown: at.unknown.map((u) => `${u.rule.id} (${u.why})`),
    by_units: Object.fromEntries([1, 2, 4, 12, 30].map((u) => [u, ruleIdsForUnits(register, STATE, vintage.information_date, u)])) };
  return { files, P, g, fixed, SHRINK_UNITS, acs, area, permits, dropped, lastYear, recent, T0, rates, sources, counties, draws, vintage, rules };
}

/** Per-draw owner wanting-to-build rate for a state: the Northeast-centred t1_owner_want_rate draws scaled by the state's
 *  region rate ÷ the Northeast rate (validation/turbo/owner_rate.json, tools/turbo_owner_rate.py). */
export function ownerWantDraws(g: (id: string) => Float64Array, state: string, file = "validation/turbo/owner_rate.json"): Float64Array {
  const ownerRates = (JSON.parse(readFileSync(file, "utf8")) as { regions: Record<string, { rate_per_qualified_household_per_year: number }> }).regions;
  const region = REGION_OF[state];
  if (!region || !ownerRates[region]) throw new Error(`state ${state}: no Census region or no owner rate for it`);
  const scale = ownerRates[region]!.rate_per_qualified_household_per_year / ownerRates.Northeast!.rate_per_qualified_household_per_year;
  return Float64Array.from(g("t1_owner_want_rate"), (x) => x * scale);
}

/** One county's owner-commissioned homes a year, per draw (Paul, 2026-10-20; turbo/src/options.ts ownerChannelDraws), and
 *  whether the owner's value beats cost on some vacant lot in each draw. */
export function ownerHomesForCounty(c: { households: number; fee: ArrayLike<number>; base: Omit<CountyInputs, "feePerUnit"> & { newHomeValue: number | null; medianValue: number } },
                                    draws: DrawInputs[], want: ArrayLike<number>): { homes: Float64Array; beats: boolean[] } {
  const vacantCells = CELLS.filter((x) => x.existing === "vacant");
  const beats = draws.map((d, i) => vacantCells.some((cell) => (evaluate("new_sf_owner", cell, { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, d).m ?? -1) > 0));
  const value = draws.map((d) => c.base.newHomeValue ?? c.base.medianValue * d.newSfValueRatio); // per draw, as evaluate uses it
  return { homes: ownerChannelDraws(c.households, beats, value, { ...c.base, feePerUnit: 0 } as CountyInputs, draws, want), beats };
}
