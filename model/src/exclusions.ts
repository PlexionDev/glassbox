/**
 * Municipal exclusions — the share of a county a reform reaches when it leaves named municipalities out.
 *
 * What:   For a bill that excludes places (e.g. SB 1346, under the Municipalities Planning Code: the MPC's § 107 does
 *         not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether
 *         "home rule municipality" brings them in is a question for counsel; D-204), each county's reach is the share of its base outside
 *         the excluded places: `lots` = single-family detached homes outside them ÷ the county's (ACS B25024_002;
 *         the base of the lot-based ADU and missing-middle scenarios), `units` = all homes outside them ÷ the
 *         county's (ACS B25024_001; the base of the cost-change parking and fee scenarios).
 * Why:    A place that is a whole county (Philadelphia) drops out entirely; a place inside a county (Pittsburgh
 *         in Allegheny) scales that county's increment by the share outside it — the same place share city runs
 *         use (`--place`, D-072). With no exclusions nothing changes: counties carry no reach and every
 *         scenario multiplies by 1.
 * Inputs: excluded places with their county and ACS counts (same vintage as the county table).
 * Output: reach per county GEOID (only counties holding an excluded place).
 */

export interface ExcludedPlace {
  /** 7-digit FIPS place code (state + place), or a 10-digit county subdivision code (state + county + county
   *  subdivision; one county part of a municipality, D-381), whose first 5 digits must be `county`. */
  place: string;
  /** 5-digit county FIPS the place lies in (a place in several counties is not supported; a municipality in several
   *  counties is listed once per county part, by its 10-digit codes). */
  county: string;
  placeSfDetached: number;
  countySfDetached: number;
  placeHousingUnits: number;
  countyHousingUnits: number;
}

export interface Reach {
  lots: number;
  units: number;
  places: string[];
}

/** Place ÷ county. A place larger than its county (beyond 1% for survey noise) means a wrong pairing or a place
 *  spanning counties, and is refused rather than clamped. */
function share(part: number, whole: number, what: string): number {
  if (!(whole > 0) || !(part >= 0)) throw new Error(`exclusion: ${what} needs positive county and non-negative place counts`);
  if (part > whole * 1.01) throw new Error(`exclusion: ${what} is larger than its county — wrong county, or a place spanning counties`);
  return Math.min(1, part / whole);
}

/** Reach per county: 1 minus the excluded places' shares of the county's single-family detached homes and of all
 *  homes. The excluded counts of a county are summed before the one division, so parts that make up the whole county
 *  leave exactly 0 (D-381); with one place per county this is the same arithmetic as dividing that place alone. */
export function reformReach(excluded: ExcludedPlace[]): Map<string, Reach> {
  const out = new Map<string, Reach>();
  const sums = new Map<string, { sf: number; hu: number; countySf: number; countyHu: number }>();
  const seen = new Set<string>();
  for (const e of excluded) {
    const okPlace = /^\d{7}$/.test(e.place) && e.place.slice(0, 2) === e.county.slice(0, 2);
    const okPart = /^\d{10}$/.test(e.place) && e.place.slice(0, 5) === e.county;
    if (!/^\d{5}$/.test(e.county) || !(okPlace || okPart)) {
      throw new Error(`exclusion: place ${e.place} / county ${e.county}: use a 7-digit place and its 5-digit county in the same state, or a 10-digit county subdivision code inside that county`);
    }
    if (seen.has(e.place)) throw new Error(`exclusion: place ${e.place} listed twice`);
    seen.add(e.place);
    share(e.placeSfDetached, e.countySfDetached, e.place);
    share(e.placeHousingUnits, e.countyHousingUnits, e.place);
    const s = sums.get(e.county) ?? { sf: 0, hu: 0, countySf: e.countySfDetached, countyHu: e.countyHousingUnits };
    if (s.countySf !== e.countySfDetached || s.countyHu !== e.countyHousingUnits) {
      throw new Error(`exclusion: county ${e.county} is given different county totals by ${e.place}`);
    }
    s.sf += e.placeSfDetached;
    s.hu += e.placeHousingUnits;
    sums.set(e.county, s);
    const r = out.get(e.county) ?? { lots: 1, units: 1, places: [] };
    r.places.push(e.place);
    out.set(e.county, r);
  }
  for (const [county, s] of sums) {
    const r = out.get(county)!;
    r.lots = Math.max(0, 1 - share(s.sf, s.countySf, `county ${county}'s excluded places together`));
    r.units = Math.max(0, 1 - share(s.hu, s.countyHu, `county ${county}'s excluded places together`));
  }
  return out;
}

// ---------------------------------------------------------------------------------------------------------------------
// Reach by municipal population (lever reach_population, D-373 section 4.9, D-381).
//
// What:   Which municipalities a policy reaches when it is limited by population, by HB 2185 section 602(d)'s tiers, or
//         to chosen counties, as ExcludedPlace rows keyed by 10-digit county subdivision codes, so reformReach turns
//         them into county reach exactly as it does for places.
// Why:    HB 2185 section 602(d)(1) to (3): duplexes apply in a municipality "with a population of at least 5,000
//         residents as of the most recent Federal decennial census or in a municipality zoning district with a density
//         that exceeds 300 residents per square mile calculated as the total population as of the most recent Federal
//         decennial census divided by the land area of the municipality as reported by the United States Census
//         Bureau"; triplexes from 10,000 or over 400; quadplexes from 20,000 or over 500 (bills/sources/HB2185_PN2841.txt
//         p3 l26 to p4 l19). Population and land are the municipality's own, so a municipality that lies in more than
//         one county has its parts summed first, and the result applies to every part. The primary reading tests the
//         municipal density; the reading in which a zoning district's own density counts is a sensitivity
//         (`districtShare`, assumed 0, range 0 to 0.5: the share of a non-qualifying municipality's lots treated as
//         reached).
// Inputs: county subdivision parts (data/frozen/census_cousub_reach/cousub_reach_<st>.csv: 2020 PL 94-171 P1, 2020
//         Gazetteer land, ACS B25024) and county totals of the same ACS release.
// Output: ExcludedPlace rows (only parts not reached), to pass to reformReach together with any place exclusions.

/** One county part of a municipality (a county subdivision). */
export interface MunicipalPart {
  /** 10-digit county subdivision code: state (2) + county (3) + county subdivision (5). */
  geoid: string;
  /** 2020 decennial total population (PL 94-171 P1_001N). */
  pop2020: number;
  /** Land area in square metres (2020 Gazetteer ALAND). */
  landSqM: number;
  /** ACS B25024_002 single-family detached homes, and B25024_001 all homes. */
  sfDetached: number;
  housingUnits: number;
}

/** ACS B25024 county totals (same release as the parts), keyed by 5-digit county FIPS. */
export type CountyHomes = Map<string, { sfDetached: number; housingUnits: number }>;

/** "statewide" (official: nothing excluded); a population threshold (a municipality is reached when its whole 2020
 *  population is at least this); HB 2185 section 602(d) for buildings of `homes` homes; or chosen counties. */
export type ReachSetting =
  | "statewide"
  | { minPopulation: number }
  | { hb2185Homes: 2 | 3 | 4; districtShare?: number }
  | { counties: string[] };

/** HB 2185 section 602(d) thresholds: [homes per building, population at least, density above (per sq mi)]. */
export const HB2185_TIERS: ReadonlyArray<readonly [2 | 3 | 4, number, number]> = [[2, 5000, 300], [3, 10000, 400], [4, 20000, 500]];
const SQ_M_PER_SQ_MI = 2589988.110336;

/** Municipality key: state (2) + county subdivision (5). In Pennsylvania a city, borough or town has the same 5-digit
 *  code as a place and as a county subdivision, so this equals its 7-digit place code (Philadelphia 4260000,
 *  Pittsburgh 4261000). */
export const municipality = (geoid: string): string => geoid.slice(0, 2) + geoid.slice(5, 10);

/** Whole municipalities: population and land summed over their county parts. */
export function wholeMunicipalities(parts: MunicipalPart[]): Map<string, { pop2020: number; landSqM: number; parts: number }> {
  const out = new Map<string, { pop2020: number; landSqM: number; parts: number }>();
  const seen = new Set<string>();
  for (const p of parts) {
    if (!/^\d{10}$/.test(p.geoid)) throw new Error(`reach: county subdivision ${p.geoid} is not a 10-digit code`);
    if (seen.has(p.geoid)) throw new Error(`reach: county subdivision ${p.geoid} listed twice`);
    if (!(p.pop2020 >= 0) || !(p.landSqM > 0)) throw new Error(`reach: county subdivision ${p.geoid} needs population >= 0 and land > 0`);
    seen.add(p.geoid);
    const m = out.get(municipality(p.geoid)) ?? { pop2020: 0, landSqM: 0, parts: 0 };
    m.pop2020 += p.pop2020;
    m.landSqM += p.landSqM;
    m.parts += 1;
    out.set(municipality(p.geoid), m);
  }
  return out;
}

/** The largest building HB 2185 section 602(d) allows in each municipality: 4, 3 or 2 homes, or 0 (none of its
 *  clauses applies). Population "at least" the threshold, density "exceeds" it, both of the whole municipality. */
export function hb2185MaxHomes(parts: MunicipalPart[]): Map<string, 0 | 2 | 3 | 4> {
  const out = new Map<string, 0 | 2 | 3 | 4>();
  for (const [muni, m] of wholeMunicipalities(parts)) {
    const density = m.pop2020 / (m.landSqM / SQ_M_PER_SQ_MI);
    let max: 0 | 2 | 3 | 4 = 0;
    for (const [homes, pop, dens] of HB2185_TIERS) if (m.pop2020 >= pop || density > dens) max = homes;
    out.set(muni, max);
  }
  return out;
}

/** The county parts a setting does not reach, as ExcludedPlace rows for reformReach. `alreadyExcluded` are the
 *  7-digit places a run already excludes (e.g. SB 1346's Philadelphia and Pittsburgh): a part of the same
 *  municipality is left out of the result so the two exclusions nest instead of counting it twice. Each must be a
 *  municipality of `parts` (in Pennsylvania a city, borough or town's place code is its county subdivision code); any
 *  other code is refused, since nesting could not be checked. */
export function reachExclusions(parts: MunicipalPart[], counties: CountyHomes, setting: ReachSetting, alreadyExcluded: string[] = []): ExcludedPlace[] {
  if (setting === "statewide") return [];
  const whole = wholeMunicipalities(parts);
  const tiers = "hb2185Homes" in setting ? hb2185MaxHomes(parts) : undefined;
  const chosen = "counties" in setting ? new Set(setting.counties) : undefined;
  if ("minPopulation" in setting && !(setting.minPopulation >= 0)) throw new Error("reach: minPopulation must be >= 0");
  if (tiers && !HB2185_TIERS.some(([h]) => h === (setting as { hb2185Homes: number }).hb2185Homes)) throw new Error("reach: hb2185Homes is 2, 3 or 4");
  const district = "hb2185Homes" in setting ? (setting.districtShare ?? 0) : 0;
  if (!(district >= 0 && district <= 1)) throw new Error("reach: districtShare must lie in [0, 1]");
  if (chosen) for (const c of chosen) if (!/^\d{5}$/.test(c)) throw new Error(`reach: chosen county ${c} is not a 5-digit code`);
  const skip = new Set(alreadyExcluded);
  for (const a of skip) {
    if (!whole.has(a)) throw new Error(`reach: already-excluded place ${a} is not a municipality (state + county subdivision code) of the given county subdivisions, so the two exclusions cannot nest`);
  }
  const out: ExcludedPlace[] = [];
  for (const p of parts) {
    const muni = municipality(p.geoid);
    const county = p.geoid.slice(0, 5);
    const reached = "minPopulation" in setting ? whole.get(muni)!.pop2020 >= setting.minPopulation
      : tiers ? tiers.get(muni)! >= (setting as { hb2185Homes: number }).hb2185Homes
        : chosen!.has(county);
    if (reached || skip.has(muni)) continue;
    const c = counties.get(county);
    if (!c) throw new Error(`reach: no county totals for ${county}`);
    const kept = 1 - district;
    out.push({ place: p.geoid, county, placeSfDetached: p.sfDetached * kept, countySfDetached: c.sfDetached,
      placeHousingUnits: p.housingUnits * kept, countyHousingUnits: c.housingUnits });
  }
  return out;
}
