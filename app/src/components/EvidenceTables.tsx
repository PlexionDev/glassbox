/**
 * The evidence tables (D-532), read from app/public/bundles/evidence.json (pipeline/evidence_tables.py): measured effects
 * by lever, the pooled reform calibration, the baseline against the naive rule and the headlines beside outside
 * estimates. Shared by the Methods and evidence page, the test record page and each bill's checkable page. Every figure
 * is shown as stored in the bundle; the copy written here holds no number.
 */
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { plainCodes } from "../../lib/plain.ts";
import { dp, int, ratioWords, yesNo, type CalGroup, type CalRow, type EvidenceFile, type Lever } from "../../lib/evidence.ts";

const fig = (n: number | null | undefined) => (n === null || n === undefined ? "none" : Number.isInteger(n) ? int(n) : String(n));

export function LeverCard({ lv }: { lv: Lever }) {
  return (
    <article className="sc-test ev-lever" id={`lever-${lv.id}`} aria-labelledby={`lever-${lv.id}-h`} data-lever={lv.id}>
      <h3 id={`lever-${lv.id}-h`}>{lv.name}</h3>
      {lv.bills.length > 0 && <p>Bills that use it: {lv.bills.join(", ")}.</p>}
      <p><strong>Evidence grade {lv.grade}.</strong> {lv.grade_why}</p>
      <p><strong>The model's current central value: {lv.central_kind_plain.toLowerCase()}.</strong> {lv.central_plain}</p>
      <ul className="ev-params">
        {lv.model_parameters.map((p) => (
          <li key={p.id} data-src={`${p.file}#${p.id}`}>{p.label}: {fig(p.central)}{p.low !== null && p.high !== null ? ` (range ${fig(p.low)} to ${fig(p.high)})` : ""}, {p.units}; evidence: {p.evidence_kind}.</li>
        ))}
      </ul>
      {lv.model_vs_published && <p data-src={lv.model_vs_published.source}>{lv.model_vs_published.model_label}: {lv.model_vs_published.model_central} ({lv.model_vs_published.model_low} to {lv.model_vs_published.model_high}). Published long-run estimates, {lv.model_vs_published.published_n} studies: middle {lv.model_vs_published.published_median}, from {lv.model_vs_published.published_low} to {lv.model_vs_published.published_high}.{lv.model_vs_published.note ? ` ${lv.model_vs_published.note}` : ""}</p>}
      <div className="table-wrap">
        <table className="data-table">
          <caption>Studies behind this lever</caption>
          <thead><tr><th scope="col">Study</th><th scope="col">Place and years</th><th scope="col">Design</th><th scope="col">Comparison group</th><th scope="col">Measured effect</th><th scope="col">Range</th><th scope="col">How it carries to a new place</th><th scope="col">Evidence grade</th></tr></thead>
          <tbody>
            {lv.studies.map((s) => (
              <tr key={s.study_id} data-src={`${s.source_file}#${s.study_id}`}>
                <th scope="row">{s.link ? <a href={s.link} rel="noreferrer">{s.study}</a> : s.study}</th>
                <td>{s.place}; {s.years}</td><td>{s.design}</td><td>{s.comparison_group}</td>
                <td>{s.measured_effect}</td><td>{s.range}</td><td>{s.transfer}</td><td>{s.grade}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {lv.own_estimates.length > 0 && <ul className="ev-own">{lv.own_estimates.map((o) => <li key={o.case} data-src={o.source}>This project's own estimate: {o.text}</li>)}</ul>}
    </article>
  );
}

export function EffectsSection({ f }: { f: EvidenceFile }) {
  return (
    <section aria-labelledby="ev-effects" id="effects">
      <h2 id="ev-effects">What stands behind each reform figure</h2>
      <p>For each reform the model can run, the studies that measured its effect: how each was designed, what it compared against, what it found, and how far it carries to Pennsylvania. Beside them is the model's current central value and plainly what kind of figure it is. These are evidence placed beside the current figures; no figure was changed.</p>
      <details className="sc-how"><summary>Evidence grades</summary><ul>{Object.entries(f.effects.grades).map(([k, v]) => <li key={k}><strong>{k}</strong>: {v}</li>)}</ul></details>
      {f.effects.levers.map((lv) => <LeverCard key={lv.id} lv={lv} />)}
    </section>
  );
}

export function CalTable({ rows, caption }: { rows: CalRow[]; caption: string }) {
  return (
    <div className="table-wrap">
      <table className="data-table">
        <caption>{caption}</caption>
        <thead><tr><th scope="col">Reform</th><th scope="col">Kind</th><th scope="col">Held out of tuning</th><th scope="col">Years</th><th scope="col">Forecast range (middle)</th><th scope="col">Actual</th><th scope="col">Actual over middle</th><th scope="col">Inside the range</th><th scope="col">Reform range beat the no-reform range</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.case} data-src={r.source} title={r.role_plain}>
              <th scope="row">{r.name}</th><td>{r.family}</td><td>{yesNo(r.held_out)}</td><td>{r.years}</td>
              <td>{int(r.forecast.p10)} to {int(r.forecast.p90)} ({int(r.forecast.p50)})</td><td>{int(r.actual)}</td>
              <td>{dp(r.ratio_actual_to_middle)} ({ratioWords(r.ratio_actual_to_middle)})</td><td>{yesNo(r.inside_80)}</td><td>{yesNo(r.reform_range_beat_no_reform_range)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function GroupTable({ groups }: { groups: CalGroup[] }) {
  return (
    <div className="table-wrap">
      <table className="data-table">
        <caption>Summary</caption>
        <thead><tr><th scope="col">Group</th><th scope="col">Cases</th><th scope="col">Middle ratio, actual over middle</th><th scope="col">Inside the range</th><th scope="col">Within a factor of one and a half</th><th scope="col">Reform range beat the no-reform range</th></tr></thead>
        <tbody>
          {groups.map((g) => (
            <tr key={g.label}><th scope="row">{g.label}</th><td>{g.cases}</td><td>{dp(g.median_ratio)}</td><td>{g.inside_80} of {g.cases}</td><td>{g.within_factor_1_5} of {g.cases}</td><td>{g.beat_no_reform_range} of {g.compared_with_no_reform_range}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function CalibrationSection({ f }: { f: EvidenceFile }) {
  const c = f.calibration;
  return (
    <section aria-labelledby="ev-cal" id="calibration">
      <h2 id="ev-cal">Every reform forecast on record, pooled</h2>
      <p>Every forecast of a past reform that has already been scored, in one table. Nothing here was scored again: each row is copied from the project's approved record of results. The ratio is the actual count divided by the forecast's middle estimate: above one the model ran low, below one it ran high. A range is the span the count falls inside {RANGE_CHANCE}.</p>
      <p className="sc-fresh">{c.important}</p>
      <GroupTable groups={[...c.groups, ...c.families]} />
      <CalTable rows={c.rows} caption="Each reform forecast already scored" />
      <p data-src={c.locked_adu.source}><strong>{c.locked_adu.name}.</strong> As recorded: {c.locked_adu.result_as_recorded}. {c.locked_adu.note}</p>
      {c.adu_reading && <p data-adu-reading="1">{c.adu_reading}</p>}
    </section>
  );
}

export function BaselineSection({ f }: { f: EvidenceFile }) {
  const b = f.baseline;
  return (
    <section aria-labelledby="ev-base" id="baseline">
      <h2 id="ev-base">The no-reform baseline against a simple rule</h2>
      <p>The simple rule: {b.naive_rule}. Each row is copied from a back-test already on record; none was rerun. Lower is better for both measures; the last numeric column is the simple rule's figure minus the model's, so a positive number favours the model.</p>
      <div className="table-wrap">
        <table className="data-table">
          <caption>Model against the last three years' average</caption>
          <thead><tr><th scope="col">Level</th><th scope="col">Start years</th><th scope="col">Forecasts</th><th scope="col">Measure</th><th scope="col">Model</th><th scope="col">Simple rule</th><th scope="col">Simple rule minus model</th><th scope="col">Reading</th></tr></thead>
          <tbody>
            {b.rows.map((r, i) => (
              <tr key={i} data-src={r.source}><th scope="row">{r.level}</th><td>{r.window}</td><td>{int(r.forecasts)}</td><td>{r.metric}</td><td>{dp(r.model, 3)}</td><td>{dp(r.naive, 3)}</td><td>{dp(r.gain, 3)}</td><td>{r.verdict}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>{b.reading}</p>
      <p data-src={b.headline_check.source}>{b.headline_check.plain}</p>
    </section>
  );
}

export function OutsideSection({ f }: { f: EvidenceFile }) {
  const o = f.outside;
  return (
    <section aria-labelledby="ev-out" id="outside">
      <h2 id="ev-out">The headlines beside outside estimates</h2>
      <p>Each headline beside the published estimates it can be compared with, and why they differ. A published need is a target, not a forecast of permits. Retrieved {o.panel_retrieved}; the figures in this table are those of the runs named, as recorded when the comparison was built.</p>
      <div className="table-wrap">
        <table className="data-table">
          <caption>Headlines and published estimates</caption>
          <thead><tr><th scope="col">Headline</th><th scope="col">Model middle (range)</th><th scope="col">Published</th><th scope="col">Comparable over five years</th><th scope="col">Model over published</th><th scope="col">Why they differ</th></tr></thead>
          <tbody>
            {o.headlines.map((h, i) => (
              <tr key={i} data-src={h.source}>
                <th scope="row">{h.headline}{h.scenario_label && <span className="sc-caveat"> {h.scenario_label}</span>}</th>
                <td>{int(h.glassbox_p50)} ({int(h.glassbox_p10)} to {int(h.glassbox_p90)}), run {h.run_id}</td>
                <td>{h.published_by ? <>{h.published_link ? <a href={h.published_link} rel="noreferrer">{h.published_by}</a> : h.published_by}{h.published_date ? `, ${h.published_date}` : ""}: </> : null}{h.published}</td>
                <td>{h.comparable_five_year === null ? "not convertible" : int(h.comparable_five_year)}</td>
                <td>{h.ratio === null ? "none" : dp(h.ratio)}</td>
                <td>{plainCodes(h.gap_explained)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>No published projection of these reforms' effect in Pennsylvania or New Hampshire exists. So the table below puts the model's yearly rate per eligible lot, once the reform has ramped up, beside the rates measured in places that made the same reform.</p>
      <div className="table-wrap">
        <table className="data-table">
          <caption>Reform rates beside places that made the same reform</caption>
          <thead><tr><th scope="col">Reform figure</th><th scope="col">Model rate in the fifth year</th><th scope="col">Rates measured elsewhere</th><th scope="col">Why they differ</th></tr></thead>
          <tbody>
            {o.reform_rates.map((r) => (
              <tr key={r.choice} data-src={r.source}>
                <th scope="row">{r.label}</th><td>{r.model_rate_final_year} per thousand eligible lots a year</td>
                <td><ul>{r.outside.map((x) => <li key={x.source}>{x.place}, {x.years} ({x.study}): {x.rate}</li>)}</ul></td>
                <td>{r.gap_explained}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
