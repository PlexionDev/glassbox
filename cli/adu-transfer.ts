/**
 * ADU uptake transfer test — do California's per-type uptake levels hold outside California? (D-051, D-057)
 *
 * What:   Fits the ADU uptake level per county type (rural / suburban / urban) on the California
 *         tuning counties exactly as the scenario does (σ from the single-level fit), then estimates
 *         ADU permits for Oregon cities (DLCD HB 4006 reports) and New Hampshire towns (town annual
 *         reports) from each place's county rent, county cost scaler and single-family stock, and
 *         compares with what was permitted.
 * Rule:   fixed before looking at results — a county type "transfers" if observed ÷ estimated lies
 *         between 0.5 and 2.0 (pooled over places and years in the comparison window).
 * Window: years 4–6 after each state's ADU law, to match California's 2022–2023 maturity
 *         (Oregon SB 1051 → 2021–2023; New Hampshire SB 146 (2017) → 2020–2022).
 * Inputs: data/processed tables (permits, ACS, land area, CA ADU), plus the place CSVs collected for
 *         this test (path in GLASSBOX_ADU_TRANSFER_DIR; terms under review, so not committed).
 * Output: validation/adu_transfer.json (aggregates by county type only), with `cells`: per state and county type the
 *         distinct places, place-years, observed and estimated permits and the window — the evidence the production
 *         run pools into each state's transfer factor (E-100, D-137; model/src/aduPool.ts). Oregon and New Hampshire
 *         cells are used; Washington (mixed measures, two places; E-065) is listed as not used. Sealed county-years
 *         (D-087) are dropped from the permit table and from the place rows before anything is computed.
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { assertAduTuningRows } from "./adu-lock.ts";
import { dropSealed, isSealed, sealedRules } from "./sealed.ts";
import { parse as parseYaml } from "yaml";
import { aduPrototype, medianHomeDensity, param, proForma, type AssumptionFile } from "../model/index.ts";

const DATA = "data/processed";
const DIR = process.env.GLASSBOX_ADU_TRANSFER_DIR ?? "";
// E-051: --beta pins the home-value elasticity; --out writes the summary elsewhere; --details writes place-year and
// California hide-one-county rows (place rows stay outside the repo while their terms are confirmed).
// E-100: --ca-year-check writes the California year-ahead check of the county shrinkage (aggregates only).
const { values: opts } = parseArgs({ options: { beta: { type: "string" }, out: { type: "string", default: "validation/adu_transfer.json" }, details: { type: "string" }, "ca-year-check": { type: "string" }, "e106-locked-test": { type: "string" } } });
const BAND: [number, number] = [0.5, 2.0];
type Cls = "urban" | "not urban"; // two uptake types (E-021)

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

async function main(): Promise<void> {
  if (!DIR) throw new Error("set GLASSBOX_ADU_TRANSFER_DIR to the folder with the Oregon and New Hampshire place CSVs");
  const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
  const bench = parseYaml(readFileSync("assumptions/benchmarks.yaml", "utf8")) as AssumptionFile;
  const c = (id: string) => param(scen, id).value;
  const sigmaCal = JSON.parse(readFileSync("validation/sigma_calibration.json", "utf8")) as { sigma: number; split: { tuning_counties: string[] } };
  const sigma = sigmaCal.sigma;

  const SEALED = sealedRules();
  const permits = dropSealed(await read<{ state_fips: string; geoid: string; county_name: string; year: number; units_1: unknown; value_1: unknown }>(
    "permits_county_annual", ["state_fips", "geoid", "county_name", "year", "units_1", "value_1"]), SEALED).rows;
  const acs = new Map((await read<{ geoid: string; units_1_detached: number | null; housing_units: number | null; median_gross_rent_usd: number | null; median_value_usd: number | null }>(
    "acs5_housing", ["geoid", "units_1_detached", "housing_units", "median_gross_rent_usd", "median_value_usd"])).map((r) => [r.geoid, r]));
  // Home-value term, as in the scenario (E-011, E-015): uptake × (value ÷ California reference)^β at β's central value.
  const beta = opts.beta !== undefined ? Number(opts.beta) : c("adu_uptake_home_value_elasticity");
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const rates = await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>("treasury_yields_annual", ["year", "ust_10y_pct", "partial_year"]);
  const treasury = (y: number) => (rates.find((r) => Number(r.year) === y && !r.partial_year)?.ust_10y_pct ?? 4) / 100;
  // Uptake type: urban / not urban by the tract holding the county's median home (E-019, E-021); county-wide density as fallback.
  const tracts = Map.groupBy((await read<{ geoid: string; land_sqmi: number; housing_units: number | null }>("tract_housing", ["geoid", "land_sqmi", "housing_units"])), (t) => t.geoid);
  const cls = (g: string): Cls => {
    const a = acs.get(g), l = land.get(g) ?? 0;
    let d = a?.housing_units && l > 0 ? a.housing_units / l : 0;
    d = medianHomeDensity((tracts.get(g) ?? []).map((t) => ({ housingUnits: t.housing_units ?? 0, landSqmi: t.land_sqmi }))) ?? d;
    return d >= 750 ? "urban" : "not urban"; // two uptake types (E-021)
  };

  // County cost scaler relative to California (recent 1-unit permit valuation per home).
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
  const pencil = (rent: number, scaler: number, y: number) => proForma(
    proto,
    { rentPerUnitMonthly: rent * c("adu_rent_to_median_ratio"), hardCostPerSqft: c("adu_all_in_cost_per_sqft_ca") * scaler, landCostPerProject: 0 },
    { softCostShare: 0, feesPerUnit: 0, costPerParkingSpace: 0, opexAndVacancyShare: c("opex_vacancy_share") },
    { treasury10y: treasury(y), riskPremium: c("risk_premium_small_builder"), constructionRate: treasury(y) + c("construction_rate_spread"), constructionMonths: c("adu_construction_months"), yieldDispersion: sigma },
  ).pPencil;

  // California per-type levels (tuning counties, 2022–2023), as in the scenario.
  const ca = assertAduTuningRows((await read<{ county_name: string; year: number; adu_permits: unknown }>("ca_adu_county_year", ["county_name", "year", "adu_permits"]))
    .filter((r) => [2022, 2023].includes(Number(r.year)) && sigmaCal.split.tuning_counties.includes(r.county_name)), "adu-transfer California levels");
  const caRows = ca.flatMap((r) => { const k = byName("06", r.county_name), a = k ? acs.get(k.geoid) : undefined; return k && a?.units_1_detached && a.median_gross_rent_usd ? [{ r, k, a }] : []; });
  // E-018: value relative to the same county type (California tuning counties for the levels; the place's own state outside).
  const wMeanLog = (xs: { w: number; v: number | null | undefined }[]) => {
    let sw = 0, s = 0;
    for (const x of xs) if (x.v && x.v > 0 && x.w > 0) { sw += x.w; s += x.w * Math.log(x.v); }
    return sw > 0 ? s / sw : undefined;
  };
  const logRef = wMeanLog(caRows.map((x) => ({ w: x.a.units_1_detached!, v: x.a.median_value_usd })))!;
  const caTypeRef = (t: Cls) => wMeanLog(caRows.filter((x) => cls(x.k.geoid) === t).map((x) => ({ w: x.a.units_1_detached!, v: x.a.median_value_usd }))) ?? logRef;
  const vf = (value: number | null | undefined, ref: number) => (value && value > 0 ? Math.exp(beta * (Math.log(value) - ref)) : 1);
  const numr: Record<string, number> = {}, den: Record<string, number> = {};
  for (const r of ca) {
    const k = byName("06", r.county_name), a = k ? acs.get(k.geoid) : undefined;
    if (!k || !a?.units_1_detached || !a.median_gross_rent_usd) continue;
    const t = cls(k.geoid);
    numr[t] = (numr[t] ?? 0) + num(r.adu_permits);
    den[t] = (den[t] ?? 0) + pencil(a.median_gross_rent_usd, k.scaler, Number(r.year)) * a.units_1_detached * vf(a.median_value_usd, caTypeRef(t));
  }
  const level = (t: Cls) => (den[t] ? numr[t]! / den[t]! : 0);

  const classes = csv(`${DIR}/density_classes_nh_ma_or_2020.csv`);
  const placeHU = new Map(classes.map((r) => [`${r.state}|${r.name}`, num(r.housing_units_2020)]));
  type Row = { state: string; place: string; countyGeoid: string; year: number; observed: number };
  const rows: Row[] = [];
  const waHU = new Map<string, number>();
  const orLookup = new Map(csv(`${DIR}/oregon_city_class_lookup.csv`).map((r) => [r.city, r]));
  for (const r of csv(`${DIR}/oregon_hb4006_adu_by_city_2018_2023.csv`)) {
    const y = Number(r.year), lk = orLookup.get(r.city!);
    if (r.reported !== "yes" || y < 2021 || y > 2023 || !lk) continue;
    const k = byName("41", lk.county!);
    if (k) rows.push({ state: "OR", place: r.city!, countyGeoid: k.geoid, year: y, observed: num(r.adu_permitted) });
  }
  const orHU = new Map(csv(`${DIR}/oregon_city_class_lookup.csv`).map((r) => [r.city, num(r.hu2020)]));
  for (const f of ["nh_towns_se.csv", "nh_towns_nw.csv"]) {
    for (const r of csv(`${DIR}/${f}`)) {
      const y = Number(r.year);
      if (r.measure !== "permits_issued" || y < 2020 || y > 2022) continue;
      const k = byName("33", r.county!);
      if (k) rows.push({ state: "NH", place: r.town!, countyGeoid: k.geoid, year: y, observed: num(r.adu_count) });
    }
  }

  // Washington (E-051): optional place file wa_adu_by_place.csv (state,place,county,year,adu_permits,measure,hu).
  try {
    for (const r of csv(`${DIR}/wa_adu_by_place.csv`)) {
      const k = byName("53", r.county!);
      if (k && num(r.hu) > 0) { rows.push({ state: "WA", place: r.place!, countyGeoid: k.geoid, year: Number(r.year), observed: num(r.adu_permits) }); waHU.set(r.place!, num(r.hu)); }
    }
  } catch { /* no Washington file */ }
  const stateLogRef = (st: string, t: Cls) => {
    const rows = [...acs].filter(([g]) => g.startsWith(st)).map(([g, a]) => ({ g, w: a.units_1_detached ?? 0, v: a.median_value_usd }));
    return wMeanLog(rows.filter((r) => cls(r.g) === t)) ?? wMeanLog(rows) ?? logRef;
  };
  const sealedPlaceRows = rows.filter((r) => isSealed(r.countyGeoid, r.year, SEALED)).length; // a count only (D-087)
  const est = rows.filter((r) => !isSealed(r.countyGeoid, r.year, SEALED)).map((r) => {
    const a = acs.get(r.countyGeoid)!, k = county.get(r.countyGeoid)!;
    const hu = r.state === "OR" ? orHU.get(r.place) ?? 0 : r.state === "WA" ? waHU.get(r.place) ?? 0 : placeHU.get(`NH|${r.place} town`) ?? placeHU.get(`NH|${r.place}`) ?? 0;
    const sfd = hu * (a.units_1_detached ?? 0) / Math.max(1, a.housing_units ?? 1);
    const t = cls(r.countyGeoid);
    // E-017: outside California the value term compares the county with its own state.
    const stateRef = stateLogRef(k.state, t);
    const within = a.median_value_usd && a.median_value_usd > 0 ? Math.exp(beta * (Math.log(a.median_value_usd) - stateRef)) : 1;
    return { ...r, type: t, estimated: level(t) * pencil(a.median_gross_rent_usd ?? 0, k.scaler, r.year) * sfd * within, hu };
  }).filter((r) => r.hu > 0);

  const summarize = (xs: typeof est) => {
    const o = xs.reduce((s, r) => s + r.observed, 0), e = xs.reduce((s, r) => s + r.estimated, 0);
    const ratio = e > 0 ? o / e : NaN;
    // Poisson 90% interval on the observed total (normal approximation with a floor).
    const lo = Math.max(0, o - 1.645 * Math.sqrt(Math.max(o, 1))) / e, hi = (o + 1.645 * Math.sqrt(Math.max(o, 1))) / e;
    return { place_years: xs.length, observed: o, estimated: Math.round(e), ratio_observed_over_estimated: Number(ratio.toFixed(2)), ratio_90pct: [Number(lo.toFixed(2)), Number(hi.toFixed(2))], transfers: ratio >= BAND[0] && ratio <= BAND[1] };
  };
  const result = {
    method: "California per-type ADU uptake levels (tuning counties 2022–2023, σ from the single-level fit, home-value term at its central β relative to the same county type in each state, E-015/E-017/E-018) applied to places outside California with their county's rent, cost scaler, home value and single-family share; county type of the place's county (D-057)",
    band_fixed_in_advance: BAND,
    levels_per_1000_penciling_lots: Object.fromEntries((["not urban", "urban"] as Cls[]).map((t) => [t, Number((1000 * level(t)).toFixed(2))])),
    oregon_2021_2023: Object.fromEntries((["not urban", "urban"] as Cls[]).map((t) => [t, summarize(est.filter((r) => r.state === "OR" && r.type === t))])),
    new_hampshire_2020_2022: Object.fromEntries((["not urban", "urban"] as Cls[]).map((t) => [t, summarize(est.filter((r) => r.state === "NH" && r.type === t))])),
    // E-100 (D-137): evidence cells for the pooled transfer factor (aggregates; place rows stay outside the repo).
    cells: (["OR", "NH", "WA"] as const).flatMap((st) => (["not urban", "urban"] as Cls[]).flatMap((t) => {
      const xs = est.filter((r) => r.state === st && r.type === t);
      if (!xs.length) return [];
      const ys = xs.map((r) => r.year);
      return [{ state: st, state_fips: { OR: "41", NH: "33", WA: "53" }[st], type: t, places: new Set(xs.map((r) => r.place)).size, counties: new Set(xs.map((r) => r.countyGeoid)).size,
        place_years: xs.length, observed: xs.reduce((s, r) => s + r.observed, 0), estimated: Number(xs.reduce((s, r) => s + r.estimated, 0).toFixed(2)),
        first_year: Math.min(...ys), last_year: Math.max(...ys), used: st !== "WA",
        ...(st === "WA" ? { why_not_used: "mixed measures (new attached and detached units), two places in one county; outside the E-065 primary set too" } : {}) }];
    })),
    sealed_place_rows_dropped: sealedPlaceRows,
    sources: "Oregon DLCD HB 4006 permitted-and-produced reports (cities of 10,000+); New Hampshire town annual reports (permits issued). Place-level rows are not committed: Oregon's terms did not clear and New Hampshire's town sources were not recorded (D-283).",
  };
  writeFileSync(opts.out!, JSON.stringify({ ...result, beta }, null, 1) + "\n");
  if (opts.details) {
    // California hide-one-county (2022–2023 tuning counties): each county's permits from the other counties' levels.
    const caCounties = [...new Set(caRows.map((x) => x.k.geoid))];
    const caHide = caCounties.map((g) => {
      const n: Record<string, number> = {}, d: Record<string, number> = {};
      for (const x of caRows) {
        if (x.k.geoid === g) continue;
        const t = cls(x.k.geoid);
        n[t] = (n[t] ?? 0) + num(x.r.adu_permits);
        d[t] = (d[t] ?? 0) + pencil(x.a.median_gross_rent_usd!, x.k.scaler, Number(x.r.year)) * x.a.units_1_detached! * vf(x.a.median_value_usd, caTypeRef(t));
      }
      const mine = caRows.filter((x) => x.k.geoid === g), t = cls(g);
      const obs = mine.reduce((s, x) => s + num(x.r.adu_permits), 0);
      const estd = mine.reduce((s, x) => s + (d[t] ? n[t]! / d[t]! : 0) * pencil(x.a.median_gross_rent_usd!, x.k.scaler, Number(x.r.year)) * x.a.units_1_detached! * vf(x.a.median_value_usd, caTypeRef(t)), 0);
      return { geoid: g, type: t, value: mine[0]!.a.median_value_usd, observed: obs, estimated: estd };
    });
    writeFileSync(opts.details, JSON.stringify({ beta, places: est.map((r) => ({ state: r.state, place: r.place, county: r.countyGeoid, year: r.year, type: r.type, observed: r.observed, estimated: r.estimated, value: acs.get(r.countyGeoid)?.median_value_usd })), california_hide_one_county: caHide }) + "\n");
  }
  if (opts["ca-year-check"]) {
    // E-100 California year-ahead check (pre-registered): levels and each tuning county's shrinkage from its 2022 row
    // only, w = (P + 0.5) ÷ (P + 0.5 + 1/s²); 2023 estimated at the county's 2023 conditions, pooled vs shrunk. Both
    // years are tuning years (D-082: the final test is 2024–2025 and the hold-out counties, never read here).
    const s = c("adu_place_noise_sd");
    const denOf = (x: (typeof caRows)[number]) => pencil(x.a.median_gross_rent_usd!, x.k.scaler, Number(x.r.year)) * x.a.units_1_detached! * vf(x.a.median_value_usd, caTypeRef(cls(x.k.geoid)));
    const y0 = caRows.filter((x) => Number(x.r.year) === 2022), y1 = caRows.filter((x) => Number(x.r.year) === 2023);
    const lv: Record<string, { n: number; d: number }> = {};
    for (const x of y0) { const t = cls(x.k.geoid); lv[t] ??= { n: 0, d: 0 }; lv[t]!.n += num(x.r.adu_permits); lv[t]!.d += denOf(x); }
    const rowsCmp = y1.flatMap((x) => {
      const t = cls(x.k.geoid), prev = y0.find((z) => z.k.geoid === x.k.geoid), L = lv[t] && lv[t]!.d > 0 ? lv[t]!.n / lv[t]!.d : 0;
      if (!prev) return []; // a county without a 2022 row (or its ACS inputs) is not scored
      const P = num(prev.r.adu_permits), r = Math.log((P + 0.5) / (L * denOf(prev) + 0.5));
      return [{ type: t, P, r, pooledEst: L * denOf(x), obs: num(x.r.adu_permits) }];
    });
    const err = (o: number, e: number) => Math.abs(Math.log((o + 0.5) / (e + 0.5)));
    const score = (tau2: number) => rowsCmp.map((x) => {
      // Registered form (tau2 = 0, the model): w = s² ÷ (s² + 1/(P + 0.5)); diagnostic (withdrawn): one year's rows also carry year-to-year
      // variance tau2, so w = s² ÷ (s² + 1/(P + 0.5) + tau2) and the remaining spread is s²(1 − w) + tau2.
      const w = s ** 2 / (s ** 2 + 1 / (x.P + 0.5) + tau2), shrunk = x.pooledEst * Math.exp(w * x.r);
      const sd = Math.sqrt(s ** 2 * (1 - w) + tau2 + 1 / (shrunk + 0.5)), z = Math.log((x.obs + 0.5) / (shrunk + 0.5)) / sd;
      return { type: x.type, w, pooled: err(x.obs, x.pooledEst), shrunk: err(x.obs, shrunk), resid: Math.log((x.obs + 0.5) / (shrunk + 0.5)), inside80: Math.abs(z) <= 1.2816, P: x.P };
    });
    const reg = score(0);
    // Year-to-year variance beyond count noise, from the registered residuals (method of moments, central parameters):
    // mean residual² − mean 2023 count noise − mean propagated 2022 count noise w²/(P + 0.5).
    const tau2 = Math.max(0, reg.reduce((a, x) => a + x.resid ** 2, 0) / reg.length
      - rowsCmp.reduce((a, x) => a + 1 / (x.obs + 0.5), 0) / reg.length - reg.reduce((a, x) => a + x.w ** 2 / (x.P + 0.5), 0) / reg.length);
    const fix = score(tau2);
    const m = (k: "pooled" | "shrunk", xs: { pooled: number; shrunk: number }[]) => Number((xs.reduce((a, x) => a + x[k], 0) / Math.max(1, xs.length)).toFixed(3));
    const cov = (xs: { inside80: boolean }[]) => Number((xs.filter((x) => x.inside80).length / Math.max(1, xs.length)).toFixed(3));
    writeFileSync(opts["ca-year-check"], JSON.stringify({
      experiment: "E-100", check: "California year-ahead: 2022 rows fit, 2023 scored (tuning counties with a 2022 row and ACS inputs, central parameters)",
      rule: "PASS if the mean absolute log error ln((observed + 0.5) ÷ (estimate + 0.5)) over the tuning counties is lower shrunk than pooled",
      counties: reg.length, weight_range: [Number(Math.min(...reg.map((x) => x.w)).toFixed(3)), Number(Math.max(...reg.map((x) => x.w)).toFixed(3))],
      mean_abs_log_error: { pooled: m("pooled", reg), shrunk: m("shrunk", reg) },
      by_type: Object.fromEntries((["not urban", "urban"] as Cls[]).map((t) => [t, { counties: reg.filter((x) => x.type === t).length, pooled: m("pooled", reg.filter((x) => x.type === t)), shrunk: m("shrunk", reg.filter((x) => x.type === t)) }])),
      pass: m("shrunk", reg) < m("pooled", reg),
      year_noise_diagnostic: {
        note: "Diagnostic only, NOT in the model: a review-stage year-to-year term tau was withdrawn (Paul, 2026-10-17; to be tested separately, E-106). tau is fitted here from the registered residuals and is IN SAMPLE for the coverage below; coverage_80_registered_form is the model as adopted.",
        tau: Number(Math.sqrt(tau2).toFixed(3)),
        coverage_80_registered_form: cov(reg), coverage_80_with_tau: cov(fix),
        mean_abs_log_error_with_tau: { pooled: m("pooled", fix), shrunk: m("shrunk", fix) },
        weight_range_with_tau: [Number(Math.min(...fix.map((x) => x.w)).toFixed(3)), Number(Math.max(...fix.map((x) => x.w)).toFixed(3))],
      },
    }, null, 1) + "\n");
  }
  if (opts["e106-locked-test"]) {
    // E-106 (D-144), REGISTERED; RECORDED AS NOT RUN (D-283: inputs not available under cleared terms): California year-to-year term tested on the locked 2024-2025 county-years
    // of the tuning counties. Refuses unless the locked set has been scored once with the frozen model
    // (validation/final_accuracy.json exists, D-057/D-082) and E-106 is still unscored. Fit (frozen model, tuning only):
    // type levels and each county's shrinkage from its 2022-2023 rows, w = (P + 0.5) ÷ (P + 0.5 + 1/s²) for the
    // registered form (tau 0) and w = s² ÷ (s² + 1/(P + 0.5) + tau²/Y) with tau = 0.353 (fixed in the registration).
    // Each 2024 and 2025 county-year is estimated at that year's Treasury rate and today's ACS (central parameters);
    // 80% interval = estimate × exp(±1.2816 sd), sd² = s²(1 − w) + tau² + 1 ÷ (estimate + 0.5).
    if (!existsSync("validation/final_accuracy.json")) throw new Error("E-106: the locked set has not been scored (validation/final_accuracy.json missing); this test runs only after it (D-082)");
    if (existsSync(opts["e106-locked-test"])) throw new Error(`E-106: ${opts["e106-locked-test"]} exists; the test is scored once`);
    const TAU = 0.353, s = c("adu_place_noise_sd");
    const tuning = new Set(sigmaCal.split.tuning_counties);
    const later = (await read<{ county_name: string; year: number; adu_permits: unknown }>("ca_adu_county_year", ["county_name", "year", "adu_permits"]))
      .filter((r) => [2024, 2025].includes(Number(r.year)) && tuning.has(r.county_name)); // locked rows: read only here, after scoring
    const denAt = (k: { geoid: string; scaler: number }, a: { median_gross_rent_usd: number | null; units_1_detached: number | null; median_value_usd: number | null }, y: number) =>
      pencil(a.median_gross_rent_usd!, k.scaler, y) * a.units_1_detached! * vf(a.median_value_usd, caTypeRef(cls(k.geoid)));
    const lv: Record<string, { n: number; d: number }> = {};
    for (const x of caRows) { const t = cls(x.k.geoid); lv[t] ??= { n: 0, d: 0 }; lv[t]!.n += num(x.r.adu_permits); lv[t]!.d += denAt(x.k, x.a, Number(x.r.year)); }
    const out = later.flatMap((r) => {
      const k = byName("06", r.county_name), a = k ? acs.get(k.geoid) : undefined, own = caRows.filter((x) => x.k.geoid === k?.geoid);
      if (!k || !a?.units_1_detached || !a.median_gross_rent_usd || !own.length) return [];
      const t = cls(k.geoid), L = lv[t]!.n / lv[t]!.d, P = own.reduce((q, x) => q + num(x.r.adu_permits), 0), Y = own.length;
      const E = L * own.reduce((q, x) => q + denAt(x.k, x.a, Number(x.r.year)), 0), dev = Math.log((P + 0.5) / (E + 0.5));
      const obs = num(r.adu_permits), base = L * denAt(k, a, Number(r.year));
      const form = (tau: number) => {
        const w = tau > 0 ? s ** 2 / (s ** 2 + 1 / (P + 0.5) + tau ** 2 / Y) : (P + 0.5) / (P + 0.5 + 1 / s ** 2);
        const est = base * Math.exp(w * dev), sd = Math.sqrt(s ** 2 * (1 - w) + tau ** 2 + 1 / (est + 0.5));
        return { err: Math.abs(Math.log((obs + 0.5) / (est + 0.5))), inside: Math.abs(Math.log((obs + 0.5) / (est + 0.5))) <= 1.2816 * sd };
      };
      return [{ registered: form(0), tau: form(TAU) }];
    });
    const n = out.length, cov = (k: "registered" | "tau") => out.filter((x) => x[k].inside).length / Math.max(1, n), mae = (k: "registered" | "tau") => out.reduce((q, x) => q + x[k].err, 0) / Math.max(1, n);
    const pass = n >= 40 && cov("tau") >= 0.7 && cov("tau") <= 0.9 && mae("tau") <= mae("registered") + 0.02;
    writeFileSync(opts["e106-locked-test"], JSON.stringify({ experiment: "E-106", county_years: n, tau: TAU,
      coverage_80: { registered: Number(cov("registered").toFixed(3)), with_tau: Number(cov("tau").toFixed(3)) },
      mean_abs_log_error: { registered: Number(mae("registered").toFixed(3)), with_tau: Number(mae("tau").toFixed(3)) }, pass }, null, 1) + "\n");
  }
  console.log(JSON.stringify({ levels: result.levels_per_1000_penciling_lots, oregon: result.oregon_2021_2023, nh: result.new_hampshire_2020_2022 }, null, 1));
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
