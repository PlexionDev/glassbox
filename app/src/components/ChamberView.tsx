/**
 * Chamber view: districts of one chamber with each bill's median and range, House bill and Senate bill side by side.
 */
import { Fragment, useMemo, useState } from "react";
import type { Bundle, Chamber } from "../../lib/contract.ts";
import { DISTRICT_CAVEAT, showDistrictCaveat, chambersPresent, detailFor, differenceFor, differencesOf, districtIds, districtName, statFor } from "../../lib/select.ts";
import { formatCount, summarize } from "../../lib/stats.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { RangeBar } from "./RangeBar.tsx";
import { DistrictLabel, NotAssessedLines, RangeText, useScenarioMechanisms } from "./DistrictFigure.tsx";
import { RangesNote } from "./RangesNote.tsx";
import { REACH_READINGS } from "../../lib/scope.ts";
import { plainCodes } from "../../lib/plain.ts";

const CHAMBER_LABEL: Record<Chamber, string> = { house: "House", senate: "Senate" };

export function ChamberView({ bundle }: { bundle: Bundle }) {
  const chambers = chambersPresent(bundle);
  const [chamber, setChamber] = useState<Chamber>(chambers[0] ?? "house");
  const [sortBy, setSortBy] = useState<string>("district");
  const scenarios = bundle.manifest.scenarios;
  const mechanisms = useScenarioMechanisms(bundle.manifest.fixture ? null : bundle.manifest.state);
  const diffs = differencesOf(bundle);
  // without a paired difference, two bills still get the plain difference of their medians (labelled as such)
  const medianDiff = diffs.length === 0 && scenarios.length === 2;

  const rows = useMemo(() => {
    const r = districtIds(bundle, chamber).map((id) => ({
      id,
      name: districtName(bundle, chamber, id),
      stats: Object.fromEntries(scenarios.map((s) => [s.id, statFor(bundle, chamber, id, s.id)])),
    }));
    // districts the bill does not reach (0 homes in every draw, D-241) sort last, apart from districts with a range (D-205)
    const nr = (id: string) => (detailFor(bundle, chamber, id, sortBy)?.reached === false ? 1 : 0);
    if (sortBy !== "district") r.sort((a, b) => nr(a.id) - nr(b.id) || (b.stats[sortBy]?.p50 ?? 0) - (a.stats[sortBy]?.p50 ?? 0));
    return r;
  }, [bundle, chamber, sortBy, scenarios]);

  const max = useMemo(() => Math.max(1, ...rows.flatMap((r) => Object.entries(r.stats).filter(([sid]) => detailFor(bundle, chamber, r.id, sid)?.reached !== false).map(([, s]) => s.p90))), [rows, bundle, chamber]);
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
        Each row gives the median and the range. The result falls between the two ends of the range {RANGE_CHANCE}. Figures are in {scenarios[0]?.unit ?? "homes"}. Measure: {scenarios[0]?.measure}. {bundle.draws.mode === "draws" ? "Districts in a chamber add up to the state total in every draw." : bundle.draws.per_draw_check?.passed ? "Each district's range is its own (from the run's district draws); districts in a chamber add up to the state total in every draw (checked in the run)." : "This bundle holds summaries only, so district numbers were not checked against the state total."}
      </p>

      <section aria-label="State totals" className="grid-auto">
        {totals.map(({ s, sum }) => (
          <div className="panel" key={s.id}>
            <h2>{s.bill}</h2>
            <p className="text-small">{s.label}</p>
            {s.stand_in && <p><span className="badge badge-stand-in">{s.stand_in}</span></p>}
            {sum && !bundle.manifest.fixture && <DistrictLabel id={s.id} mechanisms={mechanisms} />}
            {sum ? <p>State total in {s.unit}: <RangeText s={sum} />.</p> : <p>State total not supplied.</p>}
            <p className="text-small">{s.measure}.{s.run_id ? ` Run ${s.run_id}.` : ""}</p>
            {/* D-4xx (docs lane, judging panel): the command line sits behind a closed toggle, not on the card */}
            {s.run_id && s.command && <details className="text-small"><summary>Reproduce this</summary><code>{s.command}</code></details>}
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

      <div className="table-wrap">
        {showDistrictCaveat(bundle.manifest) && <p className="text-small"><strong>{DISTRICT_CAVEAT}</strong>: each county's homes are shared out to its districts by population, with no allowance for where in the county they are built.</p>}
        <table className="data-table">
          <caption>{CHAMBER_LABEL[chamber]} districts: range and median by bill</caption>
          <thead>
            <tr>
              <th scope="col" rowSpan={2}>District</th>
              {scenarios.map((s) => <th scope="colgroup" colSpan={3} key={s.id}>{s.bill}</th>)}
              {diffs.map((x) => <th scope="col" rowSpan={2} key={x.id}>{x.label}, paired draws: range (median)</th>)}
              {medianDiff && <th scope="col" rowSpan={2}>Difference in medians ({scenarios[1]?.bill} minus {scenarios[0]?.bill})</th>}
            </tr>
            <tr>
              {scenarios.map((s) => (
                <Fragment key={s.id}>
                  <th scope="col">Range</th>
                  <th scope="col">Median</th>
                  <th scope="col"><span className="visually-hidden">Range chart</span></th>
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
                  const dt = detailFor(bundle, chamber, r.id, s.id);
                  if (dt && !dt.reached) return REACH_READINGS[s.id as keyof typeof REACH_READINGS]?.modelled === "excluded"
                    ? <td colSpan={3} key={s.id} className="text-small" data-reach="uncertain">uncertain reach: a question for counsel (no homes counted under the reading Glassbox uses)</td>
                    : <td colSpan={3} key={s.id} className="text-small">0 homes (not reached by the bill)</td>;
                  const p = dt ? `${dt.source}/homes_added_five_year` : undefined;
                  return (
                    <Fragment key={s.id}>
                      <td className="num">between <span data-path={p && `${p}/p10`} data-run={s.run_id}>{formatCount(st.p10)}</span> and <span data-path={p && `${p}/p90`} data-run={s.run_id}>{formatCount(st.p90)}</span></td>
                      <td className="num"><span data-path={p && `${p}/p50`} data-run={s.run_id}>{formatCount(st.p50)}</span></td>
                      <td><RangeBar lo={st.p10} mid={st.p50} hi={st.p90} max={max} /></td>
                    </Fragment>
                  );
                })}
                {diffs.map((x) => {
                  const st = differenceFor(bundle, x.id, chamber, r.id);
                  return <td className="num" key={x.id}>{st ? <>between {formatCount(st.p10)} and {formatCount(st.p90)} ({formatCount(st.p50)})</> : "no figure"}</td>;
                })}
                {medianDiff && (() => {
                  const d = r.stats[scenarios[1]!.id]!.p50 - r.stats[scenarios[0]!.id]!.p50;
                  return <td className="num">{d > 0 ? "+" : ""}{formatCount(d)}</td>;
                })()}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <RangesNote ranges={bundle.manifest.ranges} />
      {bundle.manifest.note && <p className="text-note">{plainCodes(bundle.manifest.note)}</p>}
      {diffs.map((x) => <p className="text-note" key={x.id}>{x.label}: {plainCodes(x.method)} Runs {x.run_ids.join(" and ")}.</p>)}
      <NotAssessedLines items={bundle.manifest.not_assessed} />
      <p className="text-note">Medians of different districts do not add to the state median. Select a district on the map page for the detached ADUs alone. Homes likely permitted are shown by district, not by party or vote; how county figures are shared out to districts is in the note above.</p>
    </>
  );
}
