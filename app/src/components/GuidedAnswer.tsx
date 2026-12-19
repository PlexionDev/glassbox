/**
 * Landing and guided answer: what Glassbox is, then three clicks (state → bill or reform → economic conditions)
 * to one sentence with range, odds and confidence, a "why" line, Show the math and editable assumptions.
 */
import { plainCodes } from "../../lib/plain.ts";
import { useEffect, useState } from "react";
import { CYCLE_BIAS, ECONOMIES, ECONOMY_FRAMING, ECONOMY_LABEL, type Choice, type Economy } from "../../lib/answers.ts";
import { AboutLabels } from "./AboutLabels.tsx";
import { AnswerCard } from "./AnswerCard.tsx";
import { Precedents } from "./Precedents.tsx";
import { Assumptions } from "./Assumptions.tsx";
import { MarketContext, MarketContextError, hasMarketContext, usePulse } from "./MarketContext.tsx";
import { ShowMath, type MathFocus } from "./ShowMath.tsx";
import { Tabs } from "./Tabs.tsx";
import { readParam, writeParams } from "./url.ts";
import { useAnswers, useStateIndex } from "./useAnswers.ts";
import { NotCovered } from "./NotCovered.tsx";
import { coverageText, menuName, statesCount } from "../../lib/coverage.ts";
import { workspaceLink } from "../../lib/workspace.ts";
import { WORKSPACE_STATES } from "../../lib/scope.ts";

const BASE = import.meta.env.BASE_URL;
/** "A, B and C" */
const andList = (xs: string[]) => xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
const WORKSPACE_NAMES = andList(WORKSPACE_STATES.map((s) => s.name));

/**
 * D-436: the way from a guided answer into the workspace, carrying the state, the bill or reform and the economy
 * (lib/workspace.ts workspaceLink). A state the workspace does not cover is sent to the national map instead.
 */
function WorkspaceLink({ state, stateName, choice, economy }: { state: string; stateName: string; choice: Choice; economy: Economy }) {
  const link = workspaceLink(state, choice.id, economy);
  if (!link) {
    return (
      <aside className="workspace-cta" aria-label="Workspace" data-workspace-link="none">
        <p className="workspace-cta-text"><strong>The workspace covers {WORKSPACE_NAMES}.</strong> For {stateName}, the national map shows its current-law path beside the other states on it.</p>
        <a className="button" href={`${BASE}national/?show=${state}`}>Open the national map</a>
      </aside>
    );
  }
  // D-535: only Pennsylvania has permit history and counties in the workspace; every other state has its districts
  const where = state === "PA" ? "permit history and every county and district" : "the map and every House and Senate district";
  return (
    <aside className="workspace-cta" aria-label="Workspace" data-workspace-link={link.carried ? "carried" : "current"}>
      <p className="workspace-cta-text">
        {link.carried
          ? <><strong>See this on maps and charts.</strong> The workspace opens with {stateName}, this {choice.kind === "bill" ? "bill" : "reform"} and the {ECONOMY_LABEL[economy].toLowerCase()} economy chosen, and adds {where}.</>
          : <><strong>The workspace does not carry {choice.label}.</strong> It opens {stateName} at current law, with {where}.</>}
      </p>
      <a className="button button-primary workspace-cta-button" href={`${BASE}workspace/${link.query}`}>{link.carried ? "Open in the workspace" : `Open ${stateName} in the workspace`}</a>
    </aside>
  );
}

// E-134 (D-169): a condition shifts current-law homes by how far the baseline missed in that kind of period on the
// back-test, by county type. E-135 (D-173): downturn also applies the E-043 recession stress path to the reforms
// that do not read the baseline (ADU, missing middle, TOD and some levers); expansion has no stress path.
const ECONOMY_DETAIL: Record<Economy, string> = {
  typical: "Today's baseline: the run's simulated futures as published.",
  expansion: "Current-law homes shifted by how far the baseline missed in the 2010 to 2019 expansion start years (back-test, by county type). There is no expansion stress path.",
  downturn: "Current-law homes shifted by how far the baseline missed in the 2005 to 2009 bust start years (back-test, by county type). Downturn includes the recession stress path, a stress assumption, not a fitted relationship.",
};

function Option({ name, checked, disabled = false, onChange, title, detail }: { name: string; checked: boolean; disabled?: boolean; onChange: () => void; title: string; detail?: string }) {
  return (
    <label className={`option${checked ? " option-checked" : ""}${disabled ? " option-disabled" : ""}`}>
      <input type="radio" name={name} checked={checked} disabled={disabled} onChange={onChange} />
      <span><span className="option-title">{title}</span>{detail && <span className="option-detail">{detail}</span>}</span>
    </label>
  );
}

export function GuidedAnswer() {
  const { index, error: indexError } = useStateIndex();
  const [stateAbbr, setStateAbbr] = useState<string | null>(readParam("state")?.toUpperCase() ?? null);
  const [choiceId, setChoiceId] = useState<string | null>(readParam("choice"));
  const [economy, setEconomy] = useState<Economy>((readParam("economy") as Economy | null) ?? "typical");
  const [math, setMath] = useState<MathFocus | null>(null);
  const [tab, setTab] = useState("estimate");
  const pulse = usePulse();
  useEffect(() => setTab("estimate"), [stateAbbr]);
  const folder = index?.states.find((s) => s.abbr === stateAbbr)?.folder ?? null;
  const { answers, error } = useAnswers(folder);

  // A choice or economy the state's bundle does not have falls back (bills differ by state; economies by run).
  const choice: Choice | undefined = answers?.choices.find((c) => c.id === choiceId);
  const econ: Economy = answers && (!answers.economies_available.includes(economy) || (choice && !choice.conditions[economy])) ? "typical" : economy;
  useEffect(() => writeParams({ state: stateAbbr, choice: choiceId, economy: econ === "typical" ? null : econ }), [stateAbbr, choiceId, econ]);
  const unknownState = index !== null && stateAbbr !== null && folder === null;
  const bills = answers?.choices.filter((c) => c.kind === "bill") ?? [];
  const reforms = answers?.choices.filter((c) => c.kind === "reform") ?? [];
  const openMath = (c: Choice, label: string, value: string, extra?: MathFocus["extra"]) => setMath({ choice: c, label, value, economy: econ, ...(extra ? { extra } : {}) });

  return (
    <>
      <section aria-labelledby="landing-title">
        <h1 id="landing-title">Glassbox Housing</h1>
        <p className="landing-lede">An open, glass-box model of housing legislation. Every number traceable. Pick a state and a bill or reform to see how many more homes are likely to be permitted over five years than under current law, as a range with odds, and why.</p>
        <ul className="landing-points">
          <li>Estimates are ranges from thousands of simulated futures, never a single number, and always relative to current law.</li>
          <li>Every figure opens to its calculation, inputs, sources and the command that reproduces it.</li>
          <li>The method is tested against reforms that already happened; its assumptions are shown with their evidence and can be changed.</li>
        </ul>
        <div className="landing-cta">
          <a className="button button-primary" href={`${BASE}workspace/`}>Open the workspace</a>
          <p className="text-small">The full tool for {index ? andList(index.states.map((s) => s.name)) : WORKSPACE_NAMES}: five-year ranges, maps and every district on one screen, with permit history for Pennsylvania. Or answer the three questions below.</p>
        </div>
      </section>

      <form className="guided-steps" aria-label="Guided answer" onSubmit={(e) => e.preventDefault()}>
        <fieldset className="step">
          <legend className="step-legend"><span className="step-number">1.</span> State</legend>
          {indexError && <p role="alert" className="panel panel-error">The state list could not be loaded: {indexError}</p>}
          {index && index.states.length > 8 ? (
            // D-460 (states lane): with every state listed, one menu (name and coverage label) instead of a long list of options
            <label className="field">State{" "}
              <select value={stateAbbr ?? ""} onChange={(e) => { setStateAbbr(e.target.value || null); setChoiceId(null); }} aria-label="State">
                {!stateAbbr && <option value="">Pick a state</option>}
                {index.states.map((s) => <option key={s.abbr} value={s.abbr}>{menuName(s)}</option>)}
              </select>
            </label>
          ) : <div className="option-list">
            {index?.states.map((s) => (
              <Option key={s.abbr} name="state" checked={stateAbbr === s.abbr} onChange={() => { setStateAbbr(s.abbr); setChoiceId(null); }} title={s.name} />
            ))}
          </div>}
          {stateAbbr && index?.states.find((s) => s.abbr === stateAbbr)?.coverage && <p className="step-note" data-coverage={index.states.find((s) => s.abbr === stateAbbr)!.coverage!.level}>Coverage: {coverageText(index.states.find((s) => s.abbr === stateAbbr)!.coverage)}</p>}
          {index && <p className="step-note">Bill and reform results are here for {andList(index.states.length > 8 ? [statesCount(index.states.map((s) => s.abbr))] : index.states.map((s) => s.name))}.{(index.not_covered ?? []).filter((x) => /held back/.test(x.reason)).map((x) => ` ${x.reason}`).join("")} For each of 49 states and DC, the <a href={`${BASE}national/`}>national map</a> shows its current-law path.</p>}
        </fieldset>

        {stateAbbr && (
          <fieldset className="step">
            <legend className="step-legend"><span className="step-number">2.</span> Bill or reform</legend>
            {error && <p role="alert" className="panel panel-error">This state's results could not be loaded: {error}</p>}
            {unknownState && index && <NotCovered abbr={stateAbbr.toUpperCase()} page="The guided answer for bills and reforms" covered={index.states} hrefFor={(a) => `${import.meta.env.BASE_URL}guided/?state=${a}`} />}
            {!answers && !error && !unknownState && <p aria-live="polite">Loading {stateAbbr} results.</p>}
            {answers && (
              <div className="option-groups">
                {bills.length > 0 && <p className="option-group-label" id="group-bills">Bills in the legislature</p>}
                {bills.length > 0 && <div role="group" aria-labelledby="group-bills" className="option-list">{bills.map((c) => <Option key={c.id} name="choice" checked={choiceId === c.id} onChange={() => setChoiceId(c.id)} title={c.label} detail={c.stand_in ? `${c.description} Shown as a ${c.stand_in}.` : c.description} />)}</div>}
                {reforms.length > 0 && <p className="option-group-label" id="group-reforms">Reform benchmarks</p>}
                {reforms.length > 0 && <div role="group" aria-labelledby="group-reforms" className="option-list">{reforms.map((c) => <Option key={c.id} name="choice" checked={choiceId === c.id} onChange={() => setChoiceId(c.id)} title={c.label} detail={c.description} />)}</div>}
              </div>
            )}
          </fieldset>
        )}

        {answers && choice && (
          <fieldset className="step">
            <legend className="step-legend"><span className="step-number">3.</span> Economic conditions</legend>
            <p className="step-note">{ECONOMY_FRAMING} {CYCLE_BIAS}</p>
            <div className="option-list">
              {ECONOMIES.map((e) => {
                const has = !!choice.conditions[e];
                return <Option key={e} name="economy" checked={econ === e} disabled={!has} onChange={() => setEconomy(e)} title={`${ECONOMY_LABEL[e]}${e === "typical" ? " (default)" : ""}`} detail={has ? ECONOMY_DETAIL[e] : answers.economies_available.includes(e) ? "Not computed for this choice." : "Not in this run yet."} />;
              })}
            </div>
            <p className="step-note">{plainCodes(answers.economy_note)}</p>
            {answers.economy_limits.length > 0 && (
              <details className="step-note">
                <summary>What changes with the economy</summary>
                <ul className="limits-list">{answers.economy_limits.map((l) => <li key={l}>{plainCodes(l)}</li>)}</ul>
              </details>
            )}
          </fieldset>
        )}
      </form>

      {answers && choice && (() => {
        const estimate = (
          <>
            <WorkspaceLink state={answers.state_abbr} stateName={answers.state} choice={choice} economy={econ} />
            <AnswerCard answers={answers} choice={choice} economy={econ} onShowMath={openMath} />
            <Precedents mechanism={choice.mechanism} />
            <AboutLabels answers={answers} choice={choice} economy={econ} />
            <Assumptions key={choice.id} choice={choice} run={answers.runs[choice.run]!} onShowMath={(label, value, extra) => openMath(choice, label, value, extra)} />
            <p className="text-note">Compare this with other reforms side by side on the <a href={`${import.meta.env.BASE_URL}compare/?state=${answers.state_abbr}&picks=${choice.id}`}>comparison page</a>{answers.districts && <>, or see every House and Senate district in the <a href={`${import.meta.env.BASE_URL}chamber/?state=${answers.state_abbr}`}>chamber view</a> or on the <a href={`${import.meta.env.BASE_URL}map/?state=${answers.state_abbr}`}>district map</a></>}.</p>
          </>
        );
        // Market context (D-193): a second tab with the state's current readings; no tab for a state without them (masked states, D-157).
        const fips = pulse.doc?.states.find((s) => s.abbr === answers.state_abbr)?.fips;
        return (
          <>
            {fips && pulse.doc && hasMarketContext(pulse.doc, fips)
              ? <Tabs label={`${answers.state} views`} active={tab} onChange={setTab} tabs={[
                  { id: "estimate", label: "Estimate", content: estimate },
                  { id: "market", label: "Market context", content: <MarketContext doc={pulse.doc} stateFips={fips} /> },
                ]} />
              : <>{estimate}<MarketContextError error={pulse.error} /></>}
            <ShowMath answers={answers} focus={math} onClose={() => setMath(null)} />
          </>
        );
      })()}
    </>
  );
}
