/**
 * Map your own bill (D-442): bill text a user pastes or loads stays in the browser; written keyword and clause rules
 * (no AI reading) propose which levers it changes and to what setting, each proposal with the quoted words it came
 * from, applied at once (no confirming step); the user may change or drop any setting; the result is read from the lever
 * grid (lib/ownScenario.ts) and
 * labelled "Mapped automatically from the bill text" (then "Mapped automatically, then adjusted by you" once a setting is
 * changed). Bills the watch finds go through the same rules (app/scripts/map-watched-bills.ts). Operative clauses no
 * rule matches are listed as not modelled.
 *
 * What: clausesOf splits the text into clauses (sentences and numbered paragraphs). MAP_RULES are hand-written: each
 *       names a lever, the starting point it belongs to (lib/ownScenario.ts OWN_BASES), a pattern, and how the setting
 *       is read from the matched words (a number or a word the pattern captured, snapped to a setting the lever's
 *       control offers; a value outside what the lever holds is kept as read, with the bill's words, and flagged).
 *       mapBill returns the proposals, the clauses not modelled, and the parts: one per starting point the
 *       proposals touch (as mapped, or as the user changed them), each with its settings, ready for ownResult.
 *       figureGate (upload lane, Paul's ruling "no figure when clauses were not modelled, flag out-of-range values, flag
 *       contradictions") says whether a figure may show: never while any clause is not modelled, any value in use lies
 *       outside the lever's range or the stored grid's range, or two clauses set one lever to different settings.
 * Inputs/outputs: strings in, plain values out; no I/O, nothing is sent anywhere.
 */
import { LEVER_GROUPS, POLICY_LEVERS, effectiveSettings, ledger, settingText, type LeverId, type LeversFile, type Settings } from "./levers.ts";
import { baseOf, gridRange, type OwnState } from "./ownScenario.ts";
import type { PolicyId } from "./workspace.ts";

/** Paul's ruling (D-442): one path and one label for every bill not reviewed by us, uploaded or found by the watch. */
export const AUTO_LABEL = "Mapped automatically from the bill text";
export const AUTO_NOTE = "Glassbox has not reviewed this bill's reach and clauses.";
export const ADJUSTED_LABEL = "Mapped automatically, then adjusted by you";
export const REVIEWED_LABEL = "Reviewed by Glassbox";
export const mappedLabel = (edits: Record<string, unknown>): string => (Object.keys(edits).length ? ADJUSTED_LABEL : AUTO_LABEL);
export const MAX_QUOTE_WORDS = 14;

export interface Proposal {
  id: string; rule: string; base: string; lever: LeverId | null; value: string | number | null; quote: string; clause: number; note: string | null;
  /** Upload lane: for a value the lever does not hold, what the bill says in plain words (the value is kept as read, never clamped). */
  said?: string;
}
export interface NotModelled {
  clause: number; quote: string; why: string;
  /** Upload lane follow-up: a ban or a requirement that runs against what other clauses allow: the base ("adu", "middle")
   * or the rule ("adu_parking", "parking_cap", "parking_none") it contradicts; figureGate pairs it with those clauses. */
  conflicts?: string;
}
export interface Mapping { clauseCount: number; proposals: Proposal[]; notModelled: NotModelled[]; /** all unmatched operative clauses (a stored mapping keeps the first ones only) */ notModelledTotal: number }

const WORDS: Record<string, number> = { zero: 0, no: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, ten: 10, fourteen: 14, fifteen: 15, twenty: 20, "twenty-five": 25, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, "seventy-five": 75, eighty: 80, ninety: 90, "one hundred": 100, hundred: 100, "one-half": 0.5, "one half": 0.5, half: 0.5, "one-quarter": 0.25, quarter: 0.25, "three-quarters": 0.75, "three-quarter": 0.75 };
const num = (s: string | undefined): number | null => {
  if (s === undefined) return null;
  const t = s.toLowerCase().replace(/,/g, "").trim();
  if (t in WORDS) return WORDS[t]!;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
};

/** Clauses: numbered paragraphs and sentences, whitespace collapsed; very short fragments dropped. */
export function clausesOf(text: string): string[] {
  return text
    .replace(/\r/g, "")
    .split(/\n\s*\n|(?<=[.;:])\s+(?=[A-Z(\d])|\n(?=\s*(?:\(\w{1,4}\)|\d+\.)\s)/)
    .map((c) => c.replace(/\s+/g, " ").trim())
    .filter((c) => c.split(" ").length >= 4);
}

/** At most MAX_QUOTE_WORDS words of the clause around the match. */
export function quoteAround(clause: string, index: number, length: number): string {
  const words = clause.split(" ");
  let pos = 0, first = 0, last = words.length - 1;
  for (let i = 0; i < words.length; i++) {
    if (pos <= index) first = i;
    if (pos <= index + length) last = i;
    pos += words[i]!.length + 1;
  }
  const span = last - first + 1;
  if (span >= MAX_QUOTE_WORDS) return words.slice(first, first + MAX_QUOTE_WORDS).join(" ");
  const pad = Math.floor((MAX_QUOTE_WORDS - span) / 2);
  const a = Math.max(0, first - pad);
  return words.slice(a, Math.min(words.length, a + MAX_QUOTE_WORDS)).join(" ");
}

interface Rule {
  id: string; base: string; lever: LeverId | null; re: RegExp;
  /** No later rule is tried on a clause this rule matched. */
  stop?: boolean;
  /** For a rule with no lever: why the clause needs no setting (already the model's setting). */
  note?: string;
  /** The setting read from the match; { out, said } is a value the lever does not hold (flagged beside the lever, never clamped). */
  read: (m: RegExpExecArray) => string | number | null | Out | Nm;
}
interface Out { out: string | number; said: string }
/** A clause the rule recognises but cannot set: listed as not modelled with why. */
interface Nm { nm: string }
const choice = (lever: LeverId, v: string, said: string): string | Out => (LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control as { options?: { value: string }[] } | undefined)?.options?.some((o) => o.value === v) ? v : { out: v, said };

/** The base of a timing note: no starting point, never a part. */
export const TIMING_BASE = "timing";
export const EFFECTIVE_NOTE = "Set by the bill, not modelled: when the act takes effect. As for the bills Glassbox encoded, the stored runs start the change at once; a later start lowers the five-year figure somewhat.";

/** The base of a "where it applies" clause of its own: its setting goes to every part that has the lever (partsOf). */
export const REACH_BASE = "reach";
const REACH_RE = /\bpopulation\s+(?:of\s+)?(?:at least|not less than|no less than|more than|over|greater than|exceeding|above|in excess of)\s+([\d,]{4,})\b|\bpopulation\s+(?:of\s+)?([\d,]{4,})\s+(?:or more|or greater|or above|and over|and above)\b/i;
/** A waiver or a prohibition of fees (a 100 percent cut). */
const FEE_WAIVE = /\bwaiv\w*\b[^.;]*\bfees?\b|\bfees?\b[^.;]*\b(?:shall be|are|is|be)\s+(?:hereby\s+)?(?:waived|prohibited|banned|eliminated|abolished|repealed)\b|\b(?:may|shall|must)\s+not\s+(?:charge|impose|assess|levy|collect)\b[^.;]*\bfees?\b/i;
/** Why an ADU fee waiver is read but not counted (the fee lever cuts fees on every new home). */
export const ADU_FEE_WHY = "a fee waiver for ADUs (a fee change that makes ADUs easier to build, not a ban on them): the fee lever cuts fees on every new home, not on ADUs alone, so this clause is not counted; leaving it out keeps the ADU figure on the low side on this point";

/** The written rules, applied to every clause in order. */
export const MAP_RULES: Rule[] = [
  // a pure effective-date clause and nothing else: set by the bill, not modelled, shown as a note (as in the encoded bills'
  // tables); it does not block the figure. Any other content in the clause keeps it strict.
  { id: "effective_date", base: TIMING_BASE, lever: null, stop: true,
    re: /^(?:section\s+\d+\.\s*)?this act shall take effect\s+(?:immediately|in\s+[\w-]+(?:\s+\(\d+\))?\s+(?:days?|months?|years?)|[\w-]+(?:\s+\(\d+\))?\s+(?:days?|months?|years?)\s+after\s+(?:final\s+)?enactment|upon\s+(?:final\s+)?enactment|(?:on\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2},\s+\d{4})\.?$/i,
    note: EFFECTIVE_NOTE, read: () => null },
  // only a clause that bars requiring parking for an ADU (a clause that requires spaces is caught before the rules run)
  { id: "adu_parking", base: "adu", lever: null, stop: true, re: /\b(?:may not|shall not|cannot|must not)\s+(?:require|impose|mandate|enforce)\b[^.;]*\bparking\b[^.;]*\baccessory dwelling units?\b|\baccessory dwelling units?\b[^.;]*\b(?:no|without)\s+(?:off-street\s+)?parking\b[^.;]*\b(?:required|requirement)\b/i,
    note: "already the model's setting: every ADU run requires no parking for an ADU", read: () => null },
  { id: "adu_per_lot", base: "adu", lever: "adu_per_lot", re: /\b(one|two|1|2)\s+accessory dwelling units?\s+(?:per|on (?:each|a|any|every))\s+(?:residential\s+)?lot\b/i,
    read: (m) => String(num(m[1])) },
  { id: "adu_min_size", base: "adu", lever: "adu_min_size", re: /accessory dwelling units?\b[^.;]*?\b(?:at least|a minimum of|no less than|not less than)\s+([\d,]+)\s+square feet/i,
    read: (m) => { const v = num(m[1]); return v !== null && v >= 400 && v <= 1000 ? Math.round(v / 50) * 50 : v === null ? null : { out: v, said: `${m[1]} square feet` }; } },
  { id: "adu_owner", base: "adu", lever: "owner_occupancy", re: /\b(?:may not|shall not|cannot)\s+require\s+(?:that\s+)?(?:the\s+)?owner\b[^.;]*\b(?:occupy|reside|live)\b|\b(may not|shall not|cannot|prohibit\w*)\b[^.;]*\bowner[- ]occupan\w*|\bowner[- ]occupan\w*[^.;]*\b(may not|shall not|is prohibited|are prohibited)\b/i,
    read: () => "barred" },
  { id: "adu_owner_may", base: "adu", lever: "owner_occupancy", re: /\bmay require\b[^.;]*\bowner[- ]occupan\w*/i, read: () => "may_require" },
  { id: "adu_setback", base: "adu", lever: "setbacks", re: /\bsetbacks?\b[^.;]*?\b(?:greater than|more than|exceed\w*|in excess of)\s+(\w+)\s+(?:\(\d+\)\s+)?feet/i,
    read: (m) => { const v = num(m[1]); return v === 0 ? "none" : v !== null && v <= 4 ? "bill_4ft" : { out: `${m[1]}_ft`, said: `a ${m[1]} foot limit` }; } },
  { id: "adu_clock", base: "adu", lever: "adu_clock", re: /\b(?:within|after|not later than)\s+(\w+)\s+(?:\(\d+\)\s+)?(?:calendar\s+|business\s+)?days\b[^.;]*\bdeemed (?:approved|granted)|\bdeemed (?:approved|granted)\b[^.;]*?\b(\w+)\s+(?:\(\d+\)\s+)?(?:calendar\s+)?days/i,
    read: (m) => num(m[1] ?? m[2]) === 14 ? "on" : { out: `${m[1] ?? m[2]}_days`, said: `a ${m[1] ?? m[2]} day deadline` } },
  { id: "adu_any", base: "adu", lever: null, re: /\baccessory dwelling units?\b/i, read: () => null },
  // a building type sets homes per lot only where the clause allows it (a definition or a code requirement does not)
  { id: "homes_per_lot", base: "middle", lever: "homes_per_lot", re: /\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)(?:es)?\b(?=[^.;]*\b(?:permitted use|shall (?:be )?(?:permit|allow)\w*|by right|(?:may|shall|must) not (?:prohibit|exclude)))|\b(?:shall (?:be )?(?:permit|allow)\w*|by right|(?:may|shall|must) not (?:prohibit|exclude))\b[^.;]*\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)/i,
    // the largest building type the clause names (a clause listing "duplex, triplex or quadplex" allows four homes)
    read: (m) => Math.max(...[...m.input.matchAll(/\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)/gi)]
      .map((x) => ({ duplex: 2, "two-family": 2, triplex: 3, "three-family": 3, quadplex: 4, fourplex: 4, "four-family": 4 } as Record<string, number>)[x[1]!.toLowerCase()] ?? 0)) || null },
  { id: "homes_units", base: "middle", lever: "homes_per_lot", re: /\b(?:up to|at least|no fewer than)\s+(two|three|four|five|six|2|3|4|5|6)\s+(?:dwelling\s+|housing\s+)?units\b[^.;]*\bsingle-family\b|\bsingle-family\b[^.;]*\b(?:up to|at least)\s+(two|three|four|five|six|2|3|4|5|6)\s+(?:dwelling\s+|housing\s+)?units\b/i,
    read: (m) => num(m[1] ?? m[2]) },
  // a height limit, not any mention of stories (a building type or a code threshold is not a height limit)
  { id: "max_stories", base: "middle", lever: "max_stories", re: /\b(?:up to|not (?:more|greater) than|no more than|a maximum of|(?:a )?maximum height of|at least)\s+(one|two|three|four|1|2|3|4)\s+(?:\(\d\)\s+)?stor(?:y|ies)\b(?![- ]?(?:building|structure|dwelling))/i, read: (m) => choice("max_stories", String(num(m[1])), `${m[1]} stories`) },
  { id: "parking_cap", base: "parking", lever: "parking_per_home", stop: true, re: /\b(?:more than|exceed\w*|in excess of)\s+(one-half|one half|0\.5|one|two|1|2)\s+(?:off-street\s+)?parking spaces?\s+(?:for each|per)\s+(?:dwelling\s+)?unit/i,
    read: (m) => choice("parking_per_home", String(num(m[1])), `${m[1]} parking spaces per home`) },
  { id: "parking_none", base: "parking", lever: "parking_per_home", re: /\b(?:may not|shall not|cannot)\s+(?:require|impose|enforce|mandate)\b[^.;]*\b(?:minimum\s+)?(?:off-street\s+)?parking\b|\bminimum parking requirements?\b[^.;]*\b(?:prohibited|repealed|abolished|may not|shall not)\b/i,
    read: () => "0" },
  // a percent cut, fees before or after the verb ("fees ... reduced by 40 percent", "reduce its impact fees ... by 50
  // percent", "cut fees by half"); a value past what the grid holds is flagged, never clamped
  { id: "fee_cut", base: "fees", lever: "fee_cut", stop: true, re: /\bfees?\b[^.;]*?\b(?:reduc\w*|cut|lower\w*)\b[^.;]*?\bby\s+(?:([\d.]+|[a-z]+(?:-[a-z]+)?)\s*(?:percent|per cent|%)|(one-half|one half|half))|\b(?:reduc\w*|cut|lower\w*)\b[^.;]*?\bfees?\b[^.;]*?\bby\s+(?:([\d.]+|[a-z]+(?:-[a-z]+)?)\s*(?:percent|per cent|%)|(one-half|one half|half))/i,
    read: (m) => {
      const t = m[1] ?? m[3]; const v = t !== undefined ? (num(t) ?? Number.NaN) / 100 : 0.5;
      if (!Number.isFinite(v)) return null;
      return v > 0 && v <= 1 ? v : { out: v, said: `a ${t} percent cut` };
    } },
  { id: "fee_waive", base: "fees", lever: "fee_cut", stop: true, re: FEE_WAIVE, read: () => 1 },
  { id: "fee_cap", base: "fees", lever: "fee_cut", stop: true, re: /\bfees?\b[^.;]*\b(?:may not|shall not|must not|not to)\s+exceed\b[^.;]*\$\s?[\d,]+|\$\s?[\d,]+[^.;]*\bfees?\b[^.;]*\b(?:cap|maximum|limit)\b/i,
    read: () => ({ nm: "a dollar cap on fees: the fee lever is a percent cut of today's fees, and what a dollar cap cuts depends on each town's fees, which the written rules cannot read" }) },
  { id: "tod_radius", base: "tod", lever: "tod_radius", re: /\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b[^.;]*\b(?:transit|station|stop)\b|\b(?:transit|station|stop)\b[^.;]*\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b/i,
    read: (m) => { const v = num(m[1] ?? m[2]); return v !== null && v >= 0.25 && v <= 0.75 ? v : v === null ? null : { out: v, said: `a ${m[1] ?? m[2]} mile radius` }; } },
  // a cap on minimum lot size: a clause that bars requiring more, or reduces the requirement, to a stated area (a clause
  // that only names a lot size as a condition, such as where ADUs go, is not a cap)
  { id: "min_lot_size", base: "lots", lever: "min_lot_size", re: /\b(?:may not|shall not|cannot)\s+(?:require|impose|establish|adopt|enforce)\b[^.;]*\bminimum lot (?:size|area)s?\b[^.;]*?\b([\d,]+)\s+square feet|\bminimum lot (?:size|area)s?\b[^.;]*\b(?:may not|shall not|cannot)\s+exceed\b[^.;]*?\b([\d,]+)\s+square feet|\breduc\w*\s+minimum lot (?:size|area)s?(?:\s+requirements?)?\s+to\s+([\d,]+)\s+square feet/i,
    read: (m) => choice("min_lot_size", String(num(m[1] ?? m[2] ?? m[3])), `${m[1] ?? m[2] ?? m[3]} square feet`) },
  { id: "single_stair", base: "lots", lever: "single_stair", re: /\bsingle[- ](?:stair|exit)\w*\b[^.;]*?\b(four|five|six|4|5|6)\s+(?:\(\d\)\s+)?stor(?:y|ies)/i,
    read: (m) => choice("single_stair", String(num(m[1])), `${m[1]} stories`) },
  // where the bill applies: towns of at least a population (the "Only towns above a population" lever). A clause that
  // also sets another lever limits that part only; a clause of its own (an applicability section) limits every part.
  // Only a floor reads ("of 10,000 or more", "over 10,000"); a ceiling ("under 10,000") has no lever and is not modelled.
  { id: "reach_population", base: REACH_BASE, lever: "reach_population", re: REACH_RE,
    read: (m) => { const v = num(m[1] ?? m[2]); return v === null ? null : choice("reach_population", String(v), `towns of ${m[1] ?? m[2]} people or more`); } },
];

// ---------------------------------------------------------------- read before the rules (upload lane follow-up)

const ADU_WORDS = /\baccessory dwelling units?\b|\bADUs?\b/i;
const HOUSING_WORDS = /\b(?:duplex|triplex|quadplex|fourplex|two-family|three-family|four-family|multifamily|multi-family|dwelling units?|homes?|housing)\b/i;
/** A ban or a limit on what is allowed: never read as a lever that widens what is allowed. "May not prohibit" is not one. */
export function isRestriction(c: string): boolean {
  return /\b(?:shall|may|must|will)\s+not\s+(?:be\s+)?(?:permit|allow|authoriz|approv)\w*/i.test(c)
    || /\b(?:is|are)\s+not\s+(?:a\s+)?(?:permitted|allowed|authorized)\b/i.test(c)
    || /\b(?:is|are|shall be|be|remain)\s+(?:hereby\s+)?(?:prohibited|banned|forbidden)\b/i.test(c)
    || /\b(?:shall|may|must)\s+(?:prohibit|ban|forbid)\b/i.test(c)
    || /\bno\s+(?:accessory dwelling units?|ADUs?)\s+(?:shall|may)\b/i.test(c);
}
/** A clause that requires parking (a minimum), as opposed to one that removes or caps minimums. */
export function requiresParking(c: string): boolean {
  if (!/\bparking\b/i.test(c)) return false;
  return /\b(?:shall|must|may)\s+(?:require|provide|mandate|impose)\b/i.test(c) && !/\b(?:shall|must|may)\s+not\b/i.test(c)
    || /\b(?:at least|no fewer than|not fewer than|not less than|no less than|a minimum of)\s+(?:[\d.]+|[a-z]+(?:-[a-z]+)?)\s+(?:\(\d+\)\s+)?(?:off-street\s+)?(?:parking\s+)?spaces?\b/i.test(c)
    || /\b(?:fewer|less)\s+than\s+(?:[\d.]+|[a-z]+(?:-[a-z]+)?)\s+(?:\(\d+\)\s+)?(?:off-street\s+)?(?:parking\s+)?spaces?\b/i.test(c)
    || /\bparking\b[^.;]*\b(?:is|are|shall be)\s+required\b/i.test(c) && !/\bno\b[^.;]*\bparking\b[^.;]*\brequired\b/i.test(c);
}
/** A parking clause limited to an area (near transit, within a distance): the parking levers are statewide. */
const AREA_LIMITED = /\bwithin\b[^.;]*\b(?:miles?|feet|blocks?)\b|\b(?:near|adjacent to|around)\b[^.;]*\b(?:transit|station|stop)\b|\b(?:transit|rail|station|bus)\b/i;
/** A transit clause the transit lever reads: higher density near stops, not parking alone. */
const DENSITY_WORDS = /\b(?:dwelling units?|density|homes|residential use|height|stories|multifamily|multi-family|units per acre|by right|zon\w*)\b/i;

/** An operative clause: one that commands, allows or forbids. */
const OPERATIVE = /\b(?:shall|may not|must|prohibit\w*|is permitted|are permitted|is allowed|are allowed|by right)\b/i;

export function mapBill(text: string): Mapping {
  const clauses = clausesOf(text);
  const proposals: Proposal[] = [];
  const notModelled: NotModelled[] = [];
  clauses.forEach((c, i) => {
    let hit = false;
    const nm = (why: string, conflicts?: string) => notModelled.push({ clause: i, quote: quoteAround(c, 0, 0), why, ...(conflicts ? { conflicts } : {}) });
    const adu = ADU_WORDS.test(c);
    // a waiver or a prohibition of fees is a fee change, never a ban on homes: for ADUs alone it is read but not counted
    // (the fee lever is for every new home); otherwise the fee rules below read it
    const feeChange = FEE_WAIVE.test(c);
    if (feeChange && adu) { nm(ADU_FEE_WHY); return; }
    // a ban or a limit on what is allowed never maps to a lever that widens it; it runs against any clause that allows
    if (!feeChange && isRestriction(c) && (adu || HOUSING_WORDS.test(c))) {
      nm(`a ban or a limit on ${adu ? "ADUs" : "the homes allowed"}: the model's levers only widen what is allowed, so this clause is not modelled`, adu ? "adu" : "middle");
      return;
    }
    if (/\bparking\b/i.test(c)) {
      if (requiresParking(c)) {
        nm(adu ? "a parking requirement for ADUs: every ADU run assumes no parking is required, so a clause that requires spaces is not modelled"
          : "a parking requirement: the parking levers only lower or remove minimums, so a clause that requires spaces is not modelled", adu ? "adu_parking" : "parking");
        return;
      }
      if (!adu && AREA_LIMITED.test(c)) {
        nm("parking rules for one area (near transit or within a distance): the parking levers apply statewide, and the transit lever is homes near stops, not parking alone");
        return;
      }
    }
    for (const r of MAP_RULES) {
      if (r.lever === "tod_radius" && (!DENSITY_WORDS.test(c) || /\bparking\b/i.test(c))) continue;
      // an ADU clause names house types only to say where ADUs go; it is never a homes-per-lot setting
      if (r.lever === "homes_per_lot" && /\baccessory dwelling/i.test(c)) continue;
      const m = r.re.exec(c);
      if (!m) continue;
      const v = r.read(m);
      const quote = quoteAround(c, m.index, m[0].length);
      if (r.lever === null) {
        // a clause naming ADUs with no lever counts as read only when the rule says why no setting is needed
        if (r.note) hit = true;
        if (!proposals.some((p) => p.rule === r.id)) proposals.push({ id: `${r.id}-${i}`, rule: r.id, base: r.base, lever: null, value: null, quote, clause: i, note: r.note ?? null });
        if (r.stop) break;
        continue;
      }
      if (v === null) continue;
      hit = true;
      if (typeof v === "object" && "nm" in v) { nm(v.nm); if (r.stop) break; continue; }
      // a value the lever does not hold is kept as read, flagged beside the lever (figureGate), never clamped
      const out = typeof v === "object" ? v as Out : null;
      const val = out ? out.out : v as string | number;
      if (!proposals.some((p) => p.lever === r.lever && p.value === val)) proposals.push({ id: `${r.id}-${i}`, rule: r.id, base: r.base, lever: r.lever, value: val, quote, clause: i, note: null, ...(out ? { said: out.said } : {}) });
      if (r.stop) break;
    }
    // a population floor inside a clause that sets another lever limits that part only
    const reach = proposals.find((p) => p.clause === i && p.lever === "reach_population");
    const other = proposals.find((p) => p.clause === i && p.lever && p.lever !== "reach_population");
    if (reach && other) reach.base = other.base;
    // a parking clause the rules could not classify is never guessed: not modelled
    if (!hit && /\bparking\b/i.test(c) && !OPERATIVE.test(c)) nm("a parking clause the written rules cannot classify as a requirement, a cap or a repeal");
    if (!hit && OPERATIVE.test(c)) notModelled.push({ clause: i, quote: quoteAround(c, 0, 0), why: "no written rule matches this clause; the model has no lever for it, or the rules do not read it" });
  });
  // the story lever is the height limit of the two to six home buildings a bill allows: without such a building, a story
  // limit (an elevator or code threshold, say) is not that lever
  if (!proposals.some((p) => p.lever === "homes_per_lot")) {
    for (const p of proposals.filter((x) => x.lever === "max_stories")) notModelled.push({ clause: p.clause, quote: p.quote, why: "a story limit counts here only as the height limit of two to six home buildings the bill allows, and this bill allows none under the written rules" });
    const keep = proposals.filter((x) => x.lever !== "max_stories");
    proposals.length = 0;
    proposals.push(...keep);
  }
  return { clauseCount: clauses.length, proposals, notModelled, notModelledTotal: notModelled.length };
}

/** The parts the proposals make: one per starting point, its settings as mapped or as the user changed them. */
export function partsOf(m: Pick<Mapping, "proposals">, edits: Record<string, string | number | false>): OwnState[] {
  const by = new Map<string, Settings>();
  let reach: string | number | null = null;
  for (const p of m.proposals) {
    if (p.base === TIMING_BASE) continue;
    if (p.base === REACH_BASE) {
      const v = edits[p.id] ?? p.value;
      if (v !== false && v !== null && leverHolds("reach_population", v) && reach === null) reach = v;
      continue;
    }
    const v = edits[p.id] ?? p.value;
    if (v === false) continue;
    // a value the lever does not hold is never clamped into a setting: figureGate flags it and no figure shows
    if (p.lever && v !== null && !leverHolds(p.lever, v)) continue;
    const s = by.get(p.base) ?? {};
    const cur = p.lever ? (s as Record<string, unknown>)[p.lever] : undefined;
    // one setting per lever: the first the text gives, except homes per lot, where the largest building type allowed counts
    if (p.lever && v !== null && (cur === undefined || (p.lever === "homes_per_lot" && Number(v) > Number(cur)))) (s as Record<string, unknown>)[p.lever] = v;
    by.set(p.base, s);
  }
  // HB 2185-style parking inside a missing-middle bill: the parking clause goes with the homes it applies to
  const mid = by.get("middle"), park = by.get("parking");
  // (only a full repeal: the missing-middle levers have no cap setting, so a cap stays its own parking part)
  if (mid && park && park.parking_per_home === "0") {
    mid.mm_parking = "none";
    by.delete("parking");
  }
  // a "where it applies" clause of its own limits every part whose starting point has the lever (a part's own floor stays)
  if (reach !== null) for (const [base, s] of by) if (s.reach_population === undefined && POLICY_LEVERS[baseOf(base).policy]?.levers.includes("reach_population")) s.reach_population = reach as Settings["reach_population"];
  return [...by.entries()].map(([base, user]) => ({ base, user }));
}

// ---------------------------------------------------------------- upload lane: when a figure may show

export type Edits = Record<string, string | number | false>;
/** The setting in use for a proposal: the user's edit, or as mapped; false when the user dropped it. */
export const valueOf = (p: Proposal, edits: Edits): string | number | false | null => (edits[p.id] === undefined ? p.value : edits[p.id]!);

/** The lowest and highest setting the lever accepts: its control's bounds, narrowed to the stored grid's for a slider. */
export function supportedRange(lever: LeverId, f?: Pick<LeversFile, "runs"> | null): { lo: number; hi: number } | null {
  const c = LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control;
  if (!c || c.kind !== "slider") return null;
  const g = f ? gridRange(f, lever) : null;
  return { lo: g ? Math.max(c.min, g[0]) : c.min, hi: g ? Math.min(c.max, g[1]) : c.max };
}
/** The supported range in words, for the flag beside a lever. */
export function rangeText(lever: LeverId, f?: Pick<LeversFile, "runs"> | null): string {
  const c = LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control;
  if (!c) return "no setting";
  if (c.kind === "choice") { const o = c.options.filter((x) => !x.only).map((x) => x.label); return `one of: ${o.slice(0, -1).join(", ")} or ${o[o.length - 1]}`; }
  const r = supportedRange(lever, f)!;
  return `${c.format(r.lo)} to ${c.format(r.hi)}`;
}
/** Whether the lever holds this setting: one of a choice's options, or a number inside the slider's (and stored grid's) range. */
export function leverHolds(lever: LeverId, v: string | number, f?: Pick<LeversFile, "runs"> | null): boolean {
  const c = LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control;
  if (!c) return false;
  if (c.kind === "choice") return c.options.some((o) => o.value === v && !o.only);
  const n = typeof v === "number" ? v : Number.NaN;
  const r = supportedRange(lever, f)!;
  return Number.isFinite(n) && n >= r.lo - 1e-9 && n <= r.hi + 1e-9;
}

export interface RangeFlag { id: string; lever: LeverId; label: string; quote: string; said: string; range: string; byYou: boolean }
export interface Contradiction {
  lever: LeverId | string; label: string; sides: { id: string; quote: string; setting: string }[];
  /** false for a ban or a requirement against what other clauses allow: picking cannot lift it (the ban is not modelled) */
  pickable: boolean;
}
export interface FigureGate {
  show: boolean; notModelled: number; outOfRange: RangeFlag[]; contradictions: Contradiction[]; noLever: boolean;
  /** Lead's design (judging panel, round 2): the figure shows for the clauses read, labelled PARTIAL_LABEL, with every clause not counted listed under it. */
  partial: boolean;
  /** Parts whose settings, read from this text, equal a stored bill's or benchmark's, by name: said beside the figure, which is still computed from this text's own settings. */
  sameAs: string[];
}
/** Lead's design (judging panel, round 2): the label of a figure that leaves clauses out, word for word. */
export const PARTIAL_LABEL = "Covers only the parts listed below";
export const NOT_COUNTED_HEAD = "Not counted in this figure";
export const OUT_OF_RANGE_LINE = "No figure is shown while a setting lies outside what the model holds. Change it to a supported setting, or drop it.";
export const CONTRADICTION_LINE = "No figure is shown until you pick one: two clauses set the same lever differently.";

/**
 * When a figure may show. Out of range (upload lane, Paul's ruling): no figure while any setting in use lies outside what
 * the lever and the stored grid hold. Contradiction: no figure while two clauses in use set one lever differently (homes
 * per lot excepted: a bill allowing duplexes and fourplexes allows four homes, the largest building type), or a ban or a
 * requirement runs against what another clause allows. Clauses not modelled (lead's design, judging panel round 2,
 * replacing the strict rule): the figure shows for the clauses read, partial, labelled PARTIAL_LABEL, with each clause
 * not counted and why listed under it. A text whose settings equal a stored bill's computes its own figure from its own
 * settings (Paul's ruling: a stored bill's figure never stands in for pasted text; this is the text's own reading).
 */
export function figureGate(m: Mapping, edits: Edits, f?: Pick<LeversFile, "runs"> | null): FigureGate {
  const label = (k: LeverId) => LEVER_GROUPS.find((d) => d.control?.lever === k)?.label ?? k;
  const live = m.proposals.filter((p) => p.lever && valueOf(p, edits) !== false && valueOf(p, edits) !== null);
  const outOfRange: RangeFlag[] = [];
  for (const p of live) {
    const v = valueOf(p, edits) as string | number;
    if (leverHolds(p.lever!, v, f)) continue;
    const byYou = edits[p.id] !== undefined;
    outOfRange.push({ id: p.id, lever: p.lever!, label: label(p.lever!), quote: p.quote, byYou,
      said: !byYou && p.said ? p.said : settingText(p.lever!, v), range: rangeText(p.lever!, f) });
  }
  const contradictions: Contradiction[] = [];
  const by = new Map<string, Proposal[]>();
  for (const p of live) if (p.lever !== "homes_per_lot") by.set(`${p.base}|${p.lever}`, [...(by.get(`${p.base}|${p.lever}`) ?? []), p]);
  for (const ps of by.values()) {
    const vals = new Set(ps.map((p) => String(valueOf(p, edits))));
    if (vals.size < 2) continue;
    const k = ps[0]!.lever!;
    contradictions.push({ lever: k, label: label(k), sides: ps.map((p) => {
      const v = valueOf(p, edits) as string | number;
      return { id: p.id, quote: p.quote, setting: edits[p.id] === undefined && p.said ? p.said : settingText(k, v) };
    }), pickable: true });
  }
  // a ban or a requirement (not modelled) against clauses that allow: both sides shown, and no figure either way
  for (const n of m.notModelled.filter((x) => x.conflicts)) {
    const base = n.conflicts === "adu" || n.conflicts === "middle";
    // a ban runs against the levers that allow (not against a "no change needed" note); a requirement against the clause that removes or caps parking
    const against = m.proposals.filter((p) => (base ? p.base === n.conflicts && p.lever !== null : p.rule === n.conflicts || (n.conflicts === "parking" && p.lever === "parking_per_home"))
      && valueOf(p, edits) !== false);
    if (!against.length) continue;
    contradictions.push({ lever: n.conflicts!, label: n.conflicts === "adu" ? "ADUs" : n.conflicts === "middle" ? "more homes" : "parking", pickable: false, sides: [
      ...against.map((p) => ({ id: p.id, quote: p.quote, setting: p.lever ? settingText(p.lever, valueOf(p, edits)) : `No change needed: ${p.note}` })),
      { id: `nm-${n.clause}`, quote: n.quote, setting: n.conflicts === "adu" || n.conflicts === "middle" ? "A ban or a limit (not modelled)" : "Requires parking spaces (not modelled)" },
    ] });
  }
  const parts = partsOf(m, edits);
  // a "where it applies" clause alone changes nothing: some lever of a part must be in use
  const noLever = !live.some((p) => p.base !== REACH_BASE);
  const sameAs = [...new Set(parts.map(sameStored).filter((x): x is string => !!x))];
  return { show: !noLever && parts.length > 0 && outOfRange.length === 0 && contradictions.length === 0,
    partial: m.notModelledTotal > 0, notModelled: m.notModelledTotal, outOfRange, contradictions, noLever, sameAs };
}
/** Whether the mapped bill's view renders any figure: only with Pennsylvania's lever file, an open gate, and never in a clause-only reading (other states). */
export const figureAllowed = (f: unknown, g: FigureGate, clausesOnly: boolean): boolean => !!f && g.show && !clausesOnly;

// ---------------------------------------------------------------- same settings as a stored bill (upload lane follow-up)

const STORED_BILLS: [PolicyId, string][] = [["hb2186", "HB 2186"], ["sb1346", "SB 1346"], ["hb2185", "HB 2185"], ["hb2155", "HB 2155"]];
const BASE_NAMES: Record<string, string> = { adu: "HB 2186", parking: "HB 2155", middle: "the contest's missing-middle benchmark", fees: "the contest's fee benchmark", tod: "the contest's transit benchmark" };
/**
 * The stored bill or benchmark whose settings a mapped part matches exactly, or null: the result then says "same
 * settings as HB 2186" rather than showing that stored run as if it were the pasted bill's own.
 */
export function sameStored(part: OwnState): string | null {
  const b = baseOf(part.base);
  const p = POLICY_LEVERS[b.policy];
  if (!p?.family) return null;
  if (ledger(b.policy, part.user).length === 0) return BASE_NAMES[b.id] ?? null;
  const eff = effectiveSettings(b.policy, part.user) as Record<string, unknown>;
  for (const [pol, name] of STORED_BILLS) {
    const q = POLICY_LEVERS[pol];
    if (!q || q.family !== p.family || pol === b.policy) continue;
    const o = effectiveSettings(pol, {}) as Record<string, unknown>;
    const keys = new Set([...Object.keys(eff), ...Object.keys(o)]);
    if ([...keys].every((k) => eff[k] === o[k])) return name;
  }
  return null;
}
export const sameLabel = (name: string): string => `same settings as ${name}`;
/** Said beside a figure whose settings, read from the pasted text, equal a stored bill's: the figure is this text's own. */
export const sameNote = (name: string): string => /^(?:HB|SB) \d+$/.test(name)
  ? `The settings read from this text are the same as ${name}'s as encoded, so this figure, computed from this text's own settings, equals that bill's.`
  : `The settings read from this text are the same as ${name}'s, so this figure, computed from this text's own settings, equals that benchmark's.`;
