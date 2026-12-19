/**
 * The workspace map (docs/GLASSBOX-DASHBOARD-SPEC.md Section 4, Phase D): the national view (the 50 states and DC),
 * Pennsylvania's counties and House and Senate districts, and New Hampshire's House and Senate districts, each area
 * shaded by its class under the selected measure (lib/scope.ts classify; the legend beside the map states the scale)
 * and the chosen area outlined; clicking an area scopes the workspace to it. Boundaries: Census cartographic files
 * 1:500,000 (app/public/hero/geo.json) and, for New Hampshire's districts, Census TIGER/Line 2026 from its district
 * bundle (public domain). MapLibre GL, no tile server. The map is a picture for pointer users; the place list and the
 * ranked list beside it carry the same choices for keyboard and screen-reader use.
 */
import { useEffect, useRef, useState } from "react";
import type { GeoJSONSource, Map as MlMap, MapLayerMouseEvent } from "maplibre-gl";
import type { GeoKind } from "../../../lib/workspace.ts";
import type { MapLevel, StateAbbr } from "../../../lib/scope.ts";
import { choroColors, heroMapColors } from "../../theme/map-colors.ts";
import { labelCanvas } from "../mapA11y.ts";

type GFC = { type: "FeatureCollection"; features: { type: "Feature"; properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }[] };
export type WsGeo = { land: GFC; mask: GFC; counties: GFC; districts: { house: GFC; senate: GFC } };
export type { GFC };

const BASE = import.meta.env.BASE_URL;
const PA_BOUNDS: [[number, number], [number, number]] = [[-80.52, 39.72], [-74.69, 42.27]];
const US_BOUNDS: [[number, number], [number, number]] = [[-124.8, 23.6], [-66.9, 49.4]];

/** Pennsylvania's areas of one kind with { id, name } properties. */
export function areasFor(geo: WsGeo, kind: GeoKind): GFC {
  if (kind === "house" || kind === "senate") return geo.districts[kind];
  return { type: "FeatureCollection", features: geo.counties.features.map((f) => ({ ...f, properties: { id: f.properties.geoid, name: f.properties.name } })) };
}
/** The states and DC with { id: abbr, name } properties. */
export function statesOf(geo: WsGeo): GFC {
  return { type: "FeatureCollection", features: geo.land.features.map((f) => ({ ...f, properties: { id: f.properties.abbr, name: f.properties.name } })) };
}

export function boundsOf(features: GFC["features"]): [[number, number], [number, number]] | null {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === "number") { const [a, b] = c as number[]; x0 = Math.min(x0, a!); x1 = Math.max(x1, a!); y0 = Math.min(y0, b!); y1 = Math.max(y1, b!); }
    else if (Array.isArray(c)) c.forEach(walk);
  };
  for (const f of features) walk(f.geometry.coordinates);
  return Number.isFinite(x0) ? [[x0, y0], [x1, y1]] : null;
}

export function WorkspaceMap({ geo, areas, level, focus, selId, classes, onPick, label }: {
  geo: WsGeo; areas: GFC; level: MapLevel; focus: StateAbbr; selId: string | null;
  /** Class per area id (0 to 4; -1 not available), from lib/scope.ts classify. */
  classes: Record<string, number>; onPick: (id: string) => void; label: string;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const ready = useRef(false);
  const [mapFailed, setMapFailed] = useState(false);
  const pick = useRef(onPick);
  pick.current = onPick;
  const latest = useRef({ areas, level, focus, selId, classes });
  latest.current = { areas, level, focus, selId, classes };

  useEffect(() => {
    if (!el.current) return;
    let dead = false;
    void import("maplibre-gl").then((maplibregl) => {
      maplibregl.setWorkerUrl(`${BASE}vendor/maplibre-gl-worker.mjs`);
      if (dead || !el.current) return;
      const c = heroMapColors();
      const k = choroColors();
      const m = new maplibregl.Map({
        container: el.current, attributionControl: false, bounds: PA_BOUNDS, fitBoundsOptions: { padding: 16 },
        dragRotate: false, pitchWithRotate: false,
        style: {
          version: 8,
          sources: { land: { type: "geojson", data: geo.land }, mask: { type: "geojson", data: geo.mask }, areas: { type: "geojson", data: { type: "FeatureCollection", features: [] } } },
          layers: [
            { id: "water", type: "background", paint: { "background-color": c.water } },
            { id: "land", type: "fill", source: "land", paint: { "fill-color": c.landDim } },
            { id: "mask", type: "fill", source: "mask", paint: { "fill-color": c.water } },
            { id: "areas", type: "fill", source: "areas", paint: {
              "fill-color": ["match", ["get", "cls"], 0, k.ramp[0], 1, k.ramp[1], 2, k.ramp[2], 3, k.ramp[3], 4, k.ramp[4], k.na],
              "fill-opacity": 0.92,
            } },
            { id: "area-lines", type: "line", source: "areas", paint: { "line-color": k.line, "line-width": 0.6 } },
            { id: "sel-halo", type: "line", source: "areas", filter: ["==", ["get", "id"], ""], paint: { "line-color": k.line, "line-width": 6 } },
            { id: "sel-line", type: "line", source: "areas", filter: ["==", ["get", "id"], ""], paint: { "line-color": k.sel, "line-width": 3 } },
            { id: "state-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], ""], paint: { "line-color": c.focus, "line-width": 1.6 } },
          ],
        } as never,
      });
      m.on("load", () => { if (!dead) { map.current = m; ready.current = true; labelCanvas(m); m.resize(); sync(true); } });
      // the card's width settles after the first layout (and changes with the window): keep the canvas in step
      const ro = new ResizeObserver(() => { if (!dead) { m.resize(); if (ready.current) sync(true); } });
      ro.observe(el.current);
      m.once("remove", () => ro.disconnect());
      m.on("click", "areas", (e: MapLayerMouseEvent) => {
        const id = e.features?.[0]?.properties?.id;
        if (typeof id === "string") pick.current(id);
      });
      m.on("mouseenter", "areas", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "areas", () => (m.getCanvas().style.cursor = ""));
    }).catch(() => { if (!dead) setMapFailed(true); });
    return () => { dead = true; map.current?.remove(); map.current = null; ready.current = false; };
  }, [geo]); // eslint-disable-line react-hooks/exhaustive-deps

  const lastFit = useRef("");
  const sync = (force = false) => {
    const m = map.current;
    if (!m || !ready.current) return;
    const { areas: a, level: lv, focus: fo, selId: sel, classes: cl } = latest.current;
    const withCls = { type: "FeatureCollection", features: a.features.map((f) => ({ ...f, properties: { ...f.properties, cls: cl[String(f.properties.id)] ?? -1 } })) };
    (m.getSource("areas") as GeoJSONSource).setData(withCls as never);
    m.setFilter("sel-halo", ["==", ["get", "id"], sel ?? ""]);
    m.setFilter("sel-line", ["==", ["get", "id"], sel ?? ""]);
    m.setFilter("state-line", ["==", ["get", "abbr"], lv === "states" ? "" : fo]);
    m.setLayoutProperty("land", "visibility", lv === "states" ? "none" : "visible");
    // fit the chosen area, else the level's extent; only when the scope changes, so panning is kept otherwise
    const key = `${lv}|${fo}|${sel ?? ""}`;
    if (!force && key === lastFit.current) return;
    lastFit.current = key;
    const f = sel ? a.features.find((x) => String(x.properties.id) === sel) : null;
    const b = f && lv !== "states" ? boundsOf([f]) : lv === "states" ? US_BOUNDS : fo === "PA" ? PA_BOUNDS : boundsOf(a.features);
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (b) m.fitBounds(b, { padding: f ? 50 : 16, maxZoom: 10, duration: reduce || force ? 0 : 600 });
  };
  useEffect(() => sync(), [areas, level, focus, selId, classes]); // eslint-disable-line react-hooks/exhaustive-deps

  if (mapFailed) return <p role="status" className="ws-note">The map could not load. Use the place list to choose an area and read its figures.</p>;
  return <div ref={el} className="ws-map" role="group" aria-label={label} />;
}
