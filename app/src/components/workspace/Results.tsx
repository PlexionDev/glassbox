/**
 * Results for the area and policy in scope (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8; Phase F): the funnel stages the
 * model outputs, the three-part story, the charts (fan chart, policy against the current path, homes by building type,
 * sensitivity, economies, two policies side by side; the ranked areas are in the map panel), the "why this number" chain
 * from the run's own trace, the Five Lenses and the accuracy of this kind of result (with the failed blind tests).
 * Every figure is read as stored (lib/results.ts, lib/accuracy.ts, lib/levers.ts); a missing one says "not available".
 * Figures under changed settings are marked "your assumptions"; parts that exist for official settings only say so.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { parseScorecard, tally, type ScorecardFile } from "../../../lib/scorecard.ts";
import { ECONOMY_LABEL, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import { MECHANISM, MECHANISM_LABEL, ROLE_LABEL, accuracyFor, caseName, type AccuracyFile, type AccuracyRow } from "../../../lib/accuracy.ts";
import { namedCodes, plainCodes } from "../../../lib/plain.ts";
import { MIDDLE_WHY_NOTE, storyLines, type ResultKind } from "../../../lib/results.ts";
import { formatCount } from "../../../lib/stats.ts";
import { citeSource, series, triple, type ForecastSeries, type Q, type WorkspaceFile } from "../../../lib/workspace.ts";
import { BandChart, RangeRows, Tornado } from "./Charts.tsx";
import { PanelSources } from "./Sources.tsx";
import { AllHomesCaveat, HeldOutLine } from "./RangeContext.tsx";
import { FunnelStages, LensStrip } from "./Funnel.tsx";
import type { FunnelViewPick, LensPick } from "../../../lib/funnel.ts";

const scoreReader = fetchReader(`${import.meta.env.BASE_URL}bundles`);
/** D-427: the test record's counts (bundles/scorecard.json), so this panel and the test record page say the same. */
function useScorecard(): ScorecardFile | null {
  const [f, setF] = useState<ScorecardFile | null>(null);
  useEffect(() => { scoreReader.json("scorecard.json").then((x) => setF(parseScorecard(x))).catch(() => setF(null)); }, []);
  return f;
}
function recordLine(f: ScorecardFile | null): string {
  if (!f) return "Every test written down in advance and scored once, passes and fails alike, is on the";
  const n = tally(f);
  return `All ${n.scored} tests written down in advance and scored once so far (${n.Pass} passed, ${n.Fail} failed, ${n["Not enough evidence"]} gave not enough evidence), and ${n.waiting} waiting for data, are on the`;
}

export interface CompareSide { label: string; q: Q | null; src: string; kind: ResultKind; note?: string }

export function Results({ answers, choice, policyLabel, kind, forecast, w, economy, area, years, lots, byEconomy, compare, compareOptions, compareId, onCompare, accuracy, district, scopeNote, f5 }: {
  answers: AnswersFile; choice: Choice | null; policyLabel: string | null; kind: ResultKind; forecast: ForecastSeries | null; w: WorkspaceFile | null;
  economy: Economy; area: string; years: number[];
  lots: { q: Q | null; text: string | null; src: string };
  byEconomy: { economy: Economy; q: Q | null; src: string; note?: string }[];
  compare: CompareSide[]; compareOptions: { id: string; label: string }[]; compareId: string; onCompare: (id: string) => void;
  accuracy: AccuracyFile; district: boolean; scopeNote: string | null;
  /** The freeze-5 funnel and lenses for the area in scope (D-392); null outside Pennsylvania or while the area's files load. */
  f5?: { funnel: FunnelViewPick; lens: LensPick | null } | null;
}) {
  const yours = kind !== "official";
  const tag = yours ? " (your assumptions)" : "";
  const src = (c: Parameters<typeof citeSource>[1]) => (w && c ? citeSource(w, c) : "");
  const added = triple(forecast?.addedFive ?? null);
  const allowed = f5?.funnel.ok ? f5.funnel.view.stages[0]! : null;
  const story = storyLines({ policy: policyLabel, allowed: allowed ? `${allowed.headline} ${allowed.detail ?? ""}`.trim() : null, lotsText: lots.text ?? (lots.q ? `about ${formatCount(lots.q[1])} eligible single-family lots (${formatCount(lots.q[0])} to ${formatCount(lots.q[2])})` : null), built: added, area, kind, mechanism: choice?.mechanism ?? null, notAvailable: forecast?.notAvailable ?? choice?.not_available ?? null });
  const addY = series(forecast?.addedByYear ?? null);
  const curY = series(forecast?.currentByYear ?? null);
  const polY = series(forecast?.withPolicyByYear ?? null);
  const mech = choice ? MECHANISM[choice.scenario] ?? null : null;
  const acc = accuracyFor(accuracy, mech);
  const record = useScorecard();
  const types = choice?.separate_lines.filter((s) => s.in_headline) ?? [];
  const steps = choice?.math.steps.filter((s) => !/\[object Object\]/.test(s.value)) ?? [];
  return (
    <div className="ws-results">
      {f5 && <section className="ws-res-block" aria-labelledby="ws-rf">
        <h3 id="ws-rf" className="ws-h3">From unlocked to likely permitted{tag}</h3>
        <FunnelStages pick={f5.funnel} />
      </section>}

      <section className="ws-res-block" aria-labelledby="ws-rs">
        <h3 id="ws-rs" className="ws-h3">The story in three parts</h3>
        <ol className="ws-story">{story.map((s) => <li key={s}>{s}</li>)}</ol>
      </section>

      <section className="ws-res-block ws-res-charts" aria-labelledby="ws-rc">
        <h3 id="ws-rc" tabIndex={-1} className="ws-h3">Charts</h3>
        <div className="ws-chart-grid">
          <div>
            <h4 className="ws-h4">Added homes by year, with the range{tag}</h4>
            {addY ? <BandChart title="Added homes by year" years={years} lines={[{ label: `Added homes${policyLabel ? `, ${policyLabel}` : ""}`, q: addY, cls: "ws-c-pol", src: src(forecast?.addedByYear ?? null) }]} />
              : <p className="ws-na">{forecast?.notAvailable ? forecast.notAvailable : policyLabel ? `${yours ? "Stored year by year for the state only under changed settings; the five-year figures are above" : "The runs report no figure for this area and economy"}.` : "Choose a policy."}</p>}
          </div>
          <div>
            <h4 className="ws-h4">With the policy against the current path{tag}</h4>
            {curY && polY ? <BandChart title="With the policy against the current path" years={years} lines={[{ label: "If nothing changes", q: curY, cls: "ws-c-cur", src: src(forecast?.currentByYear ?? null) }, { label: `With ${policyLabel}${tag}`, q: polY, cls: "ws-c-pol", src: src(forecast?.withPolicyByYear ?? null) }]} />
              : <p className="ws-na">{forecast?.notAvailable ? forecast.notAvailable : policyLabel ? "The runs report five-year totals only for this area and setting; the timeline shows them." : "Choose a policy."}</p>}
          </div>
          <div>
            <h4 className="ws-h4">Homes by building type</h4>
            {types.length && !yours ? <RangeRows title="Homes by building type" rows={types.map((t) => ({ label: plainCodes(t.label), q: [t.five_year.p10, t.five_year.p50, t.five_year.p90], src: `bundles/${answers.state_abbr.toLowerCase()}/answers.json, ${choice!.id} separate line ${t.id}` }))} />
              : <p className="ws-na">{yours ? "Shown for official settings only: the lever runs do not split homes by building type." : choice ? "The run does not split this policy's homes by building type. Permits by building type over time are in the timeline." : "Choose a policy."}</p>}
            {types.length > 0 && !yours && <p className="ws-note">Statewide. Each kind is its own line; together they make the headline.</p>}
          </div>
          <div>
            <h4 className="ws-h4">What moves the result most (sensitivity)</h4>
            {choice && choice.assumptions.length && !yours ? <>
              {/* f7/audit item 6: what the bars measure, before the chart (the panel's own scenario and its median, as stored) */}
              {choice.sensitivity_measure && !choice.sensitivity_measure.same_as_headline && <p className="ws-chart-heading" data-sensitivity-heading="1">{choice.sensitivity_measure.label.replace(/\s*\(.*\)\s*$/, "")} only, reference {formatCount(choice.sensitivity_measure.p50)}</p>}
              {choice.sensitivity_basis && <p className="ws-sensitivity-basis">{plainCodes(choice.sensitivity_basis)}</p>}
              <Tornado title="Sensitivity" median={null} rows={[...choice.assumptions].sort((a, b) => b.swing - a.swing).slice(0, 6).map((r) => ({ label: plainCodes(r.label), low: r.result_at_low, high: r.result_at_high, evidence: r.evidence }))} src={`bundles/${answers.state_abbr.toLowerCase()}/answers.json, choice ${choice.id} sensitivity panel`} />
              <p className="ws-note">Statewide median with one assumption at the low or high end of its range, the others varying.</p>
            </> : <p className="ws-na">{yours ? "Shown for official settings only." : choice ? "The run has no sensitivity panel for this policy." : "Choose a policy."}</p>}
          </div>
          <div>
            <h4 className="ws-h4">Economy scenarios{tag}</h4>
            {policyLabel ? <RangeRows title="Added homes under each economy" rows={byEconomy.map((b) => ({ label: `${ECONOMY_LABEL[b.economy]}${b.economy === economy ? " (chosen)" : ""}`, q: b.q, note: b.note, src: b.src, highlight: b.economy === economy }))} /> : <p className="ws-na">Choose a policy.</p>}
            <p className="ws-note">Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from past periods); it does not forecast the housing cycle.</p>
          </div>
          <div>
            <h4 className="ws-h4">Two policies side by side</h4>
            <label className="ws-field ws-cmp"><span>Compare with</span>
              <select value={compareId} onChange={(e) => onCompare(e.target.value)} data-compare="1">
                {compareOptions.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
              </select>
            </label>
            <RangeRows title="Two policies side by side" rows={compare.map((c) => ({ label: `${c.label}${c.kind === "official" ? "" : " (your assumptions)"}`, q: c.q, note: c.note, src: c.src }))} />
            <p className="ws-note">{area}, {ECONOMY_LABEL[economy].toLowerCase()} economy, added homes over five years relative to current law, on one scale.</p>
          </div>
          <div>
            <h4 className="ws-h4">Areas ranked</h4>
            <p className="ws-note">The ranked list of counties and districts, with their ranges, is beside the map below. <a href="#ws-map-title">Go to the ranked list</a>.</p>
          </div>
        </div>
      </section>

      <section className="ws-res-block" aria-labelledby="ws-rw">
        <h3 id="ws-rw" className="ws-h3">Why this number</h3>
        {choice ? <>
          <p className="ws-note">The run's own trace, statewide{yours ? ", for the official settings; your change is the first step" : ""}.{scopeNote ? ` ${scopeNote}` : ""}</p>
          <ol className="ws-chain">
            {yours && <li className="ws-chain-yours"><span className="ws-chain-label">Your change</span><span className="ws-chain-val">settings changed in the policy panel; result from {kind === "approximate" ? "a straight line between two full model runs" : kind === "exact" ? "a full model run at your settings" : "no stored run"}</span></li>}
            <li><span className="ws-chain-label">Method</span><span className="ws-chain-val">{plainCodes(choice.math.equation.replace(/\s*\(CLAUDE\.md[^)]*\)/, ""))}</span></li>
            {steps.map((s) => <li key={s.label} title={namedCodes(s.source ?? "")} data-src={s.source ?? ""}><span className="ws-chain-label">{plainCodes(s.label)}</span><span className="ws-chain-val">{plainCodes(s.value)}</span></li>)}
          </ol>
          {choice.mechanism === "missing_middle" && <p className="ws-caveat" data-why="missing-middle">{MIDDLE_WHY_NOTE}</p>}
        </> : <p className="ws-na">Choose a policy.</p>}
      </section>

      <section className="ws-res-block" aria-labelledby="ws-rl">
        <h3 id="ws-rl" className="ws-h3">Five Lenses</h3>
        {f5?.lens ? <LensStrip pick={f5.lens} detail /> : <p className="ws-note">The Five Lenses are built for Pennsylvania areas.</p>}
      </section>

      <section className="ws-res-block" aria-labelledby="ws-ra">
        <h3 id="ws-ra" className="ws-h3">How well tested is this kind of result?</h3>
        {mech && <p className="ws-sub">Past reforms of this kind ({MECHANISM_LABEL[mech]}), re-run with only the data available before them; then the blind tests, forecast before the outcome was seen. These are some of the tests on the test record page.</p>}
        {acc.rows.length > 0 && <AllHomesCaveat />}
        {acc.rows.length > 0 && <RangeRows ownScale title="Past reforms: the range against what happened" rows={acc.rows.map((r) => ({ label: `${caseName(r.id)}: ${r.verdict}`, q: r.forecast ? [r.forecast.p10, r.forecast.p50, r.forecast.p90] : null, mark: r.actual, markLabel: "actual", src: `${accuracy.source.path}#${r.ptr}`, cls: r.inside ? "ws-acc-in" : "ws-acc-out" }))} />}
        {acc.none && <p className="ws-na">{acc.none}</p>}
        {!mech && <p className="ws-na">Choose a policy to see the tests for its kind of reform.</p>}
        {acc.rows.length > 0 && <RoleList rows={acc.rows} accSrc={accuracy.source.path} />}
        <h4 className="ws-h4">Blind tests</h4>
        <RangeRows ownScale title="Blind tests: the range against what happened" rows={acc.blind.map((r) => ({ label: `${caseName(r.id)}: ${r.verdict}`, q: r.forecast ? [r.forecast.p10, r.forecast.p50, r.forecast.p90] : null, mark: r.actual, markLabel: "actual", src: `${accuracy.source.path}#${r.ptr}`, inside: r.inside }))} />
        <RoleList rows={acc.blind} accSrc={accuracy.source.path} />
        {acc.tests.length > 0 && <>
          <h4 className="ws-h4">Tests scored after the model was frozen</h4>
          <ul className="ws-acc-notes" data-acc="tests">
            {acc.tests.map((t) => <li key={t.id} title={namedCodes(`${accuracy.source.path}#${t.ptr}`)} data-src={`${accuracy.source.path}#${t.ptr}`}><strong>{plainCodes(t.kind)}</strong> ({ROLE_LABEL[t.role] ?? t.role}{t.window ? `; scored: ${t.window}` : ""}): {t.verdict}{t.benchmark ? `. Simple benchmark, ${plainCodes(t.benchmark)}` : ""}</li>)}
          </ul>
        </>}
        <ul className="ws-acc-notes">
          {acc.blind.map((r) => <li key={r.id}>{caseName(r.id)}: {plainCodes(r.plain)}</li>)}
          {acc.notes.cycle?.plain ? <li>{plainCodes(String(acc.notes.cycle.plain))}</li> : null}
          {mech === "adu" && acc.notes.locked_adu?.result ? <li>Held-back ADU check, scored once: {plainCodes(String(acc.notes.locked_adu.result))}.</li> : null}
          {acc.notes.register_v2 ? <li>Six more past reforms held out and scored once: {String(acc.notes.register_v2.inside_80pct)} of {String(acc.notes.register_v2.scored)} inside their range; {plainCodes(String(acc.notes.register_v2.label))}.</li> : null}
        </ul>
        <HeldOutLine className="ws-note" />
        <p className="ws-note" data-acc="record">{recordLine(record)} <a href={`${import.meta.env.BASE_URL}scorecard/`}>test record</a> page.</p>
      </section>
      <PanelSources panel="results" lines={[
        choice ? `Policy: bundles/${answers.state_abbr.toLowerCase()}/answers.json, choice ${choice.id} (run ${answers.runs[choice.run]?.run_id ?? ""}); trace: its math.steps; sensitivity: its assumptions; lenses: its lenses (docs/generated/runs lens results)` : null,
        forecast?.addedFive ? `Added homes: ${src(forecast.addedFive)}` : null,
        forecast?.addedByYear ? `By year: ${src(forecast.addedByYear)}` : null,
        `Accuracy: ${accuracy.source.path} (approved ${accuracy.source.approved}), SHA-256 ${accuracy.source.sha256}, copied to bundles/accuracy.json`,
        ...acc.rows.map((r) => `${caseName(r.id)}: ${accuracy.source.path}#${r.ptr} (${r.id})`),
        ...acc.blind.map((r) => `${caseName(r.id)}: ${accuracy.source.path}#${r.ptr} (${r.id})`),
        ...steps.map((s) => `${s.label}: ${s.source ?? ""}`),
      ]} codes={choice ? [...(choice.sensitivity_note ? ["D-287"] : []), ...(choice.headline_caution ? ["D-223"] : [])] : []} />
    </div>
  );
}

/** D-364: each case's role, scored window and stored simple benchmark, read as stored from the accuracy record. */
function RoleList({ rows, accSrc }: { rows: AccuracyRow[]; accSrc: string }) {
  const shown = rows.filter((r) => r.role);
  if (shown.length === 0) return null;
  return (
    <ul className="ws-acc-notes" data-acc="roles">
      {shown.map((r) => <li key={r.id} data-src={`${accSrc}#${r.ptr}`}>{caseName(r.id)}: {ROLE_LABEL[r.role!]}{r.window ? `; scored: ${r.window}` : ""}{r.benchmark ? `; simple benchmark, ${plainCodes(r.benchmark)}` : ""}</li>)}
    </ul>
  );
}
