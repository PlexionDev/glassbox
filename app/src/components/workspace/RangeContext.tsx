/**
 * What sits beside a range so it is not read as a hard bound (D-360): the project's own lower estimates for missing
 * middle, as figures, and how often 80% ranges held the outcome in back-tests whose windows ran into a bust. Every figure
 * comes from app/public/bundles/display_figures.json (lib/displayFigures.ts), checked by the Rules Gate's number check,
 * and carries its source on hover.
 */
import { OTHER_TITLE } from "../../../lib/otherEstimates.ts";
import { useEffect, useState } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import { sourceShort } from "../../../lib/chartMarks.ts";
import { middleBand, parseDisplayFigures, type CensusMark, type DisplayFiguresFile, type LowerEstimate } from "../../../lib/displayFigures.ts";
import { namedCodes } from "../../../lib/plain.ts";
import { lockedAdu, type LockedAdu } from "../../../lib/resultLabels.ts";
import { HELD_OUT_GROUP, heldOutLine, parseEvidence, type EvidenceFile } from "../../../lib/evidence.ts";

let cache: Promise<DisplayFiguresFile> | null = null;
/** D-429: bundles/display_figures.json, read once per page (null while loading or if it fails: the drawing is left out). */
export function useDisplayFigures(): DisplayFiguresFile | null {
  const [f, setF] = useState<DisplayFiguresFile | null>(null);
  useEffect(() => {
    let live = true;
    cache ??= fetchReader(`${import.meta.env.BASE_URL}bundles`).json("display_figures.json").then(parseDisplayFigures);
    cache.then((x) => { if (live) setF(x); }, () => { cache = null; });
    return () => { live = false; };
  }, []);
  return f;
}

let evCache: Promise<EvidenceFile> | null = null;
/** bundles/evidence.json, read once per page, for the held-out reform line beside the ADU label and in the tested panel. */
export function useEvidenceFile(): EvidenceFile | null {
  const [f, setF] = useState<EvidenceFile | null>(null);
  useEffect(() => {
    let live = true;
    evCache ??= fetchReader(`${import.meta.env.BASE_URL}bundles`).json("evidence.json").then(parseEvidence);
    evCache.then((x) => { if (live) setF(x); }, () => { evCache = null; });
    return () => { live = false; };
  }, []);
  return f;
}

/** Where the held-out reform line's entry is on the test record page (its pooled calibration table). */
export const HELD_OUT_HREF = (base: string = import.meta.env.BASE_URL): string => `${base}scorecard/#calibration`;
/**
 * The held-out reform line (lib/evidence.ts heldOutLine), with its source on hover and a link to its entry on the test
 * record page; nothing while loading. inline (r6fix): a span, for inside the "likely high" label, where on a phone it
 * waits behind the label's "Why?" tap with the rest of the label.
 */
export function HeldOutLine({ className, inline = false }: { className?: string; inline?: boolean }) {
  const f = useEvidenceFile();
  const line = heldOutLine(f);
  if (!f || !line) return null;
  const src = `bundles/evidence.json#/calibration/groups/${f.calibration.groups.findIndex((x) => x.label === HELD_OUT_GROUP)}`;
  const body = <>{line} <a href={HELD_OUT_HREF()} data-held-out-link="1">See it on the test record</a>.</>;
  return inline
    ? <span className={className ?? "result-label-more"} data-held-out="1" data-src={src} title={src}>{body}</span>
    : <p className={className ?? "answer-line text-small"} data-held-out="1" data-src={src} title={src}>{body}</p>;
}
/**
 * r6fix (D-557; econometrician, round 6): beside the past-reform rows that read "inside the range", the record's own
 * caveat, word for word as /methods/ and the test record print it: most of them count all homes permitted, so a hit
 * mostly tests the no-reform baseline, not the reform.
 */
export function AllHomesCaveat({ className = "ws-note" }: { className?: string }) {
  const f = useEvidenceFile();
  if (!f?.calibration.important) return null;
  return <p className={className} data-all-homes-caveat="1" data-src="bundles/evidence.json#/calibration/important">{f.calibration.important}</p>;
}

let accCache: Promise<unknown> | null = null;
/** bundles/accuracy.json, read once per page, for the held-back ADU test behind the ADU "likely high" label (Paul, 2026-12-10). */
export function useLockedAdu(): LockedAdu | null {
  const [l, setL] = useState<LockedAdu | null>(null);
  useEffect(() => {
    let live = true;
    accCache ??= fetchReader(`${import.meta.env.BASE_URL}bundles`).json("accuracy.json");
    accCache.then((x) => { if (live) setL(lockedAdu(x as Parameters<typeof lockedAdu>[0])); }, () => { accCache = null; });
    return () => { live = false; };
  }, []);
  return l;
}

/**
 * D-429: a missing-middle range drawn with the Census-basis estimate as a mark and the band between that estimate and
 * the median shaded, each named in plain words under the drawing, so the 80% range is not read as the whole uncertainty.
 */
export function MiddleRange({ q, mark, src, scaleMax }: { q: [number, number, number]; mark: CensusMark | null; src?: string; scaleMax?: number }) {
  if (!mark) return null;
  const b = middleBand(q, mark, scaleMax);
  const x = (v: number) => 4 + (Math.max(0, v) / b.max) * 92;
  return (
    <figure className="ws-middle" data-middle-band="1">
      <svg viewBox="0 0 100 22" preserveAspectRatio="none" role="img" className="ws-middle-svg"
        aria-label={`Range ${formatCount(q[0])} to ${formatCount(q[2])}, median ${formatCount(q[1])}; Census-basis estimate near ${mark.text}; shaded band from ${formatCount(b.band[0])} to ${formatCount(b.band[1])}`}>
        <rect className="ws-middle-band" x={x(b.band[0])} width={Math.max(0.6, x(b.band[1]) - x(b.band[0]))} y={2} height={18} />
        <line className="ws-middle-zero" x1={x(0)} x2={x(0)} y1={1} y2={21} vectorEffect="non-scaling-stroke" />
        <rect className="ws-middle-range" x={x(q[0])} width={Math.max(0.6, x(q[2]) - x(q[0]))} y={8} height={6} />
        <rect className="ws-middle-med" x={x(q[1]) - 0.4} width={0.8} y={5} height={12} />
        <polygon className="ws-middle-mark" points={`${x(mark.value)},5 ${x(mark.value) + 1.6},11 ${x(mark.value)},17 ${x(mark.value) - 1.6},11`} />
      </svg>
      <figcaption className="ws-note">
        <span className="ws-middle-key">{b.lines.range} {b.lines.mark}</span> <span className="ws-middle-key">{b.lines.band}</span>
        {src ? <span className="ws-chart-src" title={namedCodes(`${src}; ${mark.cite}`)}> Sources: {sourceShort(src)} (range) and {sourceShort(mark.cite)} (Census-basis estimate).</span> : null}
      </figcaption>
    </figure>
  );
}

export function LowerEstimates({ rows, range, q, mark, src }: { rows: LowerEstimate[] | null; range: string | null; q?: [number, number, number] | null; mark?: CensusMark | null; src?: string }) {
  if (!rows?.length) return null;
  return (
    <div className="ws-lower" data-lower="missing-middle">
      {q && <MiddleRange q={q} mark={mark ?? null} src={src} />}
      <p className="ws-sub"><strong>{OTHER_TITLE}</strong>: lower estimates the project also reports, neither adopted (statewide, beside the range{range ? ` of ${range}` : ""}; the Census-basis estimate was worked out on the earlier model version and not rerun on the current one, and the re-tuned estimate was rerun on the current one). Past missing-middle results ran high; the project reads the true effect as likely lying between the published figure and the Census-basis estimate.</p>
      <dl className="ws-dl ws-dl-tight">
        {rows.map((r) => <div key={r.label}><dt>{r.label}</dt><dd><span className="ws-fig" title={namedCodes(r.cite)} data-src={r.cite}><strong>{r.text}</strong> homes</span> <span className="ws-note">({r.note})</span></dd></div>)}
      </dl>
    </div>
  );
}

export function BustCoverage({ line, className = "ws-note" }: { line: { text: string; cites: string[] } | null; className?: string }) {
  if (!line) return null;
  return <p className={className} data-bust-coverage="1" title={namedCodes(line.cites.join("; "))}>{line.text}</p>;
}
