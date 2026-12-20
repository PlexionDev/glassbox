import { StateOptions, CompactState } from "../StateOptions.tsx";
import { localTypes } from "../../../lib/stateMenu.ts";
/**
 * The home page (/; the 3D map intro of D-437, home again by the front lane's D-4xx): a light MapLibre map with a smooth
 * heat-topo surface.
 *
 * What: a white control card (State, Bill or reform, Economy, Full result, and bill text) over a
 *       gently pitched map (no basemap, no tile server: Census boundaries from app/public/hero). With no state in the
 *       address the map opens on the United States with Pennsylvania already in the State menu, holds for two seconds
 *       and flies into Pennsylvania; touching any control first stops that. A state or bill in the address opens
 *       there at once. The surface's height and colour show every state's current-law path per square mile on the
 *       national view, and in a state the chosen bill or reform's added homes in each county or district, never per
 *       square mile and never above an area's own figure (D-519; heatSurface.ts). No single tower stands for an area, so nothing looks more exact
 *       than the ranges it comes from; each area's median and range are in its reading. Pointing at an area outlines
 *       it and names it (state, county, House or Senate district with its member); a tap or click opens its reading.
 *       "Full result" opens the workspace with the state, policy and economy in its address (the guided answer, or
 *       the national map, where the workspace does not cover the choice or state).
 * Every value can be read without hovering: the card gives the chosen state's reading and the answer, a tap or click
 *       pins an area's reading, and "Find a district" lists every area's figure for the keyboard and screen readers.
 * Reduced motion: no drift, flights or rising surface; every change jumps to its final frame (the two-second hold stays).
 * No WebGL (missing, refused, or lost while running): the flat national map (/national/, D-433) is drawn in its place,
 *       automatically, with the same controls and answer card; ?flat=1 asks for it directly.
 * Why:  the front door answers "what would this bill add, and where" in two choices, with every figure read from the
 *       committed outputs (lib/hero.ts reads them; nothing is computed or invented here; the surface shows no number).
 * Inputs: bundles/hero.json (baselines and Pennsylvania county figures copied from the committed run files),
 *       bundles/<state>/answers.json and districts/ (lib/answers.ts, lib/loader.ts), hero/geo.json (Census 1:500,000
 *       boundaries), bundles/members/<state>.json (district members).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { GeoJSONSource, Map as MlMap, MapMouseEvent, RasterDEMTileSource } from "maplibre-gl";
import { ECONOMIES, ECONOMY_LABEL, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import type { WorkspaceFile } from "../../../lib/workspace.ts";
import { uncertainReachText } from "../../../lib/scope.ts";
import type { Bundle } from "../../../lib/contract.ts";
import { fetchReader, loadBundle } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import { RANGE_CHANCE } from "../../../lib/knownFacts.ts";
import { STATES_WITH_PAGES, nationalRows, runWords, yearsWords, type NationalRow } from "../../../lib/national.ts";
import {
  LEVELS, areaSet, coverageLine, type ScorecardLike, plain, choiceName, fullResult, heroAnswer, labelPoint, levelsFor,
  type AreaSet, type HeroBundle, type Level,
} from "../../../lib/hero.ts";
import { membersFor } from "../../../lib/members.ts";
import { DISTRICT_CAVEAT, DISTRICT_SPLIT_LINE, showDistrictCaveat } from "../../../lib/select.ts";
import { heroMapColors } from "../../theme/map-colors.ts";
import { useAnswers, useStateIndex } from "../useAnswers.ts";
import { fiscalFolderOf, statesWithPages } from "../../../lib/coverage.ts";
import { FISCAL_STATES } from "../../../lib/fiscal.ts";
import { readParam, stateQuery, writeParams } from "../url.ts";
import { NationalMap } from "../NationalMap.tsx";
import { MapGuide } from "./MapGuide.tsx";
import { HeroPanel, RangeGraphic, type PanelContext } from "./HeroPanel.tsx";
import { Budgets, Lenses } from "./HeroMore.tsx";
import { FindDialog, HowDialog, type FindPlaces } from "./HeroDialogs.tsx";
import { parseMunis, parsePlaces, type Muni, type StatePlaces } from "./findPlaces.ts";
import { ZeroReason } from "./ZeroReason.tsx";
import { PermitScope } from "../PermitScope.tsx";
import { ShareCard } from "../ShareCard.tsx";
import { ReporterQuestions } from "../ReporterQuestions.tsx";
import { diedLine, leadFirst } from "./rulings.ts";
import { leadChoice } from "../../../lib/resultLabels.ts";
import { backtests } from "../../../lib/displayFigures.ts";
import { useDisplayFigures, useLockedAdu } from "../workspace/RangeContext.tsx";
import { ResultLabel } from "../ResultLabel.tsx";
import { UploadAvailability, paUploadHref } from "../BillUpload.tsx";
import { FREEZE } from "../../../lib/freeze.ts";
import { DistrictMembers, StateMembers, useMembersRecord } from "../DistrictMembers.tsx";
import { labelCanvas } from "../mapA11y.ts";
import { HeaderLinks } from "../SiteHeader.tsx";
import { selectionLinks } from "../selectionLinks.ts";
import { fieldMax, heatField, heatGrid, heatSurface, nearZeroOff, putSurface, registerHeatProtocol, reliefColor, tileUrl, type HeatGrid } from "./heatSurface.ts";

const BASE = import.meta.env.BASE_URL;
export { TAGLINE } from "../tagline.ts";
import { NO_DISTRICTS, UNICAMERAL, levelTabLabel, loadStateMap, type StateLayers } from "./stateMap.ts";
const US_BOUNDS: [[number, number], [number, number]] = [[-124.8, 21.0], [-66.9, 49.4]];
/** Front lane (Paul, 2026-12-10: zooming far out showed tiny repeated copies of the country): the map cannot be
 *  panned away from North America, and the furthest zoom out is the whole country in the space the cards leave free. */
const MAX_BOUNDS: [[number, number], [number, number]] = [[-178, 2], [-18, 74]];
/** The state the home page opens on (Paul, 2026-12-10): shown in the State menu at once, flown to after the hold. */
const HOME_STATE = "PA";
const HOLD_MS = 2000;
/** Terrain exaggeration of the surface on the national view and in a state (heatSurface.ts: up to 30 km before it). */
const EXAGGERATION = { national: 3.2, state: 0.56 };
/** Camera pitch: gentle; on a phone less, so the whole state fits the short map box. */
const PITCH = { national: 30, state: 39, phone: 24 };
const T = { fly: 1700, lower: 320, rise: 900 };
/** If the map has not started this long after it was created, the flat map is drawn instead. */
const START_TIMEOUT_MS = 20_000;

// Minimal GeoJSON shapes (the app has no @types/geojson).
type GProps = Record<string, unknown>;
type GGeom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
type GFeature = { type: "Feature"; id?: number; properties: GProps; geometry: GGeom };
type GFC = { type: "FeatureCollection"; features: GFeature[] };
type Geo = { land: GFC; mask: GFC; counties: GFC; districts: { house: GFC; senate: GFC }; insets?: Record<string, { source_anchor: number[]; target: number[]; scale: number[] }> };
type Tip = { x: number; y: number; title: string; lines: string[]; pinned?: boolean } | null;
type Pt = { lon: number; lat: number; km2: number };
type Bounds = [[number, number], [number, number]];
type Pad = { top: number; bottom: number; left: number; right: number };
const EMPTY: GFC = { type: "FeatureCollection", features: [] };
const NONE = ["==", ["get", "id"], "\u0000"];

/** Positions the tooltip at the pointer (geometry only; its look is in hero.css). */
const placeTip = (t: { x: number; y: number }) => (node: HTMLDivElement | null) => { if (node) { node.style.left = `${t.x}px`; node.style.top = `${t.y}px`; } };
const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const wide = () => window.innerWidth > 900;
declare const __GLASSBOX_MAP_FILES__: string[];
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

/** The name an area is called by on the map: "Allegheny County", "House District 12", "Senate District 37". */
export function areaLabel(level: Level, name: string, id: string, abbr = ""): string {
  if (level === "counties") return name;
  if (UNICAMERAL.has(abbr)) return `Legislative District ${/^\d+$/.test(id) ? Number(id) : name.replace(/^.*?(\d+)\D*$/, "$1")}`;
  const n = name.replace(/^State\s+/i, "").replace(/\bdistrict\b/, "District");
  if (/district/i.test(n)) return n;
  return `${level === "house" ? "House" : "Senate"} District ${/^\d+$/.test(id) ? Number(id) : n}`;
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
      <p className="hero-reading">Under current law, about <strong>{formatCount(row.p50)} homes</strong> are likely to be permitted in {row.abbr === "DC" ? "the District of Columbia" : row.name} over five years ({years}), between {formatCount(row.p10)} and {formatCount(row.p90)} {RANGE_CHANCE}.</p>
      <p className="hero-source">From {row.path}, {runWords(row)}.</p>
    </>
  );
}

export function FrontDoor() {
  const [flat, setFlat] = useState<string | null>(flatAtStart);
  const [geo, setGeo] = useState<Geo | null>(null);
  const [hero, setHero] = useState<HeroBundle | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // a state in the address opens there; a bill alone opens in Pennsylvania; neither opens on the United States first
  const [sel, setSel] = useState<string>(() => { const s = readParam("state")?.toUpperCase(); return s && /^[A-Z]{2}$/.test(s) ? s : readParam("bill") ? HOME_STATE : "US"; });
  /** The two-second hold on the United States before the flight into Pennsylvania (no state or bill in the address). */
  const [holding, setHolding] = useState(() => !readParam("state") && !readParam("bill"));
  const holdTimer = useRef(0);
  const [choiceId, setChoiceId] = useState<string | null>(() => readParam("bill"));
  const [switchNote, setSwitchNote] = useState<string | null>(null);
  // judging panel ("put the answer first"): a first visit with nothing in the address lands in Pennsylvania with its
  // first bill chosen, so the card opens on one plain sentence for that bill with its range; any choice ends this
  const autoBill = useRef(!readParam("state") && !readParam("bill"));
  const [economy, setEconomy] = useState<Economy>(() => { const e = readParam("economy"); return e && (ECONOMIES as readonly string[]).includes(e) ? (e as Economy) : "typical"; });
  const [levelWanted, setLevel] = useState<Level>(() => { const l = readParam("level"); return l === "counties" || l === "senate" ? l : "house"; });
  const [districts, setDistricts] = useState<{ abbr: string; bundle: Bundle | null; workspace: WorkspaceFile | null } | null>(null);
  const [panelShown, setPanelShown] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [watch, setWatch] = useState<unknown>(null);
  // the state's bills file (bundles/<st>/bills.json): the documents lane's outcome for each bill (died at the session's end)
  const [billsFile, setBillsFile] = useState<{ abbr: string; data: unknown } | null>(null);
  const [tip, setTip] = useState<Tip>(null);
  const [how, setHow] = useState(false);
  const [find, setFind] = useState(false);
  /** The county or district whose reading is open (from a map tap or Find a district); kept in the address as area=. */
  const [picked, setPicked] = useState<string | null>(() => readParam("area"));
  const [mapReady, setMapReady] = useState(false);
  const [scorecard, setScorecard] = useState<ScorecardLike | null>(null);
  /** A shared link that names a bill opens with the answer card first (on a phone, above the map) and scrolled to. */
  const deepLink = useRef(!!readParam("bill"));
  // r7fix: a bill chosen in the Bill or reform list (the card then comes to the top on a phone)
  const billPicked = useRef(false);
  const el = useRef<HTMLDivElement>(null);
  // search lane (round 5: the header covered the first line of the answer card): the cards start under the header's
  // real height, which grows when its controls wrap onto a second row on a narrower screen
  const topbar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const bar = topbar.current, hero = bar?.closest<HTMLElement>(".hero");
    if (!bar || !hero || typeof ResizeObserver === "undefined") return;
    const set = () => hero.style.setProperty("--hero-top", `${Math.ceil(bar.offsetTop + bar.offsetHeight)}px`);
    const ro = new ResizeObserver(set);
    ro.observe(bar); set();
    return () => ro.disconnect();
  }, []);
  const map = useRef<MlMap | null>(null);
  const gen = useRef(0);
  /** What the map shows now: the state in focus, the surface drawn (its key) and whether it has risen. */
  const shown = useRef<{ sel: string | null; surface: string | null; up: boolean; areas: string | null }>({ sel: null, surface: null, up: false, areas: null });
  const drift = useRef<number | null>(null);
  const grids = useRef(new Map<string, { grid: HeatGrid; ids: string[]; scale?: number }>());

  /** Any control touched during the hold stops the flight into Pennsylvania. */
  const endHold = useCallback(() => { window.clearTimeout(holdTimer.current); setHolding(false); }, []);

  useEffect(() => {
    let live = true;
    fetchReader(`${BASE}bundles`).json("hero.json").then((h) => live && setHero(h as HeroBundle)).catch((e: unknown) => live && setLoadError(String(e)));
    fetchReader(`${BASE}bundles`).json("scorecard.json").then((x) => live && setScorecard(x as ScorecardLike)).catch(() => undefined);
    fetchReader(`${BASE}bundles`).json("bill_watch.json").then((x) => live && setWatch(x)).catch(() => undefined);
    if (flat && !readParam("area")) return () => { live = false; };
    loadMapCode().catch(() => undefined); // in parallel with the boundary file, not after it
    fetchReader(`${BASE}hero`).json("geo.json").then((g) => live && setGeo(g as Geo)).catch((e: unknown) => { if (live) { setLoadError(String(e)); setFlat("The 3D map's boundary file could not be read, so the flat map is shown."); } });
    return () => { live = false; };
  }, [flat]);

  // ---------------------------------------------------------------- the chosen state and its figures
  const { index: stateIndex } = useStateIndex();
  const rows = useMemo(() => (hero ? nationalRows(hero, stateIndex) : []), [hero, stateIndex]);
  const row = rows.find((r) => r.abbr === sel) ?? null;
  useEffect(() => { if (hero && sel !== "US" && !row) setSel("US"); }, [hero, sel, row]);
  // r7fix (senator, round 7: /?state=MT fell back to "Choose a state first" in silence): a state the site holds back
  // (bundles/index.json not_covered) gets its reason on the front page, the same reason the workspace and state pages give
  const [askedAbbr] = useState(() => readParam("state")?.toUpperCase() ?? null);
  const heldBack = sel === "US" ? stateIndex?.not_covered?.find((x) => x.abbr === askedAbbr) ?? null : null;
  const years = hero ? yearsWords(hero.forecast_years) : "";
  // the states with their own pages come from the site index (bundles/index.json); the fixed list only until it is read
  const pages = sel !== "US" && (stateIndex ? statesWithPages(stateIndex).includes(sel) : hasPages(sel));
  const { answers: answersRaw, error: answersError } = useAnswers(pages ? sel.toLowerCase() : null);
  const answers: AnswersFile | null = answersRaw && answersRaw.state_abbr === sel ? answersRaw : null;
  const choices: Choice[] = answers?.choices ?? [];
  const choice = choices.find((c) => c.id === choiceId) ?? null;
  const example = choices.find(c => c.id === (sel === "PA" ? "hb2186" : "adu") &&
    c.kind === (sel === "PA" ? "bill" : "reform") && !c.not_available && c.conditions[economy]?.five_year);
  const menu = leadFirst(choices);
  useEffect(() => {
    if (!pages || sel !== "PA" || billsFile?.abbr === sel) return;
    let live = true;
    fetchReader(`${BASE}bundles/${sel.toLowerCase()}`).json("bills.json").then((x) => live && setBillsFile({ abbr: sel, data: x })).catch(() => live && setBillsFile({ abbr: sel, data: null }));
    return () => { live = false; };
  }, [pages, sel, billsFile?.abbr]);
  const died = choice && choice.kind === "bill" ? diedLine(billsFile?.abbr === sel ? billsFile.data : null, watch, sel, choice.id) : null;
  useEffect(() => {
    if (!autoBill.current || sel !== HOME_STATE || !answers || choiceId) return;
    autoBill.current = false;
    // Paul's rulings (2026-12-10): the ADU bills lead
    const first = leadChoice(answers.choices) ?? answers.choices[0];
    if (first) setChoiceId(first.id);
  }, [sel, answers, choiceId]);
  const econ: Economy = choice && !choice.conditions[economy] ? "typical" : economy;

  useEffect(() => {
    if (!pages) return;
    let live = true;
    // Commit the two files together so a shared district never flashes a county result.
    const pa = sel === "PA" ? fetchReader(`${BASE}bundles/pa`).json("workspace.json").catch(() => null) : null;
    const local = NO_DISTRICTS.has(sel) ? null : loadDistricts(sel).catch(() => null);
    Promise.all([local, pa]).then(([bundle, workspace]) => {
      if (live) setDistricts({ abbr: sel, bundle, workspace: workspace as WorkspaceFile | null });
    });
    return () => { live = false; };
  }, [sel, pages]);
  const paResults = sel === "PA" && districts?.abbr === sel ? districts.workspace : null;
  const bundle = districts?.abbr === sel ? districts.bundle : null;
  // front lane: any other state's county and district shapes, from its own map file, loaded only when it is chosen
  const [stateMap, setStateMap] = useState<{ abbr: string; layers: StateLayers | null } | null>(null);
  useEffect(() => {
    if (!__GLASSBOX_MAP_FILES__.includes(sel) || NO_DISTRICTS.has(sel) || !geo) return;
    let live = true;
    // Alaska and Hawaii are moved into the national map's insets, as their outlines in hero/geo.json are
    void loadStateMap(sel, BASE, geo.insets).then((layers) => live && setStateMap({ abbr: sel, layers }));
    return () => { live = false; };
  }, [sel, geo]);
  const extra = stateMap?.abbr === sel ? stateMap.layers : null;
  // judging panel: Find a district by county or town name (Pennsylvania; other states below), read when Find first opens
  const [munis, setMunis] = useState<Muni[] | null>(null);
  useEffect(() => {
    if (!find || sel !== "PA" || munis) return;
    fetchReader(`${BASE}bundles/pa/funnel_geo`).json("index.json").then((x) => setMunis(parseMunis(x))).catch(() => setMunis([]));
  }, [find, sel, munis]);
  // search lane: every other state and DC, from its own places.json (counties, places and towns with their districts)
  const [statePlaces, setStatePlaces] = useState<{ abbr: string; places: StatePlaces } | null>(null);
  useEffect(() => {
    if (!find || sel === "PA" || sel === "US" || statePlaces?.abbr === sel) return;
    let live = true;
    fetchReader(`${BASE}bundles/${sel.toLowerCase()}`).json("places.json").then((x) => live && setStatePlaces({ abbr: sel, places: parsePlaces(x) }))
      .catch(() => live && setStatePlaces({ abbr: sel, places: parsePlaces(null) }));
    return () => { live = false; };
  }, [find, sel, statePlaces]);
  const otherPlaces = statePlaces?.abbr === sel && statePlaces.places.munis.length ? statePlaces.places : null;

  // view= (the old 3D or top-down toggle) is dropped from the address; old links with view=top open the one view
  useEffect(() => writeParams({
    state: sel === "US" ? null : sel, bill: choice ? choice.id : answers ? null : choiceId, economy: econ === "typical" ? null : econ,
    level: levelWanted === "house" ? null : levelWanted, area: picked, view: null,
  }), [sel, choice, answers, choiceId, econ, levelWanted, picked]);

  // ---------------------------------------------------------------- geometry: one label point per area, per level
  const areaGeo = useMemo(() => {
    const out: Record<Level, GFC> = { counties: { ...EMPTY }, house: { ...EMPTY }, senate: { ...EMPTY } };
    if (!geo || sel === "US") return out;
    if (sel === "PA") {
      out.counties = { type: "FeatureCollection", features: geo.counties.features.map((f) => ({ ...f, properties: { id: f.properties.geoid, name: f.properties.name } })) };
      out.house = geo.districts.house;
      out.senate = geo.districts.senate;
    } else {
      if (extra) for (const l of ["counties", "house", "senate"] as const) if (extra[l]) out[l] = extra[l]!;
      if (bundle?.geometry && !NO_DISTRICTS.has(sel)) for (const ch of ["house", "senate"] as const) {
        out[ch] = { type: "FeatureCollection", features: bundle.geometry.features.filter((f) => f.properties.chamber === ch).map((f) => ({
          type: "Feature", geometry: f.geometry as GGeom,
          properties: { id: f.properties.district, name: bundle.districts.find((d) => d.chamber === ch && d.district === f.properties.district)?.name ?? String(f.properties.name ?? f.properties.district) },
        })) };
      }
    }
    if (UNICAMERAL.has(sel) && !out.senate.features.length) { out.senate = out.house; }
    if (UNICAMERAL.has(sel)) out.house = { ...EMPTY };
    return out;
  }, [geo, sel, bundle, extra]);
  // The same county name can occur in several states. Look it up in the current map only.
  const countyNames = useMemo(() => new Map(areaGeo.counties.features.map(f => [String(f.properties.id), String(f.properties.name)])), [areaGeo]);
  // the tabs a state has shapes for (Pennsylvania all three; others from their files); missing ones are hidden
  const levels: Level[] = sel === "PA" ? levelsFor(sel, true) : (["counties", "house", "senate"] as const).filter((l) => areaGeo[l].features.length > 0);
  // the tabs a state should have and does not yet (its map file is not on the site, or lacks a level)
  const expected: Level[] = sel === "US" ? [] : NO_DISTRICTS.has(sel) ? [] : UNICAMERAL.has(sel) ? ["counties", "senate"] : ["counties", "house", "senate"];
  const notYetLabels = expected.filter((l) => !levels.includes(l)).map((l) => levelTabLabel(sel, l, LEVELS.find((x) => x.id === l)!.label));
  const loadingMap = sel !== "US" && sel !== "PA" && (
    __GLASSBOX_MAP_FILES__.includes(sel) ? stateMap?.abbr !== sel : pages && districts?.abbr !== sel);
  // the map file's own reason for each layer it does not have (docs/MAP-FILE.md "missing")
  const missingReasons = [...new Set(expected.filter((l) => !levels.includes(l)).map((l) => extra?.missing?.[l]).filter((x): x is string => !!x))];
  const notYet = NO_DISTRICTS.has(sel) ? "The District of Columbia has no state legislative districts or counties to map; the card gives its answer."
    : loadingMap || !notYetLabels.length ? null
    : notYetLabels.length === 1 && !levels.includes("counties") && levels.length
      ? "County boundaries are unavailable here. Choose a legislative district to see its result."
    : missingReasons.length ? missingReasons.join(" ")
    : `${notYetLabels.length === expected.length ? "County and district maps" : notYetLabels.join(" and ")}: not yet for this state.`;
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
    const mk = (c: Choice, e: Economy, l: Level) => areaSet(answers, c, e, l, bundle, hero, countyNames, paResults);
    return { mk };
  }, [answers, bundle, hero, countyNames, paResults]);
  // Fall back only when this level has no matching published series.
  const perLevel = useMemo(() => new Map(choice && sets ? levels.map((l) => [l, sets.mk(choice, econ, l)] as const) : []), [choice, sets, econ, levels.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  const withFigures = levels.filter((l) => (perLevel.get(l)?.figures.size ?? 0) > 0);
  const level: Level = !choice || withFigures.includes(levelAsked) || !withFigures.length ? levelAsked : withFigures[0]!;
  const areas = perLevel.get(level) ?? null;
  const missingLevels = choice && withFigures.length ? levels.filter((l) => !withFigures.includes(l)).map((l) => perLevel.get(l)?.gap).filter((g): g is string => !!g) : [];
  const drawable = !!areas && areas.figures.size > 0;
  const levelWhy = !choice || !drawable ? null
    : level !== levelAsked && sel === "PA" && !paResults ? "District detail could not be loaded. Check the selected area in Workspace."
    : level !== levelAsked ? `Showing ${LEVELS.find((l) => l.id === level)!.label.toLowerCase()}: ${choiceName(choice)} has no ${LEVELS.find((l) => l.id === levelAsked)!.one} figures in the committed outputs.`
    : level === "house" ? "Showing House districts, the areas legislators represent; Senate districts and counties are one tap away."
    : level === "senate" ? "Showing Senate districts." : "Showing counties.";
  // the labels lane: the result label ("likely high" from the held-back ADU test; a scenario's plain label) and what is known
  const figs = useDisplayFigures();
  const lockedAdu = useLockedAdu();
  const answer = choice && answers ? heroAnswer(answers, choice, econ, backtests(figs), lockedAdu) : null;
  const levelLabel = LEVELS.find((l) => l.id === level)!;
  const anyAbove = drawable && [...areas!.figures.values()].some((f) => f.q && f.q.p50 > 0);
  const areaNote = !choice || NO_DISTRICTS.has(sel) ? null
    : choice.not_available ? "No estimate for this reform. Choose another reform to see local results."
    : !levels.length ? `${answers?.state ?? ""} has no district shapes in the committed outputs, so the map shows the state and the card gives the statewide answer.`
    : areas?.gap ?? (drawable && !anyAbove
      ? `No ${levelLabel.one}'s median is above 0 homes for ${choiceName(choice)}, so the map stays flat; the statewide answer is in the card and Find a ${levelLabel.one} lists every range.`
      : null);
  const full = fullResult(BASE, sel, choice, econ, pages);
  const ctx: PanelContext | null = choice && answers ? {
    state: sel, stateName: answers.state, choice, economy: econ,
    fiscalFolder: stateIndex ? fiscalFolderOf(sel, stateIndex, FISCAL_STATES) : undefined,
    workspaceHref: full.kind === "workspace" ? full.href : undefined,
  } : null;
  const pickedName = picked ? (areas?.figures.get(picked)?.name ?? String(areaGeo[level].features.find((f) => String(f.properties.id) === picked)?.properties.name ?? "")) : "";
  const pickedFig = picked && level === levelWanted ? areas?.figures.get(picked) ?? null : null;
  const localView = !!(picked && pickedName && choice && !choice.not_available && level === levelWanted);
  const detailHref = localView && picked && (pickedFig || sel === "PA") && (sel === "PA" || level !== "counties") && full.kind === "workspace"
    ? full.href.replace("geo=state", "geo=" + encodeURIComponent((level === "counties" ? "county" : level) + ":" + picked))
    : null;
  const selectedView = detailHref ?? full.href;
  const destinations = choice ? selectionLinks(BASE, {
    state: sel, policy: choice.id, economy: econ,
    geo: localView && picked ? { kind: level === "counties" ? "county" : level, id: picked } : undefined,
    canPresent: !choice.not_available && !!choice.conditions.typical?.five_year,
  }) : {};
  if (full.kind === "workspace") destinations["workspace/"] = selectedView;
  // a11y lane (docs/ACCESSIBILITY-CHECK.md): the member(s) for a picked House or Senate district, from the committed Open States record
  // the District of Columbia has no district map, so its council is listed for the whole District
  const membersRec = useMembersRecord((pages && level !== "counties") || NO_DISTRICTS.has(sel) ? sel : null);
  // lane f7/handon: the share buttons on the answer card and the district card (same figures, label and members as shown)
  const shareState = choice && answers && sel !== "US" ? { outline: geo?.land.features.find(f => f.properties.abbr === sel && !f.properties.inset)?.geometry, answers, choice, economy: econ, adu: lockedAdu, billStatus: billsFile?.abbr === sel ? died : undefined, modelVersion: FREEZE.tag } : null;
  const pickedMembers = picked && level !== "counties" && membersRec && membersRec !== "failed" ? membersFor(membersRec, level, picked) : [];
  const shareArea = shareState && picked && pickedName && pickedFig ? {
    caution: bundle ? showDistrictCaveat(bundle.manifest) : undefined,
    uncertainReach: pickedFig.uncertainReach, name: pickedName, id: picked, marker: points[level].get(picked), level, q: pickedFig.q,
    members: pickedMembers.map((m) => m.name).filter((n): n is string => !!n),
    membersAsOf: membersRec && membersRec !== "failed" ? membersRec.as_of : null,
    runId: /\brun ([0-9a-f]{12})\b/.exec(areas?.source ?? "")?.[1] ?? null,
  } : null;

  // ---------------------------------------------------------------- map creation (3D only)
  useEffect(() => {
    if (flat || !el.current || !geo) return;
    let dead = false;
    let timer = 0;
    void loadMapCode().then((maplibregl) => {
      if (dead || !el.current) return;
      maplibregl.setWorkerUrl(`${BASE}vendor/maplibre-gl-worker.mjs`);
      registerHeatProtocol(maplibregl as never);
      const c = heroMapColors();
      const insetFrames: GFC = { type: "FeatureCollection", features: geo.land.features.filter((f) => f.properties.inset).map((f) => {
        const [[x0, y0], [x1, y1]] = bboxOf(f.geometry);
        const p = 0.6;
        return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[x0 - p, y0 - p], [x1 + p, y0 - p], [x1 + p, y1 + p], [x0 - p, y1 + p], [x0 - p, y0 - p]] } };
      }) };
      // two copies of the surface's elevation: one for the terrain, one for its colour and shading (MapLibre's advice)
      const dem = { type: "raster-dem", tiles: [tileUrl("none")], tileSize: 256, encoding: "terrarium", maxzoom: 10 };
      let m: MlMap;
      try {
        m = new maplibregl.Map({
          container: el.current,
          attributionControl: false,
          bounds: US_BOUNDS,
          fitBoundsOptions: { padding: freePadding(el.current, false) },
          pitch: PITCH.national,
          maxPitch: 70,
          renderWorldCopies: false,
          maxBounds: MAX_BOUNDS,
          style: {
            version: 8,
            // above the horizon of a tilted map: the page's own light colour, not a white band
            sky: { "sky-color": c.mapBg, "horizon-color": c.mapBg, "fog-color": c.mapBg, "sky-horizon-blend": 0, "horizon-fog-blend": 0, "fog-ground-blend": 1, "atmosphere-blend": 0 },
            sources: {
              land: { type: "geojson", data: geo.land }, mask: { type: "geojson", data: geo.mask }, counties: { type: "geojson", data: geo.counties },
              insets: { type: "geojson", data: insetFrames }, areas: { type: "geojson", data: EMPTY },
              "heat-dem": dem, "heat-shade": dem,
            },
            layers: [
              { id: "water", type: "background", paint: { "background-color": c.mapBg } },
              { id: "land", type: "fill", source: "land", paint: { "fill-color": c.mapLand } },
              { id: "mask", type: "fill", source: "mask", paint: { "fill-color": c.mapBg } },
              { id: "land-dim", type: "fill", source: "land", filter: ["!=", ["get", "abbr"], ""], paint: { "fill-color": c.mapVeil, "fill-opacity": 0, "fill-opacity-transition": { duration: 800 } } },
              { id: "relief", type: "color-relief", source: "heat-shade", paint: { "color-relief-color": reliefColor(c.heat, c.clear), "color-relief-opacity": 0 } },
              { id: "shade", type: "hillshade", source: "heat-shade", paint: { "hillshade-exaggeration": 0.25, "hillshade-shadow-color": c.shadow, "hillshade-highlight-color": c.highlight, "hillshade-accent-color": c.shadow, "hillshade-illumination-anchor": "map" } },
              { id: "county-lines", type: "line", source: "counties", paint: { "line-color": c.mapCountyLine, "line-width": 0.7, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
              { id: "area-lines", type: "line", source: "areas", paint: { "line-color": c.mapAreaLine, "line-width": 0.7, "line-opacity": 0, "line-opacity-transition": { duration: 400 } } },
              { id: "state-lines", type: "line", source: "land", paint: { "line-color": c.mapStateLine, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.8, 7, 1.6], "line-opacity": 0.95 } },
              { id: "inset-frames", type: "line", source: "insets", paint: { "line-color": c.mapStateLine, "line-width": 1, "line-dasharray": [3, 2], "line-opacity": 0.8, "line-opacity-transition": { duration: 500 } } },
              { id: "focus-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], ""], paint: { "line-color": c.focus, "line-width": 2, "line-opacity": 0, "line-opacity-transition": { duration: 700 } } },
              { id: "area-hit", type: "fill", source: "areas", paint: { "fill-color": c.hoverFill, "fill-opacity": 0 } },
              // the hover highlight: the area under the pointer, lightly filled and outlined (mouse only; tap selects)
              { id: "selected-halo", type: "line", source: "areas", filter: NONE, paint: { "line-color": c.mapLand, "line-width": 5 } },
              { id: "selected-line", type: "line", source: "areas", filter: NONE, paint: { "line-color": c.hoverLine, "line-width": 2.6 } },
              { id: "hover-fill", type: "fill", source: "areas", filter: NONE, paint: { "fill-color": c.hoverFill, "fill-opacity": 0.16 } },
              { id: "hover-halo", type: "line", source: "areas", filter: NONE, paint: { "line-color": c.mapLand, "line-width": 5 } },
              { id: "hover-line", type: "line", source: "areas", filter: NONE, paint: { "line-color": c.hoverLine, "line-width": 2.2 } },
              { id: "state-hover-fill", type: "fill", source: "land", filter: ["==", ["get", "abbr"], "\u0000"], paint: { "fill-color": c.hoverFill, "fill-opacity": 0.18 } },
              { id: "state-hover-halo", type: "line", source: "land", filter: ["==", ["get", "abbr"], "\u0000"], paint: { "line-color": c.mapLand, "line-width": 5 } },
              { id: "state-hover-line", type: "line", source: "land", filter: ["==", ["get", "abbr"], "\u0000"], paint: { "line-color": c.hoverLine, "line-width": 2.2 } },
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
        m.setTerrain({ source: "heat-dem", exaggeration: 0 });
        limitZoomOut(m, el.current);
        m.on("resize", () => limitZoomOut(m, el.current));
        // a drag that leaves the country's middle off the map slides it back (the bounds alone allow a corner view)
        // and zoomed all the way out, the whole country sits in the free space, not off to one side
        // Not started inside the moveend handler itself: MapLibre also fires moveend from inside stop() when a new flight
        // interrupts a running one, and an ease begun there is overwritten by that flight while its frame callback stays
        // queued, so a later stop leaves it calling a cleared frame function ("this._onEaseFrame is not a function").
        // The next frame, skipped when the map is gone or already moving again (that move's own moveend comes later).
        let slide = 0;
        m.on("moveend", () => {
          cancelAnimationFrame(slide);
          slide = requestAnimationFrame(() => {
            if (dead || map.current !== m || m.isMoving()) return;
            const ctr = m.getCenter();
            let lng = Math.min(-62, Math.max(-129, ctr.lng)), lat = Math.min(53, Math.max(17, ctr.lat));
            if (m.getZoom() < m.getMinZoom() + 0.6) {
              const home = m.cameraForBounds(US_BOUNDS, { padding: freePadding(el.current, false) })?.center;
              if (home) { const h = maplibregl.LngLat.convert(home); if (Math.abs(h.lng - ctr.lng) > 1.5 || Math.abs(h.lat - ctr.lat) > 1.5) { lng = h.lng; lat = h.lat; } }
            }
            if (lng !== ctr.lng || lat !== ctr.lat) m.easeTo({ center: [lng, lat], duration: reduced() ? 0 : 400 });
          });
        });
        labelCanvas(m);
        map.current = m; setMapReady(true);
        performance.mark("glassbox-map-ready"); // for the first-paint measurement (D-437); nothing is sent anywhere
      });
      m.on("webglcontextlost", () => { if (!dead) setFlat("The browser stopped the 3D map (its WebGL context was lost), so the flat map is shown."); });
      // Other map errors leave the map drawing; WebGL failures switch to the flat map.
      m.on("error", (e) => { const msg = String((e as unknown as { error?: Error }).error?.message ?? ""); if (/webgl/i.test(msg) && !dead) setFlat("The 3D map could not draw in this browser, so the flat map is shown."); });
      const stopDrift = () => { if (drift.current !== null) { cancelAnimationFrame(drift.current); drift.current = null; } };
      // touching the map (drag, wheel, pinch, keys) stops the drift and the hold before the flight into Pennsylvania
      const touched = () => { stopDrift(); endHold(); };
      m.on("dragstart", touched);
      m.on("wheel", touched);
      m.on("touchstart", touched);
      m.getCanvas().addEventListener("keydown", touched);
    }).catch((e: unknown) => setFlat(`The 3D map's code could not be loaded (${String(e)}), so the flat map is shown.`));
    return () => {
      dead = true;
      window.clearTimeout(timer);
      if (drift.current !== null) cancelAnimationFrame(drift.current);
      map.current?.remove();
      map.current = null;
      setMapReady(false);
    };
  }, [geo, flat, endHold]);

  // The hold: the United States for two seconds, then Pennsylvania (the State menu already shows it).
  useEffect(() => {
    if (!holding || !mapReady || !hero) return;
    holdTimer.current = window.setTimeout(() => { setHolding(false); setSel(HOME_STATE); }, HOLD_MS);
    return () => window.clearTimeout(holdTimer.current);
  }, [holding, mapReady, hero]);

  // ---------------------------------------------------------------- the surface
  /** A grid per state and level (or the nation), with each area's index; built once and kept. */
  const gridFor = useCallback((key: string, fc: GFC, smooth: number) => {
    let g = grids.current.get(key);
    if (!g) {
      g = { grid: heatGrid(fc.features.map((f) => f.geometry), key === "US" ? 900 : 720, smooth), ids: fc.features.map((f) => String(f.properties.id ?? f.properties.abbr)) };
      grids.current.set(key, g);
    }
    return g;
  }, []);
  /** The national surface: each state's current-law median per square mile (Alaska's drawn size corrected). */
  const nationalSurface = useCallback((): string | null => {
    if (!geo || !rows.length) return null;
    const g = gridFor("US", geo.land, 0.42);
    const byAbbr = new Map(rows.map((r) => [r.abbr, r.p50]));
    const vals = g.ids.map((abbr) => {
      const p = statePoints.get(abbr);
      const inset = geo.insets?.[geo.land.features.find((f) => f.properties.abbr === abbr)?.properties.geoid as string ?? ""];
      let km2 = p?.km2 ?? 0;
      if (inset) km2 = km2 / Math.max(1e-6, inset.scale[0]! * inset.scale[1]!) * (Math.cos((inset.source_anchor[1]! * Math.PI) / 180) / Math.cos((inset.target[1]! * Math.PI) / 180));
      return km2 > 0 ? (byAbbr.get(abbr) ?? 0) / km2 : 0;
    });
    const f = heatField(g.grid, vals);
    putSurface("us", heatSurface(g.grid, f, fieldMax(f)));
    return "us";
  }, [geo, rows, statePoints, gridFor]);
  /** A state's surface for one choice (D-519): each area's added homes (the middle estimate in its reading), not per
   *  square mile, never drawn above the area's own figure, near-zero areas flat; on one scale for every choice here. */
  const stateSurface = useCallback((c: Choice, e: Economy, l: Level, set: AreaSet): string | null => {
    if (!sets || !set.figures.size) return null;
    const fc = areaGeo[l];
    const g = gridFor(`${sel}|${l}`, fc, 0.5);
    const values = (s: AreaSet) => nearZeroOff(g.ids.map((id) => s.figures.get(id)?.q?.p50 ?? 0));
    // one scale per state and level, shared by every bill and reform there (typical economy), so heights compare
    if (g.scale === undefined) g.scale = Math.max(0, ...choices.map((x) => fieldMax(heatField(g.grid, values(sets.mk(x, "typical", l)), true))));
    const f = heatField(g.grid, values(set), true);
    const key = `${sel}-${c.id}-${e}-${l}`.replace(/[^\w-]/g, "");
    putSurface(key, heatSurface(g.grid, f, Math.max(g.scale, fieldMax(f))));
    return key;
  }, [sets, areaGeo, gridFor, sel, choices]);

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
      m.jumpTo({ center: [base.center.lng + 0.6 * Math.sin(t / 14), base.center.lat + 0.18 * Math.sin(t / 19)], bearing: base.bearing + 1.2 * Math.sin(t / 17) });
      drift.current = requestAnimationFrame(loop);
    };
    drift.current = requestAnimationFrame(loop);
  }, []);
  const stopDrift = () => { if (drift.current !== null) { cancelAnimationFrame(drift.current); drift.current = null; } };

  const flyTo = useCallback((g: number, bounds: Bounds, pitch: number, bearing: number, padding: Pad) => new Promise<boolean>((resolve) => {
    const m = map.current!;
    const cam = m.cameraForBounds(bounds, { padding, pitch, bearing });
    if (!cam) { resolve(true); return; }
    if (reduced()) { m.jumpTo({ ...cam, pitch, bearing }); resolve(true); return; }
    m.once("moveend", () => resolve(gen.current === g));
    m.flyTo({ ...cam, pitch, bearing, duration: T.fly, easing: easeInOut, essential: false, curve: 1.3 });
  }), []);

  /** Lowers the surface, swaps it for another (or none) and raises it again. */
  const surfaceTo = useCallback(async (g: number, key: string | null, exaggeration: number): Promise<boolean> => {
    const m = map.current!;
    const cur = shown.current;
    if (cur.surface === key && cur.up) return true;
    if (cur.up) {
      const from = Math.max(0, m.getTerrain()?.exaggeration ?? 0);
      const ok = await tween(T.lower, g, (p) => {
        m.setTerrain({ source: "heat-dem", exaggeration: Math.max(0, (1 - p) * from) });
        m.setPaintProperty("relief", "color-relief-opacity", Math.max(0, 0.82 * (1 - p)));
      });
      shown.current = { ...shown.current, up: false };
      if (!ok) return false;
    }
    m.setTerrain({ source: "heat-dem", exaggeration: 0 });
    m.setPaintProperty("relief", "color-relief-opacity", 0);
    for (const s of ["heat-dem", "heat-shade"]) (m.getSource(s) as RasterDEMTileSource).setTiles([tileUrl(key ?? "none")]);
    shown.current = { ...shown.current, surface: key };
    if (!key) return true;
    const ok = await tween(T.rise, g, (p) => {
      const e = easeInOut(p);
      m.setTerrain({ source: "heat-dem", exaggeration: Math.max(0, e * exaggeration) });
      m.setPaintProperty("relief", "color-relief-opacity", Math.max(0, 0.82 * Math.min(1, p * 1.6)));
    });
    if (ok) shown.current = { ...shown.current, up: true };
    return ok;
  }, [tween]);

  // the surface builders change with every render; the director reads the latest through a ref, so a re-render
  // (a status line, a hover) never restarts a running sequence
  const build = useRef({ nationalSurface, stateSurface });
  build.current = { nationalSurface, stateSurface };
  const key = choice ? `${sel}|${choice.id}|${econ}|${level}` : null;
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m || !hero) return;
    if (sel !== "US" && pages && (!answers || districts?.abbr !== sel)) return; // wait for the state's answers and districts
    const g = ++gen.current;
    const prev = shown.current;
    void (async () => {
      setTip(null);
      setStatus(null);
      if (sel === "US") {
        setPanelShown(false);
        m.setPaintProperty("land-dim", "fill-opacity", 0);
        for (const l of ["focus-line", "county-lines", "area-lines"]) m.setPaintProperty(l, "line-opacity", 0);
        (m.getSource("areas") as GeoJSONSource).setData(EMPTY);
        shown.current = { ...shown.current, areas: null };
        m.setPaintProperty("inset-frames", "line-opacity", 0.8);
        if (prev.sel && prev.sel !== "US") {
          stopDrift();
          if (!(await surfaceTo(g, null, 0))) return;
          if (!(await flyTo(g, US_BOUNDS, PITCH.national, 0, freePadding(el.current, false)))) return;
        }
        shown.current = { ...shown.current, sel: "US" };
        if (!(await surfaceTo(g, build.current.nationalSurface(), EXAGGERATION.national))) return;
        startDrift();
        return;
      }
      // A state
      stopDrift();
      if (prev.sel !== sel) {
        if (!(await surfaceTo(g, null, 0))) return;
        (m.getSource("areas") as GeoJSONSource).setData(EMPTY);
        shown.current = { ...shown.current, areas: null };
        setStatus(`Focusing on ${row?.name ?? sel}`);
        m.setFilter("land-dim", ["!=", ["get", "abbr"], sel]);
        m.setFilter("focus-line", ["==", ["get", "abbr"], sel]);
        m.setPaintProperty("inset-frames", "line-opacity", 0);
        m.setPaintProperty("land-dim", "fill-opacity", 0.75);
        m.setPaintProperty("focus-line", "line-opacity", 1);
        m.setPaintProperty("county-lines", "line-opacity", sel === "PA" ? 0.9 : 0);
        const b = stateBounds.get(sel);
        const ok = b ? await flyTo(g, b, wide() ? PITCH.state : PITCH.phone, wide() ? -4 : 0, freePadding(el.current)) : true;
        setStatus(null);
        if (!ok) return;
        shown.current = { ...shown.current, sel };
      }
      // the level's areas, outlined, for the hover label and a tap (with or without a bill)
      const areasKey = `${sel}|${level}`;
      if (shown.current.areas !== areasKey) {
        (m.getSource("areas") as GeoJSONSource).setData(areaGeo[level]);
        shown.current = { ...shown.current, areas: areasKey };
      }
      m.setPaintProperty("area-lines", "line-opacity", level === "counties" && sel === "PA" ? 0 : 0.7);
      if (sel === "PA") m.setPaintProperty("county-lines", "line-opacity", level === "counties" ? 0.95 : 0.45);
      if (!choice || !areas || !drawable || !anyAbove) {
        if (!(await surfaceTo(g, null, 0))) return;
        setPanelShown(true);
        return;
      }
      const sk = build.current.stateSurface(choice, econ, level, areas);
      if (shown.current.surface !== sk || !shown.current.up) setStatus(`Drawing added homes by ${levelLabel.one}`);
      if (!(await surfaceTo(g, sk, EXAGGERATION.state))) return;
      setStatus(null);
      setPanelShown(true);
    })();
  }, [mapReady, hero, answers, districts, pages, areas, sel, key, choice, econ, level, areaGeo, stateBounds, flyTo, startDrift, levelLabel.one, row?.name, drawable, anyAbove, surfaceTo]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- hover and tap
  function areaTip(id: string, x: number, y: number): Tip {
    const fig = areas?.figures.get(id);
    const raw = fig?.name ?? String(areaGeo[level].features.find((f) => String(f.properties.id) === id)?.properties.name ?? id);
    const title = areaLabel(level, raw, id, sel);
    const lines: string[] = [];
    if (level !== "counties" && membersRec && membersRec !== "failed") {
      const names = membersFor(membersRec, level, id).map((mm) => mm.name).filter((n): n is string => !!n);
      if (names.length) lines.push(names.join(", "));
    }
    if (fig?.uncertainReach) lines.push("Uncertain reach. Ask legislative counsel.");
    else if (choice && fig?.q) lines.push(`Middle estimate ${formatCount(fig.q.p50)} added homes`);
    else if (choice && fig && !fig.q) lines.push(`Not reached by ${choiceName(choice)}`);
    return { x, y, title, lines };
  }
  useEffect(() => {
    const m = map.current;
    if (!mapReady || !m) return;
    const hit = (e: MapMouseEvent) => {
      const inState = shown.current.sel && shown.current.sel !== "US";
      const fs = m.queryRenderedFeatures(e.point, { layers: inState ? ["area-hit", "land"] : ["land"] });
      return fs[0] ?? null;
    };
    const highlight = (area: string | null, abbr: string | null) => {
      m.setFilter("hover-fill", (area ? ["==", ["get", "id"], area] : NONE) as never);
      m.setFilter("hover-halo", (area ? ["==", ["get", "id"], area] : NONE) as never);
      m.setFilter("hover-line", (area ? ["==", ["get", "id"], area] : NONE) as never);
      m.setFilter("state-hover-fill", ["==", ["get", "abbr"], abbr ?? "\u0000"]);
      m.setFilter("state-hover-halo", ["==", ["get", "abbr"], abbr ?? "\u0000"]);
      m.setFilter("state-hover-line", ["==", ["get", "abbr"], abbr ?? "\u0000"]);
    };
    const move = (e: MapMouseEvent) => {
      const f = hit(e);
      let t: Tip = null;
      if (f && f.layer.id === "land") {
        const abbr = String((f.properties as GProps).abbr);
        const r = rows.find((x) => x.abbr === abbr);
        if (abbr !== shown.current.sel && r) { t = { x: e.point.x, y: e.point.y, title: r.abbr === "DC" ? "District of Columbia" : r.name, lines: [] }; highlight(null, abbr); }
        else highlight(null, null);
      } else if (f) {
        const id = String((f.properties as GProps).id);
        t = areaTip(id, e.point.x, e.point.y);
        highlight(id, null);
      } else highlight(null, null);
      m.getCanvas().style.cursor = t ? "pointer" : "";
      setTip((old) => (old?.pinned ? old : t));
    };
    const click = (e: MapMouseEvent) => {
      const f = hit(e);
      const abbr = f && f.layer.id === "land" ? String((f.properties as GProps).abbr) : null;
      // a tap on another state chooses it; a tap on an area pins its reading
      if (abbr && abbr !== shown.current.sel) { choose(abbr); return; }
      const id = f && f.layer.id === "area-hit" ? String((f.properties as GProps).id) : null;
      endHold();
      setTip(null);
      if (id) setLevel(level);
      setPicked(id);
    };
    const leave = () => { highlight(null, null); setTip((old) => (old?.pinned ? old : null)); };
    m.on("mousemove", move);
    m.on("click", click);
    m.on("mouseout", leave);
    return () => { m.off("mousemove", move); m.off("click", click); m.off("mouseout", leave); };
  });

  const choose = (abbr: string) => { endHold(); autoBill.current = false;
    const scenarios = stateIndex?.states.find(s => s.abbr === abbr)?.coverage?.scenarios;
    // PA publishes its ADU and parking scenarios as individual bills. Never exchange a bill for a benchmark.
    const benchmark = choice?.kind === "reform" && !choice.not_available ? choice : null;
    const carry = benchmark && scenarios?.with_figures.includes(benchmark.id)
      && !(abbr === "PA" && (benchmark.id === "adu" || benchmark.id === "parking"));
    const missing = scenarios?.missing.find(m => m.id === benchmark?.id);
    setSwitchNote(benchmark && missing ? `${choiceName(benchmark)}. ${missing.reason}.` : null);
    setSel(abbr); setChoiceId(carry && benchmark ? benchmark.id : null); setTip(null); setPicked(null);
  };
  const pickArea = (id: string) => {
    const m = map.current;
    const p = points[level].get(id);
    if (flat && areas?.figures.has(id)) { setLevel(level); setPicked(id); return; }
    if (!m || !p) return;
    // close enough to see the area, not so close that the smoothed surface reads as cliffs
    const z = level === "counties" ? 7.6 : level === "senate" ? 7.9 : 8.3;
    const go = () => { setLevel(level); setPicked(id); };
    const pad = freePadding(el.current);
    // Even without animation, center the place in the visible map, clear of the result panel.
    const offset: [number, number] = wide() ? [(pad.left - pad.right) / 2, (pad.top - pad.bottom) / 2] : [0, 0];
    m.once("moveend", go);
    m.flyTo({ center: [p.lon, p.lat], zoom: z, duration: reduced() ? 0 : 900, essential: true, easing: easeInOut, offset });
  };
  const fitState = () => {
    const b = stateBounds.get(sel);
    if (!b || !map.current) return;
    setTip(null);
    void flyTo(gen.current, b, wide() ? PITCH.state : PITCH.phone, wide() ? -4 : 0, freePadding(el.current));
  };
  const zoom = (step: number) => {
    const m = map.current;
    if (!m) return;
    const pad = freePadding(el.current);
    const center = m.unproject([(m.getContainer().clientWidth + pad.left - pad.right) / 2,
      (m.getContainer().clientHeight + pad.top - pad.bottom) / 2]);
    m.zoomTo(m.getZoom() + step, { around: center, duration: reduced() ? 0 : 220 });
  };
  // Keep the selected outline when the pointer leaves the area.
  useEffect(() => {
    const m = map.current;
    if (!m || !mapReady || flat) return;
    for (const id of ["selected-line", "selected-halo"]) {
      if (m.getLayer(id)) m.setFilter(id, (localView ? ["==", ["get", "id"], picked] : NONE) as never);
    }
  }, [mapReady, flat, picked, level, localView]);
  // A district selected by touch or keyboard must not leave a phone at a statewide answer.
  useEffect(() => {
    if (!localView || (!panelShown && !flat)) return;
    const detail = document.getElementById("hero-area-title");
    if (!detail) return;
    detail.closest(".hero-panel")?.scrollTo(0, 0);
    if (!wide()) detail.closest(".hero-panel")?.scrollIntoView({block:"start", behavior:"auto"});
    detail.focus({preventScroll:true});
  }, [localView, picked, level, choice?.id, econ, panelShown, flat]);
  const pickedFromUrl = useRef(readParam("area"));
  useEffect(() => {
    const id = pickedFromUrl.current;
    if (!id || !panelShown || !points[level].has(id)) return;
    pickedFromUrl.current = null;
    pickArea(id);
  });
  useEffect(() => {
    if (!(deepLink.current || billPicked.current) || (!flat && !panelShown) || !answer) return;
    const viaLink = deepLink.current;
    deepLink.current = false;
    billPicked.current = false;
    if (wide()) return; // on a wide screen the card is already beside the map, in view
    // r7fix (house member, round 7): on a phone the answer card comes to the top once a bill is chosen, by a shared link
    // (at once, so the first screen is the card every time) or in the Bill or reform list, so the hearing brief button
    // sits whole on the screen
    document.querySelector('.hero-panel[data-shown="true"]')?.scrollIntoView({ block: "start", behavior: viaLink || reduced() ? "auto" : "smooth" });
  }, [panelShown, answer, flat]);
  const pin = localView && picked ? points[level].get(picked) : null;
  const findNames = areaGeo[level].features.map((f) => ({ id: String(f.properties.id), name: String(f.properties.name) })).sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));

  // ---------------------------------------------------------------- render
  // search lane (round 5: DC worked by address but was missing from the list): every state with pages, DC included
  const withPages = rows.filter((r) => r.hasPages);
  const pathOnly = rows.filter((r) => !r.hasPages);
  const nameOf = (r: NationalRow) => (r.abbr === "DC" ? "District of Columbia" : r.name);
  const stateName = row ? nameOf(row) : "";
  const pickerNote = sel === "US" ? "Choose a state first" : pages ? null : `No bill or reform results for ${stateName}`;
  /** The State menu shows Pennsylvania during the hold, before the address names it. */
  const menuState = holding && sel === "US" ? HOME_STATE : sel;
  // D-519: what the colour means, in plain words (the bill views and the national view show different things)
  const legendLine = `Height and color show the homes ${!choice ? "the bill" : choice.kind === "bill" ? choiceName(choice) : `the ${choiceName(choice)}`} would add in each ${levelLabel.one}: the middle estimate in its reading, not how built-up it is. Where it adds none or almost none the map stays flat and uncolored. Edges are softened, never above an area's own figure nor more than a quarter below it; each area's range is in its reading.`;
  const legendLineUS = "Height and color show each state's current-law path per square mile, smoothed between states. Each state's range is in its reading.";
  // search lane (round 5: the note squeezed the header to eight lines): the "Pennsylvania only" note sits under the
  // header, in the state's card, or at the foot of the answer card once an answer shows
  const uploadNote = sel !== "US" && sel !== "PA" ? <div className="hero-upload-avail"><UploadAvailability base={BASE} stateName={stateName} /></div> : null;
  // Same local reading in WebGL and in the accessible fallback. Keep its export next
  // to the local figure. No simultaneous state cards at a different geographic scope.
  const localPanel = localView && choice && picked ? (
    <section key={level + picked} className="hero-panel hero-card" data-shown={!!flat || panelShown}
      aria-labelledby="hero-area-title">
      <div className="hero-area hero-card" aria-live="polite">
      <div className="local-context">
        <button className="local-back" type="button" onClick={() => {
          setPicked(null);
          fitState();
          requestAnimationFrame(() => document.querySelector<HTMLElement>(".hero-panel[data-shown=true] .hero-actions button")?.focus({preventScroll:true}));
        }}>← {stateName}</button>
        <span>{choiceName(choice)}</span>
      </div>
      <h2 className="hero-context" tabIndex={-1} id="hero-area-title">{pickedName}</h2>
      {died && <p className="hero-bill-status" data-bill-status="died">{died}</p>}
      {answer?.label && <ResultLabel label={answer.label} className="hero-ruling-label" law={answer.already} />}
      {!pickedFig && <p role="status">No {levelLabel.one} figure for {choiceName(choice)} in the published results.</p>}
      {pickedFig?.uncertainReach && <p className="hero-area-figure" data-reach="uncertain">{pickedName} has {uncertainReachText(choice.id)}.</p>}
      {pickedFig && !pickedFig.q && !pickedFig.uncertainReach && <p className="hero-area-figure">Not reached by {choiceName(choice)}: <strong>0 homes</strong>.</p>}
      {pickedFig?.q && <>
        <div className={answer?.headline ? "hero-sentence" : "hero-sentence hero-sentence-scenario"}>
          <p className="hero-area-figure">About <span className="hero-median">{formatCount(pickedFig.q.p50)}</span></p>
          additional homes permitted relative to current law, {years}. Between {formatCount(pickedFig.q.p10)} and {formatCount(pickedFig.q.p90)} {RANGE_CHANCE}.
        </div>
        <div className="hero-range">
          <div className="hero-range-head"><span>{formatCount(pickedFig.q.p10)}</span><span>{formatCount(pickedFig.q.p90)}</span></div>
          <RangeGraphic a={{ q: pickedFig.q, mid: null }} />
        </div>
        {level !== "counties" && sel === "PA" && <p className="local-reading-note">District medians need not add to the state median.{bundle && showDistrictCaveat(bundle.manifest) ? " " + DISTRICT_CAVEAT + "." : ""}</p>}
      </>}
      {ctx?.fiscalFolder && detailHref && <p className="hero-sub"><a href={detailHref + "#ws-fiscal"}>Taxes and public budgets for {pickedName}</a></p>}
      {shareArea && shareState && <ShareCard input={{ ...shareState, area: shareArea }} className="share-card-area" />}
      <div className="hero-actions">
        {detailHref && <a className="hero-btn hero-btn-cobalt" href={detailHref}>Explore local result</a>}
        <button type="button" className="hero-btn hero-btn-ghost" onClick={() => setHow(true)}>State calculation</button>
      </div>
      {answer && <div className="local-reference">
        <span>{stateName} · {ECONOMY_LABEL[econ]} economy</span>
        <strong>{answer.median} statewide</strong>
      </div>}
      {shareArea && shareState && <PermitScope answers={shareState.answers} choice={shareState.choice} />}
      {shareArea && shareState && <ReporterQuestions input={{ ...shareState, area: shareArea }} />}
      <div className="local-detail">
        {pickedFig?.q && pickedFig.q.p50 === 0 && <ZeroReason state={sel} level={level} id={picked} bill={choice.id} billName={choiceName(choice)} />}
        {pickedFig?.byType?.map((t) => <p key={t.label}>{t.label}: median {formatCount(t.q.p50)}, between {formatCount(t.q.p10)} and {formatCount(t.q.p90)} {RANGE_CHANCE}.</p>)}
        {level !== "counties" && <DistrictMembers f={membersRec === "failed" ? null : membersRec} failed={membersRec === "failed"} chamber={level} districtId={picked} districtName={pickedName} heading={UNICAMERAL.has(sel) ? "Represented in the Legislature by" : level === "house" ? "Represented in the House by" : "Represented in the Senate by"} />}
        {pickedFig && !pickedFig.q && !pickedFig.uncertainReach && choice.reach_note && <p className="hero-area-src">{plain(choice.reach_note)}</p>}
        {level !== "counties" && pickedFig?.q && sel === "PA" && choice.mechanism !== "tod" && <p className="hero-area-src">{DISTRICT_SPLIT_LINE}</p>}
        {areas?.source && <p className="hero-area-src">From {areas.source}{pickedFig?.pointer ? `; row ${pickedFig.pointer}` : ""}.</p>}
        {ctx && <details className="hero-more"><summary>Five lenses for {pickedName}</summary><Lenses state={sel} scope={{ kind: level === "counties" ? "county" : level, id: picked, name: pickedName }} choice={choice} /></details>}
        {ctx && <Budgets state={sel} fiscalFolder={ctx.fiscalFolder} stateName={stateName} scope={{ kind: level === "counties" ? "county" : level, id: picked, name: pickedName }} choice={choice} economy={econ} />}
      </div>
      </div>
      {drawable && <button type="button" className="hero-btn hero-btn-ghost" onClick={() => setFind(true)}>Find another {levelLabel.one}</button>}
    </section>
  ) : null;
  const card = (
    <section className="hero-prompt hero-card" data-shown={flat ? true : !(panelShown && answer) && !status} aria-labelledby="hero-card-title">
      <h2 className="hero-kicker" id="hero-card-title">{sel === "US" ? "Start with a state" : stateName}</h2>
      {choice?.not_available && <p className="hero-prompt-text hero-prompt-next" role="status" data-not-available="figure">{choiceName(choice)}. {choice.not_available}.</p>}
      {switchNote && !choice && <p className="hero-prompt-text hero-prompt-next" role="status">{switchNote}</p>}
      {answersError && <p className="hero-prompt-text hero-prompt-next" role="alert">The reform estimates could not load. Reload the page to try again.</p>}
      {heldBack && <p className="hero-prompt-text" role="status" data-held-back={heldBack.abbr}>{heldBack.reason} Every other state and DC is in the State list.</p>}
      {sel === "US" && <>
        <p className="hero-prompt-text">Choose a state and a bill to see how many homes it would likely add, and where.</p>
        <p className="hero-prompt-note">Height and color show each state's current-law path per square mile, smoothed between states: the median number of homes likely to be permitted over five years ({years}) with no reform, from its published run at model version {FREEZE.tag}. Each state's range is in its reading.</p>
        <p className="hero-prompt-note">Tap or click a state on the map, or use the State list. <a href={`${BASE}national/`}>The figures for 49 states and DC in a table</a>.</p>
      </>}
      {row && sel !== "US" && <StateReading row={row} years={years} />}
      {row && pages && (!choice || choice.not_available) && example && (
        <div className="hero-example">
          <p className="hero-prompt-text hero-prompt-next">What if more homeowners could add an accessory dwelling unit?</p>
          <p className="hero-prompt-note">{example.kind === "bill"
            ? diedLine(billsFile?.abbr === sel ? billsFile.data : null, watch, sel, example.id) ?? "HB 2186 is modeled as a proposal."
            : "The ADU benchmark is a hypothetical reform."} <strong>Likely high.</strong> The model may overstate the increase.</p>
          <button type="button" className="hero-btn hero-btn-primary" onClick={() => {
            endHold(); autoBill.current = false; billPicked.current = true; setSwitchNote(null); setChoiceId(example.id);
          }}>{example.kind === "bill" ? "Explore HB 2186" : "Explore the ADU benchmark"}</button>
          <p className="hero-prompt-note">{pickedName ? `See the estimate for ${pickedName}, or ` : "Or "}choose another option under Bill or reform.</p>
        </div>
      )}
      {row && pages && !choice && !example && !answersError && <p className="hero-prompt-text hero-prompt-next">{answers ? "Choose a bill or reform to see what it would add." : "Loading reform estimates…"}</p>}
      {row && sel !== "US" && !pages && <p className="hero-prompt-note">Bill and reform results are on this site for {withPages.map(nameOf).join(", ").replace(/, ([^,]*)$/, " and $1")}. For {stateName}, this is its current-law path; Full result opens it on the national map.</p>}
      {!answer && uploadNote}
      {loadError && <p className="hero-prompt-note" role="alert">Some of the map's files could not be read ({loadError}).</p>}
    </section>
  );
  return (
    <div className="hero" data-mode={flat ? "flat" : "3d"}>
      <HeaderLinks destinations={destinations} onOpen={endHold} query={stateQuery(sel === "US" ? null : sel)} />
      <h1 className="visually-hidden">Glassbox Housing: what a housing bill would likely add, by state and district</h1>
      <div ref={topbar} className="hero-topbar hero-card" id="hero-controls" role="group" aria-label="Choose a state, a bill or reform, and an economy">
        <label className="hero-field hero-field-state">
          {/* search lane: the data grade is a small badge beside the label, so the state's name is never clipped */}
          <span className="hero-field-label">State{row?.grade && sel !== "US" && <span className="hero-grade-badge" data-grade={row.grade.grade}>Local data {localTypes(row.grade)}</span>}</span>
          <CompactState name={menuState === "US" ? "United States" : rows.find(s => s.abbr === menuState)?.name ?? ""}>
            <select className="hero-select" value={menuState} onChange={(e) => choose(e.target.value)} disabled={!hero}>
              <StateOptions rows={withPages} national />
              {pathOnly.length > 0 && <optgroup label="Current-law path only">
                {pathOnly.map((r) => <option key={r.abbr} value={r.abbr}>{nameOf(r)}</option>)}
              </optgroup>}
            </select>
          </CompactState>
        </label>
        <div className="hero-field hero-field-bill">
          <span className="hero-field-label hero-bill-label"><label htmlFor="hero-policy">Bill or reform</label>
            {menuState === "PA" && <a href={`${BASE}new-bills/#pa-proposals`}>6 proposals to watch</a>}
          </span>
          <select id="hero-policy" className={`hero-select${choice ? " hero-select-active" : ""}`} value={choice?.id ?? ""} disabled={!answers}
            onChange={(e) => { endHold(); autoBill.current = false; setChoiceId(e.target.value || null); billPicked.current = !!e.target.value; setSwitchNote(null); }} aria-describedby={pickerNote ? "hero-bill-note" : undefined}>
            <option value="">{answers ? "Choose a bill or reform" : pickerNote ?? "Loading"}</option>
            {menu.lead.length > 0 && <optgroup label="Accessory dwelling unit bills">
              {menu.lead.map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </optgroup>}
            {menu.scenarios.some((c) => c.kind === "bill") && <optgroup label="Other bills, shown as scenarios">
              {menu.scenarios.filter((c) => c.kind === "bill").map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
            </optgroup>}
            <optgroup label="Benchmark reforms, shown as scenarios">
              {menu.scenarios.filter((c) => c.kind !== "bill").map((b) => <option key={b.id} value={b.id}>{b.label}{b.not_available ? " (unavailable)" : ""}</option>)}
            </optgroup>
          </select>
          {pickerNote && <span className="visually-hidden" id="hero-bill-note">{pickerNote}.</span>}
        </div>
        <label className="hero-field hero-field-economy">
          <span className="hero-field-label">Economy</span>
          <select className="hero-select" value={econ} onChange={(e) => { endHold(); setEconomy(e.target.value as Economy); }}>
            {ECONOMIES.map((e) => <option key={e} value={e} disabled={!!choice && !choice.conditions[e]}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <div className="hero-topbar-actions">
          <a className="hero-btn hero-btn-primary" href={selectedView} aria-describedby="hero-full-note">{detailHref ? "Local result" : "Full result"}</a>
          <span className="visually-hidden" id="hero-full-note">{detailHref ? "Open the selected area in Workspace." : full.note}</span>
          {/* judging panel: the bill-text check, one tap from the front page; the upload lane's mount point: Pennsylvania
              (and the national view) links to the upload, other states say it is Pennsylvania only */}
          {(sel === "US" || sel === "PA") && <a className="hero-btn hero-btn-ghost hero-test-bill" href={paUploadHref(BASE, sel === "PA" ? choice?.id : null)}>Test your bill text</a>}
          {/* bill reader lane: every other state reads a bill's clauses and levers, with no figure (Paul's ruling) */}
          {sel !== "US" && sel !== "PA" && <a className="hero-btn hero-btn-ghost hero-test-bill" href={`${BASE}bill/?state=${sel}`} data-clause-link={sel}>Read your bill's clauses</a>}
        </div>
      </div>

      {flat ? (
        <div className="hero-flat">
          <p className="hero-flat-note" role="status">{flat}</p>
          <div className="hero-flat-cards">
            {card}
            {localPanel ?? (<HeroPanel answer={answer} shown={!!answer} onHow={() => setHow(true)} onFind={null} findLabel="" ctx={ctx} coverage={coverageLine(scorecard)} billStatus={died} share={<>{shareState && answer ? <><ShareCard input={shareState} /><PermitScope answers={shareState.answers} choice={shareState.choice} /><ReporterQuestions input={shareState} /></> : null}{uploadNote}</>} />)}
          </div>
          <div className="hero-flat-map">
            <NationalMap key={sel} />
          </div>
        </div>
      ) : (
        <div className="hero-stage" data-first={readParam("bill") || choice ? "answer" : "map"}>
          <div ref={el} className="hero-map" role="group"
            aria-label={sel === "US" ? "Map of the United States, its surface raised by each state's current-law five-year path per square mile." : `Map of ${stateName}${choice && drawable ? ` ${levelLabel.label.toLowerCase()}, its surface raised by the median added homes in each area under ${choiceName(choice)}. Find a ${levelLabel.one} lists every area with its figure` : ""}.`} />
          {mapReady && map.current && sel !== "US" && panelShown && <MapGuide map={map.current}
            counties={areaGeo.counties.features} points={points.counties} padding={freePadding}
            selection={pin ? { point: pin, name: pickedName.replace(/^State /, "") } : null} />}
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
          {localPanel ?? (<HeroPanel answer={answer} shown={panelShown} onHow={() => setHow(true)} onFind={drawable ? () => setFind(true) : null} findLabel={`Find a ${levelLabel.one}`} ctx={ctx} coverage={coverageLine(scorecard)} billStatus={died} share={<>{shareState && answer ? <><ShareCard input={shareState} /><PermitScope answers={shareState.answers} choice={shareState.choice} /><ReporterQuestions input={shareState} /></> : null}{uploadNote}</>} />)}
          {sel !== "US" && levels.length > 0 && <div className="hero-map-tools">
            <button type="button" className="hero-place-search" aria-haspopup="dialog" onClick={() => { endHold(); setFind(true); }}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15.5 15.5 6 6"/></svg>
              Find a {levelLabel.one} by name{((sel === "PA" && munis?.length) || otherPlaces) ? " or town" : ""}
            </button>
            <div className="hero-toggle hero-card" role="group" aria-label="Areas">
              {LEVELS.filter((l) => levels.includes(l.id)).map((l) => ({ ...l, label: levelTabLabel(sel, l.id, l.label) })).map((l) => (
                <button key={l.id} type="button" aria-pressed={level === l.id} disabled={!!choice && withFigures.length > 0 && !withFigures.includes(l.id)} onClick={() => { endHold(); setLevel(l.id); setPicked(null); }}>{l.label}</button>
              ))}
            </div>
          </div>}
          {sel !== "US" && <div className="hero-dock">
            <div className="hero-legend hero-card">
              {mapReady && stateBounds.has(sel) && <div className="map-zoom" role="group" aria-label="Map controls">
                <button type="button" onClick={() => zoom(-1)} aria-label="Zoom out" title="Zoom out">−</button>
                <button type="button" onClick={() => zoom(1)} aria-label="Zoom in" title="Zoom in">+</button>
                <button type="button" onClick={fitState} aria-label={`Fit ${stateName} on the map`}>Fit state</button>
              </div>}
              {choice && drawable && anyAbove
                ? <><div className="hero-legend-key"><p className="hero-legend-title">Added homes by {levelLabel.one}</p><span className="hero-heat-ramp" aria-hidden="true"><span>Fewer</span><span>More</span></span></div><p className="hero-legend-line">Select a {levelLabel.one} to see its estimate and range. Very small or zero estimates are uncolored.</p>
                <details className="hero-map-key"><summary>How to read the map</summary>
                  <p>{legendLine}</p>
                  {levelWhy && level === levelAsked && <p>{levelWhy}</p>}
                </details></>
                : !choice && pages && !NO_DISTRICTS.has(sel) ? <p className="hero-legend-line">Choose a bill or reform to see additional homes by {levelLabel.one}.</p>
                : !choice && levels.length ? <p className="hero-legend-line">Point at an area for its name; the card gives the statewide answer.</p> : null}
              {notYet && <p className="hero-legend-note" data-not-yet={sel}>{notYet}</p>}
              {NO_DISTRICTS.has(sel) && membersRec && membersRec !== "failed" && <StateMembers f={membersRec} noDistrictMap heading={`Represented on the Council of the ${stateName.replace(/^the /i, "")} by`} />}
              {levelWhy && (level !== levelAsked || !anyAbove) && <p className="hero-legend-why">{levelWhy}</p>}
              {areaNote && <p className="hero-legend-note">{areaNote}</p>}
              {missingLevels.map((g) => <p key={g} className="hero-legend-note">{g.replace(/; the statewide answer is shown.*$/, ".")}</p>)}
            </div>
          </div>}
          {sel === "US" && <div className="hero-dock hero-dock-us"><div className="hero-legend hero-card"><span className="hero-heat-ramp" aria-hidden="true"><span>Fewer</span><span>More</span></span><p className="hero-legend-line">{legendLineUS}</p></div></div>}
          {sel === "US" && <p className="hero-inset-note">Alaska and Hawaii are drawn in the lower left, not to scale or position.</p>}
        </div>
      )}

      <HowDialog open={how} onClose={() => setHow(false)} answers={answers} choice={choice} economy={econ} areas={areas} fullHref={full.href} />
      <FindDialog open={find} onClose={() => setFind(false)} areas={areas} names={findNames} onPick={pickArea} levelLabel={`${levelLabel.label} of ${stateName}`} title={`Find a ${levelLabel.one}`} alreadyLaw={choice?.already_law ?? null}
        places={sel === "PA" && munis?.length ? { counties: [...countyNames].map(([id, name]) => ({ id, name })), munis, level, one: levelLabel.one } satisfies FindPlaces
          : otherPlaces ? { counties: otherPlaces.counties, munis: otherPlaces.munis, countyDistricts: otherPlaces.countyDistricts, level, one: levelLabel.one } satisfies FindPlaces : null} />
    </div>
  );
}

/** The furthest zoom out: the whole country (the lower 48 and the Alaska and Hawaii insets) in the free space, with a
 *  little slack so the tilted national view still fits. Set on load and on every resize. */
function limitZoomOut(m: MlMap, mapEl: HTMLElement | null): void {
  const cam = m.cameraForBounds(US_BOUNDS, { padding: freePadding(mapEl, false) });
  if (cam?.zoom === undefined) return;
  m.setMinZoom(Math.max(0, cam.zoom - 0.25));
}

/**
 * Fit the state between the search row and the legend. When a place is open,
 * reserve its column instead. At narrow widths the controls sit outside the map.
 */
function freePadding(mapEl: HTMLElement | null, useDock = true): Pad {
  const margin = 24;
  if (!mapEl || !wide()) return { top: 28, bottom: 28, left: 20, right: 20 };
  const r = mapEl.getBoundingClientRect();
  const box = (sel: string) => { const n = document.querySelector<HTMLElement>(sel); const b = n?.getBoundingClientRect(); return b && b.width > 0 ? b : null; };
  const top = (useDock && box(".hero-map-tools")) || box(".hero-topbar");
  const right = [box(".hero-panel"), box(".hero-prompt")].filter((b): b is DOMRect => !!b).reduce((a, b) => Math.min(a, b.left), r.right);
  const dock = useDock ? box(".hero-dock:not(.hero-dock-us)") : null;

  // A tilted state projects its near edge beyond the flat bounds.
  const visibleWidth = right - r.left;
  const tilted = useDock;
  const west = tilted ? Math.max(margin, visibleWidth * .13) : margin;
  const east = tilted ? Math.max(margin, visibleWidth * .055) : margin;
  const foot = dock ? Math.min(r.bottom - dock.top, r.height * .25) : 16;
  return {
    top: Math.max(margin, (top ? top.bottom - r.top : 0) + margin),
    right: Math.max(margin, r.right - right + east),
    left: west,
    bottom: margin + foot,
  };
}
