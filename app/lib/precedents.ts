/**
 * "Who already did this" (f7/record): places that passed a reform like a Glassbox bill or benchmark, with the law, the
 * permits counted before and after, and Glassbox's forecast beside the outcome where one is already on the test record.
 *
 * What: the contract for app/public/bundles/precedents.json (app/scripts/build-precedents.ts builds it from the
 *       hand-written list bills/precedents/precedents.json), the pure helpers that resolve and word each anchored figure
 *       (`pointer`, `anchorValue`), and `precedentsFor`, which picks the places shown under a card by its kind of reform.
 *       Every figure names its record file and JSON Pointer; tests/app/precedents.test.ts re-reads every one.
 * Why:  the first question in caucus is "has anyone done this, and did it work?". The answer must come from the record,
 *       never from a new score: nothing here computes or scores anything.
 * Inputs/outputs: plain values; no I/O.
 */
import { formatCount } from "./stats.ts";
import { RANGE_INSIDE, RANGE_OUTSIDE } from "./knownFacts.ts";

export type Kind = "adu" | "missing_middle" | "parking" | "lot_size" | "tod" | "fees";
export const KINDS: Kind[] = ["adu", "missing_middle", "parking", "lot_size", "tod", "fees"];

/** A figure as shown, with the record it came from. */
export interface Anchored { text: string; src: string; ptr: string }
export interface PrecedentLink { url: string; label: string; note: string }
export interface Precedent {
  id: string; place: string; law: string; year: number;
  /** kind -> null, or a note shown when the place is listed under that kind (a bundle's part, for example) */
  kinds: Partial<Record<Kind, string | null>>;
  like: string; unlike: string; links: PrecedentLink[]; links_note: string | null; test: string; quantity: string;
  before: { text: string; anchors: Anchored[] } | null; before_note: string | null;
  after: { first: number; last: number; total: Anchored; by_year: { year: number; text: string }[] | null; by_year_src: { src: string; ptr: string } | null };
  forecast: { p10: Anchored; p50: Anchored; p90: Anchored };
  inside: boolean; inside_src: { src: string; ptr: string };
}
export interface PrecedentsFile {
  schema_version: number; about: string; links_source: string;
  sources: Record<string, { path: string; sha256: string }>;
  kinds: Record<Kind, string>; none_note: Record<Kind, string>;
  places: Precedent[];
}

/** RFC 6901 JSON Pointer lookup; throws on a missing step so a moved record fails loudly. */
export function pointer(doc: unknown, ptr: string): unknown {
  if (ptr === "") return doc;
  let cur: unknown = doc;
  for (const raw of ptr.split("/").slice(1)) {
    const k = raw.replace(/~1/g, "/").replace(/~0/g, "~");
    if (cur === null || typeof cur !== "object" || !(k in (cur as Record<string, unknown>))) throw new Error(`pointer ${ptr}: no ${k}`);
    cur = (cur as Record<string, unknown>)[k];
  }
  return cur;
}

export interface PartSpec { src: string; ptr: string; rule: "int" | "div" | "re"; by?: number; re?: string }
/** The number a part stands for: the value itself, the value divided by `by`, or the number a pattern finds in a text. */
export function anchorValue(doc: unknown, p: PartSpec): number {
  const v = pointer(doc, p.ptr);
  if (p.rule === "re") {
    const m = new RegExp(p.re!).exec(String(v));
    if (!m) throw new Error(`${p.src}${p.ptr}: pattern ${p.re} not found`);
    return Number(m[1]!.replace(/,/g, "")) / (p.by ?? 1);
  }
  if (typeof v !== "number") throw new Error(`${p.src}${p.ptr}: not a number`);
  return p.rule === "div" ? v / p.by! : v;
}
export const countText = (n: number): string => formatCount(n);

export function parsePrecedents(x: unknown): PrecedentsFile {
  const f = x as PrecedentsFile;
  if (!f || f.schema_version !== 1 || !Array.isArray(f.places) || !f.none_note) throw new Error("precedents.json: unexpected shape");
  return f;
}

/** Places shown under a card of this kind, oldest law first. */
export function precedentsFor(f: PrecedentsFile | null, kind: Kind | null): Precedent[] {
  if (!f || !kind) return [];
  return f.places.filter((p) => kind in p.kinds).sort((a, b) => a.year - b.year || a.place.localeCompare(b.place));
}

/** The kind of reform a card's mechanism or a law's lever is. Mechanisms not listed have no precedents. */
export function kindOf(mechanismOrLever: string | null | undefined): Kind | null {
  switch (mechanismOrLever) {
    case "adu": return "adu";
    case "missing_middle": return "missing_middle";
    case "parking": return "parking";
    case "tod": return "tod";
    case "fees": return "fees";
    case "lot_size": case "lot_size_cap": return "lot_size";
    default: return null;
  }
}

/** "2018 to 2019", or one year alone. */
export const yearsText = (a: number, b: number): string => (a === b ? String(a) : `${a} to ${b}`);

/** One plain sentence for each part of a row. */
export function rowText(p: Precedent): { before: string; after: string; forecast: string; verdict: string } {
  const by = p.after.by_year ? ` (${p.after.by_year.map((y) => `${y.text} in ${y.year}`).join(", ")})` : "";
  return {
    before: p.before ? `${p.before.text}.` : p.before_note ?? "Permits before the change are not in the open test record.",
    after: `${p.after.total.text} over ${yearsText(p.after.first, p.after.last)}${by}.`,
    forecast: `Forecast range on record: ${p.forecast.p10.text} to ${p.forecast.p90.text}, middle estimate ${p.forecast.p50.text}.`,
    verdict: `The actual count was ${p.inside ? RANGE_INSIDE : RANGE_OUTSIDE}.`,
  };
}
