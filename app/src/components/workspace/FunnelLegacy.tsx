/**
 * The legacy funnel card, shown only while the freeze-5 funnel bundles (bundles/pa/funnel_geo and pencils) are absent
 * from the build (Funnel.tsx decides; D-392). Read-only, two columns side by side:
 *   - official: the published runs' figures (eligible single-family lots and the five-year added homes); these stay the
 *     official figures;
 *   - next version: the Part A eligible-lot stack L0 to L8 (D-319), labelled "next version, not validated (E-185
 *     deferred: no independent reviewer; cannot pass by construction)" (D-334): each stage's count (P10, P50, P90), the step that leads to it with its removed and stand-alone
 *     counts ("not available" where the step has no data, never 0), label, source and status; then the judgment values
 *     with their registered sensitivity results, read-only (adjustable settings come in Phase H).
 * Every number is read from app/public/bundles/pa/next_funnel.json or workspace.json (lib/funnel.ts, lib/workspace.ts).
 * Bar widths are geometry only; their look is in theme/workspace.css.
 */
import { formatCount } from "../../../lib/stats.ts";
import { funnelFor, judgmentFor, judgmentScope, stages, type NextFunnelFile, type Trio } from "../../../lib/funnel.ts";
import { citeSource, triple, type Cite, type Geo, type PolicyId, type WorkspaceFile } from "../../../lib/workspace.ts";
import { plainCodes } from "../../../lib/plain.ts";
import { PanelSources } from "./Sources.tsx";

/** Sets a bar's width as a share of the first stage (geometry only). */
const barWidth = (share: number) => (node: HTMLSpanElement | null) => { if (node) node.style.width = `${Math.max(0, Math.min(1, share)) * 100}%`; };

const trio = (t: Trio | null | undefined) => t ? <><strong>{formatCount(t.p50)}</strong> <span className="ws-range">({formatCount(t.p10)} to {formatCount(t.p90)})</span></> : <span className="ws-na">not available</span>;
const STATUS_CLASS: Record<string, string> = { available: "ws-st-ok", partial: "ws-st-part", "not available": "ws-st-na" };

export function FunnelLegacy({ f, w, geo, policy, policyLabel, eligibleLots, eligibleState, addedFive, areaName }: {
  f: NextFunnelFile; w: WorkspaceFile; geo: Geo; policy: PolicyId; policyLabel: string | null; areaName: string;
  /** County: the published run's eligible lots (cite); state: the published answer's own line (label and value as stored). */
  eligibleLots: Cite | null; eligibleState: { label: string; value: string; source: string } | null; addedFive: Cite | null;
}) {
  const pick = funnelFor(f, geo, policy);
  const added = triple(addedFive);
  const elig = triple(eligibleLots);
  const st = pick.ok ? stages(pick.block) : [];
  const scope = judgmentScope(f, geo);
  const top = st[0]?.count?.p50 ?? null;
  return (
    <div className="ws-funnel-cols">
      <section className="ws-funnel-col ws-funnel-official" aria-labelledby="ws-fo-title">
        <h3 id="ws-fo-title" className="ws-h3">Official figures</h3>
        <p className="ws-badge ws-badge-official">Published runs. These stay the official figures.</p>
        <dl className="ws-dl ws-dl-tight">
          <dt>Eligible single-family lots</dt>
          <dd>{geo.kind === "county"
            ? elig ? <span title={citeSource(w, eligibleLots)}><strong>{formatCount(elig[1])}</strong> <span className="ws-range">({formatCount(elig[0])} to {formatCount(elig[2])})</span></span> : <span className="ws-na">not available</span>
            : geo.kind === "state" && eligibleState ? <span title={eligibleState.source}>{eligibleState.value} <small className="ws-range">({eligibleState.label.replace(/^Eligible single-family lots\s*/, "").replace(/^\(|\)$/g, "")})</small></span>
            : <span className="ws-na">{geo.kind === "state" ? "choose a bill" : "not available for districts"}</span>}</dd>
          <dt>Likely built, five years{policyLabel ? `, ${policyLabel}` : ""}</dt>
          <dd>{!policyLabel ? <span className="ws-na">choose a bill</span> : added ? <span title={citeSource(w, addedFive)}><strong>{formatCount(added[1])}</strong> <span className="ws-range">({formatCount(added[0])} to {formatCount(added[2])})</span></span> : <span className="ws-na">not available</span>}</dd>
        </dl>
        <p className="ws-note">The published model goes from eligible lots to likely built in one run; it reports no separate stages between them.</p>
      </section>

      <section className="ws-funnel-col ws-funnel-next" aria-labelledby="ws-fn-title">
        <h3 id="ws-fn-title" className="ws-h3">Eligible-lot study, step by step</h3>
        <p className="ws-badge ws-badge-next">{plainCodes(f.label).replace(/^./, (c) => c.toUpperCase())}</p>
        {!pick.ok ? <p className="ws-note">{pick.reason}</p> : <>
          <p className="ws-sub">{areaName}, {pick.bill}. Lots left after each step, median and 80% range over {formatCount(f.draws)} simulated draws.</p>
          <ol className="ws-stages">
            {st.map((s) => (
              <li key={s.level} className={`ws-stage ${STATUS_CLASS[s.step?.status ?? "available"] ?? ""}`}>
                <div className="ws-stage-head">
                  <span className="ws-stage-id" title={s.level}>Step {s.index}</span>
                  <span className="ws-stage-name">{s.index === 0 ? "starting lots" : s.step?.name ?? "not available"}</span>
                  <span className="ws-stage-count">{trio(s.count)}</span>
                </div>
                <span className="ws-stage-track" aria-hidden="true"><span className="ws-stage-bar" ref={barWidth(top && s.count ? s.count.p50 / top : 0)} /></span>
                {s.step && <details className="ws-stage-more">
                  <summary>
                    Removed by this step: {s.step.removed ? trio(s.step.removed) : <span className="ws-na">not available</span>}
                    {" · "}Stand-alone: {s.step.standalone ? trio(s.step.standalone) : <span className="ws-na">not available</span>}
                    {s.step.counted !== undefined && <>{" · "}Counted and kept (not removed): {trio(s.step.counted)}</>}
                  </summary>
                  <dl className="ws-dl ws-dl-tight">
                    <dt>Status</dt><dd>{s.step.status}</dd>
                    <dt>Label</dt><dd>{s.step.label}</dd>
                    <dt>Source</dt><dd>{s.step.source}</dd>
                    {s.step.note && <><dt>Note</dt><dd>{s.step.note}</dd></>}
                    {s.step.passed_through && <><dt>Passed through</dt><dd>{s.step.passed_through}</dd></>}
                    {s.step.counted !== undefined && <><dt>Counted and kept</dt><dd>{trio(s.step.counted)}</dd></>}
                    {s.step.standalone_counted !== undefined && <><dt>Counted, stand-alone</dt><dd>{trio(s.step.standalone_counted)}</dd></>}
                    {s.step.wording && <><dt>Bill check</dt><dd>{s.step.wording}</dd></>}
                  </dl>
                </details>}
              </li>
            ))}
          </ol>
          <p className="ws-note">Stand-alone: the lots the step would remove on its own, from the starting lots.</p>
          <p className="ws-note">{plainCodes(f.status)}.</p>
          <details className="ws-table ws-judgment">
            <summary>Judgment values ({f.judgment.length}), read-only{scope.statewide ? `: ${scope.heading}` : ""}</summary>
            <p className="ws-note">Each value's registered low, central and high setting and the median of lots left after the last step it gives for {pick.bill}{scope.statewide ? " in Pennsylvania as a whole" : ""}. Adjustable settings come in Phase H.</p>
            {scope.note && <p className="ws-caveat">{scope.note}</p>}
            <table>
              <caption>Judgment values in the eligible-lot stack and their sensitivity results{scope.statewide ? `, ${scope.heading}` : ""}</caption>
              <thead><tr><th scope="col">Value</th><th scope="col">Step</th><th scope="col">Low, central, high</th><th scope="col">{scope.column}</th></tr></thead>
              <tbody>
                {f.judgment.map((j) => {
                  const r = judgmentFor(j, policy);
                  return <tr key={j.key}><th scope="row" className="mono">{j.key}</th><td>{j.step}</td><td>{[j.low, j.central, j.high].map((v) => typeof v === "number" ? String(v) : v).join("; ")}</td>
                    <td>{"none" in r ? r.none : [r.low, r.central, r.high].map((v) => v === null ? "not available" : formatCount(v)).join(", ")}</td></tr>;
                })}
              </tbody>
            </table>
          </details>
          <PanelSources panel="funnel-stack" lines={[`Source: ${f.source.path} (${f.decision}), SHA-256 ${f.source.sha256}`, `Steps L0 to L8; counting rule: ${f.counting_rule}`, `Status: ${f.status}`]} codes={["E-185", "D-319", "D-334"]} />
        </>}
      </section>
    </div>
  );
}
