/**
 * First reading of newly introduced housing bills (f7/record): the contract for app/public/bundles/first_reading.json
 * (bills/first_reading.py) and the in-app subscription list.
 *
 * What: `parseFirstReading` checks the file; `touches` says whether a bill reaches a district (a statewide bill reaches
 *       every district of its state); `forList` picks the bills that reach any district on the reader's list;
 *       `readList` and `writeList` keep the list in the reader's own browser storage (key LIST_KEY). Nothing is sent
 *       anywhere: no email, text or message, and no request leaves the page because of the list.
 * Inputs/outputs: plain values; the two storage helpers take the Storage object so tests can pass a stand-in.
 */
import type { StoredMapping } from "./billWatch.ts";

export type Chamber = "house" | "senate";
export interface Reach { statewide: boolean; named: string[]; house: string[]; senate: string[] }
export interface ReadBill {
  id: string; state: string; number: string | null; title: string | null; plain_title: string | null; sponsor: string | null;
  chamber: string | null; status: string | null; last_action: string | null; last_action_date: string | null;
  official_url: string; introduced: string | null; reading_posted: string | null; text: "read" | "refused" | "none";
  mapping: StoredMapping | null; figures: boolean; reach: Reach;
}
export interface ReadState {
  name: string; checked: string | null; verdict: "read" | "checked by hand"; session: string | null; source: string; file: string;
  reason: string | null; figures: boolean; house_total: number; senate_total: number;
}
export interface FirstReadingFile { schema_version: number; about: string; feed: string; states: Record<string, ReadState>; bills: ReadBill[] }

export function parseFirstReading(x: unknown): FirstReadingFile {
  const f = x as FirstReadingFile;
  if (!f || f.schema_version !== 1 || !Array.isArray(f.bills) || !f.states) throw new Error("first_reading.json: unexpected shape");
  for (const b of f.bills) if (b.figures && b.state !== "PA") throw new Error(`${b.id}: figures are for Pennsylvania only`);
  return f;
}

export interface Sub { state: string; chamber: Chamber; district: string; label?: string }
export const LIST_KEY = "glassbox-my-districts";
export const subKey = (s: Sub) => `${s.state}-${s.chamber}-${s.district}`;

export function touches(b: ReadBill, s: Sub): boolean {
  return b.state === s.state && (b.reach.statewide || b.reach[s.chamber].includes(s.district));
}
/** Bills that reach any district on the list, each with the districts it reaches. */
export function forList(f: FirstReadingFile, list: Sub[]): { bill: ReadBill; subs: Sub[] }[] {
  return f.bills.map((bill) => ({ bill, subs: list.filter((s) => touches(bill, s)) })).filter((x) => x.subs.length > 0);
}

export function readList(store: Pick<Storage, "getItem"> | null): Sub[] {
  try {
    const raw = JSON.parse(store?.getItem(LIST_KEY) ?? "[]") as unknown;
    return Array.isArray(raw) ? raw.filter((s): s is Sub => !!s && typeof s.state === "string" && (s.chamber === "house" || s.chamber === "senate") && typeof s.district === "string") : [];
  } catch {
    return [];
  }
}
export function writeList(store: Pick<Storage, "setItem"> | null, list: Sub[]): void {
  store?.setItem(LIST_KEY, JSON.stringify(list));
}

/** "Every House and Senate district (statewide)", or the places named and the count of districts they hold. */
export function reachText(b: ReadBill): string {
  if (b.reach.statewide) return "Every House and Senate district: the bill names no county or city, so it reaches the whole state.";
  return `${b.reach.named.join(", ")}: ${b.reach.house.length} House and ${b.reach.senate.length} Senate districts. Read from the places the bill names; where its reach turns on how a term is read, that is a question for counsel.`;
}
