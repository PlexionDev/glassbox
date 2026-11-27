/**
 * Per-district increments (D-205, Paul 2026-10-19: "each bill's estimated homes added per legislative district ... is
 * required now"): for every scenario in a run, the homes it adds over the five years in each state House (lower) and
 * state Senate (upper) district, with p10 / p50 / p90, and each district's shortage balance 2027–2031 without and with it.
 *
 * Allocation: each county's five-year increment, draw by draw, times the district's share of the county, summed over the
 * district's county parts, so the percentiles are true district percentiles and districts add to the state draw by draw.
 *   shares   the ones the district shortage balance already uses (long-range block): the district part's share of the
 *            county's ACS 2020–2024 population (B01001 county parts, summary levels 612 / 622);
 *   except   in a county holding a basis place (D-229: every place any bill run for the state excludes, read from
 *            bills/definitions; Pennsylvania: Philadelphia, Pittsburgh), one allocation basis for every run, so bills
 *            with nested reach are allocated alike:
 *            - a run that excludes the place (--exclude-places, e.g. SB 1346), whose county increment already leaves
 *              it out: the district part's share of the county's 2020 census population OUTSIDE the basis places
 *              (2020 blocks, sld_block_assignment, D-081), so a district wholly inside gets exactly 0 and no range;
 *            - a run that reaches the place (e.g. HB 2186): the county increment is split by the excluding run's own
 *              reach share (the county's single-family detached homes outside the places for lot-based scenarios, all
 *              homes for parking, fees, the approval clock, single stair and manufactured housing; ACS B25024), the
 *              outside part shared out exactly as above and the inside part by 2020 population inside the places.
 *            So where a county's increment is proportional to its reach share, a bill reaching a superset of places
 *            never shows fewer homes in a district (tests/model/district-increments.test.ts). Exceptions: parameters
 *            that differ between the bills (e.g. SB 1346's clock), and the ADU scenarios, whose local-law town mix is
 *            renormalised over the reached towns (cli/run.ts), so their increment is not exactly proportional; the
 *            real bill runs are checked instead (the same test file; required by make freeze-regenerate).
 * Balance:  each district's 2027–2031 balance under current law (the long-range block's district balance, central release
 *           speed) and with each scenario = that draw + the district's increment draw (the balance's reform term over
 *           2027–2031 is the scenario's increment), so with- and without-bill columns differ by exactly the increment.
 * Station:  D-444: transit-oriented homes (STATION_AREA_SCENARIOS) are shared out by station-area homes instead
 *           (stationAreaShares), the funnel's basis, so a district with no station area gets none.
 * Limits:   other scenarios' districts get county figures shared out by population: a county's homes are spread evenly over its people, not
 *           located where lots are (no sub-county model); ACS and 2020 block shares differ slightly; districts
 *           are the current plans (TIGER 2026, D-081); city (--place) results are not split by district.
 */

import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { asyncBufferFromFile, parquetMetadataAsync, parquetReadObjects } from "hyparquet";
import { makeRng, range, streamSeed, type ExcludedPlace, type Rng } from "../model/index.ts";
import { componentSplit, type Grid } from "./district-split-e181.ts";

/** Gamma(shape, 1) draw (Marsaglia and Tsang; shape < 1 by the boost U^(1/shape)). */
function gammaDraw(shape: number, rng: Rng): number {
  if (!(shape > 0)) return 0;
  if (shape < 1) return gammaDraw(shape + 1, rng) * Math.pow(1 - rng(), 1 / shape);
  const d = shape - 1 / 3, c = 1 / Math.sqrt(9 * d);
  for (;;) {
    let x: number, v: number;
    do {
      const u1 = 1 - rng(), u2 = rng();
      x = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
      v = 1 + c * x;
    } while (v <= 0);
    v = v * v * v;
    const u = 1 - rng();
    if (Math.log(u) < 0.5 * x * x + d - d * v + d * Math.log(v)) return d * v;
  }
}

/** E-172 (D-241): within-county allocation uncertainty. A county's draws are split over its district parts by
 *  Dirichlet weights with mean equal to the parts' shares and concentration kappa (validation/district_allocation.json,
 *  pipeline/district_allocation.py), so the parts still add to the county draw by draw. */
export interface AllocationUncertainty {
  kappa: (county: string) => number; seed: number;
  /** E-176 hurdle: P(a part gets none of the county's homes) = 1 / (1 + exp(-(a + b ln(expected homes)))), expected homes =
   *  share x the county draw; the rest split by Dirichlet(kappa x renormalised shares) over the parts that get some; when
   *  every part draws zero, the fixed shares (registered). Absent = the plain Dirichlet (E-172). */
  zeroLogit?: (county: string) => [number, number];
  experiment?: string;
  /** E-181 (D-269), applied only once adopted (registered `change`): each county's draw split over its district parts
   *  by componentSplit (cli/district-split-e181.ts, the scored function) with the parts' mean shares from where homes
   *  were built and the measured-error grids of the county's density class (validation/district_allocation_e181/<state>.json).
   *  A county without place rows splits its district parts' fixed shares the same way. */
  e181?: { counties: Map<string, E181County>; grids: (cls: string) => Grid[] };
}

/** E-181: per chamber, each district part's mean share, by D-229 component ("all"; or "out" and "in" in a basis county). */
export interface E181County { class: string; parts: Record<Chamber, Record<string, Partial<Record<"all" | "out" | "in", number>>>> }

/** E-181: the uniform of one district part in draw d, keyed by chamber, county, component, district and draw (registered
 *  common random numbers: shared by every scenario and bill of a run). */
export const e181Uniform = (seed: number, ch: Chamber, county: string, comp: string, district: string, d: number): number =>
  makeRng(streamSeed(seed, `e181:${ch}:${county}:${comp}:${district}:${d}`))();

/** E-181: the components of a county's split for one scenario: which mean shares, and each component's mass.
 *  all: every part, mass 1; excluded (the run leaves the basis places out): the outside parts, mass 1; split (the run
 *  reaches them): outside parts with mass f and inside parts with mass 1 - f, f the run's reach share (D-229). */
export function e181Components(c: Record<string, Partial<Record<"all" | "out" | "in", number>>>, mode: "all" | "excluded" | "split", f: number):
  { comp: "all" | "out" | "in"; districts: string[]; m: number[]; mass: number }[] {
  const pick = (k: "all" | "out" | "in", sum?: boolean) => {
    const ds = Object.keys(c).sort().filter((d) => (sum ? (c[d]!.all ?? 0) + (c[d]!.out ?? 0) + (c[d]!.in ?? 0) : c[d]![k] ?? 0) > 0);
    return { districts: ds, m: ds.map((d) => (sum ? (c[d]!.all ?? 0) + (c[d]!.out ?? 0) + (c[d]!.in ?? 0) : c[d]![k]!)) };
  };
  if (mode === "excluded") return [{ comp: "out", ...pick("out"), mass: 1 }];
  if (mode === "split") return [{ comp: "out", ...pick("out"), mass: f }, { comp: "in", ...pick("in"), mass: 1 - f }];
  return [{ comp: "all", ...pick("all", true), mass: 1 }];
}

export type Chamber = "upper" | "lower";
export type Shares = Record<Chamber, { district: string; parts: { county: string; share: number; pop?: number }[] }[]>;
type R = { p10: number; p50: number; p90: number };

const r0 = (x: R): R => ({ p10: Math.round(x.p10), p50: Math.round(x.p50), p90: Math.round(x.p90) });

export type PlaceShares = Record<Chamber, Map<string, Map<string, number>>>;

/** D-229: the basis places for a state's district allocation, every place any bill run for the state excludes
 *  (the --exclude-places of each command in bills/definitions/*.json naming --state <fips>). */
export function basisPlaces(stateFips: string, defsDir = "bills/definitions"): { place: string; county: string }[] {
  if (!existsSync(defsDir)) return []; // a package without bill definitions (replication bundles): no basis places
  const seen = new Map<string, { place: string; county: string }>();
  const walk = (x: unknown): void => {
    if (typeof x === "string") {
      if (!new RegExp(`--state ${stateFips}(\\s|$)`).test(x)) return;
      const m = /--exclude-places ([0-9:,]+)/.exec(x);
      for (const e of m ? m[1]!.split(",").filter(Boolean) : []) { const [place, county] = e.split(":"); if (place && county) seen.set(e, { place, county }); }
    } else if (Array.isArray(x)) x.forEach(walk);
    else if (x && typeof x === "object") Object.values(x).forEach(walk);
  };
  for (const f of readdirSync(defsDir).filter((f) => f.endsWith(".json")).sort()) walk(JSON.parse(readFileSync(`${defsDir}/${f}`, "utf8")));
  return [...seen.values()].sort((a, b) => (a.place < b.place ? -1 : 1));
}

/** Per county (with an excluded place) and chamber: district -> share of the county's 2020 population outside the excluded places. */
export async function outsidePlaceShares(dir: string, exclude: { place: string; county: string }[]): Promise<PlaceShares> {
  return (await placeSplitShares(dir, exclude)).outside;
}

/** D-381: the frozen 2020 block to county subdivision map (adapters/national/census_cousub_reach.py `blocks`), read only
 *  when an exclusion names a 10-digit county subdivision code; its SHA-256 must match data/frozen/manifest.json. */
export const BLOCK_COUSUB_FILE = "data/frozen/census_cousub_reach/block_cousub_pa.parquet";

async function blockCousubs(path: string, counties: string[]): Promise<Map<string, string>> {
  const entry = (JSON.parse(readFileSync("data/frozen/manifest.json", "utf8")) as { files: { file: string; sha256: string }[] }).files.find((f) => f.file === path);
  if (!entry) throw new Error(`district allocation: ${path} is not listed in data/frozen/manifest.json`);
  if (createHash("sha256").update(readFileSync(path)).digest("hex") !== entry.sha256) throw new Error(`district allocation: ${path} does not match its SHA-256 in data/frozen/manifest.json`);
  const rows = (await parquetReadObjects({ file: await asyncBufferFromFile(path), columns: ["block", "cousub"] })) as unknown as { block: string; cousub: string }[];
  const out = new Map<string, string>();
  for (const r of rows) if (counties.includes(r.block.slice(0, 5))) out.set(r.block, r.cousub);
  return out;
}

/** Per county holding one of the places, and chamber: district -> share of the county's 2020 population outside the
 *  places (outside) and inside them (inside). A place is a 7-digit place code (2020 blocks' place) or, D-381, a 10-digit
 *  county subdivision code (state + county + county subdivision; the blocks' county subdivision from BLOCK_COUSUB_FILE).
 *  With 7-digit places only, the map is not read and the shares are computed exactly as before.
 *  D-388 (lever opt_out, floor clause): a 10-digit code may carry `weight` in (0, 1], the share of its population that
 *  is excluded (1 minus the floor); its blocks count weight x pop inside and (1 minus weight) x pop outside, so an
 *  opted-out town keeps the floor share of its districts' allocation. Weight 1 (the default) is the full exclusion,
 *  computed exactly as before. */
export async function placeSplitShares(dir: string, exclude: { place: string; county: string; weight?: number }[], blockCousubFile = BLOCK_COUSUB_FILE): Promise<{ outside: PlaceShares; inside: PlaceShares }> {
  const out: PlaceShares = { upper: new Map(), lower: new Map() };
  const ins: PlaceShares = { upper: new Map(), lower: new Map() };
  if (!exclude.length) return { outside: out, inside: ins };
  const counties = [...new Set(exclude.map((e) => e.county))].sort();
  for (const e of exclude) {
    if (!(/^\d{7}$/.test(e.place) || (/^\d{10}$/.test(e.place) && e.place.slice(0, 5) === e.county))) {
      throw new Error(`district allocation: ${e.place}:${e.county} is neither a 7-digit place nor a 10-digit county subdivision of that county`);
    }
  }
  const places = new Set(exclude.filter((e) => e.place.length === 7).map((e) => e.place));
  const parts = new Set(exclude.filter((e) => e.place.length === 10).map((e) => e.place));
  const partWeight = new Map<string, number>();
  for (const e of exclude) {
    if (e.weight === undefined) continue;
    if (e.place.length !== 10) throw new Error(`district allocation: ${e.place}:${e.county}: a partial exclusion weight is for 10-digit county subdivision codes only`);
    if (!(e.weight > 0 && e.weight <= 1)) throw new Error(`district allocation: ${e.place}:${e.county}: weight must lie in (0, 1]`);
    if (partWeight.has(e.place) && partWeight.get(e.place) !== e.weight) throw new Error(`district allocation: ${e.place} is given two different weights`);
    partWeight.set(e.place, e.weight);
  }
  const cousubOf = parts.size ? await blockCousubs(blockCousubFile, counties.filter((c) => [...parts].some((p) => p.startsWith(c)))) : undefined;
  const file = await asyncBufferFromFile(`${dir}/districts/sld_block_assignment.parquet`);
  const meta = await parquetMetadataAsync(file);
  const bi = meta.schema.slice(1).findIndex((s) => s.name === "block");
  const cols = ["block", "county", "place", "pop", "sldu_district", "sldl_district"];
  type Row = { block: string; county: string; place: string | null; pop: number | bigint; sldu_district: string | null; sldl_district: string | null };
  const rows: Row[] = [];
  let start = 0;
  for (const g of meta.row_groups) {
    const n = Number(g.num_rows);
    const s = bi >= 0 ? g.columns[bi]?.meta_data?.statistics : undefined;
    const min = s?.min_value ?? s?.min, max = s?.max_value ?? s?.max;
    const hit = min === undefined || max === undefined || counties.some((c) => String(max) >= c && String(min) <= `${c}~`);
    if (hit) for (const r of (await parquetReadObjects({ file, columns: cols, rowStart: start, rowEnd: start + n })) as unknown as Row[]) if (counties.includes(r.county)) rows.push(r);
    start += n;
  }
  for (const c of counties) {
    for (const [target, keep] of [[out, false], [ins, true]] as const) {
      // excluded share of a block: 1 in a place or a fully excluded part, the part's weight if partial, else 0
      const excl = (r: Row): number => {
        if (places.has(String(r.place ?? ""))) return 1;
        if (cousubOf === undefined) return 0;
        const code = `${r.county}${cousubOf.get(r.block) ?? ""}`;
        return parts.has(code) ? (partWeight.get(code) ?? 1) : 0;
      };
      if (cousubOf) for (const r of rows) if (r.county === c && [...parts].some((p) => p.startsWith(c)) && !cousubOf.has(r.block)) throw new Error(`district allocation: block ${r.block} is not in ${blockCousubFile}`);
      // population counted on this side: the whole block when it lies wholly on it (as before), the weighted part if partial
      const side = (r: Row): number => { const w = excl(r); return keep ? w : 1 - w; };
      const sel = rows.filter((r) => r.county === c && side(r) > 0);
      const popOf = (r: Row): number => { const f = side(r); return f === 1 ? Number(r.pop) : Number(r.pop) * f; };
      const tot = sel.reduce((a, r) => a + popOf(r), 0);
      for (const [ch, col] of [["upper", "sldu_district"], ["lower", "sldl_district"]] as const) {
        const m = new Map<string, number>();
        for (const r of sel) { const d = r[col]; if (d && d !== "ZZZ") m.set(d, (m.get(d) ?? 0) + popOf(r)); }
        for (const [d, p] of m) m.set(d, tot > 0 ? p / tot : 0);
        target[ch].set(c, m);
      }
    }
  }
  return { outside: out, inside: ins };
}

/** D-229: the reach share each scenario's county increment uses under an exclusion (model/src: c.reformReach). */
export const REACH_BASIS: Record<string, "lots" | "units"> = {
  adu_benchmark: "lots", adu_all_types: "lots", adu_all_types_scenario: "lots", missing_middle_benchmark: "lots", min_lot_size_scenario: "lots",
  commercial_by_right_scenario: "lots", lot_size_cap_scenario: "lots",
  parking_benchmark: "units", fee_benchmark: "units", fee_companion_documented_fees: "units", approval_clock_scenario: "units",
  single_stair_scenario: "units", manufactured_housing_scenario: "units",
};

/** D-388 (lever opt_out): the towns a run's opt-out leaves out, for the district split. `rows` are optOutExclusions's rows
 *  (10-digit county subdivision codes; counts already times the excluded share, 1 minus the floor); `basisPlaces` the
 *  7-digit basis places this run reaches (split by D-229), so their opted-out homes are taken from the inside component;
 *  `outside` from optOutOutsideShares. */
export interface OptOutAllocation { rows: ExcludedPlace[]; floor: number; basisPlaces: string[]; outside: PlaceShares }

/** D-388: per county holding an opted-out town, and chamber: district -> share of the county's 2020 population outside
 *  the places the run leaves out in full (`fullyOut`: its --exclude-places, reach_population rows and the basis places it
 *  reaches) with the opted-out towns' blocks counted at the floor share. Opted-out parts are listed with weight 1 minus
 *  the floor, so floor 0 is the full exclusion. */
export async function optOutOutsideShares(dir: string, rows: { place: string; county: string }[], floor: number,
  fullyOut: { place: string; county: string }[], blockCousubFile = BLOCK_COUSUB_FILE): Promise<PlaceShares> {
  if (!(floor >= 0 && floor < 1)) throw new Error("district allocation: opt-out floor must lie in [0, 1)");
  const counties = new Set(rows.map((r) => r.county));
  const full = fullyOut.filter((e) => counties.has(e.county));
  const { outside } = await placeSplitShares(dir, [...full, ...rows.map((r) => ({ place: r.place, county: r.county, weight: 1 - floor }))], blockCousubFile);
  for (const ch of ["upper", "lower"] as const) for (const c of [...outside[ch].keys()]) if (!counties.has(c)) outside[ch].delete(c);
  return outside;
}

/** D-388: the allocation note in an opt-out run with E-181 adopted. */
export const E181_OPT_OUT_NOTE = "E-181 spread not applied in counties with towns that opt out (what-if setting)";

/** D-444: the scenarios whose county homes are shared out by station-area homes, not by where homes were built. */
export const STATION_AREA_SCENARIOS = ["tod_benchmark"] as const;

/** D-444: per chamber, county -> district -> the district's share of the county's station-area homes, the basis the
 *  funnel uses (pipeline/funnel_geo.py part_station_share and pieces): each 2020 block counts its population times its
 *  tract's station-area share (`tractShare`, from model/src/tod.ts stationAreas as the run calls it); each municipality
 *  (county subdivision, from BLOCK_COUSUB_FILE where it covers the state; elsewhere each tract) is spread over its
 *  districts by its 2020 population there. A district with no municipality near a station gets exactly 0. A county with
 *  no station-area homes has no entry. */
export async function stationAreaShares(dir: string, stateFips: string, tractShare: Map<string, number>, blockCousubFile = BLOCK_COUSUB_FILE): Promise<PlaceShares> {
  const out: PlaceShares = { upper: new Map(), lower: new Map() };
  const file = `${dir}/districts/sld_block_assignment.parquet`;
  if (!existsSync(file)) return out;
  type Row = { block: string; county: string; tract: string; pop: number | bigint; sldu_district: string | null; sldl_district: string | null };
  const rows = ((await parquetReadObjects({ file: await asyncBufferFromFile(file), columns: ["block", "county", "tract", "pop", "sldu_district", "sldl_district"] })) as unknown as Row[])
    .filter((r) => r.county.startsWith(stateFips));
  const counties = [...new Set(rows.map((r) => r.county))].sort();
  const byCousub = existsSync(blockCousubFile) && (await (async () => { const m = await blockCousubs(blockCousubFile, counties); return rows.every((r) => m.has(r.block)) ? m : undefined; })());
  const unitOf = (r: Row) => (byCousub ? `${r.county}${byCousub.get(r.block)}` : r.tract);
  const station = new Map<string, number>(), pop = new Map<string, number>();
  for (const r of rows) {
    const u = unitOf(r), p = Number(r.pop);
    station.set(u, (station.get(u) ?? 0) + p * (tractShare.get(r.tract) ?? 0));
    pop.set(u, (pop.get(u) ?? 0) + p);
  }
  for (const [ch, col] of [["upper", "sldu_district"], ["lower", "sldl_district"]] as const) {
    const w = new Map<string, Map<string, number>>();
    for (const r of rows) {
      const d = r[col], u = unitOf(r), st = station.get(u)!, pu = pop.get(u)!;
      if (!d || d === "ZZZ" || !(st > 0) || !(pu > 0)) continue;
      const m = w.get(r.county) ?? w.set(r.county, new Map()).get(r.county)!;
      m.set(d, (m.get(d) ?? 0) + (st * Number(r.pop)) / pu);
    }
    for (const [c, m] of w) {
      const tot = [...m.values()].reduce((t, x) => t + x, 0);
      if (!(tot > 0)) continue;
      out[ch].set(c, new Map([...m].filter(([, x]) => x > 0).map(([d, x]) => [d, x / tot])));
    }
  }
  return out;
}

/** `exclusionApplies`: the run's --exclude-places reach this scenario's county increment (all but TOD, D-093). */
export interface ScenarioDraws { id: string; counties: { geoid: string }[]; countyYearDraws: Float64Array[][]; exclusionApplies: boolean }

export function districtIncrements(a: {
  shares: Shares; outside: PlaceShares; exclude: { place: string; county: string }[];
  scenarios: ScenarioDraws[]; draws: number; baselineBalance2031?: Record<Chamber, Map<string, Float64Array>>;
  /** D-229: basis-place counties this run reaches: the reach share an exclusion would leave (lots, units), and the
   *  inside-place population shares; `outside` must also hold these counties. */
  split?: { reach: Map<string, { lots: number; units: number }>; inside: PlaceShares };
  allocation?: AllocationUncertainty;
  /** Optional: receives each district's five-year draws (after the split; not rounded) for paired comparisons across
   *  runs on the same draws (build-bundles, D-271). Read only; never changes a figure. */
  drawsSink?: (ch: Chamber, scenario: string, district: string, v: Float64Array) => void;
  // READ-ONLY-SINK (D-402; cli/run.ts leaves this block out of the run ID, so adding it changes no run ID)
  /** each district's five-year draws from each of its county parts (they add to the district draw by draw), for the
   *  district public budgets (pipeline/fiscal.py). Never changes a figure. */
  partSink?: (ch: Chamber, scenario: string, district: string, county: string, v: Float64Array) => void;
  // END-READ-ONLY-SINK
  /** D-388: the run's opt-out (absent: none). In counties with an opted-out town, the scenarios the exclusions reach are
   *  shared by `optOut.outside` (opted-out towns at the floor share) instead of the ACS or outside-place shares; in a
   *  county that also holds a reached basis place, the inside component keeps the basis places' own shares and the two
   *  components' masses are the reached homes outside and inside after the opt-out. E-181's spread is not applied in
   *  these counties (fixed block shares). */
  optOut?: OptOutAllocation;
  /** D-444: scenarios shared out by station-area homes (stationAreaShares), fixed shares, no exclusion or E-181 spread. */
  station?: { ids: readonly string[]; shares: PlaceShares };
}): Record<string, unknown> {
  const stationIds = new Set(a.station?.ids ?? []);
  const excludedCounties = new Set(a.exclude.map((e) => e.county));
  const splitCounties = new Set([...(a.split?.reach.keys() ?? [])]);
  for (const c of splitCounties) if (excludedCounties.has(c)) throw new Error(`district allocation: county ${c} has both excluded and reached basis places`);
  // D-388: counties holding an opted-out town; each needs its opt-out shares
  const optCounties = new Set(a.optOut?.rows.map((r) => r.county) ?? []);
  for (const c of optCounties) for (const ch of ["upper", "lower"] as const) {
    if (a.shares[ch].length && !a.optOut!.outside[ch].has(c)) throw new Error(`district allocation: no opt-out shares for county ${c} (optOutOutsideShares)`);
  }
  const optBasis = new Set(a.optOut?.basisPlaces ?? []);
  /** D-396: counties where the run's exclusions include county subdivisions a population reach leaves out */
  const reachRowCounties = new Set(a.exclude.filter((e) => e.place.length === 10).map((e) => e.county));
  /** outside shares of a county: the opt-out shares where a town opts out, else the run's outside-place shares */
  const outsideOf = (ch: Chamber, c: string) => (optCounties.has(c) ? a.optOut!.outside[ch].get(c) : a.outside[ch].get(c));
  /** mass of the outside component in a reached basis county: D-229's reach share, or after an opt-out the reached homes
   *  outside the basis places over all reached homes (opted-out homes taken from the component that holds the town) */
  const splitMass = (c: string, basis: "lots" | "units", o?: Map<string, number>, i?: Map<string, number>): number => {
    if (!o?.size) return 0;
    if (!i?.size) return 1;
    const f = a.split!.reach.get(c)![basis];
    if (!optCounties.has(c)) return f;
    let eo = 0, ei = 0;
    for (const r of a.optOut!.rows) {
      if (r.county !== c) continue;
      const x = basis === "lots" ? r.placeSfDetached / r.countySfDetached : r.placeHousingUnits / r.countyHousingUnits;
      if (optBasis.has(r.place.slice(0, 2) + r.place.slice(5, 10))) ei += x; else eo += x;
    }
    // D-396 M5: a component the opt-out empties leaves float residue (about 1e-16) after the subtraction; below 1e-12
    // it is 0, so the emptied component gets no mass and its districts no homes
    const clamp = (x: number) => (x < 1e-12 ? 0 : x);
    const out = clamp(f - eo), ins = clamp(1 - f - ei);
    return out + ins > 0 ? out / (out + ins) : f;
  };
  const checks: Record<string, unknown> = { districts_sum_to_state_per_draw: {} as Record<string, boolean>, districts_not_reached: {} as Record<string, string[]>,
    share_of_districts_with_relative_range_at_least_0_9_of_state: {} as Record<string, number>,
    median_district_relative_width_over_state: {} as Record<string, number>,
    district_ranges_not_narrower_than_state: {} as Record<string, boolean> };
  const countySumOk: Record<string, boolean> = {}; // E-176: per chamber and scenario, every county's parts add to its draw
  const RW_FLOOR = 0.9; // a district's relative range should be about as wide as the state's or wider (D-205)
  const unrounded = new Map<string, R>(); // `${ch}:${scenario}:${district}` -> unrounded range, for the width checks
  // county five-year totals by draw, per scenario
  const totals = a.scenarios.map((s) => {
    const m = new Map<string, Float64Array>();
    s.counties.forEach((c, i) => {
      const t = new Float64Array(a.draws);
      for (const yd of s.countyYearDraws[i]!) for (let d = 0; d < a.draws; d++) t[d]! += yd[d]!;
      m.set(c.geoid, t);
    });
    return m;
  });
  const out: Record<Chamber, unknown[]> = { upper: [], lower: [] };
  // D-239: a chamber with no districts (DC's council, Nebraska's single chamber: no lower-chamber districts) is skipped
  // and listed, not checked; counties with an increment but no district part in a chamber (BPS pseudo-counties, FIPS
  // ending 000, "Balance of State" / "Unorganized Territory": permits Census could not assign to a county) are shared over
  // every district by the district's share of the state's population (ACS county parts), so no permit is dropped.
  const chambersWithout: Chamber[] = [];
  const byStatePop: Record<string, string[]> = {};
  for (const ch of ["lower", "upper"] as const) {
    if (!a.shares[ch].length) { chambersWithout.push(ch); continue; }
    const inCrosswalk = new Set(a.shares[ch].flatMap((x) => x.parts.map((p) => p.county)));
    const distPop = a.shares[ch].map((x) => x.parts.reduce((t, p) => t + (p.pop ?? 0), 0));
    const statePop = distPop.reduce((t, x) => t + x, 0);
    // Without district populations (no pop on the parts) nothing is shared and the sum check reports the gap.
    const countyless = !(statePop > 0) ? [] : [...new Set(a.scenarios.flatMap((s) => s.counties.map((c) => c.geoid)))].filter((g) => !inCrosswalk.has(g)).sort();
    if (countyless.length) byStatePop[ch] = countyless;
    // parts per district: ACS shares, replaced in counties with an excluded place by the outside-place 2020 shares
    const partsOf = (dIdx: number, applies: boolean, scenario?: string) => {
      const x = a.shares[ch][dIdx]!;
      const extra = countyless.map((g) => ({ county: g, share: distPop[dIdx]! / statePop }));
      if (scenario !== undefined && stationIds.has(scenario)) {
        // D-444: the district's share of each county's station-area homes; a county without station-area homes keeps
        // its ACS parts (its increment is 0: the scenario adds homes only near stations)
        const sm = a.station!.shares[ch];
        const ps: { county: string; share: number }[] = [];
        for (const [c, m] of sm) { const w = m.get(x.district); if (w !== undefined && w > 0) ps.push({ county: c, share: w }); }
        for (const p of x.parts) if (!sm.has(p.county)) ps.push(p);
        return [...ps, ...extra];
      }
      if (!applies) return [...x.parts, ...extra];
      const ps = x.parts.filter((p) => !excludedCounties.has(p.county) && !splitCounties.has(p.county) && !optCounties.has(p.county));
      for (const c of excludedCounties) {
        const w = outsideOf(ch, c)?.get(x.district);
        if (w !== undefined && w > 0) ps.push({ county: c, share: w });
      }
      for (const c of optCounties) {
        if (excludedCounties.has(c) || splitCounties.has(c)) continue;
        const w = a.optOut!.outside[ch].get(c)?.get(x.district);
        if (w !== undefined && w > 0) ps.push({ county: c, share: w });
      }
      for (const c of splitCounties) {
        const o = outsideOf(ch, c), i = a.split!.inside[ch].get(c);
        const basis = scenario === undefined ? "units" : REACH_BASIS[scenario];
        if (!basis) throw new Error(`district allocation: no reach basis (lots or units) for scenario ${scenario} (cli/district-increments.ts REACH_BASIS, D-229)`);
        // the reach share; a county with no population outside (or inside) the places puts everything on the other side
        const f = splitMass(c, basis, o, i);
        const w = f * (o?.get(x.district) ?? 0) + (1 - f) * (i?.get(x.district) ?? 0);
        if (w > 0) ps.push({ county: c, share: w });
      }
      return [...ps, ...extra];
    };
    // a district in an excluded county with no outside share is still listed (share 0) if the ACS shares named it
    const stateSum = a.scenarios.map(() => new Float64Array(a.draws));
    const relWidth = (r: R) => (r.p90 - r.p10) / Math.max(1, Math.abs(r.p50));
    // E-181 (D-269): per (district, county) weights w with w x the county draw = the part's homes: the county's homes
    // (its parts' fixed-share total S x the draw) split over its district parts by componentSplit (the scored function),
    // the components and masses of D-229; weights add to S in every draw (districts add to the county and the state).
    const e181Shares = (s: ScenarioDraws, k: number): Map<string, Float64Array> => {
      const e = a.allocation!.e181!, seed = a.allocation!.seed;
      const m = new Map<string, Float64Array>();
      const diOf = new Map(a.shares[ch].map((x, di) => [x.district, di]));
      const parts = new Map<string, { di: number; share: number }[]>();
      a.shares[ch].forEach((_, di) => {
        for (const p of partsOf(di, s.exclusionApplies, s.id)) if (p.share > 0) (parts.get(p.county) ?? parts.set(p.county, []).get(p.county)!).push({ di, share: p.share });
      });
      for (const [county, ps] of parts) {
        const tot = totals[k]!.get(county);
        if (!tot) continue;
        // D-388: E-181's spread is not applied in counties with towns that opt out (fixed block-weighted shares)
        if (s.exclusionApplies && optCounties.has(county)) continue;
        // D-396: nor in counties where a population reach leaves county subdivisions out (D-381 rows, 10-digit codes):
        // E-181's outside component is "outside the basis places", so its excluded mode would give the reached basis
        // place (Pittsburgh under a reach setting) no homes; the fixed block shares outside the excluded parts are used
        if (s.exclusionApplies && reachRowCounties.has(county)) continue;
        const S = ps.reduce((t, p) => t + p.share, 0);
        const fixed = new Map(ps.map((p) => [p.di, p.share]));
        const cu = e.counties.get(county);
        // the county's district parts in this chamber: from the E-181 file, or (no place rows) the fixed shares; a part
        // the file names that is not among this run's district parts of the county is left out of the split
        const table = cu ? Object.fromEntries(Object.entries(cu.parts[ch] ?? {}).filter(([dd]) => fixed.has(diOf.get(dd) ?? -1)))
          : Object.fromEntries(ps.map((p) => [a.shares[ch][p.di]!.district, { all: p.share }]));
        let mode: "all" | "excluded" | "split" = "all", f = 1;
        if (s.exclusionApplies && excludedCounties.has(county)) mode = "excluded";
        else if (s.exclusionApplies && splitCounties.has(county)) {
          const hasOut = Object.values(table).some((x) => (x.out ?? 0) > 0), hasIn = Object.values(table).some((x) => (x.in ?? 0) > 0);
          f = !hasOut ? 0 : !hasIn ? 1 : a.split!.reach.get(county)![REACH_BASIS[s.id] ?? "units"];
          mode = "split";
        }
        const cs = e181Components(table, mode, f);
        const all = cs.flatMap((c) => c.districts.map((dd) => ({ di: diOf.get(dd)!, dd, comp: c.comp })));
        const mVec = cs.flatMap((c) => c.m);
        let o = 0;
        const comps = cs.map((c) => { const idx = c.districts.map((_, i) => o + i); o += c.districts.length; return { idx, mass: c.mass }; });
        const grids = e.grids(cu ? cu.class : "all");
        const w = new Map<number, Float64Array>(ps.map((p) => [p.di, new Float64Array(a.draws)]));
        const u = new Array<number>(all.length);
        for (let d = 0; d < a.draws; d++) {
          const H = S * tot[d]!;
          for (let j = 0; j < all.length; j++) u[j] = e181Uniform(seed, ch, county, all[j]!.comp, all[j]!.dd, d);
          const y = componentSplit(H, mVec, comps, grids, u);
          const val = new Map<number, number>();
          let placed = 0;
          y.forEach((yj, j) => { val.set(all[j]!.di, (val.get(all[j]!.di) ?? 0) + yj); placed += yj; });
          // homes no part takes (a component with no parts in this run, or a zero county draw): the fixed shares
          const rest = H - placed;
          for (const [di, arr] of w) {
            const v = (val.get(di) ?? 0) + (rest * fixed.get(di)!) / S;
            arr[d] = tot[d] !== 0 ? v / tot[d]! : fixed.get(di)!;
          }
        }
        let ok = true;
        for (let d = 0; d < a.draws; d++) { let t = 0; for (const arr of w.values()) t += arr[d]!; if (Math.abs(t - S) > 1e-9 * Math.max(1, S)) ok = false; }
        countySumOk[`${ch}:${s.id}`] = (countySumOk[`${ch}:${s.id}`] ?? true) && ok;
        for (const [di, arr] of w) m.set(`${di}|${county}`, arr);
      }
      return m;
    };
    // E-172, E-176: random per-draw weights for each (scenario, district, county) part; absent = the fixed shares.
    const randomShare: Map<string, Float64Array>[] = a.scenarios.map((s, k) => {
      const m = new Map<string, Float64Array>();
      if (!a.allocation || stationIds.has(s.id)) return m; // D-444: station-area scenarios keep their fixed shares
      if (a.allocation.e181) return e181Shares(s, k);
      const byCounty = new Map<string, { di: number; share: number }[]>();
      a.shares[ch].forEach((_, di) => {
        for (const p of partsOf(di, s.exclusionApplies, s.id)) if (p.share > 0) (byCounty.get(p.county) ?? byCounty.set(p.county, []).get(p.county)!).push({ di, share: p.share });
      });
      const diOf = new Map(a.shares[ch].map((x, di) => [x.district, di]));
      // One random split of a group of parts (shares sum S) of a county's draw; lamScale(d) = the group's homes in draw d.
      // E-176: common random numbers - each part's draw d uses its own stream keyed by chamber, county, component,
      // district and draw (not the scenario), so runs over nested sets of places (D-229) draw the same randomness.
      const splitGroup = (county: string, comp: string, parts: { di: number; share: number }[], lamScale: (d: number) => number) => {
        const kappa = a.allocation!.kappa(county);
        const S = parts.reduce((t, p) => t + p.share, 0);
        const ws = parts.map(() => new Float64Array(a.draws));
        if (parts.length < 2 || !(kappa > 0)) { parts.forEach((p, j) => ws[j]!.fill(p.share)); return ws; }
        const zl = a.allocation!.zeroLogit?.(county);
        const rng = makeRng(streamSeed(a.allocation!.seed, `alloc:${ch}:${s.id}:${county}:${comp}`));
        const partRng = (di: number, d: number) => makeRng(streamSeed(a.allocation!.seed, `alloc176:${ch}:${county}:${comp}:${a.shares[ch][di]!.district}:${d}`));
        const g = new Float64Array(parts.length);
        const on = new Uint8Array(parts.length);
        for (let d = 0; d < a.draws; d++) {
          let sum = 0, sPos = S, nOn = parts.length;
          const prs = zl ? parts.map((p) => partRng(p.di, d)) : null;
          if (zl) {
            sPos = 0; nOn = 0;
            for (let j = 0; j < parts.length; j++) {
              const lam = Math.max(((parts[j]!.share / S) * Math.max(lamScale(d), 0)), 1e-6);
              on[j] = prs![j]!() >= 1 / (1 + Math.exp(-(zl[0] + zl[1] * Math.log(lam)))) ? 1 : 0;
              if (on[j]) { sPos += parts[j]!.share; nOn++; }
            }
          } else on.fill(1);
          if (nOn === 0) { for (let j = 0; j < parts.length; j++) ws[j]![d] = parts[j]!.share; continue; } // all zero: fixed shares (E-176)
          for (let j = 0; j < parts.length; j++) { g[j] = on[j] ? gammaDraw((kappa * parts[j]!.share) / sPos, prs ? prs[j]! : rng) : 0; sum += g[j]!; }
          for (let j = 0; j < parts.length; j++) ws[j]![d] = sum > 0 ? (S * g[j]!) / sum : parts[j]!.share;
        }
        return ws;
      };
      const fromMap = (mp: Map<string, number> | undefined) =>
        [...(mp ?? new Map()).entries()].filter(([dist, w]) => w > 0 && diOf.has(dist)).map(([dist, w]) => ({ di: diOf.get(dist)!, share: w }));
      for (const [county, parts] of byCounty) {
        if (!totals[k]!.has(county)) continue;
        const tot = totals[k]!.get(county)!;
        const S = parts.reduce((t, p) => t + p.share, 0);
        const weights = new Map<number, Float64Array>();
        const add = (di: number, w: Float64Array, f: number) => {
          const cur = weights.get(di) ?? new Float64Array(a.draws);
          for (let d = 0; d < a.draws; d++) cur[d]! += f * w[d]!;
          weights.set(di, cur);
        };
        if (s.exclusionApplies && (excludedCounties.has(county) || (optCounties.has(county) && !splitCounties.has(county)))) {
          // the run leaves the places out (or towns opt out, D-388): split over the outside component only
          const op = fromMap(outsideOf(ch, county));
          splitGroup(county, "out", op, (d) => tot[d]!).forEach((w, j) => add(op[j]!.di, w, 1));
        } else if (s.exclusionApplies && splitCounties.has(county)) {
          // D-229 basis: outside and inside components split separately, then combined by the reach share, so a run that
          // excludes the places (outside component alone) never shows more homes in a district than one that reaches them
          const o = outsideOf(ch, county), i = a.split!.inside[ch].get(county);
          const basis = REACH_BASIS[s.id] ?? "units";
          const f = splitMass(county, basis, o, i);
          const op = fromMap(o), ip = fromMap(i);
          if (f > 0) splitGroup(county, "out", op, (d) => f * tot[d]!).forEach((w, j) => add(op[j]!.di, w, f));
          if (f < 1) splitGroup(county, "in", ip, (d) => (1 - f) * tot[d]!).forEach((w, j) => add(ip[j]!.di, w, 1 - f));
        } else {
          splitGroup(county, "all", parts, (d) => S * tot[d]!).forEach((w, j) => add(parts[j]!.di, w, 1));
        }
        // every draw: the county's parts add to the fixed-share total (so districts add to the county draw by draw)
        let okCounty = true;
        const ws = [...weights.values()];
        for (let d = 0; d < a.draws; d++) { let t = 0; for (const w of ws) t += w[d]!; if (Math.abs(t - S) > 1e-9 * Math.max(1, S)) okCounty = false; }
        countySumOk[`${ch}:${s.id}`] = (countySumOk[`${ch}:${s.id}`] ?? true) && okCounty;
        for (const [di, w] of weights) m.set(`${di}|${county}`, w);
      }
      return m;
    });
    const rows = a.shares[ch].map((x, di) => {
      const psOf = (k: number) => partsOf(di, a.scenarios[k]!.exclusionApplies, a.scenarios[k]!.id);
      const ps = partsOf(di, true);
      const sc: Record<string, unknown> = {};
      const bal: Record<string, unknown> = {};
      const base = a.baselineBalance2031?.[ch].get(x.district);
      if (base) bal.current_law = r0(range(base));
      a.scenarios.forEach((s, k) => {
        const v = new Float64Array(a.draws);
        const ps = psOf(k);
        for (const p of ps) {
          const t = totals[k]!.get(p.county);
          if (!t) continue;
          const w = randomShare[k]!.get(`${di}|${p.county}`);
          if (w) for (let d = 0; d < a.draws; d++) v[d]! += w[d]! * t[d]!;
          else for (let d = 0; d < a.draws; d++) v[d]! += p.share * t[d]!;
          // READ-ONLY-SINK (D-402: the same products, recomputed for the part dump; v is not touched)
          if (a.partSink) a.partSink(ch, s.id, x.district, p.county, Float64Array.from({ length: a.draws }, (_, d) => (w ? w[d]! : p.share) * t[d]!));
          // END-READ-ONLY-SINK
        }
        for (let d = 0; d < a.draws; d++) stateSum[k]![d]! += v[d]!;
        a.drawsSink?.(ch, s.id, x.district, v);
        // D-396 M5: reached is read from the district's own draws (any draw above 1e-9 in size), not from its county parts,
        // so a district whose parts all carry zero weight is not reached even when its counties have homes
        const reached = v.some((y) => Math.abs(y) > 1e-9);
        if (!reached) {
          ((checks.districts_not_reached as Record<string, string[]>)[`${ch}:${s.id}`] ??= []).push(x.district);
          // D-241: a district the scenario does not reach adds exactly 0 homes in every draw; shown as 0, not blank.
          sc[s.id] = { reached: false, homes_added_five_year: { p10: 0, p50: 0, p90: 0 } };
        } else { const rv = range(v); unrounded.set(`${ch}:${s.id}:${x.district}`, rv); sc[s.id] = { reached: true, homes_added_five_year: r0(rv) }; }
        // Draw d of the balance and draw d of the increment share the baseline draw (both index baseline.countyYearDraws).
        if (base) bal[s.id] = r0(range(Float64Array.from(base, (b, d) => b + v[d]!)));
      });
      return { district: x.district, parts: ps.map((p) => ({ geoid: p.county, share: Number(p.share.toFixed(4)), basis: countyless.includes(p.county) ? "county with no district part (e.g. a BPS pseudo-county): district's share of the state's population (D-239)" : optCounties.has(p.county) && !splitCounties.has(p.county) ? "2020 blocks outside excluded places, towns that opt out counted at the floor share (D-388)" : excludedCounties.has(p.county) ? "2020 blocks outside excluded places" : splitCounties.has(p.county) ? "2020 blocks, outside and inside the basis places by the reach share (homes for this listing)" : "ACS 2020-2024 population" })),
        ...(excludedCounties.size ? { parts_for_scenarios_the_exclusions_do_not_reach: x.parts.map((p) => ({ geoid: p.county, share: Number(p.share.toFixed(4)) })) } : {}),
        ...(splitCounties.size ? { parts_for_scenarios_not_split_by_place: x.parts.map((p) => ({ geoid: p.county, share: Number(p.share.toFixed(4)) })) } : {}),
        homes_added_five_year: sc, ...(base ? { balance_2027_2031: bal } : {}) };
    });
    a.scenarios.forEach((s, k) => {
      const st = new Float64Array(a.draws);
      for (const t of totals[k]!.values()) for (let d = 0; d < a.draws; d++) st[d]! += t[d]!;
      let ok = true;
      for (let d = 0; d < a.draws; d++) if (Math.abs(stateSum[k]![d]! - st[d]!) > 1e-6 * Math.max(1, Math.abs(st[d]!))) ok = false;
      (checks.districts_sum_to_state_per_draw as Record<string, boolean>)[`${ch}:${s.id}`] = ok;
      const sr = range(st);
      // widths from the unrounded district draws (rounding distorts districts of a few homes)
      const reached = rows.map((r) => unrounded.get(`${ch}:${s.id}:${r.district}`)).filter((x): x is R => !!x && x.p50 >= 1);
      const key = `${ch}:${s.id}`;
      const ratio = reached.map((x) => relWidth(x) / Math.max(1e-12, relWidth(sr))).sort((p, q) => p - q);
      (checks.share_of_districts_with_relative_range_at_least_0_9_of_state as Record<string, number>)[key] =
        ratio.length ? Number((ratio.filter((x) => x >= RW_FLOOR).length / ratio.length).toFixed(3)) : 0;
      const med = ratio.length && relWidth(sr) > 0 ? Number(ratio[Math.floor(ratio.length / 2)]!.toFixed(3)) : 0;
      (checks.median_district_relative_width_over_state as Record<string, number>)[key] = med;
      (checks.district_ranges_not_narrower_than_state as Record<string, boolean>)[key] = !ratio.length || med >= RW_FLOOR;
    });
    out[ch] = rows;
  }
  return {
    decision: "D-205", allocation_basis: { decision: "D-229", basis_places: [...splitCounties, ...excludedCounties].length ? { excluded_by_this_run: a.exclude.map((e) => `${e.place}:${e.county}`), reached_and_split: [...splitCounties] } : null },
    method: "Each county's five-year increment (net of substitution), draw by draw, times the district's share of the county, summed over the district's county parts; "
      + "shares = the district shortage balance's (ACS 2020-2024 population of the district's part of the county, B01001 summary levels 612/622), except in counties holding a place the run excludes "
      + "(--exclude-places) and for scenarios the exclusions reach (all but TOD, D-093), where the share is the part's 2020 census population outside the excluded places (2020 blocks, D-081), so districts wholly inside an excluded place get 0 and no range. "
      + "One basis for every run (D-229): in a county holding a place any bill run for the state excludes, a run that reaches the place splits the county's increment by the excluding run's reach share (single-family detached homes outside the places for lot-based scenarios, all homes otherwise; ACS B25024), sharing the outside part by 2020 population outside the places and the inside part by 2020 population inside them, so where increments are proportional to reach a bill reaching a superset of places shows no fewer homes in any district (ADU scenarios, whose local-law mix is renormalised over the reached towns, are checked on the real bill runs). "
      + "Percentiles are of the district's own draws. Balance 2027-2031: the district's current-law balance draw (long-range block, central release speed) plus the district's increment draw.",
    limits: [
      ...(stationIds.size ? ["Transit-oriented homes (" + [...stationIds].join(", ") + ") are shared out by station-area homes (D-444): each district's share of its counties' homes near major stops, so a district with no station area gets none; the other scenarios' county figures are shared out by population or where homes were built, not placed where lots or demand are."]
        : ["County figures shared out by population: homes are spread over a county's people, not placed where lots, transit or demand are (no sub-county model), so a district's figure is its population share of its counties' homes."]),
      "Shares come from ACS 2020-2024 county parts (and 2020 blocks in counties with an excluded place); the two bases differ slightly. In a county with an excluded place, the county figure is scaled by the housing stock outside the place (ACS B25024) and shared out by population outside it (2020 blocks).",
      "Districts are the current plans (Census TIGER 2026, D-081); a district's p10 and p90 are its own (not a sum of county percentiles); district medians do not add to the state median, but each draw adds to the state draw.",
      "City (--place) results are not split by district.",
    ],
    checks_note: "relative width = (p90 - p10) / max(1, p50) from the unrounded district draws, districts with a median of at least 1 home; "
      + "district_ranges_not_narrower_than_state = the median district's relative width is at least 0.9 times the state's. Where a scenario's spread comes mostly from statewide parameters shared by every district (single stair, TOD), district relative widths come out close to the state's while each district's absolute width is far smaller; "
      + "districts not reached = every county part's increment is zero in every draw (no lots, stops or places the scenario reaches), shown as 0 homes (D-241)",
    ...(chambersWithout.length ? { chambers_without_districts: chambersWithout.map((ch) => ({ chamber: ch, note: "no districts in this chamber (e.g. a single-chamber legislature or DC's council); not allocated or checked (D-239)" })) } : {}),
    ...(Object.keys(byStatePop).length ? { counties_shared_by_state_population: byStatePop } : {}),
    ...(a.allocation?.e181 ? { allocation_uncertainty: { experiment: "E-181", decision: "D-269",
      method: "each county's five-year draws split over its district parts by componentSplit (cli/district-split-e181.ts, the function E-181 scored): each part's mean share from where homes were built (Census BPS place files, 2021-2025 with a 2016-2025 prior; each place's share spread over the district parts of its 2020 blocks by population, townships and county permit offices by the population outside the placed places), its expected homes moved by an allocation error drawn from the errors measured one window earlier (2021-2025 against the rule at 2020), by county density class and expected-homes band, then rescaled to the county draw; in a county holding a place some bill excludes (D-229), the outside and inside parts are split separately with the run's reach share as their masses; common random numbers per chamber, county, component, district and draw, shared by every scenario and bill of a run; a county with no place rows splits its district parts' fixed shares the same way (validation/district_allocation_e181/<state>.json). Parts add to the county draw by draw (checks.districts_sum_to_county_per_draw), so county and state figures are unchanged",
      districts_sum_to_county_per_draw: countySumOk,
      ...(optCounties.size ? { not_applied: E181_OPT_OUT_NOTE, not_applied_counties: [...optCounties].sort() } : {}) } }
    : a.allocation?.zeroLogit ? { allocation_uncertainty: { experiment: a.allocation.experiment ?? "E-176", decision: "D-241",
      method: "each county's five-year draws split over its district parts by a hurdle: a part gets none of the county's homes with a probability that falls with its expected count (logistic on the log of share x the county draw), the rest split by Dirichlet weights over the parts that get some (mean their renormalised shares, concentration by county density class), and the fixed population shares when every part draws zero (validation/district_allocation_e176.json, Census BPS place files 2010-2019, start-year population shares); parts add to the county draw by draw (checks.districts_sum_to_county_per_draw), so county and state figures are unchanged. Common random numbers per district part, shared by every scenario and bill of a run; in a county holding a place some bill excludes (D-229), the outside and inside components are split separately and combined by the reach share (E-177's registered method; E-176 scored the single split)",
      districts_sum_to_county_per_draw: countySumOk } }
      : a.allocation ? { allocation_uncertainty: { experiment: "E-172", decision: "D-241",
      method: "each county's five-year draws split over its district parts by Dirichlet weights with mean equal to the parts' shares and concentration kappa by county density class (validation/district_allocation.json: method of moments on where permits fell among each county's permit-issuing places, Census BPS place files 2010-2019); parts still add to the county draw by draw, so county and state figures are unchanged" } } : {}),
    ...(a.optOut ? { opt_out: { decision: "D-388", floor: a.optOut.floor, counties: [...optCounties].sort(), municipalities_parts: a.optOut.rows.length,
      method: "in counties with towns that opt out, the scenarios the exclusions reach are shared by 2020 block population outside the places the run leaves out, the opted-out towns' blocks counted at the floor share; in a county that also holds a reached basis place, the inside part keeps the basis places' own shares and the parts' masses are the reached homes outside and inside after the opt-out" } } : {}),
    ...(stationIds.size ? { station_area_split: { decision: "D-444", scenarios: [...stationIds],
      method: "each county's five-year draws times the district's share of the county's station-area homes: 2020 blocks' population times their tract's station-area share (model/src/tod.ts stationAreas, as the run calls it), each municipality (county subdivision; a tract where no block to county subdivision map covers the state) spread over its districts by 2020 population, the same basis as the funnel's unlocked homes (pipeline/funnel_geo.py); fixed shares, no within-county spread, so a district without a station area gets exactly 0" } } : {}),
    scenarios: a.scenarios.map((s) => s.id), excluded_places: a.exclude.map((e) => `${e.place}:${e.county}`), checks, lower: out.lower, upper: out.upper,
  };
}
