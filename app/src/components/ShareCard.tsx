/**
 * The share buttons on the answer card and the district card (lane f7/handon): a one-page PDF and a PNG image of the
 * card, made in the browser from lib/handOn.ts shareCard() and lib/onePage.ts, with the same figures, label, range words,
 * bill status, district and members as the card on screen, plus the source line, run ID and a link back. Nothing is
 * sent anywhere: the files are made on this device and saved.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { diedLine } from "./hero/rulings.ts";
import { hearingBrief, reportQuery, resultLink, shareCard, shareFileName, type ShareInput } from "../../lib/handOn.ts";
import { paint, pdfBytes, pngSize } from "../../lib/onePage.ts";
import { heldOutLine } from "../../lib/evidence.ts";
import { useEvidenceFile } from "./workspace/RangeContext.tsx";

function save(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/** A bill's status line from the state's bills file, for a card that was not given one (the guided answer). */
function useBillStatus(input: { answers: ShareInput["answers"]; choice: ShareInput["choice"]; billStatus?: string | null }): string | null | undefined {
  const abbr = input.answers.state_abbr;
  const need = input.billStatus === undefined && input.choice.kind === "bill";
  const [got, setGot] = useState<{ abbr: string; bills: unknown; watch: unknown } | null>(null);
  useEffect(() => {
    if (!need || got?.abbr === abbr) return;
    let live = true;
    const r = fetchReader(`${import.meta.env.BASE_URL}bundles`);
    Promise.all([r.json(`${abbr.toLowerCase()}/bills.json`).catch(() => null), r.json("bill_watch.json").catch(() => null)])
      .then(([bills, watch]) => { if (live) setGot({ abbr, bills, watch }); });
    return () => { live = false; };
  }, [need, abbr, got?.abbr]);
  if (!need) return input.billStatus ?? null;
  return got?.abbr === abbr ? diedLine(got.bills, got.watch, abbr, input.choice.id) : undefined;
}

export function ShareCard({ input, className }: { input: Omit<ShareInput, "made" | "link"> & { link?: string }; className?: string }) {
  const [note, setNote] = useState<string | null>(null);
  const billStatus = useBillStatus(input);
  const evFile = useEvidenceFile();
  const evidence = input.evidence ?? input.track ?? heldOutLine(evFile);
  const link = resultLink(input, import.meta.env.VITE_PUBLIC_URL, window.location.origin);
  const selection = () => ({ ...input, billStatus, evidence, link, made: new Date() });
  const build = () => shareCard(selection());
  const page = build();
  if (!page) return null;
  const run = input.area?.runId ?? input.answers.runs[input.choice.run]?.run_id;
  const name = [shareFileName(input), input.economy, run?.replace(/[^A-Za-z0-9_-]/g, "")].filter(Boolean).join("-");
  const query = reportQuery(input);
  const documents = query && `${import.meta.env.BASE_URL}outputs/${query}`;
  const pending = billStatus === undefined;
  const pdf = () => {
    const p = build();
    if (!p) return;
    save(`${name}.pdf`, new Blob([pdfBytes(p) as BlobPart], { type: "application/pdf" }));
    setNote("Saved a one-page PDF of this card.");
  };
  const brief = () => {
    const p = hearingBrief(selection());
    if (!p) return;
    save(`${name}-hearing-brief.pdf`, new Blob([pdfBytes(p) as BlobPart], { type: "application/pdf" }));
    setNote("Saved a one-page hearing brief.");
  };
  const png = () => {
    const p = build();
    if (!p) return;
    if (p.brief) p.brief.type = "image";
    const { width, height } = pngSize(p);
    const cv = document.createElement("canvas");
    cv.width = width; cv.height = height;
    const ctx = cv.getContext("2d");
    if (!ctx) { setNote("This browser cannot draw the image; use the PDF instead."); return; }
    paint(ctx, p);
    cv.toBlob((b) => { if (b) { save(`${name}.png`, b); setNote("Saved an image of this card."); } else setNote("The image could not be made; use the PDF instead."); }, "image/png");
  };
  return (
    <div className={`share-card${className ? ` ${className}` : ""}`} role="group" aria-label="Share this card" data-share="card">
      <span className="share-card-label">Share this card</span>
      <button type="button" className="share-btn" disabled={pending} onClick={pdf}>One-page PDF</button>
      <button type="button" className="share-btn" disabled={pending} onClick={png}>Image (PNG)</button>
      <button type="button" className="share-btn" disabled={pending} onClick={brief}>Hearing brief (PDF)</button>
      {documents && <div className="share-reports">
        <div><a href={documents + "&doc=report"}>Full policy report</a><a href={documents + "&doc=memo"}>Staff memo</a></div>
        <span>{input.area?.name ?? input.answers.state} · {input.economy === "typical" ? "Permit history, taxes, costs and sources" : "Permit history, assumptions and sources"}</span>
      </div>}
      <span className="share-card-note" aria-live="polite">{note ?? "The hearing brief fits on one page."}</span>
    </div>
  );
}
