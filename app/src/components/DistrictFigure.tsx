/**
 * D-205: one district's figures for one bill, each number anchored to the run file (data-path is the JSON Pointer of
 * the value in the run named by data-run, as R14 anchors brief numbers), with the detached ADUs where the bundle has
 * them. A district the bill does not reach shows 0 homes (not reached; D-241). Measures the bundle marks not assessed
 * (D-246: the shortage balance) are named with the reason, never shown as a figure.
 */
import { useMemo } from "react";
import { RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { districtLabel, mechanismsOf, type Mechanisms } from "./labelText.ts";
import { useAnswers, useStateIndex } from "./useAnswers.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import { DISTRICT_CAVEAT } from "../../lib/select.ts";
import type { DistrictDetail, Summary } from "../../lib/contract.ts";
import { formatCount } from "../../lib/stats.ts";
import { plainCodes } from "../../lib/plain.ts";

export { districtMechanism } from "./labelText.ts";

/** The reform of each district scenario, read from the state's answers.json (named as in the district manifest), so
 *  any bill gets its reform's label; empty while it loads or for a fixture. */
export function useScenarioMechanisms(stateName: string | null): Mechanisms {
  const { index } = useStateIndex();
  const folder = (stateName && index?.states.find((s) => s.name === stateName)?.folder) || null;
  const { answers } = useAnswers(folder);
  return useMemo(() => mechanismsOf(answers?.choices ?? []), [answers]);
}

/** District bundles use choice IDs: the label is the reform's, with the locked ADU figures, as on the card. */
export function DistrictLabel({ id, mechanisms }: { id: string; mechanisms: Mechanisms }) {
  const adu = useLockedAdu();
  const label = districtLabel(id, mechanisms, adu);
  return label && <p className={`text-small result-label result-label-${label.kind}`} data-result-label={label.kind} data-mechanism={label.mechanism}>{label.text}</p>;
}

function Num({ v, path, run }: { v: number; path?: string; run?: string }) {
  return <span className="num" data-path={path} data-run={run}>{formatCount(v)}</span>;
}

export function RangeText({ s, path, run }: { s: Summary; path?: string; run?: string }) {
  return <>between <Num v={s.p10} path={path && `${path}/p10`} run={run} /> and <Num v={s.p90} path={path && `${path}/p90`} run={run} /> {RANGE_CHANCE} (median <strong><Num v={s.p50} path={path && `${path}/p50`} run={run} /></strong>)</>;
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
