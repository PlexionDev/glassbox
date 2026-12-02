/**
 * ADU unit draws shared by the place-level checks (E-060 cli/adu-low-tail.ts, E-065 cli/adu-place-noise.ts).
 *
 * What:   The ADU transfer test's units — Oregon city-years 2021–2023 (DLCD HB 4006 reports), New Hampshire
 *         town-years 2020–2022 (town reports), Washington place-years when that file is present, and California
 *         tuning counties' 2022 and 2023 county-years (hide-one-county) — each with the model's parameter draws split
 *         into an uptake part (California all-type level for the unit's uptake type, fitted draw by draw with the
 *         held-out county left out for California, × home-value factor) and the rest (P_pencil × single-family
 *         detached homes × county demand absorption). A unit's permits in draw d are min(1, uptake × transfer) × rest
 *         (transfer factor outside California only). No ramp and no count noise, as in the published ranges.
 * Guards: California rows pass assertAduTuningRows (D-082: tuning counties, 2022–2023 only); the county permit table
 *         passes dropSealed (D-087).
 * Inputs: data/processed tables; place CSVs in GLASSBOX_ADU_TRANSFER_DIR (not committed while terms are confirmed).
 */

import { readFileSync } from "node:fs";
import { withdrawnTables } from "./withdrawn-inputs.ts";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { assertAduTuningRows } from "./adu-lock.ts";
import { dropSealed } from "./sealed.ts";
import { absorption, aduPrototype, drawParameters, get, medianHomeDensity, param, proForma, quantile, type AssumptionFile, type Draws } from "../model/index.ts";

const DATA = "data/processed";
const DIR = process.env.GLASSBOX_ADU_TRANSFER_DIR ?? "";
type Cls = "urban" | "not urban";

async function read<T>(table: string, columns: string[]): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];
}
const num = (x: unknown) => (x == null || x === "" ? 0 : Number(x));
function csv(path: string): Record<string, string>[] {
  const lines = readFileSync(path, "utf8").trim().split(/\r?\n/);
  const split = (l: string) => {
    const out: string[] = [];
    let cur = "", q = false;
    for (const ch of l) {
      if (ch === '"') q = !q;
      else if (ch === "," && !q) { out.push(cur); cur = ""; }
      else cur += ch;
    }
    return [...out, cur];
  };
  const head = split(lines[0]!);
  return lines.slice(1).map((l) => Object.fromEntries(split(l).map((v, i) => [head[i]!, v])));
}

/** Unit: one place-year (or California county-year) with its model draws. `place` is the county FIPS for California. */
export interface Unit { state: string; place: string; county: string; year: number; observed: number; value: number; absorptionP50: number; lfGrowth: number; uptake: Float64Array; rest: Float64Array }

/** Builds every unit with D parameter draws (production assumption files and seed); `where` labels the hold-out guard. */
export async function loadAduUnits(D: number, where: string): Promise<{ units: Unit[]; transferFor: (min: number) => Float64Array; seed: number }> {
  if (!DIR) throw new Error("set GLASSBOX_ADU_TRANSFER_DIR to the folder with the Oregon and New Hampshire place CSVs");
  const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  const bench = parseYaml(readFileSync("assumptions/benchmarks.yaml", "utf8")) as AssumptionFile;
  const base = parseYaml(readFileSync("assumptions/baseline.yaml", "utf8")) as AssumptionFile;
  const seed = param(base, "seed").value;
  const sigmaCal = JSON.parse(readFileSync("validation/sigma_calibration.json", "utf8")) as { split: { tuning_counties: string[] } };
  const ids = ["adu_uptake_home_value_elasticity", "adu_all_in_cost_per_sqft_ca", "adu_rent_to_median_ratio", "opex_vacancy_share", "risk_premium_small_builder",
    "construction_rate_spread", "adu_construction_months", "yield_dispersion", "demand_healthy_vacancy", "demand_vacancy_response", "demand_job_decline_response",
    "demand_labour_force_decline_response", "demand_absorption_floor"];
  const P: Draws = drawParameters([scen], ids, D, seed);
  // Transfer factor under each candidate minimum (same random stream as production; with mode and max fixed, a lower
  // minimum moves every quantile of the triangular distribution down, most in the lower tail).
  const transferFor = (min: number): Float64Array => {
    const f = structuredClone(scen);
    // Still the FLAT factor (E-100 note): this check describes the pre-E-100 transfer; the production run now pools it by
    // state and county type (model/src/aduPool.ts), so coverage figures from here are for the flat form.
    const p = f.parameters.find((x) => x.id === "adu_transfer_factor_outside_ca")!;
    (p.distribution as { min: number }).min = min;
    return drawParameters([f], ["adu_transfer_factor_outside_ca"], D, seed).get("adu_transfer_factor_outside_ca")!;
  };
  const beta = get(P, "adu_uptake_home_value_elasticity"), sigma = get(P, "yield_dispersion");

  type PermitRow = { state_fips: string; geoid: string; county_name: string; year: number; units_1: unknown; value_1: unknown };
  const permits = dropSealed(await read<PermitRow>("permits_county_annual", ["state_fips", "geoid", "county_name", "year", "units_1", "value_1"])).rows;
  const acs = new Map((await read<{ geoid: string; units_1_detached: number | null; housing_units: number | null; median_gross_rent_usd: number | null; median_value_usd: number | null; occupied: number | null; vacant_for_rent: number | null; vacant_for_sale: number | null }>(
    "acs5_housing", ["geoid", "units_1_detached", "housing_units", "median_gross_rent_usd", "median_value_usd", "occupied", "vacant_for_rent", "vacant_for_sale"])).map((r) => [r.geoid, r]));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const rates = await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]);
  const treasury = (y: number) => (rates.find((r) => Number(r.year) === y && !r.partial_year)?.ust_10y_pct ?? 4) / 100;
  const tracts = Map.groupBy((await read<{ geoid: string; land_sqmi: number; housing_units: number | null }>("tract_housing", ["geoid", "land_sqmi", "housing_units"])), (t) => t.geoid);
  const cls = (g: string): Cls => {
    const a = acs.get(g), l = land.get(g) ?? 0;
    let d = a?.housing_units && l > 0 ? a.housing_units / l : 0;
    d = medianHomeDensity((tracts.get(g) ?? []).map((t) => ({ housingUnits: t.housing_units ?? 0, landSqmi: t.land_sqmi }))) ?? d;
    return d >= 750 ? "urban" : "not urban";
  };
  // Demand absorption inputs, as cli/run.ts (D-048, E-038): jobs and labour force 2019–2024.
  const FROM = 2019, TO = 2024;
  const emp = new Map((await read<{ geoid: string; year: number; employment: number | null }>("qcew_county_annual", ["geoid", "year", "employment"]))
    .filter((r) => Number(r.year) === FROM || Number(r.year) === TO).map((r) => [`${r.geoid}|${Number(r.year)}`, num(r.employment)]));
  const laus = new Map((withdrawnTables().has("laus_county_annual") ? [] : await read<{ geoid: string; year: number; labor_force: number | null }>("laus_county_annual", ["geoid", "year", "labor_force"])) // D-444
    .filter((r) => Number(r.year) === FROM || Number(r.year) === TO).map((r) => [`${r.geoid}|${Number(r.year)}`, num(r.labor_force)]));
  const growth = (m: Map<string, number>, g: string) => { const a = m.get(`${g}|${FROM}`), b = m.get(`${g}|${TO}`); return a && b ? (b / a) ** (1 / (TO - FROM)) - 1 : 0; };
  const absorptionOf = (g: string): Float64Array => {
    const a = acs.get(g);
    const avail = (a?.vacant_for_rent ?? 0) + (a?.vacant_for_sale ?? 0);
    const vacancy = a?.occupied ? avail / (a.occupied + avail) : 0;
    const inp = { availableVacancy: vacancy, jobGrowth: growth(emp, g), laborForceGrowth: growth(laus, g) };
    return Float64Array.from({ length: D }, (_, d) => absorption(inp, { healthyVacancy: get(P, "demand_healthy_vacancy")[d]!, vacancyResponse: get(P, "demand_vacancy_response")[d]!,
      jobDeclineResponse: get(P, "demand_job_decline_response")[d]!, laborForceDeclineResponse: get(P, "demand_labour_force_decline_response")[d]!, floor: get(P, "demand_absorption_floor")[d]! }));
  };

  const recent = permits.filter((r) => Number(r.year) >= 2021);
  const val = (rows: typeof recent) => rows.reduce((s, r) => s + num(r.value_1), 0) / Math.max(1, rows.reduce((s, r) => s + num(r.units_1), 0));
  const caVal = val(recent.filter((r) => r.state_fips === "06"));
  const county = new Map<string, { geoid: string; scaler: number; name: string; state: string }>();
  for (const [g, rows] of Map.groupBy(recent, (r) => r.geoid)) {
    const v = val(rows);
    county.set(g, { geoid: g, scaler: Number.isFinite(v) && v > 0 ? v / caVal : 1, name: rows[0]!.county_name, state: rows[0]!.state_fips });
  }
  const byName = (state: string, name: string) => [...county.values()].find((k) => k.state === state && k.name.replace(/ County$/, "") === name.replace(/ County$/, ""));

  const proto = aduPrototype(param(bench, "adu_min_size_sqft").value);
  const pencil = (d: number, rent: number, scaler: number, y: number) => proForma(
    proto,
    { rentPerUnitMonthly: rent * get(P, "adu_rent_to_median_ratio")[d]!, hardCostPerSqft: get(P, "adu_all_in_cost_per_sqft_ca")[d]! * scaler, landCostPerProject: 0 },
    { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: 0, opexAndVacancyShare: get(P, "opex_vacancy_share")[d]! },
    { treasury10y: treasury(y), riskPremium: get(P, "risk_premium_small_builder")[d]!, constructionRate: treasury(y) + get(P, "construction_rate_spread")[d]!, constructionMonths: get(P, "adu_construction_months")[d]!, yieldDispersion: sigma[d]! },
  ).pPencil;

  // California calibration rows (tuning counties, 2022–2023, all ADU types: the transfer factor was fitted against all-type counts).
  const ca = assertAduTuningRows((await read<{ county_name: string; year: number; adu_permits: unknown }>("ca_adu_county_year", ["county_name", "year", "adu_permits"]))
    .filter((r) => [2022, 2023].includes(Number(r.year)) && sigmaCal.split.tuning_counties.includes(r.county_name)), where);
  const caRows = ca.flatMap((r) => { const k = byName("06", r.county_name), a = k ? acs.get(k.geoid) : undefined; return k && a?.units_1_detached && a.median_gross_rent_usd ? [{ r, k, a, t: cls(k.geoid) }] : []; });
  const wMeanLog = (xs: { w: number; v: number | null | undefined }[]) => {
    let sw = 0, s = 0;
    for (const x of xs) if (x.v && x.v > 0 && x.w > 0) { sw += x.w; s += x.w * Math.log(x.v); }
    return sw > 0 ? s / sw : undefined;
  };
  const logRef = wMeanLog(caRows.map((x) => ({ w: x.a.units_1_detached!, v: x.a.median_value_usd })))!;
  const caTypeRef = (t: Cls) => wMeanLog(caRows.filter((x) => x.t === t).map((x) => ({ w: x.a.units_1_detached!, v: x.a.median_value_usd }))) ?? logRef;
  const vf = (d: number, value: number | null | undefined, ref: number) => (value && value > 0 ? Math.exp(beta[d]! * (Math.log(value) - ref)) : 1);
  // Per-draw California denominators per row (pencil × homes × value factor), reused by every level fit.
  const caDen = caRows.map((x) => Float64Array.from({ length: D }, (_, d) => pencil(d, x.a.median_gross_rent_usd!, x.k.scaler, Number(x.r.year)) * x.a.units_1_detached! * vf(d, x.a.median_value_usd, caTypeRef(x.t))));
  const levelDraws = (t: Cls, leaveOut?: string): Float64Array => Float64Array.from({ length: D }, (_, d) => {
    let n = 0, s = 0;
    caRows.forEach((x, i) => { if (x.t === t && x.k.geoid !== leaveOut) { n += num(x.r.adu_permits); s += caDen[i]![d]!; } });
    return s > 0 ? n / s : 0;
  });
  const levels = { urban: levelDraws("urban"), "not urban": levelDraws("not urban") };

  // Out-of-state place rows (same files and windows as cli/adu-transfer.ts).
  const classes = csv(`${DIR}/density_classes_nh_ma_or_2020.csv`);
  const placeHU = new Map(classes.map((r) => [`${r.state}|${r.name}`, num(r.housing_units_2020)]));
  type Row = { state: string; place: string; countyGeoid: string; year: number; observed: number; hu: number };
  const rows: Row[] = [];
  const orLookup = new Map(csv(`${DIR}/oregon_city_class_lookup.csv`).map((r) => [r.city, r]));
  for (const r of csv(`${DIR}/oregon_hb4006_adu_by_city_2018_2023.csv`)) {
    const y = Number(r.year), lk = orLookup.get(r.city!);
    if (r.reported !== "yes" || y < 2021 || y > 2023 || !lk) continue;
    const k = byName("41", lk.county!);
    if (k) rows.push({ state: "OR", place: r.city!, countyGeoid: k.geoid, year: y, observed: num(r.adu_permitted), hu: num(lk.hu2020) });
  }
  for (const f of ["nh_towns_se.csv", "nh_towns_nw.csv"]) {
    for (const r of csv(`${DIR}/${f}`)) {
      const y = Number(r.year);
      if (r.measure !== "permits_issued" || y < 2020 || y > 2022) continue;
      const k = byName("33", r.county!);
      if (k) rows.push({ state: "NH", place: r.town!, countyGeoid: k.geoid, year: y, observed: num(r.adu_count), hu: placeHU.get(`NH|${r.town} town`) ?? placeHU.get(`NH|${r.town}`) ?? 0 });
    }
  }
  try {
    for (const r of csv(`${DIR}/wa_adu_by_place.csv`)) {
      const k = byName("53", r.county!);
      if (k && num(r.hu) > 0) rows.push({ state: "WA", place: r.place!, countyGeoid: k.geoid, year: Number(r.year), observed: num(r.adu_permits), hu: num(r.hu) });
    }
  } catch { /* no Washington file */ }
  const stateLogRef = (st: string, t: Cls) => {
    const rs = [...acs].filter(([g]) => g.startsWith(st)).map(([g, a]) => ({ g, w: a.units_1_detached ?? 0, v: a.median_value_usd }));
    return wMeanLog(rs.filter((r) => cls(r.g) === t)) ?? wMeanLog(rs) ?? logRef;
  };
  const absCache = new Map<string, Float64Array>();
  const absOf = (g: string) => absCache.get(g) ?? (absCache.set(g, absorptionOf(g)), absCache.get(g)!);
  const p50 = (xs: Float64Array) => quantile(Float64Array.from(xs).sort(), 0.5);

  const units: Unit[] = [];
  for (const r of rows.filter((x) => x.hu > 0)) {
    const a = acs.get(r.countyGeoid)!, k = county.get(r.countyGeoid)!, t = cls(r.countyGeoid), ref = stateLogRef(k.state, t), ab = absOf(r.countyGeoid);
    const sfd = r.hu * (a.units_1_detached ?? 0) / Math.max(1, a.housing_units ?? 1);
    // Uptake (level × value factor) is capped at 1 after the transfer factor, as in runAduBenchmark.
    const uptake = Float64Array.from({ length: D }, (_, d) => levels[t][d]! * vf(d, a.median_value_usd, ref));
    const rest = Float64Array.from({ length: D }, (_, d) => pencil(d, a.median_gross_rent_usd ?? 0, k.scaler, r.year) * sfd * ab[d]!);
    units.push({ state: r.state, place: r.place, county: r.countyGeoid, year: r.year, observed: r.observed, value: a.median_value_usd ?? 0, absorptionP50: p50(ab), lfGrowth: growth(laus, r.countyGeoid), uptake, rest });
  }
  // California county-years, hide-one-county.
  for (const g of [...new Set(caRows.map((x) => x.k.geoid))]) {
    const t = cls(g), lv = levelDraws(t, g), ab = absOf(g);
    for (const [i, x] of caRows.entries()) {
      if (x.k.geoid !== g) continue;
      const uptake = Float64Array.from({ length: D }, (_, d) => lv[d]! * vf(d, x.a.median_value_usd, caTypeRef(t)));
      const rest = Float64Array.from({ length: D }, (_, d) => caDen[i]![d]! / vf(d, x.a.median_value_usd, caTypeRef(t)) * ab[d]!); // pencil × homes × absorption
      units.push({ state: "CA", place: g, county: g, year: Number(x.r.year), observed: num(x.r.adu_permits), value: x.a.median_value_usd ?? 0, absorptionP50: p50(ab), lfGrowth: growth(laus, g), uptake, rest });
    }
  }

  return { units, transferFor, seed };
}
