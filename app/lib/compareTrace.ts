/** Resolve the selected identifiers in order and ignore unknown or duplicate choices. */
import type { AnswersFile, Choice, Economy, MathStep, Quant } from "./answers.ts";
import { formatCount } from "./stats.ts";

export const TRACE_ROUNDING = "Counts under 100 use whole numbers. Larger counts round to the nearest 10 below 1,000, to the nearest 100 below 100,000 and to three significant figures from 100,000.";

export function selections(choices: Choice[], ids: string[]): Choice[] {
  const byId = new Map(choices.map(c => [c.id, c]));
  return [...new Set(ids)].map(id => byId.get(id)).filter((c): c is Choice => !!c);
}

/** A shared baseline is valid only when even the unrounded ends agree. */
export function sharedBaseline(available: Choice[], economy: Economy): boolean {
  const base = available[0]?.conditions[economy]?.baseline_five_year;
  return !!base && available.every(c => {
    const q = c.conditions[economy]?.baseline_five_year;
    return q && q.p10 === base.p10 && q.p50 === base.p50 && q.p90 === base.p90;
  });
}

function rawRange(q: Quant): string {
  const values = [q.p10, q.p50, q.p90];
  return ["10th percentile", "median", "90th percentile"].map((name, i) => {
    const value = values[i]!;
    const raw = value.toLocaleString("en-US", { maximumFractionDigits: 20 });
    return `${name} ${raw}, shown as ${formatCount(value)}`;
  }).join(" · ");
}

/** Point to the exact bundle record read by the UI, including when a legacy run
 *  has no economy_conditions block. Never infer paths in an unobserved run file. */
export function conditionTrace(a: AnswersFile, c: Choice, economy: Economy, baselineFirst = false, runTrace: MathStep[] = []): MathStep[] {
  const r = c.conditions[economy];
  const idx = a.choices.indexOf(c);
  if (!r || c.not_available || idx < 0) return [];
  // Keep the upstream run fields on alternate economies. Only move the selected
  // current-law series to the front and state the small-count rounding rule.
  if (runTrace.length >= 3) {
    const [change, base, rounding, ...notes] = runTrace;
    return [
      ...(baselineFirst ? [base!, change!] : [change!, base!]),
      { ...rounding!, value: TRACE_ROUNDING },
      ...notes,
    ];
  }
  const src = `bundles/${a.state_abbr.toLowerCase()}/answers.json#/choices/${idx}/conditions/${economy}`;
  const change = { label: "Additional homes permitted over five years", value: rawRange(r.five_year), source: src + "/five_year" };
  const base = { label: "Current law over five years", value: rawRange(r.baseline_five_year), source: src + "/baseline_five_year" };
  const steps = baselineFirst ? [base, change] : [change, base];
  if (r.stress_label) steps.push({label: "Stress assumption", value: r.stress_label, source: src + "/stress_label"});
  return steps;
}

/** Keep each individual field inspectable alongside the upstream run reference.
 * The published path is taken from the source rather than inferred from a label
 * or a rounded number. */
export function quantileFields(source: string): string[] {
  const path = source.split(", from the run JSON ")[0];
  if (!path?.endsWith("/five_year") && !path?.endsWith("/baseline_five_year")) return [];
  return ["p10", "p50", "p90"].map(key => path + "/" + key);
}
