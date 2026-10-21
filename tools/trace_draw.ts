/**
 * P1 trace tool (docs/MODEL-V2-SPEC.md §P1; docs/P1-TRACE-AUDIT.md). AUDIT ONLY: reads development data, changes no model
 * code, no production output, no golden and no experiment result. Writes only to the path given by --out (default: stdout).
 *
 * What:   One forecast draw traced end to end, for one case, through both funnels:
 *         A. the T1/T2 developer-choice economics (turbo/src; T1/T2 adopted, the T3 choice layer shelved and run here as a
 *            diagnostic): eligibility (lots and deciding lots) → costs → revenue → hurdle → margin → nested choice →
 *            owner channel → demand and capacity caps → aggregation; plus the T3b county anchor (calibrated constants)
 *            and one Treasury-path year for timing;
 *         B. the production missing-middle funnel (model/src/benchmarks.ts runMissingMiddleBenchmark, re-evaluated at
 *            central values with the model's own proForma and pencil functions): eligible lots → P_pencil (anchored to
 *            Portland) → uptake → ramp (timing) → absorption → capacity (1) → substitution → five-year sum;
 *         C. checks used by the audit: the full cash-flow schedule of a for-sale and a rental option (item 2), an option
 *            duplicated in the choice set (item 1), draw-level correlation of revenue and cost (item 4), the reference
 *            place's own absorption (item 9), and margins of 2-4 unit options on every lot cell (item 10).
 * Draw:   "central": every parameter at its stated central value (the YAML `value`), the fee at the pool's centre (z = 0),
 *         the 10-year Treasury at the case's origin. Item 4 also reads the T1 random draws (400, seed 20261020, as T2).
 * Data:   development data only (docs/TURBO-T3-DIAGNOSIS.md): PA from data/processed (current release, sealed county-years
 *         dropped by loadT1Inputs); Minneapolis and Austin from their committed as-of folders with the retrocast refit
 *         overlay for the production funnel. Masked states are refused; a locked demand county is refused; no D-082 row is
 *         read (no California ADU table is opened); no scored-window error is computed.
 * Usage:  node tools/trace_draw.ts --case allegheny|dauphin|mpls|austin [--out file.json]
 *         node tools/trace_draw.ts --case reality-pa [--out file.json]   (item 10 over every PA county with 2-4 permits)
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { parse as parseYaml } from "yaml";
import { absorption, countyFeeDraws, pencilAfterCostRatio, proForma, quantile, roomShareCentral, shiftForConditions, type FeePool } from "../model/index.ts";
import { isMasked, maskedStates } from "../cli/no-inspection.ts";
import { dropSealed } from "../cli/sealed.ts";
import { CELLS, evaluate, type Cell, type CountyInputs, type DrawInputs, type OptionId } from "../turbo/src/options.ts";
import { CHOICE_OPTIONS, allowedSets, capScale, categoryOfStatus, growthQuantiles, nestedShares, netHomes, BPS_TYPE, FLEX, type Flex, type NestScales, type Status } from "../turbo/src/choice.ts";
import { calibrateWithOwner, unitsByType, type CellDraw } from "../turbo/src/t3.ts";
import { loadT1Inputs, num, ownerHomesForCounty, ownerWantDraws, read, yamlFile } from "../turbo/src/t1-inputs.ts";

const { values } = parseArgs({ options: { case: { type: "string" }, out: { type: "string" } } });

const CASES = {
  allegheny: { state: "42", county: "42003", dataDir: "data/processed", origin: null as number | null, overlay: null as string | null, place: null as string | null, placeShare: 1, maxUnits: 6, retro: false },
  dauphin: { state: "42", county: "42043", dataDir: "data/processed", origin: null, overlay: null, place: null, placeShare: 1, maxUnits: 6, retro: false },
  mpls: { state: "27", county: "27053", dataDir: "data/asof/mpls_2040_2019", origin: 2018, overlay: "validation/retrocasts/mpls_2040_2019/overlay.yaml", place: "2743000", placeShare: 1, maxUnits: 3, retro: true },
  austin: { state: "48", county: "48453", dataDir: "data/asof/austin_home_2023", origin: 2022, overlay: "validation/retrocasts/austin_home_2023/overlay.yaml", place: "4805000", placeShare: 0.9376, maxUnits: 3, retro: true },
} as const;
type CaseId = keyof typeof CASES;

const r2 = (x: number) => Math.round(x * 100) / 100, r4 = (x: number) => Math.round(x * 10000) / 10000;
const LAND_FILE = "data/frozen/fhfa_land/fhfa_land_county.parquet";
const DRAWS = 400, SEED = 20261020; // T2's defaults (cli/turbo-t2.ts)
const MIN_PRIOR = 10;
const SIZE = (prior: number) => (prior < 50 ? "under_50" : prior < 500 ? "50_499" : "500_plus");
const u14 = (r: Record<string, unknown>) => (num(r.units_1) || 0) + (num(r.units_2) || 0) + (num(r.units_34) || 0);
const masked = new Set(maskedStates().map((m) => m.fips));
const locked = JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> };
const lockedDemand = new Set(locked.locked.demand ?? []);

/** Every parameter at its stated central value: T1's DrawInputs built the way loadT1Inputs builds a draw. */
function centralDraw(fixed: (id: string) => number, T0: number): DrawInputs {
  const g = fixed;
  return {
    treasury: T0, treasury0: T0, k: g("t1_passthrough_k"), constructionSpread: g("construction_rate_spread"), softCostShare: g("soft_cost_share"),
    opexShare: g("opex_vacancy_share"), ptaxReference: g("ptax_reference_rate"), parkingPerUnit: g("parking_spaces_required_per_unit"), parkingCostPerSpace: g("parking_cost_per_space"),
    aduRentRatio: g("adu_rent_to_median_ratio"), aduSqft: g("adu_min_size_sqft"), aduMonths: g("adu_construction_months"), approvalMonths: g("ac_permit_months_now"),
    premium: { sf_sale: g("t1_premium_sf_sale"), sf_rent: g("t1_premium_sf_rent"), adu: g("t1_premium_adu"), u2_4: g("t1_premium_2_4"), u5_19: g("t1_premium_5_19"), u20p: g("t1_premium_20p"), rehab: g("t1_premium_rehab") },
    months: { sf: g("t1_months_sf"), u2_4: g("t1_months_2_4"), u5_19: g("t1_months_5_19"), u20p: g("t1_months_20p"), rehab: g("t1_months_rehab"), sale: g("t1_months_sale") },
    rentRatio2_4: g("t1_rent_ratio_2_4"), rentRatio5p: g("t1_rent_ratio_5p"), newSfValueRatio: g("t1_new_sf_value_ratio"), splitValueRatio: g("t1_split_value_ratio"),
    demolition: g("t1_demolition_per_project"), oldHomePriceRatio: g("t1_old_home_price_ratio"), lots5_19: g("t1_lots_5_19"), lots20p: g("t1_lots_20p"), assemblyPremium: g("t1_assembly_premium"),
    elevatorPerUnit: g("t1_elevator_per_unit"), rehabCost: g("t1_rehab_cost"), hardVsValuation: g("t1_hard_cost_vs_valuation"), ownerMortgageSpread: g("t1_owner_mortgage_spread"),
    ownerDownShare: g("t1_owner_down_share"), ownerPaymentToIncome: g("t1_owner_payment_to_income"), rentRatioSf: g("t1_rent_ratio_sf"), contractorOpShare: g("t1_contractor_op_share"),
    rehabUplift: g("t1_rehab_value_uplift"), smallLotSqft: g("t1_small_lot_sqft"),
  };
}

/** Monthly IRR by bisection, annualised as (1 + i)^12 − 1. */
function irrAnnual(flows: number[]): number {
  const npv = (i: number) => flows.reduce((a, f, t) => a + f / Math.pow(1 + i, t), 0);
  let lo = -0.99, hi = 1;
  if (npv(lo) * npv(hi) > 0) return NaN;
  for (let k = 0; k < 200; k++) { const mid = (lo + hi) / 2; if (npv(lo) * npv(mid) <= 0) hi = mid; else lo = mid; }
  return Math.pow(1 + (lo + hi) / 2, 12) - 1;
}

/** Item 2: the full monthly cash flows behind one for-sale option, rebuilt from evaluate()'s own components. */
function forSaleCashFlows(r: ReturnType<typeof evaluate>, d: DrawInputs, months: number) {
  const k = r.components;
  const A = Math.round(d.approvalMonths), M = Math.round(months), S = Math.round(d.months.sale);
  const draw = (k.hard_cost! + (k.soft_cost ?? 0) + (k.fees ?? 0) + (k.contractor_overhead_profit ?? 0)) / M;
  const unlev: number[] = Array(A + M + S + 1).fill(0);
  unlev[0]! -= k.land_or_acquisition!;
  unlev[A]! -= k.demolition ?? 0;
  for (let t = 0; t < M; t++) unlev[A + t]! -= draw;
  unlev[A + M + S]! += k.revenue_sale!;
  const beforeFinancing = k.total_cost! - k.approval_carrying! - k.construction_financing!;
  const years = (d.approvalMonths + months + d.months.sale) / 12;
  return {
    schedule_months: { approval: A, construction: M, sale: S },
    lines: Object.fromEntries(Object.entries(k).map(([a, b]) => [a, Math.round(b as number)])),
    model_R_per_year_after_interest: r4(r.R!),
    R_per_year_before_interest: r4((k.revenue_sale! - beforeFinancing) / beforeFinancing / years),
    unlevered_irr_annual_no_interest_lines: r4(irrAnnual(unlev)),
    hurdle_H: r4(r.H),
    interest_charged_in_cost: Math.round(k.approval_carrying! + k.construction_financing!),
    interest_rate_charged: r4(d.treasury + d.constructionSpread),
    treasury_inside_hurdle: r4(d.treasury0 + d.k * (d.treasury - d.treasury0)),
    margin_m_model: r.m === null ? null : r4(r.m),
    margin_m_unlevered_irr_vs_H: r4(Math.log(irrAnnual(unlev) / r.H)),
    unlevered_monthly_flows: unlev.map((x) => Math.round(x)),
  };
}

/** Item 2: a rental option's cash flows: development spend, then stabilised NOI; yield on cost and an unlevered IRR with
 *  a ten-year hold and sale at a cap rate equal to the option's own hurdle H (the hurdle read as a yield). */
function rentalCashFlows(r: ReturnType<typeof evaluate>, d: DrawInputs, months: number) {
  const k = r.components;
  const A = Math.round(d.approvalMonths), M = Math.round(months), hold = 120;
  const draw = (k.hard_cost! + (k.parking ?? 0) + (k.soft_cost ?? 0) + (k.fees ?? 0)) / M;
  const f: number[] = Array(A + M + hold + 1).fill(0);
  f[0]! -= k.land_or_acquisition!;
  f[A]! -= k.demolition ?? 0;
  for (let t = 0; t < M; t++) f[A + t]! -= draw;
  const noiM = k.revenue_noi_per_year! / 12;
  for (let t = 1; t <= hold; t++) f[A + M + t]! += noiM;
  f[A + M + hold]! += k.revenue_noi_per_year! / r.H; // sale at cap rate = H (no growth): the yield-basis reading of H
  const beforeFinancing = k.total_cost! - k.approval_carrying! - k.construction_financing!;
  return {
    schedule_months: { approval: A, construction: M, hold },
    lines: Object.fromEntries(Object.entries(k).map(([a, b]) => [a, Math.round(b as number)])),
    model_R_yield_on_cost_incl_interest: r4(r.R!),
    yield_on_cost_before_interest: r4(k.revenue_noi_per_year! / beforeFinancing),
    hurdle_H: r4(r.H),
    unlevered_irr_annual_exit_at_cap_H: r4(irrAnnual(f)),
    margin_m_model: r.m === null ? null : r4(r.m),
  };
}

async function tracePA_or_retro(id: CaseId) {
  const C = CASES[id];
  if (isMasked(C.state) || masked.has(C.state)) throw new Error(`state ${C.state} is under the no-inspection rule (D-157)`);
  if (lockedDemand.has(C.county)) throw new Error(`${C.county} is a locked demand county`);

  // --- HPI land scaling as T3b's prepUnit (origin ÷ 2023), for the as-of cases only
  let landScale: ((g: string) => number) | undefined;
  if (C.origin) {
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
  const t2 = yamlFile("turbo/assumptions/t2_judgment.yaml");
  const v2 = (id2: string) => t2.parameters.find((p) => p.id === id2)!.value;
  const c = T1.counties.find((x) => x.geoid === C.county);
  if (!c) throw new Error(`${C.county}: not in the T1 county table`);
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const fee0 = countyFeeDraws(pool, c.geoid, C.state, c.cls, Float64Array.of(0))[0]!;
  const cin: CountyInputs = { ...c.base, feePerUnit: fee0 } as CountyInputs;
  const d = centralDraw(T1.fixed, T1.T0);

  // ---------- A1. eligibility: lots, lot cells, deciding lots (T2's lot model at central values)
  const a = T1.acs.find((x) => String(x.geoid) === C.county)!;
  const sfLots = num(a.units_1_detached), yb = num(a.year_built_total);
  const pre1940 = num(a.built_1939_earlier) / yb, b4049 = num(a.built_1940_1949);
  const pre1950 = Number.isFinite(b4049) ? (num(a.built_1939_earlier) + b4049) / yb : pre1940;
  const lotRoom = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const room = roomShareCentral(num(a.housing_units) / (T1.area.get(C.county) ?? NaN), pre1940, [...lotRoom, 0, 0].slice(0, 3) as [number, number, number]);
  const vRatio = v2("t2_vacant_lots_per_sf_lot"), tauO = v2("t2_turnover_occupied"), tauV = v2("t2_turnover_vacant");
  const lotsOf = (cell: Cell) => (cell.lot === "room" ? room : 1 - room) * (cell.existing === "vacant" ? sfLots * vRatio : sfLots * (cell.existing === "occupied_pre1950" ? pre1950 : 1 - pre1950));
  const deciding = CELLS.map((cell) => lotsOf(cell) * (cell.existing === "vacant" ? tauV : tauO));

  // ---------- A2-A4. costs, revenue, hurdle and margin per option and cell
  const ev = CELLS.map((cell) => CHOICE_OPTIONS.map((o) => evaluate(o, cell, cin, d)));
  const owner = CELLS.filter((x) => x.existing === "vacant").map((cell) => ({ cell, r: evaluate("new_sf_owner", cell, cin, d) }));

  // ---------- A5. nested choice (T2 centres), zoning both ways as T2
  const s = v2("t2_choice_spread"), lam = v2("t2_nest_lambda"), subR = v2("t2_subnest_lambda_ratio");
  const L: NestScales = { keep: lam, build: lam, build_1_4: lam * subR, build_5p: lam * subR };
  const zs = JSON.parse(readFileSync("turbo/assumptions/t2_zoning_status.json", "utf8")) as { default: Record<string, string>; states: Record<string, Record<string, string>> };
  const st = { ...zs.default, ...(zs.states[C.state] ?? {}) };
  const tracker = Object.values(st).includes("tracker")
    ? JSON.parse(readFileSync(`assumptions/local_implementation/${C.state}.json`, "utf8")) as { municipalities: { county: string; sf_detached: number }[]; county_sf_detached: Record<string, number> } : null;
  const mixFor = (f: Flex) => {
    const v = st[f];
    if (v === "tracker") {
      const munis = tracker!.municipalities.filter((m) => m.county === C.county);
      const total = tracker!.county_sf_detached[C.county]!;
      const mix = { cat3: 0, cat2: 0, unknown: 0 };
      for (const m of munis) { const k = categoryOfStatus((m as unknown as Record<string, { status: Status }>)[f]!.status); if (k === 3) mix.cat3 += m.sf_detached; else if (k === 2) mix.cat2 += m.sf_detached; else mix.unknown += m.sf_detached; }
      mix.unknown += Math.max(0, total - munis.reduce((t, m) => t + m.sf_detached, 0));
      return mix;
    }
    const k = categoryOfStatus(v as Status);
    return k === 3 ? { cat3: 1, cat2: 0, unknown: 0 } : k === 2 ? { cat3: 0, cat2: 1, unknown: 0 } : { cat3: 0, cat2: 0, unknown: 1 };
  };
  const chain = (zc: "unknown_as_by_right" | "unknown_as_relief") => {
    const share = Object.fromEntries(FLEX.map((f) => { const m = mixFor(f), tot = m.cat3 + m.cat2 + m.unknown; return [f, (m.cat3 + (zc === "unknown_as_by_right" ? m.unknown : 0)) / tot]; })) as Record<Flex, number>;
    const sets = allowedSets(share);
    const gross = { u1: 0, u2: 0, u34: 0, u5p: 0, adu: 0 } as Record<string, number>;
    let net = 0, vacantFree = 0;
    const perCell = CELLS.map((cell, ci) => {
      const margins = Object.fromEntries(CHOICE_OPTIONS.map((o, oi) => [o, ev[ci]![oi]!.feasible ? ev[ci]![oi]!.m : null])) as Partial<Record<OptionId, number | null>>;
      const shares: Record<string, number> = {};
      for (const set of sets) {
        const P = nestedShares(margins, (o) => set.allowed.has(o), s, L);
        for (const [o, p] of Object.entries(P) as [OptionId, number][]) {
          shares[o] = (shares[o] ?? 0) + set.w * p;
          const units = ev[ci]![CHOICE_OPTIONS.indexOf(o)]!.units, t = BPS_TYPE[o];
          const projects = set.w * deciding[ci]! * p;
          if (t) gross[t] = (gross[t] ?? 0) + projects * units;
          net += projects * netHomes(o, cell, units);
          if (cell.existing === "vacant" && o === "do_nothing") vacantFree += set.w * deciding[ci]! * p;
        }
      }
      return { cell: `${cell.lot}/${cell.existing}`, deciding_lots: Math.round(deciding[ci]!), shares: Object.fromEntries(Object.entries(shares).map(([o, p]) => [o, r4(p)])) };
    });
    return { share_in_choice_set: Object.fromEntries(Object.entries(share).map(([k, v]) => [k, r4(v)])), perCell, gross, net, vacantFree };
  };

  // ---------- A6. owner channel, demand and capacity caps (T2), aggregation
  const want = ownerWantDraws(() => Float64Array.of(T1.fixed("t1_owner_want_rate")), C.state)[0]!;
  const ownerRaw = ownerHomesForCounty({ ...c, fee: Float64Array.of(fee0) }, [d], Float64Array.of(want)).homes[0]!;
  const cr = T1.recent.filter((r) => r.geoid === C.county);
  const recentMean = cr.reduce((t, r) => t + u14(r), 0) / 3;
  const lastRow = cr.find((r) => r.year === T1.lastYear);
  const prior = lastRow ? u14(lastRow) : recentMean;
  const allP = (await read<Record<string, unknown>>("data/processed", "permits_county_annual")).map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }))
    .filter((r) => !masked.has(r.geoid.slice(0, 2)) && !lockedDemand.has(r.geoid) && r.year >= 2000 && r.year <= Math.min(2021, T1.lastYear));
  const growth = growthQuantiles(dropSealed(allP).rows.map((r) => ({ geoid: r.geoid, year: r.year, u: u14(r) })), SIZE, v2("t2_capacity_percentile"), MIN_PRIOR);
  const capacity = Math.max(prior, MIN_PRIOR) * (1 + growth[SIZE(Math.max(prior, MIN_PRIOR))]!.q);
  const vac = (num(a.vacant_for_rent) + num(a.vacant_for_sale)) / (num(a.occupied) + num(a.vacant_for_rent) + num(a.vacant_for_sale));
  const latent = vac < v2("t2_tight_vacancy_rate") ? v2("t2_latent_demand_tight") : v2("t2_latent_demand_loose");
  const demandCap = recentMean * latent;
  const caps = (x: ReturnType<typeof chain>) => {
    const own = Math.min(ownerRaw, x.vacantFree);
    const total = x.gross.u1! + x.gross.u2! + x.gross.u34! + x.gross.adu! + own;
    const k = capScale(total, Math.min(demandCap, capacity));
    return { owner_homes_raw: r2(ownerRaw), owner_homes_after_vacant_lot_limit: r2(own), before_caps: Object.fromEntries(Object.entries({ ...x.gross, u1: x.gross.u1! + own }).map(([t, v]) => [t, r2(v)])), total_before_caps: r2(total),
      cap_scale: r4(k), after_caps: Object.fromEntries(Object.entries({ ...x.gross, u1: x.gross.u1! + own }).map(([t, v]) => [t, r2(v * k)])), net_homes_after_caps: r2((x.net + own) * k) };
  };
  const byRight = chain("unknown_as_by_right"), relief = chain("unknown_as_relief");
  const recentByType = Object.fromEntries((["1", "2", "34", "5p"] as const).map((t) => [`u${t}`, r2(cr.reduce((s2, r) => s2 + (num((r as Record<string, unknown>)[`units_${t}`]) || 0), 0) / 3)]));

  // ---------- A7. T3b anchor at the central draw: calibrated constants, as in cli/turbo-t3b.ts (no outcome read)
  const targets = { u1: num(recentByType.u1), u2: num(recentByType.u2), u34: num(recentByType.u34) };
  const cellsAt = (dd: DrawInputs): CellDraw[] => CELLS.map((cell, ci) => {
    const rs = CHOICE_OPTIONS.map((o) => evaluate(o, cell, cin, dd));
    return { deciding: deciding[ci]!, vacant: cell.existing === "vacant", margins: rs.map((r) => (r.feasible ? r.m : null)), units: rs.map((r) => r.units) };
  });
  const ALLOWED = (o: OptionId) => o !== "adu" && o !== "units_5_19" && o !== "units_20p";
  const cells0 = cellsAt(d);
  const ownCap = Math.min(ownerRaw, 0.9 * targets.u1); // T3b owner_cap_share 0.9
  const anchor = calibrateWithOwner(cells0, targets, ownCap, s, L, ALLOWED);
  const atAnchor = unitsByType(cells0, anchor.cal.alpha, ALLOWED, s, L);
  // timing: one year later on the Treasury path (+1 point), constants held (the rate response T3's diagnosis flags)
  const dUp = { ...d, treasury: d.treasury + 0.01 };
  const up = unitsByType(cellsAt(dUp), anchor.cal.alpha, ALLOWED, s, L);
  const ownUp = Math.min(ownerHomesForCounty({ ...c, fee: Float64Array.of(fee0) }, [dUp], Float64Array.of(want)).homes[0]!, ownCap > 0 ? ownCap * (ownerRaw > 0 ? 1 : 0) : 0, up.vacantFree);

  // ---------- C1 (item 1): add a near-identical copy of the best 1-4 build option (same margin) to its nest, on the cell
  // where building is likeliest, and recompute the share of lots that build
  const lse = (xs: number[]) => { const mx = Math.max(...xs); return mx + Math.log(xs.reduce((t, v) => t + Math.exp(v - mx), 0)); };
  const item1 = CELLS.map((cell, ci) => {
    const mC = Object.fromEntries(CHOICE_OPTIONS.map((o, oi) => [o, ev[ci]![oi]!.feasible ? ev[ci]![oi]!.m : null])) as Partial<Record<OptionId, number | null>>;
    const b14 = (["new_sf", "new_sf_rent", "adu", "lot_split", "duplex", "fourplex"] as OptionId[]).filter((o) => mC[o] != null);
    const keepV = (["do_nothing", "rehab"] as OptionId[]).filter((o) => mC[o] != null).map((o) => (mC[o]! / s) / L.keep);
    const pBuild = (b: number[]) => { const Ib = lse([(L.build_1_4 * lse(b)) / L.build]); const top = [L.keep * lse(keepV), L.build * Ib]; return Math.exp(top[1]! - lse(top)); };
    const best = b14.reduce((x, o) => (mC[o]! > mC[x]! ? o : x), b14[0]!);
    const vb = b14.map((o) => (mC[o]! / s) / L.build_1_4);
    return { cell: `${cell.lot}/${cell.existing}`, copied_option: best, its_margin: r4(mC[best]!), build_share_base: r4(pBuild(vb)), build_share_with_copy: r4(pBuild([...vb, (mC[best]! / s) / L.build_1_4])) };
  });

  const dupCell = CELLS.findIndex((x) => x.lot === "room" && x.existing === "occupied_pre1950");
  // ---------- C2 (item 4): correlation of revenue and cost across T1's random draws (fourplex, room/pre-1950)
  const revs: number[] = [], costs: number[] = [], Rs: number[] = [];
  for (let i = 0; i < DRAWS; i++) {
    const r = evaluate("fourplex", CELLS[dupCell]!, { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, T1.draws[i]!);
    revs.push(r.components.revenue_noi_per_year!); costs.push(r.components.total_cost!); Rs.push(r.R!);
  }
  const corr = (x: number[], y: number[]) => { const mx = x.reduce((t, v) => t + v, 0) / x.length, my = y.reduce((t, v) => t + v, 0) / y.length;
    let sxy = 0, sxx = 0, syy = 0; for (let i = 0; i < x.length; i++) { sxy += (x[i]! - mx) * (y[i]! - my); sxx += (x[i]! - mx) ** 2; syy += (y[i]! - my) ** 2; } return sxy / Math.sqrt(sxx * syy); };
  const lsd = (x: number[]) => { const l = x.map(Math.log); const m = l.reduce((t, v) => t + v, 0) / l.length; return Math.sqrt(l.reduce((t, v) => t + (v - m) ** 2, 0) / (l.length - 1)); };
  const rho = corr(revs.map(Math.log), costs.map(Math.log));
  const sdRev = lsd(revs), sdCost = lsd(costs);
  const item4 = { draws: DRAWS, corr_log_noi_log_total_cost: r4(rho), sd_log_noi: r4(sdRev), sd_log_cost: r4(sdCost), sd_log_R: r4(lsd(Rs)),
    sd_log_R_if_corr_0_5: r4(Math.sqrt(sdRev ** 2 + sdCost ** 2 - 2 * 0.5 * sdRev * sdCost)) };

  // ---------- C3 (item 2): cash flows
  const vacRoom = CELLS.findIndex((x) => x.lot === "room" && x.existing === "vacant");
  const sfSale = ev[vacRoom]![CHOICE_OPTIONS.indexOf("new_sf")]!;
  const fourplexTear = ev[dupCell]![CHOICE_OPTIONS.indexOf("fourplex")]!;
  const fourplexVac = ev[vacRoom]![CHOICE_OPTIONS.indexOf("fourplex")]!;
  const item2 = { new_sf_for_sale_vacant_room_lot: forSaleCashFlows(sfSale, d, d.months.sf), fourplex_rental_teardown_pre1950_room_lot: rentalCashFlows(fourplexTear, d, d.months.u2_4),
    fourplex_rental_vacant_room_lot: rentalCashFlows(fourplexVac, d, d.months.u2_4),
    owner_commissioned_vacant_room_lot: { R_value_over_cost_minus_1: r4(owner.find((x) => x.cell.lot === "room")!.r.R!), H: 0, note: "not a return per year and no hurdle (options.ts:216-218)" } };

  // ---------- item 10: 2-4 unit options on every cell
  const item10 = CELLS.map((cell, ci) => ({ cell: `${cell.lot}/${cell.existing}`, ...Object.fromEntries((["duplex", "fourplex", "new_sf", "new_sf_rent"] as OptionId[]).map((o) => {
    const r = ev[ci]![CHOICE_OPTIONS.indexOf(o)]!; return [o, r.feasible ? { R: r.R === null ? null : r4(r.R), H: r4(r.H), m: r.m === null ? null : r4(r.m) } : "infeasible"]; })) }));

  // ---------- B. production missing-middle funnel at central values
  const prod = await productionMM(id, C, d, c.cls);

  const optRows = CELLS.map((cell, ci) => ({ cell: `${cell.lot}/${cell.existing}`, lots: Math.round(lotsOf(cell)), deciding_per_year: r2(deciding[ci]!),
    options: CHOICE_OPTIONS.map((o, oi) => { const r = ev[ci]![oi]!; return { option: o, builder: r.builder, feasible: r.feasible, why: r.why, units: r.units,
      components: Object.fromEntries(Object.entries(r.components).map(([k2, v]) => [k2, Math.abs(v) >= 100 ? Math.round(v) : r4(v)])), R: r.R === null ? null : r4(r.R), H: r4(r.H), m: r.m === null ? null : r4(r.m) }; }) }));
  return {
    case: id, state: C.state, county: C.county, data_dir: C.dataDir, origin_year: T1.lastYear, draw: "central (every parameter at its stated central value; fee z = 0)",
    inputs: { county: { ...c.base, feePerUnit: Math.round(fee0) }, density_class: c.cls, households: c.households, treasury_T0: r4(T1.T0), central_draw: d, sources: T1.sources },
    A_t1_t2_chain: {
      eligibility: { sf_detached_lots: sfLots, room_share: r4(room), pre1950_share: r4(pre1950), vacant_lots_per_sf_lot: vRatio, turnover_occupied: tauO, turnover_vacant: tauV,
        deciding_lots_per_year_total: r2(deciding.reduce((t, v) => t + v, 0)) },
      options_by_cell: optRows,
      owner_commissioned_by_vacant_cell: owner.map((x) => ({ cell: `${x.cell.lot}/vacant`, R: r4(x.r.R!), m: x.r.m === null ? null : r4(x.r.m), afford_share: r4(x.r.components.owner_afford_share!), total_cost: Math.round(x.r.components.total_cost!) })),
      choice: { spread_s: s, nest_lambda: lam, subnest_ratio: subR, zoning_status_used: st,
        unknown_as_by_right: { ...byRight, ...caps(byRight) }, unknown_as_relief: { ...relief, ...caps(relief) } },
      caps: { recent_mean_1_4_per_year: r2(recentMean), prior_year_1_4: prior, latent_demand_factor: latent, demand_cap: r2(demandCap), capacity_cap: r2(capacity), vacancy_for_rent_or_sale: r4(vac) },
      recent_bps_units_per_year: recentByType,
      t3b_anchor_central: { targets, owner_capped: r2(ownCap), alpha: Object.fromEntries(Object.entries(anchor.cal.alpha).map(([k2, v]) => [k2, r4(v)])), converged: anchor.cal.converged,
        owner_used: r2(anchor.own), units_at_anchor: Object.fromEntries(Object.entries(atAnchor).map(([k2, v]) => [k2, r2(v)])),
        plus_1pt_treasury_same_constants: { u1: r2(up.u1 + ownUp), u2: r2(up.u2), u34: r2(up.u34) } },
      timing: "T1/T2 compute one steady-state year; timing enters only through T3's Treasury path by year (shown: +1 point on the 10-year Treasury, constants held)",
      substitution: "none in T1/T2: net homes subtract the home a replacement removes (choice.ts netHomes); the shelved layer replaces the baseline rather than adding to it",
    },
    B_production_missing_middle: prod,
    C_checks: { item1_duplicate_option: item1, item2_cash_flows: item2, item4_correlation: item4, item10_margins_2_4: item10 },
  };
}

/** The production missing-middle chain at central values (benchmarks.ts:604-699), for the trace's county. */
async function productionMM(id: CaseId, C: (typeof CASES)[CaseId], d: DrawInputs, cls: "urban" | "suburban" | "rural") {
  void id; void d;
  // parameters: production YAML, then the case's refit overlay (as cli/run.ts --refit does for its listed ids)
  const files = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml"].map((p) => parseYaml(readFileSync(p, "utf8")) as { parameters: { id: string; value: number }[] });
  const val = new Map<string, number>(files.flatMap((f) => f.parameters.map((p) => [p.id, p.value] as [string, number])));
  const replaced: string[] = [];
  if (C.overlay) for (const p of (parseYaml(readFileSync(C.overlay, "utf8")) as { parameters: { id: string; value: number }[] }).parameters) { if (val.has(p.id)) { val.set(p.id, p.value); replaced.push(p.id); } }
  const v = (k: string) => { const x = val.get(k); if (x === undefined) throw new Error(`no parameter ${k}`); return x; };
  const acs = await read<Record<string, unknown>>(C.dataDir, "acs5_housing");
  const permits = dropSealed((await read<Record<string, unknown>>(C.dataDir, "permits_county_annual")).map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }))).rows;
  const lastYear = Math.max(...permits.filter((r) => String(r.geoid).startsWith(C.state)).map((r) => r.year));
  const val1 = (g: string) => { const rs = (permits as Record<string, unknown>[] & { geoid: string; year: number }[]).filter((r) => r.geoid === g && Number(r.year) > lastYear - 5); const u = rs.reduce((t, r) => t + (num(r.units_1) || 0), 0); return u > 0 ? rs.reduce((t, r) => t + (num(r.value_1) || 0), 0) / u : NaN; };
  const A = (g: string) => acs.find((x) => String(x.geoid) === g)!;
  const ref = A("41051"), cty = A(C.county);
  const tr = (await read<{ year: number; ust_10y_pct: number | null; partial_year: boolean }>(C.dataDir, "treasury_yields_annual")).filter((r) => !r.partial_year && r.ust_10y_pct != null).sort((x, y) => Number(x.year) - Number(y.year));
  const T = Number(tr.at(-1)!.ust_10y_pct) / 100;
  const units = Math.min(C.maxUnits, Math.max(2, Math.round(v("mm_units_per_project"))));
  const sigma = v("yield_dispersion"), premium = v("risk_premium_small_builder");
  const ptax = (a: Record<string, unknown>) => num(a.median_real_estate_taxes_usd) / num(a.median_value_usd) - v("ptax_reference_rate");
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const den = (g: string) => num(A(g).housing_units);
  void den;
  // the county fee at z = 0, T1's density class (as the run)
  const feeC = countyFeeDraws(pool, C.county, C.state, cls, Float64Array.of(0))[0]!;
  const yieldOf = (rent: number, scaler: number, value: number, parkingPerUnit: number, fees: number, taxEx: number) => proForma(
    { id: "middle", unitsPerProject: units, netNewUnits: units - 1, sqftPerUnit: 0, parkingSpaces: Math.round(parkingPerUnit * units), needsLand: true, investor: "small_local" },
    { rentPerUnitMonthly: rent * v("mm_rent_to_median_ratio"), hardCostPerSqft: 0, hardCostPerUnit: v("mm_hard_cost_per_unit_portland") * scaler, landCostPerProject: value * v("mm_land_to_median_value") },
    { softCostShare: v("soft_cost_share"), feesPerUnit: fees, costPerParkingSpace: v("parking_cost_per_space"), opexAndVacancyShare: v("opex_vacancy_share"), propertyTaxExcess: Math.max(0, taxEx) },
    { treasury10y: T, riskPremium: premium, constructionRate: T + v("construction_rate_spread"), constructionMonths: v("mm_construction_months"), yieldDispersion: sigma });
  const pfRef = yieldOf(num(ref.median_gross_rent_usd), 1, num(ref.median_value_usd), 0, v("fees_per_unit_portland"), ptax(ref));
  const scaler = val1(C.county) / val1("41051");
  const pfC = yieldOf(num(cty.median_gross_rent_usd), scaler, num(cty.median_value_usd), v("parking_spaces_required_per_unit"), feeC, ptax(cty));
  const anchor = v("mm_share_penciling_portland");
  const anchorNow = shiftForConditions(anchor, T, 0, premium, 1, sigma);
  const pC = pencilAfterCostRatio(anchorNow, pfC.yieldOnCost / pfRef.yieldOnCost, sigma);
  const uptake = Math.min(1, v("mm_portland_rate_per_1000") / 1000 / units / anchor);
  // eligibility and absorption: the production run's own medians for this county (scratch run, same code)
  const runFile = (globalThis as { __runFile?: string }).__runFile;
  let elig: Record<string, number> | null = null;
  if (runFile) {
    const run = JSON.parse(readFileSync(runFile, "utf8")) as Record<string, { counties: Record<string, unknown>[] }> & { eligible_lots: { reference_lot_room: Record<string, number> } };
    const pick = (sec: string) => run[sec]!.counties.find((x) => x.geoid === C.county) as Record<string, { p50: number }>;
    elig = { eligible_lots_p50: pick("eligible_lots").eligible_lots!.p50, lot_room_share_p50: pick("eligible_lots").lot_room_share!.p50, portland_room_share: run.eligible_lots.reference_lot_room.missing_middle_reference_portland!,
      sf_only_share_p50: pick("zoning_single_family_only_share").share!.p50, absorption_p50: pick("demand_absorption").absorption!.p50 };
  }
  const lots = elig ? elig.eligible_lots_p50! * (elig.lot_room_share_p50! / elig.portland_room_share!) * elig.sf_only_share_p50! : NaN;
  const ramp = v("mm_ramp_years"), subst = v("mm_substitution_share"), absorb = elig?.absorption_p50 ?? 1;
  let remaining = lots; const byYear: number[] = [];
  for (let t = 1; t <= 5; t++) { const projects = remaining * pC * absorb * uptake * Math.min(1, t / ramp); remaining -= projects; byYear.push(projects * (units - 1) * (1 - subst)); }
  const net5 = byYear.reduce((t, x) => t + x, 0);
  // the Portland reference's own absorption (item 9): central demand parameters on its ACS vacancy and QCEW/LAUS growth
  const qcew = await read<{ geoid: string; year: number; employment: number | null }>(C.dataDir, "qcew_county_annual");
  const laus = await read<{ geoid: string; year: number; labor_force: number | null }>(C.dataDir, "laus_county_annual");
  const jTo = Math.max(...qcew.filter((r) => String(r.geoid) === "41051" && r.employment != null).map((r) => Number(r.year))), jFrom = jTo - 5;
  const e = (g: string, y: number) => num(qcew.find((r) => String(r.geoid) === g && Number(r.year) === y)?.employment);
  const l = (g: string, y: number) => num(laus.find((r) => String(r.geoid) === g && Number(r.year) === y)?.labor_force);
  const absOf = (g: string) => { const a = A(g); const avail = num(a.vacant_for_rent) + num(a.vacant_for_sale);
    const inp = { availableVacancy: avail / (num(a.occupied) + avail), jobGrowth: (e(g, jTo) / e(g, jFrom)) ** (1 / 5) - 1, laborForceGrowth: (l(g, jTo) / l(g, jFrom)) ** (1 / 5) - 1 };
    return { ...Object.fromEntries(Object.entries(inp).map(([k2, x]) => [k2, r4(x)])), absorption: r4(absorption(inp, { healthyVacancy: v("demand_healthy_vacancy"), vacancyResponse: v("demand_vacancy_response"), jobDeclineResponse: v("demand_job_decline_response"), laborForceDeclineResponse: v("demand_labour_force_decline_response"), floor: v("demand_absorption_floor") })) }; };
  return {
    note: "central-value re-evaluation of runMissingMiddleBenchmark (model/src/benchmarks.ts:604-699) with the model's own proForma; hazard cost multipliers and extra insurance are left at 1 and 0 (a labeled simplification); eligibility, single-family-only share and absorption are the production run's own county medians",
    overlay_ids_replaced: replaced, treasury: r4(T), units_per_project: units,
    reference_portland: { rent: num(ref.median_gross_rent_usd), value: num(ref.median_value_usd), valuation_1_unit: Math.round(val1("41051")), yield_on_cost: r4(pfRef.yieldOnCost), total_cost: Math.round(pfRef.totalCost), noi: Math.round(pfRef.noi) },
    county: { rent: num(cty.median_gross_rent_usd), value: num(cty.median_value_usd), valuation_1_unit: Math.round(val1(C.county)), cost_scaler_vs_portland: r4(scaler), fee_per_unit: Math.round(feeC),
      pro_forma: Object.fromEntries(Object.entries(pfC).map(([k2, x]) => [k2, Math.abs(x) >= 100 ? Math.round(x) : r4(x)])) },
    required_return: r4(T + premium), anchor_share_penciling_portland: anchor, p_pencil_county: r4(pC), uptake_per_penciling_lot_per_year: r4(uptake),
    eligibility: elig, lots_in_base: Math.round(lots), absorption_used: absorb, ramp_years: ramp, substitution: subst, capacity_limiter: 1,
    net_homes_by_year: byYear.map(r2), net_homes_five_year: r2(net5), gross_units_five_year_new_buildings: r2(units > 1 ? (net5 * units) / ((units - 1) * (1 - subst)) : 0),
    item9_reference_absorption: { portland_41051: absOf("41051"), county: absOf(C.county), note: "the borrowed Portland rate is not divided by Portland's own absorption before the county's absorption multiplies it" },
  };
}

/** Item 10 across every PA county with 2-4 unit permits in the last three years: best 2-4 margin over cells, central draw. */
async function realityPA() {
  const T1 = await loadT1Inputs({ state: "42", draws: DRAWS, seed: SEED, shift: 0, dataDir: "data/processed", landFile: LAND_FILE, excludeFromState: lockedDemand });
  const d = centralDraw(T1.fixed, T1.T0);
  const pool = JSON.parse(readFileSync("assumptions/fees_pooled.json", "utf8")) as FeePool;
  const rows: { geoid: string; drivers_best_2_4_margin: Record<string, number>; share_of_draws_some_2_4_clears: number; best_2_4_margin_central: number | null; [k: string]: unknown }[] = [];
  for (const c of T1.counties) {
    if (lockedDemand.has(c.geoid)) continue;
    const cr = T1.recent.filter((r) => r.geoid === c.geoid);
    const crR = cr as unknown as Record<string, unknown>[]; const u2 = crR.reduce((t, r) => t + (num(r.units_2) || 0), 0), u34 = crR.reduce((t, r) => t + (num(r.units_34) || 0), 0);
    if (u2 + u34 <= 0) continue;
    const fee0 = countyFeeDraws(pool, c.geoid, "42", c.cls, Float64Array.of(0))[0]!;
    const cin = { ...c.base, feePerUnit: fee0 } as CountyInputs;
    let best = { m: -Infinity, option: "", cell: "" };
    const perDraw = T1.draws.map((dd, i) => { const ci = { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs;
      return CELLS.some((cell) => (["duplex", "fourplex"] as OptionId[]).some((o) => (evaluate(o, cell, ci, dd).m ?? -1) > 0)); });
    for (const cell of CELLS) for (const o of ["duplex", "fourplex"] as OptionId[]) { const r = evaluate(o, cell, cin, d); if (r.m !== null && r.m > best.m) best = { m: r.m, option: o, cell: `${cell.lot}/${cell.existing}` }; }
    // drivers at the best cell for the fourplex: R's parts against H
    const vr = evaluate("fourplex", { lot: "room", existing: "vacant" }, cin, d);
    const k = vr.components;
    // drivers: the best 2-4 margin over cells when one input moves (illustrative moves, not estimates)
    const bestWith = (cc: CountyInputs, dd: DrawInputs) => Math.max(...CELLS.flatMap((cell) => (["duplex", "fourplex"] as OptionId[]).map((o) => evaluate(o, cell, cc, dd).m ?? -9)));
    const pMin = { ...d, premium: { ...d.premium, u2_4: 0.03 } };
    const drivers = {
      base: r4(bestWith(cin, d)),
      rent_x1_5: r4(bestWith({ ...cin, medianRent: cin.medianRent * 1.5 }, d)),
      premium_at_range_min_3pct: r4(bestWith(cin, pMin)),
      no_parking_no_fees: r4(bestWith({ ...cin, feePerUnit: 0 }, { ...d, parkingPerUnit: 0 })),
      hard_cost_x0_85: r4(bestWith(cin, { ...d, hardVsValuation: 0.85 })),
      rent_x1_5_and_premium_min: r4(bestWith({ ...cin, medianRent: cin.medianRent * 1.5 }, pMin)),
      rent_x2: r4(bestWith({ ...cin, medianRent: cin.medianRent * 2 }, d)),
    };
    rows.push({ geoid: c.geoid, drivers_best_2_4_margin: drivers, units_2_last3: u2, units_34_last3: u34, rent: c.base.medianRent, hard_u2: Math.round(c.base.hardPerUnit.u2), hard_u34: Math.round(c.base.hardPerUnit.u34), fee: Math.round(fee0),
      best_2_4_margin_central: best.m === -Infinity ? null : r4(best.m), best_at: `${best.option} ${best.cell}`, share_of_draws_some_2_4_clears: r4(perDraw.filter(Boolean).length / DRAWS),
      fourplex_vacant_room: { R: r4(vr.R!), H: r4(vr.H), noi: Math.round(k.revenue_noi_per_year!), total_cost: Math.round(k.total_cost!), hard: Math.round(k.hard_cost!), land: Math.round(k.land_or_acquisition!), parking: Math.round(k.parking!), soft: Math.round(k.soft_cost!), fees: Math.round(k.fees!), financing: Math.round(k.approval_carrying! + k.construction_financing!),
        rent_needed_to_clear_H_per_unit_month: Math.round((vr.H * k.total_cost!) / ((1 - d.opexShare) * 12 * 4)) } });
  }
  return { draw: "central and T1's 400 random draws", treasury: T1.T0, counties: rows,
    summary: { counties_with_2_4_permits: rows.length, cleared_at_central: rows.filter((r) => (r.best_2_4_margin_central ?? -1) > 0).length,
      cleared_in_half_of_draws: rows.filter((r) => r.share_of_draws_some_2_4_clears >= 0.5).length, cleared_in_any_draw: rows.filter((r) => r.share_of_draws_some_2_4_clears > 0).length,
      counties_clearing_when_one_input_moves: Object.fromEntries(Object.keys(rows[0]!.drivers_best_2_4_margin).map((k) => [k, rows.filter((r) => (r.drivers_best_2_4_margin as Record<string, number>)[k]! > 0).length])) } };
}

async function main(): Promise<void> {
  const id = values.case ?? "";
  let out: unknown;
  if (id === "reality-pa") out = await realityPA();
  else if (id in CASES) {
    const runs: Record<string, string | undefined> = { allegheny: process.env.TRACE_RUN_42, dauphin: process.env.TRACE_RUN_42, mpls: process.env.TRACE_RUN_27, austin: process.env.TRACE_RUN_48 };
    (globalThis as { __runFile?: string }).__runFile = runs[id];
    out = await tracePA_or_retro(id as CaseId);
  } else throw new Error("--case allegheny|dauphin|mpls|austin|reality-pa");
  const txt = JSON.stringify(out, null, 1) + "\n";
  if (values.out) writeFileSync(values.out, txt); else process.stdout.write(txt);
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.stack : e); process.exit(1); });
