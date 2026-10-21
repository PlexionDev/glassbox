/**
 * Turbocharger T4 runner (docs/TURBO-BUILD.md §6): gap tables per county and lot type, and the missing-middle (fourplex)
 * waterfall with what closes it, on the adopted T1 option economics and T2 zoning categories only. Explanation only:
 * nothing is adopted, nothing is read by production, goldens are untouched.
 *
 * The developer-choice step is not applied: T3 (E-174) and T3b (E-178) failed and the nested-logit shares are shelved
 * (docs/TURBO-T3-DIAGNOSIS.md). The winner is the memo's best-option diagnostic (docs/TURBO-T0-DESIGN.md §1(a)).
 * Not wired into the briefs or the app: TURBO-BUILD §6 asks for that, and it waits for Paul's decision because the layer
 * is shelved and not wired into production (E-178).
 *
 * What:   For each county, lot cell and draw (the same draws as T1 and T2, turbo/src/t1-inputs.ts): each option's R, H and
 *         m and the winner (turbo/src/gap.ts); the fourplex's gap to its best alternative split by cause; and each lever's
 *         change to that gap. Draw-level contributions sum to the gap; their means are reported, so they sum too.
 * Integrity: masked states are refused before anything is read; sealed county-years are dropped by the shared loader;
 *         the locked test set is not read.
 * Output: outputs/turbo/t4_<fips>.json (full gap tables by county, git-ignored) and validation/turbo/t4_slice_<fips>.json.
 * Usage:  node cli/turbo-t4.ts --state 42 [--draws 400]
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { quantile } from "../model/index.ts";
import { isMasked } from "./no-inspection.ts";
import { CELLS, type Cell, type CountyInputs, type OptionId } from "../turbo/src/options.ts";
import { CHOICE_OPTIONS } from "../turbo/src/choice.ts";
import { BY_RIGHT_EVERYWHERE, CAUSES, LEVERS, NOT_FORBIDDEN, fourplexWaterfall, gapAfter, gapRows, winner, type Cause, type Lever } from "../turbo/src/gap.ts";
import { loadT1Inputs } from "../turbo/src/t1-inputs.ts";

const { values } = parseArgs({ options: { state: { type: "string" }, draws: { type: "string", default: "400" }, seed: { type: "string", default: "20261020" },
  "treasury-shift": { type: "string", default: "0" }, "land-file": { type: "string", default: "data/frozen/fhfa_land/fhfa_land_county.parquet" }, "data-dir": { type: "string", default: "data/processed" } } });
const STATE = values.state ?? "";
if (!/^\d{2}$/.test(STATE)) throw new Error("--state <2-digit FIPS>");
if (isMasked(STATE)) throw new Error(`state ${STATE} is under the no-inspection rule (D-157): T4 is not run for it`);
const DRAWS = Number(values.draws), SEED = Number(values.seed), SHIFT = Number(values["treasury-shift"]);
const STATE_NAME: Record<string, string> = { "42": "Pennsylvania", "33": "New Hampshire" };
const ALL = "all_four_levers";
const cellKey = (c: Cell) => `${c.lot}_${c.existing}`;
const CELL_PLAIN: Record<string, string> = { small_vacant: "a vacant lot under 5,000 sq ft", small_occupied_pre1950: "a lot under 5,000 sq ft with a pre-1950 home",
  small_occupied_later: "a lot under 5,000 sq ft with a newer home", room_vacant: "a vacant lot of 5,000 sq ft or more", room_occupied_pre1950: "a lot of 5,000 sq ft or more with a pre-1950 home",
  room_occupied_later: "a lot of 5,000 sq ft or more with a newer home" };
const OPTION_PLAIN: Record<string, string> = { do_nothing: "doing nothing", rehab: "fixing up the existing home", new_sf: "a new house for sale", new_sf_rent: "a new house for rent",
  adu: "an ADU", lot_split: "a lot split", duplex: "a duplex", fourplex: "a fourplex" };
const CAUSE_PLAIN: Record<Cause, string> = { exit_premium: "the required return for a small apartment building against a rented house (thin comps, exit)", code_cost_jump: "the cost per home against a duplex's (building-code step and home size)",
  per_unit_fees: "fees charged per home", parking: "required parking", approval_risk: "approval risk (no extra cost in this model)", financing_time: "longer construction financing",
  remainder: "rent per home against the remaining cost and land per home (the remainder)" };

const r4 = (x: number) => +x.toFixed(4);
const q3 = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b);
  return s.length ? { p10: r4(quantile(s, 0.1)), p50: r4(quantile(s, 0.5)), p90: r4(quantile(s, 0.9)) } : null; };
const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN);
const shares = (xs: string[]) => { const o: Record<string, number> = {}; for (const x of xs) o[x] = (o[x] ?? 0) + 1;
  return Object.fromEntries(Object.entries(o).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k, r4(v / xs.length)])); };
const modal = (s: Record<string, number>) => Object.keys(s)[0]!;

async function main(): Promise<void> {
  const T1 = await loadT1Inputs({ state: STATE, draws: DRAWS, seed: SEED, shift: SHIFT, dataDir: values["data-dir"]!, landFile: values["land-file"]! });
  const { g, counties, draws } = T1;
  const leverP = draws.map((_, i) => ({ parkingShareDropped: g("parking_share_dropped")[i]!, approvalTimeCut: g("ac_time_cut_deemed")[i]! }));
  const byCounty: Record<string, unknown>[] = [];
  const perCell: Record<string, { gapMean: number; closedBase: boolean; lossShare: number; contrib: Record<Cause, number>; leverMean: Record<string, number>; leverCloses: Record<string, boolean>; winner: string; byRightWinner: string }[]> = {};

  for (const c of counties) {
    const cells: Record<string, unknown> = {};
    for (const cell of CELLS) {
      const ins = draws.map((d, i) => ({ c: { ...c.base, feePerUnit: c.fee[i]! } as CountyInputs, d, p: leverP[i]! }));
      const rows = ins.map(({ c: cc, d }) => gapRows(cell, cc, d));
      const table = Object.fromEntries(CHOICE_OPTIONS.map((o, oi) => {
        const rs = rows.map((r) => r[oi]!);
        if (!rs[0]!.feasible) return [o, { feasible: false }];
        const m = rs.map((r) => r.m ?? NaN);
        return [o, { R_p50: q3(rs.map((r) => r.R ?? NaN))?.p50 ?? null, H_p50: q3(rs.map((r) => r.H))!.p50, m: q3(m),
          share_of_draws_beating_hurdle: r4(m.filter((x) => x > 0).length / DRAWS), share_of_draws_losing_money: r4(rs.filter((r) => r.R === null || r.R <= 0).length / DRAWS) }];
      }));
      const winNF = shares(rows.map((r) => winner(r, NOT_FORBIDDEN).option));
      const winBR = shares(rows.map((r) => winner(r, BY_RIGHT_EVERYWHERE).option));
      // waterfall and levers, per draw
      const wf = ins.map(({ c: cc, d }) => fourplexWaterfall(cell, cc, d));
      const used = wf.map((w, i) => (w ? i : -1)).filter((i) => i >= 0);
      const gaps = used.map((i) => wf[i]!.gap);
      const contrib = Object.fromEntries(CAUSES.map((k) => [k, mean(used.map((i) => wf[i]!.contributions[k]))])) as Record<Cause, number>;
      const leverSets: [string, readonly Lever[]][] = [...LEVERS.map((l) => [l, [l]] as [string, readonly Lever[]]), [ALL, LEVERS]];
      const lev: Record<string, { gap_change_mean: number; draws_with_margin_after: number; share_of_draws_fourplex_wins_after: number }> = {};
      for (const [name, set] of leverSets) {
        const after = used.map((i) => gapAfter(set, cell, ins[i]!.c, ins[i]!.d, ins[i]!.p));
        const ok = used.map((i, j) => [wf[i]!.gap, after[j]] as const).filter(([, a]) => a !== null) as [number, number][];
        // money-losing draws (no margin) count as the fourplex not winning
        lev[name] = { gap_change_mean: r4(mean(ok.map(([b, a]) => b - a))), draws_with_margin_after: ok.length, share_of_draws_fourplex_wins_after: r4(ok.filter(([, a]) => a <= 0).length / DRAWS) };
      }
      const closedBase = gaps.filter((x) => x <= 0).length / DRAWS; // draws with no margin count as the fourplex not winning
      const lossShare = 1 - used.length / DRAWS;
      cells[cellKey(cell)] = { gap_table: table, winner_share_not_forbidden: winNF, winner_share_by_right_everywhere: winBR,
        fourplex_waterfall: used.length ? { draws_used: used.length, gap_log_points: { mean: r4(mean(gaps)), ...q3(gaps) }, share_of_draws_fourplex_wins: r4(closedBase), share_of_draws_without_margin: r4(lossShare),
          best_alternative_share: shares(used.map((i) => wf[i]!.alternative)), contributions_mean: Object.fromEntries(CAUSES.map((k) => [k, r4(contrib[k])])), levers: lev }
          : { draws_used: 0, note: "the fourplex is infeasible or loses money in every draw" } };
      (perCell[cellKey(cell)] ??= []).push({ gapMean: used.length ? mean(gaps) : NaN, closedBase: closedBase > 0.5, lossShare, contrib,
        leverMean: Object.fromEntries(Object.entries(lev).map(([k, v]) => [k, v.gap_change_mean])), leverCloses: Object.fromEntries(Object.entries(lev).map(([k, v]) => [k, v.share_of_draws_fourplex_wins_after > 0.5])),
        winner: modal(winNF), byRightWinner: modal(winBR) });
    }
    byCounty.push({ geoid: c.geoid, cells });
  }

  // --- state summary per lot cell (counties weighted equally; means of county means, so contributions still sum)
  const byCell = Object.fromEntries(Object.entries(perCell).map(([k, xs]) => {
    const short = xs.filter((x) => !x.closedBase);
    const withGap = xs.filter((x) => Number.isFinite(x.gapMean));
    return [k, { counties: xs.length, counties_without_any_margin_draw: xs.length - withGap.length, share_of_draws_without_margin_county_mean: r4(mean(xs.map((x) => x.lossShare))),
      counties_where_fourplex_wins_most_draws: xs.filter((x) => x.closedBase).length,
      modal_winner_not_forbidden_counties: shares(xs.map((x) => x.winner)), modal_winner_by_right_everywhere_counties: shares(xs.map((x) => x.byRightWinner)),
      gap_log_points_county_mean: { mean: r4(mean(withGap.map((x) => x.gapMean))), ...q3(withGap.map((x) => x.gapMean)) },
      contributions_mean_over_counties: Object.fromEntries(CAUSES.map((c) => [c, r4(mean(withGap.map((x) => x.contrib[c])))])),
      levers_over_counties: Object.fromEntries([...LEVERS, ALL].map((l) => [l, { gap_change_mean: r4(mean(withGap.map((x) => x.leverMean[l]!))),
        counties_where_it_makes_the_fourplex_win_most_draws: short.filter((x) => x.leverCloses[l]).length, of_counties_where_it_falls_short: short.length }])) }];
  }));

  // --- plain-language summary first
  const name = STATE_NAME[STATE] ?? `state ${STATE}`;
  const pct = (gap: number) => Math.round(100 * (1 - Math.exp(-gap)));
  const summary = [
    `This explains why a fourplex does or does not pay best on single-family lots in ${name}, county by county. It compares each option's return with the return a builder requires (the hurdle) and names the option that clears it by the most.`,
    "The developer-choice step is not applied: that layer failed its registered tests (E-174, E-178) and is shelved. So this shows which option pays best, not how often each gets built.",
    ...Object.entries(byCell).map(([k, s]) => {
      const cm = s.contributions_mean_over_counties as Record<Cause, number>;
      const top = (Object.entries(cm) as [Cause, number][]).filter(([c, v]) => c !== "remainder" && v > 0).sort((a, b) => b[1] - a[1]).slice(0, 2);
      const fav = (Object.entries(cm) as [Cause, number][]).filter(([c, v]) => c !== "remainder" && v < 0);
      const all = s.levers_over_counties[ALL]!;
      const gap = s.gap_log_points_county_mean.mean;
      return `On ${CELL_PLAIN[k]}: the fourplex pays best in ${s.counties_where_fourplex_wins_most_draws} of ${s.counties} counties; the option that most often pays best is ${OPTION_PLAIN[modal(s.modal_winner_not_forbidden_counties)] ?? modal(s.modal_winner_not_forbidden_counties)}. ` +
        (s.share_of_draws_without_margin_county_mean > 0 ? `In ${Math.round(100 * s.share_of_draws_without_margin_county_mean)}% of draws (county average) the fourplex loses money outright; those draws count against it above and are left out of the gap below. ` : "") +
        (gap > 0 ? `Where it makes money, its return as a share of its hurdle is typically ${pct(gap)}% below the best alternative's (geometric mean over draws and counties). ` +
          (cm.remainder >= 0 && cm.remainder <= gap ? `${Math.round(100 * cm.remainder / gap)}% of that gap is ${CAUSE_PLAIN.remainder}` : `The remainder (${CAUSE_PLAIN.remainder}) is larger than the whole gap, because some named causes favour the fourplex`) +
          `${top.length ? `; of the named causes, the largest against the fourplex ${top.length > 1 ? "are" : "is"} ${top.map(([c]) => CAUSE_PLAIN[c]).join(" and ")}` : ""}` +
          `${fav.length ? `; ${fav.map(([c]) => CAUSE_PLAIN[c]).join(" and ")} ${fav.length > 1 ? "favour" : "favours"} it` : ""}. ` : "") +
        `All four levers together make the fourplex the best option in ${all.counties_where_it_makes_the_fourplex_win_most_draws} of the ${all.of_counties_where_it_falls_short} counties where it falls short.`;
    }),
  ];

  const meta = { phase: "T4: gap tables and missing-middle waterfall (explanation only; not adopted, not scored, not read by production)", decision: "D-240", state_fips: STATE, draws: DRAWS, seed: SEED, counties: byCounty.length,
    developer_choice_step: "NOT APPLIED. T3 (E-174) and T3b (E-178) failed; the nested-logit shares, spread and nest scales are shelved as a disclosed diagnostic (docs/TURBO-T3-DIAGNOSIS.md). Built on the adopted T1 option economics and T2 zoning categories only. The winner is the best-option diagnostic (docs/TURBO-T0-DESIGN.md §1(a)): the highest margin m = ln(R / H) in each draw; shares of draws are reported, not build shares.",
    wiring: "Not wired into the Full brief, the district view, the HB 2185 brief, the starter-bill appendix or the app (TURBO-BUILD §6). That step waits for Paul's decision, because the layer is shelved and not wired into production (E-178).",
    gap_table: { rule: "each choice option's R (return on cost per year), H (hurdle) and m = ln(R / H) per draw, from turbo/src/options.ts as in T1; the owner-commissioned home has no investor hurdle and is not in the table",
      winners: { not_forbidden: "every option except 5+ units, which are category 1 on single-family lots (memo §5); ADU, lot split, duplex and fourplex included whatever their local status (their status by place is in validation/turbo/t2_slice_<fips>.json)",
        by_right_everywhere: "only do nothing, rehab and a new single-family home for sale or for rent: the options with no zoning reform" } },
    waterfall: { gap: "m(best alternative) − m(fourplex) in log points; negative where the fourplex pays best. Best alternative: the not-forbidden winner with the fourplex left out",
      causes: "cumulative changes to the fourplex's own inputs, in this order; each contribution is the change in the fourplex's margin; the remainder is what is left; per draw they sum to the gap, and the means reported sum to the mean gap",
      steps: { exit_premium: "premium for 2-4 units → a single-family rental's premium (exit difficulty and thin comps are inside the premium, memo §6)", code_cost_jump: "3-4 unit cost per home (BPS valuation) → a duplex's (residential code; the IRC/IBC step and Fair Housing Act accessibility fall between them, memo §3). BPS valuations also differ by home size, which this step cannot separate: a negative value means 3-4 unit homes are valued below duplex homes per home",
        per_unit_fees: "fees for four homes → fees for one home on the lot", parking: "required spaces per home → none (T1 gives a single-family home no parking line)",
        approval_risk: "no change: T1 gives every option the same approval time, and T2 has no evidence-based denial odds (category 2 is out of the choice set), so the fourplex carries no extra approval cost here",
        financing_time: "2-4 unit construction months → a house's", remainder: "rent per home, land per home and tenure against the best alternative" },
      draws_used: "draws where the fourplex has a margin at the start and after every step; draws where it loses money (no margin) are counted as it not winning in every 'wins' share and are reported as share_of_draws_without_margin" },
    levers: { rule: "each lever changes inputs for every option and the winner is chosen again; contribution = gap before − gap after; a lever 'makes the fourplex win' in a county when the fourplex pays best in more than half the draws after it; a negative contribution means the lever helps the best alternative more than the fourplex",
      parking_minimums_removed: "spaces per home × (1 − parking_share_dropped) (assumptions/scenarios.yaml)", fees_waived: "per-home fees set to zero: the bound of a fee cut",
      approval_time_cut: "approval months × (1 − ac_time_cut_deemed) (assumptions/levers/approval_clocks.yaml); applied to all approval months, so an upper bound for a deemed-approval clock",
      property_tax_abatement: "property tax above the reference rate removed (rentals only; T1's for-sale returns carry no property tax)", all_four_levers: "the four together",
      not_modeled: ["financing programs (no sourced parameter)", "single-stair (applies to 5+ units, not a fourplex)", "legalising a product by right (changes the choice set, not the margin; see the by-right winner)"] },
    limits: ["counties weighted equally in the state summary", "T1's own limits apply (docs/TURBO-T1-RANGES.md; validation/turbo/t1_slice_<fips>.json)", "cumulative causes depend on their order; the order is fixed above"] };

  mkdirSync("outputs/turbo", { recursive: true });
  writeFileSync(`outputs/turbo/t4_${STATE}.json`, JSON.stringify({ summary, ...meta, by_county: byCounty }, null, 1) + "\n");
  const compact = byCounty.map((x) => ({ geoid: x.geoid, ...Object.fromEntries(Object.entries(x.cells as Record<string, { winner_share_not_forbidden: Record<string, number>; fourplex_waterfall: { gap_log_points?: { mean: number } } }>)
    .map(([k, v]) => [k, { winner: modal(v.winner_share_not_forbidden) as OptionId, fourplex_gap: v.fourplex_waterfall.gap_log_points?.mean ?? null }])) }));
  mkdirSync("validation/turbo", { recursive: true });
  writeFileSync(`validation/turbo/t4_slice_${STATE}.json`, JSON.stringify({ summary, ...meta, by_cell: byCell, by_county: compact }, null, 1) + "\n");
  console.log(`T4 ${STATE}: ${byCounty.length} counties, ${DRAWS} draws -> validation/turbo/t4_slice_${STATE}.json`);
  for (const s of summary) console.log(`  ${s}`);
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
