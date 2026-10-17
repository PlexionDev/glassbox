/**
 * E-100 (D-137): the pooled ADU transfer factor by state and county type, and its leave-one-state-out check.
 *
 * What:   `pool` (default) writes the posterior of ln(transfer factor) for each evidence state and type and for a state
 *         with no evidence (its type's pooled factor), from validation/adu_transfer.json `cells` (aggregates), the flat
 *         factor's distribution (prior) and the settings in assumptions/scenarios.yaml (model/src/aduPool.ts), with
 *         the pre-registered sensitivities (type share 0.25 / 0.75; counties instead of places as n; Washington in).
 *         `--cv` adds the pre-registered leave-one-state-out check: each evidence state's cells are estimated from the
 *         other states only (as if it had no evidence) and compared with the flat factor's geometric centre e^μ0:
 *         error = |ln(observed ÷ estimated) − ln τ̂| per cell; PASS if the mean over the four cells is lower pooled.
 * Usage:  node cli/e100-pool.ts [--cv] [--out validation/experiments/e100/pool.json]
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { parseArgs } from "node:util";
import { parse as parseYaml } from "yaml";
import { cellLogRatio, logMoments, param, pooledAduTransfer, type AduTransferCell, type AssumptionFile } from "../model/index.ts";

const { values: opts } = parseArgs({ options: { cv: { type: "boolean", default: false }, out: { type: "string" } } });
const out = opts.out ?? (opts.cv ? "validation/experiments/e100/cv.json" : "validation/experiments/e100/pool.json");

type CellRow = { state: string; state_fips: string; type: string; places: number; counties: number; place_years: number; observed: number; estimated: number; last_year: number; used: boolean };
const rows = (JSON.parse(readFileSync("validation/adu_transfer.json", "utf8")) as { cells: CellRow[] }).cells;
const toCell = (c: CellRow, n: "places" | "counties" = "places"): AduTransferCell => ({ state: c.state_fips, type: c.type, places: c[n], observed: c.observed, estimated: c.estimated, lastYear: c.last_year });
const scen = parseYaml(readFileSync("assumptions/scenarios.yaml", "utf8")) as AssumptionFile;
const flat = param(scen, "adu_transfer_factor_outside_ca");
const prior = logMoments(flat.distribution, flat.value);
const phi = param(scen, "adu_transfer_type_share").value, s = param(scen, "adu_place_noise_sd").value;
const TYPES = ["not urban", "urban"];
const r3 = (x: number) => Number(x.toFixed(3));
const show = (p: ReturnType<typeof pooledAduTransfer>) => ({ factor_geometric_centre: r3(Math.exp(p.mean)), ln_mean: r3(p.mean), ln_sd: r3(p.sd), factor_80pct_normal_approx: [r3(Math.exp(p.mean - 1.2816 * p.sd)), r3(Math.exp(p.mean + 1.2816 * p.sd))], weight_on_own_cell: r3(p.weight), source: p.source });

function table(cells: AduTransferCell[], typeShare: number) {
  const states = [...new Set(cells.map((c) => c.state))].sort();
  return Object.fromEntries([...states, "no_evidence"].map((st) => [st, Object.fromEntries(TYPES.map((t) => [t, show(pooledAduTransfer(st, t, cells, prior, typeShare, s))]))]));
}

const used = rows.filter((c) => c.used);
const result: Record<string, unknown> = {
  experiment: "E-100",
  method: "model/src/aduPool.ts: ln τ_type ~ N(μ0, φσ0²); ln τ_state,type ~ N(ln τ_type, (1 − φ)σ0²); cell ln(observed ÷ estimated) ~ N(ln τ_state,type, s² ÷ places + 1 ÷ observed). States with a cell shrink toward the other states' pool by weight w; states without borrow their type's pooled factor (similarity = county type).",
  prior: { distribution: flat.distribution, ln_mean_mu0: r3(prior.mean), ln_sd_sigma0: r3(Math.sqrt(prior.variance)), geometric_centre: r3(Math.exp(prior.mean)) },
  settings: { type_share_phi: phi, place_noise_sd_s: s },
  cells_used: used.map((c) => ({ state: c.state, type: c.type, places: c.places, counties: c.counties, place_years: c.place_years, observed: c.observed, estimated: c.estimated, ratio: r3(c.observed / c.estimated) })),
  cells_not_used: rows.filter((c) => !c.used).map((c) => ({ state: c.state, type: c.type })),
  posterior: table(used.map((c) => toCell(c)), phi),
  sensitivity: {
    type_share_0_25: table(used.map((c) => toCell(c)), 0.25),
    type_share_0_75: table(used.map((c) => toCell(c)), 0.75),
    n_counties_not_places: table(used.map((c) => toCell(c, "counties")), phi),
    washington_included: table(rows.map((c) => toCell(c)), phi),
  },
};

if (opts.cv) {
  // Leave one state out (pre-registered rule, E-100): each evidence state's cells from the other states' evidence only.
  const cells = used.map((c) => toCell(c));
  const per = used.map((c) => {
    const r = cellLogRatio(toCell(c));
    const loso = pooledAduTransfer(c.state_fips, c.type, cells.filter((x) => x.state !== c.state_fips), prior, phi, s);
    return { state: c.state, type: c.type, place_years: c.place_years, ratio: r3(c.observed / c.estimated), pooled_loso_factor: r3(Math.exp(loso.mean)),
      abs_log_error_pooled: r3(Math.abs(r - loso.mean)), abs_log_error_flat_centre: r3(Math.abs(r - prior.mean)), abs_log_error_flat_mode: r3(Math.abs(r - Math.log(flat.value))) };
  });
  const mean = (k: "abs_log_error_pooled" | "abs_log_error_flat_centre" | "abs_log_error_flat_mode", w = false) =>
    r3(per.reduce((a, x) => a + x[k] * (w ? x.place_years : 1), 0) / per.reduce((a, x) => a + (w ? x.place_years : 1), 0));
  const pooledMean = mean("abs_log_error_pooled"), flatMean = mean("abs_log_error_flat_centre");
  result.cv = {
    rule: "PASS if the mean absolute log error over the four cells (unweighted) of the leave-one-state-out pooled factor is lower than that of the flat factor's geometric centre e^μ0; place-year weighted means and the flat mode 0.65 reported, not gating",
    cells: per,
    mean_abs_log_error: { pooled_loso: pooledMean, flat_centre: flatMean, flat_mode: mean("abs_log_error_flat_mode") },
    mean_abs_log_error_place_year_weighted: { pooled_loso: mean("abs_log_error_pooled", true), flat_centre: mean("abs_log_error_flat_centre", true), flat_mode: mean("abs_log_error_flat_mode", true) },
    pass: pooledMean < flatMean,
  };
}

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, JSON.stringify(result, null, 1) + "\n");
console.log(JSON.stringify(opts.cv ? result.cv : { prior: result.prior, posterior: result.posterior }, null, 1));
