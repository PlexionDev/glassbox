/** Scenario comparison: two to four bills or reforms side by side, each a range relative to current law. */
import { useEffect, useMemo, useState } from "react";
import { ECONOMIES, ECONOMY_FRAMING, ECONOMY_LABEL, confidence, formatChance, chanceAbove, oddsThreshold, periodLabel, reproduceLine, whyLine, type Choice, type Economy } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";
import { RangeText } from "./AnswerCard.tsx";
import { RangeBar } from "./RangeBar.tsx";
import { ShowMath, type MathFocus } from "./ShowMath.tsx";
import { readParam, writeParams } from "./url.ts";
import { useAnswers, useStateIndex } from "./useAnswers.ts";

const MAX = 4;

export function Compare() {
  const { index, error: indexError } = useStateIndex();
  const [stateAbbr, setStateAbbr] = useState<string>(readParam("state") ?? "PA");
  const [picks, setPicks] = useState<string[]>((readParam("picks") ?? "").split(",").filter(Boolean).slice(0, MAX));
  const [economy, setEconomy] = useState<Economy>((readParam("economy") as Economy | null) ?? "typical");
  const [math, setMath] = useState<MathFocus | null>(null);
  const folder = index?.states.find((s) => s.abbr === stateAbbr)?.folder ?? null;
  const { answers, error } = useAnswers(folder);

  // Default picks: the first two bills, or the first two choices.
  useEffect(() => {
    if (!answers) return;
    const valid = picks.filter((p) => answers.choices.some((c) => c.id === p));
    if (valid.length === 0) setPicks(answers.choices.slice(0, 2).map((c) => c.id));
    else if (valid.length !== picks.length) setPicks(valid);
  }, [answers]);
  const econ: Economy = answers && !answers.economies_available.includes(economy) ? "typical" : economy;
  useEffect(() => writeParams({ state: stateAbbr, picks: picks.join(","), economy: econ === "typical" ? null : econ }), [stateAbbr, picks, econ]);
  const chosen: Choice[] = useMemo(() => (answers ? picks.map((p) => answers.choices.find((c) => c.id === p)).filter((c): c is Choice => !!c) : []), [answers, picks]);
  const max = Math.max(1, ...chosen.map((c) => c.conditions[econ]?.five_year.p90 ?? 0));
  const toggle = (id: string) => setPicks((ps) => (ps.includes(id) ? ps.filter((p) => p !== id) : ps.length >= MAX ? ps : [...ps, id]));
  const openMath = (c: Choice, label: string, value: string, extra?: MathFocus["extra"]) => setMath({ choice: c, label, value, economy: econ, ...(extra ? { extra } : {}) });
  const unknownState = index !== null && !index.states.some((s) => s.abbr === stateAbbr);

  return (
    <>
      <h1>Compare bills and reforms</h1>
      <p>Two to four bills or reforms side by side. Each card gives the added homes likely to be permitted over five years relative to current law, from the same simulated futures (paired draws within a run). Bars share one scale.</p>
      {indexError && <p role="alert" className="panel panel-error">{indexError}</p>}
      <div className="controls">
        <label>State{" "}
          <select value={stateAbbr} onChange={(e) => { setStateAbbr(e.target.value); setPicks([]); }}>
            {index?.states.map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
            {unknownState && <option value={stateAbbr} disabled>Pick a state</option>}
          </select>
        </label>
        <label>Economic conditions{" "}
          <select value={econ} onChange={(e) => setEconomy(e.target.value as Economy)}>
            {ECONOMIES.map((e) => <option key={e} value={e} disabled={!answers?.economies_available.includes(e)}>{ECONOMY_LABEL[e]}{answers?.economies_available.includes(e) ? "" : " (not in this run yet)"}</option>)}
          </select>
        </label>
      </div>
      <p className="text-note">{ECONOMY_FRAMING}{answers && answers.economies_available.length < ECONOMIES.length ? ` ${answers.economy_note}` : ""}</p>
      {error && <p role="alert" className="panel panel-error">{error}</p>}
      {unknownState && <p role="alert" className="panel panel-error">No results for state "{stateAbbr}" in this build. Pick a state above.</p>}
      {answers && (
        <>
          <fieldset className="step">
            <legend className="step-legend">Pick two to four ({chosen.length} picked)</legend>
            <div className="compare-picks">
              {answers.choices.map((c) => (
                <label key={c.id} className={`option${picks.includes(c.id) ? " option-checked" : ""}`}>
                  <input type="checkbox" checked={picks.includes(c.id)} disabled={!picks.includes(c.id) && picks.length >= MAX} onChange={() => toggle(c.id)} />
                  <span><span className="option-title">{c.label}</span><span className="option-detail">{c.kind === "bill" ? "Bill" : "Reform benchmark"}</span></span>
                </label>
              ))}
            </div>
          </fieldset>
          {chosen.length < 2 && <p className="notice">Pick at least two to compare.</p>}
          <section className="compare-grid" aria-label="Comparison">
            {chosen.map((c) => {
              const r = c.conditions[econ];
              if (!r) return <div key={c.id} className="compare-card"><h2>{c.label}</h2><p>No result under this economy.</p></div>;
              const k = confidence(r.five_year);
              const t = oddsThreshold(r.baseline_five_year);
              return (
                <article key={c.id} className="compare-card" aria-labelledby={`cmp-${c.id}`}>
                  <h2 id={`cmp-${c.id}`}>{c.label}</h2>
                  <p className="text-small">{c.description}</p>
                  <RangeBar lo={r.five_year.p10} mid={r.five_year.p50} hi={r.five_year.p90} max={max} wide />
                  <p><RangeText q={r.five_year} choice={c} what={`${c.label}, added homes ${periodLabel(answers.forecast_years)}`} onShowMath={openMath} /> added homes{c.cost_only ? " (cost saving only)" : ""}, relative to current law.</p>
                  <p className="text-small">Chance of more than {formatCount(t)} (1% of current law): {formatChance(chanceAbove(r.five_year, t))}. Confidence: {k.level} ({k.reason}).</p>
                  {c.separate_lines.map((l) => <p key={l.id} className="text-small separate-line">Separate line, not added: {l.label}: <RangeText q={l.five_year} choice={c} what={l.label} onShowMath={openMath} steps={l.steps} /> added homes, relative to current law.</p>)}
                  <p className="text-small">{whyLine(c) ?? "No precomputed sensitivity panel for this reform."}</p>
                  <button type="button" className="button" onClick={() => openMath(c, "median (P50)", formatCount(r.five_year.p50))}>Show the math</button>
                  <p className="reproduce-line">{reproduceLine(answers.runs[c.run]!)}</p>
                </article>
              );
            })}
          </section>
          {chosen.length >= 2 && (
            <section className="panel" aria-labelledby="drivers-title">
              <h2 id="drivers-title">What drives the difference</h2>
              <ul>
                {chosen.map((c) => {
                  const top = [...c.assumptions].sort((a, b) => b.swing - a.swing)[0];
                  return <li key={c.id}><strong>{c.label}:</strong> {top ? `${top.label} (${top.evidence}), median ${formatCount(top.result_at_low)} to ${formatCount(top.result_at_high)} across its range` : "no precomputed sensitivity panel"}.</li>;
                })}
              </ul>
              <p className="text-note">Bills run with their own overlays (for example SB 1346's excluded cities) are separate runs; their ranges are not paired draw by draw with the other runs, so differences between runs are not themselves ranges.</p>
            </section>
          )}
          <details className="panel">
            <summary>Limits</summary>
            <ul className="limits-list">{answers.limits.map((l) => <li key={l}>{l}</li>)}</ul>
          </details>
          <ShowMath answers={answers} focus={math} onClose={() => setMath(null)} />
        </>
      )}
    </>
  );
}
