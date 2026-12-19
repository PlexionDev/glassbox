/**
 * Bill watch list, mountable beside any bill picker (the workspace mounts it under its Policy picker; other pickers can
 * mount it with the same file and, for results, Pennsylvania's lever file). For a state: the date its official record
 * was last checked, or that it is checked by hand and why; every housing bill in the record with no final action and
 * not reviewed by Glassbox, with its status, last action and date and its official link, and the written rules'
 * mapping of its printed text: the same path and labels as an uploaded bill (MappedBillView), the result at once,
 * every setting editable. EncodedBillStatus shows, under a bill we encoded and reviewed, "Reviewed by Glassbox", its
 * last action and the date its status was checked, and says so when the record holds a newer printer's number than
 * the one encoded. Reads app/public/bundles/bill_watch.json (lib/billWatch.ts).
 */
import { useState } from "react";
import { readingStatus } from "../../lib/readingStatus.ts";
import { AUTO_LABEL, REVIEWED_LABEL } from "../../lib/billMapper.ts";
import { NEW_LABEL, actionText, billTitle, encodedLine, longDate, mappingOf, sourceLine, watchFor, watchHeading, type BillWatchFile, type WatchedBill } from "../../lib/billWatch.ts";
import type { LeversFile } from "../../lib/levers.ts";
import type { Geo, WorkspaceFile } from "../../lib/workspace.ts";
import { MappedBillView, type Edits } from "./BillUpload.tsx";

const STATE_GEO: Geo = { kind: "state", id: null };

function WatchedRow({ b, f, geo, areaName, i, published }: { b: WatchedBill; f: LeversFile | null; geo: Geo; areaName: string; i: number; published: WorkspaceFile | null }) {
  const [edits, setEdits] = useState<Edits>({});
  return (
    <li className="bw-bill" data-watched-bill={b.number ?? i}>
      <span className="bw-chip">{NEW_LABEL}</span>{" "}
      <a href={b.official_url} rel="noopener noreferrer" target="_blank" className="bw-num">{b.number ?? "Bill"}</a>{" "}
      <span className="bw-title">{billTitle(b)}</span>
      <span className="bw-meta">
        {b.sponsor ? `Prime sponsor: ${b.sponsor}. ` : ""}{b.chamber ? `${b.chamber} bill. ` : ""}Status: {b.status ?? "on the official page"}.
        {" "}Last action: {actionText(b.last_action, b.last_action_date)}.
        {b.change === "new" ? " New since the last check." : b.change === "changed" ? " Changed since the last check." : ""}
      </span>
      {b.mapping
        ? <details className="bw-map"><summary>{AUTO_LABEL}: levers and result</summary>
          <MappedBillView f={f} mapping={mappingOf(b.mapping)} edits={edits} onEdits={setEdits} geo={geo} areaName={areaName} idPrefix={`bw-${i}`} published={published} />
        </details>
        : <span className="bw-meta" data-no-text="1">{b.text === "refused" ? "Its printed text could not be read under the project's access rules, so no lever is mapped and no figure is shown." : "No printed text is in the record yet, so no lever is mapped and no figure is shown."}</span>}
    </li>
  );
}

export function BillWatchList({ watch, state, open = false, f = null, geo = STATE_GEO, areaName = "the whole state", published = null }: { watch: BillWatchFile | null; state: string; open?: boolean; f?: LeversFile | null; geo?: Geo; areaName?: string; /** D-550 follow-up 3: the published extract (workspace.json); a watched bill whose settings equal a reviewed bill's shows that bill's own published figure and run ID */ published?: WorkspaceFile | null }) {
  const w = watchFor(watch, state);
  if (!w) return <p className="bw-note" data-bill-watch="missing">The bill watch has no record for this state yet.</p>;
  const bills = w.new_bills;
  const status = readingStatus(w.verdict, w.checked);
  return (
    <section className="bw" aria-label={`Bill watch for ${w.name}`} data-bill-watch={w.verdict === "read" ? "read" : "hand"}>
      <p className="bw-head">{watchHeading(w)}</p>
      {status.note && <p data-watch-status={status.kind} className="bw-note">
        {status.kind === "unavailable" && w.checked && <>Attempted {longDate(w.checked)}. </>}
        {status.note}
      </p>}
      {w.verdict === "read" && <p className="bw-note" data-bill-source={w.source === "official" || !w.source ? "official" : "third party"}>{sourceLine(w)}</p>}
      {w.cross_check && (
        <details className="bw-note" data-cross-check={w.cross_check.notes_total}>
          <summary>Checked against {w.cross_check.source} on {longDate(w.cross_check.checked)}: {w.cross_check.notes_total === 0 ? "no disagreement" : w.cross_check.notes_total === 1 ? "one disagreement" : `${w.cross_check.notes_total} disagreements`}</summary>
          <ul>{w.cross_check.notes.filter((n): n is string => !!n).map((n, i) => <li key={i}>{n}</li>)}</ul>
          <p>The two are shown side by side and never merged.</p>
        </details>
      )}
      {w.verdict === "read" && w.ended_count > 0 && <p className="bw-note">Housing bills of this session with a final action (enacted, vetoed or did not pass) are kept in the watch file, not listed here.</p>}
      {bills.length > 0 && (
        <details className="bw-list" open={open}>
          <summary>Show the {bills.length === 1 ? "bill" : "bills"} not reviewed by Glassbox</summary>
          <p className="bw-note">Bills are listed by a written keyword and subject rule. Each one's printed text is mapped to levers by the same written rules as a bill you paste in; Glassbox has not reviewed their reach and clauses.</p>
          <ul>{bills.map((b, i) => <WatchedRow key={b.official_url} b={b} f={f} geo={geo} areaName={areaName} i={i} published={published} />)}</ul>
        </details>
      )}
    </section>
  );
}

export function EncodedBillStatus({ watch, state, bill }: { watch: BillWatchFile | null; state: string; bill: string }) {
  const e = encodedLine(watch, state, bill);
  if (!e) return null;
  return (
    <p className="bw-encoded" data-encoded-status={bill}>
      <span className="ws-badge ws-badge-official" data-reviewed="1">{REVIEWED_LABEL}</span> {e.line}
      {e.pn && <strong className="bw-pn" data-new-pn={bill}> {e.pn}</strong>}
    </p>
  );
}
