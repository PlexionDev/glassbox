/**
 * Results charts (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.4; Phase F): small SVG charts that draw stored figures only.
 *   - BandChart: lines by year, each with its own 80% band (fan chart; policy against the current path);
 *   - RangeRows: one row per item, its 80% range as a bar and its median as a mark, on one scale (economies, building
 *     types, two policies side by side, accuracy rows with the actual outcome as a second mark, coloured by the
 *     published inside flag when the row passes one: lib/chartMarks.ts);
 *   - Tornado: the precomputed sensitivity panel, each assumption's median at the low and high end of its range.
 * Every chart is followed by, or labelled with, its numbers for screen readers. D-429: every chart draws a zero line
 * (the scale reaches below zero when a range does) and shows its source on the card, under the chart (ChartSource).
 * Geometry only; look in theme/workspace.css.
 */
import { insideClass, scaleFloor, sourceShort } from "../../../lib/chartMarks.ts";
import { formatCount } from "../../../lib/stats.ts";
import { namedCodes } from "../../../lib/plain.ts";

type Q = [number, number, number];
const W = 560;

export function BandChart({ title, years, lines }: { title: string; years: number[]; lines: { label: string; q: Q[]; cls: string; src: string }[] }) {
  const H = 200, P = { l: 56, r: 12, t: 12, b: 26 };
  const max = Math.max(1, ...lines.flatMap((l) => l.q.map((t) => t[2])));
  const nice = niceMax(max);
  const floor = scaleFloor(Math.min(0, ...lines.flatMap((l) => l.q.map((t) => t[0]))));
  const x = (i: number) => P.l + (years.length === 1 ? 0.5 : i / (years.length - 1)) * (W - P.l - P.r);
  const y = (v: number) => P.t + (H - P.t - P.b) * (1 - (v - floor) / (nice - floor));
  return (
    <figure className="ws-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. ${lines.map((l) => `${l.label}: ${years.map((yr, i) => `${yr} median ${formatCount(l.q[i]![1])}, 80% range ${formatCount(l.q[i]![0])} to ${formatCount(l.q[i]![2])}`).join("; ")}`).join(". ")}`}>
        {[...(floor < 0 ? [floor] : []), 0.5 * nice, nice].map((v) => <g key={v}><line className="ws-grid-line" x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} /><text className="ws-axis" x={P.l - 6} y={y(v) + 4} textAnchor="end">{formatCount(v)}</text></g>)}
        <g data-zero="1"><line className="ws-zero-line" x1={P.l} x2={W - P.r} y1={y(0)} y2={y(0)} /><text className="ws-axis" x={P.l - 6} y={y(0) + 4} textAnchor="end">0</text></g>
        {years.map((yr, i) => <text key={yr} className="ws-axis" x={x(i)} y={H - 8} textAnchor="middle">{yr}</text>)}
        {lines.map((l) => (
          <g key={l.label} className={l.cls}>
            <path className="ws-chart-band" d={`M${l.q.map((t, i) => `${x(i)},${y(t[2])}`).join("L")}L${[...l.q].map((t, i) => [t, i] as const).reverse().map(([t, i]) => `${x(i)},${y(t[0])}`).join("L")}Z`} />
            <path className="ws-chart-line" d={`M${l.q.map((t, i) => `${x(i)},${y(t[1])}`).join("L")}`} />
            {l.q.map((t, i) => <circle key={i} className="ws-chart-dot" cx={x(i)} cy={y(t[1])} r={3}><title>{`${l.label}, ${years[i]}: median ${formatCount(t[1])}, 80% range ${formatCount(t[0])} to ${formatCount(t[2])}. ${l.src}`}</title></circle>)}
          </g>
        ))}
      </svg>
      <figcaption className="ws-legend">{lines.map((l) => <span key={l.label} className={`ws-legend-item ${l.cls}`}><span className="ws-legend-sw" aria-hidden="true" />{l.label}</span>)}</figcaption>
      <ChartSource srcs={lines.map((l) => l.src)} />
    </figure>
  );
}

export interface RangeRow { label: string; q: Q | null; note?: string; mark?: number | null; markLabel?: string; cls?: string; src?: string; highlight?: boolean;
  /** Accuracy rows: the published flag for whether the actual outcome fell inside the 80% range (null: not published). When given, it sets the mark's colour class, so a mark is never drawn as outside when the record says inside. */
  inside?: boolean | null }

export function RangeRows({ title, rows, ownScale = false }: { title: string; rows: RangeRow[]; ownScale?: boolean }) {
  const max = niceMax(Math.max(1, ...rows.flatMap((r) => [r.q?.[2] ?? 0, r.mark ?? 0])));
  const low = scaleFloor(Math.min(0, ...rows.flatMap((r) => [r.q?.[0] ?? 0, r.mark ?? 0])));
  return (
    <div className="ws-rows-wrap">
    <div className="ws-rows" role="table" aria-label={title}>
      {!ownScale && <div role="row" className="ws-row ws-row-axis" aria-hidden="true"><span className="ws-row-label" /><span className="ws-row-bar ws-row-ticks"><span>{formatCount(low)}</span><span>{formatCount(max)}</span></span><span className="ws-row-num" /></div>}
      {rows.map((r) => {
        const m = ownScale ? niceMax(Math.max(1, r.q?.[2] ?? 0, r.mark ?? 0)) : max;
        const lo = ownScale ? scaleFloor(Math.min(0, r.q?.[0] ?? 0, r.mark ?? 0)) : low;
        const sx = (v: number) => `${((v - lo) / (m - lo)) * 100}`;
        return (
          <div key={r.label} role="row" className={`ws-row ${r.inside !== undefined ? insideClass(r.inside) : r.cls ?? ""} ${r.highlight ? "ws-row-on" : ""}`} data-inside={r.inside === undefined ? undefined : String(r.inside)}>
            <span role="rowheader" className="ws-row-label">{r.label}</span>
            <span role="cell" className="ws-row-bar">
              {r.q ? (
                <svg viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">
                  <line className="ws-zero-line" data-zero="1" x1={sx(0)} x2={sx(0)} y1={0} y2={12} vectorEffect="non-scaling-stroke" />
                  <rect className="ws-row-range" x={sx(r.q[0])} width={`${Math.max(0.5, Number(sx(r.q[2])) - Number(sx(r.q[0])))}`} y={3} height={6} />
                  <rect className="ws-row-med" x={sx(r.q[1])} width={0.8} y={1} height={10} />
                  {r.mark !== undefined && r.mark !== null && <rect className="ws-row-mark" x={sx(r.mark)} width={1.2} y={0} height={12} />}
                </svg>
              ) : null}
            </span>
            <span role="cell" className="ws-row-num" title={namedCodes(r.src)}>
              {r.q ? <><strong>{formatCount(r.q[1])}</strong> ({formatCount(r.q[0])} to {formatCount(r.q[2])})</> : <span className="ws-na">{r.note ?? "no figure in the runs"}</span>}
              {r.mark !== undefined && r.mark !== null && <> · {r.markLabel ?? "actual"} <strong>{formatCount(r.mark)}</strong></>}
            </span>
          </div>
        );
      })}
    </div>
    <p className="ws-note ws-zero-note">{ownScale ? "Each row has its own scale, starting at zero" : `One scale for every row, from ${formatCount(low)} to ${formatCount(max)}`}; the thin dark line marks zero.</p>
    <ChartSource srcs={rows.map((r) => r.src)} />
    </div>
  );
}

export function Tornado({ title, median, rows, src }: { title: string; median: number | null; rows: { label: string; low: number; high: number; evidence: string }[]; src?: string }) {
  const max = niceMax(Math.max(1, ...rows.flatMap((r) => [r.low, r.high]), median ?? 0));
  const floor = scaleFloor(Math.min(0, ...rows.flatMap((r) => [r.low, r.high])));
  const sx = (v: number) => ((v - floor) / (max - floor)) * 100;
  return (
    <div className="ws-rows-wrap">
    <div className="ws-rows" role="table" aria-label={title}>
      {rows.map((r) => (
        <div key={r.label} role="row" className="ws-row">
          <span role="rowheader" className="ws-row-label">{r.label} <small className="ws-range">({r.evidence})</small></span>
          <span role="cell" className="ws-row-bar">
            <svg viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true">
              <line className="ws-zero-line" data-zero="1" x1={sx(0)} x2={sx(0)} y1={0} y2={12} vectorEffect="non-scaling-stroke" />
              <rect className="ws-row-range" x={Math.min(sx(r.low), sx(r.high))} width={Math.max(0.5, Math.abs(sx(r.high) - sx(r.low)))} y={3} height={6} />
              {median !== null && <rect className="ws-row-med" x={sx(median)} width={0.8} y={0} height={12} />}
            </svg>
          </span>
          <span role="cell" className="ws-row-num">low end {formatCount(r.low)} · high end {formatCount(r.high)}</span>
        </div>
      ))}
    </div>
    <p className="ws-note ws-zero-note">One scale for every row, from {formatCount(floor)} to {formatCount(max)}; the thin dark line marks zero.</p>
    <ChartSource srcs={[src]} />
    </div>
  );
}

export function ChartSource({ srcs }: { srcs: (string | null | undefined)[] }) {
  const all = [...new Set(srcs.filter((x): x is string => !!x))];
  if (!all.length) return null;
  const short = [...new Set(all.map(sourceShort))];
  return <p className="ws-chart-src" data-chart-source="1" title={namedCodes(all.join("; "))}>Source: {short.join("; ")}.</p>;
}

export function niceMax(v: number): number {
  const p = 10 ** Math.floor(Math.log10(Math.max(1, v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}
