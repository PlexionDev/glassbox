/**
 * Promise and delivery page (f7/record): one section per housing law that passed and that Glassbox carries with its own
 * published figure. Each shows the law, the figure as published with its run ID and the day it was fixed, the
 * current-law path that includes the law, and the delivery table: actual permits beside the path once the forecast
 * log has scored them, and until then when each is due. Reads app/public/bundles/promise.json (lib/promise.ts).
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { longDate } from "../../lib/billWatch.ts";
import { rangeBetween } from "../../lib/knownFacts.ts";
import { formatCount } from "../../lib/stats.ts";
import { dueFallback, monthText, parsePromise, type PromiseFile, type PromiseLaw } from "../../lib/promise.ts";
import { yearsText } from "../../lib/precedents.ts";
import { Precedents } from "./Precedents.tsx";

const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);
const dateText = (s: string | null) => (!s ? "date not recorded" : /^\d{4}-\d{2}-\d{2}/.test(s) ? longDate(s) : s);
export const lawAnchor = (id: string) => id.toLowerCase();

function Delivery({ l }: { l: PromiseLaw }) {
  const span = yearsText(l.years[0]!, l.years[l.years.length - 1]!);
  if (!l.delivery) return <p data-delivery="none">{dueFallback(l.years)}</p>;
  return (
    <div className="table-wrap">
      <table className="pd-table" data-delivery={l.delivery.source}>
        <caption>Statewide homes permitted: the current-law path as fixed in the forecast log, and the actual count</caption>
        <thead><tr><th scope="col">Years</th><th scope="col">Current-law path (range, middle)</th><th scope="col">Actual permits</th><th scope="col">Status</th></tr></thead>
        <tbody>
          {l.delivery.rows.map((r) => (
            <tr key={`${r.year ?? "all"}-${r.run_id}`}>
              <th scope="row">{r.year ?? `${span}, five years`}</th>
              <td>{formatCount(r.forecast_q[0])} to {formatCount(r.forecast_q[2])}, middle {formatCount(r.forecast_q[1])}</td>
              <td>{r.actual === null ? "not counted yet" : formatCount(r.actual)}</td>
              <td>{r.status === "scored" ? "Counted" : `Due ${monthText(r.due)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LawSection({ l }: { l: PromiseLaw }) {
  const span = yearsText(l.years[0]!, l.years[l.years.length - 1]!);
  const id = lawAnchor(l.id);
  return (
    <article className="panel pd-law" id={id} aria-labelledby={`${id}-h`} data-law={l.id}>
      <h2 id={`${id}-h`}>{l.state_name}: {l.law}</h2>
      <dl className="pc-facts">
        <dt>What it does</dt><dd>{l.reading}</dd>
        <dt>Where it applies</dt><dd>{l.reach}</dd>
        <dt>Passed</dt><dd>{dateText(l.enacted)}</dd>
        <dt>In force</dt><dd>{dateText(l.effective)}</dd>
        <dt>The law</dt><dd>{l.source_url ? <a href={l.source_url} rel="noopener noreferrer" target="_blank">{l.citation}</a> : l.citation}</dd>
      </dl>
      <h3>The promise</h3>
      <p data-src={`${l.part.src}#${l.part.ptr}`}>This law's own part, as Glassbox published it, in added homes permitted in {l.state_name} over {span}: {rangeBetween(formatCount(l.part.q[0]), formatCount(l.part.q[2]))}, middle {formatCount(l.part.q[1])}.</p>
      <p data-src={`${l.path.src}#${l.path.ptr}`}>The current-law path that includes it, in homes permitted statewide over the same years: between {formatCount(l.path.q[0])} and {formatCount(l.path.q[2])}, middle {formatCount(l.path.q[1])}.</p>
      <p className="text-small" data-src={`${l.ledger}`}>Fixed on {longDate(l.fixed)}, after the law passed and before any permits for {span} were counted.{l.first_fixed !== l.fixed ? ` Earlier versions, published from ${longDate(l.first_fixed)} on, stay on the forecast ledger as they were published; none is changed.` : ""} {l.not_validated}</p>
      <dl className="pc-facts text-small" data-runs>
        <dt>The state run (these figures)</dt>
        <dd data-src={l.run_src}>Run ID <a href={`${import.meta.env.BASE_URL}${l.run_src.replace(/^app\/public\//, "")}`}>{l.run_id}</a>: the run that carries each law's own part, made by <code>{l.run_command}</code>.</dd>
        <dt>The run on the forecast ledger</dt>
        <dd data-src={`${l.ledger}; ${l.ledger_run_file}`}>Run ID {l.ledger_run_id}: the state's published run file ({l.ledger_run_file}) from the same model version, recorded on the forecast ledger ({l.ledger}) on {longDate(l.fixed)}{l.ledger_command ? <>, made by <code>{l.ledger_command}</code></> : null}. Its current-law path is the same figures as above. A run's ID is made from its settings and input files, and the two runs were made with different settings, so their IDs differ.</dd>
      </dl>
      <h3>The delivery</h3>
      <p className="text-small">A law's own part cannot be seen in permit counts by itself, because the counts include every other home built. So the actual statewide permits are set beside the current-law path, which includes this law's part.</p>
      <Delivery l={l} />
      <Precedents mechanism={l.lever} noneText="No place that passed a law like this one has a scored result in Glassbox's test record, so no comparison is shown here." />
    </article>
  );
}

export function PromisePage() {
  const [f, setF] = useState<PromiseFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { reader.json("promise.json").then((x) => setF(parsePromise(x))).catch((e: unknown) => setErr(String(e))); }, []);
  if (err) return <div role="alert" className="panel panel-error"><h1>Promise and delivery</h1><p>The page's data could not be loaded, so nothing is shown.</p></div>;
  if (!f) return <p aria-live="polite">Loading promise and delivery.</p>;
  return (
    <>
      <h1>Promise and delivery</h1>
      <p>For each housing law that passed and that Glassbox carries with its own figure: the figure as it was published, and the actual permits beside it as the Census Bureau publishes them. Nothing on this page is rescored or changed after it was published.</p>
      <p className="text-small">The four Pennsylvania bills Glassbox analyzed did not become law (each died at the end of the 2025 to 2026 session; analyzed as a proposal), so none has a page here. A law gets a page here once it is read into its state's law ledger and the model carries it in the current-law path.</p>
      <nav aria-label="Laws on this page">
        <ul>{f.laws.map((l) => <li key={l.id}><a href={`#${lawAnchor(l.id)}`}>{l.state_name}: {l.law}</a></li>)}</ul>
      </nav>
      {f.laws.map((l) => <LawSection key={l.id} l={l} />)}
    </>
  );
}
