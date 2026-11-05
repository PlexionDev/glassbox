/**
 * E-184 gate G0, the P1 reality check rerun on the rebuilt builder layer (NEXT VERSION; docs/BUILDER-ECONOMICS-R1.md
 * §1 "Reality-check rerun" and §5 G0). Development data only: PA (current release, sealed county-years dropped by
 * loadT1Inputs), Minneapolis 2018 and Austin 2022 from their committed as-of folders. No BPS place row is read; county
 * 2-4 permits 2023-2025 are read only for PA, to split its counties into the 35 with 2-4 permits and the rest (the P1
 * audit's split, development data). Freeze-3 and production are not touched; the output is a validation record.
 *
 * Stage:  --stage r2: the six fixes; builder types from R2's paths: professional developer, existing landowner (fix 4)
 *                     and owner-occupant (fix 5); the mix (fix 6) gives the other three types' shares to the developer.
 *         --stage r3: all six types with their sourced parameters and shares (R3).
 * Reports, at the central draw and in 400 draws: counties where at least one realistic type (mix >= 0.05) clears on at
 *         least one lot cell, by type; the best margin per county; the rent multiple still needed; the clearing share
 *         in PA counties with no 2-4 permits; the pencil share S; the financing-line and code-line cost effects.
 * Usage:  node tools/rebuild_reality_check.ts --stage r2|r3 [--out file.json]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { countyFeeDraws, drawParameters, get, quantile, roomShareCentral, type FeePool } from "../model/index.ts";
import { CELLS, type Cell } from "../turbo/src/options.ts";
import { loadT1Inputs, num, read, yamlFile } from "../turbo/src/t1-inputs.ts";
import { loanLimit, type RulesRegister } from "../turbo/src/rules.ts";
import { BUILDER_TYPES, IS_2_4, BPS_CLASS, TYPE_OPTIONS, evaluate, landSurplus, type BuilderType, type RCounty, type RDraw, type ROption } from "../turbo/src/rebuild/layer.ts";
import { loadOnFactor, marketFactor } from "../turbo/src/rebuild/market.ts";
import { mixFor, type MixInputs, type SizeClass } from "../turbo/src/rebuild/mix.ts";

const { values } = parseArgs({ options: { stage: { type: "string" }, out: { type: "string" }, draws: { type: "string" } } });
const STAGE = values.stage === "r3" ? "r3" : values.stage === "r2" ? "r2" : (() => { throw new Error("--stage r2|r3"); })();
const DRAWS = Number(values.draws ?? 400), SEED = 20261020; // T2's draws, as the P1 trace
const LAND_FILE = "data/frozen/fhfa_land/fhfa_land_county.parquet";
const R2_TYPES: BuilderType[] = ["professional_developer", "existing_landowner", "owner_occupant"];
const r4 = (x: number) => Math.round(x * 10000) / 10000;
const inputs = JSON.parse(readFileSync("validation/builder_econ/r2_inputs.json", "utf8"));
const register = JSON.parse(readFileSync("validation/rules_register.json", "utf8")) as RulesRegister;
const rb = yamlFile("turbo/assumptions/rebuild_r2r3.yaml");
const t1 = yamlFile("turbo/assumptions/t1_judgment.yaml");
const rbv = (id: string) => rb.parameters.find((p) => p.id === id)!.value;
const lockedDemand = new Set((JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> }).locked.demand ?? []);

const CASES = {
  pa_2025: { state: "42", dataDir: "data/processed", origin: null as number | null, loan: { program: "fha" as const, year: 2025 }, focus: null as string | null },
  mpls_2018: { state: "27", dataDir: "data/asof/mpls_2040_2019", origin: 2018, loan: { program: "fhfa" as const, year: 2018 }, focus: "27053" },
  austin_2022: { state: "48", dataDir: "data/asof/austin_home_2023", origin: 2022, loan: { program: "fhfa" as const, year: 2022 }, focus: "48453" },
};

/** Approved T1 spreads re-centred at 1 (the level now comes from data): t1_rent_ratio_2_4 and t1_new_sf_value_ratio. */
const spread = (id: string) => { const p = t1.parameters.find((x) => x.id === id)!; const d = p.distribution as { min: number; mode: number; max: number };
  return { type: "triangular" as const, min: d.min / d.mode, mode: 1, max: d.max / d.mode }; };

async function runCase(id: keyof typeof CASES) {
  const C = CASES[id], X = inputs.cases[id];
  let landScale: ((g: string) => number) | undefined;
  if (C.origin) { // FHFA land carried back by HPI (origin / 2023), as T3b and the P1 trace
    const hpi = new Map<string, Map<number, number>>();
    for (const r of await read<{ geoid: string; year: number; hpi: number | null }>("data/processed", "hpi_county_annual")) {
      if (r.hpi == null) continue; const g = String(r.geoid); if (!hpi.has(g)) hpi.set(g, new Map()); hpi.get(g)!.set(Number(r.year), Number(r.hpi));
    }
    const ls = (g: string) => { const h = hpi.get(g); const a = h?.get(C.origin!), b = h?.get(2023); return a && b ? a / b : NaN; };
    const st = [...hpi.keys()].filter((g) => g.startsWith(C.state)).map(ls).filter(Number.isFinite).sort((a, b) => a - b);
    const stMed = st.length ? quantile(st, 0.5) : 1;
    landScale = (g) => { const x = ls(g); return Number.isFinite(x) ? x : stMed; };
  }
  const T1 = await loadT1Inputs({ state: C.state, draws: DRAWS, seed: SEED, shift: 0, dataDir: C.dataDir, landFile: LAND_FILE, excludeFromState: lockedDemand, landScale });
  const costYear = T1.lastYear - 1; // valuation per home averages the last three years: its middle year
  if (costYear !== X.acs_dollar_year) throw new Error(`${id}: cost dollar year ${costYear} differs from the ACS dollar year ${X.acs_dollar_year} (fix 3b)`);
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const f = T1.fixed;
  // ---- draws: T1 shared terms, rebuild terms, and the market factor (fix 2)
  const rbIds = rb.parameters.filter((p) => p.distribution.type !== "fixed").map((p) => p.id);
  const P = drawParameters([rb], rbIds, DRAWS, SEED);
  const g = (k: string) => (P.has(k) ? get(P, k) : Float64Array.from({ length: DRAWS }, () => rbv(k)));
  const z = marketFactor(DRAWS, SEED);
  const rho = inputs.rho.rho as Record<string, number>;
  const rs = spread("t1_rent_ratio_2_4"), vs = spread("t1_new_sf_value_ratio");
  const rentD = loadOnFactor(Float64Array.from(T1.g("t1_rent_ratio_2_4"), (x) => x / (t1.parameters.find((p) => p.id === "t1_rent_ratio_2_4")!.distribution as { mode: number }).mode), rs, 1, z, rho.rent!);
  const valD = loadOnFactor(Float64Array.from(T1.g("t1_new_sf_value_ratio"), (x) => x / (t1.parameters.find((p) => p.id === "t1_new_sf_value_ratio")!.distribution as { mode: number }).mode), vs, 1, z, rho.value!);
  const hvDist = t1.parameters.find((p) => p.id === "t1_hard_cost_vs_valuation")!;
  const hvD = loadOnFactor(Float64Array.from(T1.g("t1_hard_cost_vs_valuation")), hvDist.distribution, hvDist.value, z, rho.hard!);
  const mk = (i: number | null): RDraw => {
    const t = (k: string) => (i === null ? f(k) : T1.g(k)[i]!), r = (k: string) => (i === null ? rbv(k) : g(k)[i]!);
    return { treasury: T1.T0, treasury0: T1.T0, k: t("t1_passthrough_k"), softCostShare: t("soft_cost_share"), opexShare: t("opex_vacancy_share"),
      ptaxReference: t("ptax_reference_rate"), parkingPerUnit: t("parking_spaces_required_per_unit"), parkingCostPerSpace: t("parking_cost_per_space"),
      approvalMonths: t("ac_permit_months_now"), months: { sf: t("t1_months_sf"), u2_4: t("t1_months_2_4"), u5_19: t("t1_months_5_19"), sale: t("t1_months_sale") },
      premium: { sf_sale: t("t1_premium_sf_sale"), u2_4: t("t1_premium_2_4"), u5_19: t("t1_premium_5_19") },
      demolition: t("t1_demolition_per_project"), oldHomePriceRatio: t("t1_old_home_price_ratio"), smallLotSqft: t("t1_small_lot_sqft"),
      hardVsValuation: i === null ? hvDist.value : hvD[i]!, ownerMortgageSpread: t("t1_owner_mortgage_spread"), ownerPaymentToIncome: t("t1_owner_payment_to_income"),
      constructionSpread: t("construction_rate_spread"), rentDraw: i === null ? 1 : rentD[i]!, valueDraw: i === null ? 1 : valD[i]!,
      sigmaL: r("rb_land_surplus_share"), sellingCost: r("rb_selling_cost"), holdYears: r("rb_hold_years"), pOwnerOccupant: r("rb_premium_owner_occupant"),
      rentalCredit: r("rb_rental_income_credit"), rentGrowth: r("rb_rent_growth"), selfPerformFactor: r("rb_self_perform_saving_factor"), pPatient: r("rb_premium_patient_2_4"),
      patientHoldYears: r("rb_patient_hold_years"), pNonprofit: r("rb_premium_nonprofit"), nonprofitDscr: r("rb_nonprofit_dscr"), lihtcPvShare: r("rb_lihtc_present_value_share"),
      creditPrice: r("rb_lihtc_credit_price"), commercialLtv: r("rb_commercial_ltv"), commercialDscr: r("rb_commercial_dscr"), ibcStep: r("rb_ibc_step_share"),
      sprinklerPerUnit: r("rb_sprinkler_13r_per_unit"), accessibility4p: r("rb_accessibility_4p_share") };
  };
  const central = mk(null), draws = Array.from({ length: DRAWS }, (_, i) => mk(i));
  // ---- lot cells: T2's lot model at central values (as the P1 trace), as weights for the pencil share
  const t2 = yamlFile("turbo/assumptions/t2_judgment.yaml");
  const v2 = (k: string) => t2.parameters.find((p) => p.id === k)!.value;
  const lotRoom = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const recentRows = T1.recent as unknown as Record<string, unknown>[];
  const results = [];
  for (const c of T1.counties) {
    if (lockedDemand.has(c.geoid)) continue;
    if (C.focus && c.geoid !== C.focus) continue;
    const xi = X.counties[c.geoid];
    if (!xi) continue;
    const a = T1.acs.find((r) => String(r.geoid) === c.geoid)!;
    const sfLots = num(a.units_1_detached), yb = num(a.year_built_total);
    const pre1940 = num(a.built_1939_earlier) / yb, b4049 = num(a.built_1940_1949);
    const pre1950 = Number.isFinite(b4049) ? (num(a.built_1939_earlier) + b4049) / yb : pre1940;
    const room = roomShareCentral(num(a.housing_units) / (T1.area.get(c.geoid) ?? NaN), pre1940, [...lotRoom, 0, 0].slice(0, 3) as [number, number, number]);
    const w = CELLS.map((cell) => (cell.lot === "room" ? room : 1 - room) * (cell.existing === "vacant" ? sfLots * v2("t2_vacant_lots_per_sf_lot") * v2("t2_turnover_vacant")
      : sfLots * (cell.existing === "occupied_pre1950" ? pre1950 : 1 - pre1950) * v2("t2_turnover_occupied")));
    const wsum = w.reduce((s, x) => s + x, 0);
    let limits: RCounty["loanLimit"] = null;
    try { limits = { u2: loanLimit(register, { ...C.loan, geoid: c.geoid, units: 2 }), u3: loanLimit(register, { ...C.loan, geoid: c.geoid, units: 3 }), u4: loanLimit(register, { ...C.loan, geoid: c.geoid, units: 4 }) }; } catch { limits = null; }
    const fee0 = countyFeeDraws(pool, c.geoid, C.state, c.cls, Float64Array.of(0))[0]!;
    const rc = (fee: number, rentMult = 1): RCounty => ({ geoid: c.geoid, state: C.state, dollarYear: costYear, medianValue: c.base.medianValue, medianRent: c.base.medianRent * rentMult,
      ptaxRate: c.base.ptaxRate, hardPerUnit: c.base.hardPerUnit, landPerSqft: c.base.landPerSqft, roomLotSqft: c.base.roomLotSqft, feePerUnit: fee,
      incomeMedian: c.base.incomeMedian, incomeP80: c.base.incomeP80,
      rentPremium: { u2: xi.rent_premium_u2, u34: xi.rent_premium_u34, u5p: xi.rent_premium_5p },
      valuePremium: { sf: xi.value_premium_sf, attached: xi.value_premium_attached },
      loanLimit: limits, fhaDownShare: 0.035, ageGradient: X.rent_age_gradient, rentFloor: X.rent_floor, gcShare: X.gc.share, buildingCodeFrom: 3 });
    const cc = rc(fee0);
    // ---- mix (fix 6; R3 shares): qualifying share at the central duplex owner-occupant case on a room vacant lot
    const vr: Cell = { lot: "room", existing: "vacant" };
    const ooDup = evaluate("duplex_rent", vr, "owner_occupant", cc, central, { surplus: landSurplus(vr, cc, central) });
    const mi: MixInputs = { ownerOccupied2_4Share: xi.owner_occupied_2_4_new_share, qualifyingShare: ooDup.lines.qualifying_share ?? 0,
      contractorBuiltShare: X.soc.contractor_built_share, transferRatio: central.sellingCost >= 0 ? rbv("rb_landowner_transfer_ratio") : 0,
      ownerBuiltShare: STAGE === "r3" ? X.soc.owner_built_share : 0, nonemployerRatio: xi.nonemployer_ratio,
      patientShare: STAGE === "r3" ? X.rhfs.share ?? 0 : 0, lihtcShare: STAGE === "r3" ? xi.lihtc_share : 0 };
    const mix = Object.fromEntries((["2", "3-4"] as SizeClass[]).map((s) => [s, mixFor(s, mi)])) as Record<"2" | "3-4", Record<BuilderType, number>>;
    const types = STAGE === "r2" ? R2_TYPES : [...BUILDER_TYPES];
    const minShare = rbv("rb_realistic_type_share");
    const evalDraw = (cty: RCounty, d: RDraw, only?: (o: ROption) => boolean) => {
      const byCell = CELLS.map((cell) => {
        const ctx = { surplus: landSurplus(cell, cty, d) };
        const byType: Partial<Record<BuilderType, { m: number | null; option: ROption | null; size: SizeClass | null }>> = {};
        for (const t of types) {
          let best: { m: number | null; option: ROption | null; size: SizeClass | null } = { m: null, option: null, size: null };
          for (const o of TYPE_OPTIONS[t]) {
            if (!IS_2_4(o) || (only && !only(o))) continue;
            const size = BPS_CLASS[o] as "2" | "3-4";
            if (mix[size][t] < minShare) continue; // realistic types only, by the option's size class
            const r = evaluate(o, cell, t, cty, d, ctx);
            if (r.m !== null && (best.m === null || r.m > best.m)) best = { m: r.m, option: o, size };
          }
          byType[t] = best;
        }
        return byType;
      });
      const clears = byCell.some((bt) => Object.values(bt).some((x) => x && x.m !== null && x.m > 0));
      const S = byCell.reduce((s, bt, ci) => s + (w[ci]! / wsum) * types.reduce((u, t) => { const x = bt[t]; return u + (x && x.m !== null && x.m > 0 && x.size && x.size !== "5+" ? mix[x.size][t] : 0); }, 0), 0);
      let bestM: number | null = null, bestAt = "";
      byCell.forEach((bt, ci) => { for (const t of types) { const x = bt[t]; if (x && x.m !== null && (bestM === null || x.m > bestM)) { bestM = x.m; bestAt = `${t} ${x.option} ${CELLS[ci]!.lot}/${CELLS[ci]!.existing}`; } } });
      return { clears, S, bestM, bestAt, byCell };
    };
    const cen = evalDraw(cc, central);
    const perDraw = draws.map((d, i) => evalDraw(rc(c.fee[i]!), d));
    const typesClearing = types.filter((t) => cen.byCell.some((bt) => (bt[t]?.m ?? -1) > 0));
    // rent multiple still needed (below 1: headroom) on the 2-4 RENTAL options: the smallest k on the county's median
    // rent at which some realistic type's rental clears on some cell (sales are left out: they earn no rent)
    const rental = (o: ROption) => o.endsWith("_rent");
    let lo = 0.2, hi = 5;
    if (!evalDraw(rc(fee0, hi), central, rental).clears) lo = hi = NaN;
    else if (evalDraw(rc(fee0, lo), central, rental).clears) hi = lo;
    else for (let k = 0; k < 30; k++) { const mid = (lo + hi) / 2; if (evalDraw(rc(fee0, mid), central, rental).clears) hi = mid; else lo = mid; }
    // one input moved at a time (illustrative, as the P1 audit's driver table): does some realistic type clear?
    const drivers = {
      premium_2_4_at_range_min: evalDraw(cc, { ...central, premium: { ...central.premium, u2_4: 0.03 } }).clears,
      land_surplus_share_0: evalDraw(cc, { ...central, sigmaL: 0 }).clears,
      hard_cost_x0_85: evalDraw(cc, { ...central, hardVsValuation: 0.85 }).clears,
      rentals_only: evalDraw(cc, central, rental).clears,
      sales_only: evalDraw(cc, central, (o) => o.endsWith("_sale")).clears,
      rent_aging_off: evalDraw({ ...cc, ageGradient: 0 }, central).clears,
      patient_premium_at_range_max: evalDraw(cc, { ...central, pPatient: 0.04 }).clears,
      owner_occupant_premium_at_range_max: evalDraw(cc, { ...central, pOwnerOccupant: 0.035 }).clears,
      self_perform_saving_x0_5: evalDraw(cc, { ...central, selfPerformFactor: 0.5 }).clears,
    };
    const u2 = recentRows.filter((r) => String(r.geoid) === c.geoid).reduce((s, r) => s + (num(r.units_2) || 0) + (num(r.units_34) || 0), 0);
    // financing line (R1 §2.2): 4 vs 5 units for the developer on a room vacant lot, central draw
    const ctxV = { surplus: landSurplus(vr, cc, central) };
    const f4 = evaluate("fourplex_rent", vr, "professional_developer", cc, central, ctxV), f5 = evaluate("u5_19_rent", vr, "professional_developer", cc, central, ctxV);
    const gatePass = (o: ROption, t: BuilderType) => draws.filter((d, i) => evaluate(o, vr, t, rc(c.fee[i]!), d, { surplus: 0 }).feasible).length / DRAWS;
    results.push({ geoid: c.geoid, units_2_4_last3: u2, with_2_4_permits: u2 > 0, density_class: c.cls,
      mix: Object.fromEntries(Object.entries(mix).map(([s, m]) => [s, Object.fromEntries(Object.entries(m).map(([k, v]) => [k, r4(v)]))])),
      realistic_types: { "2": types.filter((t) => mix["2"][t] >= minShare), "3-4": types.filter((t) => mix["3-4"][t] >= minShare) },
      clears_central: cen.clears, types_clearing_central: typesClearing, best_margin_central: cen.bestM === null ? null : r4(cen.bestM), best_at: cen.bestAt,
      pencil_share_central: r4(cen.S), pencil_share_mean_400: r4(perDraw.reduce((s, x) => s + x.S, 0) / DRAWS),
      share_of_draws_clearing: r4(perDraw.filter((x) => x.clears).length / DRAWS),
      rent_multiple_needed_rentals: Number.isFinite(hi) ? r4(hi) : null, drivers_clear_central: drivers,
      inputs: { median_rent: c.base.medianRent, rent_premium_u2: r4(xi.rent_premium_u2), rent_premium_u34: r4(xi.rent_premium_u34), new_2_4_rent_u34: Math.round(c.base.medianRent * xi.rent_premium_u34),
        hard_u2: Math.round(c.base.hardPerUnit.u2), hard_u34: Math.round(c.base.hardPerUnit.u34), land_per_sqft: r4(c.base.landPerSqft), fee: Math.round(fee0),
        loan_limits: limits, owner_occupied_2_4_new_share: r4(xi.owner_occupied_2_4_new_share), qualifying_share_duplex: r4(mi.qualifyingShare) },
      financing_line: { capital_per_home_4: Math.round((f4.lines.total_capital ?? 0) / 4),
        owner_occupant_equity_per_home_4_fha: Math.round((0.035 * (f4.lines.total_capital ?? 0)) / 4),
        investor_equity_per_home_4: "not sourced (register: construction_vs_permanent_loan_terms); no 1-4 investor gate is applied", equity_per_home_5p_at_80pct: Math.round(((f5.lines.total_capital ?? 0) * (1 - central.commercialLtv)) / 12),
        premium_4: central.premium.u2_4, premium_5p: central.premium.u5_19, gate_pass_share_5p: r4(gatePass("u5_19_rent", "professional_developer")),
        gate_pass_share_owner_occupant_4: r4(gatePass("fourplex_rent", "owner_occupant")), why_5p_infeasible_central: f5.feasible ? null : f5.why },
      code_line: { ratio_3_4_to_2_unit_valuation_per_home: r4(c.base.hardPerUnit.u34 / c.base.hardPerUnit.u2) } });
  }
  return { case: id, state: C.state, origin: T1.lastYear, cost_dollar_year: costYear, treasury: T1.T0, rent_age_gradient: X.rent_age_gradient,
    patient_share: STAGE === "r3" ? { value: X.rhfs.share, label: X.rhfs.label, range: X.rhfs.range } : null, counties: results };
}

async function main() {
  const out: Record<string, unknown> = { stage: STAGE, label: "NEXT VERSION, development data only (E-184 gate G0); not freeze-3, not production",
    draw: `central (every parameter at its stated central value; fee z = 0) and ${DRAWS} draws (seed ${SEED})`, rho: inputs.rho.rho,
    rules: "D-311: every type at rent growth 0 (yield-basis hurdles); new-unit premium aged along the state B25111 gradient to the product's all-stock rent; patient share (ii) judgment with range",
    types: STAGE === "r2" ? R2_TYPES : BUILDER_TYPES, realistic_min_share: rbv("rb_realistic_type_share") };
  const cases: Record<string, Awaited<ReturnType<typeof runCase>>> = {};
  for (const id of Object.keys(CASES) as (keyof typeof CASES)[]) cases[id] = await runCase(id);
  const pa = cases.pa_2025!.counties, built = pa.filter((r) => r.with_2_4_permits), none = pa.filter((r) => !r.with_2_4_permits);
  const share = (xs: typeof pa) => (xs.length ? xs.filter((r) => r.clears_central).length / xs.length : NaN);
  const mpls = cases.mpls_2018!.counties[0]!, aus = cases.austin_2022!.counties[0]!;
  const byType = Object.fromEntries((out.types as string[]).map((t) => [t, built.filter((r) => (r.types_clearing_central as string[]).includes(t)).length]));
  out.g0 = { pa_counties_with_2_4_permits: built.length, pa_cleared_central: built.filter((r) => r.clears_central).length, threshold: 18,
    pa_cleared_by_type: byType, pa_cleared_in_half_of_draws: built.filter((r) => r.share_of_draws_clearing >= 0.5).length,
    pa_cleared_in_any_draw: built.filter((r) => r.share_of_draws_clearing > 0).length,
    pa_without_2_4_permits: none.length, clearing_share_with: r4(share(built)), clearing_share_without: r4(share(none)),
    lower_where_none_built: share(none) < share(built),
    mpls_2018_clears: mpls.clears_central, mpls_best_margin: mpls.best_margin_central, austin_2022_clears: aus.clears_central, austin_best_margin: aus.best_margin_central,
    median_best_margin_pa_built: r4(quantile(built.map((r) => r.best_margin_central ?? -9).sort((a, b) => a - b), 0.5)),
    median_rent_multiple_needed_pa_built_rentals: r4(quantile(built.map((r) => r.rent_multiple_needed_rentals ?? 99).sort((a, b) => a - b), 0.5)),
    pa_built_clearing_when_one_input_moves: Object.fromEntries(Object.keys(built[0]!.drivers_clear_central).map((k) => [k, built.filter((r) => (r.drivers_clear_central as Record<string, boolean>)[k]).length])),
    pa_none_clearing_when_one_input_moves: Object.fromEntries(Object.keys(built[0]!.drivers_clear_central).map((k) => [k, none.filter((r) => (r.drivers_clear_central as Record<string, boolean>)[k]).length])),
    pass: built.filter((r) => r.clears_central).length >= 18 && mpls.clears_central && aus.clears_central && share(none) < share(built) };
  out.cases = cases;
  const txt = JSON.stringify(out, null, 1) + "\n";
  if (values.out) writeFileSync(values.out, txt); else process.stdout.write(txt);
  console.error(JSON.stringify(out.g0));
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.stack : e); process.exit(1); });
