/**
 * Bills not reviewed by Glassbox, one path (D-442; Paul's ruling): a bill a user pastes or loads, and a bill the watch
 * found, go through the same written rules (lib/billMapper.ts, no AI reading). The levers and settings they propose
 * apply at once, each with the quoted words behind it, and the result shows at once from the lever grid
 * (lib/ownScenario.ts), labelled "Mapped automatically from the bill text" with a line that Glassbox has not reviewed
 * the bill's reach and clauses. Every setting can be changed or dropped; after any change the label reads "Mapped
 * automatically, then adjusted by you". Clauses no rule matches are listed as not modelled. Uploaded text stays in
 * this browser (read with the File API, never sent anywhere).
 */
import { useState } from "react";
import { LEVER_GROUPS, settingText, type LeversFile } from "../../lib/levers.ts";
import { AUTO_NOTE, mapBill, mappedLabel, partsOf, type Mapping } from "../../lib/billMapper.ts";
import { baseOf, ownResult, type OwnState } from "../../lib/ownScenario.ts";
import type { Geo } from "../../lib/workspace.ts";
import { ResultBox } from "./OwnScenario.tsx";

export type Edits = Record<string, string | number | false>;
export interface MappedBill { name: string; mapping: Mapping; edits: Edits; parts: OwnState[] }

/** The mapped levers (editable), the clauses not modelled, and the result of each part, for any bill text. */
export function MappedBillView({ f, mapping, edits, onEdits, geo, areaName, onOpen, idPrefix }: {
  f: LeversFile | null; mapping: Mapping; edits: Edits; onEdits: (e: Edits) => void; geo: Geo; areaName: string; onOpen?: (s: OwnState) => void; idPrefix: string;
}) {
  const label = mappedLabel(edits);
  const parts = partsOf(mapping, edits);
  const results = f ? parts.map((p) => ({ p, r: ownResult(f, p, geo, areaName) })) : [];
  const set = (id: string, v: string | number | false) => onEdits({ ...edits, [id]: v });
  const levers = mapping.proposals.filter((p) => p.lever || p.note);
  return (
    <div className="upl-view" data-mapped-label={Object.keys(edits).length ? "adjusted" : "auto"}>
      <p className="ws-badge ws-badge-yours" data-auto-label="1">{label}</p>
      <p className="ws-note">{AUTO_NOTE} Written keyword and clause rules read {mapping.clauseCount === 1 ? "one clause" : `${mapping.clauseCount} clauses`}; each setting below shows the words it came from, and you can change or drop it.</p>
      {mapping.proposals.every((p) => !p.lever) && <p className="ws-caveat" data-no-lever="1">The written rules found no lever the model supports in this text, so no figure is shown.</p>}
      {levers.length > 0 && (
        <ul className="upl-list">
          {levers.map((p) => {
            const d = p.lever ? LEVER_GROUPS.find((x) => x.control?.lever === p.lever) : null;
            const e = edits[p.id];
            const v = e === undefined ? p.value : e;
            const id = `${idPrefix}-${p.id}`;
            return (
              <li key={p.id} className="upl-prop" data-proposal={p.rule}>
                {d ? <>
                  <label><input type="checkbox" checked={e !== false} onChange={(ev) => set(p.id, ev.target.checked ? (p.value ?? "") : false)} /> <span id={id}>{d.label}</span>: {settingText(p.lever!, v === false ? p.value : v)}</label>
                  {d.control?.kind === "choice" && e !== false && (
                    <select aria-labelledby={id} value={String(v)} onChange={(ev) => set(p.id, ev.target.value)}>
                      {d.control.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  )}
                  {d.control?.kind === "slider" && e !== false && (
                    <input type="number" aria-labelledby={id} min={d.control.min} max={d.control.max} step={d.control.step} value={Number(v)} onChange={(ev) => set(p.id, Number(ev.target.value))} />
                  )}
                </> : <span>No change needed: {p.note}</span>}
                <q className="upl-quote">{p.quote}</q>
              </li>
            );
          })}
        </ul>
      )}
      {mapping.notModelledTotal > 0 && (
        <details className="ws-table" data-not-modelled-clauses="1">
          <summary>Not modelled: {mapping.notModelledTotal === 1 ? "one clause" : `${mapping.notModelledTotal} clauses`}</summary>
          <ul className="upl-list">{mapping.notModelled.map((n, i) => <li key={i}><q className="upl-quote">{n.quote}</q> <span className="ws-note">Not modelled: {n.why}.</span></li>)}</ul>
          {mapping.notModelled.length < mapping.notModelledTotal && <p className="ws-note">The rest are in the official text.</p>}
        </details>
      )}
      {results.map(({ p, r }) => (
        <div key={p.base} className="upl-part" data-mapped-part={p.base}>
          <h4 className="ws-h4">{baseOf(p.base).label}</h4>
          <ResultBox r={r} labelOverride={r.kind === "approximate" ? `${label} (approximate)` : label}
            howOverride={r.kind === "official" ? `The settings found match the starting point (${baseOf(p.base).starts}), so this is that stored run.` : undefined} />
          {onOpen && <button type="button" className="ws-more" onClick={() => onOpen(p)} data-open-own={p.base}>Adjust these settings in Build your own scenario</button>}
        </div>
      ))}
      {results.length > 1 && <p className="ws-caveat">This bill touches more than one kind of change. Each is shown alone; combining them is under "Combine bills".</p>}
    </div>
  );
}

export function BillUpload({ f, geo, areaName, value, onChange, onOpen }: { f: LeversFile | null; geo: Geo; areaName: string; value: MappedBill | null; onChange: (m: MappedBill | null) => void; onOpen?: (s: OwnState) => void }) {
  const [text, setText] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const read = (t: string, n: string) => {
    if (!t.trim()) { onChange(null); return; }
    const mapping = mapBill(t);
    onChange({ name: n, mapping, edits: {}, parts: partsOf(mapping, {}) });
  };
  const onFile = (file: File | undefined) => {
    if (!file) return;
    if (/\.pdf$/i.test(file.name) || file.type === "application/pdf") {
      setMsg("This page reads text files only. Open the PDF, copy its text and paste it in the box; the text stays in this browser.");
      return;
    }
    setMsg(null);
    void file.text().then((t) => { setText(t); read(t, file.name.replace(/\.[^.]+$/, "")); });
  };
  return (
    <div className="upl" data-bill-upload="1">
      <p className="ws-note">Paste a bill's text or load a text file. It stays in this browser and is never sent anywhere. The same written rules used for every bill Glassbox has not reviewed map it to levers at once.</p>
      <label className="upl-field"><span>Bill text</span>
        <textarea rows={6} value={text} onChange={(e) => { setText(e.target.value); read(e.target.value, "Your bill"); }} data-upload-text="1" />
      </label>
      <div className="own-actions">
        <label className="ws-more upl-file">Load a text file<input type="file" accept=".txt,text/plain,.pdf,application/pdf" onChange={(e) => onFile(e.target.files?.[0])} /></label>
        {value && <button type="button" className="ws-more ws-reset" onClick={() => { onChange(null); setText(""); }}>Clear</button>}
      </div>
      {msg && <p role="status" className="ws-caveat">{msg}</p>}
      {value && (
        <MappedBillView f={f} mapping={value.mapping} edits={value.edits} geo={geo} areaName={areaName} onOpen={onOpen} idPrefix="upl"
          onEdits={(edits) => onChange({ ...value, edits, parts: partsOf(value.mapping, edits) })} />
      )}
    </div>
  );
}
