/**
 * Download a Pennsylvania bill's housing impact note, laid out as a Pennsylvania fiscal note (lib/fiscalNote.ts): a
 * Word file (.doc, a page Word opens) or plain text. Built in this browser from the committed bundles; nothing is sent.
 */
import { useEffect, useState } from "react";
import type { AnswersFile } from "../../lib/answers.ts";
import type { FiscalBundle } from "../../lib/fiscal.ts";
import { buildNote, noteHtml, noteInput, noteText, type NotesFile } from "../../lib/fiscalNote.ts";
import { fetchReader } from "../../lib/loader.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";

function save(name: string, type: string, body: string) {
  const url = URL.createObjectURL(new Blob([body], { type }));
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function FiscalNoteDownload({ policy, answers, fiscal, base = import.meta.env.BASE_URL }: { policy: string; answers: AnswersFile | null; fiscal: FiscalBundle | null; base?: string }) {
  const [notes, setNotes] = useState<NotesFile | null>(null);
  const adu = useLockedAdu();
  useEffect(() => { fetchReader(`${base}bundles/pa`).json("fiscal_notes.json").then((x) => setNotes(x as NotesFile), () => setNotes(null)); }, [base]);
  if (!notes || !answers || !notes.bills[policy]) return null;
  const input = noteInput(notes, answers, fiscal, policy, adu);
  if (!input) return null;
  const doc = buildNote(input);
  const file = `${input.bill.number.replace(/\s+/g, "")}_PN${input.bill.printers_number}_housing_impact_note`;
  return (
    <div className="fiscal-note" data-fiscal-note={policy}>
      <p className="ws-note">A housing impact note for {input.bill.number}, laid out as a Pennsylvania fiscal note (bill number, printer's number, sponsor, summary, analysis, fiscal impact, sources, preparer and date), with only the figures the model publishes, each with its label and range. It says it was prepared by Glassbox, not by a committee.</p>
      <div className="own-actions">
        <button type="button" className="ws-more" data-note-download="doc" onClick={() => save(`${file}.doc`, "application/msword", noteHtml(doc))}>Download the note (Word)</button>
        <button type="button" className="ws-more" data-note-download="txt" onClick={() => save(`${file}.txt`, "text/plain;charset=utf-8", noteText(doc))}>Download the note (plain text)</button>
      </div>
    </div>
  );
}
