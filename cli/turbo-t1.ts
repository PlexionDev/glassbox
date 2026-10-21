/**
 * Turbocharger T1 runner (D-240): option economics for every option, lot cell and county of one state. Economics only:
 * nothing is adopted, nothing is read by production, goldens are untouched (docs/TURBO-T0-DESIGN.md; docs/TURBO-BUILD.md §3).
 *
 * What:   Reads the processed tables (ACS, BPS permit valuations, county land area, Treasury yields), FHFA land prices
 *         (data/frozen/fhfa_land/fhfa_land_county.parquet: version 4.0, June 2024, acquired through pipeline.run and the source
 *         guard, its SHA-256 checked against data/frozen/manifest.json before use), the pooled fee table
 *         (assumptions/fees_pooled.json) and the parameters (production assumption files for shared terms, and
 *         turbo/assumptions/t1_judgment.yaml for the labeled judgment ranges and the reviewed P2/P4 ranges). For each county, lot cell and
 *         option it evaluates turbo/src/options.ts over the draws and writes, per option, R, H and m (p10 / p50 / p90),
 *         the share of draws with a positive margin, and every component at its draw median (Show-the-math).
 * Integrity: masked states (validation/no_inspection.json) are refused before anything is read; sealed county-years
 *         are dropped from the permit table (cli/sealed.ts); the locked test set is not read.
 * Output: outputs/turbo/t1_<fips>.json (full, git-ignored) and validation/turbo/t1_slice_<fips>.json (a summary).
 * Usage:  node cli/turbo-t1.ts --state 42 [--draws 400] [--treasury-shift 0.01] [--land-file <parquet>]
 */

import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { countyFeeDraws, drawParameters, get, makeRng, quantile, sample, validateAssumptions, type AssumptionFile, type FeeClass, type FeePool } from "../model/index.ts";
import { isMasked } from "./no-inspection.ts";
import { dropSealed } from "./sealed.ts";
import { CELLS, OPTIONS, POOLS, evaluate, ownerChannelDraws, type CountyInputs, type DrawInputs, type OptionId } from "../turbo/src/options.ts";

const { values } = parseArgs({ options: { state: { type: "string" }, draws: { type: "string", default: "400" }, seed: { type: "string", default: "20261020" },
  "treasury-shift": { type: "string", default: "0" }, "land-file": { type: "string", default: "data/frozen/fhfa_land/fhfa_land_county.parquet" }, "data-dir": { type: "string", default: "data/processed" } } });
const STATE = values.state ?? "";
if (!/^\d{2}$/.test(STATE)) throw new Error("--state <2-digit FIPS>");
if (isMasked(STATE)) throw new Error(`state ${STATE} is under the no-inspection rule (D-157): T1 is not run for it`);
const DRAWS = Number(values.draws), SEED = Number(values.seed), SHIFT = Number(values["treasury-shift"]);
const DATA = values["data-dir"]!, LAND_FILE = values["land-file"]!;

const num = (x: unknown) => (x == null || x === "" ? NaN : Number(x));
async function read<T>(dir: string, table: string): Promise<T[]> {
  return (await parquetReadObjects({ file: await asyncBufferFromFile(`${dir}/${table}.parquet`) })) as unknown as T[];
}
const yamlFile = (p: string) => { const f = parseYaml(readFileSync(p, "utf8")) as AssumptionFile; const e = validateAssumptions(f, p); if (e.length) throw new Error(e.join("\n")); return f; };
const med = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? quantile(s, 0.5) : NaN; };

async function main(): Promise<void> {
  const files = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml", "turbo/assumptions/t1_judgment.yaml"].map(yamlFile);
  const ids = files.flatMap((f) => f.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id));
  const P = drawParameters(files, ids, DRAWS, SEED);
  const fixed = (id: string) => files.flatMap((f) => f.parameters).find((p) => p.id === id)!.value;
  const SHRINK_UNITS = fixed("t1_bps_shrink_units"); // turbo/assumptions/t1_judgment.yaml
  const g = (id: string) => (P.has(id) ? get(P, id) : Float64Array.from({ length: DRAWS }, () => fixed(id)));

  // --- county tables
  const acs = (await read<Record<string, unknown>>(DATA, "acs5_housing")).filter((r) => String(r.geoid).startsWith(STATE) && String(r.geoid).length === 5);
  const area = new Map((await read<{ geoid: string; land_sqmi: number }>(DATA, "county_land_area")).map((r) => [String(r.geoid), Number(r.land_sqmi)]));
  const permitsAll = (await read<Record<string, unknown>>(DATA, "permits_county_annual")).filter((r) => String(r.state_fips) === STATE)
    .map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }));
  const { rows: permits, dropped } = dropSealed(permitsAll);
  const lastYear = Math.max(...permits.map((r) => r.year));
  const recent = permits.filter((r) => r.year > lastYear - 3);
  // D-240: the dated FHFA vintage, checked against its recorded SHA-256 before use.
  const man = JSON.parse(readFileSync("data/frozen/manifest.json", "utf8")) as { files: { file: string; sha256: string }[] };
  const entry = man.files.find((f) => f.file === LAND_FILE && (f as { source_id?: string }).source_id === "fhfa_land_county");
  if (!entry || createHash("sha256").update(readFileSync(LAND_FILE)).digest("hex") !== entry.sha256)
    throw new Error(`${LAND_FILE}: not the fhfa_land_county vintage listed in data/frozen/manifest.json, or its SHA-256 does not match (D-240)`);
  const land = new Map(((await parquetReadObjects({ file: await asyncBufferFromFile(LAND_FILE) })) as Record<string, unknown>[]).map((r) => [String(r.geoid), r]));
  const rates = (await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>(DATA, "treasury_yields_annual"))
    .filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((a, b) => Number(a.year) - Number(b.year));
  const T0 = Number(rates.at(-1)!.ust_10y_pct) / 100;
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const perUnit = (rows: Record<string, unknown>[], t: string) => {
    const v = rows.reduce((a, r) => a + (num(r[`value_${t}`]) || 0), 0), u = rows.reduce((a, r) => a + (num(r[`units_${t}`]) || 0), 0);
    return { perUnit: u > 0 ? v / u : NaN, units: u };
  };
  const stateHard = Object.fromEntries(["1", "2", "34", "5p"].map((t) => [t, perUnit(recent, t).perUnit]));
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
      landPerSqft: L && Number.isFinite(num(L.land_value_per_acre)) ? num(L.land_value_per_acre) / 43560 : stateLandSqft,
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

  const q = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b);
    return s.length ? { p10: +quantile(s, 0.1).toPrecision(4), p50: +quantile(s, 0.5).toPrecision(4), p90: +quantile(s, 0.9).toPrecision(4) } : null; };
  const out = counties.map((c) => ({ geoid: c.geoid, density_class: c.cls, inputs: c.base, cells: CELLS.map((cell) => ({ ...cell,
    options: OPTIONS.map((o) => {
      const rs = draws.map((d, i) => evaluate(o, cell, { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, d));
      const first = rs[0]!;
      if (!first.feasible) return { option: o, feasible: false, why: first.why };
      const keys = Object.keys(first.components);
      // A draw with no margin (R ≤ 0) is the lowest margin, not a missing value (memo §0).
      const ms = rs.map((r) => (r.m === null ? -Infinity : r.m)).sort((a, b) => a - b);
      const mq = (p: number) => { const v = ms[Math.min(ms.length - 1, Math.floor(p * ms.length))]!; return v === -Infinity ? "no margin" : +v.toPrecision(4); };
      const byR = rs.map((r, i) => [r.R ?? -Infinity, i] as const).sort((a, b) => a[0] - b[0]);
      const atMedian = rs[byR[Math.floor(byR.length / 2)]![1]]!;
      return { option: o, feasible: true, units: first.units, R: q(rs.map((r) => r.R ?? NaN)), H: q(rs.map((r) => r.H)), m: { p10: mq(0.1), p50: mq(0.5), p90: mq(0.9) },
        share_m_positive: +(rs.filter((r) => (r.m ?? -1) > 0).length / rs.length).toFixed(3),
        share_no_margin: +(rs.filter((r) => r.m === null).length / rs.length).toFixed(3),
        components_of_the_median_R_draw: Object.fromEntries(keys.map((k) => { const v = atMedian.components[k] ?? NaN; return [k, Math.abs(v) < 100 ? +v.toFixed(2) : Math.round(v)]; })) };
    }) })) }));

  // --- state summary: per option, over county-cells
  type Row = { m: { p50: number | string }; share_m_positive: number; share_no_margin: number };
  const p50num = (r: Row) => (typeof r.m.p50 === "number" ? r.m.p50 : -Infinity);
  const summary = Object.fromEntries(OPTIONS.map((o) => {
    const rows = out.flatMap((c) => c.cells.map((cell) => cell.options.find((x) => x.option === o)!)).filter((x) => x.feasible) as unknown as Row[];
    const ms = rows.map(p50num).sort((a, b) => a - b);
    const mid = ms.length ? ms[Math.floor(ms.length / 2)]! : NaN; // by rank: no interpolation across "no margin"
    return [o, { county_cells: rows.length, median_of_cell_median_margin: mid === -Infinity ? "no margin (R ≤ 0)" : Number.isFinite(mid) ? +mid.toFixed(3) : null,
      share_of_cells_with_no_margin_at_the_median: +(ms.filter((x) => x === -Infinity).length / Math.max(1, rows.length)).toFixed(3),
      share_of_cells_with_median_margin_above_0: +(ms.filter((x) => x > 0).length / Math.max(1, rows.length)).toFixed(3),
      median_share_of_draws_with_positive_margin: +med(rows.map((r) => r.share_m_positive)).toFixed(3) }];
  }));
  // Best option by cell, per builder type (margins are comparable only within a type: owner-commissioned homes have no
  // investor hurdle). "investor hurdle on all single-family" is the first slice's view, kept for comparison.
  const tally = (pool: readonly OptionId[]) => {
    const w: Record<string, number> = {};
    for (const c of out) for (const cell of c.cells) {
      const best = cell.options.filter((x) => x.feasible && pool.includes(x.option)).map((x) => ({ o: x.option, m: p50num(x as unknown as Row) })).sort((a, b) => b.m - a.m)[0]!;
      w[best.o] = (w[best.o] ?? 0) + 1;
    }
    return w;
  };
  const FOR_SALE = POOLS.for_sale_builder, RENTAL = POOLS.rental_investor;
  const INVESTOR_ALL: OptionId[] = ["do_nothing", "rehab", "new_sf", "lot_split", "adu", "duplex", "fourplex", "units_5_19", "units_20p"]; // the first slice's options
  const ownerCells = out.flatMap((c) => c.cells.map((cell) => cell.options.find((x) => x.option === "new_sf_owner")!)) as unknown as (Row & { components_of_the_median_R_draw: Record<string, number> })[];
  // Paul (2026-10-20): the owner channel is capped by households able to pay and plausibly wanting to build, per draw
  // (turbo/src/options.ts ownerChannelDraws): homes a year = households × share able to pay for the new home × wanting rate,
  // in draws where the owner's value beats cost on some vacant lot. It is a quantity, not a cell count.
  // The wanting rate's range is set around the Northeast centre (t1_owner_want_rate); each region's derived rate scales it
  // (validation/turbo/owner_rate.json, tools/turbo_owner_rate.py). Needs the state's region, set below.
  const ownerRates = (JSON.parse(readFileSync("validation/turbo/owner_rate.json", "utf8")) as { regions: Record<string, { rate_per_qualified_household_per_year: number }> }).regions;
  const REGION_OF: Record<string, string> = Object.fromEntries([
    ...["09", "23", "25", "33", "34", "36", "42", "44", "50"].map((f) => [f, "Northeast"]),
    ...["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"].map((f) => [f, "Midwest"]),
    ...["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"].map((f) => [f, "South"]),
    ...["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"].map((f) => [f, "West"]),
  ]);
  const scale = ownerRates[REGION_OF[STATE]!]!.rate_per_qualified_household_per_year / ownerRates.Northeast!.rate_per_qualified_household_per_year;
  const want = Float64Array.from(g("t1_owner_want_rate"), (x) => x * scale);
  const vacantCells = CELLS.filter((x) => x.existing === "vacant");
  const stateDraws = new Float64Array(DRAWS);
  const ownerCounty = counties.map((c) => {
    const beats = draws.map((d, i) => vacantCells.some((cell) => (evaluate("new_sf_owner", cell, { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, d).m ?? -1) > 0));
    const value = draws.map((d) => c.base.newHomeValue ?? c.base.medianValue * d.newSfValueRatio); // per draw, as evaluate uses it
    const homes = ownerChannelDraws(c.households, beats, value, { ...c.base, feePerUnit: 0 } as CountyInputs, draws, want);
    homes.forEach((v, i) => { stateDraws[i]! += v; });
    return { geoid: c.geoid, households: c.households, share_of_draws_value_beats_cost: +(beats.filter(Boolean).length / beats.length).toFixed(3),
      owner_homes_per_year: q([...homes]) };
  });
  const ownerBuild = ownerCells.filter((r) => p50num(r) > 0).length;
  const split = (JSON.parse(readFileSync("validation/turbo/builder_split.json", "utf8")) as { regions: Record<string, Record<string, Record<string, number>>> }).regions;
  // Census regions by state FIPS (Census Bureau regions and divisions).
  const REGION: Record<string, string> = Object.fromEntries([
    ...["09", "23", "25", "33", "34", "36", "42", "44", "50"].map((f) => [f, "Northeast"]),
    ...["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"].map((f) => [f, "Midwest"]),
    ...["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"].map((f) => [f, "South"]),
    ...["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"].map((f) => [f, "West"]),
  ]);
  const region = REGION[STATE];
  if (!region) throw new Error(`state ${STATE}: no Census region`);

  const yrs = Object.keys(split[region]!).sort().slice(-3);
  const avg = (k: string) => +(yrs.reduce((a, y) => a + split[region]![y]![k]!, 0) / yrs.length).toFixed(3);
  const byBuilder = {
    census_split_of_single_family_starts: { region, years: yrs, for_sale_builder: avg("share_for_sale_builder"), owner_commissioned: avg("share_owner_commissioned"),
      rental_investor: avg("share_rental_investor"), source: "validation/turbo/builder_split.json (Census Survey of Construction, starts by intent)" },
    for_sale_builder_best_option: tally(FOR_SALE),
    rental_investor_best_option: tally(RENTAL),
    owner_commissioned: { cells: ownerCells.length, cells_where_value_exceeds_cost_at_the_median: ownerBuild,
      owner_channel_homes_per_year_statewide: q([...stateDraws]),
      counties_where_value_beats_cost_in_most_draws: ownerCounty.filter((x) => x.share_of_draws_value_beats_cost >= 0.5).length,
      cap_rule: "per draw: county households × share able to pay for the new home (on its value, as the wanting rate was calibrated) × wanting rate, in draws where an owner's value beats cost on some vacant lot; a quantity that replaces 'build wherever value beats cost' (the cell count above is value over cost only)" },
    first_slice_view_investor_hurdle_on_every_option: tally(INVESTOR_ALL),
    cells_where_some_builder_type_builds: out.flatMap((c) => c.cells).filter((cell) => cell.options.some((x) => x.feasible && x.option !== "do_nothing" && p50num(x as unknown as Row) > 0)).length,
    cells_where_some_builder_type_builds_note: "a for-sale or rental option beats doing nothing, or an owner-commissioned home's value exceeds its cost; the owner channel's size is owner_commissioned.owner_channel_homes_per_year_statewide",
    cells: out.length * CELLS.length,
  };
  const meta = { decision: "D-240", phase: "T1 option economics (not adopted, not read by production)", state_fips: STATE, draws: DRAWS, seed: SEED,
    treasury_10y_origin: T0, treasury_shift: SHIFT, permit_years: [lastYear - 2, lastYear], counties: out.length, cells_per_county: CELLS.length,
    options: OPTIONS, sources, judgment_file: "turbo/assumptions/t1_judgment.yaml (labeled judgment ranges; P2 and P4 use the cited ranges of docs/TURBO-T1-RANGES.md, approved by Paul 2026-10-20 as a reviewer's sign-off on judgment ranges, not expert confirmation)",
    not_in_t1: ["zoning categories and relief odds (T2)", "choice shares and capacity (T2)", "value bands (ACS value distribution not in the processed data)",
      "extra hazard insurance beyond the operating share", "financing terms by class (1-4 residential vs 5+ commercial): one construction spread for every product (P4)",
      "code steps other than the elevator (IBC at 3+ units, sprinklers, accessibility at 4+): assumed inside the BPS valuation per unit of the 3-4 and 5+ types, not added (P2)",
      "approval carrying cost on pre-development spending (only the land is carried; P8)", "selling and closing costs for for-sale options (P4)",
      "approval time by product (one permit time for every product; zoning approval time comes with T2's categories)",
      "dollar years differ by source (ACS 2020-2024, BPS last three years, FHFA 2024 pooled); not deflated to one year",
      "an occupied lot's price does not depend on its size band"],
    quantile_methods: "R and H: interpolated p10/p50/p90; m: the value at rank floor(p × draws), so a no-margin draw can be reported as such",
    for_sale_convention: "R = profit after every cost, construction and approval interest included, annualised from land purchase (start of approval) to sale (confirmed by Paul 2026-10-20)",
    rule: "R = rental yield on cost (model/src/proforma.ts) or for-sale return on cost per year; H = T0 + k (T − T0) + p_j; m = ln(R / H), none when R ≤ 0 (docs/TURBO-T0-DESIGN.md §0, §4)" };
  mkdirSync("outputs/turbo", { recursive: true });
  writeFileSync(`outputs/turbo/t1_${STATE}.json`, JSON.stringify({ ...meta, counties: out, owner_channel_by_county: ownerCounty }, null, 1) + "\n");
  mkdirSync("validation/turbo", { recursive: true });
  writeFileSync(`validation/turbo/t1_slice_${STATE}.json`, JSON.stringify({ ...meta, by_option: summary, by_builder_type: byBuilder }, null, 1) + "\n");
  console.log(`T1 ${STATE}: ${out.length} counties × ${CELLS.length} cells × ${OPTIONS.length} options, ${DRAWS} draws -> outputs/turbo/t1_${STATE}.json`);
  for (const o of OPTIONS) console.log(`  ${o.padEnd(11)} ${JSON.stringify(summary[o as OptionId])}`);
  console.log(`  by builder type: ${JSON.stringify(byBuilder)}`);
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
