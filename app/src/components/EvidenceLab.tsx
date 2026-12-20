/** One read-only view over existing release files, plus two local worksheets. */
import { useEffect, useState } from "react";
import { CYCLE_BIAS, ECONOMIES, ECONOMY_LABEL, type Economy, type Quant } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";
import { isDemoted, resultLabel } from "../../lib/resultLabels.ts";
import { reformRecord, reformTally, TIE_RULE } from "../../lib/labReforms.ts";
import type { EvidenceFile } from "../../lib/evidence.ts";
import { plainCodes } from "../../lib/plain.ts";
import { fetchReader } from "../../lib/loader.ts";
import {
  comparison, labels, labFiles, labRange, labSelection, labTabs, loadLab, localInputs, options, stressDisplay, validPolicy,
  type LabData, type LabRecord, type LabTab,
} from "../../lib/evidenceLab.ts";
import { validReturnArea } from "./selectionLinks.ts";
import { LabProject } from "./LabProject.tsx";
import { LabHistory } from "./LabHistory.tsx";
import { LabReforms } from "./LabReforms.tsx";

const reader = fetchReader(import.meta.env.BASE_URL + "bundles");
const n = (x: number) => x.toLocaleString("en-US");
const range = (q: Quant) => formatCount(q.p10) + " to " + formatCount(q.p90);
const signed = (x: number) => (x > 0 ? "+" : "") + formatCount(x);
const earlierCases = (data: LabData, record: LabRecord) => data.exhibit.cases.filter(c => c.family === record.prior?.label);

function download(data: LabData, record: LabRecord, economy: Economy) {
  const { choice, run, lever, prior, trials, sensitivity, rate } = record;
  const file = {
    policy: choice.id, title: choice.label, description: choice.description, jurisdiction: "PA",
    period: [2027, 2031], units: choice.measure, caution: choice.read_first, alternative: choice.alternative_estimate,
    selected_economy: economy, selected: comparison(record, economy), conditions: choice.conditions,
    interpretation: "Simulated changes against current law. Change compares medians with typical conditions. No causal verification. Non-typical ranges may be too narrow.",
    typical_only: { sensitivity, trials, note: "Low and high refer to input settings. For ADUs the first result is the published run. Never sum differences." },
    data_quality: choice.confidence_inputs.data, literature: lever, outside_rate: rate,
    deadline: record.id === "sb1346" ? data.clock : undefined,
    historical_version: data.exhibit.historical_version, earlier_tests: prior ?? null,
    earlier_tests_display: prior ? { ...reformTally(earlierCases(data, record)), rule: TIE_RULE } : null,
    current_evidence_limit: data.registration, run, files: labFiles,
  };
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(file, null, 2) + "\n"], { type: "application/json" }));
  link.download = "glassbox-pa-" + choice.id + "-" + economy + "-evidence.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function Assumptions({ record }: { record: LabRecord }) {
  const [index, pick] = useState(0);
  const row = record.sensitivity[index];
  const settings = record.sensitivity.map(stressDisplay);
  const selected = settings[index];
  return <section className="el-settings" aria-labelledby="el-settings-title">
    <h2 id="el-settings-title">Change one assumption</h2>
    {!row || !selected ? <p className="ee-note">No comparable one-at-a-time runs were recorded for this policy. Use the three economic scenarios above.</p> : <>
      <p className="ee-note">Typical economy only. The largest difference appears first. These changes cannot be added together.</p>
      <label className="el-field">Assumption
        <select value={index} onChange={e => pick(Number(e.target.value))}>
          {settings.map((r,i) => <option value={i} key={i}>{r.label} · {r.from} to {r.to}</option>)}
        </select>
      </label>
      <p className="ee-note el-setting-name">{selected.label}</p>
      {row.id === "adu_noise_centre" && <p className="ee-note">The published estimate keeps average demand across counties steady. Holding the middle county steady instead lets a few high-demand counties pull up the statewide estimate.</p>}
      <div className="el-stress" aria-live="polite">
        <div>{row.run && "Published · "}{selected.from}<strong>{formatCount(row.low)}</strong></div>
        <div>{row.run && "Alternative · "}{selected.to}<strong>{formatCount(row.high)}</strong></div>
        <div>Change in median<strong>{signed(row.high - row.low)}</strong></div>
      </div>
      <p className="ee-note">Additional homes permitted over five years. {row.run && row.range ?
        <>The alternative puts that count {labRange(row.range)}.</> :
        "Each figure is the median for one setting. Neither is an end of the simulated range."} Changes use unrounded counts.</p>
      {record.id === "sb1346" && <p className="ee-note">The city expansion with the Senate deadline has no result. <a href="#city-coverage">See the separate test without a deadline</a>.</p>}
    </>}
  </section>;
}

const hearing: Record<LabRecord["id"], string> = {
  hb2186: "How many owners could cover construction and financing costs at local rents? Ask for a breakdown by conversions and new buildings.",
  sb1346: "Would the 14-day rule cover the two largest cities? Ask counsel to confirm coverage before relying on a statewide count.",
  hb2185: "Which municipalities already allow duplexes? Verify the zoning assumptions before counting newly eligible sites.",
  hb2155: "How many builders would remove a parking space, and how often would that saving make another home feasible?",
  middle: "Where would the retained parking rules still prevent a second or third home?",
  tod: "Which station areas have both demand for more homes and a binding height or density limit?",
  fees: "How many local projects actually pay the assumed fee? Compare with the documented-fee scenario.",
  fees_documented: "Which local fee schedules are directly measured and which rely on estimates from neighboring areas?",
};

function EvidenceRail({ data, record }: { data: LabData; record: LabRecord }) {
  const { lever, choice, prior, sensitivity } = record;
  const { minimum, eligible_episodes } = data.registration;
  const largest = sensitivity[0];
  const cases = earlierCases(data, record);
  return <aside className="el-rail" aria-label="Evidence behind this policy">
    <div className="ee-kicker">How much can we rely on this?</div>
    <section><h3>State data coverage</h3>
      <p>In the workspace, <b>Data grade A</b> means the model uses at least four of five types of local records.</p>
      <h3>Confidence in policy inputs <span>{choice.confidence_inputs.data.grade.replace(/^./, c => c.toUpperCase())}</span></h3>
      <p>{localInputs(choice.confidence_inputs.data.reason)}.</p>
    </section>
    <section><h3>Research support <span>Grade {lever.grade}</span></h3>
      <p>This grade measures how well studies isolate the effect of the policy. {plainCodes(lever.grade_why)}</p>
      {record.id === "sb1346" && <p>The approval deadline is grade {data.clock.grade}. {plainCodes(data.clock.grade_why)}</p>}
    </section>
    <section><h3>Sensitivity</h3><p>{largest ?
      <>Changing one setting moved the typical median by as much as <b>{formatCount(Math.abs(largest.high - largest.low))} homes</b> across {sensitivity.length} comparisons.</> :
      "No matching single-setting test is available."}</p></section>
    <section><h3>Tests against past reforms</h3>
      <p>The current model has <b>{eligible_episodes} qualifying reform tests</b>.</p>
      {prior && cases.length > 0 ? <p>Earlier forecasts for this type of reform had <b>{reformRecord(cases)}</b> against assuming no effect. {TIE_RULE}</p> :
        <p>No earlier comparison is available for this type of reform.</p>}
      <details><summary>What would count?</summary>
        <p>The test needs at least {minimum.held_out_episodes} reforms set aside in {minimum.states} states, across {minimum.origin_blocks} forecast periods and {minimum.macro_episodes_covered} economic environments. Forecasts must be fixed before outcomes are known.</p>
        <p>Separate evidence is needed to isolate a law’s effect. <a href="#lab-reforms">Compare two areas</a>.</p>
      </details>
    </section>
    <section><h3>Ask at the hearing</h3>
      <p>{hearing[record.id]}</p>
    </section>
  </aside>;
}

function Sources({ record }: { record: LabRecord }) {
  const { choice, lever, rate, run } = record;
  return <div className="el-sources">
    <details><summary>Policy terms and model sources</summary>
      <p>{plainCodes(choice.description)}</p>
      {choice.sensitivity_note && <p>{plainCodes(choice.sensitivity_note)}</p>}
      <p>Run <code>{run.run_id}</code> · Model <code>{run.model_code_sha256}</code> · {run.draws == null ? "See source for draw count" : n(run.draws) + " simulations"}.</p>
      <p>Source <code>pa/answers.json</code> · <code>{choice.id}</code> · <code>conditions</code>. <a href="#verify">Reproduce the estimates</a>.</p>
    </details>
    {rate && <details><summary>Compare the modeled rate with other places</summary>
      <p>Pennsylvania · <b>{rate.model_rate_final_year}</b> {plainCodes(rate.rate_units)}.</p>
      {rate.outside.map(r => <p key={r.source}><strong>{r.rate}</strong> {plainCodes(r.units)} · {plainCodes(r.place)} · {plainCodes(r.years)}. {plainCodes(r.study)}</p>)}
      <p>Site definitions, markets and dates differ. Post-reform counts include activity that could have occurred without a change in law.</p>
    </details>}
    <details><summary>Read studies of this type of reform ({lever.studies.length})</summary>
      {lever.studies.map((s,i) => <section key={i}><h3>{s.link && /^https?:\/\//.test(s.link) ?
        <a href={s.link} target="_blank" rel="noopener noreferrer">{plainCodes(s.study)}</a> : plainCodes(s.study)}</h3>
        <p>{plainCodes(s.measured_effect)}</p>
        <p><strong>Comparison group</strong> · {plainCodes(s.comparison_group)}</p>
        <p><strong>Relevance to Pennsylvania</strong> · {plainCodes(s.transfer)}</p>
      </section>)}
    </details>
  </div>;
}

function Policy({ data, record, economy, choose }: {
  data: LabData; record: LabRecord; economy: Economy; choose: (e: Economy) => void;
}) {
  const { choice } = record;
  const { q, scale, currentLaw, change, deltaPct } = comparison(record, economy);
  const selected = choice.conditions[economy]!;
  return <div className="ee-split el-policy" data-src={"pa/answers.json#" + record.id}>
    <div>
      <div className="el-readout" aria-live="polite">
        <div className="ee-kicker">Additional homes permitted · Pennsylvania · 2027 to 2031</div>
        {isDemoted(choice) ? <p>Scenario median · {formatCount(q.p50)} additional homes permitted.</p> :
          <div className="el-range"><b>{formatCount(q.p50)}</b><span>Median estimate</span></div>}
        <p>The number of extra homes permitted under this proposal falls {labRange(q)}. A permit authorizes construction. It does not mean a home was completed.</p>
      </div>
      <p className="el-hint">Choose a row to change the economy. The vertical mark shows the median.</p>
      <div className="el-chart" role="group" aria-label="Select an economic scenario">
        <div className="el-row el-head"><span>Economy</span><span>Scale from zero to {formatCount(scale)}</span><span>Simulated range</span><span>Median</span></div>
        {ECONOMIES.map(e => {
          const r = choice.conditions[e]!.five_year;
          return <button type="button" key={e} className="el-row" data-economy={e} aria-pressed={e === economy} onClick={() => choose(e)}>
            <span>{ECONOMY_LABEL[e]}</span>
            <svg className="el-track" aria-hidden="true" viewBox="0 0 100 24" preserveAspectRatio="none">
              <line x1="0" x2="100" y1="12" y2="12" vectorEffect="non-scaling-stroke" />
              <rect x={100*r.p10/scale} y="7" width={100*(r.p90-r.p10)/scale} height="10" vectorEffect="non-scaling-stroke" />
              <path d={"M" + 100*r.p50/scale + " 2v20"} vectorEffect="non-scaling-stroke" />
            </svg>
            <span>{range(r)}</span><strong>{formatCount(r.p50)}</strong>
          </button>;
        })}
      </div>
      <div className="el-context" aria-live="polite">
        <strong>{ECONOMY_LABEL[economy]} · </strong>
        {economy !== "typical" && <>{change === 0 ? "No median change" : signed(change) + " homes" + (deltaPct === null ? "" : " (" + deltaPct.toFixed(1) + "%)")} versus typical. </>}
        Under current law, the total number of homes permitted falls {labRange(currentLaw)}. The median is {formatCount(currentLaw.p50)}.
        {economy !== "typical" && <p>{selected.same_as_typical ? "This policy reuses typical inputs in an expansion." :
          selected.stress_label ? "The downturn combines assumed stresses. It cannot isolate a single cost." :
          "The change follows the current-law scenario."} This range has no historical check and may be too narrow.</p>}
        <p>{CYCLE_BIAS} <a href="#lab-history">Check historical errors</a>.</p>
      </div>
      <Assumptions record={record} />
      <Sources record={record} />
      <div className="el-actions"><a href="#lab-project">Test project costs and participation</a>
        <button type="button" className="ee-save" onClick={() => download(data, record, economy)}>Download evidence (JSON)</button></div>
    </div>
    <EvidenceRail data={data} record={record} />
  </div>;
}

export function LabView({ data, tab }: { data: LabData; tab: LabTab }) {
  const [{policy,economy}, set] = useState(() => labSelection(location.search));
  useEffect(() => {
    if (location.protocol === "file:") return;
    const sync = () => set(labSelection(location.search));
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  const record = data.choices.find(c => c.id === policy)!;
  const { choice } = record;
  const pick = (id: string, e: Economy) => {
    if (!validPolicy(id)) return;
    set({ policy: id, economy: e });
    const params = new URLSearchParams({ state: "PA", policy: id, economy: e });
    const area = new URLSearchParams(location.search).get("returnArea");
    if (area && validReturnArea(area)) params.set("returnArea", area);
    if (location.protocol !== "file:") {
      history.replaceState(null, "", location.pathname + "?" + params + "#" + tab);
      window.dispatchEvent(new Event("glassbox:params-changed"));
    }
  };
  const isPolicy = tab === "lab" || tab === "lab-project";
  return <div className="sc-page ev-page"><div className="ee"><div className="el">
    <div className="ee-flex el-top">
      <h1>Evidence Lab</h1>
      <div className="el-actions"><a href="#past-reforms">Methods and sources</a>
        <button className="ee-save" type="button" onClick={() => window.print()}>Print this view</button></div>
    </div>
    <nav aria-label="Evidence Lab">
      {Object.entries(labTabs).map(([key,name]) => <a key={key} href={"#" + key} aria-current={tab === key ? "location" : undefined}>{name}</a>)}
    </nav>
    <h2 className="el-print">{labTabs[tab]}</h2>
    {isPolicy && <>
      <div className="el-controls">
        <label className="el-field">Pennsylvania policy
          <select value={policy} onChange={e => pick(e.target.value, economy)}>
            {["bill","reform"].map(kind => <optgroup key={kind} label={kind === "bill" ? "Past bills" : "Benchmarks"}>
              {options.filter(id => data.choices.find(c => c.id === id)!.choice.kind === kind)
                .map(id => <option key={id} value={id}>{labels[id]}</option>)}
            </optgroup>)}
          </select>
        </label>
        <div className="el-warning"><b>{isDemoted(choice) ? resultLabel(choice)?.text : "Likely high"}</b>
          {choice.kind === "bill" && " · This bill died at the end of the 2025 to 2026 session; analyzed as a proposal."}
          <div>{choice.mechanism === "adu" && "Actual permits reached about " + data.observedPct + "% of the estimate in an earlier accessory dwelling unit test. The current version has no fresh test."}
            {choice.mechanism === "parking" && " The earlier Saint Paul comparison counted all permits and could not isolate the homes added by removing parking minimums."}</div>
        </div>
      </div>
      {choice.alternative_estimate && <p className="ee-note">{plainCodes(choice.alternative_estimate)}</p>}
    </>}
    <div hidden={tab !== "lab"}><Policy key={policy} data={data} record={record} economy={economy} choose={e => pick(policy,e)} /></div>
    <div hidden={tab !== "lab-project"}>
      <LabProject key={policy} label={labels[policy] + " (" + ECONOMY_LABEL[economy].toLowerCase() + " economy)"}
        target={choice.conditions[economy]!.five_year.p50} isAdu={choice.mechanism === "adu"} fitLots={record.fitLots} />
    </div>
    <div hidden={tab !== "lab-history"}><LabHistory checks={data.checks} exhibit={data.exhibit} /></div>
    <div hidden={tab !== "lab-reforms"}><LabReforms exhibit={data.exhibit} /></div>
  </div></div></div>;
}

export function EvidenceLab({ evidence, tab }: { evidence: EvidenceFile; tab: LabTab }) {
  const [data, setData] = useState<LabData | null>(null);
  const [failed, fail] = useState(false);
  useEffect(() => {
    let disposed = false;
    Promise.all([labFiles.forecasts, labFiles.comparisons, labFiles.record, labFiles.lots].map(path => reader.json(path)))
      .then(rows => loadLab(evidence, rows[0], rows[1], rows[2], rows[3]))
      .then(rows => { if (!disposed) setData(rows); })
      .catch(() => { if (!disposed) fail(true); });
    return () => { disposed = true; };
  }, [evidence]);
  if (failed) return <p role="alert">The evidence files are missing or inconsistent. <a href="#past-reforms">Return to methods and sources</a>.</p>;
  if (!data) return <p role="status">Loading policy and historical records.</p>;
  return <LabView data={data} tab={tab} />;
}
