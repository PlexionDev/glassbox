/**
 * Front lane (judging panel: searching "Pittsburgh" found nothing). Find a district by a place's name: a county or a
 * municipality. The committed funnel index (bundles/pa/funnel_geo/index.json, areas.municipality) lists each
 * municipality with its county and the House and Senate districts it falls in; a county's districts are those of its
 * municipalities.
 */
export type Muni = { id: string; name: string; county: string; house: string[]; senate: string[] };
export type PlaceHit = { key: string; name: string; county: string; countyName: string; kind: "county" | "municipality"; house: string[]; senate: string[] };

const sorted = (xs: Iterable<string>) => [...new Set(xs)].sort((a, b) => a.localeCompare(b, "en", { numeric: true }));

/** The municipalities from the funnel index (rows without a county are left out). */
export function parseMunis(raw: unknown): Muni[] {
  const rows = ((raw as { areas?: { municipality?: unknown[] } })?.areas?.municipality ?? []) as Record<string, unknown>[];
  return rows.filter((r) => r && r.id && r.name && r.county).map((r) => ({
    id: String(r.id), name: String(r.name), county: String(r.county),
    house: Array.isArray(r.house) ? r.house.map(String) : [], senate: Array.isArray(r.senate) ? r.senate.map(String) : [],
  }));
}

/** Places whose name matches the search (three letters or more): counties first, then municipalities. */
export function matchPlaces(q: string, counties: { id: string; name: string }[], munis: Muni[]): PlaceHit[] {
  const s = q.trim().toLowerCase();
  if (s.length < 3) return [];
  const cname = new Map(counties.map((c) => [c.id, c.name]));
  const hits: PlaceHit[] = [];
  for (const c of counties) if (c.name.toLowerCase().includes(s)) {
    const ms = munis.filter((m) => m.county === c.id);
    hits.push({ key: `c${c.id}`, name: c.name, county: c.id, countyName: c.name, kind: "county", house: sorted(ms.flatMap((m) => m.house)), senate: sorted(ms.flatMap((m) => m.senate)) });
  }
  for (const m of munis) if (m.name.toLowerCase().includes(s)) hits.push({ key: `m${m.id}`, name: m.name, county: m.county, countyName: cname.get(m.county) ?? m.county, kind: "municipality", house: sorted(m.house), senate: sorted(m.senate) });
  return hits.slice(0, 8);
}
