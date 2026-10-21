/**
 * Turbocharger T2 runner (D-240), first slice: Paul's three zoning categories, the nested choice with its spread, and the
 * three capacity limits, on top of T1's option economics. Diagnostic only: nothing is adopted, nothing is scored, nothing
 * is read by production, goldens are untouched (docs/TURBO-T0-DESIGN.md §1, §5, §7, §8; docs/TURBO-BUILD.md §4).
 *
 * What:   For each county, lot cell and draw: the lots that come up for decision (ACS single-family detached homes, the
 *         validated lot-count model's central value; lot-room share from the validated lot-room model; pre-1950 share from
 *         ACS year built; vacant lots and yearly turnover by labeled judgment), the nested-logit shares over the options
 *         in the choice set (T1 margins, spread s, nest scale λ), homes by BPS structure type, the owner-commissioned
 *         channel (T1's capped quantity, limited to vacant lots offered and not built on), then the demand cap and the
 *         measured builder-capacity cap. Zoning: turbo/assumptions/t2_zoning_status.json; unknown status is run both ways.
 * Integrity: masked states are refused before anything is read; sealed county-years, the locked demand counties and the
 *         masked states are dropped from the capacity fit; the comparison with recent BPS mix is descriptive, not a score.
 * Output: outputs/turbo/t2_<fips>.json (by county, git-ignored) and validation/turbo/t2_slice_<fips>.json (summary).
 * Usage:  node cli/turbo-t2.ts --state 42 [--draws 400]
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { drawParameters, get, quantile, roomShareCentral } from "../model/index.ts";
import { isMasked, maskedStates } from "./no-inspection.ts";
import { dropSealed } from "./sealed.ts";
import { CELLS, evaluate, type Cell, type CountyInputs, type OptionId } from "../turbo/src/options.ts";
import { BPS_TYPE, CHOICE_OPTIONS, FLEX, allowedSets, capScale, categoryOfStatus, fixedCategory, growthQuantiles, inChoiceShare, nestedShares, netHomes,
  type Flex, type Status, type ZoningCase } from "../turbo/src/choice.ts";
import { loadT1Inputs, num, ownerHomesForCounty, ownerWantDraws, read, yamlFile } from "../turbo/src/t1-inputs.ts";

const { values } = parseArgs({ options: { state: { type: "string" }, draws: { type: "string", default: "400" }, seed: { type: "string", default: "20261020" },
  "treasury-shift": { type: "string", default: "0" }, "land-file": { type: "string", default: "data/frozen/fhfa_land/fhfa_land_county.parquet" }, "data-dir": { type: "string", default: "data/processed" } } });
const STATE = values.state ?? "";
if (!/^\d{2}$/.test(STATE)) throw new Error("--state <2-digit FIPS>");
if (isMasked(STATE)) throw new Error(`state ${STATE} is under the no-inspection rule (D-157): T2 is not run for it`);
const DRAWS = Number(values.draws), SEED = Number(values.seed), SHIFT = Number(values["treasury-shift"]);
const DATA = values["data-dir"]!, LAND_FILE = values["land-file"]!;
const CASES: ZoningCase[] = ["unknown_as_relief", "unknown_as_by_right"];
const TYPES = ["u1", "u2", "u34", "u5p", "adu"] as const;
type BType = (typeof TYPES)[number];
const SIZE = (prior: number) => (prior < 50 ? "under_50" : prior < 500 ? "50_499" : "500_plus"); // prior-year 1-4 unit permits
const MIN_PRIOR = 10;

async function main(): Promise<void> {
  const T1 = await loadT1Inputs({ state: STATE, draws: DRAWS, seed: SEED, shift: SHIFT, dataDir: DATA, landFile: LAND_FILE });
  const { g, counties, draws, recent, lastYear, acs, area } = T1;
  const t2 = yamlFile("turbo/assumptions/t2_judgment.yaml");
  const t2Ids = t2.parameters.filter((p) => p.distribution?.type !== "fixed").map((p) => p.id);
  const P2 = drawParameters([t2], t2Ids, DRAWS, SEED + 2); // its own stream: T1's draws are unchanged
  const fixed2 = (id: string) => t2.parameters.find((p) => p.id === id)!.value;
  const s = get(P2, "t2_choice_spread"), lam = get(P2, "t2_nest_lambda"), subR = get(P2, "t2_subnest_lambda_ratio"), tauO = get(P2, "t2_turnover_occupied"), tauV = get(P2, "t2_turnover_vacant");
  const vRatio = get(P2, "t2_vacant_lots_per_sf_lot"), Ltight = get(P2, "t2_latent_demand_tight"), Lloose = get(P2, "t2_latent_demand_loose");
  const TIGHT = fixed2("t2_tight_vacancy_rate"), PCT = fixed2("t2_capacity_percentile");

  // --- builder capacity: growth quantiles of 1-4 unit permits, BPS 2000-2021, sealed / locked / masked rows out (memo §7)
  const masked = new Set(maskedStates().map((m) => m.fips));
  const lockedDemand = new Set((JSON.parse(readFileSync("validation/locked_test_set.json", "utf8")) as { locked: Record<string, string[]> }).locked.demand ?? []);
  const u14 = (r: Record<string, unknown>) => (num(r.units_1) || 0) + (num(r.units_2) || 0) + (num(r.units_34) || 0);
  const all = (await read<Record<string, unknown>>(DATA, "permits_county_annual")).map((r) => ({ ...r, geoid: String(r.geoid), year: Number(r.year) }))
    .filter((r) => !masked.has(r.geoid.slice(0, 2)) && !lockedDemand.has(r.geoid) && r.year >= 2000 && r.year <= 2021);
  const fitRows = dropSealed(all).rows.map((r) => ({ geoid: r.geoid, year: r.year, u: u14(r) }));
  const growth = growthQuantiles(fitRows, SIZE, PCT, MIN_PRIOR);

  // --- zoning status
  const zs = JSON.parse(readFileSync("turbo/assumptions/t2_zoning_status.json", "utf8")) as { default: Record<string, string>; states: Record<string, Record<string, string>> };
  const st = { ...zs.default, ...(zs.states[STATE] ?? {}) };
  const tracker = Object.values(st).includes("tracker")
    ? JSON.parse(readFileSync(`assumptions/local_implementation/${STATE}.json`, "utf8")) as { municipalities: { county: string; sf_detached: number; adu: { status: Status }; duplex: { status: Status } }[]; county_sf_detached: Record<string, number> }
    : null;
  const mixFor = (geoid: string, f: Flex): { cat3: number; cat2: number; unknown: number } => {
    const v = st[f];
    if (v === "tracker") {
      const munis = tracker!.municipalities.filter((m) => m.county === geoid);
      const total = tracker!.county_sf_detached[geoid];
      if (!(total! > 0)) throw new Error(`${geoid}: no single-family count in the tracker`);
      const mix = { cat3: 0, cat2: 0, unknown: 0 };
      for (const m of munis) {
        const c = categoryOfStatus((m as unknown as Record<string, { status: Status }>)[f]!.status);
        if (c === 3) mix.cat3 += m.sf_detached; else if (c === 2) mix.cat2 += m.sf_detached; else mix.unknown += m.sf_detached;
      }
      mix.unknown += Math.max(0, total! - munis.reduce((a, m) => a + m.sf_detached, 0)); // untracked homes
      return mix;
    }
    const c = categoryOfStatus(v as Status);
    return c === 3 ? { cat3: 1, cat2: 0, unknown: 0 } : c === 2 ? { cat3: 0, cat2: 1, unknown: 0 } : { cat3: 0, cat2: 0, unknown: 1 };
  };

  // --- lot model inputs
  const lotRoom = (JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8")) as { lot_room: { coefficients: number[] } }).lot_room.coefficients;
  const rc = [...lotRoom, 0, 0].slice(0, 3) as [number, number, number];
  const acsBy = new Map(acs.map((a) => [String(a.geoid), a]));
  const want = ownerWantDraws(g, STATE);

  const zero = () => Object.fromEntries(TYPES.map((t) => [t, new Float64Array(DRAWS)])) as Record<BType, Float64Array>;
  const stateBy = Object.fromEntries(CASES.map((zc) => [zc, { gross: zero(), net: new Float64Array(DRAWS), owner: new Float64Array(DRAWS),
    uncapped: new Float64Array(DRAWS), demandBinds: 0, capacityBinds: 0, ownerLotBinds: 0, cat2Lots: Object.fromEntries(FLEX.map((f) => [f, 0])) as Record<Flex, number>, outLots: Object.fromEntries(FLEX.map((f) => [f, 0])) as Record<Flex, number> }]));
  const countyOut: Record<string, unknown>[] = [];
  let sfLotsState = 0;

  for (const c of counties) {
    const a = acsBy.get(c.geoid)!;
    const sfLots = num(a.units_1_detached), yb = num(a.year_built_total);
    if (!(sfLots > 0) || !(yb > 0)) continue;
    sfLotsState += sfLots;
    const pre1940 = num(a.built_1939_earlier) / yb, pre1950 = (num(a.built_1939_earlier) + num(a.built_1940_1949)) / yb;
    const room = roomShareCentral(num(a.housing_units) / (area.get(c.geoid) ?? NaN), pre1940, rc);
    const vac = (num(a.vacant_for_rent) + num(a.vacant_for_sale)) / (num(a.occupied) + num(a.vacant_for_rent) + num(a.vacant_for_sale));
    const L = vac < TIGHT ? Ltight : Lloose;
    const cr = recent.filter((r) => r.geoid === c.geoid);
    const recentMean = cr.reduce((t, r) => t + u14(r), 0) / 3; // missing (sealed) years count as zero: a conservative cap
    const lastRow = cr.find((r) => r.year === lastYear);
    const prior = lastRow ? u14(lastRow) : recentMean;
    const gq = growth[SIZE(Math.max(prior, MIN_PRIOR))]!.q;
    const capacity = Math.max(prior, MIN_PRIOR) * (1 + gq);
    const lotsOf = (cell: Cell, d: number) => (cell.lot === "room" ? room : 1 - room) * (cell.existing === "vacant" ? sfLots * vRatio[d]!
      : sfLots * (cell.existing === "occupied_pre1950" ? pre1950 : 1 - pre1950));
    // T1 margins and units per cell, option and draw (null: infeasible or no margin)
    const ev = CELLS.map((cell) => CHOICE_OPTIONS.map((o) => draws.map((d, i) => evaluate(o, cell, { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, d))));
    const { homes: ownerRaw } = ownerHomesForCounty(c, draws, want);
    const cty: Record<string, unknown> = { geoid: c.geoid, sf_lots: sfLots, lot_room_share: +room.toFixed(3), pre1950_share: +pre1950.toFixed(3), vacancy_for_rent_or_sale: +vac.toFixed(4),
      recent_mean_1_4_permits: +recentMean.toFixed(1), prior_year_1_4_permits: prior, capacity_cap: Math.round(capacity) };
    for (const zc of CASES) {
      const share = Object.fromEntries(FLEX.map((f) => [f, inChoiceShare(mixFor(c.geoid, f), zc)])) as Record<Flex, number>;
      for (const f of FLEX) { const m = mixFor(c.geoid, f); stateBy[zc]!.cat2Lots[f] += sfLots * m.cat2 / (m.cat3 + m.cat2 + m.unknown); stateBy[zc]!.outLots[f] += sfLots * (1 - share[f]); }
      const sets = allowedSets(share);
      const S = stateBy[zc]!;
      const cGross = zero();
      for (let d = 0; d < DRAWS; d++) {
        const gross: Record<BType, number> = { u1: 0, u2: 0, u34: 0, u5p: 0, adu: 0 };
        let net = 0, vacantFree = 0;
        CELLS.forEach((cell, ci) => {
          const deciding = lotsOf(cell, d) * (cell.existing === "vacant" ? tauV[d]! : tauO[d]!);
          const margins: Partial<Record<OptionId, number | null>> = {};
          CHOICE_OPTIONS.forEach((o, oi) => { const r = ev[ci]![oi]![d]!; margins[o] = r.feasible ? r.m : null; });
          for (const set of sets) {
            const P = nestedShares(margins, (o) => set.allowed.has(o), s[d]!, { keep: lam[d]!, build: lam[d]!, build_1_4: lam[d]! * subR[d]!, build_5p: lam[d]! * subR[d]! });
            for (const [o, p] of Object.entries(P) as [OptionId, number][]) {
              const units = ev[ci]![CHOICE_OPTIONS.indexOf(o)]![d]!.units, t = BPS_TYPE[o];
              const lotsPer = o === "units_5_19" || o === "units_20p" ? Math.max(1, Math.round(o === "units_5_19" ? draws[d]!.lots5_19 : draws[d]!.lots20p)) : 1; // as evaluate assembles lots
              const projects = (set.w * deciding * p) / lotsPer;
              if (t) gross[t] += projects * units;
              net += projects * netHomes(o, cell, units);
              if (cell.existing === "vacant" && o === "do_nothing") vacantFree += set.w * deciding * p;
            }
          }
        });
        if (gross.u5p !== 0) throw new Error(`${c.geoid}: 5+ units chosen on a single-family lot (category 1)`);
        const owner = Math.min(ownerRaw[d]!, vacantFree);
        if (ownerRaw[d]! > vacantFree) S.ownerLotBinds++;
        gross.u1 += owner; net += owner;
        const total = TYPES.reduce((t, k) => t + gross[k], 0);
        const demandCap = recentMean * L[d]!;
        const k = capScale(total, Math.min(demandCap, capacity));
        if (k < 1) { if (demandCap <= capacity) S.demandBinds++; else S.capacityBinds++; }
        S.uncapped[d]! += total;
        for (const t of TYPES) { S.gross[t][d]! += gross[t] * k; cGross[t][d] = gross[t] * k; }
        S.net[d]! += net * k; S.owner[d]! += owner * k;
      }
      cty[zc] = Object.fromEntries(TYPES.map((t) => [t, q([...cGross[t]])]));
    }
    countyOut.push(cty);
  }

  // --- summary
  const nCountyDraws = countyOut.length * DRAWS;
  const bpsRecent = Object.fromEntries((["1", "2", "34", "5p"] as const).map((t) => [`u${t === "1" ? "1" : t}`, Math.round(recent.reduce((a, r) => a + (num((r as Record<string, unknown>)[`units_${t}`]) || 0), 0) / 3)]));
  const acsNew = acs.reduce((t, a) => t + (num(a.built_2020_later) || 0), 0), acsHu = acs.reduce((t, a) => t + (num(a.housing_units) || 0), 0);
  const byCase = Object.fromEntries(CASES.map((zc) => {
    const S = stateBy[zc]!;
    const totals = Float64Array.from({ length: DRAWS }, (_, d) => TYPES.reduce((t, k) => t + S.gross[k][d]!, 0));
    return [zc, { permits_by_bps_type_per_year: Object.fromEntries(TYPES.map((t) => [t, q([...S.gross[t]])])), total_per_year: q([...totals]),
      net_homes_added_per_year: q([...S.net]), owner_commissioned_after_lot_limit: q([...S.owner]), before_caps_per_year: q([...S.uncapped]),
      share_of_county_draws_demand_cap_binds: +(S.demandBinds / nCountyDraws).toFixed(3), share_of_county_draws_capacity_cap_binds: +(S.capacityBinds / nCountyDraws).toFixed(3),
      share_of_county_draws_owner_lot_limit_binds: +(S.ownerLotBinds / nCountyDraws).toFixed(3),
      category_2_without_odds_share_of_sf_lots: Object.fromEntries(FLEX.map((f) => [f, +(S.cat2Lots[f] / sfLotsState).toFixed(4)])),
      out_of_choice_set_share_of_sf_lots: Object.fromEntries(FLEX.map((f) => [f, +(S.outLots[f] / sfLotsState).toFixed(4)])),
      out_of_choice_set_note: "recorded category 2 plus, at the unknown-as-relief end, every lot of unknown status: the gap that relief odds from evidence would fill" }];
  }));
  const meta = { decision: "D-240", phase: "T2 first slice: zoning categories, nested choice, capacity (diagnostic; not adopted, not scored, not read by production)",
    rules_at_origin: T1.rules, // P3 (D-248): rules in force at the origin; metadata only, no number reads it
    state_fips: STATE, draws: DRAWS, seed: SEED, t2_seed: SEED + 2, counties: countyOut.length, permit_years: [lastYear - 2, lastYear],
    zoning: { rule: "Paul's three categories (docs/TURBO-T0-DESIGN.md §5): 1 forbidden, zero odds; 2 relief path, odds from evidence only (none found, so out of the choice set and reported); 3 by right",
      fixed: Object.fromEntries(CHOICE_OPTIONS.map((o) => [o, fixedCategory(o) ?? "varies by place (turbo/assumptions/t2_zoning_status.json)"])),
      status_used: st, cases: { unknown_as_relief: "unknown status treated as category 2 (out of the choice set): the low end", unknown_as_by_right: "unknown status treated as category 3: the high end" },
      independence_note: "ADU, lot split, duplex and fourplex statuses are combined as independent across products within a county (a labeled simplification)" },
    choice: { rule: "three-level nested logit over T1 margins (memo §1(c)): keep {do nothing, rehab} vs build, build split into 1-4 and 5+ nests; V = m / s; λ_keep = λ_build = t2_nest_lambda, the 1-4 and 5+ nests at t2_nest_lambda × t2_subnest_lambda_ratio; options with no margin (R ≤ 0), infeasible on the cell, or out of the choice set get zero share; owner-commissioned homes are T1's capped quantity, outside the choice",
      parameters: "turbo/assumptions/t2_judgment.yaml (provisional labeled judgment; T3 fits s and λ on pre-2022 BPS mix)" },
    lots: { sf_lots: "ACS single-family detached homes (the validated lot-count model's central value; validation/eligible_lots_validation.json)", lot_room: "lot-room model (density, pre-1940 share), central value",
      pre1950: "ACS year built: built 1949 or earlier ÷ total", vacant_lots: "t2_vacant_lots_per_sf_lot × single-family lots (judgment)",
      deciding: "lots × yearly turnover (t2_turnover_occupied / t2_turnover_vacant, judgment pending P11)",
      inventory: "a cell's chosen builds come from its deciding lots, so they cannot exceed its lots; owner-commissioned homes use vacant lots offered and not built on, pooled over the two vacant cells (a county quantity)", shares_basis: "zoning shares are weighted by single-family homes and applied to vacant lots too; the pre-1950 share is over all homes (labeled; T3)" },
    caps: { demand: "recent three-year mean 1-4 unit permits × t2_latent_demand_tight (vacancy for rent or sale < t2_tight_vacancy_rate) or × t2_latent_demand_loose (D-216; judgment pending P10)",
      capacity: `max(prior-year 1-4 unit permits, ${MIN_PRIOR}) × (1 + the ${PCT} quantile of year-over-year growth for its size class), BPS 2000-2021, prior year at least ${MIN_PRIOR} units, sealed county-years, the locked demand counties and the masked states dropped`,
      capacity_growth_by_size_class: Object.fromEntries(Object.entries(growth).map(([k, v]) => [k, { growth: +v.q.toFixed(3), county_years: v.n }])),
      apply: "per county and draw: when total permits exceed the smaller cap, every type is scaled down in proportion (no reallocation); ADUs count toward the caps",
      product_capacity: "one capacity for every product until Paul answers P9", base_note: "the memo (§7) names total permits; 1-4 unit permits are used because the layer builds only on single-family lots and BPS 5+ permits come from other land (recorded deviation, D-240)" },
    beside_bps_recent_mix_not_a_score: { bps_units_per_year_mean_of_last_three_years: bpsRecent, note: "BPS 5+ units are built on land outside this layer's single-family lots; the layer creates no 5+ units on single-family lots in any draw (checked per county and draw). BPS does not report ADUs separately." },
    turnover_cross_check_not_fitted: { acs_homes_built_2020_or_later_per_existing_home: +(acsNew / Math.max(1, acsHu)).toFixed(4), note: "ACS 2020-2024: about four and a half years of building over the stock; a reference for P11, not a fit" },
    not_in_t2_first_slice: ["category-2 relief odds (no evidence found yet)", "objective rezoning markers for 5+ (licensed parcel data, D-042)", "the NH owner-occupancy limit on rental ADUs",
      "county option constants anchored to each county's own mix (memo §8; T3)", "the lot-count and lot-room models' error spread (central values used)", "product-specific capacity (P9)"] };
  mkdirSync("outputs/turbo", { recursive: true });
  writeFileSync(`outputs/turbo/t2_${STATE}.json`, JSON.stringify({ ...meta, by_county: countyOut }, null, 1) + "\n");
  mkdirSync("validation/turbo", { recursive: true });
  writeFileSync(`validation/turbo/t2_slice_${STATE}.json`, JSON.stringify({ ...meta, by_zoning_case: byCase }, null, 1) + "\n");
  console.log(`T2 ${STATE}: ${countyOut.length} counties, ${DRAWS} draws -> validation/turbo/t2_slice_${STATE}.json`);
  console.log(`  BPS recent mean: ${JSON.stringify(bpsRecent)}`);
  for (const zc of CASES) console.log(`  ${zc}: ${JSON.stringify(byCase[zc])}`);
}

const q = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b);
  return s.length ? { p10: Math.round(quantile(s, 0.1)), p50: Math.round(quantile(s, 0.5)), p90: Math.round(quantile(s, 0.9)) } : null; };

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
