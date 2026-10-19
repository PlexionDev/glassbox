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
  /** 7-digit FIPS place code (state + place). */
  place: string;
  /** 5-digit county FIPS the place lies in (a place in several counties is not supported). */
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

/** Reach per county: 1 − the excluded places' shares of the county's single-family detached homes and of all homes. */
export function reformReach(excluded: ExcludedPlace[]): Map<string, Reach> {
  const out = new Map<string, Reach>();
  const seen = new Set<string>();
  for (const e of excluded) {
    if (!/^\d{7}$/.test(e.place) || !/^\d{5}$/.test(e.county) || e.place.slice(0, 2) !== e.county.slice(0, 2)) {
      throw new Error(`exclusion: place ${e.place} / county ${e.county} — use a 7-digit place and its 5-digit county in the same state`);
    }
    const r = out.get(e.county) ?? { lots: 1, units: 1, places: [] };
    if (seen.has(e.place)) throw new Error(`exclusion: place ${e.place} listed twice`);
    seen.add(e.place);
    r.lots = Math.max(0, r.lots - share(e.placeSfDetached, e.countySfDetached, e.place));
    r.units = Math.max(0, r.units - share(e.placeHousingUnits, e.countyHousingUnits, e.place));
    r.places.push(e.place);
    out.set(e.county, r);
  }
  return out;
}
