/**
 * E-060: do ADU ranges reach low enough in low-value, weak-demand places? (D-086)
 *
 * What:   For the ADU transfer test's units — Oregon city-years 2021–2023 (DLCD HB 4006 reports), New Hampshire
 *         town-years 2020–2022 (town reports), Washington place-years when that file is present, and California
 *         tuning counties' 2022 and 2023 county-years (hide-one-county) — draws the model's range for ADU permits and
 *         checks where the observed count falls in it. Per draw: California all-type uptake level for the unit's
 *         uptake type (fitted with that draw's parameters; the held-out county left out for California) × P_pencil ×
 *         single-family detached homes × home-value factor (β draw; reference = the same type in the unit's own
 *         state, as the scenario) × transfer factor (outside California) × the county's demand absorption (model
 *         formula and inputs: ACS vacancy, QCEW jobs and LAUS labour force 2019–2024). No ramp (the units sit at the
 *         transfer test's matching maturity) and no count noise, as in the published ranges.
 * Why:    Published ADU ranges never reach zero (every factor is bounded away from it); Paul asked whether that
 *         holds up in low-value, weak-demand places, where observed counts are often zero.
 * Inputs: data/processed tables; place CSVs in GLASSBOX_ADU_TRANSFER_DIR (not committed while terms are confirmed).
 * Output: aggregates only (no place rows) to --out (default validation/adu_low_tail.json).
 * Usage:  GLASSBOX_ADU_TRANSFER_DIR=... node cli/adu-low-tail.ts [--draws 2000] [--out path]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { assertAduTuningRows } from "./adu-lock.ts";
import { dropSealed } from "./sealed.ts";
import { absorption, aduPrototype, drawParameters, get, medianHomeDensity, param, proForma, quantile, type AssumptionFile, type Draws } from "../model/index.ts";

const DATA = "data/processed";
const DIR = process.env.GLASSBOX_ADU_TRANSFER_DIR ?? "";
const { values: opts } = parseArgs({ options: { draws: { type: "string", default: "2000" }, out: { type: "string", default: "validation/adu_low_tail.json" } } });
const D = Number(opts.draws);
const CANDIDATE_MINS = [0.25, 0.15, 0.1, 0.05, 0.0]; // transfer factor minimum: production first (pre-registered); mode and max fixed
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

/** Unit: one place-year (or California county-year) with its model draws. */
interface Unit { state: string; county: string; year: number; observed: number; value: number; absorptionP50: number; lfGrowth: number; uptake: Float64Array; rest: Float64Array }

async function main(): Promise<void> {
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
  const laus = new Map((await read<{ geoid: string; year: number; labor_force: number | null }>("laus_county_annual", ["geoid", "year", "labor_force"]))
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
    .filter((r) => [2022, 2023].includes(Number(r.year)) && sigmaCal.split.tuning_counties.includes(r.county_name)), "adu-low-tail (E-060)");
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
    units.push({ state: r.state, county: r.countyGeoid, year: r.year, observed: r.observed, value: a.median_value_usd ?? 0, absorptionP50: p50(ab), lfGrowth: growth(laus, r.countyGeoid), uptake, rest });
  }
  // California county-years, hide-one-county.
  for (const g of [...new Set(caRows.map((x) => x.k.geoid))]) {
    const t = cls(g), lv = levelDraws(t, g), ab = absOf(g);
    for (const [i, x] of caRows.entries()) {
      if (x.k.geoid !== g) continue;
      const uptake = Float64Array.from({ length: D }, (_, d) => lv[d]! * vf(d, x.a.median_value_usd, caTypeRef(t)));
      const rest = Float64Array.from({ length: D }, (_, d) => caDen[i]![d]! / vf(d, x.a.median_value_usd, caTypeRef(t)) * ab[d]!); // pencil × homes × absorption
      units.push({ state: "CA", county: g, year: Number(x.r.year), observed: num(x.r.adu_permits), value: x.a.median_value_usd ?? 0, absorptionP50: p50(ab), lfGrowth: growth(laus, g), uptake, rest });
    }
  }

  // Low value: bottom tercile of county median home value among each state's units (cut from the units, unit-weighted).
  const tercileCut = (vals: number[]) => quantile(Float64Array.from(vals).sort(), 1 / 3);
  const stateCut = new Map([...new Set(units.map((u) => u.state))].map((s) => [s, tercileCut(units.filter((u) => u.state === s).map((u) => u.value))]));
  const pooledCut = tercileCut(units.map((u) => u.value));
  const weak = (u: Unit) => u.absorptionP50 < 0.9 || u.lfGrowth < 0;

  const evaluate = (transfer: Float64Array) => {
    const rowsOut = units.map((u) => {
      const xs = Float64Array.from(u.rest, (x, d) => Math.min(1, u.uptake[d]! * (u.state === "CA" ? 1 : transfer[d]!)) * x);
      xs.sort();
      const lo = quantile(xs, 0.1), mid = quantile(xs, 0.5), hi = quantile(xs, 0.9);
      const y = Math.log(u.observed + 1), l = Math.log(lo + 1), h = Math.log(hi + 1);
      const score = (h - l) + (2 / 0.2) * Math.max(0, l - y) + (2 / 0.2) * Math.max(0, y - h);
      return { u, lo, mid, hi, below: u.observed < lo, above: u.observed > hi, score };
    });
    return rowsOut;
  };
  type R = ReturnType<typeof evaluate>[number];
  const stats = (rs: R[]) => ({
    units: rs.length,
    counties: new Set(rs.map((r) => r.u.county)).size,
    share_zero: rs.length ? Number((rs.filter((r) => r.u.observed === 0).length / rs.length).toFixed(3)) : null,
    share_at_most_one: rs.length ? Number((rs.filter((r) => r.u.observed <= 1).length / rs.length).toFixed(3)) : null,
    share_below_p10: rs.length ? Number((rs.filter((r) => r.below).length / rs.length).toFixed(3)) : null,
    share_above_p90: rs.length ? Number((rs.filter((r) => r.above).length / rs.length).toFixed(3)) : null,
    median_model_p10: rs.length ? Number(quantile(Float64Array.from(rs.map((r) => r.lo)).sort(), 0.5).toFixed(2)) : null,
    median_model_p50: rs.length ? Number(quantile(Float64Array.from(rs.map((r) => r.mid)).sort(), 0.5).toFixed(2)) : null,
    median_observed: rs.length ? quantile(Float64Array.from(rs.map((r) => r.u.observed)).sort(), 0.5) : null,
  });
  const lowWeak = (r: R) => r.u.value <= stateCut.get(r.u.state)! && weak(r.u);
  const lowWeakPooled = (r: R) => r.u.value <= pooledCut && weak(r.u);
  const by = (rs: R[], f: (r: R) => boolean) => {
    const sel = rs.filter(f);
    return { pooled: stats(sel), ...Object.fromEntries([...new Set(units.map((u) => u.state))].sort().map((s) => [s, stats(sel.filter((r) => r.u.state === s))])) };
  };
  // Paired interval-score difference (candidate − production) over OR and NH units, county-clustered SE.
  const paired = (a: R[], b: R[]) => {
    const idx = a.map((_, i) => i).filter((i) => a[i]!.u.state === "OR" || a[i]!.u.state === "NH");
    const byC = new Map<string, { s: number; n: number }>();
    for (const i of idx) { const c = byC.get(a[i]!.u.county) ?? { s: 0, n: 0 }; c.s += b[i]!.score - a[i]!.score; c.n++; byC.set(a[i]!.u.county, c); }
    const n = idx.length, mean = [...byC.values()].reduce((s, c) => s + c.s, 0) / n, g = byC.size;
    const v = [...byC.values()].reduce((s, c) => s + (c.s - mean * c.n) ** 2, 0) / n ** 2 * g / Math.max(1, g - 1);
    return { mean_change_in_interval_score: Number(mean.toFixed(4)), se_county_clustered: Number(Math.sqrt(v).toFixed(4)), units: n, clusters: g };
  };
  const prod = evaluate(transferFor(0.25));
  const candidates = Object.fromEntries(CANDIDATE_MINS.map((m) => {
    const rs = m === 0.25 ? prod : evaluate(transferFor(m));
    return [String(m), { low_value_weak_demand: by(rs, lowWeak), mean_interval_score_or_nh: Number((rs.filter((r) => r.u.state === "OR" || r.u.state === "NH").reduce((s, r) => s + r.score, 0) / rs.filter((r) => r.u.state === "OR" || r.u.state === "NH").length).toFixed(4)),
      ...(m === 0.25 ? {} : { vs_production: paired(prod, rs) }) }];
  }));
  const result = {
    experiment: "E-060",
    method: "Model ADU permits per unit from parameter draws (production assumption files and seed): California all-type uptake level for the unit's type (draw by draw; held-out county excluded in California) × P_pencil × single-family detached homes × home-value factor (β draw, same-type reference in the unit's own state) × transfer factor (outside California) × county demand absorption (model formula, 2019–2024 inputs). No ramp and no count noise, as in the published ranges. Units: Oregon city-years 2021–2023, New Hampshire town-years 2020–2022, Washington place-years, California tuning county-years 2022–2023. Low value = bottom tercile of county median home value among each state's units; weak demand = absorption P50 < 0.9 or labour force fell 2019–2024.",
    draws: D, seed,
    tercile_cut_usd_by_state: Object.fromEntries([...stateCut].map(([s, c]) => [s, Math.round(c)])), tercile_cut_usd_pooled: Math.round(pooledCut),
    all_units: by(prod, () => true),
    low_value_weak_demand: by(prod, lowWeak),
    low_value_weak_demand_pooled_tercile: by(prod, lowWeakPooled),
    low_value_any_demand: by(prod, (r) => r.u.value <= stateCut.get(r.u.state)!),
    transfer_min_candidates: candidates,
    note: "Aggregates only; place rows stay outside the repo while their terms are confirmed.",
  };
  writeFileSync(opts.out!, JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ all: result.all_units.pooled, low_weak: result.low_value_weak_demand, low_weak_pooled: result.low_value_weak_demand_pooled_tercile.pooled }, null, 1));
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
