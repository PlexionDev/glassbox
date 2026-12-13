/**
 * Editable assumptions: the decisive assumptions with their range and evidence label. Changing one shows the
 * result from the run's precomputed sensitivity panel (one assumption pinned at a time); live rerun in the
 * browser is not wired yet, and the panel says so.
 */
import { plainCodes } from "../../lib/plain.ts";
import { useState } from "react";
import { sensitivityMeasure, type AssumptionRow, type Choice, type MathStep, type RunRef } from "../../lib/answers.ts";
import { formatCount, formatWhole } from "../../lib/stats.ts";

type End = "low" | "central" | "high";
const sig = (v: number): string => (Math.abs(v) >= 100 ? formatWhole(Number(v.toPrecision(3))) : Number(v.toPrecision(3)).toString());

export function Assumptions({ choice, run, onShowMath }: { choice: Choice; run: RunRef; onShowMath: (label: string, value: string, extra?: { title: string; steps: MathStep[] }) => void }) {
  const [pinned, setPinned] = useState<{ id: string; end: End } | null>(null);
  const rows = [...choice.assumptions].sort((a, b) => b.swing - a.swing).slice(0, 8);
  // D-444: "As configured" is the panel's own measure (for an all-types ADU headline, the detached ADUs' line)
  const k = sensitivityMeasure(choice);
  const central = k?.p50 ?? 0;
  const measure = k && !k.sameAsHeadline ? k.label : null;
  const pick = (r: AssumptionRow, end: End) => setPinned(end === "central" ? null : { id: r.id, end });
  const result = (r: AssumptionRow): number | null => (pinned?.id !== r.id ? null : pinned.end === "low" ? r.result_at_low : r.result_at_high);

  if (rows.length === 0) {
    return (
      <section aria-labelledby="assumptions-title" className="panel">
        <h2 id="assumptions-title">Assumptions</h2>
        <p>This run has no precomputed sensitivity panel for {choice.label}, so its assumptions cannot be changed here yet. The method notes in Show the math list the parameters it uses.</p>
      </section>
    );
  }
  return (
    <section aria-labelledby="assumptions-title" className="panel">
      <h2 id="assumptions-title">{measure ? `Change an assumption: ${measure}` : "Change an assumption"}</h2>
      {measure && <p className="notice">This panel measures {measure.charAt(0).toLowerCase() + measure.slice(1)} only, one part of the {choice.label} headline of {formatCount(choice.conditions.typical?.five_year.p50 ?? 0)}; no panel is computed for the headline total, so every figure below, “As configured” included, is that part alone.</p>}
      <p className="notice">Precomputed sensitivity panel, not a live rerun: each result below was computed in run {run.run_id} with one assumption pinned at the low (10th percentile) or high (90th percentile) end of its range and the others varying (statewide median of the added homes over five years). Rerunning with any value in the browser is not wired yet. One assumption can be changed at a time; “As configured” shows this measure's median from the full run, which uses more simulated futures than the panel, so small differences between the two are noise.</p>
      {choice.sensitivity_basis && <p className="text-note">{choice.sensitivity_basis}</p>}
      <div className="table-wrap">
        <table className="data-table">
          <caption>Assumptions that move {measure ?? choice.label} most</caption>
          <thead>
            <tr><th scope="col">Assumption</th><th scope="col">Evidence</th><th scope="col">Range (P10 to P90)</th><th scope="col">Setting</th><th scope="col" className="num">Statewide median</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const v = result(r);
              const end: End = pinned?.id === r.id ? pinned.end : "central";
              return (
                <tr key={r.id} className={v !== null ? "row-pinned" : undefined}>
                  <th scope="row">{plainCodes(r.label)}{r.variance_share !== undefined && <span className="text-small"> (about {Math.round(r.variance_share * 100)}%: share explained by a straight-line fit, squared correlation; it understates factors that act together)</span>}</th>
                  <td><span className="badge">{r.evidence}</span></td>
                  <td className="num">{sig(r.low_value)} to {sig(r.high_value)}</td>
                  <td>
                    <fieldset className="option-list">
                      <legend className="visually-hidden">Setting for {plainCodes(r.label)}</legend>
                      {(["low", "central", "high"] as const).map((e) => (
                        <label key={e}>
                          <input type="radio" name={`pin-${choice.id}-${r.id}`} checked={end === e} onChange={() => pick(r, e)} />{" "}
                          {e === "low" ? `Low (${sig(r.low_value)})` : e === "high" ? `High (${sig(r.high_value)})` : "As configured"}
                        </label>
                      ))}
                    </fieldset>
                  </td>
                  <td className="num">
                    {v !== null ? (
                      <button type="button" className="figure-link" onClick={() => onShowMath(`statewide median with ${r.label.toLowerCase()} at its ${end} end (precomputed)`, formatCount(v), { title: "This figure: precomputed sensitivity panel (tornado)", steps: [
                        { label: "Assumption", value: `${r.label} (${r.id}; evidence: ${r.evidence})` },
                        { label: "Pinned at", value: `${end === "low" ? "10th" : "90th"} percentile of its range: ${sig(end === "low" ? r.low_value : r.high_value)}` },
                        { label: "Statewide median of the added homes with it pinned (others varying)", value: `${formatCount(r.result_at_low)} at the low end, ${formatCount(r.result_at_high)} at the high end; swing ${formatCount(r.swing)}`, source: `run JSON sensitivity.scenarios[...].tornado (id ${r.id})` },
                        ...(choice.sensitivity_basis ? [{ label: "Basis", value: choice.sensitivity_basis }] : []),
                      ] })}>{formatCount(v)}</button>
                    ) : (
                      <button type="button" className="figure-link" onClick={() => onShowMath(measure ? `median (P50) of ${measure.charAt(0).toLowerCase() + measure.slice(1)}, as configured` : "median (P50), as configured", formatCount(central))}>{formatCount(central)}</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {choice.decisive && Object.keys(choice.decisive.pins).length > 0 && (
        <p className="text-note">Decisive assumption ({choice.decisive.assumption.split(":")[0]}): {choice.decisive.why_decisive}. Median with it pinned: {Object.entries(choice.decisive.pins).map(([k, v]) => `${k.replace(/_/g, " ")} → ${formatCount(v)}`).join("; ")}.</p>
      )}
    </section>
  );
}
