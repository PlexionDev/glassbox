/** Read-only views over the recorded policy tests and the paired Pennsylvania runs. */
import { useEffect, useState } from "react";
import { CurrentChecks } from "./CurrentChecks.tsx";
import { stressDisplay } from "../../lib/evidenceLab.ts";
import { reformOutcome, reformTally, TIE_RULE } from "../../lib/labReforms.ts";
import { formatCount } from "../../lib/stats.ts";
import { rangeBetween } from "../../lib/knownFacts.ts";
import { fetchReader } from "../../lib/loader.ts";
import { parseExhibit, triplet, type Exhibit, type Episode, type BillChoice } from "../../lib/economicEvidence.ts";
import type { EvidenceFile } from "../../lib/evidence.ts";

const base = import.meta.env.BASE_URL;
const reader = fetchReader(base + "bundles");
const source = "economic_evidence.json";
const n = (x: number) => x.toLocaleString("en-US");
const signed = (v: number) => (v > 0 ? "+" : "") + formatCount(v);
const pct = (v: number) => (v > 0 ? "+" : "") + v.toFixed(3) + "%";
const range = (v: number[]) => formatCount(v[0]!) + " to " + formatCount(v[2]!);
const pages = [
  ["past-reforms", "Past reforms"], ["city-coverage", "City coverage"],
  ["assumptions", "Assumptions"], ["current-model", "Current model"],
  ["national-results", "National results"], ["verify", "Reproduce results"],
] as const;
function selection() {
  const idx = pages.findIndex(([id]) => "#" + id === location.hash);
  return Math.max(0, idx);
}
function Scores({ f, evidence }: { f: Exhibit; evidence: EvidenceFile }) {
  const errors = evidence.baseline.rows.filter(r => r.metric.includes("mean absolute log error"));
  const state = errors.find(r => r.level === "State");
  const county = errors.find(r => r.level === "County");
  const [key, pick] = useState(() => f.cases.find(t => t.case.startsWith("raleigh_"))?.case ?? f.cases[0]!.case);
  const selected = f.cases.find(c => c.case === key)!;
  const s = f.summary;
  const tally = reformTally(f.cases);
  const paired = f.cases.filter(c => c.no_effect !== null);
  const pairedInside = paired.filter(c => c.baseline_inside).length;
  return <>
    <h2>Does adding a policy effect improve the forecast?</h2>
    <p className="ee-deck">Across {tally.n} cases kept out of tuning, the reform estimate scored better in <strong>{tally.wins}</strong>, worse in <strong>{tally.losses}</strong> and tied in <strong>{tally.ties}</strong>. {TIE_RULE}</p>
    <p>The reform range contained the observed count in {s.inside} of {s.n} cases. For the {paired.length} cases with both ranges published, the no-effect range contained it in {pairedInside} of {paired.length}. The two blind tests report a comparison score only.</p>
    <p className="ee-note">These tests used {f.historical_version}. Six counted all permitted homes. Two blind tests counted homes in buildings with two to four units. None directly tests the current model.</p>
    <div className="ee-split">
      <div>
        <table className="ee-cases">
          <caption>Choose a case to inspect its score. Lower scores are better.</caption>
          <thead><tr><th scope="col">Policy</th><th scope="col">Reform</th><th scope="col">No effect</th><th scope="col">Result</th></tr></thead>
          <tbody>{f.cases.map(c => {
            const result = reformOutcome(c);
            return <tr key={c.case} data-picked={key === c.case} data-src={c.source}>
              <th scope="row"><button type="button" aria-pressed={key === c.case} aria-controls="case-detail" onClick={() => pick(c.case)}>{c.name}</button></th>
              <td>{n(c.score)}</td><td>{n(c.baseline_score)}</td>
              <td className={"ee-" + result}>{result === "win" ? "Better" : result === "tie" ? "Tie" : "Worse"}</td>
            </tr>;
          })}</tbody>
        </table>
        <p className="ee-note">Compare the two scores within each row. The size of the housing market affects the score. A permit count alone cannot tell us what the law caused.</p>
      </div>
      <aside id="case-detail" aria-live="polite" aria-atomic="true"><CaseDetail c={selected} /></aside>
    </div>
    {state && county && <p className="ee-baseline" data-src={state.source}>
      <strong>How well does the current-law baseline perform?</strong> Across {n(state.forecasts)} state forecasts, mean absolute log error was {state.model} against {state.naive} for a three-year average. The county comparison was close ({county.model} against {county.naive}). <a href="#baseline">Inspect the baseline tests</a>.
    </p>}
    <details><summary>How robust is the comparison?</summary>
      <p>{f.design.register_n} cases counted all housing permits, fewer than the {f.design.register_minimum} required for the registered test. The {f.design.blind_n} blind city cases counted homes in two to four unit buildings under a different test. Combining them cannot change the original verdict.</p>
      <ul>{f.by_outcome.map(g => <li key={g.label}><strong>{g.label}</strong>. Median score improvement {pct(g.median_improvement_pct)} across {g.n} cases.
        The reform range covered {g.inside} observations. {g.baseline_inside === null ? "No-effect coverage is unavailable." : "The no-effect range covered " + g.baseline_inside + "."}</li>)}</ul>
      <p>Across all cases the median improvement was {pct(s.median_improvement_pct)}. Leaving one case out at a time gives medians from {s.leave_one_out_median_pct.map(pct).join(" to ")}.
        This checks whether one case drives the result. These earlier tests do not validate the current model.</p>
      <p>Improvement equals the no-effect score minus the reform score, divided by the no-effect score. We recalculate scores for every published range. For the two blind tests the calibration card gives a no-effect score without the range endpoints.</p>
      <a href="#calibration">See the complete calibration record</a>
    </details>
  </>;
}

function CaseDetail({ c }: { c: Episode }) {
  const f = c.forecast;
  const other = c.no_effect;
  const q = other?.forecast ?? f;
  const arms = [{ label: "Reform", arm: c }];
  const rows = other ? [...arms, { label: "No effect", arm: other }] : arms;
  const left = Math.min(c.actual, f.p10, q.p10);
  const x = (v: number) => 9 + 282 * (v - left) / Math.max(1, Math.max(f.p90, q.p90, c.actual) - left);
  return <>
    <div className="ee-kicker">{c.role === "blind" ? "Blind test" : "Held out of tuning"} · {c.years}</div>
    <h3>{c.name}</h3>
    <p>{c.outcome}</p>
    <p className="ee-actual"><strong>Observed {n(c.actual)}</strong> · The dot marks the observed count.</p>
    {rows.map(({ label, arm }) => {
      const forecast = arm.forecast;
      return <div className="ee-math" data-src={arm.source} key={label}>
        <strong>{label} · {n(forecast.p10)} to {n(forecast.p90)}</strong>
        <svg viewBox="0 0 300 30" aria-hidden="true" className="ee-plot">
          <line x1="9" x2="291" y1="15" y2="15" className="ee-axis" />
          <line x1={x(forecast.p10)} x2={x(forecast.p90)} y1="15" y2="15" className="ee-run" />
          <line x1={x(forecast.p50)} x2={x(forecast.p50)} y1="7" y2="23" className="ee-median" />
          <circle r="6.5" cx={x(c.actual)} cy="15" className="ee-observed" />
        </svg>
        <span>Median {n(forecast.p50)} · {arm.inside ? "Inside range" : n(arm.miss) + " " + arm.miss_side + " range"}</span>
        <b>{n(arm.width)} + {n(arm.penalty)} = {n(arm.score)}</b>
      </div>;
    })}
    {!other && <p data-src={c.score_source}><strong>No effect · Score {n(c.baseline_score)}</strong><br />The public calibration card gives the score only. We cannot tell whether that range covered the observed count.</p>}
    <p>Score = width + ten points for each unit outside the range. Lower is better.</p>
    <p>{c.difference === 0 ? "Both ranges received the same score." : reformOutcome(c) === "tie" ? "The scores differ by less than 1%, so this counts as a tie." : <>The reform score was <strong>{Math.abs(c.improvement_pct).toFixed(Math.abs(c.improvement_pct) < 1 ? 3 : 1)}% {c.difference < 0 ? "lower" : "higher"}</strong> than the no-effect score.</>} {c.settings.includes("override") && "This case used special settings."}</p>
  </>;
}
function RangeRows({ rows }: { rows: { label: string; q: number[]; src: string }[] }) {
  const max = Math.max(1, ...rows.map(r => r.q[2]!));
  return <table className="ee-ranges">
    <thead><tr><th scope="col">Area</th><th scope="col">Paired change</th><th scope="col">Median</th><th scope="col">Range</th></tr></thead>
    <tbody>{rows.map(({ label, q, src }) => <tr key={label} data-src={src}><th scope="row">{label}</th>
      <td><svg viewBox="0 0 252 25" aria-hidden="true">
        <line x1="6" x2="246" y1="12" y2="12" className="ee-axis" />
        <line x1={6 + q[0]! / max * 240} x2={6 + q[2]! / max * 240} y1="12" y2="12" className="ee-run" />
        <line x1={6 + q[1]! / max * 240} x2={6 + q[1]! / max * 240} y1="4" y2="20" className="ee-median" />
      </svg></td><td>{signed(q[1]!)}</td><td>{range(q)}</td></tr>)}</tbody>
  </table>;
}

function CityCoverage({ r }: { r: Exhibit["reach"] }) {
  const years = r.years[0] + " to " + r.years.at(-1);
  const paired = r.all_types.paired;
  return <>
    <h2>What changes if Philadelphia and Pittsburgh are covered?</h2>
    <p className="ee-deck">Including both cities in the Pennsylvania proposal adds a median of <strong>{formatCount(paired[1]!)} accessory dwelling units (ADUs)</strong> permitted statewide over {years}. The change is {rangeBetween(formatCount(paired[0]!), formatCount(paired[2]!))}. Both runs use lots with a detached house. Both leave the size limit and approval deadline off.</p>
    <div className="ee-split"><div>
      <div className="ee-kicker">Typical economy · {n(r.draws)} matched simulations</div>
      <RangeRows rows={[{ label: "Pennsylvania", q: paired, src: r.pair_pointer + "/state" },
        ...r.cities.map(c => ({ label: c.county, q: c.paired, src: r.pair_pointer + "/counties/" + c.geoid }))]} />
      <p>The change in Allegheny County reflects Pittsburgh’s inclusion. The other {r.unchanged} counties show zero change at all three reported percentiles. County medians need not sum to the statewide median.</p>
      <p><strong>Likely high.</strong> The broader count includes conversions and junior units outside the Census new-construction baseline. Permits do not establish completion.</p>
    </div><aside>
      <div className="ee-kicker">The legal question</div>
      <h3>Does home rule change the bill’s reach?</h3>
      <p>Each bill died at the end of the 2025 to 2026 session; analyzed as a proposal. Glassbox reads HB 2186 as covering both cities and SB 1346 as excluding them. Ask counsel to check that reading.</p>
      <p>The model requires both cities to be excluded when the Senate deadline is on. It rejected all {r.spread.included_failed} attempts to include them before simulation. The effect inside the cities remains unknown.</p>
      <p>Outside the cities, the separate {r.clock.days}-day deadline for detached ADUs gives {formatCount(r.clock.excluded[1]!)} additional permits, with a range of {range(r.clock.excluded)}. Do not add it to the city comparison.</p>
    </aside></div>
    <details><summary>Why subtract matched simulations?</summary>
      <p>Glassbox changes only coverage within each simulated future, subtracts its two permit counts, then finds the middle result. Subtracting the two headline medians answers a different question.</p>
      <ul>{(["excluded","included"] as const).map(k => <li key={k}>Cities {k}. Median {formatCount(r.all_types[k][1]!)} additional permits relative to current law, range {range(r.all_types[k])}. Run <code>{r.runs[k].run_id}</code>.</li>)}</ul>
      <p>Both runs use the same assumptions about accessory dwelling units. The detached-only benchmark has no published paired range for this comparison.</p>
    </details>
  </>;
}

function Sensitivity({ bills, ks }: { bills: BillChoice[]; ks: Exhibit["borrowed"] }) {
  const [id, setId] = useState(bills[0]!.id);
  const b = bills.find(a => a.id === id)!;
  const j = b.joint;
  const sorted = [...b.one_at_a_time].sort((a,z) => Math.abs(z.delta ?? 0) - Math.abs(a.delta ?? 0));
  const county = sorted.find(row => row.factor === "adu_noise_centre");
  const peak = Math.max(1, ...sorted.map(r => Math.abs(r.delta ?? 0)));
  return <>
    <div className="ee-flex"><h2>Which assumptions move the estimate?</h2>
      <div className="ee-toggle" role="group" aria-label="Pennsylvania proposal">{bills.map(k =>
        <button key={k.id} type="button" aria-pressed={b.id === k.id} onClick={() => setId(k.id)}>{k.name}</button>)}</div>
    </div>
    <div aria-live="polite">
      <p className="ee-deck"><strong>Likely high.</strong> {b.name} died at the end of the 2025 to 2026 session; analyzed as a proposal. Under typical economic conditions, the five-year median for Pennsylvania is <strong>{formatCount(b.published.p50)} additional accessory dwelling units (ADUs)</strong> permitted. The estimate is {rangeBetween(formatCount(b.published.p10), formatCount(b.published.p90))}. Both bills count conversions and junior units on lots with a detached house. Neither headline includes the house-size cap.</p>
      <div className="ee-split">
        <table className="ee-assumptions">
          <caption>Each row changes one assumption. The vertical line marks the published median. Changes are calculated before rounding.</caption>
          <thead><tr><th scope="col">Change</th><th scope="col">Shift in median</th><th scope="col">Median</th><th scope="col">Range</th></tr></thead>
          <tbody>{sorted.map(row => {
            const end = 62 + (row.delta ?? 0) / peak * 56;
            const change = stressDisplay({ id: row.factor, label: row.label, from: row.from, to: row.to });
            return <tr key={row.row} data-src={row.run_id ?? undefined}>
              <th scope="row">{change.label}<br />{change.from} to {change.to}</th>
              {row.forecast && row.delta !== null ? <>
                <td><svg viewBox="0 0 124 16" aria-hidden="true">
                  <line x1="0" y1="8" x2="124" y2="8" className="ee-axis" />
                  <line x1="62" x2="62" y1="0" y2="16" className="ee-median" />
                  <line x1="62" x2={end} y1="8" y2="8" className={row.delta < 0 ? "ee-minus" : "ee-plus"} />
                  <circle r="3.5" cx={end} cy="8" className="ee-mark" /></svg>{signed(row.delta)}</td>
                <td>{formatCount(row.forecast.p50)}</td><td>{range(triplet(row.forecast))}</td></> :
                <td colSpan={3}>No result. <a href="#city-coverage">See the separate city test</a>.</td>}
            </tr>;
          })}</tbody>
        </table>
        <aside>
          {county?.forecast && county.delta !== null && <div data-src={county.run_id ?? undefined}>
            <div className="ee-kicker">What moves the estimate most?</div>
            <h3>{signed(county.delta)} permits with the earlier county rule</h3>
            <p>A few counties can see unusually high ADU demand. The earlier rule kept the typical county unchanged, so those high values raised the statewide total. The published rule keeps the average multiplier at one. It scales down the other counties to balance the high values.</p>
            <p>The team adopted the average after seeing the results. With the earlier rule the median is {formatCount(county.forecast.p50)}, with a range of {range(triplet(county.forecast))}.</p>
          </div>}
          <div className="ee-kicker">When assumptions change together</div>
          <h3>{formatCount(j.min)} to {formatCount(j.max)} additional permits</h3>
          <p>The medians span this range across {j.done} completed combinations out of {j.planned}. Only {j.within_10pct} sit within 10% of the published median.</p>
          <p>The choices have no assigned probabilities. Each row shows the range for four of every five simulated futures at that setting.</p>
          <p>Adding the separate changes can miss the combined median by as much as <strong>{formatCount(Math.max(Math.abs(j.nonadditivity.min), Math.abs(j.nonadditivity.max)))}</strong> permits. Simulation noise and how medians behave both matter.</p>
          {b.failed > 0 && <p>{b.failed} of {b.planned} planned runs failed, all with the two cities included. Their results remain unknown.</p>}
        </aside>
      </div>
    </div>
    <h3>How to read the county assumptions</h3>
    <p className="ee-note">Pooling uses the state pattern to help estimate eligible lots in a county. Turning it off relies on the county alone. The spread controls how far counties can differ from each other. <a href="#choices">See all modeling choices</a>.</p>
    <div className="ee-baseline" data-src={ks.source}>
      <h3>What if a state has to borrow data?</h3>
      <p>Kansas uses California permit data to estimate how much financial returns vary across projects. Its detached ADU benchmark is likely high. The five-year increase in permits is {rangeBetween(formatCount(ks.before.p10), formatCount(ks.before.p90))}.</p>
      <p>Holding that input fixed at five different values narrowed the range by about <strong>{Math.round(100 * ks.measured_reduction)}%</strong> in the reruns. A shortcut put the change at {Math.round(100 * ks.estimated_reduction)}%.
        Across {ks.tested} reforms, the shortcut came within ten percentage points only {ks.within_ten_points === 1 ? "once" : n(ks.within_ten_points) + " times"}. This measures sensitivity. It cannot tell us what local data would show. <a href={base + "data-value/"}>Explore the Kansas evidence</a>.</p>
    </div>
  </>;
}
function Replication({ f }: { f: Exhibit }) {
  return <>
    <h2>Reproduce the evidence on your computer</h2>
    <p className="ee-deck">Start from a clean checkout at the revision you want to verify. The first check runs offline with Python 3.11 or later. The other commands use the project’s pinned tools.</p>
    <div className="ee-split"><div className="ee-commands">
      <h3>Verify the saved results</h3>
      <code>make verify-evidence</code>
      <p>Recalculate scores for published ranges, verify the two blind comparison scores against the calibration card, check the paired city comparison and match published statewide and district ranges to their recorded sources. A mismatch stops the check.</p>
      <h3>Rebuild from the small sample inputs</h3>
      <code>make setup &amp;&amp; make replay</code>
      <p>Rerun Pennsylvania and New Hampshire with the sample data. Compare Rhode Island separately. The Rhode Island sample lacks district assignments. Some reform estimates differ in all three states.</p>
      <h3>Check SB 1346 statewide and by county</h3>
      <code>make replay-senate</code>
      <p>After setup, rerun both Senate versions with the original city exclusions. Inspect each difference from the published estimates. No districts are estimated.</p>
      <h3>Check the current model</h3>
      <code>make validate-current</code>
      <p>After setup, rebuild the sample data in a separate folder. Check the 18 sample windows, the current trend calculation and the fee response. The national historical study covers 282 windows. <a href="#current-model">See the limits</a>.</p>
      <h3>Rebuild the national tables</h3>
      <code>make national-tables</code>
      <p>Recover state, county and district estimates from saved results. This check needs no input archive and does not rerun the simulations.</p>
      <h3>Share an offline copy</h3>
      <code>make review-kit</code>
      <p>Get all three tables and the 282 historical comparisons in a ZIP. Unzip it and run <code>python3 -BS verify.py</code> to check the figures with Python alone. The kit excludes the original data archive.</p>
      <h3>Repeat all 53 simulations</h3>
      <p><a href="https://glassbox-replication.pages.dev/" rel="noreferrer">Download the original inputs and SHA-256 checksum</a>. Check the file against <code>docs/REPLAY_NATIONAL.md</code>. After <code>make setup</code>, run this command from the repository root. Change the path if you saved the file outside Downloads.</p>
      <code>make verify-release NATIONAL_ARCHIVE="$HOME/Downloads/glassbox-replication-v1.0.0.tar.gz"</code>
      <p>Rerun 49 states, DC and three Pennsylvania proposals, check every published table and repeat the historical study.</p>
      <h3>Audit one state</h3>
      <code>python3 -m tools.verify_published --state WY</code>
      <p>This checks Wyoming’s reported figures against saved results. Replace WY with another covered state’s abbreviation to check that state.</p>
    </div><aside>
      <div className="ee-kicker">What passes this check?</div>
      <p>For Pennsylvania and New Hampshire, a successful replay matches the saved five-year sample figures. Run IDs and complete files can differ. For reform scenarios the sample uses fewer inputs than the published run, and district estimates can move substantially.</p>
      <p>The two-city calculation uses recorded paired simulations. The Senate replay keeps the city exclusions. It cannot recover district estimates without the geographic inputs.</p>
      <p>See <code>docs/REPLICATION.md</code> for scope, exact commands and prerequisites.</p>
      <p>Model code <code>{f.model_code_sha256}</code></p>
    </aside></div>
    <details><summary>Input files and fingerprints</summary>
      <ul>{Object.entries({ ...f.sources, ...f.reach.sources }).map(([path,digest]) => <li key={path}>{path} <code>{digest}</code></li>)}</ul>
    </details>
  </>;
}

export function EconomicEvidence({ evidence }: { evidence: EvidenceFile }) {
  const [f, setF] = useState<Exhibit>();
  const [err, setErr] = useState(false);
  const [active, setActive] = useState(selection);
  useEffect(() => {
    const pick = () => {
      if (pages.some(([id]) => location.hash === "#" + id) || !location.hash) setActive(selection());
    };
    window.addEventListener("hashchange", pick);
    return () => window.removeEventListener("hashchange", pick);
  }, []);
  useEffect(() => {
    let mounted = true;
    reader.json(source).then(x => parseExhibit(x, evidence)).then(d => {
      if (mounted) setF(d);
    }).catch(() => { if (mounted) setErr(true); });
    return () => { mounted = false; };
  }, [evidence]);
  return <section className="ee" aria-label="Policy evidence" data-src={source}>
    <nav aria-label="Evidence views">
      <a href="#lab">Evidence Lab</a>
      {pages.map(([key,label],i) => <a href={"#" + key} key={key} aria-current={active === i ? "location" : undefined}>{label}</a>)}
      <a className="ee-download" href={base + "bundles/" + (active === 3 || active === 4 ? "current_checks.json" : source)} download>Download data (JSON)</a>
    </nav>
    {err ? <p role="alert">The supporting records are missing or out of sync. The original tables follow below.</p> :
      !f ? <p role="status">Loading comparison records.</p> :
      active === 0 ? <Scores f={f} evidence={evidence} /> : active === 1 ? <CityCoverage r={f.reach} /> :
      active === 2 ? <Sensitivity bills={f.bills} ks={f.borrowed} /> :
      active === 3 || active === 4 ? <CurrentChecks borrowed={f.borrowed} national={active === 4} model={f.model_code_sha256} /> : <Replication f={f} />}
  </section>;
}
