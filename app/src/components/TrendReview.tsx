/** Display the stored permit replay and fee response check. Neither reestimates policy effects. */
import { TrendComparison, type History } from "./TrendComparison.tsx";
import { useState } from "react";

const places = { PA: "Pennsylvania", NH: "New Hampshire", RI: "Rhode Island" } as const;
type State = keyof typeof places;
type Band = { p10: number; p50: number; p90: number };
type Window = Band & {
  state: string; cutoff: number; fitYears: number[]; bridge: number; reported: number[];
  actual: number; inclusion: string;
};
type ErrorRate = { wapePct: number };
type Scores = {
  n: number; inside: number; p50: ErrorRate; lastYear: ErrorRate; mean3: ErrorRate; mean5: ErrorRate;
};
type FeeState = {
  fee_response_reconstructed: { range: Band; draws: number };
  published_response_matches: boolean | null;
  published_statewide: { baseline: Band; fee_benchmark: Band; fee_companion_documented_fees?: Band };
};
export type TrendData = {
  study: History;
  trend: {
    rows: Window[];
    summary: Record<State | "PA_NH" | "PA_NH_endpoints", Scores>;
    currentParityOnly: Record<"PA" | "NH", { matchingQuantiles: number }>;
  };
  fees: {
    states: Record<Lowercase<State>, FeeState>;
    price_benchmark: { n: number; min: number; median: number; max: number; distinct_papers: number };
    evidence_limit: { eligible_episodes: number; minimum: { held_out_episodes: number } };
  };
};
const units = (x: number) => Math.round(x).toLocaleString("en-US");
const bounds = (q: Band) => units(q.p10) + " to " + units(q.p90);
const error = (v: ErrorRate) => v.wapePct.toFixed(2) + "%";
const period = (r: Window) => r.reported[0] + " to " + r.reported.at(-1);

function WindowDetail({ r, name }: { r: Window; name: string }) {
  const low = Math.min(r.p10, r.actual);
  const span = Math.max(1, Math.max(r.p90, r.actual) - low);
  const x = (v: number) => 10 + 280 * (v - low) / span;
  const gap = Math.max(0, r.actual - r.p90, r.p10 - r.actual);
  return <aside id="trend-window" aria-live="polite" aria-atomic="true">
    <div className="ee-kicker">{name} · {period(r)}</div>
    <h3>{units(r.actual)} homes authorized</h3>
    <p className="ee-actual">{gap === 0 ? "Inside the raw range" : units(gap) + " homes " + r.inclusion + " the raw range"}</p>
    <div className="ee-math">
      <strong>Raw range of {bounds(r)}</strong>
      <svg viewBox="0 0 300 35" className="ee-plot" aria-hidden="true">
        <line x1="10" x2="290" y1="17" y2="17" className="ee-axis" />
        <line x1={x(r.p10)} x2={x(r.p90)} y1="17" y2="17" className="ee-run" />
        <line x1={x(r.p50)} x2={x(r.p50)} y1="7" y2="27" className="ee-median" />
        <circle r="6.5" cx={x(r.actual)} cy="17" className="ee-observed" />
      </svg>
      <span>The dot marks the observed total. The tick marks the median of {units(r.p50)}.</span>
    </div>
    <p>Glassbox used permits from {r.fitYears[0]} to {r.cutoff} and simulated {r.bridge} before counting the next five years.</p>
  </aside>;
}

function Fees({ fees, state }: { fees: TrendData["fees"]; state: State }) {
  const selected = fees.states[state.toLowerCase() as Lowercase<State>];
  const { range, draws } = selected.fee_response_reconstructed;
  const q = selected.published_statewide;
  const local = q.fee_companion_documented_fees;
  const b = fees.price_benchmark;
  const match = selected.published_response_matches;
  return <>
    <h2>How large is the response to a fee cut?</h2>
    <div className="ee-split">
      <div>
        <p className="ee-deck">For each 1% drop in project cost, the model implies <strong>{range.p10}% to {range.p90}% more homes</strong> in {places[state]}, with a median of {range.p50}%.</p>
        <p className="ee-note">That median falls below all {b.n} estimates from {b.distinct_papers} studies. They found {b.min}% to {b.max}% more starts or permits per 1% rise in price over the long run, with a median of {b.median}%. This indirect comparison informed the assumptions. It cannot establish the effect of a fee cut.</p>
        <p className="ee-note">A separate check used {units(draws)} simulations. {match === null
          ? "No published response was available to compare in this state."
          : match ? "It reproduced the published response rate." : "It did not match the published response rate."} It did not rebuild the permit totals.</p>
      </div>
      <aside>
        <div className="ee-kicker">{places[state]} · 2027 to 2031</div>
        <h3>Halving the fee per home</h3>
        <p>The published range under current law is {bounds(q.baseline)} homes permitted. For a cut from $50,000 to $25,000, Glassbox estimates <strong>{bounds(q.fee_benchmark)}</strong> additional homes permitted, with a median of {units(q.fee_benchmark.p50)}.</p>
        {local && <p>Using local fee estimates instead gives <strong>{bounds(local)}</strong> additional homes, with a median of {units(local.p50)}. The model combines documented town fees with estimates from places of similar density. The difference between medians has no separate range.</p>}
      </aside>
    </div>
  </>;
}

export function TrendReview({ f }: { f: TrendData }) {
  const [state, choose] = useState<State>("PA");
  const [cutoff, pick] = useState(() => f.trend.rows.find(r => r.state === "PA")!.cutoff);
  const { rows, summary, currentParityOnly } = f.trend;
  const shown = rows.filter(r => r.state === state);
  const selected = shown.find(r => r.cutoff === cutoff) ?? shown[0]!;
  const scores = summary[state];
  const pooled = summary.PA_NH;
  const ends = summary.PA_NH_endpoints;
  const limit = f.fees.evidence_limit;
  return <>
    <TrendComparison study={f.study} />
    <div className="ee-flex">
      <h2>Inspect the three sample states</h2>
      <div role="group" aria-label="State for permit and fee comparisons" className="ee-toggle">
        {(Object.keys(places) as State[]).map(k =>
          <button type="button" key={k} aria-pressed={k === state} aria-label={k + " · " + places[k]} onClick={() => choose(k)}>{k}</button>)}
      </div>
    </div>
    <p className="ee-deck" aria-live="polite">In {places[state]}, the median ran low in <strong>{shown.filter(r => r.actual > r.p50).length} of {scores.n}</strong> periods. The raw range covered {scores.inside} of {scores.n} observed totals. This replay checks the trend before calibration or adjustments for new laws.</p>
    {state === "RI" && <p className="ee-note"><strong>Reporting caution.</strong> Census counts miss permits unevenly across Rhode Island towns. This state is separate from the combined comparison.</p>}
    <div className="ee-split">
      <div>
        <table className="ee-cases">
          <caption>Choose a period to compare statewide permits with the middle four of every five simulations.</caption>
          <thead><tr><th scope="col">Years</th><th scope="col">Raw range</th><th scope="col">Median</th><th scope="col">Observed</th></tr></thead>
          <tbody>{shown.map(r => <tr key={r.cutoff} data-picked={selected === r}>
            <th scope="row"><button type="button" aria-pressed={selected === r} aria-controls="trend-window" onClick={() => pick(r.cutoff)}>{period(r)}</button></th>
            <td>{bounds(r)}</td><td>{units(r.p50)}</td><td><strong>{units(r.actual)}</strong></td>
          </tr>)}</tbody>
        </table>
        <p className="ee-note">Errors totaled <strong>{error(scores.p50)}</strong> of observed permits for the trend, {error(scores.lastYear)} for repeating the last year, {error(scores.mean3)} for the prior three years’ average and {error(scores.mean5)} for the prior five years’ average. Each miss counts regardless of direction.</p>
      </div>
      <WindowDetail name={places[state]} r={selected} />
    </div>
    <p className="ee-baseline"><strong>The smaller sample tells a different story.</strong> Across Pennsylvania and New Hampshire, the trend had less error than repeating the last year ({error(pooled.p50)} versus {error(pooled.lastYear)}). Adjacent periods share four years. Using only the first and last periods, repeating the last year had less error ({error(ends.lastYear)} versus {error(ends.p50)}).</p>
    <p className="ee-note"><strong>{limit.eligible_episodes} new policy cases qualified.</strong> Testing the current model requires at least {limit.minimum.held_out_episodes} unused cases. These historical totals cannot isolate the effect of a reform.</p>
    <details>
      <summary>Why the published ranges can differ</summary>
      <p>Each run used only permits and Treasury yields through its cutoff. The data may include later revisions, and later evidence influenced the model settings. The usual range adjustment uses errors from these years, so the replay omits it. This can change the statewide median as well as the range.</p>
      <p>With calibration restored for 2027 to 2031, the trend matched all {currentParityOnly.PA.matchingQuantiles + currentParityOnly.NH.matchingQuantiles} recorded percentiles across Pennsylvania and New Hampshire before law adjustments. This checks that the calculation repeats. Outcomes for those years are still unknown.</p>
    </details>
    <Fees fees={f.fees} state={state} />
  </>;
}
