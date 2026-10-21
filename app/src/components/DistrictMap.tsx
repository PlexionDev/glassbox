/**
 * District map: polygons shaded by a chosen measure. MapLibre GL, no basemap
 * and no tile service; district polygons only. A table below carries the same
 * numbers for keyboard and screen-reader use.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as MlMap, GeoJSONSource, MapMouseEvent } from "maplibre-gl";
import type { Bundle, Chamber } from "../../lib/contract.ts";
import { DISTRICT_CAVEAT, showDistrictCaveat, MAP_MEASURES, chambersPresent, detailFor, districtIds, districtName, longRangeFor, measureValue, statFor, type MapMeasure } from "../../lib/select.ts";
import { formatCount } from "../../lib/stats.ts";
import { mapColors } from "../theme/map-colors.ts";
import { MarketContext, MarketContextError, hasMarketContext, usePulse } from "./MarketContext.tsx";
import { Tabs } from "./Tabs.tsx";
import { DistrictDetailLines, RangeText } from "./DistrictFigure.tsx";

function boundsOf(g: Bundle["geometry"]): [[number, number], [number, number]] {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === "number") {
      const [x, y] = c as number[];
      x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!);
    } else if (Array.isArray(c)) c.forEach(walk);
  };
  g?.features.forEach((f) => walk(f.geometry.coordinates));
  return Number.isFinite(x0) ? [[x0, y0], [x1, y1]] : [[-180, -85], [180, 85]];
}


export function DistrictMap({ bundle }: { bundle: Bundle }) {
  const chambers = chambersPresent(bundle);
  const scenarios = bundle.manifest.scenarios;
  const [chamber, setChamber] = useState<Chamber>(chambers[0] ?? "house");
  const [scenario, setScenario] = useState(scenarios[0]?.id ?? "");
  const [measure, setMeasure] = useState<MapMeasure>("p50");
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState("estimate");
  const pulse = usePulse();
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const [ready, setReady] = useState(false);

  // D-205, D-241: a district the bill does not reach adds 0 homes in every draw; it is hatched as "not reached" and labelled 0 homes.
  const notReached = useMemo(() => new Set(districtIds(bundle, chamber).filter((id) => detailFor(bundle, chamber, id, scenario)?.reached === false)), [bundle, chamber, scenario]);
  const values = useMemo(() => {
    const v: Record<string, number> = {};
    for (const id of districtIds(bundle, chamber)) if (!notReached.has(id)) v[id] = measureValue(statFor(bundle, chamber, id, scenario), measure);
    return v;
  }, [bundle, chamber, scenario, measure, notReached]);
  const [lo, hi] = useMemo(() => {
    const a = Object.values(values);
    return a.length ? [Math.min(...a), Math.max(...a)] as const : [0, 0] as const;
  }, [values]);

  const geo = useMemo(() => {
    if (!bundle.geometry) return null;
    return {
      type: "FeatureCollection" as const,
      features: bundle.geometry.features
        .filter((f) => f.properties.chamber === chamber)
        .map((f) => {
          const v = values[f.properties.district];
          const nr = notReached.has(f.properties.district) ? 1 : 0;
          return { ...f, properties: { ...f.properties, nr, t: v === undefined || hi === lo ? 0 : (v - lo) / (hi - lo) } };
        }),
    };
  }, [bundle, chamber, values, lo, hi, notReached]);

  // Create the map once.
  useEffect(() => {
    if (!el.current || !bundle.geometry) return;
    let dead = false;
    void import("maplibre-gl").then((maplibregl) => {
      maplibregl.setWorkerUrl(`${import.meta.env.BASE_URL}vendor/maplibre-gl-worker.mjs`);
      if (dead || !el.current) return;
      const colors = mapColors();
      const ramp = colors.ramp;
      const m = new maplibregl.Map({
        container: el.current,
        style: {
          version: 8,
          sources: { d: { type: "geojson", data: { type: "FeatureCollection", features: [] } } },
          layers: [
            { id: "bg", type: "background", paint: { "background-color": colors.background } },
            {
              id: "fill", type: "fill", source: "d",
              paint: { "fill-color": ["case", ["==", ["get", "nr"], 1], colors.background,
                ["interpolate", ["linear"], ["get", "t"], 0, ramp[0]!, 0.25, ramp[1]!, 0.5, ramp[2]!, 0.75, ramp[3]!, 1, ramp[4]!]], "fill-opacity": 1 },
            },
            { id: "not-reached", type: "fill", source: "d", filter: ["==", ["get", "nr"], 1], paint: { "fill-pattern": "hatch" } },
            { id: "line", type: "line", source: "d", paint: { "line-color": colors.line, "line-width": 1 } },
          ],
        },
        bounds: boundsOf(bundle.geometry),
        fitBoundsOptions: { padding: 20 },
        attributionControl: false,
      });
      // Fit again once loaded: the container can still be settling its size when the map is created.
      // Neutral diagonal hatch for districts the bill does not reach (drawn from the map line colour token).
      const hatch = document.createElement("canvas"); hatch.width = hatch.height = 8;
      const hc = hatch.getContext("2d");
      if (hc) { hc.strokeStyle = colors.line; hc.lineWidth = 1; hc.beginPath(); hc.moveTo(0, 8); hc.lineTo(8, 0); hc.stroke(); }
      const addHatch = () => { if (hc && !m.hasImage("hatch")) m.addImage("hatch", hc.getImageData(0, 0, 8, 8)); };
      m.on("styleimagemissing", (e: { id: string }) => { if (e.id === "hatch") addHatch(); });
      m.on("load", addHatch);
      m.on("load", () => { m.resize(); m.fitBounds(boundsOf(bundle.geometry), { padding: 20, animate: false }); setReady(true); });
      m.on("click", "fill", (e: MapMouseEvent & { features?: { properties?: Record<string, unknown> }[] }) => {
        const d = e.features?.[0]?.properties?.district;
        if (typeof d === "string") setSelected(d);
      });
      m.on("mouseenter", "fill", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "fill", () => (m.getCanvas().style.cursor = ""));
      map.current = m;
    });
    return () => {
      dead = true;
      map.current?.remove();
      map.current = null;
      setReady(false);
    };
  }, [bundle.geometry]);

  useEffect(() => {
    if (ready && geo) (map.current?.getSource("d") as GeoJSONSource | undefined)?.setData(geo as never);
  }, [ready, geo]);

  useEffect(() => setSelected(null), [chamber]);
  useEffect(() => setTab("estimate"), [selected]);

  const sc = scenarios.find((s) => s.id === scenario);
  const unit = sc?.unit ?? "homes";
  const measureLabel = MAP_MEASURES.find((m) => m.id === measure)?.label ?? "";
  const detail = selected ? scenarios.map((s) => ({ s, st: statFor(bundle, chamber, selected, s.id) })) : null;
  // Long-range context (E-094): shown only where the pre-registered rule fires for this district.
  const lr = selected ? longRangeFor(bundle, chamber, selected) : null;
  const reformNotes = lr?.notes_with_reform ? Object.keys(lr.notes_with_reform) : [];

  return (
    <>
      <div className="controls">
        <fieldset>
          <legend>Chamber</legend>
          {chambers.map((c) => (
            <label key={c}><input type="radio" name="mchamber" checked={chamber === c} onChange={() => setChamber(c)} /> {c === "house" ? "House" : "Senate"}</label>
          ))}
        </fieldset>
        <label>Bill{" "}
          <select value={scenario} onChange={(e) => setScenario(e.target.value)}>
            {scenarios.map((s) => <option key={s.id} value={s.id}>{s.bill}{s.stand_in ? ` (${s.stand_in})` : ""}</option>)}
          </select>
        </label>
        <label>Shade by{" "}
          <select value={measure} onChange={(e) => setMeasure(e.target.value as MapMeasure)}>
            {MAP_MEASURES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </select>
        </label>
      </div>

      <div className="map-grid">
        {bundle.geometry ? (
          <div>
            <div ref={el} className="map-canvas" role="img" aria-label={`Map of ${chamber} districts shaded by ${measureLabel} for ${sc?.bill ?? ""}${notReached.size ? `; ${notReached.size} districts the bill does not reach are hatched` : ""}. A table with the same numbers follows.`} />
            <div className="map-legend" aria-hidden="true">
              <span>{formatCount(lo)}</span>
              <span className="map-ramp" />
              <span>{formatCount(hi)}</span>
              <span className="text-small"> {unit}, {measureLabel.toLowerCase()}</span>
              {notReached.size > 0 && <><span className="map-not-reached" /><span className="text-small">0 homes (not reached by the bill)</span></>}
            </div>
            {showDistrictCaveat(bundle.manifest) && <p className="text-small"><strong>{DISTRICT_CAVEAT}</strong>: each county's homes are shared out to its districts by population, with no allowance for where in the county they are built.</p>}
          </div>
        ) : (
          <p className="notice">District shapes are not in this bundle (they come from the districts build, <code>make districts</code>, which has not run here), so the map is not drawn. The table below holds every district; select one to see its range and long-range note.</p>
        )}
        <aside className="panel">
          {detail && selected ? (() => {
            const estimate = (
            <div aria-live="polite">
              {detail.map(({ s, st }) => (
                <div key={s.id}>
                  {(() => {
                    const dt = detailFor(bundle, chamber, selected, s.id);
                    const head = <><strong>{s.bill}</strong>{s.stand_in && <> <span className="badge badge-stand-in">{s.stand_in}</span></>}</>;
                    if (dt && !dt.reached) return <p>{head}: 0 homes (not reached by the bill).</p>;
                    return (
                      <>
                        <p>{head}: likely to be permitted over five years, 80% range {dt ? <RangeText s={st} path={`${dt.source}/homes_added_five_year`} run={s.run_id} /> : <>{formatCount(st.p10)} to {formatCount(st.p90)} (median {formatCount(st.p50)})</>} added {s.unit}, relative to current law.{s.run_id && <span className="text-small"> Run {s.run_id}: {s.command}</span>}</p>
                        {dt && <DistrictDetailLines d={dt} runId={s.run_id} caveat={showDistrictCaveat(bundle.manifest)} />}
                      </>
                    );
                  })()}
                </div>
              ))}
              {lr?.note && (
                <div className="long-range" role="note" aria-label="Long-range context">
                  <p><strong>Short-term shortage, possible long-term surplus</strong></p>
                  <p className="text-small">{lr.note}</p>
                </div>
              )}
              {!lr?.note && reformNotes.length > 0 && (
                <div className="long-range" role="note" aria-label="Long-range context">
                  <p className="text-small"><strong>Long-range context, outside the 5-year horizon:</strong> under {reformNotes.join(", ")} (generic reform benchmarks, not the bills above), this district shows a short-term shortage and a likely surplus of homes added over household growth in the 2030s. Ranges are wide; today's backlog is not counted.</p>
                </div>
              )}
              {bundle.manifest.fixture && <p className="text-small">Fixture numbers, not model output.</p>}
            </div>
            );
            const fips = bundle.manifest.state_fips;
            // Market context (D-193): the district's state readings plus its metro where one maps cleanly; no tab for a
            // state without readings (masked states, D-157) or for a fixture bundle.
            return (
              <>
                <h2>{districtName(bundle, chamber, selected)}</h2>
                {pulse.doc && !bundle.manifest.fixture && hasMarketContext(pulse.doc, fips)
                  ? <Tabs label="District views" active={tab} onChange={setTab} tabs={[
                      { id: "estimate", label: "Estimate", content: estimate },
                      { id: "market", label: "Market context", content: <MarketContext doc={pulse.doc} stateFips={fips} chamber={chamber} district={selected} /> },
                    ]} />
                  : <>{estimate}{!bundle.manifest.fixture && <MarketContextError error={pulse.error} />}</>}
              </>
            );
          })() : (
            <p aria-live="polite">Select a district on the map or in the table to see its range for each bill.</p>
          )}
        </aside>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <caption>{chamber === "house" ? "House" : "Senate"} districts, {sc?.bill}: {measureLabel.toLowerCase()}</caption>
          <thead><tr><th scope="col">District</th><th scope="col">Value ({unit})</th></tr></thead>
          <tbody>
            {districtIds(bundle, chamber).map((id) => (
              <tr key={id} aria-selected={selected === id}>
                <th scope="row"><button type="button" className="link-button" onClick={() => setSelected(id)}>{districtName(bundle, chamber, id)}</button></th>
                <td className="num">{notReached.has(id) ? "0 homes (not reached)" : formatCount(values[id] ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bundle.manifest.fixture && <p className="text-note">Shapes are invented rectangles in a fixture bundle. Real boundaries (Census state legislative districts, public domain) come from the districts build.</p>}
      {sc?.stand_in && <p className="text-note">{sc.bill}: {sc.stand_in}.</p>}
      {bundle.manifest.note && <p className="text-note">{bundle.manifest.note}</p>}
    </>
  );
}
