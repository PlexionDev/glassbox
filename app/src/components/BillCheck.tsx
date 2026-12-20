/**
 * One checkable page per bill (D-532): the bill's label and figure, the track record for that kind of reform (every
 * scored case of its kind, from the pooled calibration), the evidence behind the lever, and the command that rebuilds
 * the figure. Reads app/public/bundles/pa/answers.json (the figure, as every other page shows it) and
 * app/public/bundles/evidence.json. ?bill=<id> picks the bill; without it the page lists them. No record codes: every
 * bundle sentence goes through plainCodes.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { parseAnswers, reproduceLine, type AnswersFile, type Choice } from "../../lib/answers.ts";
import { BILLS, LEVER_OF, REBUILD, figureSentence, parseEvidence, trackRecord, trackSentence, type EvidenceFile } from "../../lib/evidence.ts";
import { plainCodes } from "../../lib/plain.ts";
import { readParam } from "./url.ts";
import { CalTable, LeverCard } from "./EvidenceTables.tsx";

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);

function OneBill({ a, c, f }: { a: AnswersFile; c: Choice; f: EvidenceFile }) {
  const run = a.runs[c.run];
  const lever = f.effects.levers.find((l) => l.id === LEVER_OF[c.mechanism]);
  const { rows } = trackRecord(f, c.mechanism);
  const label = c.headline_caution ?? c.read_first;
  const sentence = figureSentence(c);
  return (
    <article className="ev-bill" data-bill={c.id}>
      <h1>{c.label}</h1>
      {label && <p className="sc-fresh" data-label="1"><strong>{plainCodes(label)}</strong></p>}
      <p>{plainCodes(c.description)}</p>
      <section aria-labelledby="bc-figure">
        <h2 id="bc-figure">The figure</h2>
        {sentence ? <p className="sc-tally" data-src={`bundles/pa/answers.json#${c.id}`}>{sentence}</p> : <p>No figure is stored for this bill under a typical economy.</p>}
        <p>{c.measure}. <a href={BASE + "methods/?state=PA&policy=" + encodeURIComponent(c.id) + "#lab"}>Stress test this proposal in Evidence Lab</a>.</p>
        {(c.id === "hb2186" || c.id === "sb1346") && <p>
          <a href={BASE + "methods/#city-coverage"}>See what changes if Philadelphia and Pittsburgh are included</a>. Both estimates count ADUs on lots with a detached house, including conversions. The city comparison leaves the approval deadline and the house-size cap off.
        </p>}
      </section>
      <section aria-labelledby="bc-track">
        <h2 id="bc-track">Track record for this kind of reform</h2>
        <p>{trackSentence(f, c.mechanism)}</p>
        {c.mechanism === "adu" && <p data-src={f.calibration.locked_adu.source}>{f.calibration.locked_adu.name}, as recorded: {f.calibration.locked_adu.result_as_recorded}.</p>}
        {rows.length > 0 && <CalTable rows={rows} caption="Each past reform of this kind, already scored" />}
      </section>
      {lever && <section aria-labelledby="bc-evidence">
        <h2 id="bc-evidence">The evidence behind it</h2>
        <LeverCard lv={lever} />
      </section>}
      <section aria-labelledby="bc-rebuild">
        <h2 id="bc-rebuild">Rebuild it yourself</h2>
        <p><a href={BASE + "methods/#verify"}>Check the recorded figures offline</a>. Refreshing live sources can change the results.
          {c.id === "sb1346" && <> The sample replay covers the state and counties. District results need a separate block assignment file.</>}</p>
        {run ? <p><code>{reproduceLine(run, a.state_fips)}</code></p> : <p>The run for this figure is not in the bundle.</p>}
        <p>The track record and evidence tables: <code>{REBUILD}</code>.</p>
        <ul className="sc-files">
          <li>The figure: <code>app/public/bundles/pa/answers.json</code>, the choice named {c.id}</li>
          <li>Scored results: <code>validation/effects/reform_calibration.json</code>, copied from <code>validation/calibration_card.json</code></li>
          <li>Measured effects: <code>validation/effects/measured_effects.json</code> and <code>docs/EVIDENCE-EFFECTS.md</code></li>
        </ul>
      </section>
      <p><a href={`${BASE}methods/`}>All the evidence tables</a> · <a href={`${BASE}scorecard/`}>The full test record</a></p>
    </article>
  );
}

export function BillCheck() {
  const [a, setA] = useState<AnswersFile | null>(null);
  const [f, setF] = useState<EvidenceFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([reader.json("pa/answers.json"), reader.json("evidence.json")])
      .then(([x, y]) => { setA(parseAnswers(x)); setF(parseEvidence(y)); })
      .catch((e: unknown) => setErr(String(e)));
  }, []);
  const want = readParam("bill");
  if (err) return <div role="alert" className="panel panel-error"><h1>Check a bill</h1><p>The bill figures could not be loaded, so nothing is shown.</p></div>;
  if (!a || !f) return <p aria-live="polite">Loading the bill check.</p>;
  const c = want ? a.choices.find((x) => x.id === want && x.kind === "bill") : undefined;
  if (c) return <div className="sc-page"><OneBill a={a} c={c} f={f} /></div>;
  return (
    <div className="sc-page">
      <h1>Check a bill</h1>
      {want && <p role="alert">No bill named {want} is stored, so no figure is shown. Pick one below.</p>}
      <p>One page per bill: its figure with its label, the track record for that kind of reform, the evidence behind it and the command that rebuilds it.</p>
      <ul>{BILLS.map((b) => <li key={b.id}><a href={`${BASE}bill-check/?bill=${b.id}`}>{b.label}</a></li>)}</ul>
    </div>
  );
}
