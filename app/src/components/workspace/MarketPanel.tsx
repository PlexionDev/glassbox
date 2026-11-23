/**
 * "If the market turns" (D-359), the card beside the economy choice: (1) the chosen bill's five-year added homes and the
 * current-law path under typical, expansion and downturn economies side by side, from the stored runs, with "not
 * available" where a run is not stored; (2) market conditions now: two public national signals with their dates, a
 * short history chart each, what each has historically signalled, and the caution that they are context, not a
 * forecast. The panel takes no economy setter: it can show the economy the user chose, never change it (D-169).
 * Figures read as stored (lib/market.ts); geometry only, look in theme/workspace.css.
 */
import { ECONOMY_LABEL } from "../../../lib/answers.ts";
import { periodLabel, periodYear, readout, samplingError, segments, valueText, type MarketBundle, type MarketSignal, type TurnCell, type TurnRow } from "../../../lib/market.ts";
import { formatCount } from "../../../lib/stats.ts";
import { PanelSources } from "./Sources.tsx";
import { namedCodes } from "../../../lib/plain.ts";

const W = 520, H = 150, P = { l: 40, r: 10, t: 10, b: 22 };

function Cell({ c, what }: { c: TurnCell | null; what: string }) {
  if (!c) return <span className="ws-na">choose a bill</span>;
  if (!c.q) return <span className="ws-na" data-reach={c.uncertain ? "uncertain" : undefined}>{c.why}</span>;
  if (c.zero) return <span className="ws-fig" title={namedCodes(`${what}: ${c.src}`)} data-src={c.src}>0 homes (the bill does not reach this district)</span>;
  return <span className="ws-fig" title={namedCodes(`${what}: ${c.src}`)} data-src={c.src}><strong>{formatCount(c.q[1])}</strong> homes ({formatCount(c.q[0])} to {formatCount(c.q[2])})</span>;
}

export function SideBySide({ rows, policyLabel, area, period }: { rows: TurnRow[]; policyLabel: string | null; area: string; period: string }) {
  return (
    <table className="ws-turn-table">
      <caption>{area}, five years ({period}): the median with its 80% range under each economy. The economy you chose is marked.</caption>
      <thead><tr><th scope="col">Economy</th><th scope="col">Current-law path</th><th scope="col">{policyLabel ? `Added homes under ${policyLabel}` : "Added homes under a bill"}</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.economy} className={r.chosen ? "ws-turn-on" : ""} data-economy={r.economy} aria-current={r.chosen ? "true" : undefined}>
            <th scope="row">{ECONOMY_LABEL[r.economy]}{r.chosen ? " (chosen)" : ""}</th>
            <td><Cell c={r.current} what={`current-law path, ${r.economy}`} /></td>
            <td><Cell c={r.added} what={`added homes, ${r.economy}`} />{r.note && <span className="ws-turn-note" data-note="same-as-typical">{r.note}</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SignalChart({ s }: { s: MarketSignal }) {
  const vals = s.history.map((h) => h[1]);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const pad = (hi - lo) * 0.05 || 1;
  const y0 = lo - (lo < 0 ? pad : 0), y1 = hi + pad;
  const n = s.history.length;
  const x = (i: number) => P.l + (n === 1 ? 0.5 : i / (n - 1)) * (W - P.l - P.r);
  const y = (v: number) => P.t + (H - P.t - P.b) * (1 - (v - y0) / (y1 - y0));
  const first = periodYear(s.history[0]![0]), last = periodYear(s.history[n - 1]![0]);
  const ticks = [first, ...[2000, 2010, 2020].filter((t) => t > first + 3 && t < last - 3), last];
  const at = (yr: number) => s.history.findIndex((h) => periodYear(h[0]) === yr);
  const b0 = at(2006), b1 = s.history.map((h) => periodYear(h[0])).lastIndexOf(2007);
  const segs = segments(s);
  const breaks = s.breaks ?? [];
  const breakWords = breaks.length ? ` The survey question changed at ${breaks.map((b) => periodLabel(b.period)).join(" and ")}; each question is drawn as its own segment.` : "";
  const label = `${s.title}, ${periodLabel(s.history[0]![0])} to ${periodLabel(s.history[n - 1]![0])}, ${s.unit}. Latest ${readout(s)}. Lowest ${valueText(Math.min(...vals))}, highest ${valueText(Math.max(...vals))}. The shaded years are 2006 to 2007, the years the caution below names.${breakWords}`;
  return (
    <figure className="ws-chart ws-signal-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {b0 >= 0 && b1 >= b0 && <rect className="ws-signal-band" x={x(b0)} width={Math.max(1, x(b1) - x(b0))} y={P.t} height={H - P.t - P.b} />}
        {[y0 < 0 ? lo : null, 0, hi].filter((v): v is number => v !== null).map((v) => (
          <g key={v}><line className={v === 0 ? "ws-signal-zero" : "ws-grid-line"} x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} /><text className="ws-axis" x={P.l - 5} y={y(v) + 4} textAnchor="end">{valueText(v)}</text></g>
        ))}
        {ticks.map((t) => { const i = at(t); return i < 0 ? null : <text key={t} className="ws-axis" x={x(i)} y={H - 6} textAnchor={t === first ? "start" : t === last ? "end" : "middle"}>{t}</text>; })}
        {segs.map((g) => <path key={g.from} className="ws-signal-line" data-segment={g.points[0]![0]} d={`M${g.points.map((h, k) => `${x(g.from + k).toFixed(1)},${y(h[1]).toFixed(1)}`).join("L")}`} />)}
        {breaks.map((b, k) => { const i = s.history.findIndex((h) => h[0] === b.period); return i < 0 ? null : (
          <g key={b.period} data-break={b.period}><line className="ws-signal-break" x1={x(i - 0.5)} x2={x(i - 0.5)} y1={P.t} y2={H - P.b} /><text className="ws-axis" x={x(i - 0.5) + 3} y={P.t + 9 + 11 * (k % 2)}>{`new question ${b.period.slice(0, 4)}`}</text></g>); })}
        <circle className="ws-signal-dot" cx={x(n - 1)} cy={y(vals[n - 1]!)} r={3.5}><title>{readout(s)}</title></circle>
      </svg>
      <figcaption className="ws-note">Shaded: 2006 to 2007, the years the caution below names.{breaks.length ? ` Dashed lines: the survey question changed at ${breaks.map((b) => periodLabel(b.period)).join(" and ")}, and the line breaks there.` : ""} {s.series_note}</figcaption>
    </figure>
  );
}

export function MarketNow({ m }: { m: MarketBundle }) {
  const groups = [
    { id: "a", title: "Bank lending standards (Federal Reserve, Senior Loan Officer Opinion Survey)" },
    { id: "b", title: "New homes for sale (Census, New Residential Sales)" },
  ];
  return (
    <div className="ws-market-now">
      <p className="ws-sub">{m.about}</p>
      <div className="ws-signal-grid">
        {groups.map((g) => (
          <section key={g.id} className="ws-signal-group" aria-label={g.title}>
            <h4 className="ws-h4">{g.title}</h4>
            {m.signals.filter((s) => s.group === g.id).map((s) => {
              const src = m.sources[s.source]!;
              const where = `bundles/market.json#/signals/${m.signals.indexOf(s)}/latest`;
              return (
                <div key={s.id} className="ws-signal" data-signal={s.id}>
                  <p className="ws-signal-title">{s.title}</p>
                  <p className="ws-signal-now"><span className="ws-fig" title={namedCodes(`${s.unit_long}: ${where}`)} data-src={where}><strong>{valueText(s.latest.value)}</strong> {s.unit}</span>, {periodLabel(s.latest.period)} <span className="ws-note">({src.publisher}, as published{src.raw_file.accessed ? `; read ${src.raw_file.accessed}` : ""})</span></p>
                  <p className="ws-note ws-signal-error" data-sampling-error={s.source}>{samplingError(s.source)}</p>
                  <SignalChart s={s} />
                  <p className="ws-signal-meaning"><strong>What it has moved with:</strong> {s.meaning}</p>
                </div>
              );
            })}
          </section>
        ))}
      </div>
      <p className="ws-caveat ws-market-caution" data-caution="market"><strong>Caution.</strong> {m.caution}</p>
      {m.not_shown.length > 0 && <ul className="ws-note">{m.not_shown.map((x) => <li key={x.name}>Not shown: {x.name} ({x.reason}).</li>)}</ul>}
      <p className="ws-note">{Object.values(m.sources).map((s) => s.attribution).join(" ")} {m.not_shown_rule}</p>
    </div>
  );
}

export function MarketPanel({ rows, policyLabel, area, period, market, marketError, yours, chosenLabel }: {
  rows: TurnRow[]; policyLabel: string | null; area: string; period: string; market: MarketBundle | null; marketError: string | null; yours: boolean; chosenLabel: string;
}) {
  return (
    <>
      <h3 className="ws-h3">Side by side under each economy</h3>
      <p className="ws-note">You chose the {chosenLabel.toLowerCase()} economy above. Each row reads a stored run for that economy; Glassbox compares policies under an economy you choose and does not forecast which one comes.{yours ? " These are the official figures; your assumptions are in the results below." : ""}</p>
      <SideBySide rows={rows} policyLabel={policyLabel} area={area} period={period} />
      <h3 className="ws-h3">Market conditions now</h3>
      {market ? <MarketNow m={market} /> : <p className="ws-na">Market conditions: {marketError ? `the file could not be read (${marketError})` : "loading"}.</p>}
      <PanelSources panel="market" lines={[
        `Side by side: ${[...new Set(rows.flatMap((r) => [r.current.src, r.added?.src ?? ""]).filter(Boolean))].join("; ")}`,
        market ? `Signals: bundles/market.json, built by ${market._bundle.built_by} from ${Object.values(market._bundle.extracts).map((e) => `${e.path} (SHA-256 ${e.sha256})`).join(" and ")}` : null,
        ...(market ? Object.entries(market.sources).map(([id, s]) => `${id}: ${s.name}; ${s.url}; file SHA-256 ${s.raw_file.sha256}; licence: ${s.licence}; terms ${s.terms_url}`) : []),
        market ? `Series: ${market.signals.map((s) => `${s.id} ${s.series_codes.join(", ") || "months' supply, seasonally adjusted"} (from ${periodLabel(s.first)})`).join("; ")}` : null,
      ]} codes={["D-169", "D-359", ...(rows.some((r) => r.note) ? ["D-173"] : [])]} />
    </>
  );
}
