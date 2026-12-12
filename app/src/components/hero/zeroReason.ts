/** The reason line for an area whose middle estimate is 0, read from a bill's official funnel setting (ZeroReason.tsx). */
import { formatCount } from "../../../lib/stats.ts";

type Q = { p10: number; p50: number; p90: number };
export type Official = { reach?: string; unlocked?: { lots?: Q }; fits?: { lots?: Q }; likely_built?: { homes?: Q }; other_reading?: { label?: string } };


/** The reason line from a bill's official funnel setting for one area (exported for tests). */
export function zeroReason(o: Official | null | undefined, bill: string): string | null {
  if (!o) return null;
  if (o.reach === "not_reached") return null; // the card already says "Not reached"
  const lots = o.unlocked?.lots, fits = o.fits?.lots, built = o.likely_built?.homes;
  let line: string | null = null;
  if (lots && lots.p50 === 0) line = `Why 0: the model finds no lots here that ${bill} makes eligible (median 0, 80% range ${formatCount(lots.p10)} to ${formatCount(lots.p90)}).`;
  else if (fits && fits.p50 === 0) line = `Why 0: ${bill} makes a median ${formatCount(lots?.p50 ?? 0)} lots eligible here, but in the model none has room for the added home (median 0 fit).`;
  else if (fits && built && built.p50 === 0) line = `Why 0: a median ${formatCount(fits.p50)} eligible lots here have room, but the share likely to build within five years puts the middle estimate at 0 (80% range ${formatCount(built.p10)} to ${formatCount(built.p90)} homes).`;
  if (line && o.reach === "uncertain" && o.other_reading?.label) line += ` ${o.other_reading.label}`;
  return line;
}

