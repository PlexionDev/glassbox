/**
 * Show the math: one click from a figure to its calculation chain, inputs, sources and vintages, and the
 * reproduce block, all read from the run JSON the bundle was built from. D-443: the inputs, their sources, the run,
 * "Reproduce this", "Cite this" and "Raw data" are the shared readable sources view (Provenance.tsx).
 */
import { useEffect, useRef } from "react";
import { derivedSteps, economyTraceSteps, periodLabel, ECONOMY_LABEL, type AnswersFile, type Choice, type Economy, type MathStep } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";
import { namedCodes, recordLabel } from "../../lib/plain.ts";
import { ProvenanceFor } from "./Provenance.tsx";

export interface MathFocus {
  choice: Choice;
  /** What was clicked, e.g. "median (P50)", and its value as shown. */
  label: string;
  value: string;
  economy?: Economy;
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
          {s.source && <details className="math-step-source"><summary>Where this comes from</summary>{namedCodes(s.source)}</details>}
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
  const run = c ? answers.runs[c.run] : undefined;
  const econ = focus?.economy && focus.economy !== "typical" ? ECONOMY_LABEL[focus.economy].toLowerCase() : null;
  const typ = econ ? " (typical economy only)" : "";
  return (
    <dialog ref={ref} className="math-dialog" aria-labelledby="math-title" onClose={onClose}>
      {c && run && focus && (
        <>
          <div className="math-header">
            <h2 id="math-title">Show the math: {focus.heading ?? c.label}</h2>
            <button type="button" className="button" onClick={onClose} autoFocus>Close</button>
          </div>
          <p className="math-focus">You opened <strong>{focus.value}</strong>, the {focus.label}, {answers.state}, run {run.run_id}{focus.economy && focus.economy !== "typical" ? `, ${focus.economy} economy` : ""}.</p>
          {econ && (
            <>
              <h3>This figure under the {econ} economy</h3>
              <p className="text-note">The {econ} economy's own figures, as the run file holds them, the field each is read from, and how each is rounded for the screen.{c.conditions[focus.economy!]?.same_as_typical ? " This reform's added homes do not move with the economy; only the current-law comparison does." : ""}</p>
              <Steps steps={economyTraceSteps(answers, c, focus.economy!)} />
              <p className="notice" data-typical-only="1">Everything below marked "typical economy only" (the calculation chain, the inputs, the by-year path and the counties) is the typical economy's, given for how the model works; it is not the {econ} figure you opened.</p>
            </>
          )}
          {c.stand_in && <p className="notice">{c.label}: {c.stand_in}. The chain below is the stand-in scenario's.</p>}
          {focus.extra && (
            <>
              <h3>{focus.extra.title}</h3>
              <Steps steps={focus.extra.steps} />
              <p className="text-note">The headline's chain follows for context; this figure is not added to it.</p>
            </>
          )}
          <h3>Equation{focus.extra ? " (headline)" : ""}</h3>
          <p className="math-equation">{namedCodes(c.math.equation)}</p>
          <h3>Odds (worked out on this page from the run's quantiles), and what the data and track-record lines rest on</h3>
          <Steps steps={derivedSteps(answers, c, focus.economy ?? "typical")} />
          <p className="text-note">The odds cutoffs and the wording of the range, data and track-record lines are published under "About these labels" on this page (app/display_rules.json, {recordLabel(answers.display_rules.decision)}).</p>
          {c.math.notes.length > 0 && (
            <details>
              <summary>Method notes from the run{typ}</summary>
              <ul>{c.math.notes.map((n) => <li key={n} className="text-note">{namedCodes(n)}</li>)}</ul>
            </details>
          )}
          {c.top_counties.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <caption>Counties adding the most (each county's own range; county medians do not add to the state median){typ}</caption>
                <thead><tr><th scope="col">County</th><th scope="col" className="num">Range</th><th scope="col" className="num">Median</th></tr></thead>
                <tbody>
                  {c.top_counties.map((t) => (
                    <tr key={t.name}><th scope="row">{t.name}</th><td className="num">{formatCount(t.five_year.p10)} to {formatCount(t.five_year.p90)}</td><td className="num">{formatCount(t.five_year.p50)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h3>Inputs, sources and how to cite{typ}</h3>
          <ProvenanceFor headingLevel={4} meta={{
            id: `math-${c.id}`,
            title: `${c.label}, ${answers.state}`,
            figure: `${focus.value}, the ${focus.label}`,
            what: `median and range of ${c.cost_only ? "added homes from the cost saving alone" : "added homes likely permitted"} over five years, ${periodLabel(answers.forecast_years)}, relative to current law, ${answers.state}`,
            topic: c.kind === "bill" ? "bills" : "reform",
            lines: [`published run ${run.run_id}`, `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(c)}/math`],
            runIds: [run.run_id],
            steps: [...(econ ? economyTraceSteps(answers, c, focus.economy!) : []), ...(focus.extra?.steps ?? []), ...(econ ? c.math.steps.map((x) => ({ ...x, label: `${x.label} (typical economy only)` })) : c.math.steps)],
            assumptions: c.assumptions,
          }} />
        </>
      )}
    </dialog>
  );
}
