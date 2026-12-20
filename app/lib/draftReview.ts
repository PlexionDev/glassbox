/**
 * Additional checks on the full text of a user-supplied draft. The historic mapper
 * still reads settings, contradictions and reviewed sources. A stored watch record
 * only contains selected quotations and cannot establish whether an exception was
 * present in a sentence. Never reconstruct a draft from those fragments.
 *
 * A future refresh with the complete recorded texts can opt in by calling
 * reviewDraft(text) in map-watched-bills.ts in place of mapBill(text). Record and
 * verify this module's fingerprint as well as the mapper's in the refreshed release.
 * Keep the reachQuestion field on not_modelled entries and use draftFigureGate
 * wherever a mapped figure is offered. Existing releases are never rewritten here.
 */
import { clausesOf, figureGate, isHeading, mapBill, NON_OPERATIVE, quoteAround,
  type Edits, type FigureGate, type Mapping, type NotModelled } from "./billMapper.ts";
import type { LeversFile } from "./levers.ts";

type Exclusion = NotModelled & { reachQuestion?: "local-option" | "exception" };
export interface DraftReading extends Mapping {
  notModelled: Exclusion[];
  /** Absent on historical readings, whose underlying full text is unavailable. */
  fullDraft?: true;
}

const LOCAL_BODY = /\b(?:municipalit(?:y|ies)|cit(?:y|ies)|towns?|townships?|boroughs?|count(?:y|ies)|local governments?|political subdivisions?|governing bod(?:y|ies)|legislative bod(?:y|ies))\b/i;
/** A grant to a local government is different from an obligation upon it. Preserve the wording and
 * abstain when local discretion or a carve-out makes the population for the estimate uncertain.
 * Deliberately distinct from "may not prohibit", a duty to allow, and "may require design review". */
const OPTIONAL_ADOPTION = /\b(?:may\s+(?:by ordinance[, ]*\s*)?(?:permit|allow|authorize|approve|adopt|choose to (?:permit|allow)|elect to (?:permit|allow))|(?:may|can)\s+decide\s+whether|at (?:its|their) discretion|is authorized to (?:permit|allow|adopt)|adoption (?:is|shall be) optional)\b/i;
const EXCEPTION = /\b(?:except(?:ing)?(?: in| for)?|exclud(?:ing|es|ed)|exempt(?:s|ed)?|(?:shall|does|do|will) not apply|(?:shall )?appl(?:y|ies) only|limited to)\b/i;
const PLACE = /\b(?:Philadelphia|Pittsburgh|counties|cities|municipalities|jurisdictions?|home rule|first[- ]class|second[- ]class|class (?:one|two)|subdivisions?|regions?)\b/i;
function localReach(c: string): Exclusion["reachQuestion"] {
  if (LOCAL_BODY.test(c) && OPTIONAL_ADOPTION.test(c)) return "local-option";
  if (!EXCEPTION.test(c)) return undefined;
  const after = c.slice(c.search(EXCEPTION));
  if (LOCAL_BODY.test(after) || PLACE.test(after) || /\bexcept (?:in|within) [A-Z]/.test(after)
      || ((LOCAL_BODY.test(c) || PLACE.test(c)) && /\b(?:are|is|shall be) (?:exempt|excluded)\b/i.test(c))) return "exception";
  return undefined;
}

/** Preserve every setting read by the mapper. Count genuinely unread sentences once,
 * including clauses that have a generic unread message, and show local scope first. */
export function reviewDraft(text: string): DraftReading {
  const m = mapBill(text);
  const clauses = clausesOf(text);
  const questions: Exclusion[] = [];
  clauses.forEach((c, clause) => {
    if (NON_OPERATIVE.test(c) || isHeading(c)) return;
    // A permission and a parking condition can share one sentence. Reading the
    // permission does not establish what the parking condition requires.
    const parking = /\bparking\b/i.exec(c);
    if (parking && !m.notModelled.some(n => n.clause === clause)
        && !m.proposals.some(p => p.clause === clause &&
          (p.rule === "adu_parking" || p.rule === "adu_parking_replace" || p.lever === "parking_per_home"))) {
      questions.push({ clause, quote: quoteAround(c, parking.index, parking[0].length), group: "unread",
        why: "the parking condition could not be matched to a supported setting" });
    }
    const reachQuestion = localReach(c);
    if (!reachQuestion) return;
    const local = reachQuestion === "local-option";
    const at = (local ? OPTIONAL_ADOPTION : EXCEPTION).exec(c);
    questions.push({ clause, quote: quoteAround(c, at?.index ?? 0, at?.[0].length ?? 0), group: "no_setting", reachQuestion,
      why: local ? "local governments may choose whether to adopt the change. The text does not establish which places will participate"
        : "the wording limits where this applies. Confirm the covered places with legislative counsel before using a statewide result" });
  });
  const scope = new Set(questions.filter(q => q.reachQuestion).map(q => q.clause));
  const notModelled = [...questions, ...m.notModelled.filter(n => n.group !== "unread" || !scope.has(n.clause))];
  const missed = new Set((m.unread ?? []).map(u => u.clause));
  for (const n of notModelled) if (n.group === "unread") missed.add(n.clause);
  for (const i of scope) missed.delete(i);
  const unread = [...missed].sort((a, b) => a - b).map(clause => ({ clause, text: clauses[clause]! }));
  return { ...m, fullDraft: true, notModelled, notModelledTotal: notModelled.length, unread, unreadTotal: unread.length };
}

/** Edits to settings cannot resolve an unsupported condition or unread wording.
 * This includes requirements that conflict with an implicit default, even when
 * there is no second, explicit clause for the historical mapper to pair with it. */
export function draftFigureGate(m: DraftReading, edits: Edits, f?: Pick<LeversFile, "runs"> | null): FigureGate {
  const gate = figureGate(m, edits, f);
  const unresolved = m.fullDraft && (m.notModelledTotal > 0 || (m.unreadTotal ?? 0) > 0);
  return unresolved || m.notModelled.some(n => n.reachQuestion) ? { ...gate, show: false, sameAs: [] } : gate;
}

/** A supported scenario can inherit every setting of a reviewed bill from defaults.
 * Only the separate full-text match in BillUpload may supply that bill's result.
 * Keep the same guard on the upload, its scenario link and combined results. */
export function uploadFigureGate(m: DraftReading, edits: Edits, f?: Pick<LeversFile, "runs"> | null):
    FigureGate & { needsPrinting?: boolean } {
  const gate = draftFigureGate(m, edits, f);
  if (m.fullDraft && gate.show && gate.sameAs.some(name => /^(?:HB|SB) \d+$/.test(name))) {
    return { ...gate, show: false, sameAs: [], needsPrinting: true };
  }
  return gate;
}
