/**
 * Sobol panel build (E-061, D-086) — precomputes validation/sensitivity_sobol.json; the app only reads it.
 *
 * What:   Runs `cli/run.ts --sobol` for Pennsylvania and New Hampshire (parking and fee scenarios, five-year state
 *         totals) and merges the results: first-order (S1) and total-order (ST) indices with bootstrap 95% intervals
 *         and each input's evidence label, for three configurations — A parameters only (structural baseline
 *         choices at production), B parameters + structural choices (trend persistence φ, fit window, shock cap),
 *         C parameters + the simulated baseline future — plus the existing tornado / squared-correlation ranking and
 *         where it disagrees with the ST ranking.
 * Why:    The one-at-a-time panel leaves most of the parking and fee variance as "other" (D-027); Sobol indices
 *         attribute it, including interactions. Heavy to compute, so built once per assumptions version.
 * Usage:  node cli/sobol.ts [--states 42,33] [--n 1024] [--n-max 16384] [--out validation/sensitivity_sobol.json]
 */

import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { states: { type: "string", default: "42,33" }, n: { type: "string", default: "1024" }, "n-max": { type: "string", default: "16384" }, out: { type: "string", default: "validation/sensitivity_sobol.json" } } });
const NAMES: Record<string, string> = { "42": "Pennsylvania", "33": "New Hampshire" };
type Ix = { id: string; label: string; evidence: string; S1: number; ST: number; S1_ci95: [number, number]; ST_ci95: [number, number] };
const r4 = (x: number) => Number(x.toFixed(4));

function main(): void {
  mkdirSync("outputs/sobol", { recursive: true });
  const t0 = performance.now();
  const states: Record<string, unknown> = {};
  for (const st of values.states!.split(",")) {
    const path = `outputs/sobol/sobol_${st}.json`;
    execFileSync("node", ["cli/run.ts", "--state", st, "--sobol", path, "--sobol-n", values.n!, "--sobol-n-max", values["n-max"]!], { stdio: "inherit" });
    const raw = JSON.parse(readFileSync(path, "utf8"));
    const scenarios = Object.fromEntries(Object.entries(raw.scenarios as Record<string, any>).map(([name, sc]) => {
      const configs = Object.fromEntries(Object.entries(sc.configurations as Record<string, any>).map(([k, c]) => [k, {
        inputs: c.inputs, N: c.N, model_runs: c.seed_1.runs, seconds_seed_1: c.seed_1.seconds, seconds_seed_2: c.seed_2.seconds,
        output_mean: Math.round(c.seed_1.mean), output_sd: Math.round(Math.sqrt(c.seed_1.variance)),
        sum_S1: r4(c.seed_1.sum_S1), sum_ST: r4(c.seed_1.sum_ST), interactions_share: r4(Math.max(0, 1 - c.seed_1.sum_S1)),
        top3_ci_half_width_ST: c.top3_ci_half_width_ST, top3_stable_across_seeds: c.top3_stable_across_seeds, top3_same_order: c.top3_same_order,
        decomposition_accounts_for_variance: c.decomposition_accounts_for_variance,
        indices: (c.seed_1.indices as Ix[]).map((x) => ({ id: x.id, label: x.label, evidence: x.evidence, S1: r4(x.S1), ST: r4(x.ST), S1_ci95: x.S1_ci95.map(r4), ST_ci95: x.ST_ci95.map(r4) })),
        second_seed_top5: (c.seed_2.top as { id: string; S1: number; ST: number }[]).map((x) => ({ id: x.id, S1: r4(x.S1), ST: r4(x.ST) })),
      }]));
      // Disagreement with the existing panel: inputs in the top 5 by ST (configuration A, the published range's own
      // inputs) that the tornado or squared correlation ranks outside its top 5, and the reverse.
      const stTop = (configs.A!.indices as { id: string }[]).slice(0, 5).map((x) => x.id);
      const torTop = (sc.existing_panel.tornado_top as { id: string }[]).slice(0, 5).map((x) => x.id);
      const corTop = (sc.existing_panel.squared_correlation.top as { id: string }[]).slice(0, 5).map((x) => x.id);
      const comparison = {
        st_top5_config_A: stTop, tornado_top5: torTop, squared_correlation_top5: corTop,
        in_st_top5_not_tornado_top5: stTop.filter((x) => !torTop.includes(x)), in_tornado_top5_not_st_top5: torTop.filter((x) => !stTop.includes(x)),
        in_st_top5_not_correlation_top5: stTop.filter((x) => !corTop.includes(x)), in_correlation_top5_not_st_top5: corTop.filter((x) => !stTop.includes(x)),
        correlation_other_share: sc.existing_panel.squared_correlation.other,
      };
      return [name, { configurations: configs, existing_panel: sc.existing_panel, comparison }];
    }));
    states[st] = { name: NAMES[st] ?? st, fixed_future: raw.fixed_future, structural_baseline_state_totals_at_fixed_future: raw.structural_baseline_state_totals_at_fixed_future, counties_dropped_by_a_fit_window: raw.counties_dropped_by_a_fit_window, seconds: raw.seconds_total, scenarios };
  }
  const out = {
    experiment: "E-061", decision: "D-086",
    method: "Sobol first-order (S1) and total-order (ST) indices of each scenario's five-year state increment: Saltelli (2010) A/B/A_B design with seeded pseudo-random base samples, Jansen (1999) estimators, percentile-bootstrap 95% intervals (1,000 resamples of base rows). Inputs: every varying parameter the scenario reads (traced, including hazard parameters) plus the demand-absorption parameters (absorption recomputed per run), each through its assumption distribution. The baseline's economic-conditions multiplier is re-applied per run from that run's share penciling now, σ, risk premium and rate pass-through, so those parameters keep their baseline channel. Configuration A: structural baseline choices at production (φ 0, fit 15 years, cap 0.8) and the baseline future fixed at the draw nearest the median of 1,000 simulated futures (the sensitivity draw count). B: A plus trend persistence φ ∈ {0, 0.5, 1}, fit window ∈ {10, 15, 20} years and shock cap ∈ {0.6, 0.8, none}, each equally likely (structural what-ifs outside the published range), and, since D-226, σ's shape ∈ {production triangle, E-166 lognormal} (sensitivity: alternative σ shape (E-166, not adopted); σ's own uniform goes through the chosen shape); each choice uses its own median future, because range calibration maps draws by rank, so one draw index is not the same future under another choice. C: A plus the baseline future (uniform over the 1,000 simulated futures), to show how much variance it adds. N doubled from the start value until the 95% interval half-width on ST of each top-3 input is ≤ 0.03 (or the cap); a second seed checks the top-3 ranking. S1 can be slightly negative and ΣS1 can differ from 1 by sampling error; ST − S1 is an input's interaction share. Precomputed: the app shows these numbers, never computes them.",
    reading: "ST = share of the result's variance an input is involved in (alone or with others); S1 = alone. Sum of S1 well below 1 means the result is a product of factors whose effects multiply (interactions).",
    states,
    seconds_total: Number(((performance.now() - t0) / 1000).toFixed(1)),
  };
  writeFileSync(values.out!, JSON.stringify(out, null, 1) + "\n");
  console.log(`wrote ${values.out} (${out.seconds_total} s)`);
}

main();
