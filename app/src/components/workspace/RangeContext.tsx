/**
 * What sits beside a range so it is not read as a hard bound (D-360): the project's own lower estimates for missing
 * middle, as figures, and how often 80% ranges held the outcome in back-tests whose windows ran into a bust. Every figure
 * comes from app/public/bundles/display_figures.json (lib/displayFigures.ts), checked by the Rules Gate's number check,
 * and carries its source on hover.
 */
import type { LowerEstimate } from "../../../lib/displayFigures.ts";

export function LowerEstimates({ rows, range }: { rows: LowerEstimate[] | null; range: string | null }) {
  if (!rows?.length) return null;
  return (
    <div className="ws-lower" data-lower="missing-middle">
      <p className="ws-sub"><strong>Lower estimates the project also reports</strong> (statewide, beside the 80% range{range ? ` of ${range}` : ""}). Past missing-middle results ran high; the project reads the true effect as likely lying between the published figure and the Census-basis estimate.</p>
      <dl className="ws-dl ws-dl-tight">
        {rows.map((r) => <div key={r.label}><dt>{r.label}</dt><dd><span className="ws-fig" title={r.cite} data-src={r.cite}><strong>{r.text}</strong> homes</span> <span className="ws-note">({r.note})</span></dd></div>)}
      </dl>
    </div>
  );
}

export function BustCoverage({ line, className = "ws-note" }: { line: { text: string; cites: string[] } | null; className?: string }) {
  if (!line) return null;
  return <p className={className} data-bust-coverage="1" title={line.cites.join("; ")}>{line.text}</p>;
}
