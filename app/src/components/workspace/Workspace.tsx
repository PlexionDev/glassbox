import { rangeBetween } from "../../../lib/knownFacts.ts";
import { StateOptions, CompactState } from "../StateOptions.tsx";
import { PaHousing } from "../PaHousing.tsx";
import { PaPolicyContext } from "../PaPolicyContext.tsx";
import { PennsylvaniaNotices } from "../PennsylvaniaNotices.tsx";
/**
 * The workspace (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 2 to 8), /workspace/: one live view with linked areas: the
 * question bar (State, Geography, Policy, Economy), the answer sentence, the timeline (Section 3), the policy levers
 * (Section 7, Phase F), the results (Section 8, Phase F), the map with the place list and the ranked list (Section 4,
 * Phase D), the funnel and the outputs. Choosing an area by clicking the map, from the place list, from the ranked list or
 * in the question bar scopes every panel to it. Each panel keeps the file and pointer it reads for the area in scope
 * (lib/scope.ts panelSources) behind its "Show sources" button (and the bar's "Show all sources"); every figure also
 * carries its exact source on hover. Internal codes are put in plain words on screen and kept in the sources view.
 * The whole view, lever settings included, is kept in the address (shareable).
 * Pennsylvania: every figure comes from app/public/bundles/pa (answers.json through the app's reader; history.json,
 * workspace.json, funnel_geo, pencils and levers.json, checked by the Rules Gate's number check). A changed lever is "your
 * assumptions" everywhere it shows, with one click back to official (lib/levers.ts). New Hampshire, where its outputs
 * exist: the state's figures from its answer bundle (parseAnswers) and its districts' from its district bundle
 * (loadBundle); the rest reads "not available". The national view reads app/public/bundles/hero.json. Accuracy rows
 * come from app/public/bundles/accuracy.json (the approved calibration card).
 */
import { OtherEstimates } from "../OtherEstimates.tsx";
import { otherEstimates } from "../../../lib/otherEstimates.ts";
import { useEffect, useMemo, useState } from "react";
import { ECONOMY_LABEL, TOD_LAND_PRICE, zoningLine, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import type { Bundle, Chamber } from "../../../lib/contract.ts";
import { fetchReader, loadBundle } from "../../../lib/loader.ts";
import { formatCount } from "../../../lib/stats.ts";
import { DISTRICT_CAVEAT, DISTRICT_SPLIT_LINE, showDistrictCaveat, statFor } from "../../../lib/select.ts";
import {
  E191_NOTE, MAP_LEVELS, MEASURES, NOT_AVAILABLE, REACH_READINGS, UNCERTAIN_REACH, WORKSPACE_STATES, areaCsv, forecastReach, levelsFor, nhAreaRows, paAreaRows, panelSources, policyCsvRows, uncertainReachText, stateRows, workspaceStates,
  type AreaRow, type HeroFile, type MapLevel, type Measure, type Place, type StateAbbr,
} from "../../../lib/scope.ts";
import {
  GEO_KINDS, POLICIES_BY_STATE, citeSource, forecastFor, geoName, historyFor, parseView, plainText, triple, viewQuery,
  type Cite, type Geo, type GeoKind, type HistoryFile, type PolicyId, type Q, type View, type WorkspaceFile,
} from "../../../lib/workspace.ts";
import { evidenceLabels, f5SettingKey, leversQuery, loadLevers, overlayWorkspace, parseLevers, resolveLevers, resultLabel, type LeversFile, type Resolved, type Settings } from "../../../lib/levers.ts";
import { MEDIANS_NOTE, answerLine, knownPlain, workspaceCaveats } from "../../../lib/results.ts";
import { KnownFacts } from "../KnownFacts.tsx";
import { backtests, bustCoverage, censusBasis, lowerEstimates, parseDisplayFigures, stateCoverage, type DisplayFiguresFile } from "../../../lib/displayFigures.ts";
import { BustCoverage, LowerEstimates, useLockedAdu } from "./RangeContext.tsx";
import { ResultLabel, carriesHeldOut, lawFolds } from "../ResultLabel.tsx";
import { SCENARIO_NOTE, isDemoted, resultLabel as plainLabel } from "../../../lib/resultLabels.ts";
import { CaveatLine } from "./CaveatLine.tsx";
import { DOC_KINDS } from "../../../lib/outputs/generate.ts";
import { namedCodes, plainCodes } from "../../../lib/plain.ts";
import type { AccuracyFile } from "../../../lib/accuracy.ts";
import { useAnswers, useStateIndex } from "../useAnswers.ts";
import { fiscalFolderOf, gradeShort } from "../../../lib/coverage.ts";
import { diedLine } from "../hero/rulings.ts";
import { Chapter, ChapterControls } from "./Chapters.tsx";
import { ShareCard } from "../ShareCard.tsx";
import { PermitScope } from "../PermitScope.tsx";
import { membersFor } from "../../../lib/members.ts";
import { labelPoint } from "../../../lib/hero.ts";
import { FREEZE, freezeLabel, tagFor } from "../../../lib/freeze.ts";
import { Funnel, f5Setting, f5Views, useF5 } from "./Funnel.tsx";
import { NhPencils } from "./NhPencils.tsx";
import { Timeline } from "./Timeline.tsx";
import { districtBaseline } from "../../../lib/districtBaselines.ts";
import { ScopePanel } from "./ScopePanel.tsx";
import { LeverPanel } from "./LeverPanel.tsx";
import { Results, type CompareSide } from "./Results.tsx";
import { GlobalSourcesToggle, PanelSources, SourcesContext } from "./Sources.tsx";
import { stateQuery } from "../url.ts";
import { areasFor, statesOf, type GFC, type WsGeo } from "./WorkspaceMap.tsx";
import { RangesNote } from "../RangesNote.tsx";
import { FiscalPanel } from "../FiscalPanel.tsx";
import { parseFiscal, type FiscalBundle } from "../../../lib/fiscal.ts";
import { nhTurnRows, paTurnRows, parseMarket, type MarketBundle } from "../../../lib/market.ts";
import { MarketPanel } from "./MarketPanel.tsx";
import { BaselineLawsPanel } from "../BaselineLawsPanel.tsx";
import { BillWatchList, EncodedBillStatus } from "../BillWatchList.tsx";
import { parseBillWatch, billTitle, type BillWatchFile } from "../../../lib/billWatch.ts";
import { OwnScenario } from "../OwnScenario.tsx";
import { AmendBench } from "../AmendBench.tsx";
import { FiscalNoteDownload } from "../FiscalNote.tsx";
import { OfflineStatus } from "../OfflineStatus.tsx";
import { BillUpload, ClauseReading, UploadAvailability, partsForFigure, readerTitle, type MappedBill } from "../BillUpload.tsx";
import { ScenarioStack } from "../ScenarioStack.tsx";
import { DistrictMembers, useMembers } from "../DistrictMembers.tsx";
import { PARTIAL_LABEL, figureGate, mappedLabel } from "../../../lib/billMapper.ts";
import { useCombos } from "../CombinedPanel.tsx";
import { ownQuery, parseOwn, type OwnState } from "../../../lib/ownScenario.ts";
import { HeaderLinks } from "../SiteHeader.tsx";
import { selectionLinks } from "../selectionLinks.ts";
import { NotCovered, askedState } from "../NotCovered.tsx";

const BASE = import.meta.env.BASE_URL;
const ECONOMIES: Economy[] = ["typical", "expansion", "downturn"];

function ResultRange({ q, source }: { q: Q; source: string }) {
  const [lo, mid, hi] = q;
  if (hi <= lo || mid < lo || mid > hi) return null;
  const x = 8 + 584 * (mid - lo) / (hi - lo);
  return (
    <figure className="ws-interval" data-src={source}>
      <figcaption>Additional homes permitted <span>Middle estimate <strong>{formatCount(mid)}</strong></span></figcaption>
      <div>
        <span>{formatCount(lo)}</span>
        <svg viewBox="0 0 600 24" preserveAspectRatio="none" aria-hidden="true">
          <path d="M8 12H592" className="ws-range-line" />
          <path d="M8 5V19 M592 5V19" className="ws-range-cap" />
          <path d={`M${x} 0V24`} className="ws-range-mark" />
        </svg>
        <span>{formatCount(hi)}</span>
      </div>
    </figure>
  );
}

function CopyView() {
  const [message, setMessage] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setMessage("Link copied");
    } catch { setMessage("Copy the address from your browser"); }
  };
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => setMessage(""), 3800);
    return () => window.clearTimeout(timer);
  }, [message]);
  return <button type="button" className="ws-share" aria-live="polite" onClick={() => void copy()}>{message || "Copy link"}</button>;
}

function billShort(label: string): string {
  return label.replace(/\s*\(.*\)\s*$/, "");
}
const isMiddle = (id: PolicyId) => id === "hb2185" || id === "middle";
const defaultLevel = (s: StateAbbr, list: typeof WORKSPACE_STATES = WORKSPACE_STATES): MapLevel => (s === "PA" ? "county" : levelsFor(s, list).find((l) => l === "house" || l === "senate") ?? "states");
function readLevel(s: StateAbbr, kind: GeoKind): MapLevel {
  const p = new URLSearchParams(window.location.search).get("map") as MapLevel | null;
  if (kind !== "state") return kind;
  return p && levelsFor(s).includes(p) ? p : defaultLevel(s);
}
function readMeasure(): Measure | null {
  const p = new URLSearchParams(window.location.search).get("measure");
  return MEASURES.some((m) => m.id === p) ? (p as Measure) : null;
}
function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const qText = (q: Q | null) => q ? <><strong>{formatCount(q[1])}</strong> homes, {rangeBetween(formatCount(q[0]), formatCount(q[2]))}</> : <span className="ws-na">{NOT_AVAILABLE}</span>;

/**
 * Front lane (Paul, 2026-12-10): an address naming a state the workspace does not have (/workspace/?state=NJ) used to
 * open Pennsylvania without a word. It now shows the question bar's State menu and the availability panel; choosing a
 * state opens its workspace.
 */
export function Workspace() {
  // D-535: every state in the site index opens here (bundles/index.json), not only Pennsylvania and New Hampshire
  const { index } = useStateIndex();
  const list = index ? workspaceStates(index) : workspaceStates(null).slice().sort((a, b) => a.name.localeCompare(b.name, "en"));
  const [asked, setAsked] = useState<string | null>(() => askedState(new URLSearchParams(window.location.search).get("state")));
  const away = asked && !list.some((s) => s.abbr === asked) ? asked : null;
  if (away && !index) return <main className="ws" id="main"><p aria-live="polite" className="ws-note">Loading the workspace.</p></main>;
  if (!away) return <WorkspaceView list={list} grades={index} />;
  const open = (abbr: string) => { window.history.replaceState(null, "", `${window.location.pathname}?state=${abbr}`); setAsked(abbr); };
  return (
    <>
    <HeaderLinks destinations={{}} query={stateQuery(away)} />
    <div className="ws" id="main">
      <header className="ws-bar" aria-label="Question">
        <label className="ws-field"><span>State</span>
          <select value={away} onChange={(e) => open(e.target.value)}>
            <option value={away} disabled>Choose a state</option>
            <StateOptions rows={index?.states ?? list} />
          </select>
        </label>
      </header>
      <main id="ws-answer">
        <NotCovered abbr={away} page="The workspace" covered={list} hrefFor={(a) => `${BASE}workspace/?state=${a}`} h1 />
      </main>
    </div>
    </>
  );
}

function WorkspaceView({ list, grades }: { list: typeof WORKSPACE_STATES; grades: ReturnType<typeof useStateIndex>["index"] }) {
  const pa = useAnswers("pa");
  const [hist, setHist] = useState<HistoryFile | null>(null);
  const [ws, setWs] = useState<WorkspaceFile | null>(null);
  const [lv, setLv] = useState<LeversFile | null>(null);
  const [acc, setAcc] = useState<AccuracyFile | null>(null);
  const [geo, setGeo] = useState<WsGeo | null>(null);
  const [hero, setHero] = useState<HeroFile | null>(null);
  // D-535: the district bundle of the state in scope when it is not Pennsylvania (undefined while loading; null: none)
  const [nhB, setNhB] = useState<Bundle | null | undefined>(undefined);
  const [err, setErr] = useState<string | null>(null);
  const [fiscal, setFiscal] = useState<FiscalBundle | null>(null);
  const [fiscalErr, setFiscalErr] = useState<string | null>(null);
  // D-416: New Hampshire's public budgets (bundles/nh/fiscal.json) in its workspace too
  const [nhFiscal, setNhFiscal] = useState<FiscalBundle | null>(null);
  const [nhFiscalErr, setNhFiscalErr] = useState<string | null>(null);
  const [market, setMarket] = useState<MarketBundle | null>(null);
  const [marketErr, setMarketErr] = useState<string | null>(null);
  const [figs, setFigs] = useState<DisplayFiguresFile | null>(null);
  const adu = useLockedAdu();
  const [allSources, setAllSources] = useState(false);
  // D-442: the bill watch (bills/watch.py) for the Policy picker; if it fails to load, the picker shows no watch line
  const [watch, setWatch] = useState<BillWatchFile | null>(null);
  const combos = useCombos("pa");
  const [membersState, setMembersState] = useState<string>("PA");
  const members = useMembers(membersState);
  useEffect(() => {
    const r = fetchReader(`${BASE}bundles/pa`);
    const fail = (e: unknown) => setErr(String(e));
    r.json("history.json").then((x) => setHist(x as HistoryFile)).catch(fail);
    r.json("workspace.json").then((x) => setWs(x as WorkspaceFile)).catch(fail);
    loadLevers((p) => r.json(p)).then(setLv).catch(fail);
    fetchReader(`${BASE}bundles`).json("accuracy.json").then((x) => setAcc(x as AccuracyFile)).catch(fail);
    fetchReader(`${BASE}bundles`).json("hero.json").then((x) => setHero(x as HeroFile)).catch(fail);
    fetchReader(`${BASE}hero`).json("geo.json").then((x) => setGeo(x as WsGeo)).catch(fail);
    r.json("fiscal.json").then((x) => setFiscal(parseFiscal(x))).catch((e: unknown) => setFiscalErr(String(e)));
    fetchReader(`${BASE}bundles`).json("market.json").then((x) => setMarket(parseMarket(x))).catch((e: unknown) => setMarketErr(String(e)));
    // D-360: lower estimates and bust-window coverage beside the ranges; if the file fails to load, those lines are left out
    fetchReader(`${BASE}bundles`).json("bill_watch.json").then((x) => setWatch(parseBillWatch(x))).catch(() => setWatch(null));
    fetchReader(`${BASE}bundles`).json("display_figures.json").then((x) => setFigs(parseDisplayFigures(x))).catch(() => setFigs(null));
  }, []);
  const lastYear = ws ? ws.forecast_years[ws.forecast_years.length - 1]! : 2031;
  const [rawView, setView] = useState<View>(() => parseView(window.location.search, 2031));
  // front lane (judging panel): "Test your bill text" on the map opens /workspace/?state=PA&upload=1 (paUploadHref, the
  // upload lane's address; #test-bill from earlier links does the same); the section is opened, scrolled to and its
  // text box focused once the workspace has loaded
  const [testBill] = useState(() => window.location.hash === "#test-bill");
  const [user, setUser] = useState<Settings>(() => parseLevers(window.location.search));
  const [cmp, setCmp] = useState<string>(() => new URLSearchParams(window.location.search).get("cmp") ?? "");
  // D-442: your own scenario (kept in the address) and your mapped bill (kept in this browser only)
  const [own, setOwn] = useState<OwnState | null>(() => parseOwn(window.location.search));
  const [mapped, setMapped] = useState<MappedBill | null>(null);
  // upload lane: upload=1 (the link from other states) opens "Map a bill's text" and scrolls to it
  const [uploadOpen] = useState(() => new URLSearchParams(window.location.search).get("upload") === "1");
  // the amendment bench: amend=1 opens it
  const [amendOpen] = useState(() => new URLSearchParams(window.location.search).get("amend") === "1");
  const [uploadScrolled, setUploadScrolled] = useState(false);
  // the section stays open once opened: clearing the text does not collapse it (only the user's own toggle does)
  const [uploadShown, setUploadShown] = useState(uploadOpen || testBill);
  useEffect(() => {
    if (!uploadOpen || uploadScrolled) return;
    // the leading card (its scroll margin clears the sticky question bar), or elsewhere the upload section itself
    const el = document.getElementById("ws-own") ?? document.getElementById("ws-upload");
    if (el) { el.scrollIntoView(); setUploadScrolled(true); }
  });
  const st = rawView.state as StateAbbr;
  useEffect(() => setMembersState(st), [st]);
  // D-535: the answer, district and public-budget bundles of the state in scope when it is not Pennsylvania
  const folder = st.toLowerCase();
  const stName = list.find((s) => s.abbr === st)?.name ?? st;
  const nhA = useAnswers(st === "PA" ? null : folder);
  const hasDistricts = levelsFor(st, list).some((l) => l === "house" || l === "senate");
  useEffect(() => {
    let live = true;
    setNhB(undefined);
    if (st === "PA") return () => { live = false; };
    if (hasDistricts) loadBundle(fetchReader(`${BASE}bundles/${folder}/districts`)).then((b) => live && setNhB(b)).catch((e: unknown) => live && setErr(String(e)));
    else setNhB(null);
    return () => { live = false; };
  }, [st, folder, hasDistricts]);
  // public budgets only where the site index says the state has them; otherwise the panel says none are worked out
  const fiscalFolder = st === "PA" ? null : grades ? fiscalFolderOf(st, grades) : folder;
  useEffect(() => {
    let live = true;
    setNhFiscal(null); setNhFiscalErr(null);
    if (fiscalFolder) fetchReader(`${BASE}bundles/${fiscalFolder}`).json("fiscal.json").then((x) => live && setNhFiscal(parseFiscal(x))).catch((e: unknown) => live && setNhFiscalErr(String(e)));
    return () => { live = false; };
  }, [fiscalFolder]);
  const [levelRaw, setLevel] = useState<MapLevel>(() => readLevel(st, rawView.geo.kind));
  // the address may name a level this state does not have (read before the index): fall back to its default
  const level: MapLevel = levelRaw === "states" || levelsFor(st, list).includes(levelRaw) ? levelRaw : defaultLevel(st, list);
  const grade = grades?.states.find((s) => s.abbr === st)?.grade ?? null;
  // Start with the published baseline when no policy is selected. A single state's
  // bill cannot describe the effect of a reform in the rest of the country.
  const [requestedMeasure, setMeasure] = useState<Measure | null>(readMeasure);
  const localDistrict = st !== "PA" && level !== "states";
  const measure: Measure = rawView.policy === "current" ? "current"
    : localDistrict && requestedMeasure === "share" ? "added"
    : requestedMeasure ?? (level === "states" ? "current" : "added");
  const changeLevel = (l: MapLevel) => { setLevel(l); setNationalPick(null); if (l !== level) setMeasure(null); };
  const [nationalPick, setNationalPick] = useState<string | null>(null);
  useEffect(() => {
    const lq = st === "PA" ? leversQuery(rawView.policy, user) : "";
    const extra = `${level !== (rawView.geo.kind === "state" ? defaultLevel(st) : rawView.geo.kind) ? `&map=${level}` : ""}${measure !== "added" || level === "states" ? `&measure=${measure}` : ""}${lq ? `&${lq}` : ""}${cmp ? `&cmp=${cmp}` : ""}${st === "PA" && own ? `&${ownQuery(own)}` : ""}`;
    window.history.replaceState(null, "", `${window.location.pathname}${viewQuery(rawView, lastYear)}${extra}${/^#(?:src|ws)-[\w-]+$/.test(window.location.hash) ? window.location.hash : ""}`);
  }, [rawView, lastYear, level, measure, st, user, cmp, own]);
  const set = (p: Partial<View>) => setView((v) => ({ ...v, ...p }));
  const setPolicy = (p: PolicyId) => { setUser({}); set({ policy: p }); setMeasure(null); };
  const scopeTo = (g: Geo) => { set({ geo: g }); setNationalPick(null); if (g.kind !== "state") changeLevel(g.kind); };
  const switchState = (s: StateAbbr) => {
    setUser({});
    setView((v) => ({ ...v, state: s, geo: { kind: "state", id: null }, policy: POLICIES_BY_STATE[s]!.includes(v.policy) ? v.policy : "current" }));
    setLevel(defaultLevel(s, list)); setNationalPick(null); setMeasure(null);
  };

  const answers: AnswersFile | null = st === "PA" ? pa.answers : nhA.answers;
  const districtNames = useMemo(() => {
    const out: Record<string, string> = {};
    if (geo) for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) out[`${ch}:${String(f.properties.id)}`] = String(f.properties.name);
    if (nhB) for (const d of nhB.districts) out[`nh-${d.chamber}:${d.district}`] = d.name;
    return out;
  }, [geo, nhB]);
  const nhAreas = useMemo(() => {
    const out: Record<Chamber, GFC> = { house: { type: "FeatureCollection", features: [] }, senate: { type: "FeatureCollection", features: [] } };
    for (const f of nhB?.geometry?.features ?? []) out[f.properties.chamber].features.push({ type: "Feature", geometry: f.geometry, properties: { id: f.properties.district, name: districtNames[`nh-${f.properties.chamber}:${f.properties.district}`] ?? f.properties.district } });
    return out;
  }, [nhB, districtNames]);

  // D-392: the freeze-5 funnel, Pencils and lens bundles for the area in scope (the legacy funnel shows while they are absent)
  const f5 = useF5(rawView.state === "PA" ? rawView.geo : null);

  const otherReady = st === "PA" || (!!nhA.answers && nhB !== undefined);
  const ready = !!(pa.answers && otherReady && answers && hist && ws && geo && hero && lv && acc);
  // The text reader and the separate result card can both be open. Label the
  // active section without changing the stored policy or putting a draft in the URL.
  const [readerVisible, setReaderVisible] = useState(false);
  const readerOpen = st === "PA" && uploadShown;
  useEffect(() => {
    const reader = ready && readerOpen ? document.getElementById("ws-upload") : null;
    if (!reader || typeof IntersectionObserver === "undefined") {
      setReaderVisible(false);
      return;
    }
    const toolbar = document.querySelector(".ws-tools");
    const top = Math.round(toolbar?.getBoundingClientRect().bottom ?? 0);
    const observer = new IntersectionObserver(([entry]) => setReaderVisible(!!entry?.isIntersecting),
      { rootMargin: `-${top}px 0px -32px 0px` });
    observer.observe(reader);
    return () => observer.disconnect();
  }, [ready, readerOpen]);
  const readingBill = readerOpen && readerVisible;
  useEffect(() => {
    if (!(testBill || uploadOpen) || !ready) return;
    const t = window.setTimeout(() => {
      const d = document.getElementById("ws-upload");
      (document.getElementById("ws-own") ?? d)?.scrollIntoView({ block: "start" });
      d?.querySelector<HTMLTextAreaElement>("textarea")?.focus({ preventScroll: true });
    }, 50);
    return () => window.clearTimeout(t);
  }, [testBill, uploadOpen, ready]);
  if (err || pa.error || nhA.error) return <main className="ws" id="main"><p role="alert" className="ws-note">The workspace could not load its files. Try reloading the page.</p></main>;
  if (!pa.answers || !otherReady || !answers || !hist || !ws || !geo || !hero || !lv || !acc) return <main className="ws" id="main"><p aria-live="polite" className="ws-note">Loading the workspace.</p></main>;

  const nh = nhA.answers;
  const places: Place[] = [{ kind: "state", id: null, name: st === "PA" ? "Pennsylvania" : stName, kindLabel: "State" }];
  if (st === "PA") {
    for (const f of areasFor(geo, "county").features) places.push({ kind: "county", id: String(f.properties.id), name: String(f.properties.name), kindLabel: "County" });
    for (const ch of ["house", "senate"] as const) for (const f of geo.districts[ch].features) places.push({ kind: ch, id: String(f.properties.id), name: String(f.properties.name), kindLabel: ch === "house" ? "House district" : "Senate district" });
  } else {
    for (const ch of ["house", "senate"] as const) for (const f of nhAreas[ch].features) places.push({ kind: ch, id: String(f.properties.id), name: String(f.properties.name), kindLabel: ch === "house" ? "House district" : "Senate district" });
  }
  places.sort((a, b) => (a.kind === "state" ? -1 : b.kind === "state" ? 1 : a.kind === b.kind ? a.name.localeCompare(b.name, "en", { numeric: true }) : GEO_KINDS.findIndex((g) => g.id === a.kind) - GEO_KINDS.findIndex((g) => g.id === b.kind)));
  // an address naming an area that is not in the list shows the whole state (never a made-up area)
  const known = rawView.geo.kind === "state" || places.some((p) => p.kind === rawView.geo.kind && p.id === rawView.geo.id);
  const view: View = known ? rawView : { ...rawView, geo: { kind: "state", id: null } };
  const choice: Choice | null = view.policy === "current" ? null : answers.choices.find((c) => c.id === view.policy) ?? null;
  const policyLabel = choice ? billShort(choice.label) : null;
  const fy = ws.forecast_years;
  const period = `${fy[0]} to ${fy[fy.length - 1]}`;
  const district = view.geo.kind === "house" || view.geo.kind === "senate";
  const name = st === "PA" ? geoName(hist, view.geo, districtNames)
    : view.geo.kind === "state" ? stName : districtNames[`nh-${view.geo.kind}:${view.geo.id}`] ?? `District ${view.geo.id}`;
  const kindLabel = GEO_KINDS.find((g) => g.id === view.geo.kind)!;
  const nhChoiceIndex = choice && nh ? nh.choices.findIndex((c) => c.id === choice.id) : -1;
  const localBaseline = districtBaseline(st, view.geo.kind, view.geo.id, view.economy);
  const src = panelSources(st, view.geo, view.policy, view.economy, { nhChoiceIndex, name: stName, districtSource: localBaseline?.src });

  // ------------------------------------------------ levers (Phase F): official, or your assumptions
  const resolved: Resolved = st === "PA" ? resolveLevers(lv, view.policy, user) : { kind: "official" };
  const yours = resolved.kind !== "official";
  const wsE: WorkspaceFile = st === "PA" ? overlayWorkspace(ws, lv, view.policy, resolved) : ws;
  const reset = () => setUser({});
  const badge = <p className={`ws-badge ${yours ? "ws-badge-yours" : "ws-badge-official"}`} data-yours={yours ? "true" : "false"}>{resultLabel(resolved)}</p>;
  const backToOfficial = yours ? <button type="button" className="ws-more ws-reset" onClick={reset} data-reset="levers">Back to official</button> : null;

  const reachReading = st === "PA" ? REACH_READINGS[view.policy] ?? null : null;
  const caveatsHere = workspaceCaveats(choice, view.economy, { extra: choice && isMiddle(view.policy) ? [E191_NOTE] : [], reachNote: reachReading?.note ?? null });
  const districtNote = district ? st === "PA"
    ? view.policy === "tod"
      ? "District figures: each county's simulated transit homes are split over its district parts by the homes near major stops, the same basis as the funnel, so a district with no station area gets none."
      : DISTRICT_SPLIT_LINE
    : nhB ? `${plainCodes((nhB.manifest.note ?? "").split(". ")[0] ?? "")}.${showDistrictCaveat(nhB.manifest) ? ` ${plainCodes(DISTRICT_CAVEAT)}.` : ""}` : null
    : null;

  // ------------------------------------------------ map and lists (Phase D)
  const levels = levelsFor(st, list);
  const rows: AreaRow[] = level === "states" ? stateRows(hero, wsE, nh, st, view.policy, view.economy, measure)
    : st === "PA" ? paAreaRows(wsE, districtNames, level, view.policy, view.economy, measure)
    : (level === "house" || level === "senate") && nhB ? nhAreaRows(nhB, level, view.policy, view.economy, measure, { abbr: st, name: stName }, id => districtBaseline(st, level, id, view.economy)) : [];
  const areas: GFC = level === "states" ? statesOf(geo) : st === "PA" ? areasFor(geo, level) : level === "house" || level === "senate" ? nhAreas[level] : { type: "FeatureCollection", features: [] };
  const selId = level === "states" ? nationalPick ?? st : view.geo.kind === level ? view.geo.id : null;
  const onPickArea = (id: string) => {
    if (level !== "states") { scopeTo({ kind: level, id }); return; }
    const s = list.find((x) => x.abbr === id);
    if (s) { if (s.abbr !== st) switchState(s.abbr); else { set({ geo: { kind: "state", id: null } }); changeLevel(defaultLevel(s.abbr, list)); } }
    else setNationalPick(id);
  };
  const picked = nationalPick ? rows.find((r) => r.id === nationalPick) ?? null : null;
  const levelNote = level === "states"
    ? (picked?.id === "MT" ? "Montana is not covered." : measure === "current"
      ? view.economy === "typical" ? "Select a state to explore its results. Montana is not covered." : "The full national comparison uses the typical economy."
      : `Only ${stName} has this selection. Choose current law to compare states.`)
    : st !== "PA" ? "District estimates use the typical economy. County estimates under current law are in the state tables." : null;
  const mappedSource = level === "states" ? "bundles/hero.json (current law) and the selected state's figures"
    : st === "PA" ? `bundles/pa/workspace.json${yours ? " and bundles/pa/levers.json" : ""}, ${level}`
    : measure === "current" ? `bundles/${folder}/state_panel.json#/baseline/districts/${level}`
    : `bundles/${folder}/districts/draws.json#/districts/${level}`;
  const context = `${MEASURES.find((m) => m.id === measure)!.short}, ${period}${measure === "current" ? "" : `, ${policyLabel ?? "no bill chosen"}`}, ${ECONOMY_LABEL[view.economy].toLowerCase()} economy. ${yours && measure !== "current" ? `Your assumptions (${resolved.kind === "approximate" ? "approximate; " : ""}untested combination).` : "Official figures (published runs; no assumption changed)."}`;

  // ------------------------------------------------ scoped figures and outputs
  const forecast = st === "PA" ? forecastFor(wsE, view.geo, view.policy, view.economy) : null;
  // Paul (2026-11-30): no figure here (rail stop data missing): the reason in place of every number, never 0
  const na = choice ? forecast?.notAvailable ?? choice.not_available ?? null : null;
  // a place the bill does not reach: settled (0 homes) or a reading that is a question for counsel ("uncertain reach")
  const reach = st === "PA" && choice && !na ? forecastReach(view.policy, view.geo, forecast) : null;
  // The fiscal tables and the eligibility calculation always use the official, typical run.
  const officialUncertain = st === "PA" && forecastReach(view.policy, view.geo, forecastFor(ws, view.geo, view.policy, "typical")) === "uncertain";
  const chartForecast = reach === "uncertain" && forecast
    ? { ...forecast, addedByYear: null, addedFive: null, notAvailable: uncertainReachText(view.policy) }
    : forecast;
  const unreached = (what: string) => reach === "uncertain"
    ? <span data-reach="uncertain">{UNCERTAIN_REACH}: Glassbox reads {what} as not reaching {reachReading?.cities ?? "this place"}, so it counts no added homes here; a question for counsel</span>
    : <span>0 homes: {what} does not reach this {view.geo.kind === "county" ? "county" : "district"}</span>;
  const nhFig = (() => {
    if (st === "PA" || !nh) return null;
    if (district) {
      const s = choice && nhB && nhB.draws.districts[view.geo.kind as Chamber]?.[view.geo.id!]?.[choice.id] !== undefined && view.economy === "typical" ? statFor(nhB, view.geo.kind as Chamber, view.geo.id!, choice.id) : null;
      return { current: localBaseline?.q ?? null, added: s ? [s.p10, s.p50, s.p90] as Q : null, addedWhy: !choice ? "choose a benchmark" : view.economy !== "typical" ? "typical economy only for districts" : "the district bundle has no figure for this choice" };
    }
    const cond = choice?.conditions[view.economy];
    const base = view.economy === "typical" ? nh.context.baseline_five_year : nh.choices.find((c) => c.conditions[view.economy]?.baseline_five_year)?.conditions[view.economy]?.baseline_five_year ?? null;
    return { current: base ? [base.p10, base.p50, base.p90] as Q : null, added: cond ? [cond.five_year.p10, cond.five_year.p50, cond.five_year.p90] as Q : null, addedWhy: "not in the run for this economy" };
  })();
  const yoursTag = yours ? " (your assumptions)" : "";
  const allTypes = (resolved.kind === "official" ? choice?.scenario : "scenario" in resolved ? resolved.scenario : null) === "adu_all_types";
  const csvRows = st === "PA"
    ? [
      { what: "Current path, five years", q: triple(forecast?.currentFive ?? null), src: citeSource(wsE, forecast?.currentFive ?? null), note: forecast?.currentFive ? "Current law. Census new construction permits, excluding conversions and junior ADUs." : null },
      ...(choice && policyLabel ? policyCsvRows(wsE, forecast, view.geo, view.policy, policyLabel, yoursTag, allTypes) : []),
    ]
    : [
      { what: "Current path, five years", q: nhFig?.current ?? null, src: district ? localBaseline?.src ?? "" : `bundles/${folder}/answers.json#/context/baseline_five_year`, note: district && !localBaseline ? "District estimates use the typical economy only" : null },
      ...(choice ? [{ what: `Added homes under ${policyLabel}, five years`, q: nhFig?.added ?? null, src: src.results, note: nhFig?.added ? null : nhFig?.addedWhy ?? null }] : []),
    ];
  const placeFile = st === "PA" ? `${BASE}bundles/pa/places/${view.geo.kind === "state" || !view.geo.id ? "state/42" : `${view.geo.kind}/${view.geo.id}`}.json` : null;
  const fileName = `glassbox-${st.toLowerCase()}-${view.geo.kind}${view.geo.id ? `-${view.geo.id}` : ""}-${view.policy}${yours ? "-yours" : ""}-${view.economy}.csv`;

  const fig = (c: Cite | null, what: string) => {
    const q = triple(c);
    if (!q) return <span className="ws-na">{na && what !== "current law, five years" ? <span data-not-available="figure">{na}</span> : NOT_AVAILABLE}</span>;
    return <span className="ws-fig" title={namedCodes(`${what}: ${citeSource(wsE, c)}`)} data-src={citeSource(wsE, c)}><strong>{formatCount(q[1])}</strong> homes, {rangeBetween(formatCount(q[0]), formatCount(q[2]))}</span>;
  };
  const areaOptions = view.geo.kind === "state" ? [] : places.filter((p) => p.kind === view.geo.kind);
  const read = (s: string) => `Read for ${name}: ${s}`;

  // ------------------------------------------------ answer sentence (Section 8.1)
  const addedQ = st === "PA" ? triple(forecast?.addedFive ?? null) : nhFig?.added ?? null;
  // Offer a public brief only when we can trace it to this exact unedited result.
  const currentRun = forecast?.addedFive && ws.runs[forecast.addedFive.run]?.run_id;
  const ref = choice?.conditions[view.economy]?.five_year;
  const matchingState = ref && addedQ && ref.p10 === addedQ[0] && ref.p50 === addedQ[1] && ref.p90 === addedQ[2];
  const selectedArea = view.geo.kind !== "state" && view.geo.id && addedQ && st === "PA" ? {
    caution: !hist.district_method?.includes("E-181"),
    id: view.geo.id, name, level: view.geo.kind === "county" ? "counties" as const : view.geo.kind,
    q: { p10: addedQ[0], p50: addedQ[1], p90: addedQ[2] }, runId: currentRun,
    members: view.geo.kind === "county" || members?.state !== st ? [] :
      membersFor(members, view.geo.kind, view.geo.id).map(m => m.name).filter((n): n is string => !!n),
    membersAsOf: members?.state === st ? members.as_of : null,
    marker: areasFor(geo, view.geo.kind).features.filter(f => String(f.properties.id) === view.geo.id).map(f => labelPoint(f.geometry))[0],
  } : null;
  const brief = st === "PA" && known && choice && !yours && !na && !reach && ref && currentRun &&
    (selectedArea || (view.geo.kind === "state" && matchingState && currentRun === answers.runs[choice.run]?.run_id))
    ? <ShareCard input={{ answers, choice, economy: view.economy, adu, modelVersion: FREEZE.tag, workspace: true, area: selectedArea,
        outline: geo.land.features.find(f => f.properties.abbr === st && !f.properties.inset)?.geometry }} />
    : null;
  const outputQuery = viewQuery(view, lastYear) + (yours && leversQuery(view.policy, user) ? "&" + leversQuery(view.policy, user) : "");
  const destinations = !yours && choice && known ? selectionLinks(BASE, {
    state: st, policy: choice.id, economy: view.economy, geo: view.geo,
    compareWith: cmp !== choice.id && answers.choices.some(c => c.id === cmp) ? cmp : undefined,
    canPresent: !choice.not_available && !!choice.conditions.typical?.five_year,
  }) : {};
  destinations["workspace/"] = BASE + "workspace/" + outputQuery;
  if (st === "PA" && known) destinations["outputs/"] = BASE + "outputs/" + outputQuery + "&doc=report";
  const currentQ = st === "PA" ? triple(forecast?.currentFive ?? null) : nhFig?.current ?? null;
  const answer = answerLine({
    policy: policyLabel, based: policyLabel, q: addedQ, current: currentQ, area: name, period,
    kind: resolved.kind, economy: view.economy, notAvailable: na, reason: resolved.kind === "none" ? "no stored run for this combination" : st !== "PA" ? nhFig?.addedWhy : "not in the runs for this area and economy",
    reach, uncertainWhere: reachReading?.cities ?? null,
  });
  const lower = view.geo.kind === "state" && choice && !yours && isMiddle(view.policy) && (st === "PA" || st === "NH") ? lowerEstimates(figs, st, view.policy) : null;
  const bust = bustCoverage(figs);
  const stateCov = stateCoverage(figs); // D-458: the plain line that the bust-year widening is left out
  const answerSrc = choice ? (st === "PA" ? citeSource(wsE, forecast?.addedFive ?? null) : src.results) : st === "PA" ? citeSource(wsE, forecast?.currentFive ?? null) : src.results;
  // D-480: what is known (range, data, track record) in place of the withdrawn confidence label
  const demoted = !!choice && isDemoted(choice);
  const knownLines = !na && !reach && (choice ? addedQ : currentQ) ? knownPlain(answers, choice, view.economy, { state: view.geo.kind === "state", county: view.geo.kind === "county", kind: resolved.kind, range: choice ? addedQ : currentQ, backtests: backtests(figs) }) : null;

  // ------------------------------------------------ results inputs
  const lots = (() => {
    if (st !== "PA" || !choice) return { q: null, text: null, src: "" };
    if (view.geo.kind === "county" && view.geo.id) { const c = ws.counties[view.geo.id]?.eligible_lots ?? null; return { q: triple(c), text: null, src: citeSource(ws, c) }; }
    if (view.geo.kind === "state") { const s = choice.math.steps.find((x) => /^eligible_lots\b/.test(x.source ?? "")); return { q: null, text: s ? `${s.value.split(";")[0]!.replace(/ across (\d+) counties$/, "")} eligible single-family lots (summed over the counties)` : null, src: s?.source ?? "" }; }
    return { q: null, text: null, src: "" };
  })();
  // D-414: the funnel and lens setting the stored run is shown under (its id, or the id with "__detached")
  const runKey = resolved.kind === "exact" ? f5SettingKey(lv, resolved.run, resolved.scenario) : null;
  const f5r = st === "PA" && f5.state === "ready" && !na ? (() => {
    // likely permitted as the answer reads it (chosen economy), from the same settings the funnel shows
    const setting = f5Setting(view.policy, runKey, [f5.files]);
    const official = setting === "official";
    const c = official ? forecastFor(ws, view.geo, view.policy, view.economy)?.addedFive ?? null : forecast?.addedFive ?? null;
    const q = triple(c);
    const v = f5Views(f5.files, view.policy, setting, q ? { q, src: citeSource(official ? ws : wsE, c) } : null, yours);
    return { funnel: v.funnel, lens: v.lens };
  })() : null;
  const byEconomy = ECONOMIES.map((e) => {
    if (st !== "PA") { const c = choice?.conditions[e]; return { economy: e, q: c && !district ? [c.five_year.p10, c.five_year.p50, c.five_year.p90] as Q : null, src: src.results, note: district ? "typical economy only for districts" : "not in the run" }; }
    const f = forecastFor(wsE, view.geo, view.policy, e);
    if (forecastReach(view.policy, view.geo, f) === "uncertain")
      return { economy: e, q: null, src: citeSource(wsE, f?.addedFive ?? null), note: uncertainReachText(view.policy) };
    return { economy: e, q: triple(f?.addedFive ?? null), src: citeSource(wsE, f?.addedFive ?? null), note: f?.notAvailable ?? choice?.not_available ?? (yours && e !== "typical" && resolved.kind === "approximate" ? "no stored run between settings for this economy" : e === "downturn" && view.geo.kind !== "state" ? "not in the runs for this area" : "no figure in the runs for this setting") };
  });
  const compareOptions = (POLICIES_BY_STATE[st] ?? []).filter((p) => p !== "current" && p !== view.policy).map((p) => ({ id: p, label: plainText(billShort(answers.choices.find((c) => c.id === p)?.label ?? p)) }));
  const cmpId = compareOptions.some((o) => o.id === cmp) ? cmp : compareOptions[0]?.id ?? "";
  const sideFor = (p: PolicyId, w: WorkspaceFile, k: Resolved["kind"]): CompareSide => {
    const c = answers.choices.find((x) => x.id === p);
    const label = billShort(c?.label ?? p);
    if (st !== "PA") {
      if (district) { const s = c && nhB && nhB.draws.districts[view.geo.kind as Chamber]?.[view.geo.id!]?.[c.id] !== undefined && view.economy === "typical" ? statFor(nhB, view.geo.kind as Chamber, view.geo.id!, c.id) : null; return { label, q: s ? [s.p10, s.p50, s.p90] : null, src: `bundles/${folder}/districts/draws.json`, kind: "official" }; }
      const q = c?.conditions[view.economy]?.five_year; return { label, q: q ? [q.p10, q.p50, q.p90] : null, src: `bundles/${folder}/answers.json`, kind: "official" };
    }
    const f = forecastFor(w, view.geo, p, view.economy);
    if (f?.notAvailable || c?.not_available) return { label, q: null, src: "", kind: k, note: f?.notAvailable ?? c!.not_available! };
    const r = forecastReach(p, view.geo, f);
    if (r === "uncertain") return { label, q: null, src: citeSource(w, f?.addedFive ?? null), kind: k, note: `${UNCERTAIN_REACH} (a question for counsel)` };
    return { label, q: f?.reached === false ? [0, 0, 0] : triple(f?.addedFive ?? null), src: citeSource(w, f?.addedFive ?? null), kind: k };
  };
  // "If the market turns" (D-359): official stored runs under each economy; the signals never set the economy
  const turnRows = st === "PA" || !nh ? paTurnRows(ws, view.geo, view.policy, view.economy, choice?.mechanism ?? null) : nhTurnRows(nh, nhB ?? null, view.geo, choice, view.economy, { abbr: st, name: stName });
  const compare: CompareSide[] = choice ? [sideFor(view.policy, wsE, resolved.kind), ...(cmpId ? [sideFor(cmpId as PolicyId, ws, "official")] : [])] : [];

  // r6fix (D-557): with a pasted text on the page, the card and the budget panel say which text they describe
  const pastedFor = st === "PA" && mapped && choice && policyLabel ? plainText(policyLabel) : null;
  const pastedCardNote = pastedFor ? `This card describes ${pastedFor} as reviewed by Glassbox. See "Map a bill's text" for the reading of your draft and any unresolved clauses.` : null;
  const pastedFiscalNote = pastedFor ? `These amounts are for ${pastedFor} as reviewed by Glassbox, not the text you pasted.` : null;
  // "Test your bill text" (upload=1, or #test-bill): the paste box leads the page, above the answer card
  const uploadMode = (uploadOpen || testBill) && st === "PA";
  const buildOwn = st === "PA" && lv ? (
            <details className="ws-own-part" open={!!own}>
              <summary className="ws-h3">Build your own scenario</summary>
              <OwnScenario f={lv} state={own} onChange={setOwn} geo={view.geo} areaName={name} />
            </details>
  ) : null;
  const ownSection = st === "PA" ? (
          <section className={`ws-card ws-own${uploadMode ? " ws-own-lead" : ""}`} id="ws-own" tabIndex={-1} aria-labelledby="ws-own-title">
            <h2 id="ws-own-title" className="ws-h2">{uploadMode ? "Test your bill text" : "Build your own, map a bill's text, combine bills"}</h2>
            {uploadMode && <p className="ws-sub" data-upload-intro="1">Try the example or load a draft to see which rules Glassbox can read.{choice ? ` The separate result card still refers to ${policyLabel} as reviewed.` : ""}</p>}
            {view.geo.kind !== "state" && <p className="ws-sub">Estimates refer to {name} where available. Statewide figures are labeled separately.</p>}
            {!uploadMode && buildOwn}
            <details className="ws-own-part" id="ws-upload" open={uploadShown || !!mapped} onToggle={(e) => setUploadShown(e.currentTarget.open)}>
              <summary className="ws-h3">{uploadMode ? "Read the bill" : "Map a bill's text"}</summary>
              <BillUpload f={lv} geo={view.geo} areaName={name} value={mapped} onChange={setMapped} base={BASE} published={ws} chosen={choice ? view.policy : null}
                reviewed={(p) => <>
                  <p className="own-figure" data-reviewed-figure={p}>Added homes over five years in {name}, {ECONOMY_LABEL[view.economy].toLowerCase()} economy, relative to current law: {ws ? qText(triple(forecastFor(ws, view.geo, p as PolicyId, view.economy)?.addedFive ?? null)) : <span className="ws-na">{NOT_AVAILABLE}</span>}.</p>
                </>} onOpen={(x) => { setOwn(x); document.getElementById("ws-own")?.scrollIntoView(); }} />
            </details>
            {uploadMode && buildOwn}
            <details className="ws-own-part" id="ws-amend" open={amendOpen}>
              <summary className="ws-h3">Amendment bench</summary>
              <AmendBench lv={lv} geo={view.geo} areaName={name} base={BASE} />
            </details>
            <details className="ws-own-part">
              <summary className="ws-h3">Combine bills</summary>
              <ScenarioStack combos={combos} f={lv} published={ws} own={own} mapped={partsForFigure(mapped, lv)} mappedBlocked={!!mapped && partsForFigure(mapped, lv).length === 0} mappedLabel={mapped ? `${mappedLabel(mapped.edits)}${figureGate(mapped.mapping, mapped.edits, lv).partial ? `. ${PARTIAL_LABEL.replace(/below$/, "under Map a bill's text")}` : ""}` : undefined} geo={view.geo} areaName={name} />
            </details>
          </section>
  ) : null;
  return (
    <SourcesContext.Provider value={{ all: allSources, setAll: setAllSources }}>
    <a className="skip-link" href="#ws-answer">Skip to the answer</a>
    <a className="skip-link" href="#ws-place-search">Skip to the place list</a>
    <HeaderLinks destinations={destinations} query={stateQuery(st)} />
    <div className="ws" id="main">
      <div className="ws-tools">
      <header className="ws-bar" aria-label="Question">
        <label className="ws-field"><span>State</span>
          <CompactState name={stName}>
            <select value={st} onChange={(e) => switchState(e.target.value as StateAbbr)}>
              <StateOptions rows={grades?.states ?? list} unavailable={grades?.not_covered ?? []} />
            </select>
          </CompactState>
        </label>
        <label className="ws-field"><span>Geography</span>
          <select value={view.geo.kind} onChange={(e) => {
            const k = e.target.value as GeoKind;
            const first = k === "state" ? null : places.find((p) => p.kind === k)?.id ?? null;
            scopeTo({ kind: k, id: k === view.geo.kind ? view.geo.id : first });
          }}>
            {GEO_KINDS.map((g) => <option key={g.id} value={g.id} disabled={st !== "PA" && (g.id === "county" || ((g.id === "house" || g.id === "senate") && !levels.includes(g.id)))}>{g.label}{st !== "PA" && (g.id === "county" || ((g.id === "house" || g.id === "senate") && !levels.includes(g.id))) ? ` (${NOT_AVAILABLE})` : ""}</option>)}
          </select>
        </label>
        {view.geo.kind !== "state" && (
          <label className="ws-field ws-field-wide"><span>{kindLabel.label}</span>
            <select value={view.geo.id ?? ""} onChange={(e) => scopeTo({ kind: view.geo.kind, id: e.target.value })}>
              {areaOptions.map((o) => <option key={o.id ?? ""} value={o.id ?? ""}>{o.name.replace(/^State (House|Senate) District /, "District ")}</option>)}
            </select>
          </label>
        )}
        <label className="ws-field ws-field-wide"><span>Policy</span>
          <select value={readingBill ? "reader" : view.policy} onChange={(e) => {
            if (e.target.value === "reader") return;
            setPolicy(e.target.value as PolicyId);
            if (readingBill) document.getElementById("ws-answer")?.scrollIntoView({ block: "start" });
          }}>
            {readingBill && <option value="reader" disabled>{readerTitle(mapped?.text)}</option>}
            {(POLICIES_BY_STATE[st] ?? ["current"]).map((p) => { const c = answers.choices.find((x) => x.id === p); return <option key={p} value={p}>{p === "current" ? "Current law" : `${plainText(c?.label ?? p)}${p === view.policy && yours ? ", your assumptions" : ""}`}</option>; })}
            {(watch?.states[st]?.new_bills.length ?? 0) > 0 && <optgroup label="New, not reviewed by Glassbox (see the list under the bar)">
              {watch!.states[st]!.new_bills.map((b) => <option key={b.official_url} disabled>{`${b.number ?? "Bill"}: ${billTitle(b).slice(0, 70)}`}</option>)}
            </optgroup>}
          </select>
        </label>
        <label className="ws-field"><span>Economy</span>
          <select value={view.economy} onChange={(e) => set({ economy: e.target.value as Economy })}>
            {ECONOMIES.map((e) => <option key={e} value={e}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>
        <a className="ws-turn-link" href="#ws-market" data-turn-link="true">Market outlook</a>
        <CopyView />
        <GlobalSourcesToggle />
      </header>
      <nav className="ws-jumps" aria-label="Workspace sections">
        <a href="#ws-answer">Result</a>
        <a className="ws-jump-extra" href="#ws-timeline">Permit history</a>
        <a href="#ws-pol-title">Assumptions</a>
        <a className="ws-jump-extra" href={st === "PA" ? "#ws-own" : "#ws-upload"}>Bill text</a>
        <a className="ws-jump-extra" href="#ws-rc">Charts</a>
        <a href="#ws-fiscal" aria-label="Taxes and public budgets">Taxes</a>
        <a href="#ws-map-title">Map</a>
        <a href="#ws-out-title">Outputs</a>
      </nav>
      </div>
      <div className={uploadMode ? "ws-intro-upload" : "ws-intro"}>
      {/* a11y lane (docs/ACCESSIBILITY-CHECK.md): the lines between the question bar and the answer sit in a named region, so no content is outside a landmark */}
      <section className="ws-scope-block" aria-label="Scope, bill status and members">
      <div className="ws-watch-line" data-watch-line="1">
        {st === "PA" && view.policy !== "current" && <EncodedBillStatus watch={watch} state={st} bill={view.policy} />}
        {st === "PA" && <div className="ws-pa-links">
          <a href="#ws-pa-housing">{view.geo.kind === "county" ? "Compare local and statewide housing costs" : "Housing costs and state policy"}</a>
          <a href="#ws-pa-notices">6 proposals for the next session</a>
        </div>}
        {st === "PA" ? <details className="ws-pa-session"><summary>Previous session and last bill check</summary>
          <BillWatchList watch={watch} state={st} f={lv} published={ws} geo={view.geo} areaName={name} />
        </details> : <BillWatchList watch={watch} state={st} f={null} published={null} geo={view.geo} areaName={name} />}
      </div>
      {(view.geo.kind === "house" || view.geo.kind === "senate") && (
        <div className="ws-scope-line" data-members-line="1">
          <DistrictMembers f={members?.state === st ? members : null} chamber={view.geo.kind} districtId={view.geo.id} districtName={name} />
        </div>
      )}
      <OfflineStatus />
      {grade && <p className="ws-scope-line" data-grade={grade.grade}>{gradeShort(grade)}. <a href={`${BASE}states/?state=${st}#grade-title`}>How the data grade is set</a>.</p>}
      {!known && <p className="ws-scope-line" role="status">The address named an area that is not in {st === "PA" ? "Pennsylvania" : stName}'s list ({rawView.geo.kind} {rawView.geo.id}); showing the whole state.</p>}
      <p className="ws-scope-line" aria-live="polite">Scope: <strong>{name}</strong>{view.geo.kind === "state" ? "" : ` (${kindLabel.one})`}. The permit estimate uses this area. Statewide figures are labeled separately.{view.geo.kind !== "state" && <> <button type="button" className="ws-linkish" onClick={() => scopeTo({ kind: "state", id: null })}>Back to the whole state</button></>}
        {yours && <> <strong className="ws-yours-flag" data-yours="true">Your assumptions are on.</strong> <button type="button" className="ws-linkish" onClick={reset} data-reset="scope">Back to official</button></>}</p>
      </section>

      {uploadMode && ownSection}
      <section className={`ws-card ws-answer ${yours ? "ws-answer-yours" : ""}`} id="ws-answer" tabIndex={-1} aria-labelledby="ws-answer-title">
        {choice && choice.kind === "bill" && diedLine(null, watch, st, choice.id) && <p className="ws-brief-status">{diedLine(null, watch, st, choice.id)}</p>}
        {pastedCardNote && <p className="ws-caveat" data-card-describes="reviewed">{pastedCardNote}</p>}
        {/* Paul (2026-12-10): missing middle, fees, parking and transit leave the headline: the heading names the scenario,
            the plain label comes before any number, and the figure follows as a scenario line */}
        {demoted ? <>
          <h1 id="ws-answer-title" className="ws-h1">Scenario: {choice!.label}</h1>
          <ResultLabel label={plainLabel(choice!, adu)} />
          <p className="answer-scenario" data-scenario="true">{SCENARIO_NOTE}</p>
          <p className="ws-answer-scenario" aria-live="polite" aria-atomic="true"><span className="ws-fig" title={namedCodes(answerSrc)} data-src={answerSrc}>{answer}</span></p>
        </> : <>
          {choice?.already_law && view.geo.kind === "state" && !yours && !lawFolds(plainLabel(choice, adu), choice.already_law) && <p className="ws-note" data-already-law="1">{choice.already_law}</p>}
          {choice && <ResultLabel label={plainLabel(choice, adu)} law={view.geo.kind === "state" && !yours ? choice.already_law : null} />}
          <h1 id="ws-answer-title" className="ws-h1 ws-answer-line" aria-live="polite" aria-atomic="true"><span className="ws-fig" title={namedCodes(answerSrc)} data-src={answerSrc}>{answer}</span></h1>
        </>}
        {choice && !demoted && addedQ && !reach && !na && <ResultRange q={addedQ} source={answerSrc} />}
        <CaveatLine set={caveatsHere} where="answer" />
        {choice && addedQ && !reach && !na && <PermitScope answers={answers} choice={choice} />}
        {brief}
        {view.geo.kind === "state" && !yours && !lower?.length && <OtherEstimates block={otherEstimates(choice)} className="text-small" />}
        <LowerEstimates rows={lower} range={addedQ ? `${formatCount(addedQ[0])} to ${formatCount(addedQ[2])}` : null} q={addedQ} mark={censusBasis(figs, st, view.policy)} src={answerSrc} />
        {(addedQ || (!choice && currentQ)) && !reach && <BustCoverage line={bust} />}
        {(addedQ || (!choice && currentQ)) && !reach && <BustCoverage line={stateCov} />}
        <div className="ws-answer-meta">
          {badge}{backToOfficial}
          {knownLines && <KnownFacts facts={knownLines.facts} note={knownLines.note} className="ws-conf" heldOut={!demoted && !!choice && carriesHeldOut(plainLabel(choice, adu))} />}
          {knownLines?.facts && choice && view.geo.kind === "state" && !yours && zoningLine(choice) && <p className="ws-conf" data-zoning="borrowed">{zoningLine(choice)}</p>}
        </div>
        {st === "KS" && view.policy === "adu" && view.geo.kind === "state" && <p className="ws-note"><a href={`${BASE}methods/?state=KS#national-results`}>How Glassbox estimates eligible lots without Kansas parcel counts</a></p>}
        {districtNote && <p className="ws-note">{districtNote}</p>}
        <PanelSources panel="answer" steps={choice && view.geo.kind === "state" && !yours ? choice.math.steps : undefined} assumptions={choice && view.geo.kind === "state" && !yours ? choice.assumptions : undefined} figure={typeof answer === "string" ? answer : undefined} title={`${name}: ${policyLabel ?? "current law"}`} topic={choice ? "reform" : "baseline"} what={choice ? `median and range of added homes likely permitted over five years (${period}), relative to current law, ${ECONOMY_LABEL[view.economy].toLowerCase()} economy` : `median and range of homes likely permitted over five years (${period}) under current law, ${ECONOMY_LABEL[view.economy].toLowerCase()} economy`} lines={[answerSrc ? `Figure: ${answerSrc}` : null, choice ? `What is known: wording rules in app/display_rules.json (known_facts); grades in bundles/${st.toLowerCase()}/answers.json#/choices` : null]} codes={[...(choice?.sensitivity_note ? ["D-287"] : []), ...(isMiddle(view.policy) ? ["E-191", "D-347"] : []), ...(district && st === "PA" ? ["E-181"] : [])]} />
      </section>

      </div>

      <main className="ws-grid">
        <ChapterControls allSources={allSources} />
        {st === "PA" && <>
          <Chapter title="Housing costs and state policy" detail="Compare rents, home values and income. See recent laws and housing funds.">
            <section className="ws-card ws-pa-context" id="ws-pa-housing" tabIndex={-1} aria-labelledby="ws-pa-title">
              <h2 id="ws-pa-title" className="ws-h2">{view.geo.kind === "county" ? name + " and Pennsylvania" : "Pennsylvania housing context"}</h2>
              <p className="ws-sub">{view.geo.kind === "county" ? "The county and state figures come from the same survey." : "These are statewide figures. Choose County under Geography for a local comparison."} The survey and policy notes do not change the permit estimate.</p>
              <PaHousing county={view.geo.kind === "county" ? view.geo.id ?? undefined : undefined} countyName={name} />
              <PaPolicyContext />
            </section>
          </Chapter>
          <Chapter title="Pennsylvania proposals to watch" detail="Six plans for the 2027 to 2028 session. No bill text or estimates yet.">
            <div className="ws-card ws-pa-context" id="ws-pa-notices" tabIndex={-1}><PennsylvaniaNotices /></div>
          </Chapter>
        </>}
        <Chapter title="If the market turns" detail="Check the economy assumptions and recent market indicators.">
          <section className="ws-card ws-market" id="ws-market" tabIndex={-1} aria-labelledby="ws-market-title">
            <h2 id="ws-market-title" className="ws-h2">If the market turns: {name}{policyLabel ? `, ${policyLabel}` : ", current law"}</h2>
            <MarketPanel rows={turnRows} policyLabel={policyLabel} area={name} period={period} market={market} marketError={marketErr} yours={yours} chosenLabel={ECONOMY_LABEL[view.economy]} />
          </section>
        </Chapter>

        <Chapter title="Permit history" detail="Compare annual permits with the paths under current law and a proposal.">
          <section className="ws-card ws-timeline-card" id="ws-timeline" tabIndex={-1} aria-labelledby="ws-tl-title">
            <h2 id="ws-tl-title" className="ws-h1">{name}: homes permitted per year</h2>
            {st === "PA" ? (() => {
              const history = historyFor(hist, view.geo);
              const economyNote = view.economy !== "typical" && view.geo.kind !== "state" ? `Year by year under ${view.economy === "expansion" ? "an expansion" : "a downturn"}: no year-by-year figures for counties and districts (the runs carry their figures for the typical economy only; year-by-year paths under each economy are statewide).`
                : yours && !forecast?.withPolicyByYear && choice ? "Year by year under your assumptions: stored for the state only, and only at stored settings; the five-year figures are in the box." : null;
              return <>
                <p className="ws-sub">History: Census building permits, {hist.years[0]} to {hist.years[hist.years.length - 1]}, by building type{view.geo.kind === "state" ? " (sum of the county files)" : view.geo.kind === "county" ? "" : " (place files allocated to districts by where homes were built)"}. Path: {period}, if nothing changes{policyLabel ? (forecast?.withPolicyByYear ? `, and with ${policyLabel}${yoursTag} (each line with its own range from the simulated futures)` : `, and added homes under ${policyLabel}${yoursTag} over five years`) : ""}; {ECONOMY_LABEL[view.economy].toLowerCase()} economy. ADUs: {hist.adu}.</p>
                {yours && badge}
                <Timeline history={history} forecast={forecast} w={wsE} from={view.from} to={view.to} onZoom={(from, to) => set({ from, to })} reach={reach} uncertainWhere={reachReading?.cities ?? null}
                  policyLabel={policyLabel ? `${policyLabel}${yoursTag}` : null} typeLabels={hist.types} economyNote={economyNote} />
                {history?.unplaced && history.unplaced.some((v) => v > 0) && (
                  <p className="ws-note">Some years have permits in this district's counties that could not be placed (a permit office in a file before 2007 with no later row): {history.years.filter((_, i) => history.unplaced![i]! > 0).join(", ")}. Hover a year for the count.</p>
                )}
              </>;
            })() : <p className="ws-note">Permit history by year is shown for Pennsylvania only: for {stName} it is not shown, because the permit records it comes from include outcomes held back for future tests of the model. The five-year figures are beside.</p>}
            <PanelSources panel="timeline" figure={`${name}: homes permitted per year`} lines={[read(src.timeline)]} codes={district && st === "PA" ? ["E-181", "D-318"] : ["D-318"]} />
          </section>
        </Chapter>

        <Chapter title="Five-year comparison" detail="See current law, the proposal and the paired change side by side.">
          <section className="ws-card ws-five" aria-labelledby="ws-five-title">
            <h2 id="ws-five-title" className="ws-h2">Next five years, {period}</h2>
            <p className="ws-kicker">{name} · {ECONOMY_LABEL[view.economy]} economy</p>
            {badge}
            {st === "PA" ? (
              <dl className="ws-dl">
                <dt>If nothing changes</dt><dd>{fig(forecast?.currentFive ?? null, "current law, five years")}</dd>
                {choice && <>
                  <dt>With {policyLabel}{yoursTag}</dt><dd>{na ? <span className="ws-na" data-not-available="figure">{na}</span> : forecast?.withPolicyFive ? fig(forecast.withPolicyFive, `with ${policyLabel}, five years`) : <span className="ws-na">no figure in the runs for this area{yours ? " under your assumptions" : " and economy"}</span>}</dd>
                  <dt>Added homes under {policyLabel}{yoursTag}</dt>
                  <dd>{reach ? unreached(policyLabel ?? "the bill") : fig(forecast?.addedFive ?? null, `added homes under ${policyLabel}, five years`)}</dd>
                </>}
              </dl>
            ) : (
              <dl className="ws-dl">
                <dt>If nothing changes</dt><dd title={namedCodes(district ? localBaseline?.src ?? "" : `bundles/${folder}/answers.json`)}>{nhFig?.current ? qText(nhFig.current) : <span className="ws-na">{NOT_AVAILABLE}{district ? " (district estimates use the typical economy)" : ""}</span>}</dd>
                {choice && <>
                  <dt>Added homes under {policyLabel}</dt>
                  <dd title={namedCodes(src.results)}>{nhFig?.added ? qText(nhFig.added) : <span className="ws-na">{NOT_AVAILABLE} ({nhFig?.addedWhy})</span>}</dd>
                </>}
              </dl>
            )}
            {choice && <p className="ws-note" data-medians="five">{MEDIANS_NOTE}</p>}
            {backToOfficial}
            <RangesNote ranges={answers.ranges} />
            <BustCoverage line={bust} />
            <BustCoverage line={stateCov} />
            {grade?.layers.some(l => l.id === "law_ledger" && l.status === "yes") ? <BaselineLawsPanel key={st} abbr={st} /> : grade && <p className="step-note">Glassbox has no separate inventory of state housing laws here. Check existing requirements before interpreting a reform estimate.</p>}
            <p className="ws-note">Hover a figure for its exact source.</p>
            <PanelSources panel="five" figure={`${name}: next five years, ${period}`} topic={choice ? "reform" : "baseline"} lines={[
              st === "PA" ? `Published runs ${Object.values(ws.runs).map((r) => r.run_id).join(", ")} (model ${ws.model_code_sha256}${tagFor(ws.model_code_sha256) ? `: model version ${tagFor(ws.model_code_sha256)}` : ""}), their yearly figures (D-318); Census Building Permits Survey.` : `${stName} answer bundle (runs ${Object.values(nh?.runs ?? {}).map((r) => r.run_id).join(", ")})${nhB ? ` and district bundle (run ${nhB.manifest.run_id})` : ""}.`,
              yours && resolved.kind === "exact" ? `Your assumptions: lever run ${lv.runs[resolved.run]!.run_id} (${resolved.run}), bundles/pa/levers.json#/blocks/${resolved.run}/${resolved.scenario}` : null,
              yours && resolved.kind === "approximate" ? `Your assumptions: straight line between ${resolved.estimate.between.join(" and ")}, bundles/pa/levers.json` : null,
              read(src.results),
            ]} />
          </section>
        </Chapter>

        <Chapter title="Policy assumptions" detail="Review the proposed rules and try other settings." active={yours}>
          <section className={`ws-card ws-policy ${yours ? "ws-policy-yours" : ""}`} aria-labelledby="ws-pol-title">
            <h2 id="ws-pol-title" tabIndex={-1} className="ws-h2">Policy panel{choice ? `: ${policyLabel}` : ""}</h2>
            {choice && <p className="ws-sub">{plainCodes(choice.description)}</p>}
            {choice?.mechanism === "tod" && <p className="ws-caveat" data-caveat="tod-land">{TOD_LAND_PRICE}</p>}
            {choice && <p>Effect in {name}{yoursTag}: {st === "PA" && reach ? <>{unreached(policyLabel ?? "the bill")}.</> : st === "PA" && na && !triple(forecast?.addedFive ?? null) ? <span className="ws-na" data-not-available="figure">{na}</span> : <>{st === "PA"
              ? fig(forecast?.addedFive ?? null, `added homes under ${policyLabel}`)
              : nhFig?.added ? qText(nhFig.added) : <span className="ws-na">{NOT_AVAILABLE}</span>} over five years, relative to current law.</>}</p>}
            <LeverPanel f={lv} policy={view.policy} policyLabel={policyLabel} user={user} onChange={setUser} onReset={reset} resolved={resolved} areaName={name} available={st === "PA"} geo={view.geo} />
            <PanelSources panel="policy" figure={`${name}: ${policyLabel ?? "current law"}, policy options`} lines={[read(src.levers)]} />
          </section>
        </Chapter>

        {!uploadMode && ownSection}
        {st !== "PA" && (
          <section className="ws-card ws-own" id="ws-upload" tabIndex={-1} aria-labelledby="ws-upload-title" data-upload-elsewhere={st}>
            <h2 id="ws-upload-title" className="ws-h2">Test your own bill</h2>
            <UploadAvailability base={BASE} stateName={name} />
            <details className="ws-own-part">
              <summary className="ws-h3">Read a bill's clauses (no figure)</summary>
              <ClauseReading stateName={name} />
            </details>
          </section>
        )}

        <Chapter title="Charts and evidence" detail="Check the calculation, sensitivity, alternative policies and past tests.">
          <section className="ws-card ws-res" aria-labelledby="ws-res-title">
            <h2 id="ws-res-title" className="ws-h2">Results for {name}{policyLabel ? `: ${policyLabel}${yoursTag}` : ""}</h2>
            {yours && badge}
            {yours && evidenceLabels(view.policy, user).length > 0 && <p className="ws-caveat" data-evidence-label="1">Evidence for your changes: {evidenceLabels(view.policy, user).join("; ")}.</p>}
            {reach === "uncertain" && <p className="ws-caveat">{unreached(policyLabel ?? "the bill")}.</p>}
            <Results answers={answers} choice={choice} policyLabel={policyLabel} kind={resolved.kind} forecast={chartForecast} w={st === "PA" ? wsE : null}
              economy={view.economy} area={name} years={fy} lots={lots} byEconomy={byEconomy} compare={compare} compareOptions={compareOptions} compareId={cmpId} onCompare={setCmp}
              accuracy={acc} district={district} scopeNote={view.geo.kind === "state" ? null : "This area's figure is its share of the statewide run (by county; districts split by where homes were built)."} f5={f5r} />
          </section>
        </Chapter>

        <Chapter title="Taxes and public budgets" detail="Compare annual revenue and service costs with one-time receipts from construction.">
          <section className="ws-card ws-fiscal" id="ws-fiscal" tabIndex={-1} aria-labelledby="ws-fiscal-title">
            <h2 id="ws-fiscal-title" className="ws-h2">Taxes and public budgets for {name} · {policyLabel ?? "Current law"}</h2>
            {officialUncertain && <p className="ws-caveat">The budget calculation assumes the bill excludes this area. Its legal reach is uncertain and needs review by counsel.</p>}
            <FiscalPanel b={st === "PA" ? fiscal : nhFiscal} file={`app/public/bundles/${folder}/fiscal.json`} stateName={st === "PA" ? "Pennsylvania" : stName} policy={view.policy}
              geo={view.geo} yours={yours} economy={view.economy} loadError={st === "PA" ? fiscalErr : nhFiscalErr} areaName={name} textNote={pastedFiscalNote} />
            {st === "PA" && <FiscalNoteDownload policy={view.policy} answers={pa.answers} fiscal={fiscal} base={BASE} />}
          </section>
        </Chapter>

        <Chapter title="Map and place search" detail="Find a district or county and compare local results.">
          <section className="ws-card ws-map-card" aria-labelledby="ws-map-title">
            <h2 id="ws-map-title" tabIndex={-1} className="ws-h2">{demoted && measure !== "current" ? "Map, places and estimates" : "Map, places and ranking"}{yours && measure !== "current" ? " (your assumptions)" : ""}</h2>
            <ScopePanel geo={geo} areas={areas} levels={levels} level={level} measure={measure} focus={st} focusName={stName} rows={rows} selId={selId}
              onLevel={changeLevel} onMeasure={setMeasure} currentOnly={!choice} localDistrict={localDistrict} unranked={demoted && measure !== "current"} onPickArea={onPickArea}
              places={places} placeKey={`${view.geo.kind}:${view.geo.id ?? ""}`}
              onPickPlace={(p) => { if (p.kind === "state") { set({ geo: { kind: "state", id: null } }); changeLevel(defaultLevel(st, list)); } else scopeTo({ kind: p.kind, id: p.id }); }}
              context={context} caveats={measure !== "current" && isMiddle(view.policy) ? caveatsHere : null}
              source={`${mappedSource}. Boundaries from the Census Bureau.`}
              levelNote={levelNote}
              actions={<>
                {view.economy !== "typical" && (level === "states" || localDistrict || measure !== "added") &&
                  <button type="button" className="ws-more" onClick={() => set({ economy: "typical" })}>Use the typical economy</button>}
                {level !== "states" && !choice && view.economy === "typical" &&
                  <button type="button" className="ws-more" onClick={() => setPolicy(st === "PA" ? "hb2186" : "adu")}>{st === "PA" ? "Explore HB 2186" : "Explore the ADU benchmark"} (likely high)</button>}
                {choice?.not_available && measure !== "current" && <><span>{choice.not_available}. </span><button type="button" className="ws-more" onClick={() => setMeasure("current")}>Show current law</button></>}
                {st !== "PA" && st !== "DC" && <a className="ws-linkish" href={`${BASE}states/?state=${st}`}>View county estimates</a>}
              </>} />
            <PanelSources panel="map" figure={`Map and places in ${name}`} lines={[read(mappedSource)]} />
          </section>
        </Chapter>

        <Chapter title="From eligibility to permits" detail="See which conditions limit the number of homes likely to receive permits.">
          <section className="ws-card ws-funnel" aria-labelledby="ws-fun-title">
            <h2 id="ws-fun-title" className="ws-h2">Funnel: homes the bill allows to homes likely permitted</h2>
            {st === "PA" && na ? <p className="ws-na" data-not-available="figure">{na}</p> : st === "PA" ? <>
              {officialUncertain && <p className="ws-caveat">The official figures below assume the bill excludes this area. Its legal reach is uncertain and needs review by counsel.</p>}
              <Funnel f5={f5} w={ws} wYours={wsE} runKey={runKey} yours={yours} geo={view.geo} policy={view.policy} areaName={name}
                addedFive={forecastFor(ws, view.geo, view.policy, "typical")?.addedFive ?? null}
                addedFiveYours={runKey ? forecastFor(wsE, view.geo, view.policy, "typical")?.addedFive ?? null : null} />
              {view.economy !== "typical" && <p className="ws-note">The funnel is shown for the typical economy, whatever the economy chosen above.</p>}
            </> : st === "NH" ? <NhPencils geo={view.geo} /> : <p className="ws-note">The funnel from homes allowed to homes likely permitted: {NOT_AVAILABLE} for {stName} (built for Pennsylvania and, for its observed measure, New Hampshire). The five-year figures are above.</p>}
            <PanelSources panel="funnel" figure={`${name}: homes the bill allows to homes likely permitted`} topic={st === "PA" ? "funnel" : "nh"} lines={[read(src.funnel)]} />
          </section>
        </Chapter>

        <section className="ws-card ws-outputs" aria-labelledby="ws-out-title">
          <h2 id="ws-out-title" tabIndex={-1} className="ws-h2">Outputs for {name}</h2>
          <ul className="ws-out-list">
            <li><button type="button" className="ws-more" onClick={() => download(fileName, areaCsv(name, csvRows))}>Download this area's figures (CSV){yoursTag}</button> <span className="ws-note">P10, P50 and P90 with each figure's source; where the area has no such figure the cells are blank and the note says why.</span></li>
            {placeFile && <li><a href={placeFile}>Place data for {name}</a> <span className="ws-note">(Census figures for this area, JSON)</span></li>}
            {st === "PA" ? DOC_KINDS.map((d) => (
              <li key={d.id}><a href={`${BASE}outputs/${outputQuery}&doc=${d.id}`} data-output={d.id}>{d.label} for {name}{yoursTag}</a> <span className="ws-note">{d.plain}. Print to PDF from the page.</span></li>
            )) : <li className="ws-note">District report, briefing memo, research paper and draft legislation: {NOT_AVAILABLE} for {stName} (built for Pennsylvania).</li>}
            {st === "PA" && <li><a href={`${BASE}outputs/`}>Standing pages: every county and district, each tracked bill</a></li>}
          </ul>
          <PanelSources panel="outputs" figure={`Outputs for ${name}`} lines={[read(src.outputs)]} />
        </section>
      </main>
      <footer className="ws-footer"><p className="ws-note" data-freeze="footer">Glassbox Housing. Every number traceable. {freezeLabel()}</p></footer>
    </div>
    </SourcesContext.Provider>
  );
}
