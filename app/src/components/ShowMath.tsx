/**
 * Show the math: one click from a figure to its calculation chain, inputs, sources and vintages, and the
 * reproduce block, all read from the run JSON the bundle was built from. D-443: the inputs, their sources, the run,
 * "Reproduce this", "Cite this" and "Raw data" are the shared readable sources view (Provenance.tsx).
 */
import { useEffect, useRef } from "react";
import { derivedSteps, economyTraceSteps, periodLabel, type AnswersFile, type Choice, type Economy, type MathStep } from "../../lib/answers.ts";
import { resultLabel } from "../../lib/resultLabels.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import { conditionTrace, quantileFields, TRACE_ROUNDING } from "../../lib/compareTrace.ts";
import { formatCount } from "../../lib/stats.ts";
import { namedCodes, recordLabel } from "../../lib/plain.ts";
import { ProvenanceFor } from "./Provenance.tsx";

export interface MathFocus {
  choice: Choice;
  /** What was clicked, e.g. "median (P50)", and its value as shown. */
  label: string;
  value: string;
  economy?: Economy;
  baseline?: boolean;
  /** The clicked figure's own chain, when it is not the choice's headline (separate lines, pinned assumptions). */
  extra?: { title: string; steps: MathStep[] };
  /** The dialog's own title when the figure is not the choice's (the current-law comparison on Compare). */
  heading?: string;
}

function Steps({ steps }: { steps: MathStep[] }) {
  return (
    <ol className="math-steps">
      {steps.map((s) => (
        <li key={s.label}>
          <strong>{s.label}:</strong> {namedCodes(s.value)}
          {/* D-4xx (docs lane, judging panel): the record path behind a closed toggle, not on the card */}
          {s.source && (
            <details className="math-step-source">
              <summary>Where this comes from</summary>
              {namedCodes(s.source)}
              {quantileFields(s.source).map(path => <div key={path}>{namedCodes(path)}</div>)}
            </details>
          )}
        </li>
      ))}
    </ol>
  );
}

export function ShowMath({ answers, focus, onClose }: { answers: AnswersFile; focus: MathFocus | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (focus && !d.open) d.showModal();
    if (!focus && d.open) d.close();
  }, [focus]);
  const c = focus?.choice;
  const adu = useLockedAdu();
  const label = c && resultLabel(c, adu);
  const ownChain = !!focus?.extra;
  const economy = ownChain ? "typical" : focus?.economy ?? "typical";
  const contextOnly = !ownChain && economy !== "typical";
  const detail = contextOnly ? " (typical economy only)" : "";
  const trace = c && focus && !ownChain
    ? conditionTrace(answers, c, economy, focus.baseline, contextOnly ? economyTraceSteps(answers, c, focus.economy!) : [])
    : [];
  const run = c ? answers.runs[c.run] : undefined;
  return (
    <dialog ref={ref} className="math-dialog" aria-labelledby="math-title" onClose={onClose}>
      {c && run && focus && (
        <>
          <div className="math-header">
            <h2 id="math-title">Show the math: {focus.heading ?? c.label}</h2>
            <button type="button" className="button" onClick={onClose} autoFocus>Close</button>
          </div>
          {label && <p className="text-note">{focus.baseline && <strong>{c.label} comparison. </strong>}{label.text}</p>}
          <p className="math-focus">You opened <strong>{focus.value}</strong>, the {focus.label}, {answers.state}, run {run.run_id}{ownChain ? "" : `, ${economy} economy`}.</p>
          {trace.length > 0 && (
            <section className="math-selected" aria-labelledby="math-selected-title">
              <h3 id="math-selected-title">This figure under the {economy} economy</h3>
              <p className="text-note">The published figures are shown first, followed by the rounded counts used on screen. Both ranges cover {periodLabel(answers.forecast_years)}.{contextOnly && c.conditions[economy]?.same_as_typical && " The policy effect is unchanged from the typical economy. Current law changes."}</p>
              <Steps steps={trace} />
              {!contextOnly && <p className="text-note">{TRACE_ROUNDING}</p>}
              {contextOnly && <p className="notice" data-typical-only="1">The run also contains the typical calculation. Items marked “typical economy only” explain the method. Use the {economy} figures above for this comparison.</p>}
            </section>
          )}
          {c.stand_in && <p className="notice">{c.label}: {c.stand_in}. The chain below is the stand-in scenario's.</p>}
          {focus.extra && (
            <>
              <h3>{focus.extra.title}</h3>
              <Steps steps={focus.extra.steps} />
              <p className="text-note">The headline's chain follows for context; this figure is not added to it.</p>
            </>
          )}
          <h3>Equation{focus.extra ? " (headline)" : ""}{detail}</h3>
          <p className="math-equation">{namedCodes(c.math.equation)}</p>
          <h3>Odds (worked out on this page from the run's quantiles), and what the data and track-record lines rest on</h3>
          <Steps steps={derivedSteps(answers, c, economy)} />
          <p className="text-note">The odds cutoffs and the wording of the range, data and track-record lines are published under "About these labels" on this page (app/display_rules.json, {recordLabel(answers.display_rules.decision)}).</p>
          {c.math.notes.length > 0 && (
            <details>
              <summary>Method notes from the run{detail}</summary>
              <ul>{c.math.notes.map((n) => <li key={n} className="text-note">{namedCodes(n)}</li>)}</ul>
            </details>
          )}
          {c.top_counties.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <caption>Counties adding the most (each county's own range; county medians do not add to the state median){detail}</caption>
                <thead><tr><th scope="col">County</th><th scope="col" className="num">Range</th><th scope="col" className="num">Median</th></tr></thead>
                <tbody>
                  {c.top_counties.map((t) => (
                    <tr key={t.name}><th scope="row">{t.name}</th><td className="num">{formatCount(t.five_year.p10)} to {formatCount(t.five_year.p90)}</td><td className="num">{formatCount(t.five_year.p50)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h3>Inputs, sources and how to cite</h3>
          {contextOnly && <p className="text-note">Model inputs, assumptions and calculation chain below are for the typical economy only. The selected result comes from the {economy} block in the same run.</p>}
          <ProvenanceFor headingLevel={4} meta={{
            id: `math-${c.id}`,
            title: focus.heading ?? `${c.label}, ${answers.state}`,
            figure: `${focus.value}, the ${focus.label}${ownChain ? "" : `, ${economy} economy`}`,
            what: `${focus.extra?.title ?? (focus.baseline ? "homes permitted under current law" : "current law and additional homes permitted over five years")} in ${answers.state}, ${periodLabel(answers.forecast_years)}${ownChain ? "" : `, ${economy} economy`}`,
            topic: c.kind === "bill" ? "bills" : "reform",
            lines: [`published run ${run.run_id}`, ...trace.flatMap(s => s.source ? [s.source, ...quantileFields(s.source)] : []), `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(c)}/math`],
            runIds: [run.run_id],
            steps: [...(focus.extra?.steps ?? trace), ...c.math.steps.map(s => ({ ...s, label: s.label + detail }))],
            assumptions: c.assumptions,
          }} />
        </>
      )}
    </dialog>
  );
}
