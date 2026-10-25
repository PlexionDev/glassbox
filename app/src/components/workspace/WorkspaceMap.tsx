/**
 * The workspace map (docs/GLASSBOX-DASHBOARD-SPEC.md Section 2, area 3; full map and ranked list are Phase D): Pennsylvania's
 * counties or House or Senate districts from the Census 1:500,000 cartographic files (app/public/hero/geo.json), the
 * chosen area highlighted; clicking an area scopes the workspace to it. MapLibre GL, no tile server.
 */
import { useEffect, useRef } from "react";
import type { GeoJSONSource, Map as MlMap, MapLayerMouseEvent } from "maplibre-gl";
import type { Geo, GeoKind } from "../../../lib/workspace.ts";
import { heroMapColors } from "../../theme/map-colors.ts";

type GFC = { type: "FeatureCollection"; features: { type: "Feature"; properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }[] };
export type WsGeo = { land: GFC; mask: GFC; counties: GFC; districts: { house: GFC; senate: GFC } };

const BASE = import.meta.env.BASE_URL;
const PA_BOUNDS: [[number, number], [number, number]] = [[-80.52, 39.72], [-74.69, 42.27]];

export function areasFor(geo: WsGeo, kind: GeoKind): GFC {
  if (kind === "house" || kind === "senate") return geo.districts[kind];
  return { type: "FeatureCollection", features: geo.counties.features.map((f) => ({ ...f, properties: { id: f.properties.geoid, name: f.properties.name } })) };
}

export function WorkspaceMap({ geo, sel, onPick, label }: { geo: WsGeo; sel: Geo; onPick: (g: Geo) => void; label: string }) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const ready = useRef(false);
  const kind: GeoKind = sel.kind === "state" ? "county" : sel.kind;
  const pick = useRef(onPick);
  pick.current = onPick;
  const kindRef = useRef(kind);
  kindRef.current = kind;

  useEffect(() => {
    if (!el.current) return;
    let dead = false;
    void import("maplibre-gl").then((maplibregl) => {
      maplibregl.setWorkerUrl(`${BASE}vendor/maplibre-gl-worker.mjs`);
      if (dead || !el.current) return;
      const c = heroMapColors();
      const m = new maplibregl.Map({
        container: el.current, attributionControl: false, bounds: PA_BOUNDS, fitBoundsOptions: { padding: 16 },
        dragRotate: false, pitchWithRotate: false,
        style: {
          version: 8,
          sources: { land: { type: "geojson", data: geo.land }, mask: { type: "geojson", data: geo.mask }, areas: { type: "geojson", data: areasFor(geo, kind) } },
          layers: [
            { id: "water", type: "background", paint: { "background-color": c.water } },
            { id: "land", type: "fill", source: "land", paint: { "fill-color": ["case", ["==", ["get", "abbr"], "PA"], c.landFocus, c.landDim] } },
            { id: "mask", type: "fill", source: "mask", paint: { "fill-color": c.water } },
            { id: "areas", type: "fill", source: "areas", paint: { "fill-color": c.tint, "fill-opacity": ["case", ["==", ["get", "id"], ""], 0.55, 0.0] } },
            { id: "area-lines", type: "line", source: "areas", paint: { "line-color": c.stateLine, "line-width": 0.8 } },
            { id: "sel-line", type: "line", source: "areas", filter: ["==", ["get", "id"], ""], paint: { "line-color": c.focus, "line-width": 2.4 } },
            { id: "state-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], "PA"], paint: { "line-color": c.focus, "line-width": 1.6 } },
          ],
        } as never,
      });
      m.on("load", () => { if (!dead) { map.current = m; ready.current = true; sync(); } });
      m.on("click", "areas", (e: MapLayerMouseEvent) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "string") pick.current({ kind: kindRef.current, id });
      });
      m.on("mouseenter", "areas", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "areas", () => (m.getCanvas().style.cursor = ""));
    });
    return () => { dead = true; map.current?.remove(); map.current = null; ready.current = false; };
  }, [geo]); // eslint-disable-line react-hooks/exhaustive-deps

  const sync = () => {
    const m = map.current;
    if (!m || !ready.current) return;
    (m.getSource("areas") as GeoJSONSource).setData(areasFor(geo, kindRef.current) as never);
    const id = sel.kind === "state" ? "" : sel.id ?? "";
    m.setPaintProperty("areas", "fill-opacity", ["case", ["==", ["get", "id"], id], 0.5, 0.0]);
    m.setFilter("sel-line", ["==", ["get", "id"], id]);
    // fit the chosen area (or the state) in view
    const f = id ? areasFor(geo, kindRef.current).features.find((x) => String(x.properties.id) === id) : null;
    if (f) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      const walk = (c: unknown): void => { if (Array.isArray(c) && typeof c[0] === "number") { const [a, b] = c as number[]; x0 = Math.min(x0, a!); x1 = Math.max(x1, a!); y0 = Math.min(y0, b!); y1 = Math.max(y1, b!); } else if (Array.isArray(c)) c.forEach(walk); };
      walk(f.geometry.coordinates);
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      m.fitBounds([[x0, y0], [x1, y1]], { padding: 60, maxZoom: 10, duration: reduce ? 0 : 700 });
    } else m.fitBounds(PA_BOUNDS, { padding: 16, duration: 0 });
  };
  useEffect(sync, [kind, sel.id, sel.kind]); // eslint-disable-line react-hooks/exhaustive-deps

  return <div ref={el} className="ws-map" role="img" aria-label={`Map of Pennsylvania ${kind === "county" ? "counties" : `${kind === "house" ? "House" : "Senate"} districts`}; ${label} highlighted. Choose an area on the map or in the Geography list.`} />;
}
