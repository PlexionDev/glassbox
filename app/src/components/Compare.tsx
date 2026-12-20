/** Scenario comparison: two to four bills or reforms side by side, each a range relative to current law. */
import { OtherEstimates } from "./OtherEstimates.tsx";
import { otherEstimates } from "../../lib/otherEstimates.ts";
import { useEffect, useMemo, useState } from "react";
import { CYCLE_BIAS, economyCompareNote, ECONOMIES, ECONOMY_FRAMING, ECONOMY_LABEL, formatChance, odds, periodLabel, showsOdds, reproduceLine, whyLine, zoningLine, TOD_LAND_PRICE, type AnswersFile, type Choice, type Economy } from "../../lib/answers.ts";
import { plainCodes } from "../../lib/plain.ts";
import { formatCount } from "../../lib/stats.ts";
import { AboutLabels } from "./AboutLabels.tsx";
import { Parts, RangeText, openAboutLabels, type OpenMath } from "./AnswerCard.tsx";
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
import { knownFacts, plainLimit, RANGE_LOW, RANGE_HIGH, RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { repeatsLabel, resultLabel, type LockedAdu } from "../../lib/resultLabels.ts";
import { ResultLabel, carriesHeldOut, lawFolds } from "./ResultLabel.tsx";
import { KnownFacts } from "./KnownFacts.tsx";
import { currentLawHeading } from "./labelText.ts";

import { selections, sharedBaseline } from "../../lib/compareTrace.ts";

const MAX = 4;

/** Compare each policy to the baseline in its own run and selected economy.
 *  Only combine baselines that agree on all three reported quantiles. */
function CurrentLaw({ answers, choice, economy, onShowMath }: {
  answers: AnswersFile; choice: Choice; economy: Economy; onShowMath: OpenMath;
}) {
  const baseline = choice.conditions[economy]?.baseline_five_year;
  if (!baseline) return null;
  return (
    <div className="cmp-baseline">
      <div className="cmp-baseline-title">
        <strong>Current law</strong>
        <span>Homes permitted in {answers.state}, {periodLabel(answers.forecast_years)}</span>
      </div>
      <p className="cmp-quantity">
        <RangeText q={baseline} choice={choice} what="homes permitted under current law" onShowMath={onShowMath} />.
      </p>
    </div>
  );
}

function PolicySummary({ answers, chosen, economy, adu, reference, openBaseline, showEstimate }: {
  answers: AnswersFile; chosen: Choice[]; economy: Economy; adu: LockedAdu | null;
  reference?: Choice; openBaseline: OpenMath; showEstimate: OpenMath;
}) {
  const years = periodLabel(answers.forecast_years);
  return (
    <section className="cmp-summary compare-summary" data-compare-summary="1" id="cmp-results" tabIndex={-1} aria-labelledby="cmp-summary">
      <div className="cmp-summary-header">
        <h2 id="cmp-summary">Additional homes permitted</h2>
        <span>{answers.state} · {years} · {ECONOMY_LABEL[economy]} economy</span>
      </div>
      {reference && <CurrentLaw answers={answers} choice={reference} economy={economy} onShowMath={openBaseline} />}
      {!reference && chosen.some(c => !c.not_available && c.conditions[economy]) && <p className="cmp-scope">Current law differs across these runs. Each policy below shows its own baseline.</p>}
      {chosen.some(c => c.scenario === "adu_all_types" && !c.not_available) && (
        <p className="cmp-scope">Current law counts permits for new construction. The all-types ADU estimates also count garage and interior conversions and junior ADUs.</p>
      )}
      <table className="cmp-table" role="table" aria-label="Five-year change relative to current law">
        <colgroup><col /><col /><col /><col /></colgroup>
        <thead role="rowgroup"><tr role="row">
          <th role="columnheader" scope="col">Bill or reform</th><th role="columnheader" scope="col">Read first</th>
          <th role="columnheader" scope="col">Median</th><th role="columnheader" scope="col">Range relative to current law</th>
        </tr></thead>
        <tbody role="rowgroup">
          {chosen.map(c => {
            const q = c.conditions[economy]?.five_year;
            const label = resultLabel(c, adu);
            const what = `${c.label}, additional homes permitted ${years}`;
            return (
              <tr role="row" key={c.id} data-row={c.id} data-mechanism={c.mechanism} data-policy={c.mechanism}>
                <th role="rowheader" scope="row"><a href={`#cmp-${c.id}`}>{c.label}</a></th>
                {c.not_available || !q ? (
                  <td role="cell" colSpan={3} className="cmp-no-value">{c.not_available || "No result under this economy."}</td>
                ) : (
                  <>
                    <td role="cell" className="cmp-read-first" data-summary-label={label?.kind ?? "none"}>
                      {c.already_law && <div>{c.already_law}</div>}
                      {c.stand_in && <div>{c.stand_in}</div>}
                      {c.cost_only && <div>Cost saving only</div>}
                      {label?.text ?? c.read_first ?? c.headline_caution}
                    </td>
                    <td role="cell" className="cmp-med">
                      <span>Median </span>
                      <Parts choice={c} onShowMath={showEstimate} parts={[
                        { figure: formatCount(q.p50), label: `median, ${what}` },
                      ]} />
                    </td>
                    <td role="cell" className="cmp-span">
                      <Parts choice={c} onShowMath={showEstimate} parts={[
                        "Between ", { figure: formatCount(q.p10), label: `${RANGE_LOW}, ${what}` },
                        " and ", { figure: formatCount(q.p90), label: `${RANGE_HIGH}, ${what}` },
                        " " + RANGE_CHANCE + ".",
                      ]} />
                    </td>
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="cmp-legend">Select a figure to see the calculation or a policy to see its evidence. Rows are not ranked.</p>
    </section>
  );
}

export function Compare() {
  const { index, error: indexError } = useStateIndex();
  const [stateAbbr, setStateAbbr] = useState<string>(readParam("state")?.toUpperCase() ?? "PA");
  const [picks, setPicks] = useState<string[]>([...new Set((readParam("picks") ?? "").split(",").filter(Boolean))].slice(0, MAX));
  const [economy, setEconomy] = useState<Economy>((readParam("economy") as Economy | null) ?? "typical");
  const [editing, setEditing] = useState(false);
  const [math, setMath] = useState<MathFocus | null>(null);
  const entry = index?.states.find((s) => s.abbr === stateAbbr);
  const folder = entry?.folder ?? null;
  const states = index?.states;
  const local = readParam("returnArea")?.split(":");
  const district = local?.[0] === stateAbbr && /^(house|senate)$/.test(local[1] ?? "") && /^\d{1,3}$/.test(local[2] ?? "")
    ? (local[1] === "house" ? "House" : "Senate") + " District " + Number(local[2]) : null;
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
    const chosen = selections(answers?.choices ?? [], picks);
    // ADUs lead. The remaining rows stay in selection order, independent of their figures.
    return [...chosen.filter((c) => c.mechanism === "adu"), ...chosen.filter((c) => c.mechanism !== "adu")];
  }, [answers, picks]);
  const available = chosen.filter((c) => !c.not_available && c.conditions[econ]);
  const max = Math.max(1, ...available.map((c) => c.conditions[econ]!.five_year.p90));
  const reference = available[0];
  const sameBaseline = sharedBaseline(available, econ);
  const toggle = (id: string) => setPicks((ps) => (ps.includes(id) ? ps.filter((p) => p !== id) : ps.length >= MAX ? ps : [...ps, id]));
  const openMath = (c: Choice, label: string, value: string, extra?: MathFocus["extra"]) => setMath({ choice: c, label, value, economy: econ, ...(extra ? { extra } : {}) });
  const openBaseline: OpenMath = (choice, label, value) => setMath({ choice, label, value, economy: econ, baseline: true, heading: currentLawHeading(answers?.state ?? stateAbbr) });
  const showLine: OpenMath = (choice, label, value, extra) => setMath({ choice, label, value, economy: "typical", extra });
  const unknownState = index !== null && !index.states.some((s) => s.abbr === stateAbbr);

  useEffect(() => {
    if (editing) document.getElementById("cmp-edit")?.scrollIntoView({ block: "start" });
  }, [editing]);

  // Keep tab order in sync with the open mobile editor. Keys preserve the
  // focused control when the selection changes or the summary moves.
  const summary = answers && chosen.length > 0 && (
    <PolicySummary key="summary" answers={answers} chosen={chosen} economy={econ} adu={adu}
      reference={sameBaseline ? reference : undefined} openBaseline={openBaseline} showEstimate={openMath} />
  );
  const picker = answers && (
    <fieldset key="picker" className="step" id="cmp-edit" data-editing={editing}>
      <legend className="step-legend">Pick two to four ({chosen.length} picked){chosen.length === MAX ? ". Clear a choice to add another." : ""}</legend>
      <div className="compare-picks">
        {answers.choices.map((c) => (
          <label key={c.id} className={`option${picks.includes(c.id) ? " option-checked" : ""}`}>
            <input type="checkbox" checked={picks.includes(c.id)} disabled={!picks.includes(c.id) && picks.length >= MAX} onChange={() => toggle(c.id)} />
            <span><span className="option-title">{c.label}</span><span className="option-detail">{c.kind === "bill" ? "Bill" : "Reform benchmark"}</span></span>
          </label>
        ))}
      </div>
      <button className="button cmp-return" type="button" disabled={!chosen.length} onClick={() => {
        setEditing(false);
        document.getElementById("cmp-results")?.focus({ preventScroll: true });
        document.getElementById("cmp-results")?.scrollIntoView({ block: "start" });
      }}>View results</button>
    </fieldset>
  );

  return (
    <div className="cmp-page">
      <div className="cmp-header" id="cmp-settings" tabIndex={-1}>
        <div>
          <h1>Compare bills and reforms</h1>
          {entry && <p className="cmp-scope"><strong>Statewide comparison.</strong> See how each proposal changes permits over five years in {entry.name}.
            {district ? ` Return to the map or workspace for ${district}.` : local?.[0] === stateAbbr ? " Return to the map or workspace for the local result." : ""}</p>}
        </div>
        <div className="controls">
          <label>State{" "}
            <select value={stateAbbr} onChange={(e) => { setStateAbbr(e.target.value); setPicks([]); }}>
              {states?.map((s) => <option key={s.abbr} value={s.abbr}>{menuName(s)}</option>)}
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
      {entry?.grade && <details className="cmp-grade">
        <summary>What does data grade {entry.grade.grade} mean?</summary>
        <p>The letter measures local data coverage. A means 4 or 5 kinds of data, B means 3, and C means 2 or fewer.
          It does not tell you how accurate a forecast is.</p>
        <p>Benchmarks count the reform scenarios with results. A state can have all five and still rely on limited local data.</p>
        <ul>{entry.grade.layers.filter(layer => layer.counted).map(layer =>
          <li key={layer.id}><strong>{layer.label}</strong> · {layer.status === "yes" ? "Used" : layer.status === "held" ? "Held for testing" : layer.status === "n/a" ? "Does not apply" : "Unavailable"}.
          {" "}{layer.detail}</li>)}</ul>
      </details>}
      {indexError && <p role="alert" className="panel panel-error">{indexError}</p>}
      {error && <p role="alert" className="panel panel-error">{error}</p>}
      {unknownState && index && <NotCovered abbr={stateAbbr.toUpperCase()} page="The comparison of bills and reforms" covered={index.states} hrefFor={(a) => `${import.meta.env.BASE_URL}compare/?state=${a}`} />}
      {answers && (
        <>
          <div className="cmp-editbar">
            <button className="button" type="button" aria-controls="cmp-edit" aria-expanded={editing}
              onClick={() => setEditing(open => !open)}>
              {editing ? "Done" : "Edit choices"} ({chosen.length})
            </button>
            <a href="#cmp-settings">State and economy</a>
          </div>
          <div className="cmp-selection">{editing ? [picker, summary] : [summary, picker]}</div>
          {/* a11y lane (docs/ACCESSIBILITY-CHECK.md): a pick or an unpick is announced, with what is now compared */}
          <p className="visually-hidden" role="status">{chosen.length < 2 ? `${chosen.length} picked. Pick at least two to compare.` : `Comparing ${chosen.map((c) => c.label).join(", ")}.`}</p>
          {chosen.length < 2 && <p className="notice">Pick at least two to compare.</p>}
          <p className="text-note cmp-economy">{ECONOMY_FRAMING} {CYCLE_BIAS} {plainCodes(answers.economy_note)} {econ !== "typical" && <span data-economy-note={econ}>{economyCompareNote(chosen.length ? chosen : answers.choices, econ)}</span>}</p>
          {chosen.length > 0 && (
            <div className="cmp-guide">
              <h2>How the estimates compare</h2>
              <p>Each change is relative to current law. Bars start at zero on the same scale. Select a median or range endpoint to trace it.</p>
            </div>
          )}
          <section className="compare-grid" aria-label="Comparison">
            {chosen.map((c) => {
              // Paul (2026-11-30): no figure, no bar: the reason only, and the bar scale ignores it.
              if (c.not_available) return <article key={c.id} className="compare-card cmp-unavailable" aria-labelledby={`cmp-${c.id}`}><h2 id={`cmp-${c.id}`}>{c.label}</h2><div><p data-not-available="figure">{c.not_available}</p>{c.limits.map((l, i) => <p key={i} className="text-small">{plainCodes(l)}</p>)}</div></article>;
              const r = c.conditions[econ];
              if (!r) return <div key={c.id} className="compare-card cmp-unavailable"><h2 id={`cmp-${c.id}`}>{c.label}</h2><p>No result under this economy.</p></div>;
              const o = odds(answers, c, econ)!;
              const pct = Math.round(answers.display_rules.odds.meaningful.share_of_current_law * 1000) / 10;
              const source = `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(c)}/conditions/${econ}/five_year`;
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
                  <p className="cmp-quantity"><RangeText q={r.five_year} choice={c} what={`${c.label}, additional homes permitted ${periodLabel(answers.forecast_years)}`} onShowMath={openMath} />.</p>
                  <RangeBar lo={r.five_year.p10} mid={r.five_year.p50} hi={r.five_year.p90} max={max} wide />
                  <div className="cmp-evidence">
                    <button type="button" className="button" onClick={() => openMath(c, "median (P50)", formatCount(r.five_year.p50))}>Show the math</button>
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
                    {c.separate_lines.map((l) => <p key={l.id} className="text-small separate-line">{l.in_headline ? (econ !== "typical" ? "Part of the typical-economy figure" : "Included") : "Separate line, not added"}: {l.label}, additional homes permitted relative to current law. <RangeText q={l.five_year} choice={c} what={l.label} onShowMath={showLine} steps={l.steps} />.</p>)}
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
