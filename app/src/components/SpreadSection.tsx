/**
 * "How much do the choices matter?" (D-542), a section of the Methods and evidence page: where each published figure
 * sits among the reasonable ways of running the model, one dot chart, and a link to the full page (docs/SPREAD.md).
 * Reads app/public/bundles/spread.json (app/scripts/build-spread.ts); copies figures, computes none.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { ADU_BILLS, ADU_RECORD_SENTENCE, SPREAD_LEAD, SPREAD_PAGE, SPREAD_STATUS, SPREAD_TITLE, parseSpread, spreadSentence, type SpreadFile } from "../../lib/spread.ts";

const BASE = import.meta.env.BASE_URL;
const reader = fetchReader(`${BASE}bundles`);

export function SpreadSection() {
  const [f, setF] = useState<SpreadFile | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { reader.json("spread.json").then((x) => setF(parseSpread(x))).catch(() => setErr(true)); }, []);
  return <SpreadView f={f} err={err} base={BASE} />;
}

/** The section itself, from a loaded spread file (rendered by tests/app/spread.test.ts). */
export function SpreadView({ f, err, base }: { f: SpreadFile | null; err: boolean; base: string }) {
  return (
    <section aria-labelledby="ev-spread" id="choices">
      <h2 id="ev-spread">{SPREAD_TITLE}</h2>
      <p>{SPREAD_LEAD}</p>
      {err && <p role="alert">The results of this check could not be loaded, so nothing is shown.</p>}
      {!err && !f && <p aria-live="polite">Loading.</p>}
      {f && (
        <>
          <ul>{f.headlines.map((h) => <li key={h.id}>{spreadSentence(h)}</li>)}</ul>
          {f.headlines.some((h) => ADU_BILLS.includes(h.id)) && <p>HB 2186 and SB 1346: {ADU_RECORD_SENTENCE}</p>}
          <p>{SPREAD_STATUS}</p>
          {f.disclosures.length > 0 && <ul>{f.disclosures.map((d) => <li key={d}>{d}</li>)}</ul>}
          {f.states && f.states.with_runs > 0 && (
            <p>Every other state's current-law baseline: {f.states.runs_done} of {f.states.runs_planned} planned runs finished across {f.states.with_runs} states; {Object.keys(f.states.edges).length
              ? `the published figure sits at an edge of its spread in ${Object.entries(f.states.edges).map(([s, e]) => `${s} (${e})`).join(", ")}. A high edge means most other reasonable ways of running it give less.`
              : "no state's published figure sits at an edge of its spread."}</p>
          )}
          <figure>
            <img src={`${base}${f.chart}`} alt="Dot chart: for each headline, each reasonable way of running the model, placed by how far its median is from the published median; the published figure is a dark line." className="ev-chart" />
          </figure>
          <p>Every choice with its source, every run with its command, and the choices that could not be run: <code>{SPREAD_PAGE}</code>. A side analysis: no published figure is taken from it.</p>
        </>
      )}
    </section>
  );
}
