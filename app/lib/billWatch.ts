/**
 * Bill watch for the bill pickers (bills/watch.py; app/public/bundles/bill_watch.json).
 *
 * What: reads the watch file the daily check writes and turns it into what a bill picker shows: for a state, its
 *       check date (or that it is checked by hand, and why); each housing bill in the record with no final action and
 *       no bill definition, with its status, last action and date, official link, and the written rules' mapping of
 *       its printed text to lever settings (the same path as an uploaded bill, lib/billMapper.ts; its figures come
 *       from the lever grid on screen, labelled "Mapped automatically from the bill text"); for a bill we encoded and
 *       reviewed, its last action and the date the status was checked, and a flag when the record holds a newer
 *       printer's number than the one encoded.
 * Inputs/outputs: plain JSON values; no I/O. Every string is a record field as published (or null, left to the
 *       official page), or a fixed sentence written here.
 */
import type { Mapping, NotModelled, Proposal } from "./billMapper.ts";

export interface StoredMapping {
  printers_number: string | null; clause_count: number; not_modelled_total: number;
  proposals: Proposal[]; not_modelled: NotModelled[];
  /** r6fix (D-557): the sentences the written rules did not read (the first 25; null text: left to the official page) */
  sentence_count?: number; unread?: { clause: number; text: string | null }[]; unread_total?: number;
}
export interface WatchedBill {
  number: string | null; title: string | null; plain_title: string | null; sponsor: string | null; chamber: string | null;
  status: string | null; last_action: string | null; last_action_date: string | null; official_url: string; change: string | null;
  text_url: string | null; text: "read" | "refused" | "none"; mapping: StoredMapping | null;
}
export interface EncodedCheck {
  bill: string; last_action: string | null; last_action_date: string | null; checked: string;
  new_printers_number: boolean; current_printers_number: string | null; encoded_printers_number: string | null;
  /** Paul's ruling of 2026-12-10, from bills/definitions status.outcome: "died at the end of the 2025 to 2026 session; analyzed as a proposal" */
  outcome?: string | null;
}


export interface StateWatch {
  name: string; checked: string; verdict: "read" | "checked by hand"; reason: string | null; session: string | null; summary: string;
  /** "official", or the third party the records came from (Open States), shown beside the state's list */
  source?: string;
  /** LegiScan beside a state read from Open States: disagreements as notes, never merged (CC BY 4.0, credited) */
  cross_check?: { source: string; checked: string; notes: (string | null)[]; notes_total: number } | null;
  new_bills: WatchedBill[]; encoded: EncodedCheck[]; ended_count: number;
}
export interface BillWatchFile { schema_version: number; about: string; states: Record<string, StateWatch> }

export const NEW_LABEL = "New";
/** A stored mapping as the mapper's own shape, so watched and uploaded bills take one path. */
export function mappingOf(m: StoredMapping): Mapping {
  return { clauseCount: m.clause_count, proposals: m.proposals.map((p) => ({ ...p, quote: p.quote ?? "quote on the official page" })), notModelled: m.not_modelled.map((n) => ({ ...n, quote: n.quote ?? "quote on the official page" })), notModelledTotal: m.not_modelled_total,
    ...(m.unread ? { sentenceCount: m.sentence_count, unreadTotal: m.unread_total, unread: m.unread.map((u) => ({ clause: u.clause, text: u.text ?? "sentence on the official page" })) } : {}) };
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** 2026-11-26 as "November 26, 2026" (no dashes on screen). */
export function longDate(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  if (!m) return "date not recorded";
  return `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}`;
}

export function parseBillWatch(x: unknown): BillWatchFile {
  const f = x as BillWatchFile;
  if (!f || typeof f !== "object" || !f.states || typeof f.states !== "object") throw new Error("bill watch file: no states");
  return f;
}

export function watchFor(f: BillWatchFile | null, state: string): StateWatch | null {
  return f?.states[state] ?? null;
}

/** The title a picker shows: the plain title the record gives (a co-sponsorship memo title), else the official title. */
export function billTitle(b: Pick<WatchedBill, "title" | "plain_title">): string {
  return b.plain_title ?? b.title ?? "Title on the official page";
}

/** The last action with its date, the date left out when the action's own words already carry it. */
export function actionText(action: string | null, iso: string | null): string {
  if (!action) return `on the official page (${longDate(iso)})`;
  const year = /^(\d{4})/.exec(iso ?? "")?.[1];
  return year && action.includes(year) ? action.replace(/[\s,.]+$/, "") : `${action.replace(/[\s,.]+$/, "")} (${longDate(iso)})`;
}

/** "hb2186" as "HB 2186". */
export const billLabel = (id: string): string => id.replace(/^([a-z]+)\s*(\d+)$/i, (_, c: string, n: string) => `${c.toUpperCase()} ${n}`);

/**
 * One line under an encoded bill. Paul's ruling of 2026-12-10: a bill with an outcome (one that died) says so first,
 * in its definition's exact words, and its last action follows only as a dated fact from before the session ended,
 * never as its current status. A bill with no outcome shows its last action and when its status was checked.
 */
export function encodedLine(f: BillWatchFile | null, state: string, bill: string): { line: string; pn: string | null } | null {
  const w = watchFor(f, state);
  const e = w?.encoded.find((x) => x.bill === bill);
  if (!w || !e) return null;
  const action = e.outcome
    ? `${billLabel(e.bill)} ${e.outcome}. Last action before the session ended: ${actionText(e.last_action, e.last_action_date)}`
    : `Last action: ${actionText(e.last_action, e.last_action_date)}`;
  return {
    line: `${action}. Status checked ${longDate(e.checked)}.`,
    pn: e.new_printers_number
      ? `The official record now holds printer's number ${e.current_printers_number}; the model still reads printer's number ${e.encoded_printers_number} until the new text is encoded and checked.`
      : null,
  };
}

/** The picker's heading line for a state. */
/** Where a state's bills came from, in plain words. */
export function sourceLine(w: StateWatch): string {
  return !w.source || w.source === "official"
    ? `Source: ${w.name}'s official legislative record.`
    : `Source: ${w.source}, not ${w.name}'s own site.`;
}

export function watchHeading(w: StateWatch): string {
  if (w.verdict === "checked by hand") return `${w.name}: checked by hand. The official record was not read: ${w.reason ?? "refused under the project's access rules"}. No bill is listed or guessed.`;
  const n = w.new_bills.length;
  // D-4xx (docs lane, judging panel): one plain statement, no double negative
  // upload lane (judging panel, round 2): said of the bill watch's own finds, so it never reads as a verdict on a bill the user brings
  const waiting = n === 0 ? "the bill watch found no new housing bill for Glassbox to read" : n === 1 ? "the bill watch found one new housing bill for Glassbox to read" : `the bill watch found ${n} new housing bills for Glassbox to read`;
  return `${w.name}, ${w.session ?? "current session"}: ${waiting}. Checked ${longDate(w.checked)}.`;
}
