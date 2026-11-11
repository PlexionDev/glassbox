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
 *                  T, so one component); the stage's share is roomShareWithSetbacks(room, g), g from
 *                  setbackRoomFactorDraws at the bills' setting (model/src/lotFit.ts), official settings otherwise;
 *           mm     0.115 acre (HB 2185, as Part A uses); the stage's share is the room share.
 *         Writes P10, P50, P90 and the central value (the room model without error, times g at central values = 1)
 *         per county and threshold, with the density class.
 * Output: validation/accuracy/e192/model_ranges.json (committed; model values only).
 * Usage:  node tools/f2_model_ranges.ts --registration <path> [--draws 5000]
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { param, type AssumptionFile } from "../model/src/assumptions.ts";
import { eligibleLots, roomShareCentral, roomShareWithSetbacks, type EligibilitySettings } from "../model/src/eligibility.ts";
import { drawParameters, streamSeed } from "../model/src/params.ts";
import { geometryAt, setbackRoomFactorDraws, smallestLotForAdu, SQFT_PER_ACRE } from "../model/src/lotFit.ts";
import { range } from "../model/src/stats.ts";

const { values } = parseArgs({ options: { registration: { type: "string" }, draws: { type: "string", default: "5000" }, out: { type: "string", default: "validation/accuracy/e192/model_ranges.json" }, "data-dir": { type: "string", default: "data/processed" } } });
const REG = values.registration ?? "validation/registrations/e192_registration.json";
const DRAWS = Number(values.draws), DATA = values["data-dir"]!;
const BILL_SETBACKS = "4 ft side and rear for ADUs (HB 2186, SB 1346)" as const;
const reg = JSON.parse(readFileSync(REG, "utf8"));
const sets: Record<string, string[]> = {};
for (const [name, key] of [["first_set", "first_set"], ["second_set", "second_set"]] as const)
  sets[name] = Object.values(reg.test_set[key].states as Record<string, { counties: string[] }>).flatMap((s) => s.counties);

const files = ["baseline", "eligibility"].map((n) => parseYaml(readFileSync(`assumptions/${n}.yaml`, "utf8")) as AssumptionFile);
const v = (f: AssumptionFile, id: string) => param(f, id).value as number;
const [base, elig] = files as [AssumptionFile, AssumptionFile];
const seed = v(base, "seed");
type ErrRow = { class: "rural" | "suburban" | "urban"; error: number };
const validation = JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8"));
const byClass = (e: ErrRow[]) => ({ rural: e.filter((x) => x.class === "rural").map((x) => x.error), suburban: e.filter((x) => x.class === "suburban").map((x) => x.error), urban: e.filter((x) => x.class === "urban").map((x) => x.error) });
const truth = new Set((JSON.parse(readFileSync("validation/eligible_lots_truth.json", "utf8")).rows as { geoid: string }[]).map((t) => t.geoid));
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
const g = { rural: setbackRoomFactorDraws(lp, "rural", BILL_SETBACKS, DRAWS), suburban: setbackRoomFactorDraws(lp, "suburban", BILL_SETBACKS, DRAWS), urban: setbackRoomFactorDraws(lp, "urban", BILL_SETBACKS, DRAWS) };
const r4 = (x: number) => Number(x.toFixed(4));
const out: Record<string, Record<string, unknown>> = {};
for (const [setName, counties] of Object.entries(sets)) {
  out[setName] = {};
  for (const geoid of counties) {
    if (truth.has(geoid)) throw new Error(`f2 model ranges: ${geoid} has a truth row; an evidence county must not`);
    const a = acs.get(geoid), l = land.get(geoid);
    if (!a || !l) throw new Error(`f2 model ranges: no ACS or land row for ${geoid}`);
    const det = a.units_1_detached ?? 0, att = a.units_1_attached ?? 0, hu = a.housing_units ?? 0;
    const pr = { acsDetached: det, housingUnits: hu, attachedShare: det + att > 0 ? att / (det + att) : 0, density: l > 0 ? hu / l : 0, pre1940: a.year_built_total ? (a.built_1939_earlier ?? 0) / a.year_built_total : 0 };
    const e = eligibleLots(pr, settings, DRAWS, streamSeed(seed, `eligible_lots|${geoid}`));
    const adu = roomShareWithSetbacks(e.roomShare, g[e.densityClass]);
    const c0 = roomShareCentral(pr.density, pr.pre1940, rc);
    const ra = range(adu), rm = range(e.roomShare);
    out[setName][geoid] = { density_class: e.densityClass, central: r4(c0),
      adu: { p10: r4(ra.p10), p50: r4(ra.p50), p90: r4(ra.p90) }, mm: { p10: r4(rm.p10), p50: r4(rm.p50), p90: r4(rm.p90) } };
  }
}
mkdirSync("validation/accuracy/e192", { recursive: true });
writeFileSync(values.out!, JSON.stringify({
  what: "E-192 (F2): the Fits stage's room share per evidence county, P10, P50, P90 over the run's draws, and the central value; model only, no parcel value (tools/f2_model_ranges.ts, D-391)",
  draws: DRAWS, seed, registration: REG,
  thresholds: { adu: { sqft: Number(tAdu.sqft.toFixed(2)), acres: Number((tAdu.sqft / SQFT_PER_ACRE).toFixed(5)), binding: tAdu.binding, setting: BILL_SETBACKS, stage: "roomShareWithSetbacks(room, g)" },
    mm: { sqft: Number((0.115 * SQFT_PER_ACRE).toFixed(2)), acres: 0.115, stage: "room share" } },
  central_rule: "the room model without error (roomShareCentral); g = 1 at central values (group F test), so the same for both thresholds",
  sets: out,
}, null, 1) + "\n");
console.log(`${values.out}: ${Object.values(out).reduce((n, s) => n + Object.keys(s).length, 0)} counties`);
