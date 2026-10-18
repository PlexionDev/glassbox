/**
 * Turns a run's long_range_context block (E-094) into a bundle's long-range file.
 *
 * What: for each district (upper -> senate, lower -> house), the baseline status, first likely-surplus year and
 *       "short-term shortage, possible long-term surplus" note at the central release speed, plus the notes that fire
 *       with each reform scenario. Copies text and numbers only; computes nothing.
 * Why:  the district panel shows the note where the pre-registered rule fires (CLAUDE.md §18: every number
 *       comes from one run ID). Used by long-range-from-run.ts and build-bundles.ts.
 */
import { LONG_RANGE_LABEL, type LongRangeFile } from "../lib/contract.ts";

// Plain labels for the run's scenario ids: generic benchmarks, not the bills a bundle shows (E-094 review).
export const BENCHMARK_LABELS: Record<string, string> = {
  adu_benchmark: "the statewide ADU benchmark", missing_middle_benchmark: "the missing-middle benchmark", parking_benchmark: "the parking benchmark",
  tod_benchmark: "the transit-oriented benchmark", fee_benchmark: "the 50% fee-cut benchmark", fee_companion_documented_fees: "the fee cut on documented local fees",
};

type Flag = { status: string; first_likely_surplus_year: number | null };
export type RunDistrict = { district: string; counties?: { geoid: string; share_of_county: number }[]; variants: Record<string, Flag>; panel_note: string | null; panel_note_with_reform: Record<string, string> | null };
export type RunWithLongRange = { run_id: string; long_range_context?: { label?: string; districts?: Record<"upper" | "lower", RunDistrict[]> } };

/** District ids are the run's 3-digit codes ("001"); width re-pads them (0 = strip leading zeros, null = keep). */
export function idFormatter(width: number | null): (id: string) => string {
  return (id) => (width === null || !/^\d+$/.test(id) ? id : width === 0 ? String(Number(id)) : String(Number(id)).padStart(width, "0"));
}

export function longRangeFromRun(run: RunWithLongRange, width: number | null = null, source = "run"): LongRangeFile {
  const lr = run.long_range_context;
  if (!lr || lr.label !== LONG_RANGE_LABEL || !lr.districts) throw new Error(`${source}: no long_range_context block with the label "${LONG_RANGE_LABEL}"`);
  const fmt = idFormatter(width);
  const chamber = (ds: RunDistrict[]) => Object.fromEntries(ds.map((d) => [fmt(d.district), {
    status: d.variants.baseline!.status, first_likely_surplus_year: d.variants.baseline!.first_likely_surplus_year, note: d.panel_note,
    notes_with_reform: d.panel_note_with_reform ? Object.fromEntries(Object.entries(d.panel_note_with_reform).map(([k, t]) => [BENCHMARK_LABELS[k] ?? k, t])) : null,
  }]));
  return { label: LONG_RANGE_LABEL, experiment: "E-094", run_id: run.run_id, districts: { senate: chamber(lr.districts.upper), house: chamber(lr.districts.lower) } };
}
