/**
 * Part A eligible-lot stack, NEXT VERSION (E-185): L0, the universe, per PA county and draw.
 * Beside freeze-3; cli/run.ts, production and freeze-3 do not read it, and it does not import cli/run.ts.
 *
 * What:   L0 = eligibleLotsDraws from model/src/eligibility.ts with the settings cli/run.ts builds (D-042, D-043, D-057,
 *         E-119): county parcel counts where usable, else ACS detached homes x k with validated errors; the lot-room
 *         share per draw; the single-family-only zoning share per draw (D-045), used by step 1 for 2-6 unit bills. The registration keeps the universe unchanged (docs/ACCURACY-PARTA-REGISTRATION.md §0).
 * Inputs: data/processed/{acs5_housing, county_land_area}.parquet; assumptions/*.yaml (base seed, eligibility);
 *         validation/eligible_lots_validation.json; validation/eligible_lots_truth.json.
 * Output: outputs/parta/l0_draws.json (git-ignored): per county geoid, name-free: density class, confidence, basis,
 *         ACS detached homes, L0 draws and room-share draws (rounded).
 * Usage:  node parta/l0.ts [--draws 400] [--data-dir data/processed]
 */

import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { param, type AssumptionFile } from "../model/src/assumptions.ts";
import { eligibleLots, zoningShare, type EligibilitySettings } from "../model/src/eligibility.ts";
import { makeRng, sample } from "../model/src/rng.ts";
import { streamSeed } from "../model/src/params.ts";

const { values } = parseArgs({ options: { draws: { type: "string", default: "400" }, "data-dir": { type: "string", default: "data/processed" }, out: { type: "string", default: "outputs/parta/l0_draws.json" } } });
const DRAWS = Number(values.draws), DATA = values["data-dir"]!, STATE = "42";
const files = readdirSync("assumptions").filter((f) => f.endsWith(".yaml")).sort().map((n) => parseYaml(readFileSync(`assumptions/${n}`, "utf8")) as AssumptionFile);
const file = (version: string) => files.find((f) => f.version.startsWith(version))!;
const v = (f: AssumptionFile, id: string) => param(f, id).value as number;
const base = file("baseline"), elig = file("eligibility");
const seed = v(base, "seed");
const read = async <T>(t: string, cols: string[]) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${t}.parquet`), columns: cols })) as unknown as T[];

type ErrRow = { class: "rural" | "suburban" | "urban"; error: number };
const validation = JSON.parse(readFileSync("validation/eligible_lots_validation.json", "utf8"));
const byClass = (e: ErrRow[]) => ({ rural: e.filter((x) => x.class === "rural").map((x) => x.error), suburban: e.filter((x) => x.class === "suburban").map((x) => x.error), urban: e.filter((x) => x.class === "urban").map((x) => x.error) });
type Truth = { geoid: string; truth_definition: string; sf_parcels: number | null; confidence: string; terms: string; lot_bins_acres: Record<string, number> | null };
const truth = (JSON.parse(readFileSync("validation/eligible_lots_truth.json", "utf8")) as { rows: Truth[] }).rows;
const usableTruth = new Map(truth.filter((t) => t.truth_definition === "single_family_detached" && t.sf_parcels != null && t.terms !== "restricted" && ["high", "medium"].includes(t.confidence)).map((t) => [t.geoid, t.sf_parcels!]));
const usableRoom = new Map(truth.filter((t) => usableTruth.has(t.geoid) && t.lot_bins_acres).flatMap((t) => {
  const b = t.lot_bins_acres!; const known = b.lt_0115! + b.b0115_025! + b.b025_1! + b.b1_10! + b.ge_10!;
  return known >= 0.8 * t.sf_parcels! ? [[t.geoid, 1 - b.lt_0115! / known] as [string, number]] : [];
}));
// E-119 state pooling, as cli/run.ts applies it when the assumption is on.
const pooling = elig.parameters.some((q) => q.id === "eligible_lot_state_pooling") && v(elig, "eligible_lot_state_pooling") === 1;
let statePooling: EligibilitySettings["statePooling"];
if (pooling) {
  const sp = validation.lot_count.state_pooling;
  const own = Object.values(sp.states as Record<string, { fips: string; shift: number; variance: number }>).find((x) => x.fips === STATE);
  const zRng = makeRng(streamSeed(seed, "eligible_lot_state_shift"));
  const z = new Float64Array(DRAWS);
  for (let d = 0; d < DRAWS; d++) z[d] = sample({ type: "normal", mean: 0, sd: 1 }, 0, zRng);
  statePooling = { shift: own?.shift ?? 0, variance: own?.variance ?? sp.between_state_variance, withinErrorsByClass: byClass(sp.within_errors), z };
}
const special = param(elig, "eligible_special_case_factor").distribution as { type: "uniform"; min: number; max: number };
const rc = [...validation.lot_room.coefficients, 0, 0].slice(0, 3);
const settings: EligibilitySettings = {
  kByClass: { rural: v(elig, "eligible_k_rural"), suburban: v(elig, "eligible_k_suburban"), urban: v(elig, "eligible_k_urban") },
  suburbanFrom: v(elig, "density_suburban_from"), urbanFrom: v(elig, "density_urban_from"),
  lotErrorsByClass: byClass(validation.lot_count.errors), attachedDominantThreshold: v(elig, "eligible_attached_dominant_threshold"),
  denseCoreSfdShare: v(elig, "eligible_dense_core_sfd_share"), specialCaseFactor: { min: special.min, max: special.max },
  roomCoefficients: [rc[0]!, rc[1]!, rc[2]!] as [number, number, number], roomErrorsByClass: byClass(validation.lot_room.errors),
  ...(statePooling ? { statePooling } : {}),
};
type Acs = { geoid: string; units_1_detached: number | null; units_1_attached: number | null; housing_units: number | null; built_1939_earlier: number | null; year_built_total: number | null };
const acs = await read<Acs>("acs5_housing", ["geoid", "units_1_detached", "units_1_attached", "housing_units", "built_1939_earlier", "year_built_total"]);
const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
// Single-family-only zoning share (D-045, D-057), as cli/run.ts draws it: own layer, else same-state siblings with the
// observed borrowing errors (validation/zoning_siblings.json, validation/zoning_validation.json).
const siblingRows = (JSON.parse(readFileSync("validation/zoning_siblings.json", "utf8")).rows as { geoid: string; unit: string; town?: string; use_as_sibling: boolean;
  share_sf_only: number; share_sf_only_low: number | null; share_sf_only_high: number | null }[])
  .filter((r) => r.use_as_sibling && r.geoid.startsWith(STATE))
  .map((r) => ({ geoid: r.unit === "county" ? r.geoid : `${r.geoid}:${r.town ?? "town"}`, share: r.share_sf_only, low: r.share_sf_only_low ?? r.share_sf_only, high: r.share_sf_only_high ?? r.share_sf_only }));
const zoningVal = JSON.parse(readFileSync("validation/zoning_validation.json", "utf8")) as { by_state: Record<string, { counties: { error: number }[] }> };
const zoningBorrowErrors = Object.values(zoningVal.by_state).flatMap((st) => st.counties.map((e) => e.error)).filter((e) => Number.isFinite(e));
const out: Record<string, unknown> = {};
for (const a of acs.filter((r) => r.geoid.length === 5 && r.geoid.startsWith(STATE)).sort((x, y) => x.geoid.localeCompare(y.geoid))) {
  const l = land.get(a.geoid) ?? 0, det = a.units_1_detached ?? 0, att = a.units_1_attached ?? 0, hu = a.housing_units ?? 0;
  const pr = { acsDetached: det, housingUnits: hu, attachedShare: det + att > 0 ? att / (det + att) : 0, density: l > 0 ? hu / l : 0,
    pre1940: a.year_built_total ? (a.built_1939_earlier ?? 0) / a.year_built_total : 0 };
  const e = eligibleLots({ ...pr, parcelCount: usableTruth.get(a.geoid), parcelRoomShare: usableRoom.get(a.geoid) }, settings, DRAWS, streamSeed(seed, `eligible_lots|${a.geoid}`));
  // A4 proxy mode (registration §5): the same county as if it had no parcels (national estimate), fixed before any
  // Part A measured value is read.
  const np = eligibleLots(pr, settings, DRAWS, streamSeed(seed, `eligible_lots|${a.geoid}`));
  const z = zoningShare(a.geoid, siblingRows, DRAWS, streamSeed(seed, `zoning_share|${a.geoid}`), zoningBorrowErrors);
  out[a.geoid] = { zoning_basis: z.basis, sf_only_share: [...z.draws].map((x) => Number(x.toFixed(5))), density_class: e.densityClass, confidence: e.confidence, basis: e.basis, acs_detached: det, housing_units: hu, density: Number(pr.density.toFixed(3)),
    pre1940: Number(pr.pre1940.toFixed(5)), l0: [...e.draws].map((x) => Math.round(x)), room_share: [...e.roomShare].map((x) => Number(x.toFixed(5))),
    l0_no_parcels: [...np.draws].map((x) => Math.round(x)), room_share_no_parcels: [...np.roomShare].map((x) => Number(x.toFixed(5))) };
}
mkdirSync("outputs/parta", { recursive: true });
writeFileSync(values.out!, JSON.stringify({ what: "Part A L0 universe per PA county and draw (next version; E-185)", draws: DRAWS, seed, counties: out }) + "\n");
console.log(`${values.out}: ${Object.keys(out).length} counties x ${DRAWS} draws`);
