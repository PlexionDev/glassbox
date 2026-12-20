/** Actual permits versus frozen trend forecasts. Each aggregate keeps the same counties over time. */
import { useState } from "react";

type ErrorMeasure = { wapePct: number; equalStateWapePct: number; low: number; high: number; tied: number };
type Comparison = {
  jurisdictions: number; n: number; above: number; below: number; inside: number;
  p50: ErrorMeasure; lastYear: ErrorMeasure; mean3: ErrorMeasure; mean5: ErrorMeasure;
  stateWapeVsLast: { less: number; more: number; tied: number };
};
const groups = { all: "All study areas", endpoints: "First and last periods only",
  intact: "Complete county histories only", beyondPrior: "Outside the three sample states" };
type Group = keyof typeof groups;
export type History = {
  counts: { reference: number; retained: number; intact: string[]; partial: string[] };
  summary: Record<Group, Comparison>;
};
const number = (n: number) => n.toLocaleString("en-US");
const rate = (n: number) => n.toFixed(2) + "%";

export function TrendComparison({ study }: { study: History }) {
  const [view, select] = useState<Group>("all");
  const result = study.summary[view];
  const counts = study.counts;
  const methods = [["Trend model", result.p50], ["Last year’s pace", result.lastYear],
    ["Three-year average", result.mean3], ["Five-year average", result.mean5]] as const;
  const winner = result.p50.wapePct < result.lastYear.wapePct;
  const difference = Math.abs(result.p50.wapePct - result.lastYear.wapePct).toFixed(2);

  return <div data-src="tools/baseline_replay/national-summary.json">
    <div className="ee-flex">
      <h2>How closely did the trend track permits?</h2>
      <label className="ee-choose">Compare
        <select value={view} onChange={e => select(e.target.value as Group)}>
          {Object.entries(groups).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </label>
    </div>
    <p className="ee-deck" aria-live="polite">Before calibration or adjustments for new laws, the model uses the recent permit trend. Across {result.n} five-year comparisons in {result.jurisdictions} areas, <strong>{winner ? "the model" : "repeating the previous year’s pace"} had less error</strong> by {difference} percentage points when larger permit markets carried more weight.
      {view === "endpoints" ? " These periods share no years." : " Adjacent periods share four years."}</p>
    <div className="ee-split">
      <div>
        <table>
          <caption>Total absolute misses divided by observed permits. Lower is better.</caption>
          <thead><tr><th scope="col">Forecast</th><th scope="col">By permit volume</th><th scope="col">Equal area weight</th></tr></thead>
          <tbody>{methods.map(([name, metric]) =>
            <tr key={name}><th scope="row">{name}</th><td>{rate(metric.wapePct)}</td><td>{rate(metric.equalStateWapePct)}</td></tr>)}</tbody>
        </table>
        <p className="ee-note">The model beat the last year’s pace in {result.stateWapeVsLast.less} of {result.jurisdictions} areas. Its median ran low in {result.p50.low} periods and high in {result.p50.high}. Each comparison covers the same counties for all four forecasts.</p>
      </div>
      <aside>
        <div className="ee-kicker">Before calibration · Five-year totals</div>
        <h3>{result.inside} of {result.n} observations inside the raw range</h3>
        <p>{result.above} totals came in above the range and {result.below} below. The raw range spans four of every five simulations. Published forecasts apply a further correction based on errors from these years.</p>
        <p>Later revisions and model choices can affect this replay. It cannot tell us what a bill caused.</p>
      </aside>
    </div>
    <details>
      <summary>What does this mean for a hearing?</summary>
      <p>The trend starts near the recent three-year pace, with an adjustment for interest rates. It can lag when permitting accelerates. Ask staff how the local pace has changed since the forecast inputs were collected.</p>
      <p>Do not add the historical error rate to a bill estimate. The comparison measures total permits. A bill estimate measures the difference between two scenarios under the same economic conditions.</p>
    </details>
    <details>
      <summary>Which places and years count?</summary>
      <p>Across 46 states and DC, {number(counts.retained)} of {number(counts.reference)} current county identifiers have a record every year from 2000 to 2025. Only {counts.intact.length} areas have intact coverage. Other totals describe a subset of counties. Michigan, Montana, North Carolina and Washington were left out of this test.</p>
      <p>Each forecast uses 15 years of permits and interest rates through the same cutoff. A simulated year bridges the gap to the five reported years. The first period covers 2016 to 2020 and the last covers 2021 to 2025. Counts include Census estimates for missing reports.</p>
      <p>The volume column pools absolute misses before dividing by total permits. The equal weight column averages the error rate of each area. The alternate sample leaves out Pennsylvania, New Hampshire and Rhode Island because they were examined first.</p>
    </details>
  </div>;
}
