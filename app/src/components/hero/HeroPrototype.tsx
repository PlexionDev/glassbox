/**
 * Home page hero prototype (docs/HERO-PROTOTYPE.md), /hero-prototype/: one full-width view that changes in place.
 *
 * What: a 3D bird's-eye MapLibre map (no basemap, no tile server: Census boundaries and terrain images from app/public/hero) with extruded columns, a top bar (State, Bill, Economy, Full result), the answer card,
 *       the layer toggle and legend. The sequence: national view at rest with a slow drift and the current-law
 *       baseline columns where a committed result exists; choosing Pennsylvania flies the camera in (1 s, eased),
 *       fades the national columns and draws the county lines; choosing a bill tints the areas, raises one column per
 *       area to its median added homes (1 s, staggered west to east) and slides the answer card in. Changing the bill,
 *       economy or level re-runs the last two steps without reloading. Reduced motion jumps to the final state.
 * Why:  so Paul can react to the real motion with real freeze-3 figures (lib/hero.ts reads them; nothing is invented).
 * Inputs: bundles/pa (answers, districts), bundles/hero.json (baselines and county figures copied from the committed
 *       freeze-3 run files), hero/geo.json (Census 1:500,000 boundaries) and hero/terrain/ (NLCD land cover, USGS relief).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import { ECONOMIES, ECONOMY_LABEL, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import type { Bundle } from "../../../lib/contract.ts";
import { fetchReader, loadBundle } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import {
  HERO_BILLS, HOUSING_TYPE_LABEL, LEVELS, areaSet, billName, billWhat, columnFootprint, COLUMN_RADIUS_KM, heroAnswer, housingType, labelPoint, levelMax, scaleText,
  type AreaSet, type HeroBundle, type Level,
} from "../../../lib/hero.ts";
import { heroMapColors } from "../../theme/map-colors.ts";
import { useAnswers } from "../useAnswers.ts";
import { readParam, writeParams } from "../url.ts";
import { HeroPanel } from "./HeroPanel.tsx";
import { FindDialog, HowDialog } from "./HeroDialogs.tsx";
import { FREEZE, tagFor } from "../../../lib/freeze.ts";

const BASE = import.meta.env.BASE_URL;
const PA_BOUNDS: [[number, number], [number, number]] = [[-80.52, 39.72], [-74.69, 42.27]];
const US_BOUNDS: [[number, number], [number, number]] = [[-124.8, 21.0], [-66.9, 49.4]];
/** Height of the tallest column at each level (metres); one linear scale per level for every bill. */
const TALLEST_M: Record<Level | "national", number> = { national: 720_000, counties: 95_000, house: 72_000, senate: 85_000 };
const T = { fly: 1000, lower: 320, tint: 320, rise: 1000, settle: 500 };

type StateSel = "US" | "PA";
// Minimal GeoJSON shapes (the app has no @types/geojson).
type GProps = Record<string, unknown>;
type GGeom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
type GFeature = { type: "Feature"; id?: number; properties: GProps; geometry: GGeom };
type GFC = { type: "FeatureCollection"; features: GFeature[] };
type Geo = { land: GFC; mask: GFC; counties: GFC; districts: { house: GFC; senate: GFC } };
type TerrainImage = { file: string };
type Terrain = { views: Record<string, { corners: number[][]; landcover: TerrainImage; relief: TerrainImage }> };
type Tip = { x: number; y: number; title: string; lines: string[]; pinned?: boolean } | null;

/** Positions the tooltip at the pointer (geometry only; its look is in hero.css). */
const placeTip = (t: { x: number; y: number }) => (node: HTMLDivElement | null) => { if (node) { node.style.left = `${t.x}px`; node.style.top = `${t.y}px`; } };
const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

function initialSel(): StateSel { return readParam("state")?.toUpperCase() === "PA" ? "PA" : "US"; }
function initialBill(): string | null { const b = readParam("bill"); return b && (HERO_BILLS as readonly string[]).includes(b) ? b : null; }
function initialEconomy(): Economy { const e = readParam("economy"); return e && (ECONOMIES as readonly string[]).includes(e) ? (e as Economy) : "typical"; }
function initialLevel(): Level { const l = readParam("level"); return l === "counties" || l === "senate" ? l : "house"; }

/** Column polygons for one area set, with heights in metres and a west-to-east delay (0..1). */
function columnFeatures(set: AreaSet | null, points: Map<string, { lon: number; lat: number; km2: number }>, metresPerHome: number, color: string, radiusKm: number): GFC {
  const feats: GFeature[] = [];
  if (!set) return { type: "FeatureCollection", features: feats };
  const pts = [...set.figures.values()].filter((f) => f.q && f.q.p50 > 0 && points.has(f.id));
  const lons = pts.map((f) => points.get(f.id)!.lon);
  const lo = Math.min(...lons), hi = Math.max(...lons);
  for (const f of pts) {
    const p = points.get(f.id)!;
    feats.push({
      type: "Feature", id: feats.length,
      properties: { id: f.id, h: f.q!.p50 * metresPerHome, delay: hi > lo ? (p.lon - lo) / (hi - lo) : 0, color },
      geometry: { type: "Polygon", coordinates: [columnFootprint(p.lon, p.lat, radiusKm)] },
    });
  }
  return { type: "FeatureCollection", features: feats };
}

/** fill-extrusion-height for overall progress p: each column rises over 65% of the time, starting by its delay. */
function heightExpr(p: number): unknown {
  const local = ["max", 0, ["min", 1, ["/", ["-", p, ["*", ["get", "delay"], 0.35]], 0.65]]];
  return ["*", ["get", "h"], ["-", 1, ["^", ["-", 1, local], 3]]];
}

export function HeroPrototype() {
  const pa = useAnswers("pa");
  const nh = useAnswers("nh");
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [geo, setGeo] = useState<Geo | null>(null);
  const [hero, setHero] = useState<HeroBundle | null>(null);
  const [terrain, setTerrain] = useState<Terrain | null | false>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sel, setSel] = useState<StateSel>(initialSel);
  const [billId, setBillId] = useState<string | null>(initialBill);
  const [economy, setEconomy] = useState<Economy>(initialEconomy);
  const [level, setLevel] = useState<Level>(initialLevel);
  const [panelShown, setPanelShown] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [tip, setTip] = useState<Tip>(null);
  const [how, setHow] = useState(false);
  const [find, setFind] = useState(false);
  const [mapReady, setMapReady] = useState(false);
  const [posterShown, setPosterShown] = useState(false);
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const gen = useRef(0);
  const shown = useRef<{ sel: StateSel | null; key: string | null; colsUp: boolean }>({ sel: null, key: null, colsUp: false });
  const drift = useRef<number | null>(null);

  useEffect(() => {
    let live = true;
    loadBundle(fetchReader(`${BASE}bundles/pa/districts`)).then((b) => live && setBundle(b)).catch((e: unknown) => live && setLoadError(String(e)));
    fetchReader(`${BASE}hero`).json("geo.json").then((g) => live && setGeo(g as Geo)).catch((e: unknown) => live && setLoadError(String(e)));
    fetchReader(`${BASE}bundles`).json("hero.json").then((h) => live && setHero(h as HeroBundle)).catch((e: unknown) => live && setLoadError(String(e)));
    // Terrain images are styling only: without them the map draws flat natural colours.
    fetchReader(`${BASE}hero`).json("terrain/terrain.json").then((t) => live && setTerrain(t as Terrain)).catch(() => live && setTerrain(false));
    const t = window.setTimeout(() => live && setPosterShown(true), 4000);
    return () => { live = false; window.clearTimeout(t); };
  }, []);

  const answers: AnswersFile | null = pa.answers;
  const bills: Choice[] = useMemo(() => (answers ? HERO_BILLS.map((id) => answers.choices.find((c) => c.id === id)).filter((c): c is Choice => !!c) : []), [answers]);
  const choice = sel === "PA" ? bills.find((c) => c.id === billId) ?? null : null;
  const econ: Economy = choice && !choice.conditions[economy] ? "typical" : economy;

  useEffect(() => writeParams({ state: sel === "PA" ? "PA" : null, bill: sel === "PA" ? billId : null, economy: econ === "typical" ? null : econ, level: level === "house" ? null : level }), [sel, billId, econ, level]);

  // ---------------------------------------------------------------- geometry: one label point per area, per level
  const countyNames = useMemo(() => new Map((geo?.counties.features ?? []).map((f) => [String(f.properties.geoid), String(f.properties.name)])), [geo]);
  const areaGeo = useMemo(() => {
    const out: Record<Level, GFC> = { counties: { type: "FeatureCollection", features: [] }, house: { type: "FeatureCollection", features: [] }, senate: { type: "FeatureCollection", features: [] } };
    if (geo) out.counties.features = geo.counties.features.map((f) => ({ ...f, properties: { id: f.properties.geoid, name: f.properties.name } }));
    if (geo) for (const ch of ["house", "senate"] as const) out[ch].features = geo.districts[ch].features;
    return out;
  }, [geo]);
  const points = useMemo(() => {
    const out: Record<Level, Map<string, { lon: number; lat: number; km2: number }>> = { counties: new Map(), house: new Map(), senate: new Map() };
    for (const l of ["counties", "house", "senate"] as const) for (const f of areaGeo[l].features) out[l].set(String(f.properties.id), labelPoint(f.geometry as { type: string; coordinates: unknown }));
    return out;
  }, [areaGeo]);
  const statePoints = useMemo(() => new Map((geo?.land.features ?? []).map((f) => [String(f.properties.abbr), labelPoint(f.geometry as { type: string; coordinates: unknown })])), [geo]);

  // ---------------------------------------------------------------- figures (all read from the committed outputs)
  const sets = useMemo(() => {
    if (!answers) return null;
    const mk = (c: Choice, e: Economy, l: Level) => areaSet(answers, c, e, l, bundle, hero, countyNames);
    const max: Record<Level, number> = { counties: 0, house: 0, senate: 0 };
    for (const l of ["counties", "house", "senate"] as const) max[l] = levelMax(bills.map((c) => mk(c, "typical", l)));
    return { mk, max };
  }, [answers, bundle, hero, bills, countyNames]);
  const areas = choice && sets ? sets.mk(choice, econ, level) : null;
  const answer = choice && answers ? heroAnswer(answers, choice, econ) : null;
  const htype = choice ? housingType(choice) : null;
  const levelLabel = LEVELS.find((l) => l.id === level)!;
  const baselines = useMemo(() => (hero?.baselines ?? []).map((b) => ({ ...b, years: hero!.forecast_years })), [hero]);
  const checkRunNames = baselines.filter((b) => (hero?.runs[b.run]?.draws ?? 0) < 5000).map((b) => b.name);

  // ---------------------------------------------------------------- map creation
  useEffect(() => {
    if (!el.current || !geo || terrain === null) return;
    let dead = false;
    void import("maplibre-gl").then((maplibregl) => {
      maplibregl.setWorkerUrl(`${BASE}vendor/maplibre-gl-worker.mjs`);
      if (dead || !el.current) return;
      const c = heroMapColors();
      const empty: GFC = { type: "FeatureCollection", features: [] };
      // Terrain (pipeline/hero_terrain.py): NLCD land cover in the theme's natural palette, USGS shaded relief over it;
      // the national images first, Pennsylvania's sharper ones above; the mask layer hides them outside the land.
      const views = terrain ? Object.entries(terrain.views).sort(([a], [b]) => (a === "us" ? -1 : b === "us" ? 1 : 0)) : [];
      const rasterSources: Record<string, unknown> = {};
      const rasterLayers: unknown[] = [];
      for (const kind of ["landcover", "relief"] as const) for (const [name, v] of views) {
        rasterSources[`${name}-${kind}`] = { type: "image", url: `${BASE}hero/terrain/${v[kind].file}`, coordinates: v.corners };
        rasterLayers.push({ id: `${name}-${kind}`, type: "raster", source: `${name}-${kind}`, paint: kind === "relief"
          ? { "raster-opacity": 0.42, "raster-fade-duration": 0, "raster-resampling": "linear" }
          : { "raster-opacity": 1, "raster-fade-duration": 0, "raster-resampling": "linear" } });
      }
      const insetFrames: GFC = { type: "FeatureCollection", features: geo.land.features.filter((f) => f.properties.inset).map((f) => {
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const poly of (f.geometry.coordinates as number[][][][])) for (const [x, y] of poly[0]!) { x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!); }
        const p = 0.6;
        return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[x0 - p, y0 - p], [x1 + p, y0 - p], [x1 + p, y1 + p], [x0 - p, y1 + p], [x0 - p, y0 - p]] } };
      }) };
      const m = new maplibregl.Map({
        container: el.current,
        attributionControl: false,
        bounds: US_BOUNDS,
        fitBoundsOptions: { padding: { top: 170, bottom: 40, left: 60, right: 560 } },
        pitch: 18,
        maxPitch: 70,
        style: {
          version: 8,
          sources: {
            land: { type: "geojson", data: geo.land }, mask: { type: "geojson", data: geo.mask }, counties: { type: "geojson", data: geo.counties },
            ...rasterSources,
            insets: { type: "geojson", data: insetFrames }, areas: { type: "geojson", data: empty }, cols: { type: "geojson", data: empty }, natcols: { type: "geojson", data: empty },
          },
          layers: [
            { id: "water", type: "background", paint: { "background-color": c.water } },
            { id: "land", type: "fill", source: "land", paint: { "fill-color": c.land } },
            ...rasterLayers,
            { id: "mask", type: "fill", source: "mask", paint: { "fill-color": c.water } },
            { id: "land-dim", type: "fill", source: "land", filter: ["!=", ["get", "abbr"], "PA"], paint: { "fill-color": c.veil, "fill-opacity": 0, "fill-opacity-transition": { duration: 800 } } },
            { id: "area-tint", type: "fill", source: "areas", paint: { "fill-color": ["case", ["==", ["get", "reached"], 0], c.notReached, c.tint], "fill-opacity": 0 } },
            { id: "county-lines", type: "line", source: "counties", paint: { "line-color": c.countyLine, "line-width": 1, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
            { id: "area-lines", type: "line", source: "areas", paint: { "line-color": c.countyLine, "line-width": 0.8, "line-opacity": 0, "line-opacity-transition": { duration: 400 } } },
            { id: "state-lines", type: "line", source: "land", paint: { "line-color": c.stateLine, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1.1, 7, 2.2], "line-opacity": 0.95 } },
            { id: "inset-frames", type: "line", source: "insets", paint: { "line-color": c.insetFrame, "line-width": 1, "line-dasharray": [3, 2], "line-opacity": 0.8, "line-opacity-transition": { duration: 500 } } },
            { id: "focus-glow", type: "line", source: "land", filter: ["==", ["get", "abbr"], "PA"], paint: { "line-color": c.focus, "line-width": 10, "line-blur": 8, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
            { id: "focus-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], "PA"], paint: { "line-color": c.focus, "line-width": 2.6, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
            { id: "area-hit", type: "fill", source: "areas", paint: { "fill-color": c.tint, "fill-opacity": 0 } },
            { id: "natcols", type: "fill-extrusion", source: "natcols", paint: { "fill-extrusion-color": c.baseline, "fill-extrusion-height": ["get", "h"], "fill-extrusion-opacity": 0.92, "fill-extrusion-opacity-transition": { duration: 500 }, "fill-extrusion-vertical-gradient": true } },
            { id: "cols", type: "fill-extrusion", source: "cols", paint: { "fill-extrusion-color": ["get", "color"], "fill-extrusion-height": 0, "fill-extrusion-height-transition": { duration: 0 }, "fill-extrusion-opacity": 0.96, "fill-extrusion-vertical-gradient": true } },
          ],
        } as never,
      });
      for (const f of geo.land.features.filter((x) => x.properties.inset)) {
        const p = labelPoint(f.geometry as { type: string; coordinates: unknown });
        const div = document.createElement("div");
        div.className = "hero-inset-label";
        div.textContent = `${f.properties.name} (inset, not to scale)`;
        new maplibregl.Marker({ element: div, anchor: "top" }).setLngLat([p.lon, Math.min(p.lat - (f.properties.abbr === "AK" ? 4.2 : 1.6), 99)]).addTo(m);
      }
      m.on("load", () => {
        if (dead) return;
        // Reduced motion: no map transitions either (the sequence already jumps to its final state).
        if (reduced()) for (const l of m.getStyle().layers) for (const k of Object.keys((l as { paint?: object }).paint ?? {})) if (k.endsWith("-transition")) m.setPaintProperty(l.id, k as never, { duration: 0, delay: 0 } as never);
        map.current = m; setMapReady(true);
      });
      m.on("error", (e) => setLoadError(String((e as unknown as { error?: Error }).error ?? "map error")));
      const stopDrift = () => { if (drift.current !== null) { cancelAnimationFrame(drift.current); drift.current = null; } };
      m.on("dragstart", stopDrift);
      m.on("wheel", stopDrift);
    }).catch((e: unknown) => setLoadError(String(e)));
    return () => {
      dead = true;
      if (drift.current !== null) cancelAnimationFrame(drift.current);
      map.current?.remove();
      map.current = null;
      setMapReady(false);
    };
  }, [geo, terrain]);

  // National columns: the current-law five-year baseline where a committed result exists (Pennsylvania, New Hampshire).
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const max = Math.max(1, ...baselines.map((b) => b.p50));
    const feats = baselines.flatMap((b) => {
      const p = statePoints.get(b.abbr);
      return p ? [{ type: "Feature" as const, properties: { abbr: b.abbr, h: (b.p50 / max) * TALLEST_M.national }, geometry: { type: "Polygon" as const, coordinates: [columnFootprint(p.lon, p.lat, 32)] } }] : [];
    });
    (m.getSource("natcols") as GeoJSONSource).setData({ type: "FeatureCollection", features: feats });
  }, [mapReady, baselines, statePoints]);

  // ---------------------------------------------------------------- the director: runs the sequence for each change
  const tween = useCallback((ms: number, g: number, fn: (p: number) => void) => new Promise<boolean>((resolve) => {
    if (ms <= 0 || reduced()) { fn(1); resolve(gen.current === g); return; }
    const t0 = performance.now();
    const step = (now: number) => {
      if (gen.current !== g) { resolve(false); return; }
      const p = Math.min(1, (now - t0) / ms);
      fn(p);
      if (p < 1) requestAnimationFrame(step); else resolve(true);
    };
    requestAnimationFrame(step);
  }), []);

  const startDrift = useCallback(() => {
    const m = map.current;
    if (!m || reduced() || drift.current !== null) return;
    const base = { center: m.getCenter(), bearing: m.getBearing() };
    const t0 = performance.now();
    const loop = (now: number) => {
      const t = (now - t0) / 1000;
      m.jumpTo({ center: [base.center.lng + 0.9 * Math.sin(t / 14), base.center.lat + 0.25 * Math.sin(t / 19)], bearing: base.bearing + 1.6 * Math.sin(t / 17) });
      drift.current = requestAnimationFrame(loop);
    };
    drift.current = requestAnimationFrame(loop);
  }, []);
  const stopDrift = () => { if (drift.current !== null) { cancelAnimationFrame(drift.current); drift.current = null; } };

  const panelRight = () => (window.innerWidth > 900 ? Math.min(580, window.innerWidth * 0.36) + 90 : 30);
  const flyTo = useCallback((g: number, bounds: [[number, number], [number, number]], pitch: number, bearing: number, padding: { top: number; bottom: number; left: number; right: number }) => new Promise<boolean>((resolve) => {
    const m = map.current!;
    const cam = m.cameraForBounds(bounds, { padding, pitch, bearing });
    if (!cam) { resolve(true); return; }
    if (reduced()) { m.jumpTo({ ...cam, pitch, bearing }); resolve(true); return; }
    m.once("moveend", () => resolve(gen.current === g));
    m.flyTo({ ...cam, pitch, bearing, duration: T.fly, easing: easeInOut, essential: false, curve: 1.2 });
  }), []);

  const key = choice ? `${choice.id}|${econ}|${level}` : null;
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m || !answers || !sets) return;
    const g = ++gen.current;
    const c = heroMapColors();
    const prev = shown.current;
    void (async () => {
      setTip(null);
      const lower = async () => {
        if (!prev.colsUp) return true;
        setPanelShown(false);
        const ok = await tween(T.lower, g, (p) => {
          m.setPaintProperty("cols", "fill-extrusion-height", heightExpr(1 - p) as never);
          m.setPaintProperty("area-tint", "fill-opacity", ["*", 1 - p, ["+", 0.04, ["*", 0.22, ["get", "t"]]]] as never);
        });
        shown.current.colsUp = false;
        return ok;
      };
      if (sel === "US") {
        if (!(await lower())) return;
        setPanelShown(false);
        m.setPaintProperty("land-dim", "fill-opacity", 0);
        for (const l of ["focus-line", "focus-glow", "county-lines", "area-lines"]) m.setPaintProperty(l, "line-opacity", 0);
        m.setPaintProperty("inset-frames", "line-opacity", 0.8);
        m.setLayoutProperty("natcols", "visibility", "visible");
        m.setPaintProperty("natcols", "fill-extrusion-opacity", 0.92);
        if (prev.sel === "PA") { stopDrift(); if (!(await flyTo(g, US_BOUNDS, 18, 0, { top: 170, bottom: 40, left: 60, right: window.innerWidth > 900 ? 560 : 30 }))) return; }
        shown.current = { sel: "US", key: null, colsUp: false };
        startDrift();
        return;
      }
      // Pennsylvania
      stopDrift();
      if (prev.sel !== "PA") {
        setStatus("Focusing on Pennsylvania");
        m.setPaintProperty("natcols", "fill-extrusion-opacity", 0);
        m.setPaintProperty("inset-frames", "line-opacity", 0);
        m.setPaintProperty("land-dim", "fill-opacity", 0.5);
        m.setPaintProperty("focus-line", "line-opacity", 1);
        m.setPaintProperty("focus-glow", "line-opacity", 0.55);
        m.setPaintProperty("county-lines", "line-opacity", 0.9);
        const ok = await flyTo(g, PA_BOUNDS, 50, -6, { top: 170, bottom: 90, left: window.innerWidth > 900 ? 160 : 20, right: panelRight() });
        setStatus(null);
        if (!ok) return;
        m.setLayoutProperty("natcols", "visibility", "none");
        shown.current = { sel: "PA", key: null, colsUp: false };
      }
      if (shown.current.key === key && shown.current.colsUp) { setPanelShown(!!choice); return; }
      if (!(await lower())) return;
      if (!choice) { shown.current = { sel: "PA", key: null, colsUp: false }; setPanelShown(false); (m.getSource("cols") as GeoJSONSource).setData({ type: "FeatureCollection", features: [] }); m.setPaintProperty("area-lines", "line-opacity", 0); return; }
      const set = sets.mk(choice, econ, level);
      const max = sets.max[level] || 1;
      const color = housingType(choice) === "middle" ? c.middle : c.accessory;
      const fc = areaGeo[level];
      (m.getSource("areas") as GeoJSONSource).setData({
        type: "FeatureCollection",
        features: fc.features.map((f) => {
          const fig = set.figures.get(String(f.properties.id));
          return { ...f, properties: { ...f.properties, t: fig?.q ? Math.min(1, fig.q.p50 / max) : 0, has: fig ? 1 : 0, reached: fig && !fig.reached ? 0 : 1 } };
        }),
      });
      m.setFilter("area-tint", ["==", ["get", "has"], 1]);
      m.setPaintProperty("area-lines", "line-opacity", level === "counties" ? 0 : 0.75);
      m.setPaintProperty("county-lines", "line-opacity", level === "counties" ? 0.95 : 0.55);
      (m.getSource("cols") as GeoJSONSource).setData(columnFeatures(set, points[level], TALLEST_M[level] / max, color, COLUMN_RADIUS_KM[level]));
      m.setPaintProperty("cols", "fill-extrusion-height", heightExpr(0) as never);
      shown.current = { sel: "PA", key, colsUp: true };
      if (set.figures.size > 0) {
        setStatus(`Raising added homes by ${levelLabel.one}`);
        if (!(await tween(T.tint, g, (p) => m.setPaintProperty("area-tint", "fill-opacity", ["*", p, ["+", 0.04, ["*", 0.22, ["get", "t"]]]] as never)))) return;
        if (!(await tween(T.rise, g, (p) => m.setPaintProperty("cols", "fill-extrusion-height", heightExpr(p) as never)))) return;
        setStatus(null);
      }
      setPanelShown(true);
    })();
  }, [mapReady, answers, sets, sel, key, choice, econ, level, areaGeo, points, tween, flyTo, startDrift, levelLabel.one]);

  // ---------------------------------------------------------------- hover and tap
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const describe = (e: MapMouseEvent): Tip => {
      const fs = m.queryRenderedFeatures(e.point, { layers: shown.current.sel === "US" ? ["natcols", "land"] : ["cols", "area-hit"] });
      const f = fs[0];
      if (!f) return null;
      const props = f.properties as Record<string, unknown>;
      if (f.layer.id === "natcols" || (f.layer.id === "land" && shown.current.sel === "US")) {
        const abbr = String(props.abbr);
        const b = baselines.find((x) => x.abbr === abbr);
        const name = b?.name ?? String(geo?.land.features.find((x) => x.properties.abbr === abbr)?.properties.name ?? abbr);
        return b
          ? { x: e.point.x, y: e.point.y, title: name, lines: [`Current-law baseline, ${b.years[0]} to ${b.years[b.years.length - 1]}: median ${formatCount(b.p50)} homes`, `80% range ${formatCount(b.p10)} to ${formatCount(b.p90)}`, (hero?.runs[b.run]?.draws ?? 0) >= 5000 ? "Published run, 5,000 simulated futures" : "All-states check run, 1,000 simulated futures"] }
          : { x: e.point.x, y: e.point.y, title: name, lines: [] };
      }
      if (f.layer.id === "land") return null;
      const id = String(props.id);
      return areaTip(id, e.point.x, e.point.y);
    };
    const move = (e: MapMouseEvent) => { const t = describe(e); m.getCanvas().style.cursor = t ? "pointer" : ""; setTip((old) => (old?.pinned ? old : t)); };
    const click = (e: MapMouseEvent) => { const t = describe(e); setTip(t ? { ...t, pinned: true } : null); };
    const leave = () => setTip((old) => (old?.pinned ? old : null));
    m.on("mousemove", move);
    m.on("click", click);
    m.on("mouseout", leave);
    return () => { m.off("mousemove", move); m.off("click", click); m.off("mouseout", leave); };
  });

  function areaTip(id: string, x: number, y: number): Tip {
    const fig = areas?.figures.get(id);
    const name = fig?.name ?? String(areaGeo[level].features.find((f) => String(f.properties.id) === id)?.properties.name ?? id);
    if (!choice) return { x, y, title: name, lines: [] };
    if (!fig) return { x, y, title: name, lines: [`No ${levelLabel.one} figure for ${billName(choice)} in the committed outputs`] };
    if (!fig.q) return { x, y, title: name, lines: [`Not reached by ${billName(choice)}: 0 homes`] };
    return { x, y, title: name, lines: [`Median ${formatCount(fig.q.p50)} added homes`, `80% range ${formatCount(fig.q.p10)} to ${formatCount(fig.q.p90)}`] };
  }

  const pickArea = (id: string) => {
    const m = map.current;
    const p = points[level].get(id);
    if (!m || !p) return;
    const z = level === "counties" ? 8.4 : level === "senate" ? 8.8 : 9.8;
    const go = () => { const s = m.project([p.lon, p.lat]); setTip({ ...areaTip(id, s.x, s.y)!, pinned: true }); };
    if (reduced()) { m.jumpTo({ center: [p.lon, p.lat], zoom: z }); go(); return; }
    m.once("moveend", go);
    m.flyTo({ center: [p.lon, p.lat], zoom: z, duration: 900, easing: easeInOut, offset: [window.innerWidth > 900 ? -panelRight() / 2 : 0, 0] });
  };
  const findNames = areaGeo[level].features.map((f) => ({ id: String(f.properties.id), name: String(f.properties.name) })).sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));
  const fullHref = `${BASE}?state=PA${choice ? `&choice=${choice.id}` : ""}${econ !== "typical" ? `&economy=${econ}` : ""}`;

  // ---------------------------------------------------------------- render
  const scale = sel === "US"
    ? scaleText(Math.max(0, ...baselines.map((b) => b.p50)), "the state's median")
    : choice && sets ? scaleText(sets.max[level], `median added homes per ${levelLabel.one}`) : null;
  return (
    <div className="hero">
      <a className="skip-link" href="#hero-controls">Skip to the controls</a>
      <header className="hero-topbar hero-card" id="hero-controls">
        <a className="hero-brand" href={BASE} aria-label="Glassbox home">
          <span className="hero-logo" role="img" aria-label="Glassbox" />
        </a>
        <label className="hero-field hero-field-state">
          <span className="hero-field-label">State</span>
          <select className="hero-select" value={sel} onChange={(e) => { setSel(e.target.value as StateSel); if (e.target.value === "US") setBillId(null); }}>
            <option value="US">United States</option>
            <option value="PA">Pennsylvania</option>
          </select>
        </label>
        <label className="hero-field hero-field-bill">
          <span className="hero-field-label">Bill</span>
          <select className={`hero-select${choice ? " hero-select-active" : ""}`} value={billId ?? ""} disabled={!answers}
            onChange={(e) => { setBillId(e.target.value || null); if (e.target.value) setSel("PA"); }}>
            <option value="">Choose a bill</option>
            {bills.map((b) => <option key={b.id} value={b.id}>{billName(b)} · {billWhat(b)}</option>)}
          </select>
        </label>
        <label className="hero-field hero-field-economy">
          <span className="hero-field-label">Economy</span>
          <select className="hero-select" value={econ} onChange={(e) => setEconomy(e.target.value as Economy)}>
            {ECONOMIES.map((e) => <option key={e} value={e} disabled={!!choice && !choice.conditions[e]}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <a className="hero-btn hero-btn-primary" href={fullHref} aria-disabled={!choice}>Full result</a>
      </header>

      <div className="hero-stage">
        <div ref={el} className="hero-map" role="img"
          aria-label={sel === "US" ? "Map of the United States with columns for the current-law five-year baseline where a result exists." : `Map of Pennsylvania ${levelLabel.label.toLowerCase()}${choice ? ` with columns for the median added homes under ${billName(choice)}` : ""}. Find a district lists every area with its figure.`} />
        {(posterShown && !mapReady) || loadError ? <img className="hero-poster" src={`${BASE}hero/hero-final.png`} alt="Static final frame of the hero: Pennsylvania House districts with columns for HB 2186 and the answer card." /> : null}
        {tip && (
          <div ref={placeTip(tip)} className={`hero-tip${tip.pinned ? " hero-tip-pinned" : ""}`} role="status">
            <strong>{tip.title}</strong>
            {tip.lines.map((l) => <span key={l}>{l}<br /></span>)}
          </div>
        )}
        <section className="hero-prompt hero-card" data-shown={!panelShown && !status && (sel === "US" || !choice)} aria-live="polite">
          <p className="hero-kicker">{sel === "US" ? "Start with a state" : "Pennsylvania"}</p>
          <p className="hero-prompt-text">{sel === "US" ? "Choose a state and bill to see where homes could be added." : "Choose a bill to see where homes could be added in Pennsylvania."}</p>
          {sel === "US" && <p className="hero-prompt-note"><span className="hero-swatch hero-swatch-baseline hero-swatch-inline" />Columns show each state's current-law baseline, homes likely permitted over five years (published runs at {tagFor((hero as { model_code_sha256?: string } | null)?.model_code_sha256) ? `model version ${FREEZE.tag}` : "the model freeze"}, 5,000 simulated futures each{checkRunNames.length ? `; ${checkRunNames.join(", ")} from the 1,000-draw check runs` : ""}). {scale} Hover a state for its range.</p>}
          {loadError && <p className="hero-prompt-note" role="alert">The map could not load ({loadError}); the static final frame is shown.</p>}
        </section>
        <div className="hero-status" data-shown={!!status} aria-live="polite">{status ?? ""}</div>
        <HeroPanel answer={answer} shown={panelShown} onHow={() => setHow(true)} onFind={() => setFind(true)} findLabel={`Find a ${levelLabel.one}`} />

        {sel === "PA" && <div className="hero-dock">
          <div className="hero-toggle hero-card" role="radiogroup" aria-label="Areas">
            {LEVELS.map((l) => (
              <button key={l.id} type="button" role="radio" aria-checked={level === l.id} onClick={() => setLevel(l.id)}>{l.label}</button>
            ))}
          </div>
          <div className="hero-legend hero-card">
            <p className="hero-legend-title">Added homes by type</p>
            <ul>
              {htype && <li><span className={`hero-swatch hero-swatch-${htype}`} />{HOUSING_TYPE_LABEL[htype]}</li>}
              {!htype && <li>Choose a bill to raise the columns.</li>}
            </ul>
            {scale && <p className="hero-legend-note">{scale}</p>}
            {areas?.gap && <p className="hero-legend-note">{areas.gap}</p>}
            {loadError && <p className="hero-legend-note" role="alert">The map could not load ({loadError}); the static final frame is shown.</p>}
          </div>
        </div>}
        <a className="hero-fallback-link" href={`${BASE}hero/hero-final.png`}>Static final frame</a>
      </div>

      <HowDialog open={how} onClose={() => setHow(false)} answers={answers} choice={choice} economy={econ} areas={areas} fullHref={fullHref} />
      <FindDialog open={find} onClose={() => setFind(false)} areas={areas} names={findNames} onPick={pickArea} levelLabel={`${levelLabel.label} of Pennsylvania`} />
    </div>
  );
}
