/**
 * Writes a bundle's long-range file (E-094) from a run's long_range_context block.
 *
 * What: for each district (upper -> senate, lower -> house), the baseline status, first likely-surplus year and
 *       "short-term shortage, possible long-term surplus" note at the central release speed, plus the notes that fire
 *       with each reform scenario. Copies text and numbers only; computes nothing.
 * Why:  the district panel shows the note where the pre-registered rule fires (CLAUDE.md §18: every number
 *       comes from one run ID).
 * Run:  node app/scripts/long-range-from-run.ts <run_<fips>.json> <out long-range.json> [--id-width N]
 *       District ids are the run's 3-digit codes ("001"); --id-width N re-pads them to match a bundle's ids
 *       (0 = strip leading zeros).
 */
import { readFileSync, writeFileSync } from "node:fs";
import { LONG_RANGE_LABEL } from "../lib/contract.ts";

const [runPath, outPath, ...rest] = process.argv.slice(2);
if (!runPath || !outPath) throw new Error("usage: node app/scripts/long-range-from-run.ts <run.json> <out.json> [--id-width N]");
const wi = rest.indexOf("--id-width");
const width = wi >= 0 ? Number(rest[wi + 1]) : null;
const fmt = (id: string): string => (width === null || !/^\d+$/.test(id) ? id : width === 0 ? String(Number(id)) : String(Number(id)).padStart(width, "0"));
// Plain labels for the run's scenario ids: generic benchmarks, not the bills a bundle shows (E-094 review).
const LABELS: Record<string, string> = {
  adu_benchmark: "the statewide ADU benchmark", missing_middle_benchmark: "the missing-middle benchmark", parking_benchmark: "the parking benchmark",
  tod_benchmark: "the transit-oriented benchmark", fee_benchmark: "the 50% fee-cut benchmark", fee_companion_documented_fees: "the fee cut on documented local fees",
};

type Flag = { status: string; first_likely_surplus_year: number | null };
type D = { district: string; variants: Record<string, Flag>; panel_note: string | null; panel_note_with_reform: Record<string, string> | null };
const run = JSON.parse(readFileSync(runPath, "utf8")) as { run_id: string; long_range_context?: { label?: string; districts?: Record<"upper" | "lower", D[]> } };
const lr = run.long_range_context;
if (!lr || lr.label !== LONG_RANGE_LABEL || !lr.districts) throw new Error(`${runPath}: no long_range_context block with the label "${LONG_RANGE_LABEL}"`);
const chamber = (ds: D[]) => Object.fromEntries(ds.map((d) => [fmt(d.district), {
  status: d.variants.baseline!.status, first_likely_surplus_year: d.variants.baseline!.first_likely_surplus_year, note: d.panel_note, notes_with_reform: d.panel_note_with_reform ? Object.fromEntries(Object.entries(d.panel_note_with_reform).map(([k, t]) => [LABELS[k] ?? k, t])) : null,
}]));
writeFileSync(outPath, JSON.stringify({ label: LONG_RANGE_LABEL, experiment: "E-094", run_id: run.run_id, districts: { senate: chamber(lr.districts.upper), house: chamber(lr.districts.lower) } }) + "\n");
console.log(`long-range file written to ${outPath}`);
