/** Hero answer card (docs/HERO-PROTOTYPE.md "The answer panel"): the sentence, the 80% range drawn as the card's main
 *  visual, the comparison and years, the economy, caveats, the biggest driver and the two buttons. Text from lib/hero.ts. */
import { formatCount } from "../../../lib/stats.ts";
import type { HeroAnswer } from "../../../lib/hero.ts";

/** Places the "most likely" label under the median (geometry only; its look is in hero.css). */
const atShare = (share: number) => (node: HTMLSpanElement | null) => { if (node) node.style.left = `${Math.round(share * 1000) / 10}%`; };

function RangeGraphic({ a }: { a: HeroAnswer }) {
  const { p10, p50, p90 } = a.q;
  const W = 500, x0 = 6, x1 = W - 6;
  const x = (v: number) => x0 + ((v - p10) / Math.max(1, p90 - p10)) * (x1 - x0);
  const xm = x(p50);
  return (
    <>
    <svg className="hero-range-svg" viewBox={`0 0 ${W} 34`} role="img"
      aria-label={`80% range ${formatCount(p10)} to ${formatCount(p90)} homes; most likely ${formatCount(p50)}${a.mid ? `; middle half ${formatCount(a.mid[0])} to ${formatCount(a.mid[1])}` : ""}`}>
      <g className="hero-range-draw">
        <line className="r-track" x1={x0} x2={x1} y1="16" y2="16" />
        {a.mid && <line className="r-mid" x1={x(a.mid[0])} x2={x(a.mid[1])} y1="16" y2="16" />}
        <circle className="r-end" cx={x0} cy="16" r="5" />
        <circle className="r-end" cx={x1} cy="16" r="5" />
      </g>
      <g className="hero-range-median">
        <line className="r-tick" x1={xm} x2={xm} y1="0" y2="32" />
        <circle className="r-dot" cx={xm} cy="16" r="6.5" />
      </g>
    </svg>
    <div className="hero-range-pill-row"><span className="hero-range-pill hero-range-median" ref={atShare(xm / W)}>Most likely {formatCount(p50)}</span></div>
    </>
  );
}

export function HeroPanel({ answer, shown, onHow, onFind, findLabel }: { answer: HeroAnswer | null; shown: boolean; onHow: () => void; onFind: () => void; findLabel: string }) {
  const a = answer;
  return (
    <section className="hero-panel hero-card" data-shown={shown && !!a} aria-live="polite" aria-labelledby="hero-answer">
      {a && (
        <>
          <div className="hero-panel-head">
            <p className="hero-context">{a.context}</p>
            {a.confidence && <span className={`hero-badge hero-badge-${a.confidence.split(" ")[0]!.toLowerCase()}`}>{a.confidence}</span>}
          </div>
          <h2 id="hero-answer" className="hero-sentence">
            {a.lead}<span className="hero-median">{a.median}</span>{a.tail}{a.low} and {a.high}.
          </h2>
          <p className="hero-sub">Added homes likely to be permitted, relative to current law</p>
          <div className="hero-range">
            <div className="hero-range-head">
              <span><small>80% likely range</small>{a.low}</span>
              <span>{a.high}</span>
            </div>
            <RangeGraphic a={a} />
            <p className="hero-meta">{a.compared}{a.mid ? " · darker band: middle half of the range" : ""}</p>
            <p className="hero-meta">{a.economy}</p>
          </div>
          {a.caveats.map((c) => <p key={c} className="hero-caveat">{c}</p>)}
          {a.driver && <p className="hero-driver">{a.driver}</p>}
          <div className="hero-panel-foot">
            <p className="hero-every">Every number opens to its calculation, assumptions and sources.</p>
            <div className="hero-actions">
              <button type="button" className="hero-btn hero-btn-cobalt" onClick={onHow}>How was this made?</button>
              <button type="button" className="hero-btn hero-btn-ghost" onClick={onFind} aria-label={findLabel}>Find a district</button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
