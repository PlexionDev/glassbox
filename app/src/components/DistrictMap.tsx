/**
 * District map: polygons shaded by a chosen measure. MapLibre GL, no basemap
 * and no tile service; district polygons only. A table below carries the same
 * numbers for keyboard and screen-reader use.
 */
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as MlMap, GeoJSONSource, MapMouseEvent } from "maplibre-gl";
import type { Bundle, Chamber } from "../../lib/contract.ts";
import { MAP_MEASURES, chambersPresent, districtIds, districtName, longRangeFor, measureValue, statFor, type MapMeasure } from "../../lib/select.ts";
import { formatCount } from "../../lib/stats.ts";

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

const RAMP = ["#f1eef6", "#bdc9e1", "#74a9cf", "#2b8cbe", "#045a8d"];

export function DistrictMap({ bundle }: { bundle: Bundle }) {
  const chambers = chambersPresent(bundle);
  const scenarios = bundle.manifest.scenarios;
  const [chamber, setChamber] = useState<Chamber>(chambers[0] ?? "house");
  const [scenario, setScenario] = useState(scenarios[0]?.id ?? "");
  const [measure, setMeasure] = useState<MapMeasure>("p50");
  const [selected, setSelected] = useState<string | null>(null);
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const [ready, setReady] = useState(false);

  const values = useMemo(() => {
    const v: Record<string, number> = {};
    for (const id of districtIds(bundle, chamber)) v[id] = measureValue(statFor(bundle, chamber, id, scenario), measure);
    return v;
  }, [bundle, chamber, scenario, measure]);
  const [lo, hi] = useMemo(() => {
    const a = Object.values(values);
    return [Math.min(...a), Math.max(...a)] as const;
  }, [values]);

  const geo = useMemo(() => {
    if (!bundle.geometry) return null;
    return {
      type: "FeatureCollection" as const,
      features: bundle.geometry.features
        .filter((f) => f.properties.chamber === chamber)
        .map((f) => {
          const v = values[f.properties.district];
          return { ...f, properties: { ...f.properties, t: v === undefined || hi === lo ? 0 : (v - lo) / (hi - lo) } };
        }),
    };
  }, [bundle, chamber, values, lo, hi]);

  // Create the map once.
  useEffect(() => {
    if (!el.current || !bundle.geometry) return;
    let dead = false;
    void import("maplibre-gl").then((maplibregl) => {
      maplibregl.setWorkerUrl(`${import.meta.env.BASE_URL}vendor/maplibre-gl-worker.mjs`);
      if (dead || !el.current) return;
      const m = new maplibregl.Map({
        container: el.current,
        style: {
          version: 8,
          sources: { d: { type: "geojson", data: { type: "FeatureCollection", features: [] } } },
          layers: [
            { id: "bg", type: "background", paint: { "background-color": "#ffffff" } },
            {
              id: "fill", type: "fill", source: "d",
              paint: { "fill-color": ["interpolate", ["linear"], ["get", "t"], 0, RAMP[0]!, 0.25, RAMP[1]!, 0.5, RAMP[2]!, 0.75, RAMP[3]!, 1, RAMP[4]!], "fill-opacity": 1 },
            },
            { id: "line", type: "line", source: "d", paint: { "line-color": "#333", "line-width": 1 } },
          ],
        },
        bounds: boundsOf(bundle.geometry),
        fitBoundsOptions: { padding: 20 },
        attributionControl: false,
      });
      m.on("load", () => setReady(true));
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

  const sc = scenarios.find((s) => s.id === scenario);
  const unit = sc?.unit ?? "homes";
  const measureLabel = MAP_MEASURES.find((m) => m.id === measure)?.label ?? "";
  const detail = selected ? scenarios.map((s) => ({ s, st: statFor(bundle, chamber, selected, s.id) })) : null;
  // Long-range context (E-094): shown only where the pre-registered rule fires for this district.
  const lr = selected ? longRangeFor(bundle, chamber, selected) : null;
  const reformNotes = lr?.notes_with_reform ? Object.keys(lr.notes_with_reform) : [];

  if (!bundle.geometry) return <p className="card">This bundle has no district shapes, so the map is unavailable. The chamber view still works.</p>;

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
            {scenarios.map((s) => <option key={s.id} value={s.id}>{s.bill}</option>)}
          </select>
        </label>
        <label>Shade by{" "}
          <select value={measure} onChange={(e) => setMeasure(e.target.value as MapMeasure)}>
            {MAP_MEASURES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </select>
        </label>
      </div>

      <div className="mapgrid">
        <div>
          <div ref={el} className="map" role="img" aria-label={`Map of ${chamber} districts shaded by ${measureLabel} for ${sc?.bill ?? ""}. A table with the same numbers follows.`} />
          <div className="legend" aria-hidden="true">
            <span>{formatCount(lo)}</span>
            <span className="ramp" style={{ background: `linear-gradient(to right, ${RAMP.join(",")})` }} />
            <span>{formatCount(hi)}</span>
            <span className="small"> {unit}, {measureLabel.toLowerCase()}</span>
          </div>
        </div>
        <aside className="card" aria-live="polite">
          {detail && selected ? (
            <>
              <h2>{districtName(bundle, chamber, selected)}</h2>
              {detail.map(({ s, st }) => (
                <p key={s.id}><strong>{s.bill}</strong>: median {formatCount(st.p50)}, 80% range {formatCount(st.p10)} to {formatCount(st.p90)} {s.unit}, relative to current law.</p>
              ))}
              {lr?.note && (
                <div className="longrange" role="note" aria-label="Long-range context">
                  <p><strong>Short-term shortage, possible long-term surplus</strong></p>
                  <p className="small">{lr.note}</p>
                </div>
              )}
              {!lr?.note && reformNotes.length > 0 && (
                <div className="longrange" role="note" aria-label="Long-range context">
                  <p className="small"><strong>Long-range context, outside the 5-year horizon:</strong> under {reformNotes.join(", ")} (generic reform benchmarks, not the bills above), this district shows a short-term shortage and a likely surplus of homes added over household growth in the 2030s. Ranges are wide; today's backlog is not counted.</p>
                </div>
              )}
              {bundle.manifest.fixture && <p className="small">Fixture numbers, not model output.</p>}
            </>
          ) : (
            <p>Select a district on the map or in the table to see its range for each bill.</p>
          )}
        </aside>
      </div>

      <div className="tablewrap">
        <table>
          <caption>{chamber === "house" ? "House" : "Senate"} districts, {sc?.bill}: {measureLabel.toLowerCase()}</caption>
          <thead><tr><th scope="col">District</th><th scope="col">Value ({unit})</th></tr></thead>
          <tbody>
            {districtIds(bundle, chamber).map((id) => (
              <tr key={id} aria-selected={selected === id}>
                <th scope="row"><button type="button" className="link" onClick={() => setSelected(id)}>{districtName(bundle, chamber, id)}</button></th>
                <td className="num">{formatCount(values[id] ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bundle.manifest.fixture && <p className="note">Shapes are invented rectangles in a fixture bundle. Real boundaries (Census state legislative districts, public domain) arrive with the districts branch.</p>}
      {bundle.manifest.note && <p className="note">{bundle.manifest.note}</p>}
    </>
  );
}
