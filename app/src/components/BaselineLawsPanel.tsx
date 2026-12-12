/**
 * "What's already in the baseline" (D-439): the current-law path split into its trend part and each state law's part,
 * every law in the state's ledger with where it sits and why, the rule that decides it, the plain statement that the
 * law parts are not checked against outcomes, and the five benchmarks marked "Already state law: <citation>" where
 * they are. Reads app/public/bundles/<abbr>/baseline_laws.json (app/scripts/build-baseline-laws.ts); renders nothing
 * until that bundle exists. Mounted on the state page and in the workspace; the hero lane may mount it as well:
 * <BaselineLawsPanel abbr="PA" />.
 */
import { stateSumNote } from "../../lib/plain.ts";
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { formatCount } from "../../lib/stats.ts";
import { parseBaselineLaws, type BaselineLawsFile, type LawCite } from "../../lib/baselineLaws.ts";

const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);
const BENCHMARK_LABEL: Record<string, string> = { adu: "ADU benchmark", missing_middle: "Missing-middle benchmark", tod: "Transit-oriented benchmark", parking: "Parking benchmark", fees: "Fee benchmark" };

function Range({ c }: { c: LawCite | null }) {
  if (!c) return <span className="na">no figure</span>;
  return <span data-src={`${c.run} ${c.ptr}`}>{formatCount(c.q[1])} <span className="step-note">({formatCount(c.q[0])} to {formatCount(c.q[2])})</span></span>;
}

export function BaselineLawsPanel({ abbr }: { abbr: string }) {
  const [b, setB] = useState<BaselineLawsFile | null>(null);
  useEffect(() => {
    let live = true;
    setB(null);
    reader.json(`${abbr.toLowerCase()}/baseline_laws.json`).then((x) => live && setB(parseBaselineLaws(x))).catch(() => live && setB(null));
    return () => { live = false; };
  }, [abbr]);
  if (!b) return null;
  return (
    <section className="baseline-laws" aria-labelledby={`bl-${abbr}`}>
      <h3 id={`bl-${abbr}`}>State laws already in the baseline</h3>
      <p className="step-note">{b.rule}</p>
      <p className="step-note" data-state-sum="1">{stateSumNote(abbr.toUpperCase())}</p>
      <p className="step-note"><strong>{b.not_validated}</strong></p>
      <div className="table-wrap"><table className="data-table">
        <caption>Current-law path over five years, by part (median, range)</caption>
        <tbody>
          <tr><th scope="row">{b.trend.label}</th><td className="num"><Range c={b.trend.five_year} /></td></tr>
          {b.laws.filter((l) => l.part).map((l) => <tr key={l.id}><th scope="row">{l.law} <span className="step-note">({l.citation})</span></th><td className="num"><Range c={l.part} /></td></tr>)}
          <tr><th scope="row">{b.path.label}</th><td className="num"><Range c={b.path.five_year} /></td></tr>
        </tbody>
      </table></div>
      <p className="step-note">Each part has its own range, so the parts' medians need not add to the path's median; the path is summed draw by draw.</p>
      <div className="table-wrap"><table className="data-table">
        <caption>Every law in the state's ledger</caption>
        <thead><tr><th scope="col">Law</th><th scope="col">In force</th><th scope="col">Reach</th><th scope="col">Where it sits</th></tr></thead>
        <tbody>{b.laws.map((l) => <tr key={l.id}>
          <td>{l.law} <span className="step-note">({l.citation}{l.source_url ? <>; <a href={l.source_url}>official text</a></> : null})</span><div className="step-note">{l.reading}</div></td>
          <td>{l.effective}</td>
          <td>{l.reach}{l.mandate === "opt-in" ? " (towns choose)" : ""}</td>
          <td>{l.placement}{l.reason ? <div className="step-note">{l.reason}</div> : null}</td>
        </tr>)}</tbody>
      </table></div>
      {b.already_state_law.length > 0 && <ul className="step-note">{b.already_state_law.map((a) => <li key={a.id}>{b.laws.find((l) => l.id === a.id)?.law ?? a.id}: {a.label} (in force {a.effective}). It is in the current-law path, so it is not offered as a reform.</li>)}</ul>}
      <div className="table-wrap"><table className="data-table">
        <caption>The five benchmarks against state law</caption>
        <tbody>{Object.entries(b.benchmarks).map(([k, r]) => <tr key={k}><th scope="row">{BENCHMARK_LABEL[k] ?? k}</th>
          <td>{r.label}{r.differs.length ? <div className="step-note">Differs: {r.differs.join("; ")}</div> : null}{r.note ? <div className="step-note">{r.note}</div> : null}</td></tr>)}</tbody>
      </table></div>
    </section>
  );
}
