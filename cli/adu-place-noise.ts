/**
 * E-065: place- and county-level noise on ADU uptake (D-089).
 *
 * What:   Fits s, the standard deviation of a multiplicative lognormal term exp(s × z) (z standard normal, median 1)
 *         on ADU uptake, from California's hide-one-county residuals on the tuning counties (2022–2023): the spread
 *         of log(observed + 0.5) − mean log(model + 0.5) across county-years, minus the spread the parameter draws
 *         already give and minus count noise (1 / (observed + 0.5)). Then scores the units' 80% ranges before (s = 0,
 *         E-060's ranges) and after (fitted s): Oregon city-years and New Hampshire town-years with s fixed from
 *         California (primary), Washington place-years (reported separately), and California county-years with s
 *         refit leaving the held-out county out (nested). Measures: share inside [P10, P90], below P10, above P90,
 *         mean 80% interval score on log(x + 1); paired before/after SEs clustered by place (county in California).
 * Why:    E-060 found unit ranges under-cover (57% below P10, 24% above P90) because they carry parameter uncertainty
 *         only; Paul approved testing a place-level noise term under a pre-registered rule (E-065).
 * Inputs: the units of cli/adu-units.ts (California tuning rows only, D-082; sealed county-years dropped, D-087).
 * Output: aggregates only (no place rows) to --out (default validation/adu_place_noise.json).
 * Usage:  GLASSBOX_ADU_TRANSFER_DIR=... node cli/adu-place-noise.ts [--draws 2000] [--out path]
 */

import { createHash } from "node:crypto";
import { writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { makeRng, quantile, sample } from "../model/index.ts";
import { loadAduUnits, type Unit } from "./adu-units.ts";

const { values: opts } = parseArgs({ options: { draws: { type: "string", default: "2000" }, out: { type: "string", default: "validation/adu_place_noise.json" } } });
const D = Number(opts.draws);
const BOOT = 1000;
const STD_NORMAL = { type: "normal" as const, mean: 0, sd: 1 };
const hash32 = (s: string) => parseInt(createHash("sha1").update(s).digest("hex").slice(0, 8), 16);
const r4 = (x: number) => Number(x.toFixed(4));

async function main(): Promise<void> {
  const { units, transferFor, seed } = await loadAduUnits(D, "adu-place-noise (E-065)");
  const transfer = transferFor(0.25); // production transfer factor
  // Per unit: uptake × transfer (before the 100% cap) and one standard-normal stream (seeded by the unit's identity).
  const prep = units.map((u) => {
    const up = Float64Array.from(u.uptake, (x, d) => x * (u.state === "CA" ? 1 : transfer[d]!));
    const rng = makeRng(seed + hash32(`${u.state}|${u.place}|${u.year}`));
    const z = Float64Array.from({ length: D }, () => sample(STD_NORMAL, 0, rng));
    const base = Float64Array.from(up, (x, d) => Math.min(1, x) * u.rest[d]!);
    return { u, up, z, base };
  });
  type P = (typeof prep)[number];

  // Fit s on California county-years: residual spread beyond parameter spread and count noise.
  const ca = prep.filter((p) => p.u.state === "CA");
  const resid = (p: P) => {
    let m = 0;
    for (let d = 0; d < D; d++) m += Math.log(p.base[d]! + 0.5);
    m /= D;
    let v = 0;
    for (let d = 0; d < D; d++) v += (Math.log(p.base[d]! + 0.5) - m) ** 2;
    return { r: Math.log(p.u.observed + 0.5) - m, paramVar: v / (D - 1), countVar: 1 / (p.u.observed + 0.5) };
  };
  const caR = new Map(ca.map((p) => [p, resid(p)]));
  const fitS = (rows: P[]) => {
    const xs = rows.map((p) => caR.get(p)!);
    const n = xs.length, mean = xs.reduce((s, x) => s + x.r, 0) / n;
    const varR = xs.reduce((s, x) => s + (x.r - mean) ** 2, 0) / (n - 1);
    const pv = xs.reduce((s, x) => s + x.paramVar, 0) / n, cv = xs.reduce((s, x) => s + x.countVar, 0) / n;
    return { s: Math.sqrt(Math.max(0, varR - pv - cv)), varR, paramVar: pv, countVar: cv, meanResidual: mean, n };
  };
  const fit = fitS(ca);
  const caCounties = [...new Set(ca.map((p) => p.u.county))];
  const bootRng = makeRng(seed);
  const boot = Float64Array.from({ length: BOOT }, () => {
    const pick = caCounties.map(() => caCounties[Math.floor(bootRng() * caCounties.length)]!);
    return fitS(pick.flatMap((g) => ca.filter((p) => p.u.county === g))).s;
  }).sort();
  const sLeaveOut = new Map(caCounties.map((g) => [g, fitS(ca.filter((p) => p.u.county !== g)).s]));

  // Score one unit's range with noise sd s.
  // `meanOne` centres the term on mean 1 (exp(s × z − s²/2)) instead of median 1: a secondary, added after the run.
  const score = (p: P, s: number, meanOne = false) => {
    const c = meanOne ? s * s / 2 : 0;
    const xs = s > 0 ? Float64Array.from(p.up, (x, d) => Math.min(1, x * Math.exp(s * p.z[d]! - c)) * p.u.rest[d]!) : Float64Array.from(p.base);
    xs.sort();
    const lo = quantile(xs, 0.1), mid = quantile(xs, 0.5), hi = quantile(xs, 0.9);
    const y = Math.log(p.u.observed + 1), l = Math.log(lo + 1), h = Math.log(hi + 1);
    const is = (h - l) + (2 / 0.2) * Math.max(0, l - y) + (2 / 0.2) * Math.max(0, y - h);
    return { lo, mid, hi, below: p.u.observed < lo, above: p.u.observed > hi, is, logWidth: h - l };
  };
  type S = ReturnType<typeof score>;
  const cluster = (p: P) => (p.u.state === "CA" ? p.u.county : `${p.u.state}|${p.u.place}`);
  const rawOf = new Map<P[], { covBefore: number; covAfter: number; isMean: number; isSe: number }>();
  const summary = (ps: P[], before: S[], after: S[]) => {
    const n = ps.length;
    const agg = (ss: S[]) => ({
      coverage_80: r4(ss.filter((x) => !x.below && !x.above).length / n),
      below_p10: r4(ss.filter((x) => x.below).length / n),
      above_p90: r4(ss.filter((x) => x.above).length / n),
      mean_interval_score: r4(ss.reduce((s, x) => s + x.is, 0) / n),
      median_log_width: r4(quantile(Float64Array.from(ss.map((x) => x.logWidth)).sort(), 0.5)),
    });
    // Paired difference after − before, SE clustered (place; county in California).
    const byC = new Map<string, { s: number; n: number }>();
    ps.forEach((p, i) => { const c = byC.get(cluster(p)) ?? { s: 0, n: 0 }; c.s += after[i]!.is - before[i]!.is; c.n++; byC.set(cluster(p), c); });
    const mean = [...byC.values()].reduce((s, c) => s + c.s, 0) / n, g = byC.size;
    const v = [...byC.values()].reduce((s, c) => s + (c.s - mean * c.n) ** 2, 0) / n ** 2 * g / Math.max(1, g - 1);
    // Median ratio of unit P50 after / before (noise has median 1; the cap and quantile noise move it a little).
    const ratio = quantile(Float64Array.from(ps.map((_, i) => (after[i]!.mid + 0.5) / (before[i]!.mid + 0.5))).sort(), 0.5);
    const inside = (ss: S[]) => ss.filter((x) => !x.below && !x.above).length / n;
    // Unrounded values for the rule (the reported fields are rounded to 4 decimals).
    rawOf.set(ps, { covBefore: inside(before), covAfter: inside(after), isMean: mean, isSe: Math.sqrt(v) });
    return { units: n, clusters: g, before: agg(before), after: agg(after),
      interval_score_change: { mean: r4(mean), se_clustered: r4(Math.sqrt(v)) }, median_p50_ratio_after_over_before: r4(ratio) };
  };
  const run = (ps: P[], sOf: (p: P) => number, meanOne = false) => summary(ps, ps.map((p) => score(p, 0)), ps.map((p) => score(p, sOf(p), meanOne)));
  const of = (...st: string[]) => prep.filter((p) => st.includes(p.u.state));

  const orNhUnits = of("OR", "NH");
  const orNh = run(orNhUnits, () => fit.s);
  const caNested = run(ca, (p) => sLeaveOut.get(p.u.county)!);
  const rOrNh = rawOf.get(orNhUnits)!, rCa = rawOf.get(ca)!;
  const rule = {
    a_coverage_closer_to_080: Math.abs(rOrNh.covAfter - 0.8) < Math.abs(rOrNh.covBefore - 0.8),
    b_or_nh_interval_score_not_worse_than_1se: rOrNh.isMean <= rOrNh.isSe,
    c_ca_nested_interval_score_not_worse_than_1se: rCa.isMean <= rCa.isSe,
  };
  const result = {
    experiment: "E-065",
    method: "Units and draws as E-060 (cli/adu-units.ts; production assumptions and seed; transfer minimum 0.25). Noise exp(s × z) multiplies uptake × transfer before the 100% cap; z standard normal, one seeded stream per unit. s² = Var(r) − mean parameter variance of log(model + 0.5) − mean 1/(observed + 0.5), r = log(observed + 0.5) − mean log(model + 0.5), over California hide-one-county county-years (tuning counties 2022–2023). Interval score (alpha 0.2) on log(x + 1). SEs on paired differences clustered by place (county in California).",
    draws: D, seed,
    fit: { s: r4(fit.s), s_90pct_county_bootstrap: [r4(quantile(boot, 0.05)), r4(quantile(boot, 0.95))], residual_variance: r4(fit.varR), parameter_variance: r4(fit.paramVar), count_variance: r4(fit.countVar),
      mean_residual: r4(fit.meanResidual), county_years: fit.n, counties: caCounties.length,
      s_leave_one_county_out_range: [r4(Math.min(...sLeaveOut.values())), r4(Math.max(...sLeaveOut.values()))] },
    primary_or_nh: orNh,
    oregon: run(of("OR"), () => fit.s),
    new_hampshire: run(of("NH"), () => fit.s),
    washington: run(of("WA"), () => fit.s),
    all_out_of_state_sensitivity: run(of("OR", "NH", "WA"), () => fit.s),
    california_nested: caNested,
    rule,
    secondary_mean_one_post_registration: {
      why: "Added after the registered run: the uptake level is a ratio of sums over California counties (a mean), so a median-1 term raises expected totals by exp(s²/2); a mean-1 term keeps them. Same s, same z; not part of the registered rule.",
      primary_or_nh: run(of("OR", "NH"), () => fit.s, true),
      oregon: run(of("OR"), () => fit.s, true),
      new_hampshire: run(of("NH"), () => fit.s, true),
      washington: run(of("WA"), () => fit.s, true),
      california_nested: run(ca, (p) => sLeaveOut.get(p.u.county)!, true),
    },
    adopt: rule.a_coverage_closer_to_080 && rule.b_or_nh_interval_score_not_worse_than_1se && rule.c_ca_nested_interval_score_not_worse_than_1se,
    note: "Aggregates only; place rows stay outside the repo while their terms are confirmed.",
  };
  writeFileSync(opts.out!, JSON.stringify(result, null, 1) + "\n");
  console.log(JSON.stringify({ fit: result.fit, or_nh: orNh, ca: caNested, rule, adopt: result.adopt }, null, 1));
}

main().catch((e: unknown) => {
  console.error(e instanceof Error ? e.message : e);
  process.exit(1);
});
