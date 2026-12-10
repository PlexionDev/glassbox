/**
 * The front door (/, D-437): the 3D map intro that opens the site (docs/HERO-PROTOTYPE.md, finished for release).
 *
 * What: a top bar (State, Bill or reform, Economy, Full result) over a 3D bird's-eye MapLibre map (no basemap, no tile
 *       server: Census boundaries and terrain images from app/public/hero) with one column per state for its current-law
 *       five-year median. Choosing a state flies the camera to it and shows its current-law reading; choosing a bill or
 *       reform tints its areas, raises one column per area to its median added homes and slides the answer card in.
 *       "Full result" opens the workspace with the state, policy and economy in its address (the guided answer, or
 *       the national map, where the workspace does not cover the choice or state).
 * Every value can be read without hovering: the card gives the chosen state's reading and the answer, a tap or click
 *       pins an area's reading, and "Find a district" lists every area's figure for the keyboard and screen readers.
 * Reduced motion: no drift, flights or rising columns; every change jumps to its final frame.
 * No WebGL (missing, refused, or lost while running): the flat national map (/national/, D-433) is drawn in its place,
 *       automatically, with the same controls and answer card; ?flat=1 asks for it directly.
 * Why:  the front door answers "what would this bill add, and where" in two choices, with every figure read from the
 *       committed outputs (lib/hero.ts reads them; nothing is computed or invented here).
 * Inputs: bundles/hero.json (baselines and Pennsylvania county figures copied from the committed run files),
 *       bundles/<state>/answers.json and districts/ (lib/answers.ts, lib/loader.ts), hero/geo.json (Census 1:500,000
 *       boundaries) and hero/terrain/ (NLCD land cover, USGS relief; styling only).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent } from "maplibre-gl";
import { ECONOMIES, ECONOMY_LABEL, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import type { Bundle } from "../../../lib/contract.ts";
import { fetchReader, loadBundle } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import { STATES_WITH_PAGES, nationalRows, yearsWords, type NationalRow } from "../../../lib/national.ts";
import {
  HOUSING_TYPE_LABEL, LEVELS, areaSet, coverageLine, type ScorecardLike, plain, sharedScaleText, choiceName, columnFootprint, COLUMN_RADIUS_KM, fullResult, heroAnswer, housingType, labelPoint, levelMax, levelsFor, scaleText,
  type AreaSet, type HeroBundle, type Level,
} from "../../../lib/hero.ts";
import { heroMapColors } from "../../theme/map-colors.ts";
import { useAnswers } from "../useAnswers.ts";
import { readParam, writeParams } from "../url.ts";
import { NationalMap } from "../NationalMap.tsx";
import { HeroPanel, RangeGraphic, type PanelContext } from "./HeroPanel.tsx";
import { Budgets, Lenses } from "./HeroMore.tsx";
import { FindDialog, HowDialog } from "./HeroDialogs.tsx";
import { FREEZE } from "../../../lib/freeze.ts";
import { DistrictMembers, useMembersRecord } from "../DistrictMembers.tsx";
import { labelCanvas } from "../mapA11y.ts";

const BASE = import.meta.env.BASE_URL;
export { TAGLINE } from "../tagline.ts";
import { TAGLINE } from "../tagline.ts";
const US_BOUNDS: [[number, number], [number, number]] = [[-124.8, 21.0], [-66.9, 49.4]];
/** Height of the tallest column at each level (metres); one linear scale per level for every choice in a state. */
const TALLEST_M: Record<Level | "national", number> = { national: 720_000, counties: 95_000, house: 72_000, senate: 85_000 };
const T = { fly: 1100, lower: 320, tint: 320, rise: 1000 };
/** If the map has not started this long after it was created, the flat map is drawn instead. */
const START_TIMEOUT_MS = 20_000;

// Minimal GeoJSON shapes (the app has no @types/geojson).
type GProps = Record<string, unknown>;
type GGeom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
type GFeature = { type: "Feature"; id?: number; properties: GProps; geometry: GGeom };
type GFC = { type: "FeatureCollection"; features: GFeature[] };
type Geo = { land: GFC; mask: GFC; counties: GFC; districts: { house: GFC; senate: GFC } };
type TerrainImage = { file: string };
type Terrain = { views: Record<string, { corners: number[][]; landcover: TerrainImage; relief: TerrainImage }> };
type Tip = { x: number; y: number; title: string; lines: string[]; pinned?: boolean } | null;
type Pt = { lon: number; lat: number; km2: number };
type Bounds = [[number, number], [number, number]];
const EMPTY: GFC = { type: "FeatureCollection", features: [] };

/** Positions the tooltip at the pointer (geometry only; its look is in hero.css). */
const placeTip = (t: { x: number; y: number }) => (node: HTMLDivElement | null) => { if (node) { node.style.left = `${t.x}px`; node.style.top = `${t.y}px`; } };
const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const wide = () => window.innerWidth > 900;
const hasPages = (abbr: string) => (STATES_WITH_PAGES as readonly string[]).includes(abbr);

/** MapLibre's code (about 300 KB compressed), requested once, as soon as the page knows it will draw the 3D map. */
let mlCode: Promise<typeof import("maplibre-gl")> | null = null;
const loadMapCode = () => (mlCode ??= import("maplibre-gl"));

/** True when this browser can create a WebGL context (MapLibre needs one). */
export function webglAvailable(): boolean {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") ?? c.getContext("webgl"));
  } catch {
    return false;
  }
}
function flatAtStart(): string | null {
  if (readParam("flat") === "1") return "The flat map is shown, as the address asks.";
  if (!webglAvailable()) return "This browser cannot draw the 3D map (WebGL is off or missing), so the flat map is shown.";
  return null;
}

function bboxOf(g: GGeom): Bounds {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const polys = (g.type === "Polygon" ? [g.coordinates] : g.coordinates) as number[][][][];
  for (const poly of polys) for (const [x, y] of poly[0]!) { x0 = Math.min(x0, x!); x1 = Math.max(x1, x!); y0 = Math.min(y0, y!); y1 = Math.max(y1, y!); }
  return [[x0, y0], [x1, y1]];
}

/** Column polygons for one area set, with heights in metres and a west-to-east delay (0..1). */
function columnFeatures(set: AreaSet | null, points: Map<string, Pt>, metresPerHome: number, color: string, radiusKm: number): GFC {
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

/** A state's district bundle; Pennsylvania's district shapes come from hero/geo.json, so its copy is not read twice. */
function loadDistricts(abbr: string): Promise<Bundle> {
  const r = fetchReader(`${BASE}bundles/${abbr.toLowerCase()}/districts`);
  return loadBundle(abbr === "PA" ? { json: (p: string) => (p.endsWith("shapes.json") ? Promise.resolve(EMPTY) : r.json(p)) } : r);
}

/** The chosen state's current-law reading (card text; the national map's wording). */
function StateReading({ row, years }: { row: NationalRow; years: string }) {
  return (
    <>
      <p className="hero-reading">Under current law, about <strong>{formatCount(row.p50)} homes</strong> are likely to be permitted in {row.abbr === "DC" ? "the District of Columbia" : row.name} over five years ({years}), between {formatCount(row.p10)} and {formatCount(row.p90)} (80% range).</p>
      <p className="hero-source">From {row.path}, run {row.runId}.</p>
    </>
  );
}

export function FrontDoor() {
  const [flat, setFlat] = useState<string | null>(flatAtStart);
  const [geo, setGeo] = useState<Geo | null>(null);
  const [hero, setHero] = useState<HeroBundle | null>(null);
  const [terrain, setTerrain] = useState<Terrain | null | false>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sel, setSel] = useState<string>(() => { const s = readParam("state")?.toUpperCase(); return s && /^[A-Z]{2}$/.test(s) ? s : "US"; });
  const [choiceId, setChoiceId] = useState<string | null>(() => readParam("bill"));
  const [economy, setEconomy] = useState<Economy>(() => { const e = readParam("economy"); return e && (ECONOMIES as readonly string[]).includes(e) ? (e as Economy) : "typical"; });
  const [levelWanted, setLevel] = useState<Level>(() => { const l = readParam("level"); return l === "counties" || l === "senate" ? l : "house"; });
  const [districts, setDistricts] = useState<{ abbr: string; bundle: Bundle | null } | null>(null);
  const [panelShown, setPanelShown] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [tip, setTip] = useState<Tip>(null);
  const [how, setHow] = useState(false);
  const [find, setFind] = useState(false);
  /** The county or district whose reading is open (from a map tap or Find a district); kept in the address as area=. */
  const [picked, setPicked] = useState<string | null>(() => readParam("area"));
  const [mapReady, setMapReady] = useState(false);
  const [scorecard, setScorecard] = useState<ScorecardLike | null>(null);
  /** 3D (pitched, columns) or top down (straight down, areas shaded); kept in the address as view=top. */
  const [topDown, setTopDown] = useState(() => readParam("view") === "top");
  /** A shared link that names a bill opens with the answer card first (on a phone, above the map) and scrolled to. */
  const deepLink = useRef(!!readParam("bill"));
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const gen = useRef(0);
  const shown = useRef<{ sel: string | null; key: string | null; colsUp: boolean }>({ sel: null, key: null, colsUp: false });
  const drift = useRef<number | null>(null);

  useEffect(() => {
    let live = true;
    fetchReader(`${BASE}bundles`).json("hero.json").then((h) => live && setHero(h as HeroBundle)).catch((e: unknown) => live && setLoadError(String(e)));
    fetchReader(`${BASE}bundles`).json("scorecard.json").then((x) => live && setScorecard(x as ScorecardLike)).catch(() => undefined);
    if (flat) return () => { live = false; };
    loadMapCode().catch(() => undefined); // in parallel with the boundary file, not after it
    fetchReader(`${BASE}hero`).json("geo.json").then((g) => live && setGeo(g as Geo)).catch((e: unknown) => { if (live) { setLoadError(String(e)); setFlat("The 3D map's boundary file could not be read, so the flat map is shown."); } });
    // Terrain images are styling only: without them the map draws flat natural colours.
    fetchReader(`${BASE}hero`).json("terrain/terrain.json").then((t) => live && setTerrain(t as Terrain)).catch(() => live && setTerrain(false));
    return () => { live = false; };
  }, [flat]);

  // ---------------------------------------------------------------- the chosen state and its figures
  const rows = useMemo(() => (hero ? nationalRows(hero) : []), [hero]);
  const row = rows.find((r) => r.abbr === sel) ?? null;
  useEffect(() => { if (hero && sel !== "US" && !row) setSel("US"); }, [hero, sel, row]);
  const years = hero ? yearsWords(hero.forecast_years) : "";
  const pages = sel !== "US" && hasPages(sel);
  const { answers: answersRaw } = useAnswers(pages ? sel.toLowerCase() : null);
  const answers: AnswersFile | null = answersRaw && answersRaw.state_abbr === sel ? answersRaw : null;
  const choices: Choice[] = answers?.choices ?? [];
  const choice = choices.find((c) => c.id === choiceId) ?? null;
  const econ: Economy = choice && !choice.conditions[economy] ? "typical" : economy;

  useEffect(() => {
    if (!pages) return;
    let live = true;
    loadDistricts(sel).then((b) => live && setDistricts({ abbr: sel, bundle: b })).catch(() => live && setDistricts({ abbr: sel, bundle: null }));
    return () => { live = false; };
  }, [sel, pages]);
  const bundle = districts?.abbr === sel ? districts.bundle : null;

  useEffect(() => writeParams({
    state: sel === "US" ? null : sel, bill: choice ? choice.id : answers ? null : choiceId, economy: econ === "typical" ? null : econ,
    level: levelWanted === "house" ? null : levelWanted, area: picked, view: topDown ? "top" : null,
  }), [sel, choice, answers, choiceId, econ, levelWanted, picked, topDown]);

  // ---------------------------------------------------------------- geometry: one label point per area, per level
  const countyNames = useMemo(() => new Map((geo?.counties.features ?? []).map((f) => [String(f.properties.geoid), String(f.properties.name)])), [geo]);
  const areaGeo = useMemo(() => {
    const out: Record<Level, GFC> = { counties: { ...EMPTY }, house: { ...EMPTY }, senate: { ...EMPTY } };
    if (!geo || sel === "US") return out;
    if (sel === "PA") {
      out.counties = { type: "FeatureCollection", features: geo.counties.features.map((f) => ({ ...f, properties: { id: f.properties.geoid, name: f.properties.name } })) };
      out.house = geo.districts.house;
      out.senate = geo.districts.senate;
    } else if (bundle?.geometry) {
      for (const ch of ["house", "senate"] as const) {
        out[ch] = { type: "FeatureCollection", features: bundle.geometry.features.filter((f) => f.properties.chamber === ch).map((f) => ({
          type: "Feature", geometry: f.geometry as GGeom,
          properties: { id: f.properties.district, name: bundle.districts.find((d) => d.chamber === ch && d.district === f.properties.district)?.name ?? String(f.properties.name ?? f.properties.district) },
        })) };
      }
    }
    return out;
  }, [geo, sel, bundle]);
  const levels = levelsFor(sel, sel === "PA" || areaGeo.house.features.length > 0);
  const levelAsked: Level = levels.includes(levelWanted) ? levelWanted : levels.includes("house") ? "house" : levels[0] ?? "house";
  const points = useMemo(() => {
    const out: Record<Level, Map<string, Pt>> = { counties: new Map(), house: new Map(), senate: new Map() };
    for (const l of ["counties", "house", "senate"] as const) for (const f of areaGeo[l].features) out[l].set(String(f.properties.id), labelPoint(f.geometry as { type: string; coordinates: unknown }));
    return out;
  }, [areaGeo]);
  const statePoints = useMemo(() => new Map((geo?.land.features ?? []).map((f) => [String(f.properties.abbr), labelPoint(f.geometry as { type: string; coordinates: unknown })])), [geo]);
  const stateBounds = useMemo(() => new Map((geo?.land.features ?? []).map((f) => [String(f.properties.abbr), bboxOf(f.geometry)])), [geo]);

  // ---------------------------------------------------------------- figures (all read from the committed outputs)
  const sets = useMemo(() => {
    if (!answers) return null;
    const mk = (c: Choice, e: Economy, l: Level) => areaSet(answers, c, e, l, bundle, hero, countyNames);
    const max: Record<Level, number> = { counties: 0, house: 0, senate: 0 };
    for (const l of levels) max[l] = levelMax(choices.map((c) => mk(c, "typical", l)));
    return { mk, max };
  }, [answers, bundle, hero, choices, countyNames, levels.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  // The levels with figures for this choice and economy; the asked level falls back to one that has them (HB 2185 has
  // county figures only), and the others' "why not" is said in the legend.
  const perLevel = useMemo(() => new Map(choice && sets ? levels.map((l) => [l, sets.mk(choice, econ, l)] as const) : []), [choice, sets, econ, levels.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const withFigures = levels.filter((l) => (perLevel.get(l)?.figures.size ?? 0) > 0);
  const level: Level = !choice || withFigures.includes(levelAsked) || !withFigures.length ? levelAsked : withFigures[0]!;
  const areas = perLevel.get(level) ?? null;
  const missingLevels = choice && withFigures.length ? levels.filter((l) => !withFigures.includes(l)).map((l) => perLevel.get(l)?.gap).filter((g): g is string => !!g) : [];
  const drawable = !!areas && areas.figures.size > 0;
  const levelWhy = !choice || !drawable ? null
    : level !== levelAsked ? `Showing ${LEVELS.find((l) => l.id === level)!.label.toLowerCase()}: ${choiceName(choice)} has no ${LEVELS.find((l) => l.id === levelAsked)!.one} figures in the committed outputs.`
    : level === "house" ? "Showing House districts, the areas legislators represent; Senate districts and counties are one tap away."
    : level === "senate" ? "Showing Senate districts." : "Showing counties.";
  const answer = choice && answers ? heroAnswer(answers, choice, econ) : null;
  const htype = choice ? housingType(choice) : null;
  const levelLabel = LEVELS.find((l) => l.id === level)!;
  const areaNote = !choice ? null
    : !levels.length ? `${answers?.state ?? ""} has no district shapes in the committed outputs, so the map shows the state and the card gives the statewide answer.`
    : areas?.gap ?? (drawable && ![...areas!.figures.values()].some((f) => f.q && f.q.p50 > 0)
      ? `No ${levelLabel.one}'s median is above 0 homes for ${choiceName(choice)}, so no column rises; the statewide answer is in the card and Find a ${levelLabel.one} lists every range.`
      : null);
  const full = fullResult(BASE, sel, choice, econ);
  const ctx: PanelContext | null = choice && answers ? { state: sel, stateName: answers.state, choice, economy: econ } : null;
  const pickedName = picked ? (areas?.figures.get(picked)?.name ?? String(areaGeo[level].features.find((f) => String(f.properties.id) === picked)?.properties.name ?? "")) : "";
  const pickedFig = picked ? areas?.figures.get(picked) ?? null : null;
  // a11y lane (docs/ACCESSIBILITY-CHECK.md): the member(s) for a picked House or Senate district, from the committed Open States record
  const membersRec = useMembersRecord(pages && level !== "counties" ? sel : null);

  // ---------------------------------------------------------------- map creation (3D only)
  useEffect(() => {
    if (flat || !el.current || !geo || terrain === null) return;
    let dead = false;
    let timer = 0;
    void loadMapCode().then((maplibregl) => {
      if (dead || !el.current) return;
      maplibregl.setWorkerUrl(`${BASE}vendor/maplibre-gl-worker.mjs`);
      const c = heroMapColors();
      // Terrain (pipeline/hero_terrain.py): NLCD land cover in the theme's natural palette, USGS shaded relief over it.
      // Styling only, so none of it holds up the map: the national images are added once the map has started, and
      // Pennsylvania's sharper ones when it is chosen.
      const insetFrames: GFC = { type: "FeatureCollection", features: geo.land.features.filter((f) => f.properties.inset).map((f) => {
        const [[x0, y0], [x1, y1]] = bboxOf(f.geometry);
        const p = 0.6;
        return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[x0 - p, y0 - p], [x1 + p, y0 - p], [x1 + p, y1 + p], [x0 - p, y1 + p], [x0 - p, y0 - p]] } };
      }) };
      let m: MlMap;
      try {
        m = new maplibregl.Map({
          container: el.current,
          attributionControl: false,
          bounds: US_BOUNDS,
          fitBoundsOptions: { padding: usPadding() },
          pitch: topDown ? 0 : 18,
          maxPitch: 70,
          style: {
            version: 8,
            sources: {
              land: { type: "geojson", data: geo.land }, mask: { type: "geojson", data: geo.mask }, counties: { type: "geojson", data: geo.counties },
              insets: { type: "geojson", data: insetFrames }, areas: { type: "geojson", data: EMPTY }, cols: { type: "geojson", data: EMPTY }, natcols: { type: "geojson", data: EMPTY },
            },
            layers: [
              { id: "water", type: "background", paint: { "background-color": c.water } },
              { id: "land", type: "fill", source: "land", paint: { "fill-color": c.land } },
              { id: "mask", type: "fill", source: "mask", paint: { "fill-color": c.water } },
              { id: "land-dim", type: "fill", source: "land", filter: ["!=", ["get", "abbr"], ""], paint: { "fill-color": c.veil, "fill-opacity": 0, "fill-opacity-transition": { duration: 800 } } },
              { id: "area-tint", type: "fill", source: "areas", paint: { "fill-color": ["case", ["==", ["get", "reached"], 0], c.notReached, c.tint], "fill-opacity": 0 } },
              { id: "county-lines", type: "line", source: "counties", paint: { "line-color": c.countyLine, "line-width": 1, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
              { id: "area-lines", type: "line", source: "areas", paint: { "line-color": c.countyLine, "line-width": 0.8, "line-opacity": 0, "line-opacity-transition": { duration: 400 } } },
              { id: "state-lines", type: "line", source: "land", paint: { "line-color": c.stateLine, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 1.1, 7, 2.2], "line-opacity": 0.95 } },
              { id: "inset-frames", type: "line", source: "insets", paint: { "line-color": c.insetFrame, "line-width": 1, "line-dasharray": [3, 2], "line-opacity": 0.8, "line-opacity-transition": { duration: 500 } } },
              { id: "focus-glow", type: "line", source: "land", filter: ["==", ["get", "abbr"], ""], paint: { "line-color": c.focus, "line-width": 10, "line-blur": 8, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
              { id: "focus-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], ""], paint: { "line-color": c.focus, "line-width": 2.6, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
              { id: "area-hit", type: "fill", source: "areas", paint: { "fill-color": c.tint, "fill-opacity": 0 } },
              { id: "nat-tint", type: "fill", source: "land", layout: { visibility: "none" }, paint: { "fill-color": c.baseline, "fill-opacity": 0 } },
              { id: "natcols", type: "fill-extrusion", source: "natcols", paint: { "fill-extrusion-color": c.baseline, "fill-extrusion-height": ["get", "h"], "fill-extrusion-opacity": 0.92, "fill-extrusion-opacity-transition": { duration: 500 }, "fill-extrusion-vertical-gradient": true } },
              { id: "cols", type: "fill-extrusion", source: "cols", paint: { "fill-extrusion-color": ["get", "color"], "fill-extrusion-height": 0, "fill-extrusion-height-transition": { duration: 0 }, "fill-extrusion-opacity": 0.96, "fill-extrusion-vertical-gradient": true } },
            ],
          } as never,
        });
      } catch (e) {
        setFlat(`The 3D map could not start in this browser (${e instanceof Error ? e.message : String(e)}), so the flat map is shown.`);
        return;
      }
      timer = window.setTimeout(() => { if (!dead && !map.current) setFlat("The 3D map did not start in time, so the flat map is shown."); }, START_TIMEOUT_MS);
      m.on("load", () => {
        if (dead) return;
        window.clearTimeout(timer);
        // Reduced motion: no map transitions either (the sequence already jumps to its final state).
        if (reduced()) for (const l of m.getStyle().layers) for (const k of Object.keys((l as { paint?: object }).paint ?? {})) if (k.endsWith("-transition")) m.setPaintProperty(l.id, k as never, { duration: 0, delay: 0 } as never);
        labelCanvas(m);
        map.current = m; setMapReady(true);
        performance.mark("glassbox-map-ready"); // for the first-paint measurement (D-437); nothing is sent anywhere
      });
      m.on("webglcontextlost", () => { if (!dead) setFlat("The browser stopped the 3D map (its WebGL context was lost), so the flat map is shown."); });
      // Other map errors (a terrain image that does not load) leave the map drawing; WebGL failures switch to the flat map.
      m.on("error", (e) => { const msg = String((e as unknown as { error?: Error }).error?.message ?? ""); if (/webgl/i.test(msg) && !dead) setFlat("The 3D map could not draw in this browser, so the flat map is shown."); });
      const stopDrift = () => { if (drift.current !== null) { cancelAnimationFrame(drift.current); drift.current = null; } };
      m.on("dragstart", stopDrift);
      m.on("wheel", stopDrift);
      m.on("touchstart", stopDrift);
    }).catch((e: unknown) => setFlat(`The 3D map's code could not be loaded (${String(e)}), so the flat map is shown.`));
    return () => {
      dead = true;
      window.clearTimeout(timer);
      if (drift.current !== null) cancelAnimationFrame(drift.current);
      map.current?.remove();
      map.current = null;
      setMapReady(false);
    };
  }, [geo, terrain, flat]);

  // Terrain images: the national pair once the map has started, Pennsylvania's the first time it is chosen (styling
  // only, about 1.8 MB and 2.9 MB, never in the way of the first paint or the map's start).
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m || !terrain) return;
    const c = heroMapColors();
    for (const name of ["us", ...(sel === "PA" ? ["pa"] : [])]) {
      const v = terrain.views[name];
      if (!v || m.getSource(`${name}-landcover`)) continue;
      for (const kind of ["landcover", "relief"] as const) {
        m.addSource(`${name}-${kind}`, { type: "image", url: `${BASE}hero/terrain/${v[kind].file}`, coordinates: v.corners as never });
        m.addLayer({ id: `${name}-${kind}`, type: "raster", source: `${name}-${kind}`, paint: rasterPaint(kind, c.terrainDim) as never }, "mask");
      }
    }
  }, [mapReady, sel, terrain]);

  // The map fills the window below the site menu, whatever the menu's height.
  useEffect(() => {
    const nav = document.querySelector<HTMLElement>(".site-nav");
    const root = document.documentElement;
    if (!nav) return;
    const set = () => root.style.setProperty("--hero-nav-offset", `${Math.ceil(nav.getBoundingClientRect().height)}px`);
    set();
    const ro = new ResizeObserver(set);
    ro.observe(nav);
    return () => ro.disconnect();
  }, []);

  // Top down: straight down, columns hidden and areas shaded by the same figure (no angle to distort heights).
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    m.setLayoutProperty("nat-tint", "visibility", topDown && (!shown.current.sel || shown.current.sel === "US") ? "visible" : "none");
    for (const l of ["cols", "natcols"]) m.setLayoutProperty(l, "visibility", topDown ? "none" : l === "natcols" && shown.current.sel && shown.current.sel !== "US" ? "none" : "visible");
    m.setPaintProperty("area-tint", "fill-opacity", ["*", shown.current.colsUp ? 1 : 0, ["+", 0.04, ["*", topDown ? 0.7 : 0.22, ["get", "t"]]]] as never);
    if (reduced()) m.jumpTo({ pitch: topDown ? 0 : 50, bearing: topDown ? 0 : m.getBearing() });
    else m.easeTo({ pitch: topDown ? 0 : (shown.current.sel === "US" ? 18 : 50), bearing: topDown ? 0 : m.getBearing(), duration: 600 });
    if (topDown) stopDrift();
  }, [topDown, mapReady]); // eslint-disable-line react-hooks/exhaustive-deps

  // National columns: every state's current-law five-year baseline.
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const max = Math.max(1, ...rows.map((b) => b.p50));
    const feats = rows.flatMap((b) => {
      const p = statePoints.get(b.abbr);
      return p ? [{ type: "Feature" as const, properties: { abbr: b.abbr, h: (b.p50 / max) * TALLEST_M.national }, geometry: { type: "Polygon" as const, coordinates: [columnFootprint(p.lon, p.lat, 32)] } }] : [];
    });
    (m.getSource("natcols") as GeoJSONSource).setData({ type: "FeatureCollection", features: feats });
    // the same figures as shades, for the top-down view (linear, darkest = the largest median)
    m.setPaintProperty("nat-tint", "fill-opacity", ["match", ["get", "abbr"], ...rows.flatMap((b) => [b.abbr, 0.08 + 0.72 * (b.p50 / max)]), 0] as never);
  }, [mapReady, rows, statePoints]);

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

  const flyTo = useCallback((g: number, bounds: Bounds, pitch: number, bearing: number, padding: { top: number; bottom: number; left: number; right: number }) => new Promise<boolean>((resolve) => {
    const m = map.current!;
    const cam = m.cameraForBounds(bounds, { padding, pitch, bearing });
    if (!cam) { resolve(true); return; }
    if (reduced()) { m.jumpTo({ ...cam, pitch, bearing }); resolve(true); return; }
    m.once("moveend", () => resolve(gen.current === g));
    m.flyTo({ ...cam, pitch, bearing, duration: T.fly, easing: easeInOut, essential: false, curve: 1.2 });
  }), []);

  const key = choice ? `${sel}|${choice.id}|${econ}|${level}` : null;
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m || !hero) return;
    if (sel !== "US" && pages && (!answers || districts?.abbr !== sel)) return; // wait for the state's answers and districts
    const g = ++gen.current;
    const c = heroMapColors();
    const prev = shown.current;
    void (async () => {
      setTip(null);
      setStatus(null);
      const lower = async () => {
        if (!prev.colsUp && !shown.current.colsUp) return true;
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
        m.setLayoutProperty("natcols", "visibility", topDown ? "none" : "visible");
        m.setLayoutProperty("nat-tint", "visibility", topDown ? "visible" : "none");
        m.setPaintProperty("natcols", "fill-extrusion-opacity", 0.92);
        if (prev.sel && prev.sel !== "US") { stopDrift(); if (!(await flyTo(g, US_BOUNDS, topDown ? 0 : 18, 0, usPadding()))) return; }
        shown.current = { sel: "US", key: null, colsUp: false };
        startDrift();
        return;
      }
      // A state
      stopDrift();
      if (prev.sel !== sel) {
        if (!(await lower())) return;
        (m.getSource("cols") as GeoJSONSource).setData(EMPTY);
        (m.getSource("areas") as GeoJSONSource).setData(EMPTY);
        setStatus(`Focusing on ${row?.name ?? sel}`);
        m.setLayoutProperty("nat-tint", "visibility", "none");
        m.setFilter("land-dim", ["!=", ["get", "abbr"], sel]);
        m.setFilter("focus-line", ["==", ["get", "abbr"], sel]);
        m.setFilter("focus-glow", ["==", ["get", "abbr"], sel]);
        m.setPaintProperty("natcols", "fill-extrusion-opacity", 0);
        m.setPaintProperty("inset-frames", "line-opacity", 0);
        m.setPaintProperty("land-dim", "fill-opacity", 0.5);
        m.setPaintProperty("focus-line", "line-opacity", 1);
        m.setPaintProperty("focus-glow", "line-opacity", 0.55);
        m.setPaintProperty("county-lines", "line-opacity", sel === "PA" ? 0.9 : 0);
        const b = stateBounds.get(sel);
        const ok = b ? await flyTo(g, b, topDown ? 0 : 50, topDown ? 0 : -6, statePadding()) : true;
        setStatus(null);
        if (!ok) return;
        m.setLayoutProperty("natcols", "visibility", "none");
        shown.current = { sel, key: null, colsUp: false };
      }
      if (shown.current.key === key && (shown.current.colsUp || !drawable)) { setPanelShown(true); return; }
      if (!(await lower())) return;
      if (!choice) { shown.current = { sel, key: null, colsUp: false }; setPanelShown(true); (m.getSource("cols") as GeoJSONSource).setData(EMPTY); m.setPaintProperty("area-lines", "line-opacity", 0); return; }
      const set = areas;
      const max = sets?.max[level] || 1;
      const color = housingType(choice) === "middle" ? c.middle : c.accessory;
      const fc = areaGeo[level];
      (m.getSource("areas") as GeoJSONSource).setData({
        type: "FeatureCollection",
        features: fc.features.map((f) => {
          const fig = set?.figures.get(String(f.properties.id));
          return { ...f, properties: { ...f.properties, t: fig?.q ? Math.min(1, fig.q.p50 / max) : 0, has: fig ? 1 : 0, reached: fig && !fig.reached ? 0 : 1 } };
        }),
      });
      m.setFilter("area-tint", ["==", ["get", "has"], 1]);
      m.setPaintProperty("area-lines", "line-opacity", level === "counties" ? 0 : 0.75);
      if (sel === "PA") m.setPaintProperty("county-lines", "line-opacity", level === "counties" ? 0.95 : 0.55);
      (m.getSource("cols") as GeoJSONSource).setData(columnFeatures(set, points[level], TALLEST_M[level] / max, color, COLUMN_RADIUS_KM[level]));
      m.setPaintProperty("cols", "fill-extrusion-height", heightExpr(0) as never);
      // columns count as up only once they have finished rising, so an interrupted rise is run again
      shown.current = { sel, key: null, colsUp: true };
      if (set && set.figures.size > 0) {
        setStatus(`Raising added homes by ${levelLabel.one}`);
        if (!(await tween(T.tint, g, (p) => m.setPaintProperty("area-tint", "fill-opacity", ["*", p, ["+", 0.04, ["*", topDown ? 0.7 : 0.22, ["get", "t"]]]] as never)))) return;
        if (!(await tween(T.rise, g, (p) => m.setPaintProperty("cols", "fill-extrusion-height", heightExpr(p) as never)))) return;
        setStatus(null);
      }
      shown.current = { sel, key, colsUp: !!set && set.figures.size > 0 };
      setPanelShown(true);
    })();
  }, [mapReady, hero, answers, districts, pages, sets, areas, sel, key, choice, level, areaGeo, points, stateBounds, tween, flyTo, startDrift, levelLabel.one, row?.name, drawable]);

  // ---------------------------------------------------------------- hover and tap
  function areaTip(id: string, x: number, y: number): Tip {
    const fig = areas?.figures.get(id);
    const name = fig?.name ?? String(areaGeo[level].features.find((f) => String(f.properties.id) === id)?.properties.name ?? id);
    if (!choice) return { x, y, title: name, lines: [] };
    if (!fig) return { x, y, title: name, lines: [`No ${levelLabel.one} figure for ${choiceName(choice)} in the committed outputs`] };
    if (!fig.q) return { x, y, title: name, lines: [`Not reached by ${choiceName(choice)}: 0 homes`] };
    return { x, y, title: name, lines: [`Median ${formatCount(fig.q.p50)} added homes`, `80% range ${formatCount(fig.q.p10)} to ${formatCount(fig.q.p90)}`] };
  }
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const stateTip = (abbr: string, x: number, y: number): Tip => {
      const b = rows.find((r) => r.abbr === abbr);
      return b ? { x, y, title: b.name, lines: [`Current law, ${years}: median ${formatCount(b.p50)} homes`, `80% range ${formatCount(b.p10)} to ${formatCount(b.p90)}`, "Tap or click to fly in"] } : null;
    };
    const hit = (e: MapMouseEvent) => {
      const inState = shown.current.sel && shown.current.sel !== "US";
      const fs = m.queryRenderedFeatures(e.point, { layers: inState ? ["cols", "area-hit", "land"] : ["natcols", "land"] });
      return fs[0] ?? null;
    };
    const describe = (e: MapMouseEvent): Tip => {
      const f = hit(e);
      if (!f) return null;
      const props = f.properties as Record<string, unknown>;
      if (f.layer.id === "natcols" || f.layer.id === "land") {
        const abbr = String(props.abbr);
        return abbr === shown.current.sel ? null : stateTip(abbr, e.point.x, e.point.y);
      }
      return areaTip(String(props.id), e.point.x, e.point.y);
    };
    const move = (e: MapMouseEvent) => { const t = describe(e); m.getCanvas().style.cursor = t ? "pointer" : ""; setTip((old) => (old?.pinned ? old : t)); };
    const click = (e: MapMouseEvent) => {
      const f = hit(e);
      const abbr = f && (f.layer.id === "natcols" || f.layer.id === "land") ? String((f.properties as GProps).abbr) : null;
      // a tap on another state chooses it; a tap on an area pins its reading
      if (abbr && abbr !== shown.current.sel) { choose(abbr); return; }
      const id = f && (f.layer.id === "cols" || f.layer.id === "area-hit") ? String((f.properties as GProps).id) : null;
      setTip(null);
      setPicked(id);
    };
    const leave = () => setTip((old) => (old?.pinned ? old : null));
    m.on("mousemove", move);
    m.on("click", click);
    m.on("mouseout", leave);
    return () => { m.off("mousemove", move); m.off("click", click); m.off("mouseout", leave); };
  });

  const choose = (abbr: string) => { setSel(abbr); setChoiceId(null); setTip(null); setPicked(null); };
  const pickArea = (id: string) => {
    const m = map.current;
    const p = points[level].get(id);
    if (!m || !p) return;
    const z = level === "counties" ? 8.4 : level === "senate" ? 8.8 : 9.8;
    const go = () => { setPicked(id); };
    if (reduced()) { m.jumpTo({ center: [p.lon, p.lat], zoom: z }); go(); return; }
    m.once("moveend", go);
    m.flyTo({ center: [p.lon, p.lat], zoom: z, duration: 900, easing: easeInOut, offset: [wide() ? -panelRight() / 2 : 0, 0] });
  };
  const pickedFromUrl = useRef(readParam("area"));
  useEffect(() => {
    const id = pickedFromUrl.current;
    if (!id || !panelShown || !points[level].has(id)) return;
    pickedFromUrl.current = null;
    pickArea(id);
  });
  useEffect(() => {
    if (!deepLink.current || !panelShown || !answer) return;
    deepLink.current = false;
    if (wide()) return; // on a wide screen the card is already beside the map, in view
    document.querySelector(".hero-stage .hero-panel")?.scrollIntoView({ block: "start", behavior: reduced() ? "auto" : "smooth" });
  }, [panelShown, answer]);
  const findNames = areaGeo[level].features.map((f) => ({ id: String(f.properties.id), name: String(f.properties.name) })).sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));

  // ---------------------------------------------------------------- render
  const usScale = topDown ? `Shade = the state's median homes under current law. Linear; the darkest state has ${formatCount(Math.max(0, ...rows.map((b) => b.p50)))} homes.` : scaleText(Math.max(0, ...rows.map((b) => b.p50)), "the state's median homes under current law");
  const drawnMax = areas ? Math.max(0, ...[...areas.figures.values()].map((f) => f.q?.p50 ?? 0)) : 0;
  const scale = choice && sets && drawable && drawnMax > 0 && topDown ? `Shade = median added homes per ${levelLabel.one}. Linear, the same for every bill and reform here (the darkest any of them shades is ${formatCount(sets.max[level])} homes); the largest shown now is ${formatCount(drawnMax)} homes.`
    : choice && sets && drawable && drawnMax > 0 ? sharedScaleText(sets.max[level], drawnMax, `median added homes per ${levelLabel.one}`) : null;
  const withPages = rows.filter((r) => r.abbr !== "DC" && hasPages(r.abbr));
  const pathOnly = rows.filter((r) => !hasPages(r.abbr));
  const nameOf = (r: NationalRow) => (r.abbr === "DC" ? "District of Columbia" : r.name);
  const stateName = row ? nameOf(row) : "";
  const pickerNote = sel === "US" ? "Choose a state first" : pages ? null : `No bill or reform results for ${stateName}`;
  const card = (
    <section className="hero-prompt hero-card" data-shown={flat ? true : !(panelShown && answer) && !status} aria-labelledby="hero-card-title">
      <h2 className="hero-kicker" id="hero-card-title">{sel === "US" ? "Start with a state" : stateName}</h2>
      {sel === "US" && <>
        <p className="hero-prompt-text">Choose a state and a bill to see how many homes it would likely add, and where.</p>
        <p className="hero-prompt-note"><span className="hero-swatch hero-swatch-baseline hero-swatch-inline" aria-hidden="true" />{topDown ? "Each state is shaded by its" : "Each column is a state's"} current-law path: the median number of homes likely to be permitted over five years ({years}) with no reform, from its published run at model version {FREEZE.tag}. {usScale}</p>
        <p className="hero-prompt-note">Tap or click a state on the map, or use the State list. <a href={`${BASE}national/`}>Every state's figures in a table</a>.</p>
      </>}
      {row && sel !== "US" && <StateReading row={row} years={years} />}
      {row && sel !== "US" && pages && !choice && <p className="hero-prompt-text hero-prompt-next">Choose a bill or reform to see what it would add{answers ? ` (${answers.choices.filter((c) => c.kind === "bill").length ? "bills and the contest's benchmark reforms" : "the contest's benchmark reforms"})` : ""}.</p>}
      {row && sel !== "US" && !pages && <p className="hero-prompt-note">Bill and reform results are on this site for {withPages.map((r) => r.name).join(", ").replace(/, ([^,]*)$/, " and $1")}. For {stateName}, this is its current-law path; Full result opens it on the national map.</p>}
      {loadError && <p className="hero-prompt-note" role="alert">Some of the map's files could not be read ({loadError}).</p>}
    </section>
  );
  return (
    <div className="hero" data-mode={flat ? "flat" : "3d"}>
      <h1 className="visually-hidden">Glassbox Housing: what a housing bill would likely add, by state and district</h1>
      <div className="hero-topbar hero-card" id="hero-controls" role="group" aria-label="Choose a state, a bill or reform, and an economy">
        <span className="hero-brand"><span className="hero-logo" aria-hidden="true" /><span className="hero-tagline">{TAGLINE}</span></span>
        <label className="hero-field hero-field-state">
          <span className="hero-field-label">State</span>
          <select className="hero-select" value={sel} onChange={(e) => choose(e.target.value)} disabled={!hero}>
            <option value="US">United States</option>
            <optgroup label="With bill and reform results">
              {withPages.map((r) => <option key={r.abbr} value={r.abbr}>{nameOf(r)}</option>)}
            </optgroup>
            <optgroup label="Current-law path only">
              {pathOnly.map((r) => <option key={r.abbr} value={r.abbr}>{nameOf(r)}</option>)}
            </optgroup>
          </select>
        </label>
        <label className="hero-field hero-field-bill">
          <span className="hero-field-label">Bill or reform</span>
          <select className={`hero-select${choice ? " hero-select-active" : ""}`} value={choice?.id ?? ""} disabled={!answers}
            onChange={(e) => setChoiceId(e.target.value || null)} aria-describedby={pickerNote ? "hero-bill-note" : undefined}>
            <option value="">{answers ? "Choose a bill or reform" : pickerNote ?? "Loading"}</option>
            {choices.some((c) => c.kind === "bill") && <optgroup label="Bills">
              {choices.filter((c) => c.kind === "bill").map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </optgroup>}
            <optgroup label="Benchmark reforms">
              {choices.filter((c) => c.kind !== "bill").map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </optgroup>
          </select>
          {pickerNote && <span className="visually-hidden" id="hero-bill-note">{pickerNote}.</span>}
        </label>
        <label className="hero-field hero-field-economy">
          <span className="hero-field-label">Economy</span>
          <select className="hero-select" value={econ} onChange={(e) => setEconomy(e.target.value as Economy)}>
            {ECONOMIES.map((e) => <option key={e} value={e} disabled={!!choice && !choice.conditions[e]}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <a className="hero-btn hero-btn-primary" href={full.href} aria-describedby="hero-full-note">Full result</a>
        <span className="visually-hidden" id="hero-full-note">{full.note}</span>
      </div>

      {flat ? (
        <div className="hero-flat">
          <p className="hero-flat-note" role="status">{flat}</p>
          <div className="hero-flat-cards">
            {card}
            {choice?.not_available && <p className="hero-flat-note" role="status" data-not-available="figure">{choiceName(choice)}: {choice.not_available}</p>}
            <HeroPanel answer={answer} shown={!!answer} onHow={() => setHow(true)} onFind={null} findLabel="" ctx={ctx} coverage={coverageLine(scorecard)} />
          </div>
          <div className="hero-flat-map">
            <NationalMap key={sel} />
          </div>
        </div>
      ) : (
        <div className="hero-stage" data-first={readParam("bill") ? "answer" : "map"}>
          <div ref={el} className="hero-map" role="group"
            aria-label={sel === "US" ? "Map of the United States with a column for each state's current-law five-year path." : `Map of ${stateName}${choice && drawable ? ` ${levelLabel.label.toLowerCase()} with columns for the median added homes under ${choiceName(choice)}. Find a district lists every area with its figure` : ""}.`} />
          {!mapReady && <p className="hero-loading" aria-hidden="true">Loading the map</p>}
          {tip && (
            <div ref={placeTip(tip)} className={`hero-tip${tip.pinned ? " hero-tip-pinned" : ""}`} role={tip.pinned ? "status" : undefined} aria-hidden={tip.pinned ? undefined : true}>
              <strong>{tip.title}</strong>
              {tip.lines.map((l) => <span key={l}>{l}<br /></span>)}
              {tip.pinned && <button type="button" className="hero-tip-close" onClick={() => setTip(null)} aria-label={`Close the reading for ${tip.title}`}>Close</button>}
            </div>
          )}
          {card}
          <div className="hero-status" data-shown={!!status} aria-live="polite">{status ?? ""}</div>
          {choice?.not_available && <p className="hero-flat-note" role="status" data-not-available="figure">{choiceName(choice)}: {choice.not_available}</p>}
          <HeroPanel answer={answer} shown={panelShown} onHow={() => setHow(true)} onFind={drawable ? () => setFind(true) : null} findLabel={`Find a ${levelLabel.one}`} ctx={ctx} coverage={coverageLine(scorecard)} />
          {sel !== "US" && (choice || levels.length > 0) && <div className="hero-dock">
            {picked && choice && pickedName && (
              <section className="hero-area hero-card" aria-labelledby="hero-area-title" aria-live="polite">
                <p className="hero-kicker">{levelLabel.label.replace(/s$/, "")} · {choiceName(choice)}</p>
                <h2 id="hero-area-title">{pickedName}</h2>
                {!pickedFig && <p>No {levelLabel.one} figure for {choiceName(choice)} in the committed outputs.</p>}
                {pickedFig && !pickedFig.q && <p className="hero-area-figure">Not reached by {choiceName(choice)}: <strong>0 homes</strong>.</p>}
                {pickedFig?.q && <p className="hero-area-figure">About <strong>{formatCount(pickedFig.q.p50)} added homes</strong> over five years, between {formatCount(pickedFig.q.p10)} and {formatCount(pickedFig.q.p90)} (80% range){econ !== "typical" ? `, under a ${econ} economy` : ""}.</p>}
                {pickedFig?.q && <RangeGraphic a={{ q: pickedFig.q, mid: null }} />}
              {pickedFig?.byType?.map((t) => <p key={t.label}>{t.label}: median {formatCount(t.q.p50)}, 80% range {formatCount(t.q.p10)} to {formatCount(t.q.p90)}.</p>)}
              {level !== "counties" && <DistrictMembers f={membersRec === "failed" ? null : membersRec} failed={membersRec === "failed"} chamber={level} districtId={picked} districtName={pickedName} heading={level === "house" ? "Represented in the House by" : "Represented in the Senate by"} />}
                {pickedFig && !pickedFig.q && choice.reach_note && <p className="hero-area-src">{plain(choice.reach_note)}</p>}
              {level !== "counties" && pickedFig?.q && <p className="hero-area-src">District figures share each county's homes out to its districts by population, as if the counties move together: exact for medians in that case, wider than the true range otherwise.</p>}
                {areas?.source && <p className="hero-area-src">From {areas.source}{pickedFig?.pointer ? `; row ${pickedFig.pointer}` : ""}.</p>}
                <p className="hero-area-src">The card on the right stays statewide ({stateName}); the figures above are for {pickedName}.</p>
              {ctx && <details className="hero-more"><summary>Five lenses for {pickedName}</summary><Lenses state={sel} scope={{ kind: level === "counties" ? "county" : level, id: picked, name: pickedName }} choice={choice} /></details>}
              {ctx && <Budgets state={sel} stateName={stateName} scope={{ kind: level === "counties" ? "county" : level, id: picked, name: pickedName }} choice={choice} economy={econ} />}
              <div className="hero-area-actions">
                  <button type="button" className="hero-btn hero-btn-cobalt" onClick={() => setHow(true)}>How was this made?</button>
                  <button type="button" className="hero-btn hero-btn-ghost" onClick={() => setPicked(null)}>Close</button>
                </div>
              </section>
            )}
            <ViewToggle topDown={topDown} onChange={setTopDown} />
            {levels.length > 1 && <div className="hero-toggle hero-card" role="group" aria-label="Areas">
              {LEVELS.filter((l) => levels.includes(l.id)).map((l) => (
                <button key={l.id} type="button" aria-pressed={level === l.id} disabled={!!choice && withFigures.length > 0 && !withFigures.includes(l.id)} onClick={() => { setLevel(l.id); setPicked(null); }}>{l.label}</button>
              ))}
            </div>}
            <div className="hero-legend hero-card">
              <p className="hero-legend-title">{choice && drawable ? "Added homes by type" : "Areas"}</p>
              <ul>
                {htype && drawable && <li><span className={`hero-swatch hero-swatch-${htype}`} aria-hidden="true" />{HOUSING_TYPE_LABEL[htype]}</li>}
                {choice && drawable && !htype && <li><span className="hero-swatch hero-swatch-accessory" aria-hidden="true" />Added homes</li>}
                {!choice && <li>Choose a bill or reform to raise the columns.</li>}
              </ul>
              {levelWhy && <p className="hero-legend-why">{levelWhy}</p>}
              {scale && <p className="hero-legend-note">{scale}</p>}
              {areaNote && <p className="hero-legend-note">{areaNote}</p>}
              {missingLevels.map((g) => <p key={g} className="hero-legend-note">{g.replace(/; the statewide answer is shown.*$/, ".")}</p>)}
            </div>
          </div>}
          {sel === "US" && <div className="hero-dock hero-dock-us"><ViewToggle topDown={topDown} onChange={setTopDown} /></div>}
          {sel === "US" && <p className="hero-inset-note">Alaska and Hawaii are drawn in the lower left, not to scale or position.</p>}
        </div>
      )}

      <HowDialog open={how} onClose={() => setHow(false)} answers={answers} choice={choice} economy={econ} areas={areas} fullHref={full.href} />
      <FindDialog open={find} onClose={() => setFind(false)} areas={areas} names={findNames} onPick={pickArea} levelLabel={`${levelLabel.label} of ${stateName}`} title={`Find a ${levelLabel.one}`} />
    </div>
  );
}

/** Raster paint for a terrain image: land cover in full, relief over it; dimmed in dark mode (tokens: --hero-terrain-dim). */
function rasterPaint(kind: "landcover" | "relief", dim: string): Record<string, unknown> {
  const max = Math.max(0.2, Math.min(1, Number.parseFloat(dim) || 1));
  return kind === "relief"
    ? { "raster-opacity": 0.42, "raster-fade-duration": 0, "raster-resampling": "linear", "raster-brightness-max": max }
    : { "raster-opacity": 1, "raster-fade-duration": 0, "raster-resampling": "linear", "raster-brightness-max": max };
}
const panelRight = () => (wide() ? Math.min(560, window.innerWidth * 0.36) + 60 : 20);
const usPadding = () => (wide() ? { top: 130, bottom: 40, left: 40, right: Math.min(560, window.innerWidth * 0.36) + 40 } : { top: 20, bottom: 20, left: 10, right: 10 });
const statePadding = () => (wide() ? { top: 150, bottom: 90, left: 160, right: panelRight() } : { top: 30, bottom: 30, left: 20, right: 20 });

/** 3D or top down: the same figures; top down has no angle, so heights are not foreshortened and nothing overlaps. */
function ViewToggle({ topDown, onChange }: { topDown: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="hero-toggle hero-card" role="group" aria-label="View">
      <button type="button" aria-pressed={!topDown} onClick={() => onChange(false)}>3D columns</button>
      <button type="button" aria-pressed={topDown} onClick={() => onChange(true)}>Top down, shaded</button>
    </div>
  );
}
