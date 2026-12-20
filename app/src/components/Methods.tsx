/**
 * Methods and evidence page (D-532): the four evidence tables (measured effects by lever, the pooled reform calibration,
 * the baseline against the naive rule, the headlines beside outside estimates), the one-page check for each bill, and
 * the next steps that would have to be tested before adoption. Reads app/public/bundles/evidence.json.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { BILLS, METHODS_LEAD, METHODS_TITLE, NEXT_STEPS, NEXT_STEPS_CHECK, NEXT_STEPS_INTRO, NEXT_STEPS_TITLE, REBUILD, parseEvidence, type EvidenceFile } from "../../lib/evidence.ts";
import { BaselineSection, CalibrationSection, EffectsSection, OutsideSection } from "./EvidenceTables.tsx";
import { EvidenceLab } from "./EvidenceLab.tsx";
import { labTabs, type LabTab } from "../../lib/evidenceLab.ts";
import { EconomicEvidence } from "./EconomicEvidence.tsx";
import { SpreadSection } from "./SpreadSection.tsx";
import { SPREAD_TITLE } from "../../lib/spread.ts";


const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);

export function useEvidence(): [EvidenceFile | null, string | null] {
  const [f, setF] = useState<EvidenceFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { reader.json("evidence.json").then((x) => setF(parseEvidence(x))).catch((e: unknown) => setErr(String(e))); }, []);
  return [f, err];
}

function currentLab() {
  const name = window.location.hash.slice(1);
  return Object.hasOwn(labTabs, name) ? name as LabTab : null;
}
export function Methods() {
  const [tab, setTab] = useState(currentLab);
  useEffect(() => {
    const change = () => {
      if (location.hash === "#main") return;
      const next = currentLab();
      setTab(next);
      if (next || tab) requestAnimationFrame(() => {
        const target = document.getElementById(location.hash.slice(1));
        if (target) target.scrollIntoView();
        else window.scrollTo(0, 0);
      });
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, [tab]);
  const [f, err] = useEvidence();
  if (err) return <div role="alert" className="panel panel-error"><h1>{METHODS_TITLE}</h1><p>The evidence tables could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading the evidence tables.</p>;
  if (tab) return <EvidenceLab evidence={f} tab={tab} />;
  return (
    <div className="sc-page ev-page">
      <h1>{METHODS_TITLE}</h1>
      <EconomicEvidence evidence={f} />
      <h2>Sources and full tables</h2>
      <p className="sc-lead">{METHODS_LEAD}</p>
      <nav aria-label="On this page" className="sc-how">
        <ul>
          <li><a href="#effects">What stands behind each reform figure</a></li>
          <li><a href="#calibration">Every reform forecast on record, pooled</a></li>
          <li><a href="#baseline">The no-reform baseline against a simple rule</a></li>
          <li><a href="#outside">The headlines beside outside estimates</a></li>
          <li><a href="#choices">{SPREAD_TITLE}</a></li>
          <li><a href="#bills">Check a bill on one page</a></li>
          <li><a href="#next">{NEXT_STEPS_TITLE}</a></li>
        </ul>
      </nav>
      <p>Rebuild every table from the repository, offline: <code>{REBUILD}</code>. The full tables with every source are in <code>docs/EVIDENCE-EFFECTS.md</code>.</p>
      <EffectsSection f={f} />
      <CalibrationSection f={f} />
      <BaselineSection f={f} />
      <OutsideSection f={f} />
      <SpreadSection />
      <section aria-labelledby="ev-bills" id="bills">
        <h2 id="ev-bills">Check a bill on one page</h2>
        <p>One page per bill: its figure with its label, the track record for that kind of reform, the evidence behind it and the command that rebuilds it.</p>
        <ul>{BILLS.map((b) => <li key={b.id}><a href={`${BASE}bill-check/?bill=${b.id}`}>{b.label}</a></li>)}</ul>
      </section>
      <section aria-labelledby="ev-next" id="next">
        <h2 id="ev-next">{NEXT_STEPS_TITLE}</h2>
        <p>{NEXT_STEPS_INTRO}</p>
        <ul>{NEXT_STEPS.map((s) => <li key={s}>{s}</li>)}</ul>
        <p>{NEXT_STEPS_CHECK}</p>
      </section>
    </div>
  );
}
