/** Read the verified economic exhibit. Imported types have no runtime copy of the file. */
import type exhibit from "../public/bundles/economic_evidence.json";
import type { EvidenceFile, Quant3 } from "./evidence.ts";
export type Exhibit = typeof exhibit;
export type Episode = Exhibit["cases"][number];
export type BillChoice = Exhibit["bills"][number];
export function triplet(q: Quant3): number[] { return [q.p10, q.p50, q.p90]; }
export function parseExhibit(data: unknown, evidence: EvidenceFile): Exhibit {
  const d = data as Exhibit;
  const requireValid = (value: boolean) => {
    if (!value) throw Error("The economic evidence does not match the test record.");
  };
  const valid = (values: number[]) => values.length === 3 && values.every((v,i) =>
    Number.isFinite(v) && (i === 0 || v >= values[i-1]!));
  const rows = evidence.calibration.rows.filter(r => r.held_out);
  requireValid(d.schema_version === "1.0" && d.cases.length === rows.length && d.summary.n === rows.length
    && d.cases.length > 0 && new Set(d.cases.map(c => c.case)).size === rows.length);
  for (const c of d.cases) {
    const other = c.no_effect;
    if (c.role === "blind") {
      requireValid(other === null && c.baseline_inside === null);
    } else {
      if (!other) throw Error("The economic evidence does not match the test record.");
      const q = other.forecast;
      requireValid(valid(triplet(q)) && other.width === q.p90 - q.p10 &&
        other.miss === Math.max(q.p10 - c.actual, c.actual - q.p90, 0) && other.penalty === 10 * other.miss &&
        other.inside === (other.miss === 0) && other.inside === c.baseline_inside &&
        other.width + other.penalty === other.score && other.score === c.baseline_score);
    }
    const row = rows.find(r => r.case === c.case);
    requireValid(!!row && row.role === c.role && row.actual === c.actual && c.score === row.range_score &&
      c.baseline_score === row.no_reform_range_score && c.inside === row.inside_80 &&
      valid(triplet(c.forecast)) && triplet(c.forecast).every((v,i) => v === triplet(row.forecast)[i]) &&
      c.width === c.forecast.p90 - c.forecast.p10 &&
      c.miss === Math.max(c.forecast.p10 - c.actual, c.actual - c.forecast.p90, 0) &&
      c.penalty === 10 * c.miss && c.inside === (c.miss === 0) &&
      c.score === c.width + c.penalty && c.difference === c.score - c.baseline_score &&
      c.result === (c.difference < 0 ? "win" : c.difference > 0 ? "loss" : "tie") &&
      Number.isFinite(c.improvement_pct) && Number.isFinite(c.without_case_median_pct));
  }
  const s = d.summary;
  requireValid(d.cases.filter(r => r.result === "win").length === s.wins &&
    d.cases.filter(r => r.result === "loss").length === s.losses && s.wins + s.losses + s.ties === s.n &&
    d.cases.filter(r => r.inside).length === s.inside &&
    (d.cases.some(r => r.baseline_inside === null)
      ? s.baseline_inside === null : d.cases.filter(r => r.baseline_inside).length === s.baseline_inside) &&
    d.by_outcome.length === 2);
  const ks = d.borrowed;
  requireValid(d.historical_version === "freeze-3" && ks.state === "Kansas" && ks.choice === "adu" &&
    valid(triplet(ks.before)) && valid(triplet(ks.approximation)) && ks.within_ten_points <= ks.tested &&
    [ks.measured_reduction, ks.estimated_reduction].every(v => v > 0 && v < 1));
  const reach = d.reach;
  requireValid(reach.cities.length === 2 && reach.clock.included === null &&
    reach.draws > 0 && reach.model_code_sha256 === d.model_code_sha256 &&
    [reach.all_types.excluded, reach.all_types.included, reach.all_types.paired, reach.clock.excluded,
      ...reach.cities.map(c => c.paired)].every(valid));
  requireValid(d.bills.length === 2 && d.bills.every(b => valid(triplet(b.published)) &&
    b.planned === b.done + b.failed && b.joint.planned === b.joint.done + b.joint.failed &&
    b.one_at_a_time.length === b.single.planned &&
    b.one_at_a_time.every(t => t.forecast === null ? t.delta === null :
      valid(triplet(t.forecast)) && t.forecast.p50 - b.published.p50 === t.delta)));
  return d;
}
