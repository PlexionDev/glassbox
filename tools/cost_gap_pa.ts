/**
 * Cost gap of new 2-4 unit buildings by Pennsylvania county (D-314). DISCLOSED ANALYSIS, NOT A VALIDATED FORECAST;
 * ILLUSTRATIVE. Reads the next-version builder layer (turbo/src/rebuild) as it stands after D-311, unchanged; it is not
 * freeze-3 and not a registered test. Development data only (PA, as the G0 runs; locked demand counties left out).
 *
 * Reference product: a fourplex (BPS 3-4 class) built for rent by a professional developer on a small vacant lot (the
 * product and cell where most PA counties come closest to clearing in the G0 rerun), with the duplex beside it. Per county:
 *   - cost per home: hard, soft, parking, fees and land at the central draw; total at P10, P50, P90 of 400 correlated draws;
 *   - achievable new-unit rent per home a month and condominium value per home, central and P10-P90;
 *   - the required yield (the approved T1 hurdle) at the central premium and at its range ends;
 *   - the gap: the rent multiple on the county median rent at which the developer's margin reaches 0, and the value
 *     shortfall per home (the up-front amount per home that makes the net present value at the hurdle zero);
 *   - closing the gap (illustrative): the up-front subsidy per home; the years of full property-tax abatement that close it
 *     (and the share a 10-year full abatement closes); the share a full fee waiver closes;
 *   - sensitivities only (not central): Rule 1 (no rent aging on the yield basis) and Rule 2 (owner-occupant share by
 *     buildings, with no second qualifying factor).
 * Usage:  node tools/cost_gap_pa.ts [--out validation/builder_econ/cost_gap_pa.json]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { countyFeeDraws, drawParameters, get, quantile, type FeePool } from "../model/index.ts";
import { loadT1Inputs, yamlFile } from "../turbo/src/t1-inputs.ts";
import { loanLimit, type RulesRegister } from "../turbo/src/rules.ts";
import { npv } from "../turbo/src/rebuild/basis.ts";
import { evaluate, landSurplus, type RCounty, type RDraw, type ROption } from "../turbo/src/rebuild/layer.ts";
import { loadOnFactor, marketFactor } from "../turbo/src/rebuild/market.ts";

const { values } = parseArgs({ options: { out: { type: "string" } } });
const DRAWS = 400, SEED = 20261020;
const inputs = JSON.parse(readFileSync("validation/builder_econ/r2_inputs.json", "utf8"));
const X = inputs.cases.pa_2025;
const register = JSON.parse(readFileSync("validation/rules_register.json", "utf8")) as RulesRegister;
const rb = yamlFile("turbo/assumptions/rebuild_r2r3.yaml"), t1 = yamlFile("turbo/assumptions/t1_judgment.yaml");
const rbv = (id: string) => rb.parameters.find((p) => p.id === id)!.value;
const lockedDemand = new Set((JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> }).locked.demand ?? []);
const r4 = (x: number) => Math.round(x * 10000) / 10000, r0 = (x: number) => Math.round(x);
const q = (xs: number[], p: number) => quantile([...xs].sort((a, b) => a - b), p);
const CELL = { lot: "small", existing: "vacant" } as const;
const tri = (id: string) => t1.parameters.find((p) => p.id === id)!.distribution as { min: number; mode: number; max: number };

async function main() {
  const T1 = await loadT1Inputs({ state: "42", draws: DRAWS, seed: SEED, shift: 0, dataDir: "data/processed", landFile: "data/frozen/fhfa_land/fhfa_land_county.parquet", excludeFromState: lockedDemand });
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const f = T1.fixed;
  const P = drawParameters([rb], rb.parameters.filter((p) => p.distribution.type !== "fixed").map((p) => p.id), DRAWS, SEED);
  const g = (k: string) => (P.has(k) ? get(P, k) : Float64Array.from({ length: DRAWS }, () => rbv(k)));
  const z = marketFactor(DRAWS, SEED), rho = inputs.rho.rho as Record<string, number>;
  const spread = (id: string) => { const d = tri(id); return { type: "triangular" as const, min: d.min / d.mode, mode: 1, max: d.max / d.mode }; };
  const rentD = loadOnFactor(Float64Array.from(T1.g("t1_rent_ratio_2_4"), (x) => x / tri("t1_rent_ratio_2_4").mode), spread("t1_rent_ratio_2_4"), 1, z, rho.rent!);
  const valD = loadOnFactor(Float64Array.from(T1.g("t1_new_sf_value_ratio"), (x) => x / tri("t1_new_sf_value_ratio").mode), spread("t1_new_sf_value_ratio"), 1, z, rho.value!);
  const hvP = t1.parameters.find((p) => p.id === "t1_hard_cost_vs_valuation")!;
  const hvD = loadOnFactor(Float64Array.from(T1.g("t1_hard_cost_vs_valuation")), hvP.distribution, hvP.value, z, rho.hard!);
  const mk = (i: number | null): RDraw => {
    const t = (k: string) => (i === null ? f(k) : T1.g(k)[i]!), r = (k: string) => (i === null ? rbv(k) : g(k)[i]!);
    return { treasury: T1.T0, treasury0: T1.T0, k: t("t1_passthrough_k"), softCostShare: t("soft_cost_share"), opexShare: t("opex_vacancy_share"),
      ptaxReference: t("ptax_reference_rate"), parkingPerUnit: t("parking_spaces_required_per_unit"), parkingCostPerSpace: t("parking_cost_per_space"),
      approvalMonths: t("ac_permit_months_now"), months: { sf: t("t1_months_sf"), u2_4: t("t1_months_2_4"), u5_19: t("t1_months_5_19"), sale: t("t1_months_sale") },
      premium: { sf_sale: t("t1_premium_sf_sale"), u2_4: t("t1_premium_2_4"), u5_19: t("t1_premium_5_19") },
      demolition: t("t1_demolition_per_project"), oldHomePriceRatio: t("t1_old_home_price_ratio"), smallLotSqft: t("t1_small_lot_sqft"),
      hardVsValuation: i === null ? hvP.value : hvD[i]!, ownerMortgageSpread: t("t1_owner_mortgage_spread"), ownerPaymentToIncome: t("t1_owner_payment_to_income"),
      constructionSpread: t("construction_rate_spread"), rentDraw: i === null ? 1 : rentD[i]!, valueDraw: i === null ? 1 : valD[i]!,
      sigmaL: r("rb_land_surplus_share"), sellingCost: r("rb_selling_cost"), holdYears: r("rb_hold_years"), pOwnerOccupant: r("rb_premium_owner_occupant"),
      rentalCredit: r("rb_rental_income_credit"), rentGrowth: r("rb_rent_growth"), selfPerformFactor: r("rb_self_perform_saving_factor"), pPatient: r("rb_premium_patient_2_4"),
      patientHoldYears: r("rb_patient_hold_years"), pNonprofit: r("rb_premium_nonprofit"), nonprofitDscr: r("rb_nonprofit_dscr"), lihtcPvShare: r("rb_lihtc_present_value_share"),
      creditPrice: r("rb_lihtc_credit_price"), commercialLtv: r("rb_commercial_ltv"), commercialDscr: r("rb_commercial_dscr"), ibcStep: r("rb_ibc_step_share"),
      sprinklerPerUnit: r("rb_sprinkler_13r_per_unit"), accessibility4p: r("rb_accessibility_4p_share") };
  };
  const central = mk(null), draws = Array.from({ length: DRAWS }, (_, i) => mk(i));
  const pMin = tri("t1_premium_2_4").min, pMax = tri("t1_premium_2_4").max;
  const atPremium = (d: RDraw, p: number): RDraw => ({ ...d, premium: { ...d.premium, u2_4: p } });
  // Rule 2 (sensitivity): average units per 2-4 unit building, PA, the three latest years of BPS county permits (development data)
  const rec = T1.recent as unknown as Record<string, number>[];
  const sumOf = (k: string) => rec.filter((r) => !lockedDemand.has(String(r.geoid))).reduce((s, r) => s + (Number(r[k]) || 0), 0);
  const unitsPerBldg = (sumOf("units_2") + sumOf("units_34")) / (sumOf("bldgs_2") + sumOf("bldgs_34"));

  const names = new Map((T1.permits as unknown as { geoid: string; county_name: string }[]).map((r) => [String(r.geoid), String(r.county_name).replace(/ County$/, "")]));
  const counties: any[] = [], missing: { geoid: string; why: string }[] = [], locked: { geoid: string; county: string }[] = [];
  for (const c of T1.counties) {
    if (lockedDemand.has(c.geoid)) { locked.push({ geoid: c.geoid, county: names.get(c.geoid) ?? c.geoid }); continue; }
    const xi = X.counties[c.geoid];
    if (!xi) { missing.push({ geoid: c.geoid, why: "no derived new-unit inputs (validation/builder_econ/r2_inputs.json)" }); continue; }
    const fee0 = countyFeeDraws(pool, c.geoid, "42", c.cls, Float64Array.of(0))[0]!;
    let limits: RCounty["loanLimit"] = null;
    try { limits = { u2: loanLimit(register, { program: "fha", year: 2025, geoid: c.geoid, units: 2 }), u3: loanLimit(register, { program: "fha", year: 2025, geoid: c.geoid, units: 3 }), u4: loanLimit(register, { program: "fha", year: 2025, geoid: c.geoid, units: 4 }) }; } catch { limits = null; }
    const rc = (fee: number, rentMult = 1, aging = true): RCounty => ({ geoid: c.geoid, state: "42", dollarYear: X.acs_dollar_year, medianValue: c.base.medianValue,
      medianRent: c.base.medianRent * rentMult, ptaxRate: c.base.ptaxRate, hardPerUnit: c.base.hardPerUnit, landPerSqft: c.base.landPerSqft, roomLotSqft: c.base.roomLotSqft,
      feePerUnit: fee, incomeMedian: c.base.incomeMedian, incomeP80: c.base.incomeP80,
      rentPremium: { u2: xi.rent_premium_u2, u34: xi.rent_premium_u34, u5p: xi.rent_premium_5p }, valuePremium: { sf: xi.value_premium_sf, attached: xi.value_premium_attached },
      loanLimit: limits, fhaDownShare: 0.035, ageGradient: aging ? X.rent_age_gradient : 0, rentFloor: X.rent_floor, gcShare: X.gc.share, buildingCodeFrom: 3 });
    const ev = (o: ROption, cty: RCounty, d: RDraw) => evaluate(o, CELL, "professional_developer", cty, d, { surplus: landSurplus(CELL, cty, d) });
    const shortfall = (o: ROption, cty: RCounty, d: RDraw) => { const r = ev(o, cty, d); return Math.max(0, -npv(r.flows, r.H) / r.units); };
    const rentMultiple = (o: ROption, d: RDraw, aging = true) => {
      let lo = 0.2, hi = 6;
      const ok = (k: number) => (ev(o, rc(fee0, k, aging), d).m ?? -1) > 0;
      if (!ok(hi)) return null;
      if (ok(lo)) return lo;
      for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; if (ok(mid)) hi = mid; else lo = mid; }
      return hi;
    };
    const cc = rc(fee0);
    const per = (o: ROption) => {
      const r = ev(o, cc, central), u = r.units, L = r.lines;
      const tot = draws.map((d, i) => ev(o, rc(c.fee[i]!), d).lines.total_capital! / u);
      const rent = draws.map((d) => L.rent_per_unit_month! * d.rentDraw);
      const sale = ev(o === "fourplex_rent" ? "fourplex_sale" : "duplex_sale", cc, central);
      const saleVal = draws.map((d) => (sale.lines.revenue_sale! / u) * d.valueDraw);
      const gap = shortfall(o, cc, central);
      // property-tax abatement: the county's effective tax rate on the capital, as a yearly saving from completion
      const yearTax = c.base.ptaxRate * L.total_capital!;
      const start = Math.round(central.approvalMonths) + Math.round(central.months.u2_4);
      const pvAbate = (years: number) => npv([...Array(start).fill(0), ...Array(Math.round(years * 12)).fill(yearTax / 12)], r.H) / u;
      let years: number | null = null;
      for (let y = 1; y <= 30; y++) if (pvAbate(y) >= gap) { years = y; break; }
      const feeWaiverCloses = gap > 0 ? (gap - shortfall(o, rc(0), central)) / gap : null;
      return {
        units: u,
        cost_per_home_central: { hard: r0(L.hard_cost! / u), soft: r0(L.soft_cost! / u), parking: r0(L.parking! / u), fees: r0(L.fees! / u), land: r0(L.land_purchase! / u), total: r0(L.total_capital! / u) },
        cost_per_home_range: { p10: r0(q(tot, 0.1)), p50: r0(q(tot, 0.5)), p90: r0(q(tot, 0.9)) },
        rent_per_home_month: { central: r0(L.rent_per_unit_month!), p10: r0(q(rent, 0.1)), p90: r0(q(rent, 0.9)), median_gross_rent_all_stock: c.base.medianRent },
        condo_value_per_home: { central: r0(sale.lines.revenue_sale! / u), p10: r0(q(saleVal, 0.1)), p90: r0(q(saleVal, 0.9)), condo_margin_central: sale.m === null ? null : r4(sale.m) },
        required_yield: { central: r4(r.H), low: r4(T1.T0 + pMin), high: r4(T1.T0 + pMax) },
        noi_yield_on_cost: r4(L.noi_year! / L.total_capital!),
        margin_central: r.m === null ? null : r4(r.m),
        gap_rent_multiple: { central: nn(rentMultiple(o, central)), at_low_yield: nn(rentMultiple(o, atPremium(central, pMin))), at_high_yield: nn(rentMultiple(o, atPremium(central, pMax))) },
        gap_value_shortfall_per_home: { central: r0(gap), at_low_yield: r0(shortfall(o, cc, atPremium(central, pMin))), at_high_yield: r0(shortfall(o, cc, atPremium(central, pMax))) },
        closing_illustrative: { subsidy_per_home: r0(gap), property_tax_rate: r4(c.base.ptaxRate), full_abatement_years_to_close: years, share_closed_by_10_year_full_abatement: gap > 0 ? r4(Math.min(1, pvAbate(10) / gap)) : null,
          share_closed_by_30_year_full_abatement: gap > 0 ? r4(Math.min(1, pvAbate(30) / gap)) : null,
          fees_per_home: r0(L.fees! / u), share_closed_by_full_fee_waiver: feeWaiverCloses === null ? null : r4(feeWaiverCloses) },
        sensitivity_rule1_no_aging: { gap_rent_multiple: nn(rentMultiple(o, central, false)), gap_value_shortfall_per_home: r0(shortfall(o, rc(fee0, 1, false), central)) },
      };
    };
    const oo = xi.owner_occupied_2_4_new_share;
    const room = { lot: "room", existing: "vacant" } as const; // the cell the G0 tool takes the qualifying share from
    const qualifying = evaluate("duplex_rent", room, "owner_occupant", cc, central, { surplus: landSurplus(room, cc, central) }).lines.qualifying_share ?? 0;
    counties.push({ geoid: c.geoid, county: names.get(c.geoid) ?? c.geoid, density_class: c.cls, fourplex: per("fourplex_rent"), duplex: per("duplex_rent"),
      sensitivity_rule2_owner_occupant_share: { as_run_units_times_qualifying: r4(oo * qualifying), by_buildings_no_second_qualification: r4(Math.min(1, oo * unitsPerBldg)) } });
  }
  const med = (path: (x: (typeof counties)[number]) => number | null) => { const v = counties.map(path).filter((x): x is number => x !== null && Number.isFinite(x)); return v.length ? r4(q(v, 0.5)) : null; };
  const g0 = JSON.parse(readFileSync("validation/builder_econ/g0_after_r3_d311.json", "utf8"));
  const out = {
    label: "disclosed analysis, not a validated forecast; illustrative (D-314). Next-version builder layer after D-311, unchanged; not freeze-3; not a registered test",
    made_by: "tools/cost_gap_pa.ts", origin: T1.lastYear, dollar_year: X.acs_dollar_year, treasury_10y: r4(T1.T0), draws: DRAWS, seed: SEED,
    measure: "fourplex (and duplex) built for rent by a professional developer on a small vacant lot (under 5,000 sq ft), market land with the multi-unit surplus share",
    counties_in_state: T1.counties.length, counties_covered: counties.length, locked_demand_left_out: locked, missing_inputs: missing,
    units_per_2_4_building_pa_recent: r4(unitsPerBldg),
    terms_central: { soft_cost_share: r4(central.softCostShare), opex_vacancy_share: r4(central.opexShare), parking_spaces_per_home: r4(central.parkingPerUnit),
      parking_cost_per_space: r0(central.parkingCostPerSpace), premium_2_4: { low: r4(pMin), central: r4(central.premium.u2_4), high: r4(pMax) },
      hard_cost_vs_valuation: { low: r4(tri("t1_hard_cost_vs_valuation").min), high: r4(tri("t1_hard_cost_vs_valuation").max) },
      rent_age_gradient: r4(X.rent_age_gradient), land_surplus_share: r4(central.sigmaL) },
    builders_carrying_feasible_cases: { sales_only_counties: g0.g0.pa_built_clearing_when_one_input_moves.sales_only, rentals_only_counties: g0.g0.pa_built_clearing_when_one_input_moves.rentals_only,
      by_type: g0.g0.pa_cleared_by_type, source: "validation/builder_econ/g0_after_r3_d311.json" },
    median_county: {
      fourplex_cost_per_home: med((x) => x.fourplex.cost_per_home_central.total), fourplex_cost_p10: med((x) => x.fourplex.cost_per_home_range.p10), fourplex_cost_p90: med((x) => x.fourplex.cost_per_home_range.p90),
      hard: med((x) => x.fourplex.cost_per_home_central.hard), soft: med((x) => x.fourplex.cost_per_home_central.soft), parking: med((x) => x.fourplex.cost_per_home_central.parking),
      fees: med((x) => x.fourplex.cost_per_home_central.fees), land: med((x) => x.fourplex.cost_per_home_central.land),
      rent: med((x) => x.fourplex.rent_per_home_month.central), rent_p10: med((x) => x.fourplex.rent_per_home_month.p10), rent_p90: med((x) => x.fourplex.rent_per_home_month.p90),
      condo_value: med((x) => x.fourplex.condo_value_per_home.central), required_yield: med((x) => x.fourplex.required_yield.central),
      required_yield_low: med((x) => x.fourplex.required_yield.low), required_yield_high: med((x) => x.fourplex.required_yield.high), noi_yield_on_cost: med((x) => x.fourplex.noi_yield_on_cost),
      gap_rent_multiple: med((x) => x.fourplex.gap_rent_multiple.central), gap_rent_multiple_low_yield: med((x) => x.fourplex.gap_rent_multiple.at_low_yield), gap_rent_multiple_high_yield: med((x) => x.fourplex.gap_rent_multiple.at_high_yield),
      shortfall: med((x) => x.fourplex.gap_value_shortfall_per_home.central), shortfall_low_yield: med((x) => x.fourplex.gap_value_shortfall_per_home.at_low_yield), shortfall_high_yield: med((x) => x.fourplex.gap_value_shortfall_per_home.at_high_yield),
      share_30y_abatement: med((x) => x.fourplex.closing_illustrative.share_closed_by_30_year_full_abatement), share_10y_abatement: med((x) => x.fourplex.closing_illustrative.share_closed_by_10_year_full_abatement),
      share_fee_waiver: med((x) => x.fourplex.closing_illustrative.share_closed_by_full_fee_waiver),
      rule1_gap_rent_multiple: med((x) => x.fourplex.sensitivity_rule1_no_aging.gap_rent_multiple), rule1_shortfall: med((x) => x.fourplex.sensitivity_rule1_no_aging.gap_value_shortfall_per_home),
      rule2_owner_share_as_run: med((x) => x.sensitivity_rule2_owner_occupant_share.as_run_units_times_qualifying), rule2_owner_share_by_buildings: med((x) => x.sensitivity_rule2_owner_occupant_share.by_buildings_no_second_qualification),
    },
    counties_closed_by_full_abatement_within_30_years: counties.filter((x) => x.fourplex.closing_illustrative.full_abatement_years_to_close !== null).length,
    counties_abatement_never_closes_within_30_years: counties.filter((x) => x.fourplex.closing_illustrative.full_abatement_years_to_close === null && x.fourplex.gap_value_shortfall_per_home.central > 0).length,
    counties_with_no_gap: counties.filter((x) => x.fourplex.gap_value_shortfall_per_home.central === 0).length,
    counties,
  };
  const txt = JSON.stringify(out, null, 1) + "\n";
  if (values.out) writeFileSync(values.out, txt); else process.stdout.write(txt);
  console.error(JSON.stringify(out.median_county));
}
function nn(x: number | null) { return x === null ? null : r4(x); }

main().catch((e: unknown) => { console.error(e instanceof Error ? e.stack : e); process.exit(1); });
