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
 *       control offers; a value no control offers is not proposed, and the clause is listed as not modelled with why).
 *       mapBill returns the proposals, the clauses not modelled, and the parts: one per starting point the
 *       proposals touch (as mapped, or as the user changed them), each with its settings, ready for ownResult.
 * Inputs/outputs: strings in, plain values out; no I/O, nothing is sent anywhere.
 */
import { LEVER_GROUPS, type LeverId, type Settings } from "./levers.ts";
import type { OwnState } from "./ownScenario.ts";

/** Paul's ruling (D-442): one path and one label for every bill not reviewed by us, uploaded or found by the watch. */
export const AUTO_LABEL = "Mapped automatically from the bill text";
export const AUTO_NOTE = "Glassbox has not reviewed this bill's reach and clauses.";
export const ADJUSTED_LABEL = "Mapped automatically, then adjusted by you";
export const REVIEWED_LABEL = "Reviewed by Glassbox";
export const mappedLabel = (edits: Record<string, unknown>): string => (Object.keys(edits).length ? ADJUSTED_LABEL : AUTO_LABEL);
export const MAX_QUOTE_WORDS = 14;

export interface Proposal { id: string; rule: string; base: string; lever: LeverId | null; value: string | number | null; quote: string; clause: number; note: string | null }
export interface NotModelled { clause: number; quote: string; why: string }
export interface Mapping { clauseCount: number; proposals: Proposal[]; notModelled: NotModelled[]; /** all unmatched operative clauses (a stored mapping keeps the first ones only) */ notModelledTotal: number }

const WORDS: Record<string, number> = { zero: 0, no: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, fourteen: 14, "one-half": 0.5, "one half": 0.5, half: 0.5, "one-quarter": 0.25, quarter: 0.25, "three-quarters": 0.75, "three-quarter": 0.75 };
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
  /** The setting read from the match; a string starting "not:" means the clause is about this lever but no setting fits. */
  read: (m: RegExpExecArray) => string | number | null;
}
const choice = (lever: LeverId, v: string) => (LEVER_GROUPS.find((d) => d.control?.lever === lever)?.control as { options?: { value: string }[] } | undefined)?.options?.some((o) => o.value === v) ? v : `not:${v}`;

/** The written rules, applied to every clause in order. */
export const MAP_RULES: Rule[] = [
  { id: "adu_parking", base: "adu", lever: null, stop: true, re: /\bparking\b[^.;]*\baccessory dwelling units?\b|\baccessory dwelling units?\b[^.;]*\bparking\b/i,
    note: "already the model's setting: every ADU run requires no parking for an ADU", read: () => null },
  { id: "adu_per_lot", base: "adu", lever: "adu_per_lot", re: /\b(one|two|1|2)\s+accessory dwelling units?\s+(?:per|on (?:each|a|any|every))\s+(?:residential\s+)?lot\b/i,
    read: (m) => String(num(m[1])) },
  { id: "adu_min_size", base: "adu", lever: "adu_min_size", re: /accessory dwelling units?\b[^.;]*?\b(?:at least|a minimum of|no less than|not less than)\s+([\d,]+)\s+square feet/i,
    read: (m) => { const v = num(m[1]); return v !== null && v >= 400 && v <= 1000 ? Math.round(v / 50) * 50 : `not:${m[1]} square feet is outside the lever's 400 to 1,000 square feet`; } },
  { id: "adu_owner", base: "adu", lever: "owner_occupancy", re: /\b(may not|shall not|cannot|prohibit\w*)\b[^.;]*\bowner[- ]occupan\w*|\bowner[- ]occupan\w*[^.;]*\b(may not|shall not|is prohibited|are prohibited)\b/i,
    read: () => "barred" },
  { id: "adu_owner_may", base: "adu", lever: "owner_occupancy", re: /\bmay require\b[^.;]*\bowner[- ]occupan\w*/i, read: () => "may_require" },
  { id: "adu_setback", base: "adu", lever: "setbacks", re: /\bsetbacks?\b[^.;]*?\b(?:greater than|more than|exceed\w*|in excess of)\s+(\w+)\s+(?:\(\d+\)\s+)?feet/i,
    read: (m) => { const v = num(m[1]); return v === 0 ? "none" : v !== null && v <= 4 ? "bill_4ft" : `not:a ${m[1]} foot limit is not a setting the lever offers (local rules, 4 feet, none)`; } },
  { id: "adu_clock", base: "adu", lever: "adu_clock", re: /\b(?:within|after|not later than)\s+(\w+)\s+(?:\(\d+\)\s+)?(?:calendar\s+|business\s+)?days\b[^.;]*\bdeemed (?:approved|granted)|\bdeemed (?:approved|granted)\b[^.;]*?\b(\w+)\s+(?:\(\d+\)\s+)?(?:calendar\s+)?days/i,
    read: (m) => num(m[1] ?? m[2]) === 14 ? "on" : `not:the model's approval deadline lever is the 14-day deemed approval only` },
  { id: "adu_any", base: "adu", lever: null, re: /\baccessory dwelling units?\b/i, read: () => null },
  // a building type sets homes per lot only where the clause allows it (a definition or a code requirement does not)
  { id: "homes_per_lot", base: "middle", lever: "homes_per_lot", re: /\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)(?:es)?\b(?=[^.;]*\b(?:permitted use|shall (?:be )?(?:permit|allow)\w*|by right|may not (?:prohibit|exclude)))|\b(?:shall (?:be )?(?:permit|allow)\w*|by right|may not (?:prohibit|exclude))\b[^.;]*\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)/i,
    // the largest building type the clause names (a clause listing "duplex, triplex or quadplex" allows four homes)
    read: (m) => Math.max(...[...m.input.matchAll(/\b(duplex|triplex|quadplex|fourplex|two-family|three-family|four-family)/gi)]
      .map((x) => ({ duplex: 2, "two-family": 2, triplex: 3, "three-family": 3, quadplex: 4, fourplex: 4, "four-family": 4 } as Record<string, number>)[x[1]!.toLowerCase()] ?? 0)) || null },
  { id: "homes_units", base: "middle", lever: "homes_per_lot", re: /\b(?:up to|at least|no fewer than)\s+(two|three|four|five|six|2|3|4|5|6)\s+(?:dwelling\s+|housing\s+)?units\b[^.;]*\bsingle-family\b|\bsingle-family\b[^.;]*\b(?:up to|at least)\s+(two|three|four|five|six|2|3|4|5|6)\s+(?:dwelling\s+|housing\s+)?units\b/i,
    read: (m) => num(m[1] ?? m[2]) },
  // a height limit, not any mention of stories (a building type or a code threshold is not a height limit)
  { id: "max_stories", base: "middle", lever: "max_stories", re: /\b(?:up to|not (?:more|greater) than|no more than|a maximum of|at least)\s+(one|two|three|four|1|2|3|4)\s+(?:\(\d\)\s+)?stor(?:y|ies)\b(?![- ]?(?:building|structure|dwelling))/i, read: (m) => choice("max_stories", String(num(m[1]))) },
  { id: "parking_cap", base: "parking", lever: "parking_per_home", stop: true, re: /\b(?:more than|exceed\w*|in excess of)\s+(one-half|one half|0\.5|one|two|1|2)\s+(?:off-street\s+)?parking spaces?\s+(?:for each|per)\s+(?:dwelling\s+)?unit/i,
    read: (m) => choice("parking_per_home", String(num(m[1]))) },
  { id: "parking_none", base: "parking", lever: "parking_per_home", re: /\b(?:may not|shall not|cannot)\s+(?:require|impose|enforce|mandate)\b[^.;]*\b(?:minimum\s+)?(?:off-street\s+)?parking\b|\bminimum parking requirements?\b[^.;]*\b(?:prohibited|repealed|abolished|may not|shall not)\b/i,
    read: () => "0" },
  { id: "fee_cut", base: "fees", lever: "fee_cut", re: /\b(?:impact |development |permit )?fees?\b[^.;]*?\b(?:reduc\w*|cut|lower\w*)\b[^.;]*?\bby\s+(\d+)\s*(?:percent|%)/i,
    read: (m) => { const v = (num(m[1]) ?? 0) / 100; return v > 0 && v <= 1 ? Math.round(v * 20) / 20 : null; } },
  { id: "tod_radius", base: "tod", lever: "tod_radius", re: /\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b[^.;]*\b(?:transit|station|stop)\b|\b(?:transit|station|stop)\b[^.;]*\b(one-half|one half|half|one-quarter|quarter|three-quarters?|0\.\d+)\s+(?:of\s+a\s+)?miles?\b/i,
    read: (m) => { const v = num(m[1] ?? m[2]); return v !== null && v >= 0.25 && v <= 0.75 ? v : `not:a ${m[1] ?? m[2]} mile radius is outside the lever's quarter to three-quarter mile`; } },
  // a cap on minimum lot size: a clause that bars requiring more, or reduces the requirement, to a stated area (a clause
  // that only names a lot size as a condition, such as where ADUs go, is not a cap)
  { id: "min_lot_size", base: "lots", lever: "min_lot_size", re: /\b(?:may not|shall not|cannot)\s+(?:require|impose|establish|adopt|enforce)\b[^.;]*\bminimum lot (?:size|area)s?\b[^.;]*?\b([\d,]+)\s+square feet|\bminimum lot (?:size|area)s?\b[^.;]*\b(?:may not|shall not|cannot)\s+exceed\b[^.;]*?\b([\d,]+)\s+square feet|\breduc\w*\s+minimum lot (?:size|area)s?(?:\s+requirements?)?\s+to\s+([\d,]+)\s+square feet/i,
    read: (m) => choice("min_lot_size", String(num(m[1] ?? m[2] ?? m[3]))) },
  { id: "single_stair", base: "lots", lever: "single_stair", re: /\bsingle[- ](?:stair|exit)\w*\b[^.;]*?\b(four|five|six|4|5|6)\s+(?:\(\d\)\s+)?stor(?:y|ies)/i,
    read: (m) => choice("single_stair", String(num(m[1]))) },
];

/** An operative clause: one that commands, allows or forbids. */
const OPERATIVE = /\b(?:shall|may not|must|prohibit\w*|is permitted|are permitted|is allowed|are allowed|by right)\b/i;

export function mapBill(text: string): Mapping {
  const clauses = clausesOf(text);
  const proposals: Proposal[] = [];
  const notModelled: NotModelled[] = [];
  clauses.forEach((c, i) => {
    let hit = false;
    for (const r of MAP_RULES) {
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
      if (typeof v === "string" && v.startsWith("not:")) { notModelled.push({ clause: i, quote, why: v.slice(4) }); hit = true; continue; }
      if (v === null) continue;
      hit = true;
      if (!proposals.some((p) => p.lever === r.lever && p.value === v)) proposals.push({ id: `${r.id}-${i}`, rule: r.id, base: r.base, lever: r.lever, value: v, quote, clause: i, note: null });
      if (r.stop) break;
    }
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
  for (const p of m.proposals) {
    const v = edits[p.id] ?? p.value;
    if (v === false) continue;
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
  return [...by.entries()].map(([base, user]) => ({ base, user }));
}
