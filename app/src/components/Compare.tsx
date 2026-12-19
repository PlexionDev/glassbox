/** Scenario comparison: two to four bills or reforms side by side, each a range relative to current law. */
import { OtherEstimates } from "./OtherEstimates.tsx";
import { otherEstimates } from "../../lib/otherEstimates.ts";
import { useEffect, useMemo, useState } from "react";
import { CYCLE_BIAS, economyCompareNote, ECONOMIES, ECONOMY_FRAMING, ECONOMY_LABEL, formatChance, odds, periodLabel, showsOdds, reproduceLine, whyLine, zoningLine, TOD_LAND_PRICE, type AnswersFile, type Choice, type Economy, type MathStep, type Quant } from "../../lib/answers.ts";
import { plainCodes } from "../../lib/plain.ts";
import { formatCount } from "../../lib/stats.ts";
import { AboutLabels } from "./AboutLabels.tsx";
import { RangeText, openAboutLabels, type OpenMath } from "./AnswerCard.tsx";
import { Precedents } from "./Precedents.tsx";
import { RangeBar } from "./RangeBar.tsx";
import { CombinedPanel, useCombos } from "./CombinedPanel.tsx";
import { comboFor } from "../../lib/combos.ts";
import { ShowMath, type MathFocus } from "./ShowMath.tsx";
import { readParam, writeParams } from "./url.ts";
import { useAnswers, useStateIndex } from "./useAnswers.ts";
import { NotCovered } from "./NotCovered.tsx";
import { menuName } from "../../lib/coverage.ts";
import { backtests, censusBasis } from "../../lib/displayFigures.ts";
import { MiddleRange, useDisplayFigures, useLockedAdu } from "./workspace/RangeContext.tsx";
import { knownFacts, plainLimit } from "../../lib/knownFacts.ts";
import { repeatsLabel, resultLabel, splitLabel } from "../../lib/resultLabels.ts";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { ResultLabel, carriesHeldOut, lawFolds } from "./ResultLabel.tsx";
import { KnownFacts } from "./KnownFacts.tsx";
import { currentLawHeading } from "./labelText.ts";

const MAX = 4;

function rangeSteps(q: Quant, source: string): MathStep[] {
  return [
    { label: "Median", value: formatCount(q.p50), source: `${source}/p50` },
    { label: "Low end of the range", value: formatCount(q.p10), source: `${source}/p10` },
    { label: "High end of the range", value: formatCount(q.p90), source: `${source}/p90` },
  ];
}

/** Compare each policy to the baseline in its own run and selected economy.
 *  Only combine baselines that agree on all three reported quantiles. */
function CurrentLaw({ answers, choice, economy, onShowMath }: {
  answers: AnswersFile; choice: Choice; economy: Economy; onShowMath: OpenMath;
}) {
  const baseline = choice.conditions[economy]?.baseline_five_year;
  if (!baseline) return null;
  const source = `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(choice)}/conditions/${economy}/baseline_five_year`;
  return (
    <div className="cmp-baseline">
      <div className="cmp-baseline-title">
        <strong>Current law</strong>
        <span>Homes permitted in {answers.state}, {periodLabel(answers.forecast_years)}</span>
      </div>
      <p className="cmp-quantity">
        <RangeText q={baseline} choice={choice} what="homes permitted under current law" onShowMath={onShowMath}
          steps={rangeSteps(baseline, source)} />.
      </p>
    </div>
  );
}

export function Compare() {
  const { index, error: indexError } = useStateIndex();
  const [stateAbbr, setStateAbbr] = useState<string>(readParam("state")?.toUpperCase() ?? "PA");
  const [picks, setPicks] = useState<string[]>((readParam("picks") ?? "").split(",").filter(Boolean).slice(0, MAX));
  const [economy, setEconomy] = useState<Economy>((readParam("economy") as Economy | null) ?? "typical");
  const [math, setMath] = useState<MathFocus | null>(null);
  const folder = index?.states.find((s) => s.abbr === stateAbbr)?.folder ?? null;
  const { answers, error } = useAnswers(folder);
  const combos = useCombos(folder);
  const figs = useDisplayFigures();
  const adu = useLockedAdu();

  // Default picks: the first two bills, or the first two choices.
  useEffect(() => {
    if (!answers) return;
    const valid = picks.filter((p) => answers.choices.some((c) => c.id === p));
    if (valid.length === 0) setPicks(answers.choices.slice(0, 2).map((c) => c.id));
    else if (valid.length !== picks.length) setPicks(valid);
  }, [answers]);
  const econ: Economy = answers && !answers.economies_available.includes(economy) ? "typical" : economy;
  useEffect(() => writeParams({ state: stateAbbr, picks: picks.join(","), economy: econ === "typical" ? null : econ }), [stateAbbr, picks, econ]);
  const chosen = useMemo(() => {
    const selected = answers ? picks.map((p) => answers.choices.find((c) => c.id === p)).filter((c): c is Choice => !!c) : [];
    // Put ADUs first. Other choices stay in selection order, regardless of their figures.
    return [...selected.filter((c) => c.mechanism === "adu"), ...selected.filter((c) => c.mechanism !== "adu")];
  }, [answers, picks]);
  const available = chosen.filter((c) => !c.not_available && c.conditions[econ]);
  const max = Math.max(1, ...available.map((c) => c.conditions[econ]!.five_year.p90));
  const reference = available[0];
  const base = reference?.conditions[econ]?.baseline_five_year;
  const sameBaseline = base && available.every((c) => {
    const q = c.conditions[econ]!.baseline_five_year;
    return q.p10 === base.p10 && q.p50 === base.p50 && q.p90 === base.p90;
  });
  const toggle = (id: string) => setPicks((ps) => (ps.includes(id) ? ps.filter((p) => p !== id) : ps.length >= MAX ? ps : [...ps, id]));
  const openMath = (c: Choice, label: string, value: string, extra?: MathFocus["extra"]) => setMath({ choice: c, label, value, economy: econ, ...(extra ? { extra } : {}) });
  const openBaseline: OpenMath = (c, label, value, extra) => setMath({ choice: c, label, value, economy: econ, heading: currentLawHeading(answers?.state ?? stateAbbr), ...(extra ? { extra } : {}) });
  const unknownState = index !== null && !index.states.some((s) => s.abbr === stateAbbr);

  return (
    <div className="cmp-page">
      <div className="cmp-header">
        <div>
          <h1>Compare bills and reforms</h1>
          <p>See how each proposal changes the number of homes permitted over five years.</p>
        </div>
        <div className="controls">
          <label>State{" "}
            <select value={stateAbbr} onChange={(e) => { setStateAbbr(e.target.value); setPicks([]); }}>
              {index?.states.map((s) => <option key={s.abbr} value={s.abbr}>{menuName(s)}</option>)}
              {unknownState && <option value={stateAbbr} disabled>Pick a state</option>}
            </select>
          </label>
          <label>Economic conditions{" "}
            <select value={econ} onChange={(e) => setEconomy(e.target.value as Economy)}>
              {ECONOMIES.map((e) => <option key={e} value={e} disabled={!answers?.economies_available.includes(e)}>{ECONOMY_LABEL[e]}{answers?.economies_available.includes(e) ? "" : " (not in this run yet)"}</option>)}
            </select>
          </label>
        </div>
      </div>
      {indexError && <p role="alert" className="panel panel-error">{indexError}</p>}
      {answers && chosen.length > 0 && (() => {
        // f7/audit item 9: the medians in the first screen. Current law once (when every pick shares it), then each pick
        // in one row: ADU first, the rest in the order picked (never ranked by size, so transit is never shown as the largest).
        const rows = [...chosen.filter((c) => c.mechanism === "adu"), ...chosen.filter((c) => c.mechanism !== "adu")];
        const between = (q: { p10: number; p90: number }) => `between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}`;
        return (
          <section className="panel compare-summary" aria-labelledby="cmp-summary" data-compare-summary="1">
            <h2 id="cmp-summary" className="compare-summary-title">At a glance: added homes over five years, relative to current law, {ECONOMY_LABEL[econ].toLowerCase()} economy</h2>
            {sameBaseline && reference && <CurrentLaw answers={answers} choice={reference} economy={econ} onShowMath={openBaseline} />}
            <div className="table-wrap"><table className="data-table compare-summary-table">
              <thead><tr><th scope="col">Bill or reform</th><th scope="col">Read first</th><th scope="col" className="num">Median</th><th scope="col">Range</th></tr></thead>
              <tbody>
                {rows.map((c) => {
                  const l = resultLabel(c, adu);
                  const q = c.conditions[econ]?.five_year;
                  return (
                    <tr key={c.id} data-row={c.id} data-mechanism={c.mechanism}>
                      <th scope="row">{c.label}</th>
                      <td data-summary-label={l?.kind ?? "none"}>{l ? (l.kind === "likely_high" ? splitLabel(l.text)[0] : l.text) : ""}</td>
                      {c.not_available || !q ? <td colSpan={2}>{c.not_available ?? "No result under this economy."}</td>
                        : <><td className="num">{formatCount(q.p50)}</td><td>{between(q)}</td></>}
                    </tr>
                  );
                })}
              </tbody>
            </table></div>
            <p className="text-small">Rows are not ranked.{sameBaseline || !reference ? "" : " Current law differs between these runs, so each card below gives its own."} Each card below gives the full label, the odds, the drivers and the limits.</p>
          </section>
        );
      })()}
      <p className="text-note cmp-economy">{ECONOMY_FRAMING} {CYCLE_BIAS}{answers ? ` ${plainCodes(answers.economy_note)}` : ""}{econ !== "typical" && answers ? <span data-economy-note={econ}> {economyCompareNote(chosen.length ? chosen : answers.choices, econ)}</span> : null}</p>
      {error && <p role="alert" className="panel panel-error">{error}</p>}
      {unknownState && index && <NotCovered abbr={stateAbbr.toUpperCase()} page="The comparison of bills and reforms" covered={index.states} hrefFor={(a) => `${import.meta.env.BASE_URL}compare/?state=${a}`} />}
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
          {/* a11y lane (docs/ACCESSIBILITY-CHECK.md): a pick or an unpick is announced, with what is now compared */}
          <p className="visually-hidden" role="status">{chosen.length < 2 ? `${chosen.length} picked. Pick at least two to compare.` : `Comparing ${chosen.map((c) => c.label).join(", ")}.`}</p>
          {chosen.length < 2 && <p className="notice">Pick at least two to compare.</p>}
          {chosen.length > 0 && (
            <div className="cmp-guide">
              <h2>Additional homes permitted</h2>
              <p>Each change is relative to current law. Bars start at zero on the same scale. Select any figure to see its math.</p>
            </div>
          )}
          <section className="compare-grid" aria-label="Comparison">
            {chosen.map((c) => {
              // Paul (2026-11-30): no figure, no bar: the reason only, and the bar scale ignores it.
              if (c.not_available) return <article key={c.id} className="compare-card cmp-unavailable" aria-labelledby={`cmp-${c.id}`}><h2 id={`cmp-${c.id}`}>{c.label}</h2><div><p data-not-available="figure">{c.not_available}</p>{c.limits.map((l, i) => <p key={i} className="text-small">{plainCodes(l)}</p>)}</div></article>;
              const r = c.conditions[econ];
              if (!r) return <div key={c.id} className="compare-card cmp-unavailable"><h2>{c.label}</h2><p>No result under this economy.</p></div>;
              const o = odds(answers, c, econ)!;
              const pct = Math.round(answers.display_rules.odds.meaningful.share_of_current_law * 1000) / 10;
              const source = `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(c)}/conditions/${econ}/five_year`;
              // The full calculation chain covers typical conditions. Show the
              // selected statewide record first when viewing another economy.
              const showEstimate: OpenMath = (choice, label, value) => openMath(choice, label, value, econ === "typical" ? undefined : {
                title: `Additional homes permitted under ${ECONOMY_LABEL[econ].toLowerCase()} conditions`,
                steps: rangeSteps(r.five_year, source),
              });
              return (
                <article key={c.id} className="compare-card" aria-labelledby={`cmp-${c.id}`} data-policy={c.mechanism}>
                  <h2 id={`cmp-${c.id}`}>{c.label}</h2>
                  <div className="cmp-qualifications">
                    {c.already_law && !lawFolds(resultLabel(c, adu), c.already_law) && <p className="text-small answer-already-law" data-already-law="1">{c.already_law}</p>}
                    <ResultLabel label={resultLabel(c, adu)} className="text-small" law={c.already_law} />
                    {c.stand_in && <p><span className="badge badge-stand-in">{c.stand_in}</span></p>}
                    {c.cost_only && <p className="text-small">Cost saving only</p>}
                    {!sameBaseline && <CurrentLaw answers={answers} choice={c} economy={econ} onShowMath={openBaseline} />}
                  </div>
                  <p className="cmp-quantity"><RangeText q={r.five_year} choice={c} what={`${c.label}, additional homes permitted ${periodLabel(answers.forecast_years)}`} onShowMath={showEstimate} />.</p>
                  <RangeBar lo={r.five_year.p10} mid={r.five_year.p50} hi={r.five_year.p90} max={max} wide />
                  <div className="cmp-evidence">
                    <button type="button" className="button" onClick={() => showEstimate(c, "median (P50)", formatCount(r.five_year.p50))}>Show the math</button>
                    <p className="text-small">{c.description}</p>
                    {c.mechanism === "missing_middle" && <MiddleRange scaleMax={max} q={[r.five_year.p10, r.five_year.p50, r.five_year.p90]} mark={censusBasis(figs, answers.state_abbr, c.id)} src={source} />}
                    {c.headline_caution && !repeatsLabel(c.headline_caution, resultLabel(c, adu)) && <p className="text-small answer-caution">{plainCodes(c.headline_caution)}</p>}
                    {c.reach_note && <p className="text-small">{plainCodes(c.reach_note)}</p>}
                    {c.mechanism === "tod" && <p className="text-small answer-caution" data-caveat="tod-land">{TOD_LAND_PRICE}</p>}
                    <OtherEstimates block={otherEstimates(c)} className="text-small" />
                    {c.back_tested === false && <p className="text-small">No odds: this result's method has not been back-tested on past reforms.</p>}
                    {showsOdds(c) && <p className="text-small">Chance it adds any homes: {formatChance(o.any)}. Chance it clears the meaningful threshold (at least {formatCount(o.threshold)} homes, {pct}% of the {formatCount(o.baseline_median)} likely under current law): {formatChance(o.meaningful)}.</p>}
                    <KnownFacts facts={knownFacts(answers, c, econ, { backtests: backtests(figs) })} className="text-small" onAbout={openAboutLabels} heldOut={carriesHeldOut(resultLabel(c, adu))} />
                    {zoningLine(c) && <p className="text-small" data-zoning="borrowed">{zoningLine(c)}</p>}
                    {c.separate_lines.map((l) => <p key={l.id} className="text-small separate-line">{l.in_headline ? (econ !== "typical" ? "Part of the typical-economy figure" : "Included") : "Separate line, not added"}: {l.label}, additional homes permitted relative to current law. <RangeText q={l.five_year} choice={c} what={l.label} onShowMath={openMath} steps={l.steps} />.</p>)}
                    <p className="text-small">{whyLine(c) ?? "No precomputed sensitivity panel for this reform."}</p>
                    <Precedents mechanism={c.mechanism} compact />
                    <p className="reproduce-line">{reproduceLine(answers.runs[c.run]!, answers.state_fips)}</p>
                  </div>
                </article>
              );
            })}
          </section>
          {chosen.length > 0 && <p className="text-note cmp-pairing">Within a run, policies use the same simulated futures. Each policy lists its run and how to reproduce it.</p>}
          {combos && (() => { const combo = comboFor(combos, picks); return combo ? <CombinedPanel f={combos} combo={combo} economy={econ} /> : null; })()}
          {chosen.length >= 2 && (
            <section className="panel" aria-labelledby="drivers-title">
              <h2 id="drivers-title">What drives the difference</h2>
              {econ !== "typical" && <p className="text-note">Sensitivity figures use the typical economy.</p>}
              <ul>
                {chosen.map((c) => {
                  if (c.not_available) return <li key={c.id}><strong>{c.label}:</strong> {c.not_available}</li>;
                  const top = [...c.assumptions].sort((a, b) => b.swing - a.swing)[0];
                  const basis = c.sensitivity_measure && !c.sensitivity_measure.same_as_headline ? c.sensitivity_measure.label : null;
                  return <li key={c.id}><strong>{c.label}{basis ? ` (${basis})` : ""}:</strong> {top ? `${top.label} (${top.evidence}), median ${formatCount(top.result_at_low)} to ${formatCount(top.result_at_high)} across its range` : "no precomputed sensitivity panel"}.</li>;
                })}
              </ul>
              <p className="text-note">Differences between cards are not themselves ranges: medians do not add or subtract. For two or more Pennsylvania bills, the combined panel above works them out draw by draw on the same simulated futures.</p>
            </section>
          )}
          <AboutLabels answers={answers} />
          <details className="panel">
            <summary>Limits</summary>
            <ul className="limits-list">{answers.limits.map((l) => <li key={l}>{plainLimit(l)}</li>)}</ul>
          </details>
          <ShowMath answers={answers} focus={math} onClose={() => setMath(null)} />
        </>
      )}
    </div>
  );
}
