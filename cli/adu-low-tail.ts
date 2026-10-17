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


import { writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { quantile } from "../model/index.ts";
import { loadAduUnits, type Unit } from "./adu-units.ts";

const { values: opts } = parseArgs({ options: { draws: { type: "string", default: "2000" }, out: { type: "string", default: "validation/adu_low_tail.json" } } });
const D = Number(opts.draws);
const CANDIDATE_MINS = [0.25, 0.15, 0.1, 0.05, 0.0]; // transfer factor minimum: production first (pre-registered); mode and max fixed

async function main(): Promise<void> {
  const { units, transferFor, seed } = await loadAduUnits(D, "adu-low-tail (E-060)");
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
