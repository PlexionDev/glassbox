/**
 * D-205: one district's figures for one bill, each number anchored to the run file (data-path is the JSON Pointer of
 * the value in the run named by data-run, as R14 anchors brief numbers), with the detached ADUs where the bundle has
 * them. A district the bill does not reach shows 0 homes (not reached; D-241). Measures the bundle marks not assessed
 * (D-246: the shortage balance) are named with the reason, never shown as a figure.
 */
import { plainText } from "../../lib/workspace.ts";
import { DISTRICT_CAVEAT } from "../../lib/select.ts";
import type { DistrictDetail, Summary } from "../../lib/contract.ts";
import { formatCount } from "../../lib/stats.ts";
import { plainCodes } from "../../lib/plain.ts";

function Num({ v, path, run }: { v: number; path?: string; run?: string }) {
  return <span className="num" data-path={path} data-run={run}>{formatCount(v)}</span>;
}

export function RangeText({ s, path, run }: { s: Summary; path?: string; run?: string }) {
  return <><Num v={s.p10} path={path && `${path}/p10`} run={run} /> to <Num v={s.p90} path={path && `${path}/p90`} run={run} /> (median <Num v={s.p50} path={path && `${path}/p50`} run={run} />)</>;
}

/** The pointer of the district row (detail.source ends in /homes_added_five_year/<scenario>). */
const rowOf = (source: string) => source.replace(/\/homes_added_five_year\/[^/]+$/, "");

/** D-246, D-271: each measure the bundle marks not assessed, by name, with its reason (no value). */
export function NotAssessedLines({ items }: { items?: { measure: string; reason: string }[] }) {
  return <>{(items ?? []).map((x) => <p key={x.measure} className="text-small">{plainCodes(x.measure)}: not assessed. {plainCodes(x.reason.replace(/^Not assessed: /, ""))}</p>)}</>;
}

export function DistrictDetailLines({ d, runId, caveat = true }: { d: DistrictDetail; runId?: string; caveat?: boolean }) {
  const row = rowOf(d.source);
  return (
    <>
      {d.detached !== undefined && (d.detached
        ? <p className="text-small">Detached ADUs alone: <RangeText s={d.detached} path={`${row}/homes_added_five_year/adu_benchmark/homes_added_five_year`} run={runId} />.</p>
        : <p className="text-small">Detached ADUs alone: 0 homes (not reached).</p>)}
      {caveat && <p className="text-small"><strong>{DISTRICT_CAVEAT}</strong> (homes shared out within each county by population).</p>}
    </>
  );
}
