/**
 * The workspace timeline (docs/GLASSBOX-DASHBOARD-SPEC.md Section 3): permit history by building type (stacked bars), the
 * current-law path with its 80% band ("if nothing changes") and, with a bill chosen, the line with the bill and its own
 * 80% band, read from the runs' yearly fields (D-318: the line's range comes from per-draw differences, never from
 * stacked medians); the gap between the two medians is shaded. Where an area and economy have no yearly field
 * (counties and districts under an expansion or downturn) the five-year figures stand in a labelled box over the forecast
 * years. Zoom by the range buttons or by dragging across the chart; hover a year for its figures and source. A table of
 * the same numbers follows for keyboard and screen-reader use. SVG only; look in theme/workspace.css.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { formatCount } from "../../../lib/stats.ts";
import { citeSource, series, triple, yearTotal, type ForecastSeries, type HistorySeries, type WorkspaceFile } from "../../../lib/workspace.ts";
import { UNCERTAIN_REACH } from "../../../lib/scope.ts";
import type { Reach } from "../../../lib/results.ts";

const TYPE_CLASS: Record<string, string> = { "1": "ws-t1", "2-4": "ws-t24", "5+": "ws-t5" };
const H = 360, PAD = { l: 64, r: 16, t: 16, b: 34 };

/** Places an overlay over the forecast years (geometry only; its look is in workspace.css). */
const placeBox = (left: number, width: number) => (node: HTMLDivElement | null) => { if (node) { node.style.left = `${left}px`; node.style.width = `${width}px`; } };

export function Timeline({ history, forecast, w, from, to, onZoom, policyLabel, typeLabels, economyNote, reach = null, uncertainWhere = null }: {
  history: HistorySeries | null; forecast: ForecastSeries | null; w: WorkspaceFile; from: number; to: number;
  onZoom: (from: number, to: number) => void; policyLabel: string | null; typeLabels: Record<string, string>; economyNote: string | null;
  /** "uncertain": the bill's reading leaves this place out (a question for counsel), so no added figure is shown as settled. */
  reach?: Reach; uncertainWhere?: string | null;
}) {
  const unsure = reach === "uncertain";
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(900);
  const [hover, setHover] = useState<number | null>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(260, Math.round(e!.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const cur = series(forecast?.currentByYear ?? null);
  const add = unsure ? null : series(forecast?.addedByYear ?? null);
  const pol = series(forecast?.withPolicyByYear ?? null);
  const fy = forecast?.years ?? [];
  const lastHist = history ? history.years[history.years.length - 1]! : 2025;
  const ymax = useMemo(() => {
    let m = 1;
    if (history) history.years.forEach((y, i) => { if (y >= from && y <= to) m = Math.max(m, yearTotal(history, i) ?? 0); });
    fy.forEach((y, i) => { if (y >= from && y <= to) { if (cur) m = Math.max(m, cur[i]![2]); if (pol) m = Math.max(m, pol[i]![2]); } });
    return niceMax(m);
  }, [history, cur, pol, fy, from, to]);

  const iw = width - PAD.l - PAD.r, ih = H - PAD.t - PAD.b;
  const x = (yr: number) => PAD.l + ((yr - (from - 0.5)) / (to - from + 1)) * iw;
  const y = (v: number) => PAD.t + ih - (v / ymax) * ih;
  const bw = Math.max(1, (iw / (to - from + 1)) * 0.72);
  const yearAt = (px: number) => Math.round(from - 0.5 + ((px - PAD.l) / iw) * (to - from + 1));
  const ticks = yTicks(ymax);
  const xt = xTicks(from, to);
  const inRange = (yr: number) => yr >= from && yr <= to;

  const band = cur ? fy.map((yr, i) => [yr, cur[i]!] as const).filter(([yr]) => inRange(yr)) : [];
  const bandPath = band.length ? `M${band.map(([yr, q]) => `${x(yr)},${y(q[2])}`).join("L")}L${[...band].reverse().map(([yr, q]) => `${x(yr)},${y(q[0])}`).join("L")}Z` : "";
  const medPath = band.length ? `M${band.map(([yr, q]) => `${x(yr)},${y(q[1])}`).join("L")}` : "";
  // The line with the bill: its own band and median (D-318); the gap between the two medians is shaded, never stacked.
  const polPts = pol ? fy.map((yr, i) => [yr, pol[i]!] as const).filter(([yr]) => inRange(yr)) : [];
  const polBand = polPts.length ? `M${polPts.map(([yr, q]) => `${x(yr)},${y(q[2])}`).join("L")}L${[...polPts].reverse().map(([yr, q]) => `${x(yr)},${y(q[0])}`).join("L")}Z` : "";
  const polPath = polPts.length ? `M${polPts.map(([yr, q]) => `${x(yr)},${y(q[1])}`).join("L")}` : "";
  const gapPts = cur && pol ? fy.map((yr, i) => [yr, cur[i]![1], pol[i]![1]] as const).filter(([yr]) => inRange(yr)) : [];
  const gapPath = gapPts.length ? `M${gapPts.map(([yr, , p]) => `${x(yr)},${y(p)}`).join("L")}L${[...gapPts].reverse().map(([yr, m]) => `${x(yr)},${y(m)}`).join("L")}Z` : "";

  const tipYear = hover;
  const hi = history && tipYear !== null ? history.years.indexOf(tipYear) : -1;
  const fi = tipYear !== null ? fy.indexOf(tipYear) : -1;

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const yr = Math.min(to, Math.max(from, yearAt(e.clientX - r.left)));
    setHover(yr);
    if (drag) setDrag([drag[0], yr]);
  };
  const onUp = () => {
    if (drag && Math.abs(drag[1] - drag[0]) >= 3) onZoom(Math.min(...drag), Math.max(...drag));
    setDrag(null);
  };

  const presets: [string, number, number][] = [["1990 to 2031", 1990, fy[fy.length - 1] ?? 2031], ["2010 to 2031", 2010, fy[fy.length - 1] ?? 2031], ["2020 to 2031", 2020, fy[fy.length - 1] ?? 2031]];
  return (
    <div className="ws-timeline" ref={box}>
      <div className="ws-timeline-bar">
        <div className="ws-legend" aria-hidden="true">
          {Object.entries(typeLabels).map(([t, l]) => <span key={t}><i className={`ws-swatch ${TYPE_CLASS[t]}`} />{l}</span>)}
          <span><i className="ws-swatch ws-band-sw" />If nothing changes (80% range, median)</span>
          {policyLabel && pol && <span><i className="ws-swatch ws-pol-sw" />With {policyLabel} (80% range, median)</span>}
          {policyLabel && pol && <span><i className="ws-swatch ws-add-sw" />Gap between the medians: added homes</span>}
        </div>
        <div className="ws-zoom" role="group" aria-label="Zoom the timeline">
          {presets.map(([l, a, b]) => <button key={l} type="button" aria-pressed={from === a && to === b} onClick={() => onZoom(a, b)}>{l}</button>)}
        </div>
      </div>
      <svg width={width} height={H} className="ws-chart" role="img"
        aria-label={`Homes permitted per year, ${from} to ${to}: permit history by building type and, for ${fy[0]} to ${fy[fy.length - 1]}, ${cur ? "the current-law path" : "the five-year current-law total"}${policyLabel ? (pol ? ` and the path with ${policyLabel}` : ` and the five-year added homes under ${policyLabel}`) : ""}. Drag across the chart, or use the range buttons above it, to zoom. The numbers are in the table below.`}
        onPointerMove={onMove} onPointerLeave={() => { setHover(null); setDrag(null); }}
        onPointerDown={(e) => { const r = e.currentTarget.getBoundingClientRect(); const yr = yearAt(e.clientX - r.left); setDrag([yr, yr]); }}
        onPointerUp={onUp} onDoubleClick={() => onZoom(presets[0]![1], presets[0]![2])}>
        {ticks.map((t) => <g key={t}><line className="ws-grid" x1={PAD.l} x2={width - PAD.r} y1={y(t)} y2={y(t)} /><text className="ws-axis" x={PAD.l - 8} y={y(t) + 4} textAnchor="end">{formatCount(t)}</text></g>)}
        {xt.map((t) => <text key={t} className="ws-axis" x={x(t)} y={H - 10} textAnchor="middle">{t}</text>)}
        {history && history.years.map((yr, i) => {
          if (!inRange(yr)) return null;
          let acc = 0;
          return <g key={yr}>{Object.keys(typeLabels).map((t) => {
            const v = history.byType[t]?.[i];
            if (v === null || v === undefined) return null;
            const r = <rect key={t} className={TYPE_CLASS[t]} x={x(yr) - bw / 2} width={bw} y={y(acc + v)} height={Math.max(0, y(acc) - y(acc + v))} />;
            acc += v;
            return r;
          })}</g>;
        })}
        {inRange(lastHist + 1) && lastHist + 1 < (fy[0] ?? 0) && <rect className="ws-gap" x={x(lastHist + 1) - bw / 2} width={bw} y={PAD.t} height={ih} />}
        {bandPath && <path className="ws-band" d={bandPath} />}
        {polBand && <path className="ws-polband" d={polBand} />}
        {gapPath && <path className="ws-add" d={gapPath} />}
        {medPath && <path className="ws-median" d={medPath} />}
        {polPath && <path className="ws-polline" d={polPath} />}
        {fy.length > 0 && inRange(fy[0]!) && <line className="ws-now" x1={x(fy[0]!) - (bw / 2 + 3)} x2={x(fy[0]!) - (bw / 2 + 3)} y1={PAD.t} y2={PAD.t + ih} />}
        {drag && <rect className="ws-brush" x={Math.min(x(drag[0]), x(drag[1])) - bw / 2} width={Math.abs(x(drag[1]) - x(drag[0])) + bw} y={PAD.t} height={ih} />}
        {tipYear !== null && <line className="ws-hover" x1={x(tipYear)} x2={x(tipYear)} y1={PAD.t} y2={PAD.t + ih} />}
      </svg>
      {(!cur || (policyLabel && !pol)) && fy.some(inRange) && (() => {
        const a = Math.max(from, fy[0]!), b = Math.min(to, fy[fy.length - 1]!);
        const five = triple(forecast?.currentFive ?? null), added = triple(forecast?.addedFive ?? null);
        return (
          <div className={`ws-fivebox${cur ? " ws-fivebox-top" : ""}`} ref={placeBox(x(a) - bw / 2, x(b) - x(a) + bw)}>
            <strong>{fy[0]} to {fy[fy.length - 1]}, five-year totals</strong>
            <small>{economyNote ?? "Year by year: the runs report five-year totals only here."}</small>
            {!cur && <span>If nothing changes: {five ? `${formatCount(five[1])} (80% range ${formatCount(five[0])} to ${formatCount(five[2])})` : "no figure in the runs"}</span>}
            {policyLabel && <span>Added under {policyLabel}: {forecast?.notAvailable ? forecast.notAvailable : unsure ? `${UNCERTAIN_REACH} (a question for counsel)` : forecast?.reached === false ? "0 (not reached)" : added ? `${formatCount(added[1])} (${formatCount(added[0])} to ${formatCount(added[2])})` : "no figure in the runs"}</span>}
          </div>
        );
      })()}
      {!cur && fy.some(inRange) && <p className="ws-note ws-chart-note">{economyNote ?? "Year by year: the runs report five-year totals only for this area (they are in the box)."}</p>}
      {tipYear !== null && (
        <div className="ws-tip" role="status">
          <strong>{tipYear}</strong>
          {hi >= 0 && history ? <>
            {Object.entries(typeLabels).map(([t, l]) => <span key={t}>{l}: {fmt(history.byType[t]?.[hi])}</span>)}
            <span>All types: {fmt(yearTotal(history, hi))}</span>
            {history.unplaced && history.unplaced[hi]! > 0 && <span>Homes in this district's counties that could not be placed: {formatCount(history.unplaced[hi]!)}</span>}
            <small>{history.source(tipYear)}</small>
          </> : null}
          {hi < 0 && fi < 0 && <span>No figure: the runs simulate {tipYear} but do not report it.</span>}
          {fi >= 0 && cur && <>
            <span>If nothing changes: median {formatCount(cur[fi]![1])}, 80% range {formatCount(cur[fi]![0])} to {formatCount(cur[fi]![2])}</span>
            <small>{citeSource(w, forecast!.currentByYear)}/{fi}</small>
          </>}
          {fi >= 0 && pol && <>
            <span>With {policyLabel}: median {formatCount(pol[fi]![1])}, 80% range {formatCount(pol[fi]![0])} to {formatCount(pol[fi]![2])}</span>
            <small>{citeSource(w, forecast!.withPolicyByYear)}/{fi}</small>
          </>}
          {fi >= 0 && add && <>
            <span>Added homes: median {formatCount(add[fi]![1])}, 80% range {formatCount(add[fi]![0])} to {formatCount(add[fi]![2])}</span>
            <small>{citeSource(w, forecast!.addedByYear)}/{fi}. Ranges from the simulated futures, draw by draw; medians do not add.</small>
          </>}
          {fi >= 0 && policyLabel && unsure && <span>{policyLabel}: {UNCERTAIN_REACH}. Glassbox reads the bill as not reaching {uncertainWhere ?? "this place"}; whether it does is a question for counsel.</span>}
          {fi >= 0 && policyLabel && !unsure && !forecast?.notAvailable && forecast?.reached === false && <span>{policyLabel} does not reach this district: 0 added homes.</span>}
          {fi >= 0 && !cur && <span>Year by year: the runs report five-year totals only here.</span>}
        </div>
      )}
      <details className="ws-table">
        <summary>Show the numbers as a table</summary>
        <table>
          <caption>Homes permitted per year by building type, and the five-year path</caption>
          <thead><tr><th scope="col">Year</th>{Object.values(typeLabels).map((l) => <th key={l} scope="col">{l}</th>)}<th scope="col">If nothing changes (P10, P50, P90)</th>{policyLabel && <th scope="col">With {policyLabel} (P10, P50, P90)</th>}{policyLabel && <th scope="col">Added homes (P10, P50, P90)</th>}</tr></thead>
          <tbody>
            {history?.years.filter(inRange).map((yr) => { const i = history.years.indexOf(yr); return <tr key={yr}><th scope="row">{yr}</th>{Object.keys(typeLabels).map((t) => <td key={t}>{fmt(history.byType[t]?.[i])}</td>)}<td>not applicable</td>{policyLabel && <td>not applicable</td>}{policyLabel && <td>not applicable</td>}</tr>; })}
            {fy.filter(inRange).map((yr) => { const i = fy.indexOf(yr); return <tr key={yr}><th scope="row">{yr}</th>{Object.keys(typeLabels).map((t) => <td key={t}>not applicable</td>)}<td>{cur ? cur[i]!.map(formatCount).join(", ") : "no figure"}</td>{policyLabel && <td>{pol ? pol[i]!.map(formatCount).join(", ") : "no figure"}</td>}{policyLabel && <td>{unsure ? UNCERTAIN_REACH : add ? add[i]!.map(formatCount).join(", ") : "no figure"}</td>}</tr>; })}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function fmt(v: number | null | undefined): string {
  return v === null || v === undefined ? "no figure" : formatCount(v);
}
function niceMax(m: number): number {
  const p = 10 ** Math.floor(Math.log10(m));
  for (const k of [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (k * p >= m * 1.05) return k * p;
  return 10 * p;
}
function yTicks(max: number): number[] {
  const s = [1, 2, 2.5, 5, 10].map((k) => k * 10 ** Math.floor(Math.log10(max / 4))).find((k) => max / k <= 5) ?? max / 4;
  const out = [];
  for (let v = 0; v <= max + 1e-9; v += s) out.push(Math.round(v));
  return out;
}
function xTicks(from: number, to: number): number[] {
  const span = to - from;
  const step = span > 30 ? 5 : span > 12 ? 2 : 1;
  const out = [];
  for (let v = Math.ceil(from / step) * step; v <= to; v += step) out.push(v);
  return out;
}
