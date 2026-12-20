/** The front door's answer card (D-437; docs/HERO-PROTOTYPE.md "The answer panel"). Front lane (Paul, 2026-12-10: thinner
 *  and cleaner): the headline sentence, the range drawn under it, one line on what the figure is, the two buttons
 *  (Trace this estimate and Find a district, only where the map draws areas), then the simulated futures, the comparison
 *  and years, the economy, caveats, the biggest driver and More. Every figure as before; text from lib/hero.ts. */
import { OtherEstimates } from "../OtherEstimates.tsx";
import type { ReactNode } from "react";
import { formatCount } from "../../../lib/stats.ts";
import { FACT_LABELS, RANGE_CHANCE } from "../../../lib/knownFacts.ts";
import { ONE_SIGNED, type HeroAnswer } from "../../../lib/hero.ts";
import type { Choice, Economy } from "../../../lib/answers.ts";
import { Budgets, Lenses } from "./HeroMore.tsx";
import { HeroCombine } from "./HeroCombine.tsx";
import { ResultLabel } from "../ResultLabel.tsx";
import { carriesHeldOut, lawFolds } from "../ResultLabel.tsx";
import { KnownFacts } from "../KnownFacts.tsx";

/** fiscalFolder: the bundle folder of the state's public budgets, from the site index (null: none). */
export type PanelContext = { state: string; stateName: string; choice: Choice; economy: Economy; fiscalFolder?: string | null; workspaceHref?: string };

/** Lenses, separate lines and the rents and values benchmark, folded under the answer so the card stays short. */
function More({ m, ctx }: { m: HeroAnswer["more"]; ctx: PanelContext | null }) {
  return (
    <details className="hero-more">
      <summary>More on this result: {["five lenses", m.lines.length && "separate lines", m.literature && "rents and home values"].filter(Boolean).join(", ")}</summary>
      {ctx && <>
        <h3>Five lenses, {ctx.stateName}</h3>
        <Lenses state={ctx.state} scope={{ kind: "state", id: ctx.state, name: ctx.stateName }} choice={ctx.choice} />
      </>}
      {m.lines.length > 0 && <>
        <h3>Separate lines</h3>
        <ul>
          {m.lines.map((l) => <li key={l.label}><strong>{l.inHeadline ? "Part of the figure above" : "Separate line, not added above"}: {l.label}.</strong> {l.range} homes. <span className="hero-more-note">{l.note}</span></li>)}
        </ul>
      </>}
      {m.literature && <>
        <h3>Rents and home values <span className="hero-more-badge">literature benchmark</span></h3>
        <p>Not measured by Glassbox. {m.literature.text}</p>
        {m.literature.oneSigned && <p className="hero-more-note">{ONE_SIGNED}</p>}
      </>}
    </details>
  );
}

/** Places the "Middle estimate" label under the median (geometry only; its look is in hero.css). */
const atShare = (share: number) => (node: HTMLSpanElement | null) => { if (node) node.style.left = `${Math.round(share * 1000) / 10}%`; };

export function RangeGraphic({ a }: { a: Pick<HeroAnswer, "q" | "mid"> }) {
  const { p10, p50, p90 } = a.q;
  const W = 500, x0 = 6, x1 = W - 6;
  const x = (v: number) => x0 + ((v - p10) / Math.max(1, p90 - p10)) * (x1 - x0);
  const xm = x(p50);
  return (
    <>
    <svg className="hero-range-svg" viewBox={`0 0 ${W} 34`} role="img"
      aria-label={`Between ${formatCount(p10)} and ${formatCount(p90)} ${RANGE_CHANCE}; middle estimate ${formatCount(p50)}${a.mid ? `; middle half ${formatCount(a.mid[0])} to ${formatCount(a.mid[1])}` : ""}`}>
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
    <div className="hero-range-pill-row"><span className="hero-range-pill hero-range-median" ref={atShare(Math.min(0.8, Math.max(0.2, xm / W)))}>Middle estimate {formatCount(p50)}</span></div>
    </>
  );
}

/** The simulated futures as dots: one at each stored percentile from the 5th to the 95th, so the 19 dots split the
 *  futures into 20 equal groups (one in twenty futures between neighbouring dots). Only stored percentiles are drawn. */
function FutureDots({ q }: { q: HeroAnswer["q"] }) {
  const qs = q.quantiles;
  if (!qs) return null;
  const pts = Array.from({ length: 19 }, (_, i) => `p${String((i + 1) * 5).padStart(2, "0")}`).map((k) => qs[k as keyof typeof qs]).filter((v): v is number => typeof v === "number");
  if (pts.length < 19) return null;
  const lo = pts[0]!, hi = pts[pts.length - 1]!, W = 500;
  const x = (v: number) => 8 + ((v - lo) / Math.max(1, hi - lo)) * (W - 16);
  return (
    <div className="hero-dots">
      <svg viewBox={`0 0 ${W} 22`} role="img" aria-label={`Simulated futures: the 5th percentile is ${formatCount(lo)} homes and the 95th is ${formatCount(hi)}; each gap between neighbouring dots holds one in twenty futures.`}>
        {pts.map((v, i) => <circle key={i} className={i === 9 ? "d-mid" : i === 1 || i === 17 ? "d-edge" : "d"} cx={x(v)} cy="11" r="5.5" />)}
      </svg>
      <p className="hero-meta">19 dots split the simulated futures into 20 equal groups (5th to 95th percentile, {formatCount(lo)} to {formatCount(hi)}); the middle dot is the middle estimate.</p>
    </div>
  );
}

/**
 * The labels lane's result label (a.label, components/ResultLabel.tsx) sits before the sentence; a result whose
 * a.headline is false is a scenario, its sentence set small. Its KnownFacts lines follow the range. `billStatus`: the died line, from the data.
 * `knownFacts`: the mount point for the labels lane's KnownFacts component, which replaces the confidence pill. When
 * it is given, it is drawn where the pill was (data-slot="known-facts"); until then the pill stays.
 */
export function HeroPanel({ answer, shown, onHow, onFind, findLabel, ctx, coverage, knownFacts, billStatus, share }: { answer: HeroAnswer | null; shown: boolean; onHow: () => void; onFind: (() => void) | null; findLabel: string; ctx: PanelContext | null; coverage?: string | null; knownFacts?: ReactNode; billStatus?: string | null; share?: ReactNode }) {
  const a = answer;
  return (
    <section className="hero-panel hero-card" data-shown={shown && !!a} aria-live="polite" aria-labelledby="hero-answer">
      {a && (
        <>
          <div className="hero-panel-head">
            <p className="hero-context">{a.context}</p>
            {knownFacts
              ? <div className="hero-known-facts" data-slot="known-facts">{knownFacts}</div>
              : a.confidence && <span className={`hero-badge hero-badge-${a.confidence.split(" ")[0]!.toLowerCase()}`}>{a.confidence}</span>}
          </div>
          {billStatus && <p className="hero-bill-status" data-bill-status="died">{billStatus}</p>}
          {/* Paul's rulings of 2026-12-10: the plain label comes before the number; a result with headline false (missing
              middle, fees, parking, transit) is a scenario, so its sentence is never set as the big number */}
          {a.already && !lawFolds(a.label, a.already) && <p className="hero-already-law" data-already-law="1">{a.already}</p>}
          {a.label && <ResultLabel label={a.label} className="hero-ruling-label" law={a.already} />}
          <h2 id="hero-answer" className={`hero-sentence${!a.headline ? " hero-sentence-scenario" : ""}`}>
            {a.lead}<span className="hero-median">{a.median}</span>{a.tail}{a.low} and {a.high} {RANGE_CHANCE}.
          </h2>
          <div className="hero-range">
            <div className="hero-range-head">
              <span><small>{FACT_LABELS.range}</small>{a.low}</span>
              <span>{a.high}</span>
            </div>
            <RangeGraphic a={a} />
          </div>
          <p className="hero-sub">Additional homes permitted · {a.compared}</p>
          {ctx?.fiscalFolder && ctx.workspaceHref && <p className="hero-sub"><a href={ctx.workspaceHref + "#ws-fiscal"}>Taxes and public budgets</a></p>}
          {share}
          <div className="hero-panel-foot">
            <div className="hero-actions">
              <button type="button" className="hero-btn hero-btn-cobalt" onClick={onHow}>Trace this estimate</button>
              {onFind && <button type="button" className="hero-btn hero-btn-ghost" onClick={onFind}>{findLabel}</button>}
            </div>
            <p className="hero-every">Open the state calculation for assumptions, sources and the published run.</p>
          </div>
          <div className="hero-details">
            <FutureDots q={a.q} />
            <p className="hero-meta">{a.compared}{a.mid ? " · darker band: middle half of the range" : ""}</p>
            <p className="hero-meta">{a.economy}</p>
            {coverage && <p className="hero-meta hero-coverage">{coverage} <a href={`${import.meta.env.BASE_URL}scorecard/`}>Test record</a></p>}
          </div>
          {a.known && <KnownFacts facts={a.known} className="hero-known" heldOut={carriesHeldOut(a.label)} />}
          {a.caveats.map((c) => <p key={c} className="hero-caveat">{c}</p>)}
          <OtherEstimates block={a.other} className="hero-other" />
          {a.driver && <p className="hero-driver">{a.driver}</p>}
          <More m={a.more} ctx={ctx} />
          {ctx && <HeroCombine state={ctx.state} billId={ctx.choice.id} economy={ctx.economy} />}
          {ctx && <Budgets state={ctx.state} fiscalFolder={ctx.fiscalFolder} stateName={ctx.stateName} scope={{ kind: "state", id: ctx.state, name: ctx.stateName }} choice={ctx.choice} economy={ctx.economy} />}
        </>
      )}
    </section>
  );
}
