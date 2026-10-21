/**
 * P0 evaluation contract: recompute T3 (E-174) and T3b (E-178) scores from their saved forecasts only (no draws, no data).
 *
 * What:   Reads the saved forecasts (pipeline/eval_forecasts.py turbo): rows.json (every scored county and state row:
 *         actual, the layer's and persistence's quantiles, and the levels arm's rows), extra.json (the 1-4 total rows, the
 *         stable-reporter keys, the levels ratio per county-origin, the rate check's per-state 80% ranges, the no-apartments
 *         excesses and the retrocasts' unrounded ranges) and, for T3, ktest.json (each k-test row's 80% range at k 0.5,
 *         0.75 and 1.0). Rebuilds the results blocks with the formulas of cli/turbo-t3.ts / cli/turbo-t3b.ts (copied below,
 *         unchanged) and turbo/src/t3.ts (imported). pipeline/eval_recompute.py compares them with the committed results.
 * Usage:  node cli/eval-recompute-turbo.ts --rows <rows.json.gz> --extra <extra.json.gz> [--ktest <ktest.json.gz>]
 */

import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { gunzipSync } from "node:zlib";
import { SCORED_TYPES, clusteredMean, intervalScore80, logError, noWorse, q7 } from "../turbo/src/t3.ts";

const { values } = parseArgs({ options: { rows: { type: "string" }, extra: { type: "string" }, ktest: { type: "string" } } });
const gz = (p: string | undefined) => (p ? JSON.parse(gunzipSync(readFileSync(p)).toString("utf8")) : undefined);
type Q = { p10: number; p25: number; p50: number; p75: number; p90: number };
type Scored = { state: string; geoid: string; origin: number; t: string; y: number; L: Q; P: Q; cls?: string; band?: string };
const fix = (q: Q): Q => Object.fromEntries(Object.entries(q).map(([k, v]) => [k, v === null ? NaN : v])) as Q; // JSON wrote NaN as null
const fixRows = (rs: Scored[]) => rs.map((r) => ({ ...r, L: fix(r.L), P: fix(r.P) }));
const R = gz(values.rows) as { primary: Scored[]; primary_state: Scored[]; levels: Scored[] };
const X = gz(values.extra) as { primary_total: Scored[]; stable_rows: string[]; levels_ratio: Record<string, number>; rate: { state: string; obs: number; layer: { p10: number; p90: number }; builder: { p10: number; p90: number } }[]; five_plus_excess: number[]; retrocasts: Record<string, { layer: { p10: number; p50: number; p90: number }; current: { p10: number; p50: number; p90: number }; actual: number }> };
const K = gz(values.ktest) as { rows: { state: string; y: number; k: [number, number][] }[] } | undefined;
const prim = fixRows(R.primary), primState = fixRows(R.primary_state), l1rows = fixRows(R.levels), primTotal = fixRows(X.primary_total);
const median = (xs: number[]) => { const s = xs.filter(Number.isFinite).sort((a, b) => a - b); return s.length ? q7(s, 0.5) : NaN; };

// ---- cli/turbo-t3.ts (= cli/turbo-t3b.ts) scoring functions, unchanged
function wis(y: number, q: Q): number { // D-207: K = 2 (80% and 50% ranges) and the median, on log(units + 1)
  const L = (x: number) => Math.log(x + 1), ly = L(y);
  const is = (lo: number, hi: number, al: number) => L(hi) - L(lo) + (ly < L(lo) ? (2 / al) * (L(lo) - ly) : 0) + (ly > L(hi) ? (2 / al) * (ly - L(hi)) : 0);
  return (0.5 * Math.abs(ly - L(q.p50)) + 0.1 * is(q.p10, q.p90, 0.2) + 0.25 * is(q.p25, q.p75, 0.5)) / 2.5;
}
const inside = (y: number, q: { p10: number; p90: number }) => (y >= q.p10 && y <= q.p90 ? 1 : 0);
function gates(rows: Scored[], margins: { is: number }, level: "county" | "state") {
  const cl = rows.map((r) => r.state);
  const isL = rows.map((r) => intervalScore80(r.y, r.L.p10, r.L.p90)), isP = rows.map((r) => intervalScore80(r.y, r.P.p10, r.P.p90));
  const eL = rows.map((r) => logError(r.y, r.L.p50)), eP = rows.map((r) => logError(r.y, r.P.p50));
  const cL = rows.map((r) => inside(r.y, r.L)), cP = rows.map((r) => inside(r.y, r.P));
  const mean = (x: number[]) => x.reduce((a, b) => a + b, 0) / Math.max(1, x.length);
  const isGate = noWorse(isL, isP, cl, margins.is, true);
  const biasL = Math.abs(mean(eL)), biasP = Math.abs(mean(eP));
  const bSE = noWorse(eL.map((x) => Math.sign(mean(eL)) * x), eP.map((x) => Math.sign(mean(eP)) * x), cl, 0.02, false);
  const covL = mean(cL), covP = mean(cP), cm = level === "county" ? 0.02 : 0.03;
  const covGap = Math.abs(covL - 0.8) - Math.abs(covP - 0.8);
  const covSE = noWorse(cL.map((x) => Math.sign(0.8 - covL) * -x), cP.map((x) => Math.sign(0.8 - covP) * -x), cl, cm, false).se;
  const r4 = (x: number) => +x.toFixed(4);
  const w = rows.every((r) => Number.isFinite(r.L.p25)) ? { layer: r4(mean(rows.map((r) => wis(r.y, r.L)))), comparator: r4(mean(rows.map((r) => wis(r.y, r.P)))) } : null;
  return {
    rows: rows.length, states: new Set(cl).size,
    interval_score_80: { layer: r4(mean(isL)), comparator: r4(mean(isP)), delta: r4(isGate.delta), se: r4(isGate.se), margin: r4(isGate.limit), pass_d211: isGate.pass, pass_d191_one_se: isGate.delta <= isGate.se },
    bias_mean_log_error: { layer: r4(mean(eL)), comparator: r4(mean(eP)), abs_delta: r4(biasL - biasP), margin: 0.02, se: r4(bSE.se), pass_d211: biasL - biasP <= 0.02 && Number.isFinite(bSE.se) && !(biasL - biasP > 2 * bSE.se), pass_d191_one_se: biasL - biasP <= bSE.se },
    coverage_80: { layer: r4(covL), comparator: r4(covP), gap_delta: r4(covGap), margin: cm, se: r4(covSE), pass_d211: covGap <= cm && Number.isFinite(covSE) && !(covGap > 2 * covSE), pass_d191_one_se: covGap <= covSE },
    wis_reported: w, clusters: isGate.clusters,
  };
}
const allPass = (g: ReturnType<typeof gates>) => g.interval_score_80.pass_d211 && g.bias_mean_log_error.pass_d211 && g.coverage_80.pass_d211;

// ---- primary mix back-test
const stableRows = new Set(X.stable_rows);
const mm = prim.filter((r) => r.t !== "u1"), mmState = primState.filter((r) => r.t !== "u1");
const by = (rows: Scored[], f: (r: Scored) => string) => { const m: Record<string, Scored[]> = {}; for (const r of rows) (m[f(r)] ??= []).push(r); return m; };
const gatesBy = (rows: Scored[], f: (r: Scored) => string) => Object.fromEntries(Object.entries(by(rows, f)).sort().map(([k, rs]) => [k, gates(rs, { is: 0.01 }, "county")]));
const primary = {
  county_pooled: gates(prim, { is: 0.01 }, "county"), state_pooled: gates(primState, { is: 0.03 }, "state"),
  missing_middle_county: gates(mm, { is: 0.01 }, "county"), missing_middle_state: gates(mmState, { is: 0.03 }, "state"),
  total_1_4_county_reported: gates(primTotal, { is: 0.01 }, "county"),
  stable_reporters_county_reported: gates(prim.filter((r) => stableRows.has(`${r.geoid}|${r.origin}`)), { is: 0.01 }, "county"),
  by_type_county: gatesBy(prim, (r) => r.t),
  by_county_type_county: gatesBy(prim, (r) => r.cls!),
  by_size_band_county: gatesBy(prim, (r) => r.band!),
  by_origin_county: gatesBy(prim, (r) => String(r.origin)),
  by_type_state: Object.fromEntries(SCORED_TYPES.map((t) => [t, gates(primState.filter((r) => r.t === t), { is: 0.03 }, "state")])),
};
const shareErr = (() => {
  const g = new Map<string, Record<string, Scored>>();
  for (const r of prim) { const k = `${r.geoid}|${r.origin}`; const m = g.get(k) ?? {}; m[r.t] = r; g.set(k, m); }
  let eL = 0, eP = 0, n = 0;
  for (const m of g.values()) { if (!m.u1 || !m.u2 || !m.u34) continue; const y = m.u1.y + m.u2.y + m.u34.y; if (!(y > 0)) continue;
    const sh = (m.u2.y + m.u34.y) / y, l = m.u1.L.p50 + m.u2.L.p50 + m.u34.L.p50, p = m.u1.P.p50 + m.u2.P.p50 + m.u34.P.p50;
    eL += Math.abs((l > 0 ? (m.u2.L.p50 + m.u34.L.p50) / l : 0) - sh); eP += Math.abs((p > 0 ? (m.u2.P.p50 + m.u34.P.p50) / p : 0) - sh); n++; }
  return { county_origins: n, layer: +(eL / n).toFixed(4), persistence: +(eP / n).toFixed(4) };
})();

// ---- levels rate-response arm (rows saved with both arms' ranges)
const l1State = Object.entries(by(l1rows, (r) => `${r.state}|${r.origin}`)).map(([, rs]) => {
  const s = (f: (r: Scored) => number) => rs.reduce((a, r) => a + f(r), 0);
  return { state: rs[0]!.state, geoid: rs[0]!.state, origin: rs[0]!.origin, t: "total", y: s((r) => r.y),
    L: { p10: s((r) => r.L.p10), p25: NaN, p50: s((r) => r.L.p50), p75: NaN, p90: s((r) => r.L.p90) }, P: { p10: s((r) => r.P.p10), p25: NaN, p50: s((r) => r.P.p50), p75: NaN, p90: s((r) => r.P.p90) } };
});
const levels = { county: l1rows.length ? gates(l1rows, { is: 0.01 }, "county") : null, state: l1State.length ? gates(l1State, { is: 0.03 }, "state") : null,
  by_origin_county: gatesBy(l1rows, (r) => String(r.origin)),
  ratio_median: +median(Object.values(X.levels_ratio)).toFixed(4) };

// ---- rate check (per-state ranges saved)
const isr = (x: number, q: { p10: number; p90: number }) => q.p90 - q.p10 + (x < q.p10 ? 10 * (q.p10 - x) : 0) + (x > q.p90 ? 10 * (x - q.p90) : 0);
let insideN = 0, isLsum = 0, isBsum = 0, nStates = 0;
const rateStates: Record<string, unknown> = {};
for (const r of X.rate) {
  const ins = r.obs >= r.layer.p10 && r.obs <= r.layer.p90;
  insideN += ins ? 1 : 0; isLsum += isr(r.obs, r.layer); isBsum += isr(r.obs, r.builder); nStates++;
  rateStates[r.state] = { observed_log_change: +r.obs.toFixed(4), layer_80: [+r.layer.p10.toFixed(4), +r.layer.p90.toFixed(4)], builder_80: [+r.builder.p10.toFixed(4), +r.builder.p90.toFixed(4)],
    inside_layer_80: ins, interval_score_layer: +isr(r.obs, r.layer).toFixed(4), interval_score_builder: +isr(r.obs, r.builder).toFixed(4) };
}
const rateCheck = { states_scored: nStates, states: rateStates, inside_share: +(insideN / Math.max(1, nStates)).toFixed(3), mean_is_layer: +(isLsum / Math.max(1, nStates)).toFixed(4),
  mean_is_builder: +(isBsum / Math.max(1, nStates)).toFixed(4), pass: nStates > 0 && insideN / nStates >= 0.7 && isLsum < isBsum };

// ---- no apartments (the layer's 5+ share is 0 by construction; the excesses are saved)
const fd = X.five_plus_excess;
const noApartments = { counties: fd.length, layer_5plus_share: 0, median_excess_points: fd.length ? +(100 * q7(fd, 0.5)).toFixed(2) : null, p90_excess_points: fd.length ? +(100 * q7(fd, 0.9)).toFixed(2) : null,
  pass: !fd.length || (q7(fd, 0.5) <= 0.02 && q7(fd, 0.9) <= 0.05) };

// ---- retrocasts (tuning cases; unrounded ranges saved)
const r0 = (x: number) => Math.round(x);
const retrocasts = Object.fromEntries(Object.entries(X.retrocasts).map(([id, x]) => {
  const isL = intervalScore80(x.actual, x.layer.p10, x.layer.p90), isC = intervalScore80(x.actual, x.current.p10, x.current.p90);
  return [id, { layer_80: { p10: r0(x.layer.p10), p50: r0(x.layer.p50), p90: r0(x.layer.p90) }, current_model_80: x.current, actual: x.actual,
    log_error_layer: +logError(x.actual, x.layer.p50).toFixed(3), log_error_current: +logError(x.actual, x.current.p50).toFixed(3),
    interval_score_layer: +isL.toFixed(3), interval_score_current: +isC.toFixed(3), layer_within_5pct_margin: isL <= 1.05 * isC }];
}));

// ---- T3 pass-through k test (cli/turbo-t3.ts ktest pass)
let passThrough: Record<string, unknown> | null = null;
if (K) {
  const b = K.rows.map((x) => intervalScore80(x.y, x.k[1]![0], x.k[1]![1]));
  const res: Record<string, unknown> = {}; const beats: Record<string, boolean> = {};
  for (const [arm, name] of [[0, "0.5"], [2, "1"]] as const) {
    const a = K.rows.map((x) => intervalScore80(x.y, x.k[arm]![0], x.k[arm]![1]));
    const { mean, se } = clusteredMean(a.map((x, i) => x - b[i]!), K.rows.map((x) => x.state));
    const bm = b.reduce((p, q) => p + q, 0) / b.length;
    beats[name] = -mean > 0.01 * bm && -mean > 2 * se;
    res[`k_${name}`] = { interval_score_80: +(a.reduce((p, q) => p + q, 0) / a.length).toFixed(4), k_0_75: +bm.toFixed(4), delta: +mean.toFixed(4), se: +se.toFixed(4), beats_0_75: beats[name] };
  }
  passThrough = { centre: beats["0.5"] && !beats["1"] ? 0.625 : beats["1"] && !beats["0.5"] ? 0.875 : 0.75, rows: b.length, ...res };
}

console.log(JSON.stringify({ primary, primary_pass_d211: allPass(primary.county_pooled) && allPass(primary.state_pooled), missing_middle_share_error: shareErr,
  levels_rate_response: levels, rate_check: rateCheck, no_apartments: noApartments, retrocasts, pass_through: passThrough }));
