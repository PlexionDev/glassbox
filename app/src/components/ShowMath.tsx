/**
 * Show the math: one click from a figure to its calculation chain, inputs, sources and vintages, and the
 * reproduce block, all read from the run JSON the bundle was built from.
 */
import { useEffect, useRef } from "react";
import { derivedSteps, type AnswersFile, type Choice, type Economy, type MathStep } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";
import { namedCodes, recordLabel } from "../../lib/plain.ts";

export interface MathFocus {
  choice: Choice;
  /** What was clicked, e.g. "median (P50)", and its value as shown. */
  label: string;
  value: string;
  economy?: Economy;
  /** The clicked figure's own chain, when it is not the choice's headline (separate lines, pinned assumptions). */
  extra?: { title: string; steps: MathStep[] };
}

function Steps({ steps }: { steps: MathStep[] }) {
  return (
    <ol className="math-steps">
      {steps.map((s) => (
        <li key={s.label}>
          <strong>{s.label}:</strong> {namedCodes(s.value)}
          {s.source && <span className="math-step-source">Source: {namedCodes(s.source)}</span>}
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
  return (
    <dialog ref={ref} className="math-dialog" aria-labelledby="math-title" onClose={onClose}>
      {c && run && focus && (
        <>
          <div className="math-header">
            <h2 id="math-title">Show the math: {c.label}</h2>
            <button type="button" className="button" onClick={onClose} autoFocus>Close</button>
          </div>
          <p className="math-focus">You opened <strong>{focus.value}</strong>, the {focus.label}, {answers.state}, run {run.run_id}{focus.economy && focus.economy !== "typical" ? `, ${focus.economy} economy` : ""}.</p>
          {focus.economy && focus.economy !== "typical" && <p className="notice">Under the {focus.economy} economy the current-law comparison{c.conditions[focus.economy]?.same_as_typical ? "" : " and the five-year statewide range"} come from the run's economy_conditions block{c.conditions[focus.economy]?.same_as_typical ? "; this reform's added homes do not move with the economy" : ""}; the calculation chain, by-year path and counties below are the typical economy's.</p>}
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
          <h3>Calculation chain and inputs</h3>
          <Steps steps={c.math.steps} />
          <h3>Odds and confidence (worked out on this page from the run's quantiles)</h3>
          <Steps steps={derivedSteps(answers, c, focus.economy ?? "typical")} />
          <p className="text-note">The cutoffs are published under "About these labels" on this page (app/display_rules.json, {recordLabel(answers.display_rules.decision)}).</p>
          {c.math.notes.length > 0 && (
            <details>
              <summary>Method notes from the run</summary>
              <ul>{c.math.notes.map((n) => <li key={n} className="text-note">{namedCodes(n)}</li>)}</ul>
            </details>
          )}
          {c.top_counties.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <caption>Counties adding the most (each county's own range; county medians do not add to the state median)</caption>
                <thead><tr><th scope="col">County</th><th scope="col" className="num">80% range</th><th scope="col" className="num">Median</th></tr></thead>
                <tbody>
                  {c.top_counties.map((t) => (
                    <tr key={t.name}><th scope="row">{t.name}</th><td className="num">{formatCount(t.five_year.p10)} to {formatCount(t.five_year.p90)}</td><td className="num">{formatCount(t.five_year.p50)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h3>Sources and vintages</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th scope="col">Source</th><th scope="col">Vintage</th><th scope="col">Table SHA-256</th></tr></thead>
              <tbody>
                {run.data_versions.map((d) => (
                  <tr key={d.source}><th scope="row">{d.source}</th><td>{d.version}</td><td className="mono">{d.table_sha256 ?? "not recorded"}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>Reproduce</h3>
          <dl className="def-list">
            <dt>Run ID</dt><dd>{run.run_id}</dd>
            <dt>Command</dt><dd className="mono">{run.command}</dd>
            <dt>Model code</dt><dd className="mono">{run.model_code_sha256}</dd>
            <dt>Assumption versions</dt><dd>{run.assumptions_versions.join(", ")}</dd>
            <dt>Data mode</dt><dd>{run.data_mode}</dd>
            <dt>Run file SHA-256</dt><dd className="mono">{run.run_json_sha256}</dd>
          </dl>
        </>
      )}
    </dialog>
  );
}
