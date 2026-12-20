/** A hypothetical rental home and a separate arithmetic check on the selected policy. */
import { useState } from "react";
import { formatCount } from "../../lib/stats.ts";
import {
  cashFlow, participation, projectFields, projectInputs, readProject, whole,
  type ProjectEdits, type ProjectKey,
} from "../../lib/labProject.ts";

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const dollars = (n: number) => money.format(Math.abs(n) < 0.005 ? 0 : n);
const count = (n: number) => n.toLocaleString("en-US");
const shareText = (pct: number) => pct > 0 && pct < 0.01 ? "Under 0.01%" :
  pct < 100 && pct >= 99.995 ? "Over 99.99%" : pct.toFixed(2) + "%";

type Props = { target: number; label: string; isAdu: boolean; fitLots?: number };

export function LabProject({ target, label, isAdu, fitLots }: Props) {
  const [edits, setEdits] = useState<ProjectEdits>({});
  const [cost, setCost] = useState(false);
  const [rate, setRate] = useState(false);
  const inputs = projectInputs(isAdu, fitLots, edits);
  const result = cashFlow(inputs, cost, rate);
  const base = cashFlow(inputs, false, false);
  const goal = participation(inputs, target);
  const usesLots = isAdu && fitLots !== undefined && edits.sites === undefined;

  function field(key: ProjectKey) {
    const [name, min, max] = projectFields[key];
    const bad = readProject(key, inputs[key]) === null;
    return <label>
      {name}
      <input type="text" inputMode={whole(key) ? "numeric" : "decimal"} value={inputs[key]}
        onChange={e => setEdits({ ...edits, [key]: e.target.value })}
        aria-invalid={bad} aria-describedby={bad ? "project-error-" + key : undefined} />
      {bad && <small className="el-project-error" id={"project-error-" + key}>
        Enter {whole(key) ? "a whole number" : "a number with up to two decimals"} from {count(min)} to {count(max)}.
      </small>}
    </label>;
  }

  return <div className="el-project">
    <div className="ee-flex">
      <h2>What rent would cover one home’s monthly costs?</h2>
      <button type="button" className="ee-save" onClick={() => {
        setEdits({}); setCost(false); setRate(false);
      }}>Reset both worksheets</button>
    </div>
    <p className="ee-note">Hypothetical rental project. Change the example figures to test financing and delays. Neither worksheet changes the published permit estimate.</p>
    <div className="ee-split">
      <div>
        <div className="el-project-fields">
          {field("budget")}{field("rate")}{field("delay")}
        </div>
        <div className="el-project-shocks">
          <label><input type="checkbox" checked={cost} onChange={e => setCost(e.target.checked)} /> Raise build cost by 15%</label>
          <label><input type="checkbox" checked={rate} onChange={e => setRate(e.target.checked)} /> Replace rate with 8%</label>
        </div>
        <div className="el-project-fields">
          {field("rent")}{field("expenses")}{field("share")}{field("term")}
        </div>
        <p className="ee-note">Enter expected rent after vacancy. Include taxes, insurance and upkeep in expenses. Keep loan payments separate.</p>
        <details>
          <summary>How financing and delay enter the calculation</summary>
          <p>Borrow the selected share of the adjusted build cost upfront. For each month of delay, add simple interest on that amount at the annual rate divided by 12. Roll that interest into the loan once before repayment starts.</p>
          <p>Equal monthly payments cover principal and interest over the full term at a fixed rate. Rent breaks even when it covers that payment plus expenses. This calculation leaves out land, lost rent during delays, return on cash invested and the time needed to recover that cash.</p>
        </details>
      </div>
      <aside aria-live="polite">
        <div className="ee-kicker">Monthly cash flow per home</div>
        {result && base ? <>
          <h3 className="el-project-result">{dollars(result.breakEven)} break-even rent</h3>
          <dl className="el-project-budget">
            <div><dt>Build cost</dt><dd>{dollars(result.cost)}</dd></div>
            <div><dt>Annual rate</dt><dd>{result.annual}%</dd></div>
            <div><dt>Delay interest</dt><dd>{dollars(result.carry)}</dd></div>
            <div><dt>Monthly loan payment</dt><dd>{dollars(result.payment)}</dd></div>
            <div><dt>Monthly expenses</dt><dd>{dollars(result.expenses)}</dd></div>
          </dl>
          <div className="ee-math">
            <strong>{Math.abs(result.surplus) < 0.005 ? "Break-even to the cent" :
              dollars(Math.abs(result.surplus)) + (result.surplus < 0 ? " monthly shortfall" : " monthly surplus")}</strong>
            {(cost || rate) && <span>Without the checked changes, break-even rent is {dollars(base.breakEven)} at the same delay.</span>}
          </div>
          <p>Monthly cash flow alone cannot establish whether a project is worth building.</p>
        </> : <p>Check the highlighted project inputs to see the monthly costs.</p>}
      </aside>
    </div>
    <h2>How many sites would need to participate?</h2>
    <p className="ee-note">The selected {label} median is <strong>{formatCount(target)} additional homes permitted over five years</strong>. Calculations use the unrounded estimate. Suppose each participating site submits one application for the indicated number of additional homes.</p>
    <div className="ee-split">
      <div>
        <div className="el-project-fields">
          {field("sites")}{!isAdu && field("homes")}{field("success")}
        </div>
        <p className="ee-note">{usesLots
          ? "Starting sites use the median number of lots that fit under the published Pennsylvania bill settings. Physical fit alone cannot establish financial viability."
          : "The site count is hypothetical."} {isAdu && "Assume one additional accessory home per permit. "}The permit rate is illustrative. Enter the share of applications that would receive a permit within five years.</p>
        <details>
          <summary>How site participation is calculated</summary>
          <p>Divide the target by additional homes per permit and round up. Divide that permit count by the assumed permit rate and round up again. Divide applications by available sites to get the required share.</p>
          <p>Each permitted project must add all its homes beyond current law. {usesLots && "The starting calculation uses two separate medians. It does not give the median participation rate across simulations. "}The exercise cannot measure demand, permit rates or completed housing.</p>
        </details>
      </div>
      <aside aria-live="polite">
        <div className="ee-kicker">Hypothetical participation over five years</div>
        {goal ? <>
          <h3 className="el-project-result">{!goal.possible ? "Target out of reach" :
            goal.requiredPct === null ? "No applications needed" : shareText(goal.requiredPct) + " of sites needed"}</h3>
          <p>{goal.applications === null ? "A zero permit rate cannot deliver additional homes." :
            "About " + formatCount(goal.applications) + (goal.applications === 1 ? " application" : " applications") + " needed for " +
            formatCount(goal.permits) + (goal.permits === 1 ? " permitted project" : " permitted projects") + " at the assumed rate."}</p>
          {goal.applications !== null && !goal.possible && <p>The required applications exceed the available sites.</p>}
        </> : <p>Check the site inputs and the selected permit estimate.</p>}
      </aside>
    </div>
  </div>;
}
