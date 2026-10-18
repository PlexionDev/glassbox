/**
 * Writes a bundle's long-range file (E-094) from a run's long_range_context block (logic in long-range-lib.ts).
 *
 * Run:  node app/scripts/long-range-from-run.ts <run_<fips>.json> <out long-range.json> [--id-width N]
 *       District ids are the run's 3-digit codes ("001"); --id-width N re-pads them to match a bundle's ids
 *       (0 = strip leading zeros).
 */
import { readFileSync, writeFileSync } from "node:fs";
import { longRangeFromRun, type RunWithLongRange } from "./long-range-lib.ts";

const [runPath, outPath, ...rest] = process.argv.slice(2);
if (!runPath || !outPath) throw new Error("usage: node app/scripts/long-range-from-run.ts <run.json> <out.json> [--id-width N]");
const wi = rest.indexOf("--id-width");
const width = wi >= 0 ? Number(rest[wi + 1]) : null;
const run = JSON.parse(readFileSync(runPath, "utf8")) as RunWithLongRange;
writeFileSync(outPath, JSON.stringify(longRangeFromRun(run, width, runPath)) + "\n");
console.log(`long-range file written to ${outPath}`);
