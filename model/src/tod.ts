/**
 * Station areas — homes and land within a radius of major transit stops (TOD benchmark).
 *
 * What:   Per county, the housing units and land (sq mi) within `radius`
 *         miles of any rail stop, approximated from census tracts.
 * Why:    TOD upzoning applies near major stops (D-050); the scenario needs
 *         how much is there, county by county.
 * Method: Without tract shapes, each tract is a disk of its land area around
 *         its internal point. A tract counts if any stop lies within
 *         radius + the tract's own radius; its covered share is the station
 *         circles' area (π·radius² per nearby stop) over the tract's area,
 *         capped at 1. Dense small tracts near a station count fully; large
 *         suburban tracts count partly. An approximation, stated as such.
 *         Tracts already at or above `maxDensity` homes per sq mi are left
 *         out: their land is mostly zoned and built at mid-rise density
 *         already, so an upzoning adds little there (D-053).
 *         Frequent bus stops (D-239, `unionStops`) sit close together along
 *         corridors, so their circles are not added up: the tract's covered
 *         share is the fraction of 64 evenly spread points of its disk within
 *         `radius` of any such stop (the union of their circles, so stops in
 *         several feeds or facing each other count once), and the tract takes
 *         the larger of that share and the station share above (where rail and
 *         bus both reach a tract this understates their combined coverage: it
 *         errs low).
 */

export interface Tract {
  tract: string;
  geoid: string;
  lat: number;
  lon: number;
  landSqmi: number;
  housingUnits: number;
}

export interface Stop {
  lat: number;
  lon: number;
}

export interface StationArea {
  geoid: string;
  housingUnits: number;
  landSqmi: number;
  tracts: number;
}

const EARTH_MI = 3958.8;

export function milesBetween(a: Stop, b: Stop): number {
  const toRad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * toRad;
  const dLon = (b.lon - a.lon) * toRad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * toRad) * Math.cos(b.lat * toRad) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_MI * Math.asin(Math.min(1, Math.sqrt(h)));
}

const SAMPLE = 64;
const GOLDEN = Math.PI * (3 - Math.sqrt(5));

/** Share of a tract's disk within `radius` miles of any of `near` (the union of their circles), from 64 evenly spread points. */
function unionShare(t: Tract, near: Stop[], radius: number): number {
  if (!near.length) return 0;
  const R = Math.sqrt(t.landSqmi / Math.PI);
  const kx = 69.17 * Math.cos((t.lat * Math.PI) / 180);
  let hit = 0;
  for (let k = 0; k < SAMPLE; k++) {
    const r = R * Math.sqrt((k + 0.5) / SAMPLE), th = k * GOLDEN;
    const p = { lat: t.lat + (r * Math.sin(th)) / 69.17, lon: t.lon + (r * Math.cos(th)) / kx };
    if (near.some((s) => milesBetween(p, s) <= radius)) hit++;
  }
  return hit / SAMPLE;
}

export function stationAreas(tracts: Tract[], stops: Stop[], radius: number, maxDensity = Infinity, unionStops: Stop[] = []): Map<string, StationArea> {
  const out = new Map<string, StationArea>();
  const circle = Math.PI * radius * radius;
  // Coarse grid on latitude/longitude (~0.05° cells) so each tract checks only nearby stops.
  const cell = 0.05;
  const grid = new Map<string, Stop[]>();
  for (const s of stops) {
    const k = `${Math.floor(s.lat / cell)},${Math.floor(s.lon / cell)}`;
    (grid.get(k) ?? grid.set(k, []).get(k)!).push(s);
  }
  const ugrid = new Map<string, Stop[]>();
  for (const s of unionStops) {
    const k = `${Math.floor(s.lat / cell)},${Math.floor(s.lon / cell)}`;
    (ugrid.get(k) ?? ugrid.set(k, []).get(k)!).push(s);
  }
  for (const t of tracts) {
    if (!(t.landSqmi > 0) || t.housingUnits / t.landSqmi >= maxDensity) continue;
    const reach = radius + Math.sqrt(t.landSqmi / Math.PI);
    const span = Math.ceil(reach / (cell * 69 * Math.cos((t.lat * Math.PI) / 180)) + 1);
    const ci = Math.floor(t.lat / cell), cj = Math.floor(t.lon / cell);
    let near = 0;
    const uNear: Stop[] = [];
    for (let i = ci - span; i <= ci + span; i++) {
      for (let j = cj - span; j <= cj + span; j++) {
        for (const s of grid.get(`${i},${j}`) ?? []) if (milesBetween(t, s) <= reach) near++;
        for (const s of ugrid.get(`${i},${j}`) ?? []) if (milesBetween(t, s) <= reach) uNear.push(s);
      }
    }
    if (near === 0 && uNear.length === 0) continue;
    const share = Math.max(near ? Math.min(1, (near * circle) / t.landSqmi) : 0, unionShare(t, uNear, radius));
    if (!(share > 0)) continue;
    const a = out.get(t.geoid) ?? { geoid: t.geoid, housingUnits: 0, landSqmi: 0, tracts: 0 };
    a.housingUnits += t.housingUnits * share;
    a.landSqmi += t.landSqmi * share;
    a.tracts += 1;
    out.set(t.geoid, a);
  }
  return out;
}
