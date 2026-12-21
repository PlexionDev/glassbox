/**
 * Bills not reviewed by Glassbox, one path (D-442; Paul's ruling): a bill a user pastes or loads, and a bill the watch
 * found, go through the same written rules (lib/billMapper.ts, no AI reading). The levers and settings they propose
 * apply at once, each with the quoted words behind it, and the result shows at once from the lever grid
 * (lib/ownScenario.ts), labelled "Mapped automatically from the bill text" with a line that Glassbox has not reviewed
 * the bill's reach and clauses. Every setting can be changed or dropped; after any change the label reads "Mapped
 * automatically, then adjusted by you". Clauses no rule matches are listed as not modelled. Uploaded text stays in
 * this browser (read with the File API, never sent anywhere).
 *
 * Upload lane (Paul's ruling): no figure shows while any setting in use lies outside what the lever or the stored grid
 * holds (flagged beside the lever with the quote and the supported range, never clamped), or while two clauses set one
 * lever differently (both quotes side by side until the user picks one, which turns the label to adjusted), or a ban or
 * a requirement runs against what another clause allows. Full uploads also withhold figures for unread and
 * unsupported wording. Only the separate reviewed printing check can supply a reviewed bill's figure from an upload.
 * Historical watch entries still show partial readings. Only an ADU part may lead. Missing middle, fees, parking
 * and transit keep their plain labels first and are shown as scenarios. Testing your own bill is for Pennsylvania: UploadAvailability says so in
 * other states, with a link to Pennsylvania's upload, and ClauseReading runs the same written rules there with no
 * figure. No benchmark figure ever stands in for an uploaded bill.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { LEVER_GROUPS, settingText, type LeversFile } from "../../lib/levers.ts";
import { AUTO_NOTE, CONTRADICTION_LINE, COUNTED_HEAD, EVERY_RUN_HEAD, NOT_COUNTED_HEAD, NO_SETTING_HEAD, OUT_OF_RANGE_LINE, PARTIAL_LABEL, TIMING_BASE, UNREAD_HEAD, UNREAD_SENTENCES_HEAD, UNREAD_SENTENCES_NOTE, clausesOf, figureAllowed, mappedLabel, partsOf, differsLine, readCountLine, reviewedDiff, sameNote, sameStored, sameStoredBill, valueOf, type Edits, type Mapping, type NotModelled } from "../../lib/billMapper.ts";
import { baseOf, ownResult, publishedResult, type OwnResult, type OwnState } from "../../lib/ownScenario.ts";
import { RESULT_LABELS, SCENARIO_NOTE, aduLikelyHigh, type Demoted } from "../../lib/resultLabels.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import type { Geo, WorkspaceFile } from "../../lib/workspace.ts";
import { ResultBox } from "./OwnScenario.tsx";
import { matchStoredBill, namedBillLine, namedStoredBill, nearBillLine, nearStoredBill, outcomeLine, sameBillLine, wordingDiffLine, type BillTextsFile, type NearBill, type StoredBillText } from "../../lib/billText.ts";
import { reviewDraft, draftFigureGate, uploadFigureGate, type DraftReading } from "../../lib/draftReview.ts";
import { fetchReader } from "../../lib/loader.ts";
import { formatCount } from "../../lib/stats.ts";
import { billExample, billReaderLabel } from "../../lib/billExample.ts";
import reviewedPrinting from "../../../bills/sources/HB2186_PN3373.txt?raw";
import exampleStyles from "../theme/bill-example.css?inline";

const example = billExample(reviewedPrinting);
export const readerTitle = (text?: string) => billReaderLabel(text, example);
const exampleDownload = "data:text/plain;charset=utf-8," + encodeURIComponent(example.text);

export type { Edits };
export interface MappedBill { name: string; mapping: Mapping; edits: Edits; parts: OwnState[]; /** the pasted text (stays in this browser) */ text?: string }

/** Paul's ruling (option C), word for word on screen. */
export const PA_ONLY_LINE = "Testing your own bill is available for Pennsylvania, our full-depth state.";
export const CLAUSES_ONLY_NOTE = "Results need Pennsylvania's full lever set, which this state does not have yet.";
/** Bill reader lane: levers whose stored runs exist for Pennsylvania only (the town population table, the lot-size and
 * single-stair what-if runs, the Philadelphia and Pittsburgh reach, the 14-day approval clock). */
export const PA_ONLY_LEVERS = new Set(["reach_population", "min_lot_size", "single_stair", "adu_reach", "adu_clock"]);
/** Lever labels that name a Pennsylvania bill read state-neutral in every other state. */
export const NEUTRAL_LABELS: Record<string, string> = { reach_population: "Only towns above a population" };
export const leverLabel = (lever: string, label: string, stateName: string | null): string =>
  stateName && stateName !== "Pennsylvania" ? NEUTRAL_LABELS[lever] ?? label : label;
export const paOnlyNote = (stateName: string): string => `The model runs this setting for Pennsylvania only; in ${stateName} it is read and listed, not run.`;
/** The clause-only reading's count line: what was read, and how much is flagged. */
export function readingSummary(m: Mapping): string {
  const g = draftFigureGate(m, {});
  const set = m.proposals.filter((p) => p.lever).length;
  const flagged = m.notModelledTotal + g.outOfRange.length + g.contradictions.length;
  const n = (k: number, one: string, many: string) => (k === 1 ? one : `${k} ${many}`);
  return `Read: ${n(set, "one setting", "settings")} for the model's levers; ${flagged === 0 ? "nothing flagged" : `${n(flagged, "one item flagged", "items flagged")} below (not modelled, outside what the model holds, or contradictory)`}.`;
}
/** The Pennsylvania upload: the workspace for Pennsylvania with "Map a bill's text" open at the top; a bill chosen on the
 * front page is carried along (it stays selected in the workspace's question bar). */
export const paUploadHref = (base: string = import.meta.env.BASE_URL, bill?: string | null): string => `${base}workspace/?state=PA${bill ? `&policy=${encodeURIComponent(bill)}` : ""}&upload=1`;

/** Which starting point's result may lead (Paul's ruling of 2026-12-10): ADUs only. The rest are scenarios with their labels first. */
const DEMOTED_BASE: Record<string, Demoted> = { middle: "missing_middle", fees: "fees", parking: "parking", tod: "tod" };
/** The parts in the order shown: an ADU part first (it may lead), then the scenarios, then lines of their own. */
export function partOrder(parts: OwnState[]): OwnState[] {
  const rank = (b: string) => (b === "adu" ? 0 : b === "lots" ? 2 : 1);
  return [...parts].sort((a, b) => rank(a.base) - rank(b.base));
}
/** The label a part's result carries before its number: ADU "likely high", a scenario's plain label, or none (lines of their own). */
export function partLabel(base: string, adu: Parameters<typeof aduLikelyHigh>[0]): string | null {
  if (base === "adu") return aduLikelyHigh(adu);
  const d = DEMOTED_BASE[base];
  return d ? RESULT_LABELS[d] : null;
}
/** The starting point of each reviewed bill, for its label when its own text is pasted. */
const REVIEWED_BASE: Record<string, string> = { hb2186: "adu", sb1346: "adu", hb2185: "middle", hb2155: "parking" };
/** Whether a part's result has a figure to show (a stored run, a straight line, or a line of its own). */
const hasFigure = (r: OwnResult): boolean => (r.kind === "lines" ? r.lines.some((l) => !!l.figure) : r.kind !== "none" && !r.reason && !!r.figure);

/** The mapped bill's parts only when a figure may show (Combine bills uses this, so a blocked bill adds no figure there). */
export function partsForFigure(m: MappedBill | null, f: LeversFile | null): OwnState[] {
  return m && uploadFigureGate(m.mapping, m.edits, f).show ? m.parts : [];
}

/**
 * The mapped levers (editable), the clauses not modelled, any out-of-range setting and contradiction, and the result of
 * each part when a figure may show. clausesOnly (states other than Pennsylvania): the clauses and levers found, never a figure.
 */
/** A figure and its range in short: "7,100 (3,700 to 12,900)". */
const qShort = (q: readonly number[]): string => `${formatCount(q[1]!)} (${formatCount(q[0]!)} to ${formatCount(q[2]!)})`;

/** Keep a local preview's exact source with its reading, separate from stored watch mappings. */
type Reading = DraftReading & { previewText?: string };

export function MappedBillView({ f, mapping, edits, onEdits, geo, areaName, onOpen, idPrefix, clausesOnly = false, sameBill = null, stateName = null, published = null, pastedText = mapping.previewText ?? null, reviewNote = null, chosen = null, near = null }: {
  f: LeversFile | null; mapping: Reading; edits: Edits; onEdits: (e: Edits) => void; geo: Geo; areaName: string; onOpen?: (s: OwnState) => void; idPrefix: string; clausesOnly?: boolean;
  /** the stored bill this text is (hash and number match): its reviewed answer shows above, so the "see that bill" note is not repeated */
  sameBill?: string | null;
  /** bill reader lane: the state of a clause-only reading, for the Pennsylvania-only lever notes */
  stateName?: string | null;
  /** D-550 follow-up: the published extract (workspace.json); a part whose settings equal a stored bill's shows that bill's own published figure from it */
  published?: WorkspaceFile | null;
  /** the pasted text: when it names a reviewed bill whose settings differ, a line names each lever that differs */
  pastedText?: string | null;
  /** reader lane 2: said in place of "Glassbox has not reviewed this bill" when the text is, or names, a bill Glassbox reviewed */
  reviewNote?: string | null;
  /** r6fix: the reviewed bill chosen on the page (its card and budget panel are below): a text that differs from it says where, with both figures */
  chosen?: string | null;
  /** r7fix: the reviewed printing the pasted text is a near copy of (most of its sentences word for word), with the text's sentences not in it */
  near?: { policy: string; name: string; differing: string[] } | null;
}) {
  const label = mappedLabel(edits);
  const gate = uploadFigureGate(mapping, edits, f);
  const parts = partsOf(mapping, edits);
  const reachQuestions = mapping.notModelled.filter((n) => n.reachQuestion);
  const parking = mapping.notModelled.find(n => n.conflicts === "adu_parking" || n.conflicts === "parking");
  const source = pastedText && (parking || reachQuestions.length) ? clausesOf(pastedText) : [];
  const adu = useLockedAdu();
  // a stored bill's own text: its reviewed answer shows above, so the written rules' reading adds no figure of its own
  const results = f && figureAllowed(f, gate, clausesOnly || sameBill !== null) ? partOrder(parts).map((p) => {
    const same = sameBill === null ? sameStoredBill(p) : null;
    const pub = same && published ? publishedResult(published, same.policy, same.name, geo, areaName) : null;
    return { p, r: pub ?? ownResult(f, p, geo, areaName), pub: !!pub };
  }) : [];
  // lead's design (judging panel, round 2): a figure for the clauses read, labelled, with what it leaves out right under it
  const noFig = results.filter(({ r }) => !hasFigure(r)).map(({ p, r }) => ({ base: p.base, why: r.kind === "none" ? "no stored full run holds this combination of settings, so this part is not in the figure." : r.reason ?? "no stored figure for this part." }));
  const partial = results.length > 0 && (gate.partial || noFig.length > 0);
  const counted = mapping.proposals.filter((p) => p.lever && valueOf(p, edits) !== false && valueOf(p, edits) !== null && !noFig.some((x) => x.base === p.base))
    .map((p) => ({ id: p.id, quote: p.quote, text: `${LEVER_GROUPS.find((x) => x.control?.lever === p.lever)?.label ?? p.lever}: ${settingText(p.lever!, valueOf(p, edits) as string | number)}.` }));
  const sameAs = (p: OwnState): string | null => (sameBill === null ? sameStored(p) : null);
  const set = (id: string, v: string | number | false) => onEdits({ ...edits, [id]: v });
  // the settings read, and the timing note; "no change needed" notes go under "Already in every run" (Coverage)
  const levers = mapping.proposals.filter((p) => p.lever || p.base === TIMING_BASE);
  const flagOf = (id: string) => gate.outOfRange.find((x) => x.id === id);
  return (
    <div className="upl-view" data-mapped-label={Object.keys(edits).length ? "adjusted" : "auto"} data-figure={results.length ? "shown" : "none"}>
      <p className="ws-badge ws-badge-yours" data-auto-label="1">{label}</p>
      {!clausesOnly && sameBill === null && mapping.fullDraft && !gate.show && (
        parking ? <div className="ws-caveat" role="status" data-no-figure-why="parking">
          <strong>No estimate for this parking requirement</strong>
          <q className="upl-quote">{source[parking.clause] ?? parking.quote}</q>
          <p>{parts.some(p => p.base === "adu")
            ? "Every accessory home estimate assumes no extra parking is required. This draft requires parking, so those estimates do not apply."
            : "The available scenarios can lower or remove parking minimums. They do not cover a new parking requirement."}</p>
        </div> : gate.needsPrinting ? <p className="ws-caveat" role="status" data-no-figure-why="printing">
          No estimate is shown. The settings found here are insufficient to confirm that the full terms match a reviewed bill. Paste the complete reviewed text to see its estimate.
        </p> : !reachQuestions.length && (mapping.notModelledTotal > 0 || (mapping.unreadTotal ?? 0) > 0) ?
          <p className="ws-caveat" role="status" data-no-figure-why="incomplete">
            No estimate is shown because some wording could not be read or included. Check the clauses and unread sentences below.
          </p> : null
      )}
      {reachQuestions.length > 0 && <div className="ws-caveat" role="status" data-no-figure-why="reach">
        <strong>Where the bill applies needs review</strong>
        <p>The highlighted rule can match part of a sentence. No estimate is shown for this draft because local adoption or an exception could change which places count.</p>
        <ul>{reachQuestions.map((n) => {
          const sentence = source[n.clause] ?? n.quote;
          const match = mapping.proposals.find((p) => p.clause === n.clause && p.lever)?.quote;
          const i = match ? sentence.indexOf(match) : -1;
          return <li key={n.clause}>
            <strong>{n.reachQuestion === "local-option" ? "Which local governments would adopt the change?" : "Which places are excluded?"}</strong>
            <q className="upl-quote">{match && i >= 0
              ? <>{sentence.slice(0, i)}<mark>{match}</mark>{sentence.slice(i + match.length)}</> : sentence}</q>
          </li>;
        })}</ul>
      </div>}
      <p className="ws-note" data-review-note={reviewNote ? "reviewed" : "not-reviewed"}>{reviewNote ?? AUTO_NOTE} {mapping.sentenceCount === undefined ? <>Written keyword and clause rules read {mapping.clauseCount === 1 ? "one clause" : `${mapping.clauseCount} clauses`}</> : <><strong data-read-count="1">{readCountLine(mapping)}</strong> Reading a sentence can identify an exclusion without applying it.{(mapping.unreadTotal ?? 0) > 0 ? " Unread sentences are quoted below." : ""}</>} Each setting shows the matched words{clausesOnly ? "" : ", and you can change or drop it"}.</p>
      {pastedText && mapping.sentenceCount !== undefined && <p className="ws-note" data-draft-coverage="1">
        Sentences scanned {mapping.sentenceCount} · Unread {mapping.unreadTotal ?? 0} · Scope questions {reachQuestions.length}<br />
        Settings matched {mapping.proposals.filter((p) => p.lever).length} · Applied to an estimate {results.some(({ r }) => hasFigure(r)) ? counted.length : 0}
      </p>}
      {clausesOnly && <p className="ws-caveat" data-clauses-only="1">{stateName === "Pennsylvania" ? "This preview checks clauses only. Open the Pennsylvania workspace to test settings." : CLAUSES_ONLY_NOTE} No figure is shown.</p>}
      {clausesOnly && <p className="ws-note" data-reading-summary="1">{readingSummary(mapping)}</p>}
      {mapping.proposals.every((p) => !p.lever) && <p className="ws-caveat" data-no-lever="1">The written rules found no lever the model supports in this text, so no figure is shown.</p>}
      {levers.length > 0 && (
        <ul className="upl-list">
          {levers.map((p) => {
            const d = p.lever ? LEVER_GROUPS.find((x) => x.control?.lever === p.lever) : null;
            const e = edits[p.id];
            const v = valueOf(p, edits);
            const shown = v === false || v === null ? p.value : v;
            const flag = flagOf(p.id);
            const id = `${idPrefix}-${p.id}`;
            const text = flag && !flag.byYou ? flag.said : settingText(p.lever!, shown);
            return (
              <li key={p.id} className="upl-prop" data-proposal={p.rule}>
                {d ? <>
                  {clausesOnly
                    ? <span><span id={id}>{leverLabel(p.lever!, d.label, stateName)}</span>: {text}</span>
                    : <label><input type="checkbox" checked={e !== false} onChange={(ev) => set(p.id, ev.target.checked ? (p.value ?? "") : false)} /> <span id={id}>{leverLabel(p.lever!, d.label, stateName)}</span>: {text}</label>}
                  {!clausesOnly && d.control?.kind === "choice" && e !== false && (
                    <select aria-labelledby={id} value={String(shown)} onChange={(ev) => set(p.id, ev.target.value)}>
                      {flag && <option value={String(shown)} disabled>{text} (not a setting the model holds)</option>}
                      {d.control.options.filter((o) => !o.only).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  )}
                  {!clausesOnly && d.control?.kind === "slider" && e !== false && (
                    <input type="number" aria-labelledby={id} min={d.control.min} max={d.control.max} step={d.control.step} value={Number(shown)} onChange={(ev) => set(p.id, Number(ev.target.value))} />
                  )}
                </> : <span>{p.rule === "effective_date" ? p.note : `No change needed: ${p.note}`}</span>}
                <q className="upl-quote">{p.quote}</q>
                {clausesOnly && stateName && p.lever && PA_ONLY_LEVERS.has(p.lever) && <p className="ws-note" data-pa-only={p.lever}>{paOnlyNote(stateName)}</p>}
                {flag && (
                  <p className="ws-caveat" role="status" data-out-of-range={p.lever}>
                    Outside what the model holds: {flag.byYou ? "your setting is" : "the bill sets"} {flag.said}. Supported: {flag.range}. The value is not changed to fit.
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {gate.contradictions.map((c) => (
        <div key={c.lever} className="ws-caveat upl-contra" role="group" aria-label={`Contradiction: ${c.label}`} data-contradiction={c.lever}>
          <p><strong>Contradiction:</strong> {c.pickable ? <>two clauses set {c.label.toLowerCase()} differently.{clausesOnly ? "" : " Pick the one the bill means."}</> : <>{c.label === "parking" ? "one clause removes or caps parking minimums and another requires spaces" : `one clause allows ${c.label} and another bans or limits them`}. The written rules cannot settle this, so no figure is shown.</>}</p>
          <div className="upl-pair">
            {c.sides.map((s) => (
              <div key={s.id} className="upl-side" data-side={s.id}>
                <q className="upl-quote">{s.quote}</q>
                <p className="upl-side-set">{s.setting}</p>
                {!clausesOnly && c.pickable && <button type="button" className="ws-more" data-pick={s.id}
                  onClick={() => onEdits({ ...edits, ...Object.fromEntries(c.sides.filter((o) => o.id !== s.id).map((o) => [o.id, false])) })}>Use this one</button>}
              </div>
            ))}
          </div>
        </div>
      ))}
      {!results.length && (
        <details className="ws-table" data-not-modelled-clauses="1" open>
          <summary>{mapping.notModelledTotal === 0 ? "How each clause was read" : `Not counted: ${mapping.notModelledTotal === 1 ? "one clause" : `${mapping.notModelledTotal} clauses`}`}</summary>
          <Coverage mapping={mapping} counted={counted} noFig={[]} countedHead={sameBill !== null ? "Read from this text by the written rules" : "Settings read from this text"} sentences={sameBill === null} />
        </details>
      )}
      {!clausesOnly && !gate.noLever && !gate.show && (
        <div role="status" data-no-figure="1">
          {gate.outOfRange.length > 0 && <p className="ws-caveat" data-no-figure-why="out-of-range">{OUT_OF_RANGE_LINE}</p>}
          {gate.contradictions.some((c) => c.pickable) && <p className="ws-caveat" data-no-figure-why="contradiction">{CONTRADICTION_LINE}</p>}
          {gate.contradictions.some((c) => !c.pickable) && <p className="ws-caveat" data-no-figure-why="conflict">No figure is shown because one part of this bill bans, limits or requires against what another part allows.</p>}
        </div>
      )}
      {results.length > 0 && (
        <div className="upl-results" data-mapped-results="1" data-partial={partial ? "1" : "0"}>
          {results.map(({ p, r, pub }, i) => {
            const lead = p.base === "adu";
            const plain = partLabel(p.base, adu);
            return (
              <div key={p.base} className="upl-part" data-mapped-part={p.base} data-part-role={lead ? "lead" : p.base === "lots" ? "lines" : "scenario"}>
                <h4 className="ws-h4">{baseOf(p.base).label}{!lead && p.base !== "lots" ? " (a scenario, not a headline result)" : ""}</h4>
                {plain && <p className="ws-caveat" data-result-label={p.base}>{plain}</p>}
                {!lead && p.base !== "lots" && <p className="ws-note">{SCENARIO_NOTE}</p>}
                {(() => {
                  // r6fix (D-557): one line above both figures, naming each setting that differs from the reviewed bill
                  const d = sameBill === null && !sameAs(p) ? reviewedDiff(pastedText, p, near?.policy ?? chosen) : null;
                  // r7fix: a near copy whose settings equal the bill's as encoded still says which sentences differ, with both figures
                  if (!d && near && sameAs(p) === near.name && near.differing.length > 0) {
                    const rev = published ? publishedResult(published, near.policy as Parameters<typeof publishedResult>[1], near.name, geo, areaName)?.figure : null;
                    return <p className="ws-caveat upl-differs" data-differs-from={near.policy} data-wording-differs={near.differing.length}>{wordingDiffLine(near.name, near.differing, r.figure ? qShort(r.figure.q) : null, rev ? qShort(rev.q) : null, near.policy === chosen)}</p>;
                  }
                  if (!d) return null;
                  const rev = published ? publishedResult(published, d.policy, d.name, geo, areaName)?.figure : null;
                  return <p className="ws-caveat upl-differs" data-differs-from={d.policy} data-named-differs={d.name}>{differsLine(d, r.figure ? qShort(r.figure.q) : null, rev ? qShort(rev.q) : null, d.policy === chosen)}</p>;
                })()}
                {partial && <p className="ws-badge ws-badge-yours" data-partial-label="1">{i === 0 ? PARTIAL_LABEL : `${PARTIAL_LABEL.replace(/below$/, "under the first figure")}`}</p>}
                <ResultBox r={r} labelOverride={r.kind === "approximate" ? `${label} (approximate)` : label}
                  howOverride={pub ? undefined : r.kind === "official" ? "A stored full model run at the settings read from this text." : r.kind === "exact" ? "A stored full model run at exactly the settings read from this text (an untested combination, not checked against past reforms)." : undefined} />
                {i === 0 && <Coverage mapping={mapping} counted={counted} noFig={noFig} countedHead={COUNTED_HEAD} sentences={sameBill === null} />}
                {sameAs(p) && <p className="ws-note" data-same-as={sameAs(p)}>{sameNote(sameAs(p)!)}</p>}
                {onOpen && <button type="button" className="ws-more" onClick={() => onOpen(p)} data-open-own={p.base}>Adjust these settings in Build your own scenario</button>}
              </div>
            );
          })}
          {results.length > 1 && <p className="ws-caveat">This bill touches more than one kind of change. Each is shown alone; combining them is under "Combine bills".</p>}
        </div>
      )}
    </div>
  );
}

/** Clauses not counted, with the same reason given once for clauses next to each other that share it (the setback clause's two sentences). */
function mergeSame(ns: NotModelled[]): { quotes: string[]; why: string; clause: number }[] {
  const out: { quotes: string[]; why: string; clause: number }[] = [];
  for (const n of ns) {
    const last = out[out.length - 1];
    if (last && last.why === n.why) last.quotes.push(n.quote); else out.push({ quotes: [n.quote], why: n.why, clause: n.clause });
  }
  return out;
}
/**
 * Reader lane 2: what the reading counts and what it leaves out, in four plain groups: the settings counted (each with
 * the lever it maps to and the bill's words); already in every run (no setting needed); in the bill, but no setting in
 * the model for it; and clauses the reader's rules did not read. Parts with no stored figure are listed with the last.
 */
function Coverage({ mapping, counted, noFig, countedHead, sentences = true }: {
  mapping: Mapping; counted: { id: string; quote: string; text: string }[]; noFig: { base: string; why: string }[]; countedHead: string;
  /** r6fix: list the sentences the rules did not read here (a reviewed bill's own text lists them above, beside its figure) */
  sentences?: boolean;
}) {
  const everyRun = mapping.proposals.filter((p) => !p.lever && p.note && p.base !== TIMING_BASE);
  const noSetting = mergeSame(mapping.notModelled.filter((n) => n.group === "no_setting"));
  const unread = mergeSame(mapping.notModelled.filter((n) => n.group !== "no_setting"));
  const item = (n: { quotes: string[]; why: string; clause: number }, k: number) => (
    <li key={`c${k}`} data-not-counted-clause={n.clause}>{n.quotes.map((q, j) => <q key={j} className="upl-quote">{q}</q>)} <span className="ws-note">{n.why[0]!.toUpperCase() + n.why.slice(1)}.</span></li>
  );
  return (
    <div className="upl-coverage" data-coverage="1">
      {counted.length > 0 && <>
        <p className="ws-note"><strong>{countedHead}:</strong></p>
        <ul className="upl-list" data-counted="1">{counted.map((c) => <li key={c.id}>{c.text} <q className="upl-quote">{c.quote}</q></li>)}</ul>
      </>}
      {everyRun.length > 0 && <>
        <p className="ws-note"><strong>{EVERY_RUN_HEAD} (no setting needed):</strong></p>
        <ul className="upl-list" data-every-run="1">{everyRun.map((p) => <li key={p.id} data-every-run-rule={p.rule}><q className="upl-quote">{p.quote}</q> <span className="ws-note">{p.note![0]!.toUpperCase() + p.note!.slice(1)}.</span></li>)}</ul>
      </>}
      {(noSetting.length > 0 || unread.length > 0 || noFig.length > 0) && <p className="ws-note"><strong>{NOT_COUNTED_HEAD}:</strong></p>}
      {noSetting.length > 0 && <>
        <p className="ws-note">{NO_SETTING_HEAD}:</p>
        <ul className="upl-list" data-not-counted="1" data-not-counted-group="no_setting">{noSetting.map(item)}</ul>
      </>}
      {(unread.length > 0 || noFig.length > 0) && <>
        <p className="ws-note">{UNREAD_HEAD}{noFig.length > 0 ? ", or no stored figure holds it" : ""}:</p>
        <ul className="upl-list" data-not-counted="1" data-not-counted-group="unread">
          {unread.map(item)}
          {noFig.map((x) => <li key={`p${x.base}`} data-not-counted-part={x.base}>{baseOf(x.base).label}: <span className="ws-note">{x.why}</span></li>)}
        </ul>
      </>}
      {mapping.notModelled.length < mapping.notModelledTotal && <p className="ws-note">The rest are in the official text.</p>}
      {sentences && <UnreadSentences mapping={mapping} />}
    </div>
  );
}

/**
 * r6fix (D-557; senator, round 6): every sentence the written rules did not read, quoted in full, under the count
 * "Read N of M sentences". A sentence a user adds that no rule reads is never dropped silently: it is listed here.
 */
export function UnreadSentences({ mapping }: { mapping: Mapping }) {
  if (mapping.sentenceCount === undefined) return null;
  const u = mapping.unread ?? [];
  const total = mapping.unreadTotal ?? u.length;
  return (
    <div className="upl-unread" data-unread-sentences={total}>
      <p className="ws-note"><strong>{UNREAD_SENTENCES_HEAD}:</strong> {total === 0 ? "none. " : ""}{readCountLine(mapping)}{total > 0 ? ` ${UNREAD_SENTENCES_NOTE}` : " Section headings are not counted as sentences."}</p>
      {total > 0 && (
        <ol className="upl-list" data-unread-list="1">
          {u.map((x) => <li key={x.clause} data-unread-clause={x.clause}><q className="upl-quote">{x.text}</q></li>)}
        </ol>
      )}
      {u.length < total && <p className="ws-note">The rest are in the official text.</p>}
    </div>
  );
}

/** The paste box and file loader, shared by Pennsylvania's upload and the clause-only reading elsewhere. */
function BillInput({ onText, hasValue, onClear, showExample = false, preview = false }: {
  onText: (t: string, name: string) => void; hasValue: boolean; onClear: () => void; showExample?: boolean; preview?: boolean;
}) {
  const [text, setText] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const fileRead = useRef(0);
  const input = useRef<HTMLTextAreaElement>(null);
  const original = text === example.text;
  const amended = text === example.revised;
  const update = (t: string, name: string) => {
    ++fileRead.current;
    setMsg(null);
    setText(t);
    onText(t, name);
  };
  const onFile = (file: File | undefined) => {
    if (!file) return;
    const id = ++fileRead.current;
    if (/\.pdf$/i.test(file.name) || file.type === "application/pdf") {
      setMsg("PDF files cannot be read here, so this file was not loaded. Open the bill's PDF, select all of its text, copy it, and paste it into the Bill text box above. The text stays in this browser.");
      return;
    }
    setMsg(null);
    void file.text().then(t => {
      if (id === fileRead.current) update(t, file.name.replace(/\.[^.]+$/, ""));
    }).catch(() => { if (id === fileRead.current) setMsg("This file could not be read. Paste the text in the box instead."); });
  };
  const loadExample = (revise: boolean) => {
    const next = revise ? example.revised : example.text;
    update(next, revise ? "Example with a parking requirement" : "HB 2186");
    const id = fileRead.current;
    requestAnimationFrame(() => {
      const field = input.current;
      if (!field || id !== fileRead.current) return;
      const start = next.indexOf("(13) ");
      if (start < 0) return;
      // Measure the text at the actual wrap width, including on a phone.
      const measure = field.cloneNode(false) as HTMLTextAreaElement;
      measure.removeAttribute("data-upload-text");
      measure.setAttribute("aria-hidden", "true");
      Object.assign(measure.style, { position: "absolute", visibility: "hidden", width: field.offsetWidth + "px",
        minHeight: "0", height: "0", overflowY: "scroll" });
      measure.value = next.slice(0, start);
      field.after(measure);
      const top = measure.scrollHeight;
      measure.remove();
      field.setSelectionRange(start, next.indexOf(".", start) + 1);
      field.scrollTop = Math.max(0, top - field.clientHeight / 3);
      field.closest(".upl")?.querySelector(".upl-example")?.scrollIntoView({ block: "start" });
    });
  };
  return <>
    {showExample && <>
      <style>{exampleStyles}</style>
      <div className="upl-example" data-bill-example="hb2186" data-edited={amended}>
        <div aria-live="polite">
          <strong>{amended ? "Edited example" : "Pennsylvania HB 2186"} · {amended ? "Clause (13)" : "Accessory dwelling units"}</strong>
          <p>{amended
            ? "Clause (13) now requires one extra parking space. The original estimate no longer applies."
            : original
              ? "Clause (13) bars an extra parking requirement. Try reversing it."
              : hasValue ? "Clear your text to try the example." : preview
                ? "Read the proposal and see which clauses Glassbox recognizes."
                : "Start with the reviewed proposal, then change its parking rule to see why the estimate no longer applies."}</p>
        </div>
        <div className="upl-example-actions">
          {original || amended
            ? <button type="button" data-example-parking={amended ? "restore" : "require"} onClick={() => loadExample(!amended)}>{amended ? "Restore original" : "Require one parking space"}</button>
            : !hasValue && <button type="button" data-try-bill="hb2186" onClick={() => loadExample(false)}>Try HB 2186</button>}
          <a href="https://www.palegis.us/legislation/bills/2025/hb2186" target="_blank" rel="noopener noreferrer">Official bill</a>
          <a href={exampleDownload} download="PA-HB-2186-PN-3373.txt" data-download-bill="hb2186">Download example (.txt)</a>
        </div>
      </div>
    </>}
    <label className="upl-field"><span>Bill text</span>
      <textarea ref={input} rows={6} value={text} onChange={(e) => update(e.target.value, "Your bill")} data-upload-text="1" />
    </label>
    <div className="own-actions">
      <label className="ws-more upl-file">Choose a .txt file<input type="file" accept=".txt,text/plain,.pdf,application/pdf" onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ""; }} /></label>
      {hasValue && <button type="button" className="ws-more ws-reset" onClick={() => { ++fileRead.current; onClear(); setText(""); setMsg(null); }}>Clear</button>}
    </div>
    {msg && <p role="status" className="ws-caveat">{msg}</p>}
  </>;
}

export function BillUpload({ f, geo, areaName, value, onChange, onOpen, reviewed, published = null, base = import.meta.env.BASE_URL, chosen = null }: {
  f: LeversFile | null; geo: Geo; areaName: string; value: MappedBill | null; onChange: (m: MappedBill | null) => void; onOpen?: (s: OwnState) => void;
  /** the reviewed answer of a stored bill (its figure and status line), shown only when the pasted text is that bill */
  reviewed?: (policy: string) => ReactNode; base?: string;
  /** the published extract (workspace.json): a part whose settings equal a stored bill's shows that bill's own figure */
  published?: WorkspaceFile | null;
  /** r6fix: the bill chosen on the page, whose card and budget panel sit below the reader */
  chosen?: string | null;
}) {
  const [texts, setTexts] = useState<BillTextsFile | null>(null);
  const [same, setSame] = useState<StoredBillText | null>(null);
  // r7fix: the reviewed printing a text is a near copy of, found by its sentences when the text names no bill number
  const [near, setNear] = useState<NearBill | null>(null);
  const latest = useRef("");
  // the reviewed texts load once; until a pasted text has been matched against them, no reading is shown (else a
  // reviewed bill's own text would first show the "paste the complete reviewed text" caveat, then its figure)
  const [textsState, setTextsState] = useState<"loading" | "ok" | "failed">("loading");
  const [checked, setChecked] = useState("");
  useEffect(() => { fetchReader(`${base}bundles/pa`).json("bill_texts.json").then((x) => { setTexts(x as BillTextsFile); setTextsState("ok"); }).catch(() => { setTexts(null); setTextsState("failed"); }); }, [base]);
  // a text pasted before the stored texts loaded is checked again once they are here (else a stored bill's own text
  // would keep the written rules' reading and its figure instead of the bill's reviewed answer)
  useEffect(() => {
    const t = latest.current;
    if (!texts || !t.trim()) return;
    void Promise.all([
      matchStoredBill(t, texts).then((h) => { if (latest.current === t) setSame(h); }).catch(() => setSame(null)),
      nearStoredBill(t, texts).then((h) => { if (latest.current === t) setNear(h); }).catch(() => setNear(null)),
    ]).then(() => { if (latest.current === t) setChecked(t); });
  }, [texts]);
  const read = (t: string, n: string) => {
    latest.current = t;
    setSame(null);
    setNear(null);
    if (t.trim()) void Promise.all([
      matchStoredBill(t, texts).then((h) => { if (latest.current === t) setSame(h); }).catch(() => setSame(null)),
      nearStoredBill(t, texts).then((h) => { if (latest.current === t) setNear(h); }).catch(() => setNear(null)),
    ]).then(() => { if (texts && latest.current === t) setChecked(t); });
    if (!t.trim()) { onChange(null); return; }
    const mapping = reviewDraft(t);
    onChange({ name: n, mapping, edits: {}, parts: partsOf(mapping, {}), text: t });
  };
  const canShow = value && uploadFigureGate(value.mapping, value.edits, f).show;
  const open = canShow ? onOpen : undefined;
  // reader lane 2: a text that names a reviewed bill without being its printing word for word is never called "not reviewed"
  const named = value && !same ? namedStoredBill(value.text ?? "", texts) : null;
  // r7fix (judging panel round 7): a near copy of a reviewed printing that names no bill number is weighed against that bill
  const nearBy = value && !same && !named && near ? near : null;
  const pending = !!value && textsState !== "failed" && checked !== (value.text ?? "");
  const notWord = named?.bill.number ?? nearBy?.bill.number;
  const adu = useLockedAdu();
  return (
    <div className="upl" data-bill-upload="1">
      <p className="ws-note">Paste the text or upload a .txt file. For a PDF, copy and paste the text. Your draft stays in this browser.</p>
      <BillInput showExample onText={read} hasValue={!!value} onClear={() => { latest.current = ""; setSame(null); setNear(null); onChange(null); }} />
      {pending && <p className="ws-note" role="status" data-checking-reviewed="1">Checking this text against the reviewed bills.</p>}
      {value && !pending && textsState === "failed" && <p className="ws-caveat" role="status" data-reviewed-texts-failed="1">The reviewed bill texts could not load, so this text cannot be matched to a reviewed bill. No reviewed figure is shown.</p>}
      {value && !pending && same && (
        <div className="upl-same" data-same-bill={same.policy}>
          <p className="own-figure" data-matches-reviewed={same.policy}>{sameBillLine(same)}</p>
          {/* Paul's rulings: the ADU bills lead with "likely high"; a parking or missing-middle bill keeps its plain label first, as a scenario */}
          {partLabel(REVIEWED_BASE[same.policy] ?? "", adu) && <p className="ws-caveat" data-result-label={REVIEWED_BASE[same.policy]}>{partLabel(REVIEWED_BASE[same.policy]!, adu)}</p>}
          {REVIEWED_BASE[same.policy] && REVIEWED_BASE[same.policy] !== "adu" && <p className="ws-note">{SCENARIO_NOTE}</p>}
          {reviewed?.(same.policy)}
          {outcomeLine(same) && <p className="ws-note" data-bill-outcome={same.policy}><span className="ws-badge ws-badge-official" data-reviewed="1">Reviewed by Glassbox</span> {outcomeLine(same)}</p>}
          {/* r6fix (D-557): the figure above is the bill as reviewed; what the written rules did not read in this text is still listed */}
          <p className="ws-note" data-same-read-count="1">{readCountLine(value.mapping)} A sentence counts when the rules identify a setting, a note or a specific exclusion. The estimate above comes from the full reviewed text of {same.number}.</p>
          <UnreadSentences mapping={value.mapping} />
        </div>
      )}
      {value && !pending && (same
        ? <details className="ws-table" data-same-bill-reading="1"><summary>How the written rules read this text (no figure of their own)</summary>
        <MappedBillView f={f} mapping={value.mapping} edits={value.edits} geo={geo} areaName={areaName} onOpen={open} idPrefix="upl" sameBill={same?.number ?? null} published={published}
          reviewNote={`This is ${same.number} as reviewed; below is how the written rules read the same text, for reference.`}
          onEdits={(edits) => onChange({ ...value, edits, parts: partsOf(value.mapping, edits) })} />
        </details>
        : <>
        {canShow && named && <p className="ws-caveat" data-names-reviewed={named.bill.policy}>{namedBillLine(named.bill, named.printing)}</p>}
        {canShow && nearBy && <p className="ws-caveat" data-near-reviewed={nearBy.bill.policy}>{nearBillLine(nearBy)}</p>}
        {!canShow && notWord && <p className="ws-caveat" data-unverified-bill={notWord}>
          This draft differs from the reviewed text of {notWord}. Any results for the reviewed bill elsewhere on this page apply only to that bill.
        </p>}
        <MappedBillView f={f} mapping={value.mapping} edits={value.edits} geo={geo} areaName={areaName} onOpen={open} idPrefix="upl" sameBill={null} published={published} pastedText={value.text ?? null}
          chosen={chosen} near={nearBy ? { policy: nearBy.bill.policy, name: nearBy.bill.number, differing: nearBy.differing } : null}
          reviewNote={notWord ? `This text is not ${notWord}'s reviewed printing word for word, so this reading is the written rules' own.` : null}
          onEdits={(edits) => onChange({ ...value, edits, parts: partsOf(value.mapping, edits) })} />
        </>)}
    </div>
  );
}

/**
 * Option C for a state other than Pennsylvania (Paul's ruling): the line, word for word, with a link to Pennsylvania's
 * upload. Mountable anywhere (the map page can mount it where "test your own bill" would be). Never a figure.
 */
export function UploadAvailability({ base = import.meta.env.BASE_URL, stateName }: { base?: string; stateName?: string }) {
  return (
    <p className="ws-note upl-avail" data-upload-availability="1" data-state={stateName ?? ""}>
      {PA_ONLY_LINE} <a href={paUploadHref(base)} data-upload-link="PA">Map a bill's text in Pennsylvania</a>
    </p>
  );
}

/** The clause preview in every state shows only clauses and settings, never a figure. */
export function ClauseReading({ stateName, base = import.meta.env.BASE_URL }: { stateName: string; base?: string }) {
  const [m, setM] = useState<Reading | null>(null);
  const noGeo: Geo = { kind: "state", id: null };
  // a reviewed bill's own text (the "Try HB 2186" example included) is named as reviewed, never "not reviewed"
  const [texts, setTexts] = useState<BillTextsFile | null>(null);
  const [same, setSame] = useState<StoredBillText | null>(null);
  const [checked, setChecked] = useState("");
  const latest = useRef("");
  const [failed, setFailed] = useState(false);
  useEffect(() => { fetchReader(`${base}bundles/pa`).json("bill_texts.json").then((x) => setTexts(x as BillTextsFile)).catch(() => { setTexts(null); setFailed(true); }); }, [base]);
  useEffect(() => {
    const t = latest.current;
    if (!t.trim() || (!texts && !failed)) return;
    void matchStoredBill(t, texts).then((h) => { if (latest.current === t) { setSame(h); setChecked(t); } }).catch(() => { if (latest.current === t) { setSame(null); setChecked(t); } });
  }, [texts, failed, m]);
  const text = m?.previewText ?? "";
  const named = m && !same ? namedStoredBill(text, texts) : null;
  const note = same ? `This is ${same.number} as reviewed. This page shows how the written rules read its clauses; its estimate is in the Pennsylvania workspace.`
    : named ? `This text names ${named.bill.number} but is not its reviewed printing word for word, so this reading is the written rules' own.` : null;
  const pending = !!m && checked !== text;
  return (
    <div className="upl" data-clause-reading="1">
      {stateName !== "Pennsylvania" && <p className="ws-note">You can still paste a bill's text to see which clauses the written rules find in it and which levers they would set. It stays in this browser and is never sent anywhere. {CLAUSES_ONLY_NOTE}</p>}
      <BillInput preview showExample={stateName === "Pennsylvania"} onText={(t) => { latest.current = t; setSame(null); setM(t.trim() ? { ...reviewDraft(t), previewText: t } : null); }} hasValue={!!m} onClear={() => { latest.current = ""; setSame(null); setM(null); }} />
      {pending && <p className="ws-note" role="status" data-checking-reviewed="1">Checking this text against the reviewed bills.</p>}
      {m && !pending && <MappedBillView f={null} mapping={m} edits={{}} onEdits={() => undefined} geo={noGeo} areaName={stateName} reviewNote={note} idPrefix="cr" stateName={stateName} clausesOnly />}
    </div>
  );
}
