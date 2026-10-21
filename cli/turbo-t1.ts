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

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { quantile } from "../model/index.ts";
import { isMasked } from "./no-inspection.ts";
import { CELLS, OPTIONS, POOLS, evaluate, type CountyInputs, type OptionId } from "../turbo/src/options.ts";
import { REGION_OF, loadT1Inputs, med, ownerHomesForCounty, ownerWantDraws } from "../turbo/src/t1-inputs.ts";

const { values } = parseArgs({ options: { state: { type: "string" }, draws: { type: "string", default: "400" }, seed: { type: "string", default: "20261020" },
  "treasury-shift": { type: "string", default: "0" }, "land-file": { type: "string", default: "data/frozen/fhfa_land/fhfa_land_county.parquet" }, "data-dir": { type: "string", default: "data/processed" } } });
const STATE = values.state ?? "";
if (!/^\d{2}$/.test(STATE)) throw new Error("--state <2-digit FIPS>");
if (isMasked(STATE)) throw new Error(`state ${STATE} is under the no-inspection rule (D-157): T1 is not run for it`);
const DRAWS = Number(values.draws), SEED = Number(values.seed), SHIFT = Number(values["treasury-shift"]);
const DATA = values["data-dir"]!, LAND_FILE = values["land-file"]!;

async function main(): Promise<void> {
  const { g, lastYear, T0, sources, counties, draws, rules } = await loadT1Inputs({ state: STATE, draws: DRAWS, seed: SEED, shift: SHIFT, dataDir: DATA, landFile: LAND_FILE });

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
  const want = ownerWantDraws(g, STATE); // turbo/src/t1-inputs.ts
  const stateDraws = new Float64Array(DRAWS);
  const ownerCounty = counties.map((c) => {
    const { homes, beats } = ownerHomesForCounty(c, draws, want);
    homes.forEach((v, i) => { stateDraws[i]! += v; });
    return { geoid: c.geoid, households: c.households, share_of_draws_value_beats_cost: +(beats.filter(Boolean).length / beats.length).toFixed(3),
      owner_homes_per_year: q([...homes]) };
  });
  const ownerBuild = ownerCells.filter((r) => p50num(r) > 0).length;
  const split = (JSON.parse(readFileSync("validation/turbo/builder_split.json", "utf8")) as { regions: Record<string, Record<string, Record<string, number>>> }).regions;
  const region = REGION_OF[STATE];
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
    rules_at_origin: rules, // P3 (D-248): recorded, not read by any number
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
