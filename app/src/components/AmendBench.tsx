/**
 * The amendment bench (Pennsylvania bills): change one term of a bill, or paste a bill and an amendment, and see the
 * change in homes statewide and in a district within seconds, with a range for the difference itself (paired draws:
 * lib/amend.ts, app/public/bundles/pa/amend.json), which clauses changed, and the run IDs of both versions. Terms the
 * model does not model give no figure and are listed with why. Pasted text is read by the same written rules as "Map
 * a bill's text" (lib/billMapper.ts) and stays in this browser.
 */
import { useEffect, useMemo, useState } from "react";
import {
  AMEND_BILLS, AMEND_TERMS, NOT_MODELLED_TERMS, TERM_KINDS, amendBill, amendedParts, benchDiff, changeHead, changeRange, longDate, newUnmodelled, pairParts,
  splitLine, loadAmend, type AmendFile, type AmendPolicy, type BenchDiff, type TermKind,
} from "../../lib/amend.ts";
import { partsOf } from "../../lib/billMapper.ts";
import { draftFigureGate, reviewDraft, uploadFigureGate } from "../../lib/draftReview.ts";
import type { LeversFile } from "../../lib/levers.ts";
import { RESULT_LABELS, SCENARIO_NOTE, aduLikelyHigh } from "../../lib/resultLabels.ts";
import { fetchReader } from "../../lib/loader.ts";
import type { Geo } from "../../lib/workspace.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";

const LEVEL = { county: "this county", house: "House District", senate: "Senate District" } as const;

/** The label a bill's result carries before any number (Paul's rulings): ADU "likely high", missing middle its own. */
function LeadLabel({ policy }: { policy: AmendPolicy }) {
  const adu = useLockedAdu();
  const b = amendBill(policy)!;
  return b.kind === "adu"
    ? <p className="ws-caveat" data-result-label="adu">{aduLikelyHigh(adu)}</p>
    : <><p className="ws-caveat" data-result-label="missing_middle">{RESULT_LABELS.missing_middle}</p><p className="ws-note">{SCENARIO_NOTE}</p></>;
}

/** One difference: the change statewide and in the area, the range of the difference, what changed and both run IDs. */
export function DiffCard({ d, a, policy, areaLabel, fromName, toName }: { d: BenchDiff; a: AmendFile; policy: AmendPolicy; areaLabel: string | null; fromName: string; toName: string }) {
  const facts = a.bills[policy];
  return (
    <div className="amend-card" data-amend-kind={d.kind} aria-live="polite">
      <LeadLabel policy={policy} />
      {d.changed.length > 0 && (
        <table className="amend-changed" data-amend-changed="1">
          <caption>What changed</caption>
          <thead><tr><th scope="col">Term</th><th scope="col">{fromName}</th><th scope="col">{toName}</th></tr></thead>
          <tbody>{d.changed.map((c) => <tr key={c.lever} data-changed-lever={c.lever}><th scope="row">{c.label}</th><td>{c.from}</td><td>{c.to}</td></tr>)}</tbody>
        </table>
      )}
      {d.kind === "zero" && <p className="own-figure" data-amend-zero="1"><strong>No change.</strong> Both versions read to the same settings, so they are the same stored run and the difference is zero in every simulated future.</p>}
      {d.kind === "none" && <p className="ws-caveat" role="status" data-amend-none="1">No difference figure: {d.reason}</p>}
      {d.kind === "figure" && d.state && (
        <>
          <p className="own-figure" data-amend-state={d.state.join(",")}>
            Statewide, over five years: <strong>{changeHead(d.state)}</strong> ({changeRange(d.state)}).
          </p>
          {d.area && (d.area.q
            ? <p className="own-figure" data-amend-area={`${d.area.level}:${d.area.id}`} data-amend-area-q={d.area.q.join(",")}>
                In {areaLabel ?? `${LEVEL[d.area.level]} ${d.area.id}`}: <strong>{changeHead(d.area.q)}</strong> ({changeRange(d.area.q)}).
              </p>
            : <p className="ws-note" data-amend-area="none">No district figure is stored for {areaLabel ?? "this area"} under these runs.</p>)}
          {d.split && <p className="ws-note" data-amend-split="1">{splitLine(d.split, a.draws)}</p>}
          <p className="ws-note">The range is of the difference itself: each simulated future runs both versions, and the change is taken future by future, not by subtracting one range from another. Typical economy, relative to the bill as the first version reads it.</p>
        </>
      )}
      <p className="ws-note amend-runs" data-amend-runs="1">
        {fromName}: {d.from.runId ? <>run <code>{d.from.runId}</code></> : "no stored run"}. {toName}: {d.to.runId ? <>run <code>{d.to.runId}</code></> : "no stored run"}.
        {" "}Model code {a.model_code_sha256}; data as of {longDate(a.data_date)}.
      </p>
      {(d.from.run || d.to.run) && (
        <details className="ws-table"><summary>Reproduce both runs</summary>
          <ul className="upl-list">{[d.from, d.to].filter((v) => v.run && a.runs[v.run]).map((v) => <li key={v.run!}><code>{a.runs[v.run!]!.command}</code></li>)}</ul>
          <p className="ws-note">Add GLASSBOX_SCENARIO_DRAWS=1 and GLASSBOX_DISTRICT_DRAWS={amendBill(policy)!.scenario} to write the draws the difference is taken from (app/scripts/amend-runs.ts does this for every bench run).</p>
        </details>
      )}
      {facts?.outcome && <p className="ws-note" data-bill-outcome={policy}>{facts.number} {facts.outcome}.</p>}
    </div>
  );
}

/** Change one term of a bill as printed. */
function OneTerm({ lv, a, geo, areaLabel }: { lv: LeversFile; a: AmendFile; geo: Geo; areaLabel: string | null }) {
  const [policy, setPolicy] = useState<AmendPolicy>("hb2186");
  const [term, setTerm] = useState<string>(AMEND_TERMS.hb2186[0]!.id);
  const bill = amendBill(policy)!;
  const terms = AMEND_TERMS[policy];
  const unmodelled = NOT_MODELLED_TERMS[bill.family];
  const t = terms.find((x) => x.id === term) ?? null;
  const u = unmodelled.find((x) => x.id === term) ?? null;
  const d = t ? benchDiff(lv, a, policy, {}, t.user, geo) : null;
  const kinds = [...new Set(terms.map((x) => x.kind))] as TermKind[];
  return (
    <div className="amend-one" data-amend-mode="term">
      <label className="ws-field ws-field-wide"><span>Bill as printed</span>
        <select value={policy} data-amend-bill="1" onChange={(e) => { const p = e.target.value as AmendPolicy; setPolicy(p); setTerm(AMEND_TERMS[p][0]!.id); }}>
          {AMEND_BILLS.map((b) => <option key={b.policy} value={b.policy}>{b.number}, printer's number {a.bills[b.policy]?.printers_number}</option>)}
        </select>
      </label>
      <fieldset className="amend-terms">
        <legend>Change one term</legend>
        {kinds.map((k) => (
          <div key={k} className="amend-kind" data-term-kind={k}>
            <p className="ws-lever-name">{TERM_KINDS[k]}</p>
            {terms.filter((x) => x.kind === k).map((x) => (
              <label key={x.id} className="amend-term"><input type="radio" name="amend-term" value={x.id} checked={term === x.id} onChange={() => setTerm(x.id)} data-term={x.id} /> {x.text}</label>
            ))}
          </div>
        ))}
        <div className="amend-kind" data-term-kind="not_modelled">
          <p className="ws-lever-name">Terms the model does not model (no figure)</p>
          {unmodelled.map((x) => (
            <label key={x.id} className="amend-term"><input type="radio" name="amend-term" value={x.id} checked={term === x.id} onChange={() => setTerm(x.id)} data-term={`nm-${x.id}`} /> {x.text}</label>
          ))}
        </div>
      </fieldset>
      {d && <DiffCard d={d} a={a} policy={policy} areaLabel={areaLabel} fromName={`${bill.number} as printed`} toName="Amended" />}
      {u && (
        <div className="amend-card" data-amend-kind="not_modelled">
          <p className="ws-caveat" role="status" data-amend-unmodelled={u.id}>No figure: {u.text.toLowerCase()} is not modelled. Why: {u.why}.</p>
        </div>
      )}
    </div>
  );
}

/** Paste a bill and an amendment (or the bill as amended): the same written rules read both. */
function Paste({ lv, a, geo, areaLabel }: { lv: LeversFile; a: AmendFile; geo: Geo; areaLabel: string | null }) {
  const [billText, setBillText] = useState("");
  const [amendText, setAmendText] = useState("");
  const [mode, setMode] = useState<"replace" | "full">("replace");
  const bill = useMemo(() => (billText.trim() ? reviewDraft(billText) : null), [billText]);
  const amend = useMemo(() => (amendText.trim() ? reviewDraft(amendText) : null), [amendText]);
  const ready = bill && amend;
  // A replacement supplies a term, not a whole bill. Unread or unsupported
  // wording on either side still prevents the comparison.
  const blocked = ready && (!uploadFigureGate(bill, {}, lv).show ||
    !(mode === "full" ? uploadFigureGate : draftFigureGate)(amend, {}, lv).show);
  const fromParts = bill ? partsOf(bill, {}) : [];
  const toParts = ready ? amendedParts(bill, amend, mode) : [];
  const rows = ready && !blocked ? pairParts(fromParts, toParts) : [];
  const unread = ready ? (mode === "full" ? newUnmodelled(bill, amend) : amend.notModelled) : [];
  return (
    <div className="amend-paste" data-amend-mode="paste">
      <p className="ws-note">Paste the bill and the amendment. Both stay in this browser and are never sent anywhere. The written rules that map a bill's text read both; Glassbox has not reviewed either text. A term neither text sets is read at the setting of the bench's bill of the same kind as printed (HB 2186 for ADU text, HB 2185 for missing-middle text).</p>
      <label className="upl-field"><span>Bill text</span><textarea rows={5} value={billText} onChange={(e) => setBillText(e.target.value)} data-amend-bill-text="1" /></label>
      <fieldset className="amend-terms"><legend>The second box holds</legend>
        <label className="amend-term"><input type="radio" name="amend-mode" checked={mode === "replace"} onChange={() => setMode("replace")} data-amend-paste-mode="replace" /> An amendment: its wording replaces the bill's on each term it sets</label>
        <label className="amend-term"><input type="radio" name="amend-mode" checked={mode === "full"} onChange={() => setMode("full")} data-amend-paste-mode="full" /> The whole bill as amended</label>
      </fieldset>
      <label className="upl-field"><span>{mode === "replace" ? "Amendment text" : "Amended bill text"}</span><textarea rows={5} value={amendText} onChange={(e) => setAmendText(e.target.value)} data-amend-text="1" /></label>
      {ready && blocked && <p className="ws-caveat" role="status" data-amend-blocked="1">No comparison is shown. Open each text in "Map a bill's text" to check for unread, unsupported or conflicting terms. For a reviewed bill, select "Change one term".</p>}
      {ready && !blocked && rows.length === 0 && <p className="ws-caveat" role="status" data-amend-no-lever="1">No figure: the written rules found no term the model supports in either text.</p>}
      {rows.map((r) => {
        if (!r.policy) return <p key={r.base} className="ws-note" data-amend-part-none={r.base}>The {r.base} part has no Pennsylvania bill on the bench to pair against, so no difference is shown for it.</p>;
        if (!r.from || !r.to) return <p key={r.base} className="ws-caveat" data-amend-part-one-side={r.base}>No difference figure for the {amendBill(r.policy)!.kind === "adu" ? "ADU" : "missing-middle"} part: only {r.from ? "the bill" : "the amended version"} has it. Its own figure is under "Map a bill's text".</p>;
        const d = benchDiff(lv, a, r.policy, r.from, r.to, geo);
        return <DiffCard key={r.base} d={d} a={a} policy={r.policy} areaLabel={areaLabel} fromName="Bill" toName="Amended" />;
      })}
      {ready && unread.length > 0 && (
        <details className="ws-table" open data-amend-not-counted="1">
          <summary>Not counted: {unread.length === 1 ? "one clause" : `${unread.length} clauses`} the model does not model (no figure for these)</summary>
          <ul className="upl-list">{unread.map((n, i) => <li key={i}><q className="upl-quote">{n.quote}</q> <span className="ws-note">{n.why}.</span></li>)}</ul>
        </details>
      )}
    </div>
  );
}

export function AmendBench({ lv, geo, areaName, base = import.meta.env.BASE_URL }: { lv: LeversFile | null; geo: Geo; areaName: string; base?: string }) {
  const [a, setA] = useState<AmendFile | null>(null);
  const [err, setErr] = useState(false);
  const [mode, setMode] = useState<"term" | "paste">("term");
  const [pick, setPick] = useState<Geo | null>(null);
  useEffect(() => { const r = fetchReader(`${base}bundles/pa`); loadAmend((p) => r.json(p)).then(setA, () => setErr(true)); }, [base]);
  if (err) return <p className="ws-caveat" role="status">The amendment bench's stored runs could not be loaded.</p>;
  if (!a || !lv) return <p className="ws-note">Loading the amendment bench's stored runs.</p>;
  const g = pick ?? geo;
  const areaLabel = g.kind === "state" || !g.id ? null : pick && g.kind !== "county" ? `${LEVEL[g.kind]} ${Number(g.id)}` : areaName;
  const ids = (ch: "house" | "senate") => Object.keys(Object.values(a.pairs)[0]?.[ch] ?? {}).sort();
  return (
    <div className="amend" data-amend-bench="1">
      <p className="ws-note">Start from a Pennsylvania bill as printed and change one term, or paste a bill and an amendment. The change in homes shows statewide and in the district you pick, with a range for the difference itself and the run IDs of both versions. Every figure is read from stored full model runs, so it shows at once.</p>
      <div className="amend-area">
        <label className="ws-field"><span>District</span>
          <select value={g.kind === "state" || !g.id ? "" : `${g.kind}:${g.id}`} data-amend-district="1"
            onChange={(e) => { const [k, id] = e.target.value.split(":"); setPick(e.target.value ? { kind: k as Geo["kind"], id: id! } : { kind: "state", id: null }); }}>
            <option value="">Statewide only</option>
            {geo.kind === "county" && geo.id && <option value={`county:${geo.id}`}>{areaName}</option>}
            <optgroup label="House">{ids("house").map((d) => <option key={`h${d}`} value={`house:${d}`}>House District {Number(d)}</option>)}</optgroup>
            <optgroup label="Senate">{ids("senate").map((d) => <option key={`s${d}`} value={`senate:${d}`}>Senate District {Number(d)}</option>)}</optgroup>
          </select>
        </label>
      </div>
      <div role="tablist" className="amend-tabs" aria-label="Amendment bench mode">
        <button type="button" role="tab" aria-selected={mode === "term"} className={`ws-more${mode === "term" ? " amend-on" : ""}`} onClick={() => setMode("term")} data-amend-tab="term">Change one term</button>
        <button type="button" role="tab" aria-selected={mode === "paste"} className={`ws-more${mode === "paste" ? " amend-on" : ""}`} onClick={() => setMode("paste")} data-amend-tab="paste">Paste a bill and an amendment</button>
      </div>
      {mode === "term" ? <OneTerm lv={lv} a={a} geo={g} areaLabel={areaLabel} /> : <Paste lv={lv} a={a} geo={g} areaLabel={areaLabel} />}
    </div>
  );
}
