/**
 * Finding a town from what a person types (D-540): a town name or a full mailing address, matched in the browser
 * against the town bundle at municipality level only. No geocoding service, no request: the bundle is already loaded.
 *
 * What: the text is lower-cased and stripped of punctuation. A ZIP code in it (five digits, with or without the four
 *       extra) is looked up in the bundle's ZIP code areas, which narrows the towns to the counties that area touches.
 *       In an address ("12 Main St, Ambler, PA 19002") the street part before the first comma is skipped, so a street
 *       named for a township does not count. Each municipality is matched on its name with and without its type word
 *       ("Lower Merion" or "Lower Merion township"); a match that also names the type, or is longer, ranks first.
 *       The result is one town when only one fits, a short list to choose from when several do (the many "Washington
 *       township"s, told apart by county), or none. Mailing town names often differ from the municipality (an
 *       "Ardmore" or "Pittsburgh" address can be in another township), so when the match came from an address the page
 *       says so and offers the county's other towns.
 * Inputs/outputs: plain values; no I/O.
 */
import type { Town, TownFile } from "./data.ts";

const TYPE_WORDS = ["township", "borough", "city", "town"];
export const norm = (s: string): string => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();
const base = (name: string) => norm(name).replace(new RegExp(`\\s+(${TYPE_WORDS.join("|")})$`), "");
const typeOf = (name: string) => new RegExp(`\\s(${TYPE_WORDS.join("|")})$`).exec(norm(name))?.[1] ?? "";

export interface LookupResult {
  /** The single best town, when only one fits. */
  town: Town | null;
  /** The towns that fit when more than one does (at most 12, best first). */
  choices: Town[];
  /** The counties of the ZIP code area found in the text, if any. */
  zipCounties: string[];
  zip: string | null;
  /** True when the text looked like a mailing address (a number and a comma): the mail-town caution applies. */
  address: boolean;
}

const has = (hay: string, needle: string) => needle.length > 0 && ` ${hay} `.includes(` ${needle} `);

export function lookupTown(file: TownFile, text: string): LookupResult {
  const raw = text.trim();
  const zipM = /\b(\d{5})(?:-\d{4})?\b(?!.*\b\d{5}\b)/.exec(raw);
  const zip = zipM && file.zips[zipM[1]!] ? zipM[1]! : null;
  const zipCounties = zip ? file.zips[zip]! : [];
  const parts = raw.split(",").map((p) => p.trim()).filter(Boolean);
  const address = parts.length > 1 && /\d/.test(parts[0]!);
  // the part to search: in an address, everything after the street; otherwise the whole text
  let hay = norm(address ? parts.slice(1).join(" ") : raw).replace(/\b(pa|penna|pennsylvania|usa|us)\b/g, " ").replace(/\s+/g, " ").trim();
  // a county named in the text ("Washington township, Greene County") narrows like a ZIP
  const countyNamed = Object.entries(file.counties).filter(([, c]) => has(hay, norm(c.name))).map(([id]) => id);
  for (const id of countyNamed) hay = ` ${hay} `.replace(` ${norm(file.counties[id]!.name)} `, " ").trim();
  let pool = file.towns;
  if (zipCounties.length) pool = pool.filter((t) => zipCounties.includes(t.county));
  if (countyNamed.length) {
    const narrowed = pool.filter((t) => countyNamed.includes(t.county));
    if (narrowed.length) pool = narrowed;
  }
  const scored: { t: Town; s: number }[] = [];
  if (hay) {
    for (const t of pool) {
      const full = norm(t.name), b = base(t.name);
      let s = 0;
      if (has(hay, full)) s = 100 + full.length;
      else if (has(hay, b)) s = 50 + b.length - (TYPE_WORDS.filter((w) => w !== typeOf(t.name)).some((w) => has(hay, `${b} ${w}`)) ? 100 : 0);
      if (s > 0) scored.push({ t, s });
    }
  }
  if (!scored.length) return { town: null, choices: [], zipCounties, zip, address };
  scored.sort((a, b) => b.s - a.s || (b.t.pop ?? 0) - (a.t.pop ?? 0) || a.t.name.localeCompare(b.t.name));
  const top = scored[0]!.s;
  // a longer name containing a shorter one wins ("Upper Darby" over "Darby"); ties are a choice for the reader
  const best = scored.filter((x) => x.s === top).map((x) => x.t);
  if (best.length === 1) return { town: best[0]!, choices: [], zipCounties, zip, address };
  return { town: null, choices: best.slice(0, 12), zipCounties, zip, address };
}

/** Towns whose name starts with or contains the typed text, for the list under the box (best first, at most 8). */
export function suggestTowns(file: TownFile, text: string): Town[] {
  const q = norm(text);
  if (q.length < 2) return [];
  const starts = file.towns.filter((t) => norm(t.name).startsWith(q));
  const contains = file.towns.filter((t) => !norm(t.name).startsWith(q) && norm(t.name).includes(q));
  return [...starts, ...contains].slice(0, 8);
}

/** The towns of the given counties, by name, for "choose your municipality". */
export function townsIn(file: TownFile, counties: string[]): Town[] {
  return file.towns.filter((t) => counties.includes(t.county)).sort((a, b) => a.name.localeCompare(b.name));
}
