/** The guided answer: one sentence with range and odds, what is known (range, data, track record: D-480), a "why" line,
 *  separate lines, limits and reproduce. */
import { OtherEstimates } from "./OtherEstimates.tsx";
import { otherEstimates } from "../../lib/otherEstimates.ts";
import type { AnswersFile, Choice, Economy, MathStep, Part, Quant } from "../../lib/answers.ts";
import { ECONOMY_LABEL, answerParts, literatureText, TOD_LAND_PRICE, oddsSentences, periodLabel, whyLine, zoningLine } from "../../lib/answers.ts";
import { formatCount } from "../../lib/stats.ts";
import { RangesNote } from "./RangesNote.tsx";
import { FigureSources } from "./Provenance.tsx";
import { plainCodes, stateSumNote } from "../../lib/plain.ts";
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { lensView, type LensArea, type LensIndex, type LensPick } from "../../lib/funnel.ts";
import { decodeLensArea } from "../../lib/lensFormat.ts";
import type { PolicyId } from "../../lib/workspace.ts";
import { backtests, censusBasis } from "../../lib/displayFigures.ts";
import { baselineFacts, knownFacts, plainLimit, RANGE_CHANCE, RANGE_HIGH, RANGE_LOW } from "../../lib/knownFacts.ts";
import { KnownFacts } from "./KnownFacts.tsx";
import { MiddleRange, useDisplayFigures, useLockedAdu } from "./workspace/RangeContext.tsx";
import { ResultLabel, carriesHeldOut, lawFolds } from "./ResultLabel.tsx";
import { PermitScope } from "./PermitScope.tsx";
import { ShareCard } from "./ShareCard.tsx";
import { ReporterQuestions } from "./ReporterQuestions.tsx";
import { FREEZE } from "../../lib/freeze.ts";
import { TOWN_BILLS } from "../../lib/town/data.ts";
import { SCENARIO_NOTE, isDemoted, repeatsLabel, resultLabel } from "../../lib/resultLabels.ts";

/**
 * Lane L item 2 (D-397): the guided answer's Five Lenses read the state's lens file (bundles/pa/lenses/state/42.json,
 * official settings), the same file and wording as the workspace; the old answers.json strip is no longer shown, and
 * where no lens file holds the policy nothing is shown.
 */
function StateLenses({ state, policy }: { state: string; policy: string }) {
  const [pick, setPick] = useState<LensPick | null>(null);
  useEffect(() => {
    if (state !== "PA") { setPick(null); return; }
    let live = true;
    const r = fetchReader(`${import.meta.env.BASE_URL}bundles/pa`);
    Promise.all([r.json("lenses/index.json"), r.json("lenses/state/42.json")])
      .then(([li, la]) => { if (live) setPick(lensView({ area: decodeLensArea<LensArea>(la), index: li as LensIndex, policy: policy as PolicyId, settingKey: "official", path: "bundles/pa/lenses/state/42.json" })); })
      .catch(() => { if (live) setPick(null); });
    return () => { live = false; };
  }, [state, policy]);
  if (!pick?.ok) return null;
  return <p className="answer-line" data-lenses="bundle">Five lenses (is it allowed, can the site handle it, does the market want it, can it be funded, will anyone build it): {pick.lenses.map((l) => `${l.name}: ${l.text}`).join("; ")}. {pick.bottleneck}</p>;
}

export type OpenMath = (choice: Choice, label: string, value: string, extra?: { title: string; steps: MathStep[] }) => void;

export function Parts({ parts, choice, onShowMath, extra }: { parts: Part[]; choice: Choice; onShowMath: OpenMath; extra?: { title: string; steps: MathStep[] } }) {
  return (
    <>
      {parts.map((p, i) =>
        typeof p === "string" ? <span key={i}>{p}</span> : (
          <button key={i} type="button" className="figure-link" onClick={() => onShowMath(choice, p.label, p.figure, extra)} aria-label={`${p.figure}, ${p.label}: show the math`}>{p.figure}</button>
        ),
      )}
    </>
  );
}

export function RangeText({ q, choice, what, onShowMath, steps }: { q: Quant; choice: Choice; what: string; onShowMath: OpenMath; steps?: MathStep[] }) {
  return (
    <Parts choice={choice} onShowMath={onShowMath} extra={steps?.length ? { title: `This figure: ${what}`, steps } : undefined} parts={[
      "Median ", { figure: formatCount(q.p50), label: `median, ${what}` }, ". Between ",
      { figure: formatCount(q.p10), label: `${RANGE_LOW}, ${what}` }, " and ",
      { figure: formatCount(q.p90), label: `${RANGE_HIGH}, ${what}` }, " " + RANGE_CHANCE,
    ]} />
  );
}

/** The "About these labels" panel is a closed <details>: open it when its link is followed. */
export function openAboutLabels(): void {
  const d = document.getElementById("about-labels");
  if (d instanceof HTMLDetailsElement) d.open = true;
}

export function AnswerCard({ answers, choice, economy, onShowMath }: { answers: AnswersFile; choice: Choice; economy: Economy; onShowMath: OpenMath }) {
  const figs = useDisplayFigures();
  const adu = useLockedAdu();
  const parts = answerParts(answers, choice, economy);
  const run = answers.runs[choice.run]!;
  if (!parts) return <p className="notice">No result for {choice.label} under this economy in the run.</p>;
  // Paul (2026-11-30): no figure, only the reason and the plain limits (no range, odds, median or 0).
  if (choice.not_available) return (
    <section className="answer" aria-labelledby="answer-title">
      <h2 id="answer-title">{answers.state}: {choice.label}</h2>
      <p className="answer-sentence" data-not-available="figure">{choice.not_available}</p>
      {choice.limits.map((l, i) => <p key={i} className="answer-line">{plainCodes(l)}</p>)}
    </section>
  );
  const r = choice.conditions[economy]!;
  const mh = answers.context.manufactured_placed_five_year;
  const why = whyLine(choice);
  const o = oddsSentences(answers, choice, economy);
  const typicalOnly = economy !== "typical";
  return (
    <section className="answer" aria-labelledby="answer-title">
      <h2 id="answer-title">{answers.state}: {choice.label}{choice.stand_in && <> <span className="badge badge-stand-in">{choice.stand_in}</span></>}</h2>
      <div aria-live="polite">
        {/* Paul (2026-12-10): the plain label comes before any number; a demoted result is a scenario, not the headline */}
        {choice.already_law && !lawFolds(resultLabel(choice, adu), choice.already_law) && <p className="answer-line answer-already-law" data-already-law="1">{choice.already_law}</p>}
        <ResultLabel label={resultLabel(choice, adu)} law={choice.already_law} />
        {isDemoted(choice) && <p className="answer-scenario" data-scenario="true">{SCENARIO_NOTE}</p>}
        <p className={isDemoted(choice) ? "answer-line" : "answer-sentence"}><Parts parts={parts} choice={choice} onShowMath={onShowMath} /></p>
        {choice.headline_caution && !repeatsLabel(choice.headline_caution, resultLabel(choice, adu)) && <p className="answer-line answer-caution">{plainCodes(choice.headline_caution)}</p>}
        {choice.reach_note && <p className="answer-line">{plainCodes(choice.reach_note)}</p>}
        {choice.mechanism === "tod" && <p className="answer-line answer-caution" data-caveat="tod-land">{TOD_LAND_PRICE}</p>}
        <PermitScope answers={answers} choice={choice} />
        <ShareCard input={{ answers, choice, economy, adu, modelVersion: FREEZE.tag }} />
        {o && <p className="answer-line">{o.any}</p>}
        {o && <p className="answer-line">{o.meaningful}</p>}
        {choice.back_tested === false && <p className="answer-line text-small">No odds are given for this result: its method has not been back-tested on past reforms, so only the range is shown.</p>}
        <RangesNote ranges={answers.ranges} />
        <KnownFacts facts={knownFacts(answers, choice, economy, { backtests: backtests(figs) })} onAbout={openAboutLabels} heldOut={carriesHeldOut(resultLabel(choice, adu))} />
        {/* lane f6/headline: one figure above; the other estimates in one titled block, each saying what it is */}
        <OtherEstimates block={otherEstimates(choice)}>
          {choice.mechanism === "missing_middle" && <MiddleRange q={[r.five_year.p10, r.five_year.p50, r.five_year.p90]} mark={censusBasis(figs, answers.state_abbr, choice.id)} src={`bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(choice)}/conditions/${economy}/five_year`} />}
        </OtherEstimates>
        {choice.mechanism === "missing_middle" && !otherEstimates(choice) && <MiddleRange q={[r.five_year.p10, r.five_year.p50, r.five_year.p90]} mark={censusBasis(figs, answers.state_abbr, choice.id)} src={`bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(choice)}/conditions/${economy}/five_year`} />}
        {zoningLine(choice) && <p className="answer-line text-small" data-zoning="borrowed">{zoningLine(choice)}</p>}
        <StateLenses state={answers.state_abbr} policy={choice.id} />
      </div>
      {r.stress_label && <p className="text-note">Under {ECONOMY_LABEL[economy].toLowerCase()} conditions: {plainCodes(r.stress_label)}.</p>}
      {typicalOnly && (r.same_as_typical
        ? <p className="text-note">This reform's added homes do not depend on current-law homes, so its range is the same under every economy; only the current-law comparison and the meaningful threshold{o ? " (and so its chance)" : ""} move. The year-by-year path, counties, assumptions panel, separate lines and literature benchmark below are from the typical economy.</p>
        : <p className="text-note">Under {ECONOMY_LABEL[economy].toLowerCase()} conditions the five-year statewide range, the current-law comparison,{o ? " the odds" : ""} and the range line change; the year-by-year path, counties, assumptions panel, separate lines and literature benchmark below are from the typical economy. Statewide ranges under expansion and downturn were not checked against the back-test and are likely too narrow.</p>)}
      {why && <p className="answer-why">{why}</p>}
      {choice.cost_only && <p className="text-note">Cost-only headline: counts homes that pencil because of the cost saving; the site-feasibility effect is reported on its own line below and not added.</p>}

      {choice.separate_lines.map((l) => (
        <p key={l.id} className="separate-line">
          <strong>{l.in_headline ? (typicalOnly ? "Part of the typical-economy figure" : "Included in the figure above") : "Separate line, not added above"}: {l.label}{typicalOnly ? " (typical economy)" : ""}.</strong> <RangeText q={l.five_year} choice={choice} what={l.label} onShowMath={onShowMath} steps={l.steps} />. <span className="text-small">{plainCodes(l.note)}</span>
        </p>
      ))}
      {mh && (
        <p className="separate-line">
          <strong>Separate line, not added above: manufactured homes placed {answers.forecast_years[0]} to {answers.forecast_years[answers.forecast_years.length - 1]} under current law{typicalOnly ? " (typical economy)" : ""}.</strong>{" "}
          <RangeText q={mh} choice={choice} what="manufactured homes placed, current law" onShowMath={onShowMath} steps={answers.context.manufactured_steps} />. <span className="text-small">{plainCodes(answers.context.manufactured_note ?? "")}</span>
        </p>
      )}
      <p className="text-note">Homes likely to be permitted over the same years under current law (the baseline): <RangeText q={r.baseline_five_year} choice={choice} what="homes likely permitted under current law" onShowMath={onShowMath} />.</p>
      <p className="text-note" data-state-sum="1">{stateSumNote(answers.state_abbr)}</p>
      <KnownFacts facts={baselineFacts(r.baseline_five_year, backtests(figs))} className="known-facts-baseline" />

      {choice.literature && (
        <div className="literature-benchmark" role="note" aria-label="Literature benchmark">
          <p><span className="badge">literature benchmark</span> Rents and home values, not measured by Glassbox.</p>
          {choice.literature.status === "estimated" && choice.literature.rent_change_pct ? (
            <p className="text-note" data-literature="ranges">{literatureText(choice.literature)}</p>
          ) : null}
          {choice.literature.status === "estimated" && choice.literature.rent_change_pct ? (
            <p className="text-note" data-one-signed="1">This range is one-signed by construction: the benchmark never lets added homes raise rents or values, and its upper end of zero also stands for the studies that find little or no rent effect. It is a market-wide average and says nothing about particular neighbourhoods, renters or owners, or income groups.</p>
          ) : (
            <p className="text-note">Not estimated. {plainCodes(choice.literature.reason ?? "")}</p>
          )}
        </div>
      )}

      <details>
        <summary>Limits</summary>
        <ul className="limits-list">
          {answers.limits.map((l) => <li key={l}>{plainCodes(plainLimit(l))}</li>)}
          {choice.limits.map((l) => <li key={l} className="text-note">{plainCodes(l)}</li>)}
        </ul>
      </details>
      <ReporterQuestions input={{ answers, choice, economy, adu }} />
      <div className="answer-actions">
        <button type="button" className="button button-primary" onClick={() => onShowMath(choice, "median (P50)", formatCount(r.five_year.p50))}>Show the math</button>
        <a className="button" href="#assumptions-title">Change an assumption</a>
        {/* D-540: the constituent page for this bill, in English and Spanish */}
        {answers.state_abbr === "PA" && (TOWN_BILLS as string[]).includes(choice.id) && <>
          <a className="button" href={`${import.meta.env.BASE_URL}town/#bill=${choice.id}`} data-town-link="en">What it means for my town</a>
          <a className="button" href={`${import.meta.env.BASE_URL}town/#bill=${choice.id}&lang=es`} lang="es" hrefLang="es" data-town-link="es">En español</a>
        </>}
      </div>
      {/* D-443: the run, its sources, the command and a citation, in the shared readable sources view */}
      <FigureSources label="Show sources" meta={{
        id: `answer-${choice.id}`,
        topic: choice.kind === "bill" ? "bills" : "reform",
        title: `${answers.state}: ${choice.label}`,
        figure: `${choice.label}: ${formatCount(r.five_year.p50)} added homes (range ${formatCount(r.five_year.p10)} to ${formatCount(r.five_year.p90)})`,
        what: `median and range of added homes likely permitted over five years, ${periodLabel(answers.forecast_years)}, relative to current law, ${ECONOMY_LABEL[economy].toLowerCase()} economy`,
        lines: [`published run ${run.run_id}`, `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(choice)}/conditions/${economy}/five_year`],
        runIds: [run.run_id],
        steps: choice.math.steps,
        assumptions: choice.assumptions,
      }} />
    </section>
  );
}
