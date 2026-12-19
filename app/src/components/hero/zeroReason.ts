/** The reason line for an area whose middle estimate is 0, read from a bill's official funnel setting (ZeroReason.tsx). */
import { formatCount } from "../../../lib/stats.ts";

type Q = { p10: number; p50: number; p90: number };
export type Official = { reach?: string; unlocked?: { lots?: Q }; fits?: { lots?: Q }; likely_built?: { homes?: Q }; other_reading?: { label?: string; unlocked?: { lots?: Q }; fits?: { lots?: Q } } };

/** Pennsylvania's city classes, named (Philadelphia the first class, Pittsburgh the second). */
const CITY: Record<string, string> = { "city of the first class": "Philadelphia (a city of the first class)", "city of the second class": "Pittsburgh (a city of the second class)" };

/** The county that is one of those cities (Philadelphia County is the city of Philadelphia). */
const COUNTY_CLASS: Record<string, string> = { "42101": "city of the first class", "42003": "city of the second class" };

/** The cities the label says the run's reading reaches (true) or leaves out (false), named. */
function citiesWhere(o: Official, runReaches: boolean, county?: string): string[] {
  const only = county ? COUNTY_CLASS[county] : undefined;
  return [...(o.other_reading?.label ?? "").matchAll(/(city of the [a-z]+ class): run reading (reached|not reached)/g)]
    .filter((m) => (m[2] === "reached") === runReaches && (!only || m[1] === only)).map((m) => CITY[m[1]!] ?? m[1]!);
}

/**
 * Search lane (round 5: the card read "city of the first class: run reading not reached; other reading reached"): where
 * the run's reading leaves this place out and that is a question for counsel, the reason in plain words, and the other
 * reading's own figures for this area when the committed file has them (its eligible lots and the lots with room; it
 * holds no homes-built figure).
 */
function uncertainReason(o: Official, bill: string, left: string[]): string {
  const cities = left.join(" or ");
  let line = `Why 0: under Glassbox's reading, ${bill} does not reach ${cities}, so it counts no homes here. Whether the bill reaches ${left.length > 1 ? "them" : "it"} is a question for counsel.`;
  const lots = o.other_reading?.unlocked?.lots, fits = o.other_reading?.fits?.lots;
  if (lots && lots.p50 > 0) {
    line += ` If counsel reads it the other way, about ${formatCount(lots.p50)} lots here would be eligible (between ${formatCount(lots.p10)} and ${formatCount(lots.p90)})`;
    line += fits ? `, and about ${formatCount(fits.p50)} of them have room for an added home (between ${formatCount(fits.p10)} and ${formatCount(fits.p90)}).` : ".";
    line += " The published run does not estimate how many additional homes would be permitted within five years under that reading.";
  }
  return line;
}


/** The reason line from a bill's official funnel setting for one area (exported for tests); county: the area's id when
 *  it is a county, so Philadelphia County names Philadelphia alone. */
export function zeroReason(o: Official | null | undefined, bill: string, county?: string): string | null {
  if (!o) return null;
  if (o.reach === "not_reached") return null; // the card already says "Not reached"
  const left = o.reach === "uncertain" ? citiesWhere(o, false, county) : [];
  if (left.length) return uncertainReason(o, bill, left);
  const lots = o.unlocked?.lots, fits = o.fits?.lots, built = o.likely_built?.homes;
  let line: string | null = null;
  if (lots && lots.p50 === 0) line = `Why 0: the model finds no lots here that ${bill} makes eligible (median 0, range ${formatCount(lots.p10)} to ${formatCount(lots.p90)}).`;
  else if (fits && fits.p50 === 0) line = `Why 0: ${bill} makes a median ${formatCount(lots?.p50 ?? 0)} lots eligible here, but in the model none has room for the added home (median 0 fit).`;
  else if (fits && built && built.p50 === 0) line = `Why 0: a median ${formatCount(fits.p50)} eligible lots here have room, but the share likely to build within five years puts the middle estimate at 0 (range ${formatCount(built.p10)} to ${formatCount(built.p90)} homes).`;
  // the run's reading reaches the city here; say so in plain words (the label's "run reading reached" is not shown)
  const reached = o.reach === "uncertain" ? citiesWhere(o, true, county) : [];
  if (line && reached.length) line += ` Whether ${bill} reaches ${reached.join(" and ")} is a question for counsel; Glassbox reads it as reaching ${reached.length > 1 ? "them" : "it"}, so this figure counts ${reached.length > 1 ? "their" : "its"} lots.`;
  return line;
}

