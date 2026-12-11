/**
 * New Hampshire's observed Pencils measure (coordinator, after D-402): where buildings with two to four homes were
 * permitted in 2021 to 2025, for the state or the House or Senate district in scope, read as stored from
 * bundles/nh/pencils (pipeline/pencils_observed.py --state 33). The other funnel stages are built for Pennsylvania; New
 * Hampshire's are awaiting a decision. Floterial House districts overlap base districts, said in one plain line.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { observedDetail, observedHeadline, type PencilsArea, type PencilsIndex } from "../../../lib/funnel.ts";
import type { Geo } from "../../../lib/workspace.ts";
import { PanelSources } from "./Sources.tsx";

const BASE = import.meta.env.BASE_URL;

export function NhPencils({ geo }: { geo: Geo }) {
  const path = geo.kind === "state" || !geo.id ? "state/33" : `${geo.kind}/${geo.id}`;
  const [d, setD] = useState<{ path: string; index: PencilsIndex; area: PencilsArea } | null | "missing">(null);
  useEffect(() => {
    let live = true;
    const r = fetchReader(`${BASE}bundles/nh/pencils`);
    Promise.all([r.json("index.json"), r.json(`${path}.json`)])
      .then(([index, area]) => { if (live) setD({ path, index: index as PencilsIndex, area: area as PencilsArea }); })
      .catch(() => { if (live) setD("missing"); });
    return () => { live = false; };
  }, [path]);
  if (d === null || (d !== "missing" && d.path !== path)) return <p className="ws-note" aria-live="polite">Loading where small buildings were permitted.</p>;
  if (d === "missing") return <p className="ws-note">Where small buildings were permitted is shown for the state and its House and Senate districts.</p>;
  const o = d.area.observed;
  const yrs = `${d.index.observed.first_year} to ${d.index.observed.last_year}`;
  const detail = observedDetail(o);
  const floterial = (d.index.observed as { floterial_note?: string }).floterial_note;
  return (
    <div className="ws-f5-card" data-nh-pencils="1">
      <h3 className="ws-h3">{d.index.observed.label}</h3>
      <p><strong>{observedHeadline(o, yrs)}</strong></p>
      {detail && <p className="ws-note">{detail}</p>}
      {o.office_note && o.office_note !== floterial && <p className="ws-note">{o.office_note}.</p>}
      {floterial && <p className="ws-note" data-floterial="1">{floterial}</p>}
      <p className="ws-note">The other stages of the funnel (homes the bill allows, homes that fit, homes likely permitted) are built for Pennsylvania.</p>
      <PanelSources panel="nh-pencils" lines={[`bundles/nh/pencils/${path}.json#/observed (${o.source})`]} />
    </div>
  );
}
