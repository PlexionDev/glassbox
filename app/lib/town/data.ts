/**
 * "What it means for my town" (D-540): the contract of app/public/bundles/pa/town.json and the pure builder that makes
 * it from the shipped funnel files, so the page can answer for any Pennsylvania municipality without asking a server.
 *
 * What: for every municipality in the funnel index (app/public/bundles/pa/funnel_geo/index.json areas.municipality) and
 *       each Pennsylvania bill with a funnel (HB 2186, SB 1346, HB 2185), copies from that municipality's own funnel file
 *       (bundles/pa/funnel_geo/municipality/<id>.json, bills.<bill>.settings.official) its reach, the lots where the
 *       bill allows homes (unlocked.lots), the lots with room for them (fits.lots) and the homes likely permitted over
 *       five years (likely_built.homes), each as stored (P10, P50, P90). The county's own figure comes from the county
 *       funnel file the same way. Nothing is computed or rounded here; the page rounds for display and says so.
 *       ZIP codes: the Census 2020 ZCTA to county relationship rows for Pennsylvania (data/sample/
 *       treasury_fio_homeowners_zip/tab20_zcta520_county20_natl.txt, committed), so a ZIP in an address narrows the
 *       towns to its counties. A ZCTA is the Census area closest to a ZIP code; it is not the same thing, as the page says.
 * Inputs/outputs: plain values; no I/O (app/scripts/build-town.ts reads and writes the files).
 */

export type Trio = [number, number, number];
export type TownBill = "hb2186" | "sb1346" | "hb2185";
export const TOWN_BILLS: TownBill[] = ["hb2186", "sb1346", "hb2185"];
/** reached; not_reached (the bill does not reach the town, settled); uncertain (a question for counsel). */
export type TownReach = "reached" | "not_reached" | "uncertain";

export interface TownFigures {
  /** Reach as the funnel file stores it. */
  r: TownReach;
  /** Lots where the bill allows homes (unlocked.lots); null where the file has none. */
  lots: Trio | null;
  /** Of those, lots with room for the homes at the bill's setbacks and with no other barrier (fits.lots). */
  room: Trio | null;
  /** Additional homes likely permitted over five years, relative to current law (likely_built.homes). */
  homes: Trio | null;
  /** Under the "uncertain" reach: whether the run counts the town's homes (covered) or leaves them out (excluded). */
  reading?: "covered" | "excluded";
}
export interface Town { id: string; name: string; county: string; pop: number | null; b: Partial<Record<TownBill, TownFigures>> }
export interface TownCounty { name: string; b: Partial<Record<TownBill, { homes: Trio | null; src: string }>> }
export interface TownFile {
  schema_version: "town-1";
  about: string;
  sources: { funnel_index: string; funnel_run: { path: string; run_id: string; sha256: string }; municipality_files: string; county_files: string; population: string; zcta: string };
  bills: Record<TownBill, { name: string; kind: "adu" | "middle" }>;
  counties: Record<string, TownCounty>;
  towns: Town[];
  /** Pennsylvania ZCTA (five digits) -> the county FIPS codes it touches. */
  zips: Record<string, string[]>;
}

type Stored = { p10: number; p50: number; p90: number } | null | undefined;
const trio = (t: Stored): Trio | null => (t && typeof t.p50 === "number" ? [t.p10, t.p50, t.p90] : null);

interface FunnelBlock {
  reach: string;
  unlocked?: { lots?: Stored };
  fits?: { lots?: Stored };
  likely_built?: { homes?: Stored; source?: string };
}
export interface FunnelDoc { id: string; name: string; county?: string; bills: Record<string, { settings: Record<string, FunnelBlock> } | undefined> }

/** One municipality's figures for one bill, read from its funnel file. */
export function townFigures(doc: FunnelDoc, bill: TownBill): TownFigures | null {
  const b = doc.bills[bill]?.settings["official"];
  if (!b) return null;
  const r: TownReach = b.reach === "reached" || b.reach === "partly_reached" ? "reached" : b.reach === "uncertain" ? "uncertain" : "not_reached";
  const out: TownFigures = { r, lots: trio(b.unlocked?.lots), room: trio(b.fits?.lots), homes: trio(b.likely_built?.homes) };
  if (r === "uncertain") out.reading = out.homes && out.homes[2] > 0 ? "covered" : "excluded";
  return out;
}

/** The Pennsylvania rows of the ZCTA to county file ("GEOID_ZCTA5_20|GEOID_COUNTY_20|AREALAND_PART"). */
export function paZips(text: string): Record<string, string[]> {
  const out: Record<string, Set<string>> = {};
  for (const line of text.split(/\r?\n/).slice(1)) {
    const [z, c] = line.split("|");
    if (!z || !c || !/^\d{5}$/.test(z) || !c.startsWith("42")) continue;
    (out[z] ??= new Set()).add(c);
  }
  return Object.fromEntries(Object.keys(out).sort().map((z) => [z, [...out[z]!].sort()]));
}

/** Population (2020 census) by municipality GEOID from data/frozen/census_cousub_reach/cousub_reach_pa.csv. */
export function populations(csv: string): Record<string, number> {
  const lines = csv.split(/\r?\n/).filter(Boolean);
  const head = lines[0]!.split(",");
  const gi = head.indexOf("geoid");
  const pi = head.indexOf("pop_2020");
  const out: Record<string, number> = {};
  for (const l of lines.slice(1)) {
    const c = l.split(",");
    const v = Number(c[pi]);
    if (c[gi] && Number.isFinite(v)) out[c[gi]!] = v;
  }
  return out;
}
