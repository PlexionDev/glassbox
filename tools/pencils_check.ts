/**
 * E-193 lane P: the rebuilt layer's pencil share S by place for one origin (docs/F5-FUNNEL-PLAN.md section 2.2 item 5),
 * for the rebuilt arm and for the component audit (guard G-E). NEXT VERSION; production and freeze-3 do not read it.
 *
 * Inputs: outputs/e193/place_inputs_<origin>.json (pipeline/builder_econ_inputs.py place-build: ACS place tables of the
 *         release posted by 31 December of the origin, county costs, regional builder shares; no permit outcome) and a
 *         rows file [{key, fips, county, state}] (the scorer's universe, identifiers only). Terms: turbo/assumptions/
 *         rebuild_r2r3_v2.yaml (frozen), turbo/assumptions/t1_judgment.yaml and t2_judgment.yaml, assumptions/*.yaml
 *         (current versions only), assumptions/fees_pooled.json, validation/rules_register.json (loan limits),
 *         validation/builder_econ/r2_inputs.json (rho), validation/eligible_lots_validation.json (lot-room fit).
 * Variants (--variants, comma list; G-E switches each change off on top of the rebuilt layer):
 *         full   the rebuilt layer (C1 to C10)
 *         C2     rho = 0 (costs and revenues drawn independently)
 *         C3     new-unit premiums = 1 (existing-stock rents and values)
 *         C4     sigma_L = 0 and the existing landowner pays the market price (land not priced by case)
 *         C5     no owner-occupant type and no for-sale 2-4 option (rentals only)
 *         C6     no builder mix: every lot weighted to the professional developer alone
 *         C7     the R2 types only (self-performing, patient holder and nonprofit shares 0)
 *         C8     rule 1 off (the new-unit rent ages along the state gradient to the all-stock rent)
 *         C9     rule 2 off (owner share by units, times the qualifying share at the central duplex case)
 *         C10    lever cost terms at the settings in --levers (official: identical to full by construction)
 *         C1 (one basis, financing once) is the frame every other component sits on and has no switch.
 * Output: {origin, draws, variants, rows: {key: {variant: S}}} to --out.
 * Usage:  node tools/pencils_check.ts --origin 2025 --rows rows.json --out s.json [--variants full,C2] [--draws 24] [--central]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { countyFeeDraws, drawParameters, get, makeRng, roomShareCentral, sample, type Draws, type FeeClass, type FeePool } from "../model/index.ts";
import { CELLS } from "../turbo/src/options.ts";
import { yamlFile } from "../turbo/src/t1-inputs.ts";
import { loanLimit, type RulesRegister } from "../turbo/src/rules.ts";
import { BUILDER_TYPES, evaluate, landSurplus, type BuilderType, type RCounty, type RDraw } from "../turbo/src/rebuild/layer.ts";
import { loadOnFactor, marketFactor } from "../turbo/src/rebuild/market.ts";
import { mixFor, type MixInputs } from "../turbo/src/rebuild/mix.ts";
import { homesPer2to4Building, leverCostTerms, mixInputsV2, ownerShareByBuildings, pencilShare, rule1, type LeverSettings, type StageInputs } from "../turbo/src/rebuild/v2.ts";

const { values } = parseArgs({ options: { origin: { type: "string" }, rows: { type: "string" }, out: { type: "string" }, variants: { type: "string" },
  draws: { type: "string" }, central: { type: "boolean" }, levers: { type: "string" }, inputs: { type: "string" } } });
const ORIGIN = Number(values.origin);
const VARIANTS = (values.variants ?? "full").split(",");
const TERMS = "turbo/assumptions/rebuild_r2r3_v2.yaml";
const rb = yamlFile(TERMS), t1 = yamlFile("turbo/assumptions/t1_judgment.yaml"), t2 = yamlFile("turbo/assumptions/t2_judgment.yaml");
const rbv = (id: string) => rb.parameters.find((p) => p.id === id)!.value;
const DRAWS = values.central ? 1 : Number(values.draws ?? rbv("rb2_stage_draws"));
const SEED = rbv("rb2_stage_seed");
const SHARED = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml",
  "assumptions/levers/approval_process.yaml", "turbo/assumptions/t1_judgment.yaml"].map(yamlFile);
const X = JSON.parse(readFileSync(values.inputs ?? `outputs/e193/place_inputs_${ORIGIN}.json`, "utf8"));
const ROWS = JSON.parse(readFileSync(values.rows!, "utf8")) as { key: string; fips: string; county: string; state: string }[];
const register = JSON.parse(readFileSync("validation/rules_register.json", "utf8")) as RulesRegister;
const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
const rho = JSON.parse(readFileSync("validation/builder_econ/r2_inputs.json", "utf8")).rho.rho as Record<string, number>;
const lotRoom = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
const LEVERS: LeverSettings = values.levers ? JSON.parse(values.levers) : {};
const REGION: Record<string, string> = {};
for (const s of ["09", "23", "25", "33", "44", "50", "34", "36", "42"]) REGION[s] = "Northeast";
for (const s of ["17", "18", "26", "39", "55", "19", "20", "27", "29", "31", "38", "46"]) REGION[s] = "Midwest";
for (const s of ["10", "11", "12", "13", "24", "37", "45", "51", "54", "01", "21", "28", "47", "05", "22", "40", "48"]) REGION[s] = "South";
for (const s of ["04", "08", "16", "30", "32", "35", "49", "56", "02", "06", "15", "41", "53"]) REGION[s] = "West";

// ---- draws: the shared T1 terms, the rebuild terms and the market factor (fix 2), as tools/rebuild_reality_check.ts
const ids = SHARED.flatMap((f) => f.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id));
const P: Draws = drawParameters(SHARED, ids, DRAWS, SEED);
const fixed = (id: string) => SHARED.flatMap((f) => f.parameters).find((p) => p.id === id)!.value;
const T = (id: string, i: number | null) => (i === null || !P.has(id) ? fixed(id) : get(P, id)[i]!);
const rbIds = rb.parameters.filter((p) => p.distribution.type !== "fixed").map((p) => p.id);
const PR = drawParameters([rb], rbIds, DRAWS, SEED);
const R = (id: string, i: number | null) => (i === null || !PR.has(id) ? rbv(id) : get(PR, id)[i]!);
const spread = (id: string) => { const d = t1.parameters.find((x) => x.id === id)!.distribution as { min: number; mode: number; max: number };
  return { type: "triangular" as const, min: d.min / d.mode, mode: 1, max: d.max / d.mode }; };
const mode = (id: string) => (t1.parameters.find((p) => p.id === id)!.distribution as { mode: number }).mode;
const z = marketFactor(DRAWS, SEED);
const series = (id: string) => Float64Array.from({ length: DRAWS }, (_, i) => T(id, values.central ? null : i));
const loaded = (r: Record<string, number>) => ({
  rent: values.central ? Float64Array.of(1) : loadOnFactor(Float64Array.from(series("t1_rent_ratio_2_4"), (x) => x / mode("t1_rent_ratio_2_4")), spread("t1_rent_ratio_2_4"), 1, z, r.rent!),
  value: values.central ? Float64Array.of(1) : loadOnFactor(Float64Array.from(series("t1_new_sf_value_ratio"), (x) => x / mode("t1_new_sf_value_ratio")), spread("t1_new_sf_value_ratio"), 1, z, r.value!),
  hard: (() => { const p = t1.parameters.find((q) => q.id === "t1_hard_cost_vs_valuation")!; return values.central ? Float64Array.of(p.value) : loadOnFactor(series("t1_hard_cost_vs_valuation"), p.distribution, p.value, z, r.hard!); })(),
});
const LD = { on: loaded(rho), off: loaded({ rent: 0, value: 0, hard: 0 }) };
const mk = (i: number, ld: typeof LD.on, sigmaL?: number): RDraw => {
  const j = values.central ? null : i;
  return { treasury: X.treasury10y, treasury0: X.treasury10y, k: T("t1_passthrough_k", j), softCostShare: T("soft_cost_share", j), opexShare: T("opex_vacancy_share", j),
    ptaxReference: T("ptax_reference_rate", j), parkingPerUnit: T("parking_spaces_required_per_unit", j), parkingCostPerSpace: T("parking_cost_per_space", j),
    approvalMonths: T("ac_permit_months_now", j), months: { sf: T("t1_months_sf", j), u2_4: T("t1_months_2_4", j), u5_19: T("t1_months_5_19", j), sale: T("t1_months_sale", j) },
    premium: { sf_sale: T("t1_premium_sf_sale", j), u2_4: T("t1_premium_2_4", j), u5_19: T("t1_premium_5_19", j) },
    demolition: T("t1_demolition_per_project", j), oldHomePriceRatio: T("t1_old_home_price_ratio", j), smallLotSqft: T("t1_small_lot_sqft", j),
    hardVsValuation: ld.hard[i]!, ownerMortgageSpread: T("t1_owner_mortgage_spread", j), ownerPaymentToIncome: T("t1_owner_payment_to_income", j),
    constructionSpread: T("construction_rate_spread", j), rentDraw: ld.rent[i]!, valueDraw: ld.value[i]!,
    sigmaL: sigmaL ?? R("rb_land_surplus_share", j), sellingCost: R("rb_selling_cost", j), holdYears: R("rb_hold_years", j), pOwnerOccupant: R("rb_premium_owner_occupant", j),
    rentalCredit: R("rb_rental_income_credit", j), rentGrowth: R("rb_rent_growth", j), selfPerformFactor: R("rb_self_perform_saving_factor", j), pPatient: R("rb_premium_patient_2_4", j),
    patientHoldYears: R("rb_patient_hold_years", j), pNonprofit: R("rb_premium_nonprofit", j), nonprofitDscr: R("rb_nonprofit_dscr", j), lihtcPvShare: R("rb_lihtc_present_value_share", j),
    creditPrice: R("rb_lihtc_credit_price", j), commercialLtv: R("rb_commercial_ltv", j), commercialDscr: R("rb_commercial_dscr", j), ibcStep: R("rb_ibc_step_share", j),
    sprinklerPerUnit: R("rb_sprinkler_13r_per_unit", j), accessibility4p: R("rb_accessibility_4p_share", j) };
};
const DR = { full: Array.from({ length: DRAWS }, (_, i) => mk(i, LD.on)), rho0: Array.from({ length: DRAWS }, (_, i) => mk(i, LD.off)),
  sigma0: Array.from({ length: DRAWS }, (_, i) => mk(i, LD.on, 0)) };
const zr = makeRng(SEED ^ 0x7a1);
const zf = Float64Array.from({ length: DRAWS }, () => (values.central ? 0 : sample({ type: "normal", mean: 0, sd: 1 }, 0, zr)));
const lev = leverCostTerms(LEVERS, { params: P, treasury10y: X.treasury10y, draws: DRAWS, parkingRequired: series("parking_spaces_required_per_unit"), parkingShareDropped: series("parking_share_dropped") });

const median = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)]! : NaN; };
const stTax: Record<string, number> = {};
const taxBy = new Map<string, number[]>();
for (const [g, p] of Object.entries(X.places) as [string, { tax: number | null; value: number | null }][]) if (p.tax && p.value) { const a = taxBy.get(g.slice(0, 2)) ?? []; a.push(p.tax / p.value); taxBy.set(g.slice(0, 2), a); }
for (const [s, a] of taxBy) stTax[s] = median(a);
const minShare = rbv("rb_realistic_type_share");
const v2 = (k: string) => t2.parameters.find((p) => p.id === k)!.value;

function limits(geoid: string): RCounty["loanLimit"] {
  const prog = register.loan_limits.fha.tables.some((t) => t.year === ORIGIN) ? "fha" as const : "fhfa" as const;
  try { return { u2: loanLimit(register, { program: prog, geoid, year: ORIGIN, units: 2 }), u3: loanLimit(register, { program: prog, geoid, year: ORIGIN, units: 3 }), u4: loanLimit(register, { program: prog, geoid, year: ORIGIN, units: 4 }) }; }
  catch { return null; }
}

const out: Record<string, Record<string, number | null>> = {};
const skipped: Record<string, string> = {};
const t0 = Date.now();
for (const row of ROWS) {
  const p = X.places[row.fips], k = X.counties[row.county], st = X.states[row.state];
  if (!p || !k || !st || !(p.rent > 0) || !(p.value > 0) || !(p.income > 0) || !(p.p80 > p.income)) { skipped[row.key] = !p ? "no ACS place row" : !k ? "no county inputs" : "ACS value suppressed"; continue; }
  const fee = countyFeeDraws(pool, row.county, row.state, k.cls as FeeClass, zf);
  const base = (i: number): RCounty => ({ geoid: row.county, state: row.state, dollarYear: X.dollar_year, medianValue: p.value, medianRent: p.rent,
    ptaxRate: p.tax && p.value ? p.tax / p.value : (stTax[row.state] ?? 0.01), hardPerUnit: { u1: k.hard["1"], u2: k.hard["2"], u34: k.hard["34"], u5p: k.hard["5p"] },
    landPerSqft: k.landPerSqft, roomLotSqft: k.roomLotSqft, feePerUnit: fee[i]!, incomeMedian: p.income, incomeP80: p.p80,
    rentPremium: { u2: p.rentPremium ?? st.rent_premium, u34: p.rentPremium ?? st.rent_premium, u5p: p.rentPremium ?? st.rent_premium },
    valuePremium: { sf: p.valuePremium ?? st.value_premium, attached: p.valuePremium ?? st.value_premium },
    loanLimit: limits(row.county), fhaDownShare: 0.035, ageGradient: st.age_gradient, rentFloor: { u2: 1, u34: 1, u5p: 1 }, gcShare: X.gc_share, buildingCodeFrom: 3 });
  // lot cells (T2's lot model at central values, as the G0 record): room share at the county's density, the place's homes
  const room = roomShareCentral(k.density, p.pre1940 ?? 0, [...lotRoom, 0, 0].slice(0, 3) as [number, number, number]);
  const sf = p.detached ?? 0, pre = p.pre1950 ?? 0;
  const w = CELLS.map((cell) => (cell.lot === "room" ? room : 1 - room) * (cell.existing === "vacant" ? sf * v2("t2_vacant_lots_per_sf_lot") * v2("t2_turnover_vacant")
    : sf * (cell.existing === "occupied_pre1950" ? pre : 1 - pre) * v2("t2_turnover_occupied")));
  const soc = X.soc[REGION[row.state]!];
  const hpb = homesPer2to4Building(p.u2 ?? 0, p.u34 ?? 0, rbv("rb2_homes_per_3_4_building")) ?? 2.5;
  const mixRaw = (ownerShare: number, qual: number, opt: { r2Only?: boolean; devOnly?: boolean } = {}): StageInputs["mix"] => {
    const mi: MixInputs = { ownerOccupied2_4Share: ownerShare, qualifyingShare: qual, contractorBuiltShare: soc.contractor_built_share, transferRatio: rbv("rb_landowner_transfer_ratio"),
      ownerBuiltShare: opt.r2Only ? 0 : soc.owner_built_share, nonemployerRatio: k.nesRatio, patientShare: opt.r2Only ? 0 : X.patient_share, lihtcShare: 0 };
    if (opt.devOnly) { const d = Object.fromEntries(BUILDER_TYPES.map((t) => [t, t === "professional_developer" ? 1 : 0])) as Record<BuilderType, number>; return { "2": d, "3-4": d }; }
    return { "2": mixFor("2", mi), "3-4": mixFor("3-4", mi) };
  };
  const v2mix = (opt = {}) => { const m = mixInputsV2({ contractorBuiltShare: 0, transferRatio: 0, ownerBuiltShare: 0, nonemployerRatio: 0, patientShare: 0, lihtcShare: 0, ownerBuildingShare: ownerShareByBuildings(p.ownerUnitShareNew2_4, hpb) });
    return mixRaw(m.ownerOccupied2_4Share, m.qualifyingShare, opt); };
  const res: Record<string, number | null> = {};
  for (const v of VARIANTS) {
    const cs = (i: number) => {
      let c = base(i);
      if (v !== "C8") c = rule1(c);
      if (v === "C3") c = { ...c, rentPremium: { u2: 1, u34: 1, u5p: 1 }, valuePremium: { sf: 1, attached: 1 } };
      return c;
    };
    let mix = v2mix();
    if (v === "C6") mix = v2mix({ devOnly: true });
    if (v === "C7") mix = v2mix({ r2Only: true });
    if (v === "C9") { // rule 2 off: units share times the qualifying share at the central duplex owner case on a room vacant lot
      const c0 = rule1(base(0)), d0 = DR.full[0]!, cell = { lot: "room" as const, existing: "vacant" as const };
      const q = evaluate("duplex_rent", cell, "owner_occupant", c0, d0, { surplus: landSurplus(cell, c0, d0) }).lines.qualifying_share ?? 0;
      mix = mixRaw(p.ownerUnitShareNew2_4, q);
    }
    const types = v === "C5" ? BUILDER_TYPES.filter((t) => t !== "owner_occupant") : BUILDER_TYPES;
    const draws = v === "C2" ? DR.rho0 : v === "C4" ? DR.sigma0 : DR.full;
    const opt = v === "C5" ? { only: (o: string) => o.endsWith("_rent") } : v === "C4" ? { landownerPaysMarket: true } : {};
    // S per draw: each draw's county terms (fee draw) go with that draw
    let s = 0;
    for (let i = 0; i < DRAWS; i++) {
      const si: StageInputs = { c: cs(i), cellWeights: w, mix, types, minShare };
      s += pencilShare(si, [draws[i]!], v === "C10" && lev ? { plain: [lev.plain[i]!], reviewed: [lev.reviewed[i]!], reviewShare: Float64Array.of(lev.reviewShare[i]!) } : null, opt as never).mean;
    }
    res[v] = Math.round((s / DRAWS) * 1e6) / 1e6;
  }
  out[row.key] = res;
}
writeFileSync(values.out!, JSON.stringify({ origin: ORIGIN, terms: TERMS, draws: DRAWS, seed: SEED, variants: VARIANTS, levers: LEVERS, rows: out, skipped,
  seconds: Math.round((Date.now() - t0) / 1000) }) + "\n");
console.error(`origin ${ORIGIN}: ${Object.keys(out).length} rows, ${Object.keys(skipped).length} skipped, ${Math.round((Date.now() - t0) / 1000)} s`);
