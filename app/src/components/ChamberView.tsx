/**
 * Chamber view: districts of one chamber with each bill's median and 80%
 * range, House bill and Senate bill side by side.
 */
import { Fragment, useMemo, useState } from "react";
import type { Bundle, Chamber } from "../../lib/contract.ts";
import { chambersPresent, districtIds, districtName, statFor } from "../../lib/select.ts";
import { formatCount, summarize } from "../../lib/stats.ts";

const CHAMBER_LABEL: Record<Chamber, string> = { house: "House", senate: "Senate" };

function RangeBar({ lo, mid, hi, max }: { lo: number; mid: number; hi: number; max: number }) {
  const x = (v: number) => (v / max) * 100;
  return (
    <svg viewBox="0 0 100 10" className="rangebar" role="img" aria-label={`80% range ${formatCount(lo)} to ${formatCount(hi)}, median ${formatCount(mid)}`}>
      <line x1={x(lo)} x2={x(hi)} y1="5" y2="5" stroke="currentColor" strokeWidth="2" />
      <circle cx={x(mid)} cy="5" r="3" fill="currentColor" />
    </svg>
  );
}

export function ChamberView({ bundle }: { bundle: Bundle }) {
  const chambers = chambersPresent(bundle);
  const [chamber, setChamber] = useState<Chamber>(chambers[0] ?? "house");
  const [sortBy, setSortBy] = useState<string>("district");
  const scenarios = bundle.manifest.scenarios;

  const rows = useMemo(() => {
    const r = districtIds(bundle, chamber).map((id) => ({
      id,
      name: districtName(bundle, chamber, id),
      stats: Object.fromEntries(scenarios.map((s) => [s.id, statFor(bundle, chamber, id, s.id)])),
    }));
    if (sortBy !== "district") r.sort((a, b) => (b.stats[sortBy]?.p50 ?? 0) - (a.stats[sortBy]?.p50 ?? 0));
    return r;
  }, [bundle, chamber, sortBy, scenarios]);

  const max = useMemo(() => Math.max(1, ...rows.flatMap((r) => Object.values(r.stats).map((s) => s.p90))), [rows]);
  const totals = useMemo(() => {
    const st = bundle.draws.state_total;
    return scenarios.map((s) => {
      const t = st?.[s.id];
      return { s, sum: t ? (Array.isArray(t) ? summarize(t) : t) : null };
    });
  }, [bundle, scenarios]);

  return (
    <>
      <p>
        Each cell gives the median and the 80% range (the 10th to the 90th percentile of the draws), in {scenarios[0]?.unit ?? "homes"}. Measure: {scenarios[0]?.measure}. {bundle.draws.mode === "draws" ? "Districts in a chamber add up to the state total in every draw." : "This bundle holds summaries only, so district numbers were not checked against the state total."}
      </p>

      <section aria-label="State totals" className="grid2">
        {totals.map(({ s, sum }) => (
          <div className="card" key={s.id}>
            <h2>{s.bill}</h2>
            <p className="small">{s.label}</p>
            {sum ? <p className="big">{formatCount(sum.p50)} <span className="small">80% range {formatCount(sum.p10)} to {formatCount(sum.p90)}</span></p> : <p>State total not supplied.</p>}
            <p className="small">State total, {s.measure.toLowerCase()}.</p>
          </div>
        ))}
      </section>

      <div className="controls">
        <fieldset>
          <legend>Chamber</legend>
          {chambers.map((c) => (
            <label key={c}>
              <input type="radio" name="chamber" checked={chamber === c} onChange={() => setChamber(c)} /> {CHAMBER_LABEL[c]} ({districtIds(bundle, c).length} districts)
            </label>
          ))}
        </fieldset>
        <label>
          Sort by{" "}
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="district">District number</option>
            {scenarios.map((s) => <option key={s.id} value={s.id}>{s.bill} median, highest first</option>)}
          </select>
        </label>
      </div>

      <div className="tablewrap">
        <table>
          <caption>{CHAMBER_LABEL[chamber]} districts: median and 80% range by bill</caption>
          <thead>
            <tr>
              <th scope="col" rowSpan={2}>District</th>
              {scenarios.map((s) => <th scope="colgroup" colSpan={3} key={s.id}>{s.bill}</th>)}
              {scenarios.length === 2 && <th scope="col" rowSpan={2}>Difference in medians ({scenarios[1]?.bill} minus {scenarios[0]?.bill})</th>}
            </tr>
            <tr>
              {scenarios.map((s) => (
                <Fragment key={s.id}>
                  <th scope="col">Median</th>
                  <th scope="col">80% range</th>
                  <th scope="col"><span className="vh">Range chart</span></th>
                </Fragment>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <th scope="row">{r.name}</th>
                {scenarios.map((s) => {
                  const st = r.stats[s.id]!;
                  return (
                    <Fragment key={s.id}>
                      <td className="num">{formatCount(st.p50)}</td>
                      <td className="num">{formatCount(st.p10)} to {formatCount(st.p90)}</td>
                      <td><RangeBar lo={st.p10} mid={st.p50} hi={st.p90} max={max} /></td>
                    </Fragment>
                  );
                })}
                {scenarios.length === 2 && (() => {
                  const d = r.stats[scenarios[1]!.id]!.p50 - r.stats[scenarios[0]!.id]!.p50;
                  return <td className="num">{d > 0 ? "+" : ""}{formatCount(d)}</td>;
                })()}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bundle.manifest.note && <p className="note">{bundle.manifest.note}</p>}
      <p className="note">Medians of different districts do not add to the state median; the draws do. Benefit is shown by district, not by party or vote.</p>
    </>
  );
}
