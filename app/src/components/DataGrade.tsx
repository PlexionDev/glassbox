/**
 * The A, B or C data grade (D-535; funder item 3): how much local data sits under a state's figures. DataGradeCard shows
 * one state's grade with each kind of local data and the rule; DataGradeTable lists every working state's grade with
 * the same kinds as columns. Both read bundles/index.json (app/scripts/build-index.ts works the grade out from the
 * files in each state's folder; app/lib/coverage.ts dataGradeOf holds the rule). The grade is a fact about data, never
 * a judgment of the state.
 *
 * RangeHoldTable (D-535; econometrician item 5): how the state and county ranges held in calm and bust years, from
 * results already on record (app/lib/rangeHold.ts).
 */
import { GRADE_RULE, GRADE_WORDS, basisText, gradeShort, paOnlyNote, type CoverageIndex, type DataGrade, type IndexState } from "../../lib/coverage.ts";
import type { DisplayFiguresFile } from "../../lib/displayFigures.ts";
import { holdSummary, rangeHold } from "../../lib/rangeHold.ts";
import { namedCodes } from "../../lib/plain.ts";

const MARK: Record<"yes" | "no" | "held" | "n/a", string> = { yes: "Yes", no: "No", held: "Held for testing", "n/a": "Does not apply" };

export function DataGradeCard({ name, abbr, grade }: { name: string; abbr: string; grade: DataGrade }) {
  const parcels = grade.layers.find((l) => l.id === "parcel_lots");
  return (
    <section className="panel data-grade" aria-labelledby="grade-title" data-grade={grade.grade}>
      <h2 id="grade-title">Data grade {grade.grade}: {name}</h2>
      <p><strong>{gradeShort(grade)}</strong> ({GRADE_WORDS[grade.grade]}).</p>
      <p className="step-note">The grade counts the kinds of local data used. It does not measure forecast accuracy or tell you how many counties have each input.</p>
      {parcels?.status === "yes" && <p><strong>Local parcel records</strong> · {parcels.detail}</p>}
      <p data-grade-basis>Based on: {basisText(grade)}.</p>
      <div className="table-wrap"><table className="data-table">
        <caption>Local data under {name}'s figures</caption>
        <thead><tr><th scope="col">What sits under the figures</th><th scope="col">Under the figures?</th><th scope="col">Counted in the grade?</th><th scope="col">What the files hold</th></tr></thead>
        <tbody>{grade.layers.map((l) => <tr key={l.id} data-layer={l.id} data-status={l.status} data-counted={l.counted ? "yes" : "no"}><th scope="row">{l.label}</th><td>{MARK[l.status]}</td><td>{l.counted ? "Yes: local data" : "No: a result, not data"}</td><td>{l.detail}</td></tr>)}</tbody>
      </table></div>
      {abbr !== "PA" && <p data-pa-only>{paOnlyNote(name, grade)}</p>}
      <p className="step-note">{GRADE_RULE}</p>
    </section>
  );
}

export function DataGradeTable({ index, base }: { index: CoverageIndex; base: string }) {
  const states = index.states.filter((s): s is IndexState & { grade: DataGrade } => !!s.grade);
  if (!states.length) return null;
  const kinds = states[0]!.grade.layers.map((l) => ({ id: l.id, label: l.counted ? l.label : `${l.label} (a result, not counted)` }));
  return (
    <section className="panel data-grades" aria-labelledby="grades-title" id="data-grades">
      <h2 id="grades-title">Data grades for every state with results</h2>
      <p className="step-note">{GRADE_RULE}</p>
      <div className="table-wrap"><table className="data-table">
        <caption>Data grade and the local data under each state's figures</caption>
        <thead><tr><th scope="col">State</th><th scope="col">Data grade</th>{kinds.map((k) => <th scope="col" key={k.id}>{k.label}</th>)}</tr></thead>
        <tbody>{states.map((s) => <tr key={s.abbr} data-state={s.abbr} data-grade={s.grade.grade}>
          <th scope="row"><a href={s.abbr === "PA" ? `${base}workspace/?state=PA` : `${base}states/?state=${s.abbr}`}>{s.name}</a></th>
          <td><strong>{s.grade.grade}</strong><br /><span className="step-note" data-grade-basis>{gradeShort(s.grade).replace(/^Data grade \w: /, "")}</span></td>
          {s.grade.layers.map((l) => <td key={l.id} title={l.detail}>{MARK[l.status]}{l.id === "parcel_lots" && l.status === "yes" && <span className="step-note"> · {l.detail}</span>}</td>)}
        </tr>)}</tbody>
      </table></div>
      {index.not_covered && index.not_covered.length > 0 && <p className="step-note">States without bill and reform results on this site yet have no data grade; the national map shows their current-law path.</p>}
    </section>
  );
}

export function RangeHoldTable({ figs }: { figs: DisplayFiguresFile | null }) {
  const rows = rangeHold(figs);
  if (!rows) return null;
  return (
    <section className="panel range-hold" aria-labelledby="hold-title" id="range-hold">
      <h2 id="hold-title">How the ranges held in calm and bust years</h2>
      <p className="step-note">Each range aims to hold the real five-year count four times in five. Back-tests set a range at a past start year and checked the count that followed. Results already on record; nothing was rescored for this table.</p>
      <div className="table-wrap"><table className="data-table">
        <caption>Share of real five-year counts inside the range</caption>
        <thead><tr><th scope="col">Years tested</th><th scope="col">State ranges</th><th scope="col">County ranges</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id} data-row={r.id}>
          <th scope="row">{r.label}<br /><span className="step-note">{r.years}{r.note ? ` ${r.note}` : ""}</span></th>
          <td data-src={r.state.cite} title={namedCodes(r.state.cite)}><strong>{r.state.text}</strong> of {r.state.n} state windows: {r.state.reading}</td>
          <td data-src={r.county.cite} title={namedCodes(r.county.cite)}><strong>{r.county.text}</strong> of {r.county.n} county windows: {r.county.reading}</td>
        </tr>)}</tbody>
      </table></div>
      <p>{holdSummary(rows)}</p>
    </section>
  );
}
