/**
 * E-192 (F2) model side: the Fits stage's room share and its 80% range per evidence county, from the model only
 * (D-391; registration validation/registrations/e192_registration.json). No parcel value is read: evidence counties
 * have no row in validation/eligible_lots_truth.json (the registration's pool rule), and this script refuses any
 * county that has one.
 *
 * What:   For each county of the first and second evidence sets, eligibleLots (model/src/eligibility.ts) with the
 *         settings cli/run.ts builds and its seed stream eligible_lots|<geoid>, 5,000 draws: the room share per draw
 *         (lots of at least ~5,000 sq ft, density and housing-age model with the class's validation errors). Two
 *         thresholds, as the registration fixes them:
 *           adu    T = smallestLotForAdu at the bills' setbacks and central geometry (HB 2186 and SB 1346 give the same
 *                  T, so one component); the stage's share is the share of lots at or above T_adu at the bills'
 *                  setting, min(1, room x S(T_adu) / S(0.115 acre)) with T_adu fixed at central geometry in every draw (the
 *                  measurement's threshold), from the class lot bins (log-uniform within bins, shareAtLeast; D-391);
 *           mm     0.115 acre (HB 2185, as Part A uses); the stage's share is the room share.
 *         Writes P10, P50, P90 and the central values (mm: the room model without error; adu: that times S(T_adu) / S(0.115 acre))
 *         per county and threshold, with the density class.
 * Output: validation/accuracy/e192/model_ranges.json (committed; model values only).
 * Usage:  node tools/f2_model_ranges.ts --registration <path> [--draws 5000]       (evidence counties -> model_ranges.json)
 *         node tools/f2_model_ranges.ts --dev [--draws 5000]                       (truth counties -> dev_ranges.json, G-E)
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { param, type AssumptionFile } from "../model/src/assumptions.ts";
import { eligibleLots, roomShareCentral, roomShareWithSetbacks, type DensityClass, type EligibilitySettings } from "../model/src/eligibility.ts";
import { drawParameters, streamSeed } from "../model/src/params.ts";
import { makeRng } from "../model/src/rng.ts";
import { binsForClass, geometryAt, shareAtLeast, smallestLotForAdu, SQFT_PER_ACRE } from "../model/src/lotFit.ts";
import { range } from "../model/src/stats.ts";

const { values } = parseArgs({ options: { registration: { type: "string" }, draws: { type: "string", default: "5000" }, out: { type: "string" }, "data-dir": { type: "string", default: "data/processed" }, dev: { type: "boolean", default: false } } });
// Development mode (G-E): the D-042/D-046 truth counties with lot-size bins (already seen; development use allowed),
// written only to dev_ranges.json; the registered mode writes only model_ranges.json and refuses any truth-row county.
const DEV = values.dev!;
const MODEL_OUT = "validation/accuracy/e192/model_ranges.json", DEV_OUT = "validation/accuracy/e192/dev_ranges.json";
const OUT = values.out ?? (DEV ? DEV_OUT : MODEL_OUT);
if (DEV && OUT.replace(/^\.\//, "") !== DEV_OUT) throw new Error(`f2 model ranges: development mode writes only ${DEV_OUT}`);
if (!DEV && OUT.replace(/^\.\//, "") !== MODEL_OUT) throw new Error(`f2 model ranges: the registered mode writes only ${MODEL_OUT}`);
const REG = values.registration ?? "validation/registrations/e192_registration.json";
const DRAWS = Number(values.draws), DATA = values["data-dir"]!;
const BILL_SETBACKS = "4 ft side and rear for ADUs (HB 2186, SB 1346)" as const;
const sets: Record<string, string[]> = {};
const truthRows = JSON.parse(readFileSync("validation/eligible_lots_truth.json", "utf8")).rows as { geoid: string; lot_bins_acres?: unknown }[];
if (DEV) {
  sets.development = [...new Set(truthRows.filter((t) => t.lot_bins_acres).map((t) => t.geoid))].sort();
} else {
  const reg = JSON.parse(readFileSync(REG, "utf8"));
  for (const [name, key] of [["first_set", "first_set"], ["second_set", "second_set"]] as const)
    sets[name] = Object.values(reg.test_set[key].states as Record<string, { counties: string[] }>).flatMap((s) => s.counties);
}

const files = ["baseline", "eligibility"].map((n) => parseYaml(readFileSync(`assumptions/${n}.yaml`, "utf8")) as AssumptionFile);
const v = (f: AssumptionFile, id: string) => param(f, id).value as number;
const [base, elig] = files as [AssumptionFile, AssumptionFile];
const seed = v(base, "seed");
type ErrRow = { class: "rural" | "suburban" | "urban"; error: number };
const validation = JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8"));
const byClass = (e: ErrRow[]) => ({ rural: e.filter((x) => x.class === "rural").map((x) => x.error), suburban: e.filter((x) => x.class === "suburban").map((x) => x.error), urban: e.filter((x) => x.class === "urban").map((x) => x.error) });
const truth = new Set(truthRows.map((t) => t.geoid));
// D-438: the truth-row refusal runs before any data table is read, so it holds (and its test runs) on a checkout without
// data/processed; the same check stays in the loop below.
if (!DEV) for (const geoid of Object.values(sets).flat()) if (truth.has(geoid)) throw new Error(`f2 model ranges: ${geoid} has a truth row; an evidence county must not`);
const special = param(elig, "eligible_special_case_factor").distribution as { type: "uniform"; min: number; max: number };
const rc = [...validation.lot_room.coefficients, 0, 0].slice(0, 3) as [number, number, number];
// No parcel input and no state pooling: pooling moves lot counts only, and room draws come first from the same stream.
const settings: EligibilitySettings = {
  kByClass: { rural: v(elig, "eligible_k_rural"), suburban: v(elig, "eligible_k_suburban"), urban: v(elig, "eligible_k_urban") },
  suburbanFrom: v(elig, "density_suburban_from"), urbanFrom: v(elig, "density_urban_from"),
  lotErrorsByClass: byClass(validation.lot_count.errors), attachedDominantThreshold: v(elig, "eligible_attached_dominant_threshold"),
  denseCoreSfdShare: v(elig, "eligible_dense_core_sfd_share"), specialCaseFactor: { min: special.min, max: special.max },
  roomCoefficients: rc, roomErrorsByClass: byClass(validation.lot_room.errors),
};
const read = async <T>(t: string, cols: string[]) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${t}.parquet`), columns: cols })) as unknown as T[];
type Acs = { geoid: string; units_1_detached: number | null; units_1_attached: number | null; housing_units: number | null; built_1939_earlier: number | null; year_built_total: number | null };
const acs = new Map((await read<Acs>("acs5_housing", ["geoid", "units_1_detached", "units_1_attached", "housing_units", "built_1939_earlier", "year_built_total"])).map((r) => [r.geoid, r]));
const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
const lf = parseYaml(readFileSync("assumptions/levers/lot_fit.yaml", "utf8")) as AssumptionFile;
const lp = drawParameters([lf], lf.parameters.map((q) => q.id), DRAWS, seed);
const central = new Map(lf.parameters.map((q) => [q.id, Float64Array.of(q.value as number)]));
const tAdu = smallestLotForAdu(BILL_SETBACKS, geometryAt(central, 0));
// D-391 (second G-G review): E-192's ADU range uses a fixed T_adu (0.14918 acre, smallestLotForAdu at central geometry)
// in every draw, the threshold the measurement uses: room x S(T_adu) / S(0.115 acre) from the class bins (log-uniform
// within bins), capped at 1. The funnel's own ADU stage keeps T per draw (the model's geometry uncertainty); a per-draw
// T here added uncertainty the measured side does not have and widened the ADU range about 2.6 times.
// D-391 (coordinator ruling): the within-bin split is a model assumption with two named forms (lotFit.ts shareAtLeast's
// shape option), so its uncertainty belongs in the estimate: per draw the ratio is drawn uniformly between its
// log-uniform and uniform values (one stream per class); central_adu keeps the log-uniform value. Nothing here is
// estimated from development data.
const formRatio = (cls: DensityClass, d: number, shape: "log-uniform" | "uniform") => {
  const b = binsForClass(lp, cls, d);
  return shareAtLeast(b, tAdu.sqft, shape) / shareAtLeast(b, 0.115 * SQFT_PER_ACRE, shape);
};
const ratio = (cls: DensityClass) => {
  const rng = makeRng(streamSeed(seed, `f2_bin_shape|${cls}`));
  return Float64Array.from({ length: DRAWS }, (_, d) => {
    const a = formRatio(cls, d, "log-uniform"), b = formRatio(cls, d, "uniform");
    return a + (b - a) * rng();
  });
};
const g = { rural: ratio("rural"), suburban: ratio("suburban"), urban: ratio("urban") };
const centralRatio = (cls: DensityClass, shape: "log-uniform" | "uniform" = "log-uniform") => { const b = binsForClass(central, cls, 0); return shareAtLeast(b, tAdu.sqft, shape) / shareAtLeast(b, 0.115 * SQFT_PER_ACRE, shape); };
const r4 = (x: number) => Number(x.toFixed(4));
// ADU range width (coordinator ruling, D-391): k is calibrated on development data only, by the rule written into the
// registration first, with tools/f2_width_calibration.py (validation/accuracy/e192/width_calibration.json); both modes
// apply it unchanged: band [c (P10 / c)^k, min(1, c (P90 / c)^k)] around c = central_adu; the 0.115-acre range unchanged.
const CALIB = "validation/accuracy/e192/width_calibration.json";
const K = (() => {
  const f = JSON.parse(readFileSync(CALIB, "utf8")) as { k: number };
  if (!(f.k > 0)) throw new Error(`f2 model ranges: ${CALIB} has no k`);
  return f.k;
})();
const band = (c: number, p10: number, p90: number) => [c * Math.pow(p10 / c, K), Math.min(1, c * Math.pow(p90 / c, K))] as const;
const out: Record<string, Record<string, unknown>> = {};
const skipped: string[] = [];
for (const [setName, counties] of Object.entries(sets)) {
  out[setName] = {};
  for (const geoid of counties) {
    if (!DEV && truth.has(geoid)) throw new Error(`f2 model ranges: ${geoid} has a truth row; an evidence county must not`);
    const a = acs.get(geoid), l = land.get(geoid);
    if (!a || !l) { if (DEV) { skipped.push(geoid); continue; } throw new Error(`f2 model ranges: no ACS or land row for ${geoid}`); }
    const det = a.units_1_detached ?? 0, att = a.units_1_attached ?? 0, hu = a.housing_units ?? 0;
    const pr = { acsDetached: det, housingUnits: hu, attachedShare: det + att > 0 ? att / (det + att) : 0, density: l > 0 ? hu / l : 0, pre1940: a.year_built_total ? (a.built_1939_earlier ?? 0) / a.year_built_total : 0 };
    const e = eligibleLots(pr, settings, DRAWS, streamSeed(seed, `eligible_lots|${geoid}`));
    const adu = roomShareWithSetbacks(e.roomShare, g[e.densityClass]);
    const c0 = roomShareCentral(pr.density, pr.pre1940, rc);
    const cAdu = Math.min(1, c0 * centralRatio(e.densityClass));
    const ra = range(adu), rm = range(e.roomShare);
    const cR = r4(cAdu), [lo, hi] = band(cR, r4(ra.p10), r4(ra.p90));  // the band from the stored (rounded) values, as the calibration reads them
    out[setName][geoid] = { density_class: e.densityClass, central: r4(c0), central_adu: cR,
      adu: { p10: r4(lo), p50: r4(ra.p50), p90: r4(hi) },  // exactly the registered band (tools/f2_width_calibration.py band); P50 reported as drawn
      adu_unwidened: { p10: r4(ra.p10), p50: r4(ra.p50), p90: r4(ra.p90) },
      adu_draw_bounds: { min: r4(Math.min(...adu)), max: r4(Math.max(...adu)) }, mm: { p10: r4(rm.p10), p50: r4(rm.p50), p90: r4(rm.p90) } };
  }
}
mkdirSync("validation/accuracy/e192", { recursive: true });
writeFileSync(OUT, JSON.stringify({
  what: DEV ? "E-192 (F2) development ranges (G-E): the Fits room share per D-042/D-046 truth county with lot-size bins (already seen; development use allowed), model only; never the evidence file (tools/f2_model_ranges.ts --dev, D-391)"
    : "E-192 (F2): the Fits stage's room share per evidence county, P10, P50, P90 over the run's draws, and the central value; model only, no parcel value (tools/f2_model_ranges.ts, D-391)",
  draws: DRAWS, seed, ...(DEV ? { mode: "development", skipped_no_acs_or_land: skipped } : { registration: REG }),
  adu_width: { k: K, calibration: CALIB, rule: "adu p10 and p90 = [c (P10 / c)^k, min(1, c (P90 / c)^k)] around c = central_adu from adu_unwidened, exactly the calibration tool's band; adu p50 = the drawn median; the 0.115-acre range (mm) unchanged" },
  thresholds: { adu: { sqft: Number(tAdu.sqft.toFixed(2)), acres: Number((tAdu.sqft / SQFT_PER_ACRE).toFixed(5)), binding: tAdu.binding, setting: BILL_SETBACKS, stage: "min(1, room x r), r = S(T_adu) / S(0.115 acre) from the class bins drawn uniformly between its log-uniform and uniform within-bin values, T_adu fixed in every draw (D-391)",
    ratio_by_form: Object.fromEntries((["rural", "suburban", "urban"] as const).map((c) => [c, { "log-uniform": Number(centralRatio(c).toFixed(6)), uniform: Number(centralRatio(c, "uniform").toFixed(6)) }])) },
    mm: { sqft: Number((0.115 * SQFT_PER_ACRE).toFixed(2)), acres: 0.115, stage: "room share" } },
  central_rule: "mm: the room model without error (roomShareCentral); adu: that times S(T_adu) / S(0.115 acre) from the class bins, log-uniform within bins, capped at 1",
  sets: out,
}, null, 1) + "\n");
console.log(`${OUT}: ${Object.values(out).reduce((n, s) => n + Object.keys(s).length, 0)} counties`);
