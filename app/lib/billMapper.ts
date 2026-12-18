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
import { PRINT_MARKUP, billNumbersIn, stripMarginNumbers } from "./billText.ts";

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
/**
 * Reader lane 2: which list a clause not counted goes under. no_setting: in the bill, but the model has no setting for it
 * (or reads it and, like the reviewed runs, leaves it out); unread: the written rules did not read it.
 */
export type NotCountedGroup = "no_setting" | "unread";
export const NO_SETTING_HEAD = "In the bill, but no setting in the model for it";
export const UNREAD_HEAD = "The reader's rules did not read it";
export const EVERY_RUN_HEAD = "Already in every run";
export const COUNTED_HEAD = "Counted in this figure";
export interface NotModelled {
  clause: number; quote: string; why: string;
  /** reader lane 2: the list it goes under (absent in stored mappings made before: read as unread) */
  group?: NotCountedGroup;
  /** Upload lane follow-up: a ban or a requirement that runs against what other clauses allow: the base ("adu", "middle")
   * or the rule ("adu_parking", "parking_cap", "parking_none") it contradicts; figureGate pairs it with those clauses. */
  conflicts?: string;
}
export interface Mapping { clauseCount: number; proposals: Proposal[]; notModelled: NotModelled[]; /** all unmatched operative clauses (a stored mapping keeps the first ones only) */ notModelledTotal: number;
  /** r6fix (D-557): the sentences of the text, section headings aside (absent in stored mappings made before) */
  sentenceCount?: number;
  /** r6fix (D-557): every sentence the written rules did not read, in full, in the bill's order: no setting, no note and
   * no "not counted" line quotes it (a stored mapping keeps the first ones only) */
  unread?: UnreadSentence[];
  /** all sentences not read (unread may hold fewer in a stored mapping) */
  unreadTotal?: number;
}
/** r6fix (D-557): a sentence the written rules did not read, quoted in full. */
export interface UnreadSentence { clause: number; text: string }
/** r6fix (D-557): the count line above the reading, "Read 35 of 44 sentences." */
export function readCountLine(m: Pick<Mapping, "sentenceCount" | "unreadTotal" | "unread" | "clauseCount">): string {
  const total = m.sentenceCount ?? m.clauseCount;
  const notRead = m.unreadTotal ?? m.unread?.length ?? 0;
  return `Read ${total - notRead} of ${total} ${total === 1 ? "sentence" : "sentences"}.`;
}
export const UNREAD_SENTENCES_HEAD = "Sentences the written rules did not read";
export const UNREAD_SENTENCES_NOTE = "Each is quoted in full. None of them is counted in any figure here, and none is flagged as a ban, a limit or a requirement: read them yourself, or with counsel.";

const WORDS: Record<string, number> = { zero: 0, no: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, ten: 10, fourteen: 14, fifteen: 15, twenty: 20, "twenty-five": 25, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, "seventy-five": 75, eighty: 80, ninety: 90, "one hundred": 100, hundred: 100, "one-half": 0.5, "one half": 0.5, half: 0.5, "one-quarter": 0.25, quarter: 0.25, "three-quarters": 0.75, "three-quarter": 0.75 };
const num = (s: string | undefined): number | null => {
  if (s === undefined) return null;
  const t = s.toLowerCase().replace(/,/g, "").trim();
  if (t in WORDS) return WORDS[t]!;
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
};

/**
 * Bill reader lane: formatting a pasted bill carries that is not wording: the source files' page and line tags ("p1 l7:"),
 * a PDF's margin line numbers (a line that is only a number, or a run of numbered lines), a page header ("Req. No. 10331
 * Page 2"), a printed page footer ("SENATE BILL No. 418", an em dash, then "page 8"; "20250HB2186PN3373 - 3 -"), and
 * (reader lane 2) the margin arrows beside an amended line ("<--") and empty brackets. Words are never changed.
 */
export function cleanPaste(text: string): string {
  const lines = text.replace(/\r/g, "").split("\n")
    .map((l) => l.replace(/^\s*p\d+\s+l\d+:\s?/, "").replace(/\b\d{5}[HS]B\d{1,5}PN\d{1,5}\s*-\s*\d+\s*-/g, " ").replace(PRINT_MARKUP, " "))
    .filter((l) => !/^\s*\d{1,3}\s*$/.test(l) && !/^\s*Req\.\s*No\.\s*\d+\s+Page\s+\d+\s*$/i.test(l) && !/^\s*(?:HOUSE|SENATE) BILL No\.\s*\d+\s*[\u2014-]+\s*page\s+\d+\s*$/i.test(l));
  return stripMarginNumbers(lines).join("\n");
}

/** Clauses: numbered paragraphs and sentences, whitespace collapsed; very short fragments dropped. */
export function clausesOf(text: string): string[] {
  return cleanPaste(text)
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
/** A clause the rule recognises but cannot set: listed as not counted with why (under "no setting" unless said). */
interface Nm { nm: string; group?: NotCountedGroup }
const choice = (lever: LeverId, v: string, said: string): string | Out => (LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control as { options?: { value: string }[] } | undefined)?.options?.some((o) => o.value === v) ? v : { out: v, said };

/** The base of a timing note: no starting point, never a part. */
export const TIMING_BASE = "timing";
export const EFFECTIVE_NOTE = "Set by the bill, not modelled: when the act takes effect. As for the bills Glassbox encoded, the stored runs start the change at once; a later start lowers the five-year figure somewhat.";

/** The base of a "where it applies" clause of its own: its setting goes to every part that has the lever (partsOf). */
export const REACH_BASE = "reach";
const REACH_RE = /\bpopulations?\s+(?:of\s+)?(?:at least|not less than|no less than|more than|over|greater than|exceeding|above|in excess of)\s+(?:[a-z][a-z -]*\s+\()?([\d,]{4,})\)?|\bpopulations?\s+(?:of\s+)?(?:[a-z][a-z -]*\s+\()?([\d,]{4,})\)?\s+(?:residents\s+|people\s+|persons\s+)?(?:or more|or greater|or above|and over|and above)\b/i;
/** A waiver or a prohibition of fees (a 100 percent cut). */
const FEE_WAIVE = /\bwaiv\w*\b[^.;]*\bfees?\b|\bfees?\b[^.;]*\b(?:shall be|are|is|be)\s+(?:hereby\s+)?(?:waived|prohibited|banned|eliminated|abolished|repealed)\b|\b(?:may|shall|must)\s+not\s+(?:charge|impose|assess|levy|collect)\b[^.;]*\bfees?\b/i;
/** The development fees the fee lever cuts, named in a waiver. */
const FEE_KIND = /\b(?:impact|development|connection|capacity|tap|system development|building permit|permit|utility|school|park|all)\s+(?:\w+\s+)?fees?\b|\bfees?\s+(?:on|for)\s+(?:new\s+)?(?:dwelling units?|homes?|housing|residential)/i;
/** Why an ADU fee waiver is read but not counted (the fee lever cuts fees on every new home). */
export const ADU_FEE_WHY = "a fee waiver for ADUs (a fee change that makes ADUs easier to build, not a ban on them): the fee lever cuts fees on every new home, not on ADUs alone, so this clause is not counted; leaving it out keeps the ADU figure on the low side on this point";

/** demofix: a town's power to bar an ADU's separate sale or conveyance, or its rental for short periods: a tenure rule, never a ban on ADUs. */
const TENURE = /\b(?:shall|may|must)\s+(?:prohibit|ban|forbid|bar)\s+(?:the\s+)?(?:separate\s+)?(?:sale|conveyance|transfer)\b(?:\s+or\s+(?:other\s+)?(?:sale|conveyance|transfer))?|\b(?:shall|may|must)\s+(?:prohibit|ban|forbid|bar)\s+(?:an?\s+|the\s+)?(?:accessory dwelling units?|ADUs?)\s+from\s+being\s+(?:sold|conveyed|transferred|rented\s+for\s+(?:a\s+period\s+of\s+)?(?:less|fewer)\s+than)\b/i;
export const ADU_TENURE_NOTE = "already the model's setting: every ADU run prices the ADU as a long-term rental, so a rule on renting it separately, selling it separately or short-term rentals changes nothing in the run";
/** demofix: a clause that bars requiring parking spaces a conversion or a demolition removes to be replaced. */
const PARKING_REPLACE = /\b(?:may not|shall not|cannot|must not)\s+(?:require|mandate|impose)\b[^.;]*\bparking\b[^.;]*\b(?:be\s+)?replaced\b|\b(?:may not|shall not|cannot|must not)\s+(?:require|mandate|impose)\b[^.;]*\breplacement\b[^.;]*\bparking\b|\bparking\b[^.;]*\b(?:need not|shall not|may not)\s+be\s+replaced\b/i;

/** Reader lane 2: why a setback limit is not counted, in one plain line (the reviewed encodings' own reading). */
export const SETBACK_WHY = "a limit on ADU setbacks: not counted, the same as Glassbox's reviewed runs of HB 2186 and SB 1346, which read this clause and keep local setback rules because setbacks were not an input when those bills were encoded. Counting it can only add homes; the Setbacks setting (4 ft side and rear) under Build your own scenario shows by how much";
const HEARING_WORDS = /\b(?:special exception|conditional use|special use permit|special permit|public hearing)\b/i;

/** The written rules, applied to every clause in order. */
export const MAP_RULES: Rule[] = [
  // a pure effective-date clause and nothing else: set by the bill, not modelled, shown as a note (as in the encoded bills'
  // tables); it does not block the figure. Any other content in the clause keeps it strict.
  { id: "effective_date", base: TIMING_BASE, lever: null, stop: true,
    re: /^(?:section\s+\d+\.\s*)?this act shall take effect\s+(?:immediately|in\s+[\w-]+(?:\s+\(\d+\))?\s+(?:days?|months?|years?)|[\w-]+(?:\s+\(\d+\))?\s+(?:days?|months?|years?)\s+after\s+(?:final\s+)?enactment|upon\s+(?:final\s+)?enactment|(?:on\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2},\s+\d{4}|[\w-]+(?:\s+\(\d+\))?\s+days?\s+after\s+its\s+passage|and be in force from and after its publication in the statute book)\.?$|^(?:section\s+\d+\.\s*)?this act shall become effective\s+(?:immediately|(?:on\s+)?(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{1,2},\s+\d{4})\.?$|^\d+\s+effective date\.\s*this act shall take effect\s+[\w-]+(?:\s+\(\d+\))?\s+days?\s+after\s+its\s+passage\.?$/i,
    note: EFFECTIVE_NOTE, read: () => null },
  // only a clause that bars requiring parking for an ADU (a clause that requires spaces is caught before the rules run)
  { id: "adu_parking", base: "adu", lever: null, stop: true, re: /\b(?:may not|shall not|cannot|must not)\s+(?:require|impose|mandate|enforce)\b[^.;]*\bparking\b[^.;]*\baccessory dwelling units?\b|\baccessory dwelling units?\b[^.;]*\b(?:no|without)\s+(?:off-street\s+)?parking\b[^.;]*\b(?:required|requirement)\b|\bparking\s+(?:shall|may|must)\s+not\s+be\s+required\b[^.;]*\baccessory dwelling units?\b|\bno\s+(?:additional\s+)?(?:off-street\s+)?parking\b[^.;]*\brequired\b[^.;]*\baccessory dwelling units?\b/i,
    note: "already the model's setting: every ADU run requires no parking for an ADU", read: () => null },
  // demofix: who may rent or buy an ADU (rented separately from the house; a town's power to bar its separate sale or
  // rentals under 30 days) is a rule on tenure, not on whether ADUs may be built. Every ADU run prices the unit as a
  // long-term rental and has no input for sale or short-term rental rules (bills/definitions/hb2186.json, rental,
  // separate_sale, short_term_rental), so such a clause needs no setting. Only for a clause naming ADUs.
  { id: "adu_tenure", base: "adu", lever: null, stop: true, re: new RegExp(`${TENURE.source}|\\b(?:may|shall|can)\\s+be\\s+rented\\s+separate\\w*|\\b(?:shall|must)\\s+(?:allow|permit)\\b[^.;]*\\bto\\s+be\\s+rented\\b|\\b(?:may|shall|must)\\s+not\\s+be\\s+(?:sold|conveyed)\\b`, "i"),
    note: ADU_TENURE_NOTE, read: () => null },
  // demofix: parking lost when a garage is converted to (or torn down for) an ADU need not be replaced: the same no-parking
  // ADU every ADU run prices, never a statewide repeal of parking minimums for new homes
  { id: "adu_parking_replace", base: "adu", lever: null, stop: true, re: PARKING_REPLACE,
    note: "already the model's setting: every ADU run requires no parking for an ADU, including spaces lost to a converted garage", read: () => null },
  // the same clause without ADUs (parking lost to a conversion or a demolition) is not a minimum for new homes either
  { id: "parking_replace", base: "parking", lever: "parking_per_home", stop: true, re: PARKING_REPLACE,
    read: () => ({ nm: "a rule on replacing parking spaces that a conversion or a demolition removes: not a parking minimum for new homes, which is what the parking lever sets" }) },
  { id: "adu_per_lot", base: "adu", lever: "adu_per_lot", re: /\b(one|two|1|2)\s+accessory dwelling units?\s+(?:per|on (?:each|a|any|every))\s+(?:residential\s+)?lot\b/i,
    read: (m) => String(num(m[1])) },
  // reader lane 2: the core grant. ADUs allowed by right are what every ADU run models (approval without a hearing), so
  // the grant is counted under the by-right setting; a clause that denies it, or names a hearing, is read elsewhere
  { id: "adu_by_right", base: "adu", lever: "by_right", re: /\b(?:permitted use|permitted|allowed|approved)\s+by right\b|\bby right\b/i,
    read: (m) => (ADU_WORDS.test(m.input) && !/\bnot\s+(?:be\s+)?(?:a\s+)?(?:permitted|allowed|approved)\b/i.test(m.input) && !HEARING_WORDS.test(m.input) ? "by_right" : null) },
  { id: "adu_min_size", base: "adu", lever: "adu_min_size", re: /accessory dwelling units?\b[^.;]*?\b(?:at least|a minimum of|no less than|not less than)\s+([\d,]+)\s+square feet/i,
    read: (m) => { const v = num(m[1]); return v !== null && v >= 400 && v <= 1000 ? Math.round(v / 50) * 50 : v === null ? null : { out: v, said: `${m[1]} square feet` }; } },
  { id: "adu_owner", base: "adu", lever: "owner_occupancy", re: /\b(?:may not|shall not|cannot)\s+require\s+(?:that\s+)?(?:the\s+)?owner\b[^.;]*\b(?:occupy|reside|live)\b|\b(may not|shall not|cannot|prohibit\w*)\b[^.;]*\bowner[- ]occupan\w*|\bowner[- ]occupan\w*[^.;]*\b(may not|shall not|is prohibited|are prohibited)\b/i,
    read: () => "barred" },
  { id: "adu_owner_may", base: "adu", lever: "owner_occupancy", re: /\bmay require\b[^.;]*\bowner[- ]occupan\w*/i, read: () => "may_require" },
  // reader lane 2: a limit on ADU setbacks is read the way the reviewed encodings read it (bills/definitions/hb2186.json and
  // sb1346.json, clause setbacks: read, not modelled, local setback rules kept), so the bill's own text gives the bill's own run
  { id: "adu_setback", base: "adu", lever: "setbacks", re: /\bsetbacks?\b[^.;]*?\b(?:greater than|more than|exceed\w*|in excess of)\s+(\w+)\s+(?:\(\d+\)\s+)?feet|\b(?:a|no)\s+setbacks?\s+(?:shall|may)\s+(?:not\s+)?be\s+required\b/i,
    read: (m) => (ADU_WORDS.test(m.input) ? { nm: SETBACK_WHY } : null) },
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
  { id: "parking_cap", base: "parking", lever: "parking_per_home", stop: true, re: /\b(?:more than|exceed\w*|in excess of)\s+(one-half|one half|[\d.]+|one|two|three)\s+(?:\(\d+\)\s+)?(?:off-street\s+|residential\s+)?parking spaces?\s+(?:for each|per)\s+(?:dwelling\s+|housing\s+)?unit/i,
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
  // bill reader lane: only the fees on building new homes (impact, development, connection, permit fees, or all fees);
  // a ban on one narrower charge (an extra fee for a third-party plan review, say) is read and not modelled
  { id: "fee_waive", base: "fees", lever: "fee_cut", stop: true, re: FEE_WAIVE,
    read: (m) => (FEE_KIND.test(m.input) ? 1 : { nm: "a ban on one narrower charge, not on the fees for building new homes that the fee lever cuts" }) },
  { id: "fee_cap", base: "fees", lever: "fee_cut", stop: true, re: /\bfees?\b[^.;]*\b(?:may not|shall not|must not|not to)\s+exceed\b[^.;]*\$\s?[\d,]+|\$\s?[\d,]+[^.;]*\bfees?\b[^.;]*\b(?:cap|maximum|limit)\b/i,
    read: () => ({ nm: "a dollar cap on fees: the fee lever is a percent cut of today's fees, and what a dollar cap cuts depends on each town's fees, which the written rules cannot read" }) },
  { id: "tod_radius", base: "tod", lever: "tod_radius", re: /\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b[^.;]*\b(?:transit|station|stop)\b|\b(?:transit|station|stop)\b[^.;]*\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b/i,
    read: (m) => { const v = num(m[1] ?? m[2]); return v !== null && v >= 0.25 && v <= 0.75 ? v : v === null ? null : { out: v, said: `a ${m[1] ?? m[2]} mile radius` }; } },
  // a cap on minimum lot size: a clause that bars requiring more, or reduces the requirement, to a stated area (a clause
  // that only names a lot size as a condition, such as where ADUs go, is not a cap)
  { id: "min_lot_size", base: "lots", lever: "min_lot_size", re: /\b(?:may not|shall not|cannot)\s+(?:require|impose|establish|adopt|enforce)\b[^.;]*\bminimum lot (?:size|area)s?\b[^.;]*?\b([\d,]+)\s+square feet|\bminimum lot (?:size|area)s?\b[^.;]*\b(?:may not|shall not|cannot)\s+exceed\b[^.;]*?\b([\d,]+)\s+square feet|\breduc\w*\s+minimum lot (?:size|area)s?(?:\s+requirements?)?\s+to\s+([\d,]+)\s+square feet|(?:^\(?\d{1,2}\)\s*|\b(?:shall|must)\s+(?:allow|permit)\b[^.;]*?)\ba minimum (?:residential\s+)?lot (?:size|area) of ([\d,]+)\s+square feet/i,
    read: (m) => { const t = m[1] ?? m[2] ?? m[3] ?? m[4]; return choice("min_lot_size", String(num(t)), `${t} square feet`); } },
  { id: "single_stair", base: "lots", lever: "single_stair", re: /\bsingle[- ](?:stair|exit)\w*\b[^.;]*?\b(four|five|six|4|5|6)\s+(?:\(\d\)\s+)?stor(?:y|ies)/i,
    read: (m) => choice("single_stair", String(num(m[1])), `${m[1]} stories`) },
  // bill reader lane: the levers no rule read before. Kinds of ADU: a clause allowing attached, interior or converted ADUs
  // counts every kind (the stored ADU bills' setting); a clause allowing detached ADUs only counts detached ones
  { id: "adu_types_all", base: "adu", lever: "adu_types", re: /\b(?:may be(?!\s+required)|shall (?:be )?(?:permit|allow)\w*|by right)\b[^.;]*\b(?:attached|interior|internal|within the (?:principal|primary)|convert\w*|garage)\b/i,
    read: (m) => (ADU_WORDS.test(m.input) ? "all" : null) },
  { id: "adu_types_detached", base: "adu", lever: "adu_types", re: /\b(?:shall (?:be )?(?:permit|allow)\w*|by right)\b[^.;]*\bdetached accessory dwelling units?\b[^.;]*\bonly\b|\bonly\s+(?:one\s+)?detached accessory dwelling units?\b/i, read: () => "detached" },
  // a hearing or a special permit in place of approval by right (its approval odds are a model assumption, not bill text)
  { id: "hearing", base: "adu", lever: "by_right", re: /\b(?:special exception|conditional use|special use permit|special permit)\b/i,
    read: (m) => ((ADU_WORDS.test(m.input) || MIDDLE_WORDS.test(m.input)) && !NEGATED.test(m.input) ? "hearing" : null) },
  // design review: objective standards only, or a town's own case-by-case review (its cost premium is a model assumption)
  { id: "design_objective", base: "adu", lever: "design_standards", re: /\b(?:clear and objective|objective)\s+(?:design\s+)?standards\b/i,
    read: (m) => (ADU_WORDS.test(m.input) || MIDDLE_WORDS.test(m.input) ? "objective" : null) },
  { id: "design_review", base: "adu", lever: "design_standards", re: /\b(?:may|shall)\s+(?:require|conduct|subject\b[^.;]*\bto)\b[^.;]*\b(?:design|architectural|aesthetic) review\b/i,
    read: (m) => ((ADU_WORDS.test(m.input) || MIDDLE_WORDS.test(m.input)) && !NEGATED.test(m.input) ? "local_review" : null) },
  // a local opt-out (the share of lots in towns that opt out is a model assumption, not bill text)
  { id: "opt_out", base: "adu", lever: "opt_out", re: /\bopt(?:s|ed)?\s+out\b|\b(?:may|shall)\s+(?:by\s+(?:ordinance|vote)\s+)?(?:elect|choose)\s+not\s+to\b|\bexempt\s+itself\b/i,
    read: (m) => (NEGATED.test(m.input) || !LOCAL_BODY.test(m.input) ? null : "no_floor") },
  // transit service that counts: rail only, or buses at least every N minutes
  { id: "tod_frequency", base: "tod", lever: "tod_frequency", re: /\b(?:bus|transit)\b[^.;]*\b(?:every|headways? of|frequency of|intervals? of)\s+(?:no more than\s+|not more than\s+|at most\s+)?(\w+)\s+(?:\(\d+\)\s+)?minutes\b/i,
    read: (m) => { const v = num(m[1]); return v === null ? null : choice("tod_frequency", String(v), `buses every ${m[1]} minutes`); } },
  // Pennsylvania: a clause leaving out cities of the first and second class (Philadelphia and Pittsburgh)
  { id: "adu_reach", base: "adu", lever: "adu_reach", re: /\bshall not apply\b[^.;]*\bcit(?:y|ies) of the first class\b|\bexcept\s+(?:in\s+)?(?:a\s+)?cit(?:y|ies) of the first class\b/i, read: () => "excluded" },
  // where the bill applies: towns of at least a population (the "Only towns above a population" lever). A clause that
  // also sets another lever limits that part only; a clause of its own (an applicability section) limits every part.
  // Only a floor reads ("of 10,000 or more", "over 10,000"); a ceiling ("under 10,000") has no lever and is not modelled.
  { id: "reach_population", base: REACH_BASE, lever: "reach_population", re: REACH_RE,
    read: (m) => { const v = num(m[1] ?? m[2]); return v === null ? null : choice("reach_population", String(v), `towns of ${m[1] ?? m[2]} people or more`); } },
];

// ---------------------------------------------------------------- read before the rules (upload lane follow-up)

const ADU_WORDS = /\baccessory dwelling units?\b|\bADUs?\b/i;
/** A clause that says what a town may not do or require: never read as the town's power to do it. */
const NEGATED = /\b(?:shall|may|must)\s+not\b|\bwithout\b|\bno\s+(?:special|conditional|design)\b/i;
/** A local government named in the clause: an opt-out is a town's, never a tenant's or a buyer's. */
const LOCAL_BODY = /\b(?:municipalit(?:y|ies)|cit(?:y|ies)|towns?|townships?|boroughs?|count(?:y|ies)|local governments?|political subdivisions?|governing bod(?:y|ies)|legislative bod(?:y|ies))\b/i;
/** Rules whose lever several starting points share: the part is the clause's own subject. */
const SHARED_RULES = new Set(["hearing", "design_objective", "design_review", "opt_out"]);
const sharedBase = (c: string): string => (ADU_WORDS.test(c) ? "adu" : MIDDLE_WORDS.test(c) ? "middle" : /\bparking\b/i.test(c) ? "parking" : /\bfees?\b/i.test(c) ? "fees" : "adu");
const MIDDLE_WORDS = /\b(?:duplex|triplex|quadplex|fourplex|two-family|three-family|four-family|middle housing|multifamily|multi-family)(?:es)?\b/i;
const HOUSING_WORDS = /\b(?:duplex(?:es)?|triplex(?:es)?|quadplex(?:es)?|fourplex(?:es)?|two-family|three-family|four-family|multifamily|multi-family|dwelling units?|homes?|housing)\b/i;
/** A ban or a limit on what is allowed: never read as a lever that widens what is allowed. "May not prohibit" is not one. */
export function isRestriction(c0: string): boolean {
  // demofix: a town's power to bar an ADU's separate sale or short rentals limits who may own or rent it, not whether it is built
  const c = c0.replace(new RegExp(TENURE.source, "gi"), " ");
  return /\b(?:shall|may|must|will)\s+not\s+(?:be\s+)?(?:permit|allow|authoriz|approv)\w*/i.test(c)
    || /\b(?:is|are)\s+not\s+(?:a\s+)?(?:permitted|allowed|authorized)\b/i.test(c)
    || /\b(?:is|are|shall be|be|remain)\s+(?:hereby\s+)?(?:prohibited|banned|forbidden)\b/i.test(c)
    || /\b(?:shall|may|must)\s+(?:prohibit|ban|forbid)\b/i.test(c)
    || /\bno\s+(?:accessory dwelling units?|ADUs?)\s+(?:shall|may)\b/i.test(c)
    // bill reader lane: "No municipality shall permit accessory dwelling units" is a ban, not an allowance
    || /\bno\s+(?:municipality|city|town|township|borough|county|political subdivision|local government|zoning ordinance)\s+(?:shall|may|must)\s+(?:permit|allow|approve|authoriz)\w*/i.test(c);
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

/** Bill reader lane: a title ("AN ACT relating to"), a short title ("shall be known and may be cited as"), a bill's own
 * summary ("This bill ..."), or a definition ("\"ADU\" means"): never operative, so never listed as not modelled. */
export const NON_OPERATIVE = /^(?:an act\b|(?:\(?\w{1,4}\)\s*)*(?:\(?\d+\)?\.?\s*)?(?:this (?:act|section|chapter) shall be known and may be cited as)|this bill\b|explanation:|analysis\b|the following words and phrases\b|(?:\(?\w{1,4}[).]\s*)*(?:\d+\.\s+)?["\u201c][^"\u201d]{1,80}["\u201d](?:\s+or\s+["\u201c][^"\u201d]{1,40}["\u201d])?\s+(?:means|refers to|is a|includes)\b|as used in this\b)/i;
/** A section heading ("1 On-site Parking Requirement for Accessory Dwelling Units."): short, title case, no command. */
export function isHeading(c: string): boolean {
  const w = c.replace(/^[\d.()\s]+/, "").replace(/[.;:]$/, "").split(/\s+/).filter(Boolean);
  // reader lane 2: a numbered section title ("§ 6302. Permitted use by right.", "6302. Permitted use by right.") with no
  // verb of command is a heading even when its words name a grant; the grant itself is in the section's body
  // and so is a short title standing alone once its number is split off ("Permitted use by right.")
  if (w.length <= (/^(?:§\s*)?\d{2,5}(?:\.\d+)?\s*\.\s+\S/.test(c) ? 8 : 5) && /^(?:§\s*)?[\d.\s]*[A-Z]/.test(c) && /\.$/.test(c) && !/\b(?:shall|may|must|will|is|are|be)\b/i.test(c)) return true;
  if (!w.length || w.length > 10 || OPERATIVE.test(c)) return false;
  const big = w.filter((x) => /^[A-Z]/.test(x)).length;
  return big / w.length >= 0.6;
}
/** An operative clause: one that commands, allows or forbids. */
const OPERATIVE = /\b(?:shall|may not|must|prohibit\w*|is permitted|are permitted|is allowed|are allowed|by right)\b/i;

/**
 * Reader lane 2: clauses no lever rule reads, sorted by what they are. "every_run": already how every run of that kind
 * works (shown under "Already in every run", like the other "no change needed" notes); "no_setting": in the bill, but the
 * model has no setting for it. The reasons follow the reviewed encodings' own (bills/rules/hb2186.yaml, sb1346.yaml).
 * Only for a clause about ADUs (its own words, or the lead-in it continues).
 */
interface Topic { id: string; re: RegExp; /** read in a clause that does not name ADUs too (its words are specific enough) */ any?: boolean; read: (m: RegExpExecArray) => { group: "every_run" | NotCountedGroup; why: string } }
export const ADU_TOPICS: Topic[] = [
  { id: "adu_min_area", re: /\bminimum\b[^.;]*\b(?:floor area|size)\b[^.;]*?\b(?:more than|greater than|exceed\w*|larger than)\s+([\d,]+)\s+square feet/i,
    read: (m) => (Number(m[1]!.replace(/,/g, "")) <= 200
      ? { group: "every_run", why: "already in every run: every ADU size the model prices, in every draw, is at least 200 square feet, so a town minimum no larger than this rules none out" }
      : { group: "no_setting", why: "a limit on towns' minimum ADU size: the model has no setting for towns' size rules" }) },
  { id: "adu_max_area", re: /\bmaximum\b[^.;]*\b(?:floor area|size)\b[^.;]*?\b(?:not less than|no less than|at least)\b[^.;]*?([\d,]+)\s+square feet/i,
    read: (m) => (Number(m[1]!.replace(/,/g, "")) >= 850
      ? { group: "every_run", why: "already in every run: every ADU size the model prices, in every draw, is at most 850 square feet, so a town cap no lower than this rules none out" }
      : { group: "no_setting", why: "a limit on towns' maximum ADU size: the model has no setting for towns' size rules" }) },
  { id: "adu_familial", re: /\bfamilial\b|\brelated\b[^.;]*\boccupant/i, read: () => ({ group: "every_run", why: "already in every run: the model prices the ADU as a rental open to anyone" }) },
  { id: "adu_density", re: /\ballowable density\b|\bexceed\b[^.;]*\bdensity\b|\baccessory use or an accessory building\b/i,
    read: () => ({ group: "every_run", why: "already in every run: every ADU run adds the ADU to each eligible lot whatever the town's density limits" }) },
  { id: "adu_height", re: /\bheight\b/i, read: () => ({ group: "no_setting", why: "a height limit: the ADU model has no height setting" }) },
  { id: "adu_cover", re: /\b(?:building|impervious|lot)\s+cover(?:age)?\b/i, read: () => ({ group: "no_setting", why: "lot coverage: not a setting in the model, which reads lot room from lot size only" }) },
  { id: "adu_storm", re: /\bstorm\s*water\b|\bwater quality\b/i, read: () => ({ group: "no_setting", why: "stormwater rules: the model has no stormwater cost setting for ADUs" }) },
  { id: "adu_design", re: /\b(?:building material|architectural|design|color)\b[^.;]*\bmore restrictive\b/i, read: () => ({ group: "no_setting", why: "design rules no stricter than the house's: the model has no cost setting for this rule" }) },
  { id: "adu_passage", re: /\bpassageway\b/i, read: () => ({ group: "no_setting", why: "a passageway rule: the model has no setting for this design requirement" }) },
  { id: "adu_nonconforming", re: /\bnonconforming\b|\bsprinklers?\b/i, read: () => ({ group: "no_setting", why: "nonconforming lots and sprinkler costs: not settings in the model" }) },
  { id: "adu_process", any: true, re: /\b(?:applications?|inspections?)\b[^.;]*\b(?:construction code|building code|as provided under)\b/i, read: () => ({ group: "no_setting", why: "how applications and inspections are handled: the model has no setting for this procedure" }) },
];
/** Reader lane 2: an exception for deed restrictions, covenants or a planned community's rules inside a grant. */
const COVENANT = /\b(?:deed restrictions?|covenants?|planned communit(?:y|ies)|homeowners'? associations?)\b/i;
export const COVENANT_WHY = "lots bound by deed restrictions, covenants or a planned community's rules: the model has no data on them and counts them as eligible, so the figure leans high on this point";
/** A lead-in that only introduces a list ("The following restrictions shall apply to an accessory dwelling unit:",
 * "Accessory dwelling units may be:", "... shall be deemed to be:"): it commands nothing until its items say what. */
const LEAD_IN = /^(?:\(?\w{1,4}\)\s*)?the following\b[^.;]*:$|\b(?:may|shall) be(?: deemed to be)?:$/i;
const words = (t: string): number => t.split(" ").length;
const LIST_ITEM = /^\(?[a-z0-9]{1,4}\)\s/i;

export function mapBill(text: string): Mapping {
  const clauses = clausesOf(text);
  const proposals: Proposal[] = [];
  const notModelled: NotModelled[] = [];
  let lead = "";
  let leadAt = -1;
  // r6fix (D-557): section headings are not sentences; a lead-in counts as read when an item read with it was
  const headings = new Set<number>();
  const leadsRead = new Set<number>();
  const readAt = new Set<number>();
  clauses.forEach((c, i) => {
    let hit = false;
    // a list item continues the lead-in above it ("Accessory dwelling units may be:" then "(1) attached to ..."); any other clause ends it
    const ctx = LIST_ITEM.test(c) && words(lead) <= 20 ? lead : "";
    const itemOf = LIST_ITEM.test(c) && lead ? leadAt : -1;
    if (!LIST_ITEM.test(c)) lead = "";
    if (isHeading(c) && !NON_OPERATIVE.test(c)) { headings.add(i); return; }
    // a title, a short title, a summary or a definition changes nothing on its own: not a clause to model or flag
    // (r6fix: it is listed with the sentences the rules did not read)
    if (NON_OPERATIVE.test(c)) return;
    const nm = (why: string, conflicts?: string, group: NotCountedGroup = "no_setting", at?: { index: number; length: number }) =>
      notModelled.push({ clause: i, quote: at ? quoteAround(c, at.index, at.length) : quoteAround(c, 0, 0), why, group, ...(conflicts ? { conflicts } : {}) });
    const adu = ADU_WORDS.test(c) || ADU_WORDS.test(ctx);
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
    /** The written rules on one text (the clause, or a list item with its lead-in): whether any read it. */
    const run = (t: string): boolean => {
      let read = false;
      for (const r of MAP_RULES) {
        if (r.lever === "tod_radius" && (!DENSITY_WORDS.test(t) || /\bparking\b/i.test(t))) continue;
        // an ADU clause names house types only to say where ADUs go; it is never a homes-per-lot setting
        if (r.lever === "homes_per_lot" && /\baccessory dwelling/i.test(t)) continue;
        if ((r.id === "adu_tenure" || r.id === "adu_parking_replace") && !ADU_WORDS.test(t)) continue;
        const m = r.re.exec(t);
        if (!m) continue;
        const v = r.read(m);
        const quote = quoteAround(t, m.index, m[0].length);
        if (r.lever === null) {
          // a clause naming ADUs with no lever counts as read only when the rule says why no setting is needed
          if (r.note) read = true;
          if (!proposals.some((p) => p.rule === r.id)) proposals.push({ id: `${r.id}-${i}`, rule: r.id, base: r.base, lever: null, value: null, quote, clause: i, note: r.note ?? null });
          if (r.stop) break;
          continue;
        }
        if (v === null) continue;
        read = true;
        if (typeof v === "object" && "nm" in v) {
          notModelled.push({ clause: i, quote, why: v.nm, group: v.group ?? "no_setting" });
          if (r.stop) break;
          continue;
        }
        // a value the lever does not hold is kept as read, flagged beside the lever (figureGate), never clamped
        const out = typeof v === "object" ? v as Out : null;
        const val = out ? out.out : v as string | number;
        if (!proposals.some((p) => p.lever === r.lever && p.value === val)) proposals.push({ id: `${r.id}-${i}`, rule: r.id, base: SHARED_RULES.has(r.id) ? sharedBase(t) : r.base, lever: r.lever, value: val, quote, clause: i, note: null, ...(out ? { said: out.said } : {}) });
        if (r.stop) break;
      }
      return read;
    };
    hit = run(c);
    // a list item no rule reads on its own is read again with its lead-in ("may be:" then "(1) attached to ...")
    // (only after a short lead-in, so a long clause ending in a colon never lends its words to the items under it)
    if (!hit && ctx && words(ctx) <= 8) hit = run(`${ctx} ${c}`);
    // a population floor inside a clause that sets another lever limits that part only
    const reach = proposals.find((p) => p.clause === i && p.lever === "reach_population");
    const other = proposals.find((p) => p.clause === i && p.lever && p.lever !== "reach_population");
    if (reach && other) reach.base = other.base;
    // a grant that keeps deed restrictions and covenants in force: the grant is counted, the exception is listed
    const cov = adu && hit ? COVENANT.exec(c) : null;
    if (cov) nm(COVENANT_WHY, undefined, "no_setting", { index: cov.index, length: cov[0].length });
    // a lead-in to a list commands nothing on its own: its items are read with it
    if (/:$/.test(c)) { lead = c; leadAt = i; }
    if (!hit && LEAD_IN.test(c)) return;
    // reader lane 2: an ADU clause no lever rule reads, sorted by what it is (already in every run, or no setting for it)
    if (!hit && OPERATIVE.test(`${ctx} ${c}`)) {
      for (const t of ADU_TOPICS) {
        if (!adu && !t.any) continue;
        const m = t.re.exec(c);
        if (!m) continue;
        const r = t.read(m);
        if (r.group === "every_run") { if (!proposals.some((p) => p.rule === t.id)) proposals.push({ id: `${t.id}-${i}`, rule: t.id, base: "adu", lever: null, value: null, quote: quoteAround(c, m.index, m[0].length), clause: i, note: r.why }); }
        else nm(r.why, undefined, r.group, { index: m.index, length: m[0].length });
        hit = true;
        break;
      }
    }
    if (hit) { readAt.add(i); if (itemOf >= 0) leadsRead.add(itemOf); }
    // a parking clause the rules could not classify is never guessed: not modelled
    if (!hit && /\bparking\b/i.test(c) && !OPERATIVE.test(c)) nm("a parking clause the written rules cannot classify as a requirement, a cap or a repeal", undefined, "unread");
    if (!hit && OPERATIVE.test(c)) nm("no written rule matches this clause; the model has no lever for it, or the rules do not read it", undefined, "unread");
  });
  // the story lever is the height limit of the two to six home buildings a bill allows: without such a building, a story
  // limit (an elevator or code threshold, say) is not that lever
  if (!proposals.some((p) => p.lever === "homes_per_lot")) {
    for (const p of proposals.filter((x) => x.lever === "max_stories")) notModelled.push({ clause: p.clause, quote: p.quote, why: "a story limit counts here only as the height limit of two to six home buildings the bill allows, and this bill allows none under the written rules", group: "no_setting" });
    const keep = proposals.filter((x) => x.lever !== "max_stories");
    proposals.length = 0;
    proposals.push(...keep);
  }
  // r6fix (D-557): a sentence is read when a setting, a note or a "not counted" line quotes it
  const read = new Set<number>([...readAt, ...proposals.filter((p) => p.lever || p.note).map((p) => p.clause), ...notModelled.map((n) => n.clause), ...leadsRead]);
  const unread = clauses.map((text, clause) => ({ clause, text })).filter((x) => !headings.has(x.clause) && !read.has(x.clause));
  return { clauseCount: clauses.length, proposals, notModelled, notModelledTotal: notModelled.length,
    sentenceCount: clauses.length - headings.size, unread, unreadTotal: unread.length };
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
  return sameStoredBill(part)?.name ?? null;
}
/** sameStored with the stored policy it names (D-550 follow-up): the reader then shows that policy's own published figure. */
export function sameStoredBill(part: OwnState): { policy: PolicyId; name: string } | null {
  const b = baseOf(part.base);
  const p = POLICY_LEVERS[b.policy];
  if (!p?.family) return null;
  if (ledger(b.policy, part.user).length === 0) return BASE_NAMES[b.id] ? { policy: b.policy, name: BASE_NAMES[b.id]! } : null;
  const eff = effectiveSettings(b.policy, part.user) as Record<string, unknown>;
  for (const [pol, name] of STORED_BILLS) {
    const q = POLICY_LEVERS[pol];
    if (!q || q.family !== p.family || pol === b.policy) continue;
    const o = effectiveSettings(pol, {}) as Record<string, unknown>;
    const keys = new Set([...Object.keys(eff), ...Object.keys(o)]);
    if ([...keys].every((k) => eff[k] === o[k])) return { policy: pol, name };
  }
  return null;
}
/**
 * D-550 follow-up (coordinator): a pasted text that names a reviewed bill's number but is not its stored text (the hash
 * check failed) and whose settings differ from that bill as reviewed: each lever that differs, by its label and setting
 * text, for a plain line above the text's own figure. Null when the text names no reviewed bill of this part's kind, or
 * its settings equal that bill's (then sameStored says so). The reviewed bill's figure is never shown for such a text.
 */
export function namedBillDiff(text: string, part: OwnState): { name: string; rows: { label: string; text: string; reviewed: string }[] } | null {
  const b = baseOf(part.base);
  const p = POLICY_LEVERS[b.policy];
  if (!p?.family) return null;
  const named = billNumbersIn(text);
  const hit = STORED_BILLS.find(([pol, name]) => named.includes(name) && POLICY_LEVERS[pol]?.family === p.family);
  if (!hit) return null;
  const [pol, name] = hit;
  const eff = effectiveSettings(b.policy, part.user) as Record<string, unknown>;
  const rev = effectiveSettings(pol, {}) as Record<string, unknown>;
  const rows = [...new Set([...p.levers, ...POLICY_LEVERS[pol]!.levers])].filter((k) => eff[k] !== rev[k]).map((k) => ({
    label: LEVER_GROUPS.find((d) => d.control?.lever === k)?.label ?? k, text: lowerFirst(settingText(k, eff[k])), reviewed: lowerFirst(settingText(k, rev[k])),
  }));
  return rows.length ? { name, rows } : null;
}
/**
 * r6fix (D-557; senator and house member, round 6): the reviewed bill a pasted text is weighed against, and each lever
 * whose setting differs: the bill the text names, or else the reviewed bill chosen on the page (the one the card and
 * the budget panel below describe), when it is of the same kind. Null when there is none, or no setting differs.
 */
export function reviewedDiff(text: string | null, part: OwnState, chosen: string | null): { policy: PolicyId; name: string; rows: { label: string; text: string; reviewed: string }[] } | null {
  const b = baseOf(part.base);
  const p = POLICY_LEVERS[b.policy];
  if (!p?.family) return null;
  const named = text ? billNumbersIn(text) : [];
  const hit = STORED_BILLS.find(([pol, name]) => named.includes(name) && POLICY_LEVERS[pol]?.family === p.family)
    ?? STORED_BILLS.find(([pol]) => pol === chosen && POLICY_LEVERS[pol]?.family === p.family);
  if (!hit) return null;
  const [pol, name] = hit;
  const eff = effectiveSettings(b.policy, part.user) as Record<string, unknown>;
  const rev = effectiveSettings(pol, {}) as Record<string, unknown>;
  const rows = [...new Set([...p.levers, ...POLICY_LEVERS[pol]!.levers])].filter((k) => eff[k] !== rev[k]).map((k) => ({
    label: LEVER_GROUPS.find((d) => d.control?.lever === k)?.label ?? k, text: lowerFirst(settingText(k, eff[k])), reviewed: lowerFirst(settingText(k, rev[k])),
  }));
  return rows.length ? { policy: pol, name, rows } : null;
}
/** r6fix (D-557): the one line above both figures, "Differs from HB 2186 as reviewed on: ... This text: 7,100; the bill as reviewed: 7,500." */
export const differsLine = (d: { name: string; rows: { label: string; text: string; reviewed: string }[] }, mine: string | null, reviewed: string | null, cardBelow = true): string =>
  `Differs from ${d.name} as reviewed on: ${d.rows.map((r) => `${lowerFirst(r.label.replace(/\s*\([^)]*\)$/, ""))} (this text: ${r.text}; as reviewed: ${r.reviewed})`).join("; ")}.`
  + (mine && reviewed ? ` This text: ${mine}; the bill as reviewed: ${reviewed}.` : "")
  // r7fix: said only when that bill is the one chosen on the page (a near copy found with no bill chosen has no card below)
  + (cardBelow ? ` The card and the budget panel further down describe ${d.name} as reviewed, not this text.` : "");
/** "Local rules" reads "local rules" inside a sentence; "ADUs" or "HB 2186" keep their capitals. */
const lowerFirst = (t: string): string => (/^[A-Z][a-z]/.test(t) ? t[0]!.toLowerCase() + t.slice(1) : t);
const PLACES = ["", "one place", "two places", "three places", "four places", "five places"];
export const namedDiffLine = (d: { name: string; rows: { label: string; text: string; reviewed: string }[] }): string =>
  `This text names ${d.name}. Its settings differ from ${d.name} as reviewed by Glassbox in ${PLACES[d.rows.length] ?? `${d.rows.length} places`}: ${d.rows.map((r) => `${lowerFirst(r.label.replace(/\s*\([^)]*\)$/, ""))} (this text: ${r.text}; as reviewed: ${r.reviewed})`).join("; ")}. The figure below is this text's own.`;
export const sameLabel = (name: string): string => `same settings as ${name}`;
/** Said beside a figure whose settings, read from the pasted text, equal a stored bill's: the figure shown is that bill's
 *  own published figure (the same as its answer card, D-550 follow-up), never a separate run with the same settings. */
export const sameNote = (name: string): string => /^(?:HB|SB) \d+$/.test(name)
  ? `The settings read from this text are the same as ${name}'s as encoded, so the figure shown is ${name}'s own published figure, the same as its answer card.`
  : `The settings read from this text are the same as ${name}'s, so the figure shown is that benchmark's own published figure, the same as its answer card.`;
