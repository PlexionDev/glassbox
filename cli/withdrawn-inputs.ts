/**
 * Withdrawn inputs (D-444): tables, or rows of a table, whose source the access gate now refuses and for which no
 * allowed official channel exists (validation/d444/input_withdrawals.json).
 *
 * What: withdrawnTables() and withdrawnFeeds() read the registration. They apply only when the registration says
 *       applied (set at the version 6 rerun) or a measurement run sets GLASSBOX_D444_APPLY=1; otherwise both are empty
 *       and every run reads its inputs as before. A withdrawn table is read as missing: the model's existing behaviour
 *       without it (flood shares 0, no labour-force term), each stated in the registration and labelled assumed.
 * Why:  nothing refused stays in a version 6 input (coordinator ruling, 2026-11-27).
 */
import { existsSync, readFileSync } from "node:fs";

export const WITHDRAWALS_FILE = "validation/d444/input_withdrawals.json";
type Reg = { applied: boolean; withdrawn: { table: string; feeds?: { feed_id: number }[] }[] };

function reg(): Reg | null {
  if (!existsSync(WITHDRAWALS_FILE)) return null;
  return JSON.parse(readFileSync(WITHDRAWALS_FILE, "utf8")) as Reg;
}

export function withdrawalsApplied(): boolean {
  const r = reg();
  return !!r && (r.applied || process.env.GLASSBOX_D444_APPLY === "1");
}

/** Tables withdrawn whole (a table withdrawn by rows, frequent_bus_stops, is not listed here). */
export function withdrawnTables(): Set<string> {
  const r = reg();
  if (!r || !withdrawalsApplied()) return new Set();
  // a measurement run may apply some withdrawals only, to report what moves by source (GLASSBOX_D444_ONLY=table,...)
  const only = process.env.GLASSBOX_D444_ONLY?.split(",").filter(Boolean);
  return new Set(r.withdrawn.filter((w) => !w.feeds && (!only || only.includes(w.table))).map((w) => w.table));
}

/** Feed ids whose stops are withdrawn from frequent_bus_stops. */
export function withdrawnFeeds(): Set<string> {
  const r = reg();
  if (!r || !withdrawalsApplied()) return new Set();
  return new Set(r.withdrawn.flatMap((w) => (w.feeds ?? []).map((f) => String(f.feed_id))));
}
