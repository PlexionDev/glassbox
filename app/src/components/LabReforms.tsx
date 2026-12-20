import { useId, useState } from "react";
import type { Exhibit } from "../../lib/economicEvidence.ts";
import { compareChanges, example, permitCount, reformOutcome, reformRecord, TIE_RULE, type AreaCounts } from "../../lib/labReforms.ts";
import { rangeBetween } from "../../lib/knownFacts.ts";

const n = (v: number) => v.toLocaleString("en-US");
const signed = (v: number) => (v > 0 ? "+" : "") + n(v);
const areas = { reform: "Reform area", comparison: "Comparison area" } as const;
const areaKeys = ["reform", "comparison"] as const;
const blank: AreaCounts = { reform: "", comparison: "" };

function RecordedCase({ exhibit }: { exhibit: Exhibit }) {
  const [id, choose] = useState(exhibit.cases[0]!.case);
  const c = exhibit.cases.find(row => row.case === id) ?? exhibit.cases[0]!;
  const outcome = reformOutcome(c);
  const gap = Math.abs(c.difference);
  return <>
    <div className="ee-flex">
      <h2>Did modeling the reform help?</h2>
      <label className="ee-choose">Recorded case
        <select value={c.case} onChange={e => choose(e.target.value)}>
          {exhibit.cases.map(row => <option value={row.case} key={row.case}>{row.name}</option>)}
        </select>
      </label>
    </div>
    <p className="ee-note">Across {exhibit.cases.length} earlier tests, modeling the reform had <strong>{reformRecord(exhibit.cases)}</strong> against assuming no effect. {TIE_RULE}</p>
    <div className="ee-split" data-src={c.source}>
      <div>
        <table>
          <caption>{c.outcome} · {c.years} · Earlier model</caption>
          <thead><tr><th scope="col">Forecast</th><th scope="col">Range</th><th scope="col">Median</th><th scope="col">Score</th></tr></thead>
          <tbody>{([["With reform", c], ["No effect", c.no_effect]] as const).map(([label, arm]) =>
            <tr key={label} data-src={arm?.source}>
              <th scope="row">{label}</th>
              {arm ? <><td>{n(arm.forecast.p10)} to {n(arm.forecast.p90)}</td>
                <td>{n(arm.forecast.p50)}</td></> : <td colSpan={2}>Not published</td>}
              <td>{n(arm?.score ?? c.baseline_score)}</td>
            </tr>)}</tbody>
        </table>
        <p className="ee-note">With reform, the count fell {rangeBetween(n(c.forecast.p10), n(c.forecast.p90))}.</p>
        <p className="ee-note">Lower scores are better. Each score starts with the range width and adds ten points per home outside the range.
          {c.settings.includes("override") && " This case used special settings."} <a href="#past-reforms">See all {exhibit.cases.length} cases</a>.</p>
      </div>
      <aside aria-live="polite" aria-atomic="true">
        <div className="ee-kicker">{n(c.actual)} observed · {c.years}</div>
        <h3>{outcome === "tie" ? "The forecasts tied" : outcome === "win" ? "The reform range scored better" : "The no-effect range scored better"}</h3>
        <p>{!c.no_effect ? <>The reform range {c.inside ? "covered" : "missed"} the observed count. The no-effect score was published without its range or coverage.</> :
          c.inside && c.no_effect.inside ? "Both ranges covered the observed count." :
          !c.inside && !c.no_effect.inside ? "Both ranges missed the observed count." :
          c.inside ? "Only the reform range covered the observed count." : "Only the no-effect range covered the observed count."}
          {gap > 0 && <> The scores differ by {n(gap)} {gap === 1 ? "point" : "points"}{outcome === "tie" && ", less than 1% of the no-effect score"}.</>}</p>
        <p>This comparison tests an earlier forecast. It cannot isolate the effect of the law.</p>
      </aside>
    </div>
  </>;
}

function Worksheet() {
  const [values, setValues] = useState(example);
  const [earlier, setEarlier] = useState(blank);
  const [edited, setEdited] = useState(false);
  const noteId = useId();
  const result = compareChanges(values);
  const prior = compareChanges({ before: earlier, after: values.before });
  function input(area: keyof AreaCounts, period: "before" | "after" | "earlier") {
    const value = (period === "earlier" ? earlier : values[period])[area];
    const invalid = permitCount(value) === null && (period !== "earlier" || value !== "");
    return <input type="text" inputMode="numeric" autoComplete="off" value={value}
      aria-label={areas[area] + " " + (period === "earlier" ? "earlier period" : period + " reform")}
      aria-invalid={invalid} aria-describedby={noteId}
      onChange={e => {
        const changed = e.target.value;
        setEdited(true);
        if (period === "earlier") setEarlier({ ...earlier, [area]: changed });
        else setValues({ ...values, [period]: { ...values[period], [area]: changed } });
      }} />;
  }
  return <section className="ee-baseline" aria-label="Difference in differences worksheet">
    <div className="ee-flex">
      <h2>What might have happened without a reform?</h2>
      <button type="button" className="ee-save" onClick={() => {
        setValues(example); setEarlier(blank); setEdited(false);
      }}>Reset example</button>
    </div>
    <p className="ee-note" id={noteId}><strong>{edited ? "Your worksheet" : "Hypothetical example"}.</strong> Enter whole counts of homes permitted in two similar areas over equal periods. These numbers are separate from the recorded case above.</p>
    <div className="ee-split">
      <div>
        <table className="el-did-inputs" aria-label="Permit counts before and after reform">
          <thead><tr><th scope="col">Area</th><th scope="col">Before</th><th scope="col">After</th><th scope="col">Change</th></tr></thead>
          <tbody>{areaKeys.map(area => <tr key={area}>
            <th scope="row">{area === "reform" ? "Reform" : "Comparison"}</th>
            <td>{input(area,"before")}</td><td>{input(area,"after")}</td>
            <td>{result ? signed(result[area]) : "N/A"}</td>
          </tr>)}</tbody>
        </table>
        <p className="ee-note">This method, called difference in differences, assumes that without the reform both areas would have changed by the same number of homes. Choose a comparison area of similar size with no reform or spillover.</p>
        <details>
          <summary>Were the areas already moving apart?</summary>
          <p>Enter the counts one equal period earlier to check the trend before the reform.</p>
          <table className="el-did-inputs" aria-label="Earlier permit counts">
            <thead><tr><th scope="col">Area</th><th scope="col">Earlier</th><th scope="col">Change to before</th></tr></thead>
            <tbody>{areaKeys.map(area => <tr key={area}>
              <th scope="row">{area === "reform" ? "Reform" : "Comparison"}</th>
              <td>{input(area, "earlier")}</td><td>{prior ? signed(prior[area]) : "N/A"}</td>
            </tr>)}</tbody>
          </table>
          <p role="status">{!prior ? "Enter valid counts for both earlier and before periods." :
            prior.gap === 0 ? "Both areas changed by the same amount in this period. Check more periods before drawing conclusions." :
            <>The changes already differed by {n(Math.abs(prior.gap))} before the reform. Check earlier years and reconsider whether the areas are comparable.</>}</p>
        </details>
      </div>
      <aside aria-live="polite" aria-atomic="true">
        <div className="ee-kicker">{edited ? "Worksheet" : "Hypothetical"} · Net difference</div>
        {result ? <>
          <h3>{signed(result.gap)} {Math.abs(result.gap) === 1 ? "home" : "homes"}</h3>
          <p>Reform area change minus comparison area change</p>
          <p><strong>{n(result.reform)} − ({n(result.comparison)}) = {signed(result.gap)}</strong></p>
          {result.withoutReform < 0 ?
            <p>The implied count without reform is negative ({n(result.withoutReform)}). This assumption is implausible for these areas.</p> :
            <p>Following the comparison area’s change would put the reform area at <strong>{n(result.withoutReform)}</strong> homes permitted. You entered {n(permitCount(values.after.reform)!)}.</p>}
          <p>Other local changes could explain this gap. These figures do not count toward model validation.</p>
        </> : <p>Enter four whole numbers of zero or more. A blank does not count as zero.</p>}
      </aside>
    </div>
  </section>;
}

export function LabReforms({ exhibit }: { exhibit: Exhibit }) {
  return <div className="el-reforms"><RecordedCase exhibit={exhibit} /><Worksheet /></div>;
}
