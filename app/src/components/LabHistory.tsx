import { useState } from "react";
import { compareHistory, cutoffs, studyAreas, type LabChecks } from "../../lib/labHistory.ts";
import type { Exhibit } from "../../lib/economicEvidence.ts";
import { reformRecord, TIE_RULE } from "../../lib/labReforms.ts";
import { rangeBetween } from "../../lib/knownFacts.ts";

const n = (x: number) => Math.round(x).toLocaleString("en-US");
const dates = (year: number) => (year + 2) + " to " + (year + 6);

export function LabHistory({ checks, exhibit }: { checks: LabChecks; exhibit: Exhibit }) {
  const [region, choose] = useState("all");
  const [period, select] = useState("all");
  const areas = studyAreas(checks);
  const result = areas && compareHistory(areas, region, period);
  if (!areas || !result) return <p role="alert">The historical comparison is incomplete. <a href="#verify">Check the source files</a>.</p>;
  const { single, local, total, scores, leaders } = result;
  const leader = leaders[0]!;
  const coverage = Math.round(100 * result.inside / total);
  return <section className="el-history" aria-label="Historical benchmarks" data-src="current_checks.json">
    <div className="ee-flex">
      <h2>Which estimate came closest?</h2>
      <div className="el-history-filters">
        <label className="ee-choose">Area
          <select value={region} onChange={e => choose(e.target.value)}>
            <option value="all">All study areas</option>
            <option value="intact">Complete coverage</option>
            <option value="partial">Partial coverage</option>
            <optgroup label="States and DC">
              {areas.map(a => <option key={a.abbr} value={a.abbr}>{a.name}</option>)}
            </optgroup>
          </select>
        </label>
        <label className="ee-choose">Period
          <select value={period} onChange={e => select(e.target.value)}>
            <option value="all">All six periods</option>
            <option value="endpoints">First and last only</option>
            {cutoffs.map(y => <option key={y} value={y}>{dates(y)}</option>)}
          </select>
        </label>
      </div>
    </div>
    <p className="ee-note">
      {local ? <>
        {!local.complete && <strong>Partial coverage. </strong>}
        {local.name} · {n(local.retained)} of {n(local.reference)} current county identifiers.
        {!local.complete && local.retained === local.reference && " An unassigned area was excluded."}
      </> : <>
        {result.areas} areas · {total} comparisons. {result.partial > 0 && <>Coverage is partial in {result.partial} areas. </>}
        Each method uses the same counties.
      </>}
      {period === "all" && " Adjacent periods share four years."}
      {period === "endpoints" && " The 2016 to 2020 and 2021 to 2025 periods share no years."}
    </p>
    <div className="ee-split">
      <div>
        <table className="el-history-table">
          <caption>{single ? "Homes permitted in " + local!.name + " · " + dates(single.cutoff) :
            "Five-year totals · Smaller errors are better"}</caption>
          <thead><tr><th scope="col">Method</th>
            <th className="el-history-bar" scope="col">0 to {result.scale}%</th>
            <th scope="col">{single ? "Estimate" : "Mean miss"}</th><th scope="col">Error</th></tr></thead>
          <tbody>{scores.map(s => {
            const best = leaders.includes(s);
            const color = best ? "var(--atlas-teal)" : s.key === "p50" ? "var(--atlas-plum)" : "var(--atlas-rule)";
            return <tr key={s.key} data-best={best}>
              <th scope="row">{s.label}</th>
              <td className="el-history-bar">
                <svg width="100%" height="12" aria-hidden="true">
                  <rect width={s.error * 100 / result.scale + "%"} height="9" y="1.5" fill={color} />
                </svg>
              </td>
              <td>{n(single ? single[s.key] : s.meanMiss)}</td>
              <td>{best ? <strong className="ee-win">{s.error.toFixed(2)}%</strong> : s.error.toFixed(2) + "%"}</td>
            </tr>;
          })}</tbody>
        </table>
        <p className="ee-note">
          {!single && "Mean miss is the average number of permits each estimate missed by, in either direction. "}
          Error divides total absolute misses by reported permits. Larger markets carry more weight. Calculations use unrounded values.
        </p>
        {region === "all" && period === "all" && leader.key === "lastYear" && <p className="ee-note">
          Repeat last year wins here on total missed homes, while the trend beats a three-year average in <a href="#baseline">Methods</a> using relative errors over different years.
        </p>}
      </div>
      <aside aria-live="polite" aria-atomic="true">
        <div className="ee-kicker">{single ? n(single.actual) + " permits recorded" : "Lowest error"}</div>
        <h3>{leaders.length > 1 ? "Tied at " + leader.error.toFixed(2) + "%" :
          leader.label + " · " + leader.error.toFixed(2) + "%"}</h3>
        {single ? <p>The trend median was {n(single.p50)} permits. The estimate fell {rangeBetween(n(single.p10), n(single.p90))}. The observed count fell {single.actual < single.p10 ? "below" : single.actual > single.p90 ? "above" : "inside"} that range.</p> :
          <><p>The trend range covered <strong>{result.inside} of {total} recorded totals ({coverage}%)</strong> against an 80% target.</p>
            <p>The trend median ran low in {result.low} of {total} comparisons.</p></>}
        <p>These estimates use the version 6 trend before calibration and law changes. Revised data and later model choices can affect this comparison.</p>
        <details>
          <summary>What did each method use?</summary>
          <p>The trend uses 15 years of permits and interest rates through {single ? single.cutoff : "each cutoff"}. Each alternative extends an earlier annual pace across five years. All four leave a year between the cutoff and the period shown.</p>
          <p>The permit count falls {rangeBetween("the low estimate", "the high estimate")}. Published forecasts use additional adjustments based on historical errors.</p>
        </details>
      </aside>
    </div>
    <p className="ee-baseline" data-src="economic_evidence.json">
      <strong>Testing the policy itself.</strong> In a separate test of an earlier model, reform forecasts had {reformRecord(exhibit.cases)} against assuming no effect. {TIE_RULE}
      {" "}{exhibit.design.register_n} cases counted all homes permitted and {exhibit.design.blind_n} counted homes in buildings with two to four units.
      Neither comparison establishes what a law caused. <a href="#lab-reforms">Review the forecasts</a>.
    </p>
  </section>;
}
