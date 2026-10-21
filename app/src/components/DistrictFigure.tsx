/**
 * D-205: one district's figures for one bill, each number anchored to the run file (data-path is the JSON Pointer of
 * the value in the run named by data-run, as R14 anchors brief numbers), with the detached ADUs and the shortage
 * balance without and with the bill where the bundle has them. A district the bill does not reach shows 0 homes (not reached; D-241).
 */
import { DISTRICT_CAVEAT } from "../../lib/select.ts";
import type { DistrictDetail, Summary } from "../../lib/contract.ts";
import { formatCount } from "../../lib/stats.ts";

function Num({ v, path, run }: { v: number; path?: string; run?: string }) {
  return <span className="num" data-path={path} data-run={run}>{formatCount(v)}</span>;
}

export function RangeText({ s, path, run }: { s: Summary; path?: string; run?: string }) {
  return <><Num v={s.p10} path={path && `${path}/p10`} run={run} /> to <Num v={s.p90} path={path && `${path}/p90`} run={run} /> (median <Num v={s.p50} path={path && `${path}/p50`} run={run} />)</>;
}

/** The pointer of the district row (detail.source ends in /homes_added_five_year/<scenario>). */
const rowOf = (source: string) => source.replace(/\/homes_added_five_year\/[^/]+$/, "");

export function DistrictDetailLines({ d, runId, caveat = true }: { d: DistrictDetail; runId?: string; caveat?: boolean }) {
  const row = rowOf(d.source);
  const esc = d.source.split("/").pop()!; // the scenario key, already escaped in the pointer
  return (
    <>
      {d.detached !== undefined && (d.detached
        ? <p className="text-small">Detached ADUs alone: <RangeText s={d.detached} path={`${row}/homes_added_five_year/adu_benchmark/homes_added_five_year`} run={runId} />.</p>
        : <p className="text-small">Detached ADUs alone: 0 homes (not reached).</p>)}
      {caveat && <p className="text-small"><strong>{DISTRICT_CAVEAT}</strong> (homes shared out within each county by population).</p>}
      {d.balance_current_law && d.balance_with && (
        <p className="text-small">Shortage balance 2027–2031 (negative = short of homes): current law <RangeText s={d.balance_current_law} path={`${row}/balance_2027_2031/current_law`} run={runId} />; with the bill <RangeText s={d.balance_with} path={`${row}/balance_2027_2031/${esc}`} run={runId} />.</p>
      )}
    </>
  );
}
