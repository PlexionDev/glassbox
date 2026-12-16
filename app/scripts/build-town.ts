/**
 * Builds the town page's data (D-540): app/public/bundles/pa/town.json.
 *
 * What: every Pennsylvania municipality's reach, lots and likely homes under HB 2186, SB 1346 and HB 2185, copied as
 *       stored from the shipped funnel files (lib/town/data.ts says which fields), with each county's own figure, the
 *       2020 population, and the Pennsylvania ZIP code areas (ZCTAs) with their counties. One file, loaded whole, so a
 *       town or address typed on the page is matched in the browser and never sent anywhere.
 * Run:  node app/scripts/build-town.ts
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { TOWN_BILLS, paZips, populations, townFigures, type FunnelDoc, type TownCounty, type TownFile, type Town } from "../lib/town/data.ts";
import { decodeFunnelArea } from "../lib/funnelPacked.ts";

const ROOT = join(fileURLToPath(import.meta.url), "..", "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
export const TOWN_SOURCES = {
  index: "app/public/bundles/pa/funnel_geo/index.json",
  muni: "app/public/bundles/pa/funnel_geo/municipality/<id>.json",
  county: "app/public/bundles/pa/funnel_geo/county/<fips>.json",
  population: "data/frozen/census_cousub_reach/cousub_reach_pa.csv",
  zcta: "data/sample/treasury_fio_homeowners_zip/tab20_zcta520_county20_natl.txt",
};
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const sha = (p: string) => createHash("sha256").update(readFileSync(p)).digest("hex");

export function buildTown(): TownFile {
  const index = J(join(PA, "funnel_geo", "index.json")) as {
    run: { path: string; run_id: string; sha256: string };
    bills: Record<string, { name: string; kind: "adu" | "middle" }>;
    areas: { county: string[]; municipality: { id: string; name: string; county: string }[] };
  };
  const ws = J(join(PA, "workspace.json")) as { counties: Record<string, { name: string }> };
  const pop = populations(readFileSync(join(ROOT, TOWN_SOURCES.population), "utf8"));
  const bills = Object.fromEntries(TOWN_BILLS.map((b) => {
    const m = index.bills[b];
    if (!m) throw new Error(`funnel index has no ${b}`);
    return [b, { name: m.name, kind: m.kind }];
  })) as TownFile["bills"];
  const counties: Record<string, TownCounty> = {};
  for (const c of [...index.areas.county].sort()) {
    const doc = decodeFunnelArea<FunnelDoc>(J(join(PA, "funnel_geo", "county", `${c}.json`)));
    const name = ws.counties[c]?.name ?? doc.name;
    counties[c] = { name, b: Object.fromEntries(TOWN_BILLS.map((b) => {
      const f = townFigures(doc, b);
      return [b, { homes: f?.homes ?? null, src: `bundles/pa/funnel_geo/county/${c}.json#/bills/${b}/settings/official/likely_built/homes` }];
    })) };
  }
  const towns: Town[] = [...index.areas.municipality].sort((a, b) => a.id.localeCompare(b.id)).map((m) => {
    const doc = decodeFunnelArea<FunnelDoc>(J(join(PA, "funnel_geo", "municipality", `${m.id}.json`)));
    if (doc.id !== m.id) throw new Error(`funnel file ${m.id} holds ${doc.id}`);
    const b: Town["b"] = {};
    for (const bill of TOWN_BILLS) { const f = townFigures(doc, bill); if (f) b[bill] = f; }
    return { id: m.id, name: m.name, county: m.county, pop: pop[m.id] ?? null, b };
  });
  return {
    schema_version: "town-1",
    about: "What it means for my town: each municipality's reach, lots and likely homes under each Pennsylvania bill with a funnel, copied as stored from its funnel file (official settings). Loaded whole so the page matches a typed town or address in the browser and sends nothing.",
    sources: {
      funnel_index: `${TOWN_SOURCES.index} (SHA-256 ${sha(join(ROOT, TOWN_SOURCES.index))})`,
      funnel_run: index.run,
      municipality_files: `${TOWN_SOURCES.muni}#/bills/<bill>/settings/official (reach, unlocked/lots, fits/lots, likely_built/homes)`,
      county_files: `${TOWN_SOURCES.county}#/bills/<bill>/settings/official/likely_built/homes`,
      population: `${TOWN_SOURCES.population} (pop_2020; SHA-256 ${sha(join(ROOT, TOWN_SOURCES.population))})`,
      zcta: `${TOWN_SOURCES.zcta} (Census 2020 ZCTA to county relationship, Pennsylvania rows; SHA-256 ${sha(join(ROOT, TOWN_SOURCES.zcta))})`,
    },
    bills,
    counties,
    towns,
    zips: paZips(readFileSync(join(ROOT, TOWN_SOURCES.zcta), "utf8")),
  };
}

export const TOWN_OUT = join(PA, "town.json");

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const t = buildTown();
  writeFileSync(TOWN_OUT, `${JSON.stringify(t)}\n`);
  console.log(`${TOWN_OUT}: ${t.towns.length} municipalities, ${Object.keys(t.counties).length} counties, ${Object.keys(t.zips).length} ZIP code areas`);
}
