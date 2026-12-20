/**
 * Read a bill's clauses, for any state the site covers (bill reader lane; Paul's ruling: uploads give figures only in
 * Pennsylvania). In Pennsylvania the page points to the workspace's "Test your bill text", where the full lever set
 * gives a figure for the clauses modelled. In every other state the same written rules (lib/billMapper.ts) show which
 * clauses were found and which levers they would set, with every clause not modelled, every value outside what the model
 * holds and every contradiction flagged, and never a figure: no stored run, benchmark or nearest run stands in.
 * The pasted text stays in this browser.
 */
import { useState } from "react";
import { readParam } from "./url.ts";
import { useStateIndex } from "./useAnswers.ts";
import { ClauseReading, PA_ONLY_LINE, paUploadHref } from "./BillUpload.tsx";
import { StateOptions } from "./StateOptions.tsx";
import { NotCovered } from "./NotCovered.tsx";

const BASE = import.meta.env.BASE_URL;

export function BillReaderPage() {
  const { index, error } = useStateIndex();
  const [abbr, setAbbr] = useState(() => (readParam("state") ?? "PA").toUpperCase());
  const st = index?.states.find((s) => s.abbr === abbr) ?? null;
  const pick = (a: string) => {
    setAbbr(a);
    window.history.replaceState(null, "", `${window.location.pathname}?state=${a}`);
  };
  return (
    <div className="bill-reader" data-bill-reader={abbr}>
      <h1>Read a bill's clauses</h1>
      <p>Paste a bill or load a text file to see which rules Glassbox recognizes and which need review. The text stays in this browser and is never sent anywhere.</p>
      {error && <p role="alert" className="panel panel-error">{error}</p>}
      <div className="controls">
        <label>State{" "}
          <select value={st ? abbr : ""} onChange={(e) => pick(e.target.value)} data-bill-state="1">
            {!st && <option value="" disabled>Pick a state</option>}
            <StateOptions rows={index?.states ?? []} />
          </select>
        </label>
      </div>
      {index && !st && <NotCovered abbr={abbr} page="Reading a bill's clauses" covered={index.states} hrefFor={(a) => `${BASE}bill/?state=${a}`} />}
      {st && st.abbr === "PA" && (
        <section className="ws-card" aria-labelledby="bill-reader-title">
          <h2 id="bill-reader-title" className="ws-h2">Pennsylvania clause preview</h2>
          <p className="ws-note" data-pa-upload="1">This preview shows clauses only. To see an estimate, <a href={paUploadHref(BASE)}>open the Pennsylvania workspace</a> and try the example or paste your text there.</p>
          <ClauseReading key={st.abbr} stateName={st.name} />
        </section>
      )}
      {st && st.abbr !== "PA" && (
        <section className="ws-card" aria-labelledby="bill-reader-title">
          <h2 id="bill-reader-title" className="ws-h2">{st.name}: clauses and levers, no figure</h2>
          <p className="ws-note" data-upload-elsewhere={st.abbr}>{PA_ONLY_LINE} <a href={paUploadHref(BASE)}>Map a bill's text in Pennsylvania</a></p>
          <ClauseReading key={st.abbr} stateName={st.name} />
        </section>
      )}
    </div>
  );
}
