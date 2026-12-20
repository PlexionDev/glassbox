/** Publication, dated forecast record and retrospective replay share a release snapshot. */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { TrendReview, type TrendData } from "./TrendReview.tsx";

const base = import.meta.env.BASE_URL + "bundles/";
const reader = fetchReader(base);
const label = {
  adu: "Detached accessory homes", middle: "Missing middle", parking: "Parking reform",
  tod: "Transit density", fees: "Fee cut from $50,000", fees_documented: "Fee cut using local estimates",
};
const levels = { T1: "Statewide parcel and zoning maps", T2: "Statewide parcel or land use maps with no statewide zoning map",
  T3: "Some counties publish parcel data. There is no statewide map", T4: "National inputs and statewide averages" };
const keys = Object.keys(label) as (keyof typeof label)[];
type Triplet = [number, number, number];
type Region = {
  abbr: string; name: string; tier: keyof typeof levels; counties: number; districts: number;
  official: string; run_id: string; fixed: string;
  q: Partial<Record<keyof typeof label, Triplet>> & {baseline: Triplet};
};
type National = { proposals: {bill: string; run: string; q: Triplet}[]; states: Region[]; benchmarks: number; county_ids: number; districts: number;
  matches: { state: number; county: number; district: number }; years: number[] };
type Checks = TrendData & { version: number; national: National; fees: { model_code_sha256: string } };

function read(value: unknown, model: string) {
  const f = value as Checks;
  const states = f.national.states;
  const ids = new Set(states.map(r => r.abbr));
  if (f.version !== 1 || f.fees.model_code_sha256 !== model || f.national.years.join() !== "2027,2028,2029,2030,2031"
    || states.length !== 50 || ids.size !== 50 || ids.has("MT") || !ids.has("PA") || !ids.has("DC")
    || f.fees.evidence_limit.eligible_episodes !== 0 || f.trend.rows.length !== 18) throw Error("Different release");
  for (const r of states) {
    if (!r.q.baseline || !levels[r.tier]) throw Error("Missing reference");
    for (const k of keys) {
      const needed = k === "fees_documented" ? ["PA","TX"].includes(r.abbr) :
        !(k === "tod" && ["CO","OH"].includes(r.abbr));
      if (!!r.q[k] !== needed) throw Error("Unexpected availability");
    }
    for (const q of Object.values(r.q)) {
      if (q.length !== 3 || !q.every(Number.isSafeInteger) || q[0] > q[1] || q[1] > q[2]) throw Error("Invalid range");
    }
  }
  for (const state of ["PA","NH","RI"] as const) {
    const rows = f.trend.rows.filter(r => r.state === state);
    const fee = f.fees.states[state.toLowerCase() as "pa"|"nh"|"ri"];
    if (rows.length !== 6 || rows.some((r,i) => r.cutoff !== 2014+i || r.p10 > r.p50 || r.p50 > r.p90 ||
        ![r.p10,r.p50,r.p90,r.actual].every(Number.isFinite)) || !f.trend.summary[state]
        || !fee.fee_response_reconstructed.range || !fee.published_statewide.fee_benchmark) throw Error("Missing check");
  }
  return f;
}

const n = (v: number) => v.toLocaleString("en-US");
const band = (q: Triplet) => n(q[0]) + " to " + n(q[2]);

// Assemble the statewide spreadsheet on demand from the same validated numbers.
// Only numeric cells and controlled identifiers are allowed in this export.
function exportStates(data: National) {
  const lines = ["state,scenario,pa_bill,measure,unit,start_year,end_year,economy,p10,p50,p90,run_id"];
  const append = (abbr: string, key: string, bill: string, q: Triplet, run: string) => {
    if (!/^[A-Z]{2}$/.test(abbr) || !/^[a-f0-9]{12}$/.test(run) || !/^(|[hs]b[0-9]{4})$/.test(bill)
      || q.length !== 3 || !q.every(Number.isSafeInteger)) throw Error("Unknown state record");
    const measure = key === "baseline" ? "current_law_total" : "increment_vs_baseline";
    lines.push([abbr,key,bill,measure,"housing_units_authorized",2027,2031,"typical",...q,run].join(","));
  };
  for (const r of [...data.states].sort((a,b) => a.abbr.localeCompare(b.abbr))) {
    for (const k of ["baseline", ...keys] as const) {
      const q = r.q[k];
      if (q) append(r.abbr,k,r.abbr === "PA" && k === "parking" ? "hb2155" : "",q,r.run_id);
    }
    if (r.abbr === "PA") for (const p of data.proposals) append("PA",p.bill,p.bill,p.q,p.run);
  }
  const url = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "national_state.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 30000);
}

function NationalResults({ data }: { data: National }) {
  const [state, pick] = useState("PA");
  const r = data.states.find(s => s.abbr === state)!;
  const total = r.q.baseline;
  const m = data.matches;
  const fixed = new Date(r.fixed + "T00:00:00Z").toLocaleDateString("en-US",
    { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  const max = Math.max(1, ...keys.map(k => r.q[k]?.[2] ?? 0));
  const x = (v: number) => 7 + 238*v/max;
  return <>
    <div className="ee-flex">
      <h2>What could change in each state?</h2>
      <label className="ee-choose">State or DC
        <select value={state} onChange={e => pick(e.target.value)}>
          {data.states.map(s => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
        </select>
      </label>
    </div>
    <p className="ee-deck" aria-live="polite">Under current law, Glassbox estimates <strong>{band(total)} homes permitted</strong> in {r.name} from 2027 to 2031 {RANGE_CHANCE}. The median is {n(total[1])}. Permits are authorizations. Some homes may never be built.</p>
    <div className="ee-split">
      <div>
        <table className="ee-ranges" data-src={r.run_id}>
          <caption>Additional homes permitted over five years · Typical economy · Each policy on its own</caption>
          <thead><tr><th scope="col">Policy</th><th scope="col">Additional homes</th><th scope="col">Median</th><th scope="col">Range</th></tr></thead>
          <tbody>{keys.map(k => {
            const q = r.q[k];
            if (!q && k === "fees_documented") return null;
            return <tr key={k}><th scope="row">{label[k]}</th>
              {q ? <>
                <td><svg viewBox="0 0 252 24" aria-hidden="true">
                  <line x1="7" x2="245" y1="12" y2="12" className="ee-axis" />
                  <line x1={x(q[0])} x2={x(q[2])} y1="12" y2="12" className="ee-run" />
                  <line x1={x(q[1])} x2={x(q[1])} y1="4" y2="20" className="ee-median" />
                </svg></td><td>{n(q[1])}</td><td>{band(q)}</td>
              </> : <td colSpan={3} className="ee-gap">No estimate. Rail stop data are missing.</td>}
            </tr>;
          })}</tbody>
        </table>
        <p className="ee-note"><span className="ee-line-key">The line spans the middle four of every five simulations. The tick marks the median. </span> A zero can reflect rounding or limited modeled change. It cannot tell you whether the law applies. Keep these scenarios separate.</p>
        <p className="ee-note">Both fee scenarios halve the fee per home. The first starts at a hypothetical $50,000. Where available, the second combines local schedules with estimates from similar places. <a href="#current-model">Check the three sample states</a>.</p>
      </div>
      <aside>
        <div className="ee-kicker">{r.name} · Data coverage</div>
        <h3>{n(r.counties)} county IDs · {n(r.districts)} districts</h3>
        <p>{levels[r.tier]}. Coverage can vary within a state.</p>
        <p>Accessory home and missing middle estimates may run high. Parking and transit effects lack direct tests. Fee estimates fell short of a research benchmark.</p>
        <h3>Can the result be traced?</h3>
        <p>The saved figures from the website and the original state command match. The current-law range matches the forecast recorded on {fixed}. Its five-year outcome is due for review in June 2032.</p>
        <dl><div><dt>Website run</dt><dd>{r.run_id}</dd></div><div><dt>State run</dt><dd>{r.official}</dd></div></dl>
      </aside>
    </div>
    <p className="ee-baseline"><strong>49 states and DC.</strong> {data.benchmarks} of 250 benchmark estimates are available. Montana is outside coverage. Colorado and Ohio lack transit results. <button type="button" className="ee-save" onClick={() => exportStates(data)}>Download state estimates (CSV)</button></p>
    <details><summary>What did the national check verify?</summary>
      <p>Rebuilding the published tables matched {n(m.state + m.county + m.district)} saved values across state results, {n(data.county_ids)} county IDs and {n(data.districts)} state legislative districts. Some counties are missing. Four IDs ending in 000 need a geographic crosswalk.</p>
      <p>Use <code>make national-tables</code> to rebuild all three levels. Repeating the original simulations requires the release inputs. Matching the saved numbers cannot establish forecast accuracy. <a href="#verify">See the replication steps</a>.</p>
    </details>
  </>;
}

export function CurrentChecks({ national, model }: { national: boolean; model: string }) {
  const [state, set] = useState<Checks | "error">();
  useEffect(() => {
    let active = true;
    reader.json("current_checks.json").then(x => read(x, model)).then(v => {
      if (active) set(v);
    }).catch(() => { if (active) set("error"); });
    return () => { active = false; };
  }, [model]);
  if (!state) return <p role="status">Loading model checks.</p>;
  if (state === "error") return <p role="alert">These records are missing or out of date. The original tables follow below.</p>;
  return <div data-src="current_checks.json">{national ? <NationalResults data={state.national} /> : <TrendReview f={state} />}</div>;
}
