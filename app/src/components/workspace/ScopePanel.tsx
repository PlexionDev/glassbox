/**
 * Map and scoping panel (docs/GLASSBOX-DASHBOARD-SPEC.md Section 4, Phase D): the map level (national view, counties,
 * House or Senate districts), the measure (added homes, current-path homes, share change), the shaded map with a legend
 * that states its scale, a searchable place list, and the ranked list of areas with their 80% ranges (P10 to P90).
 * Choosing an area on the map, in the place list or in the ranked list scopes the whole workspace to it. Every figure is
 * a row from lib/scope.ts (read as stored, with its source); an area without a figure reads "not available".
 * Keyboard: the place list's search box moves into the list with the down arrow; arrows move between places; Enter
 * chooses. Focus is always visible (theme/workspace.css :focus-visible).
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { matchPlaces, parseMunis, parsePlaces, type StatePlaces } from "../hero/findPlaces.ts";
import { formatCount } from "../../../lib/stats.ts";
import { MAP_LEVELS, MEASURES, NOT_AVAILABLE, UNCERTAIN_REACH, classify, fixedBreaks, formatShare, rankRows, searchPlaces, type AreaRow, type MapLevel, type Measure, type Place, type StateAbbr } from "../../../lib/scope.ts";
import { UNIFORM_NOTE } from "../../../lib/results.ts";
import { PanelSources } from "./Sources.tsx";
import { CaveatLine } from "./CaveatLine.tsx";
import type { CaveatSet } from "../../../lib/results.ts";
import { WorkspaceMap, type GFC, type WsGeo } from "./WorkspaceMap.tsx";
import { namedCodes } from "../../../lib/plain.ts";

import { revealRank } from "./rankScroll.ts";
const CHORO = ["ws-choro-0", "ws-choro-1", "ws-choro-2", "ws-choro-3", "ws-choro-4"];

export function ScopePanel({ geo, areas, levels, level, onLevel, measure, onMeasure, focus, rows, selId, onPickArea, places, placeKey, onPickPlace, context, caveats, source, levelNote, focusName, currentOnly, localDistrict, unranked, actions }: {
  geo: WsGeo; areas: GFC; levels: MapLevel[]; level: MapLevel; onLevel: (l: MapLevel) => void;
  measure: Measure; onMeasure: (m: Measure) => void; focus: StateAbbr; focusName?: string; rows: AreaRow[]; selId: string | null;
  onPickArea: (id: string) => void; places: Place[]; placeKey: string; onPickPlace: (p: Place) => void;
  /** What the figures are: policy, economy, period. */
  currentOnly: boolean; localDistrict: boolean; unranked: boolean; actions: React.ReactNode;
  context: string; caveats: CaveatSet | null; source: string; levelNote: string | null;
}) {
  const cls = useMemo(() => classify(rows, fixedBreaks(focus, level, measure)), [rows, focus, level, measure]);
  const ranked = useMemo(() => unranked ? rows.slice().sort((a,b) => a.name.localeCompare(b.name, "en", {numeric: true})) : rankRows(rows), [rows, unranked]);
  const rankList = useRef<HTMLDivElement>(null);
  const selectedRow = useRef<HTMLTableRowElement>(null);
  const selectedIndex = ranked.findIndex(r => r.id === selId);
  const revealSelection = () => {
    if (rankList.current && selectedRow.current) revealRank(rankList.current, selectedRow.current);
  };
  // The map chapter can be closed when a deep link or the area picker selects a row.
  useLayoutEffect(() => {
    const list = rankList.current;
    if (!list) return;
    const sync = () => {
      if (selectedRow.current) revealRank(list, selectedRow.current);
      else list.scrollTop = 0;
    };
    sync();
    const observer = new ResizeObserver(sync);
    observer.observe(list);
    if (list.firstElementChild) observer.observe(list.firstElementChild);
    const chapter = list.closest("details.ws-chapter");
    chapter?.addEventListener("toggle", sync);
    return () => {
      observer.disconnect();
      chapter?.removeEventListener("toggle", sync);
    };
  }, [focus, level, measure, selId, selectedIndex, unranked]);
  const pickArea = (id: string) => {
    if (id === selId) revealSelection();
    onPickArea(id);
  };
  const pickPlace = (p: Place) => {
    if (p.kind === level && p.id === selId) revealSelection();
    onPickPlace(p);
  };
  const moveRank = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const next = e.key === "Home" ? 0 : e.key === "End" ? ranked.length - 1
      : e.key === "ArrowDown" ? index + 1 : e.key === "ArrowUp" ? index - 1 : null;
    const list = rankList.current;
    if (next === null || !list) return;
    e.preventDefault();
    const row = list.querySelector("tbody")?.rows[next];
    if (!row) return;
    row.querySelector("button")?.focus({ preventScroll: true });
    revealRank(list, row);
  };
  const [query, setQuery] = useState("");
  // search lane: a county, city or town name lists the districts that cover it (Pennsylvania from its municipal index,
  // every other state and DC from its places.json), read the first time three letters are typed
  const [towns, setTowns] = useState<{ st: string; t: StatePlaces } | null>(null);
  const wantTowns = level !== "states" && query.trim().length >= 3;
  useEffect(() => {
    if (!wantTowns || towns?.st === focus) return;
    let live = true;
    const base = `${import.meta.env.BASE_URL}bundles/${focus.toLowerCase()}`;
    const p = focus === "PA"
      ? fetchReader(`${base}/funnel_geo`).json("index.json").then((x) => ({ counties: [] as { id: string; name: string }[], countyDistricts: new Map(), munis: parseMunis(x) }) as StatePlaces)
      : fetchReader(base).json("places.json").then(parsePlaces);
    p.then((t) => live && setTowns({ st: focus, t })).catch(() => live && setTowns({ st: focus, t: parsePlaces(null) }));
    return () => { live = false; };
  }, [wantTowns, towns, focus]);
  const found = useMemo(() => {
    const own = searchPlaces(places, query);
    if (!wantTowns || towns?.st !== focus) return own;
    const t = towns.t;
    const counties = t.counties.length ? t.counties : places.filter((p) => p.kind === "county" && p.id).map((p) => ({ id: p.id!, name: p.name }));
    const have = new Set<string>();
    const byKey = new Map(places.map((p) => [`${p.kind}:${p.id ?? ""}`, p]));
    const extra: Place[] = [];
    for (const h of matchPlaces(query, counties, t.munis, t.countyDistricts.size ? t.countyDistricts : undefined)) {
      for (const [kind, ids] of [["house", h.house], ["senate", h.senate]] as const) for (const id of ids) {
        const p = byKey.get(`${kind}:${id}`);
        if (!p) continue;
        const county = h.kind === "municipality" && h.countyName ? `, ${h.countyName}` : "";
        const kindLabel = `${p.kindLabel} covering ${h.name}${county}`;
        const rowKey = `${kind}:${id}:${kindLabel}`;
        if (have.has(rowKey)) continue;
        have.add(rowKey);
        extra.push({ ...p, kindLabel });
      }
    }
    return [...own, ...extra];
  }, [places, query, wantTowns, towns, focus]);
  const listRef = useRef<HTMLUListElement>(null);
  const m = MEASURES.find((x) => x.id === measure)!;
  const share = measure === "share";
  const fmt = (v: number) => (share ? formatShare(v) : formatCount(v));
  const unsure = rows.filter((r) => r.reach === "uncertain").length;
  const naCount = rows.filter((r) => r.value === null).length - unsure;
  const sel = rows.find((r) => r.id === selId) ?? null;
  const levelLabel = level === "states" ? "States and DC" : MAP_LEVELS.find((l) => l.id === level)!.label;

  const focusOption = (i: number) => {
    const items = listRef.current?.querySelectorAll<HTMLButtonElement>("button");
    if (!items?.length) return;
    items[Math.max(0, Math.min(items.length - 1, i))]!.focus();
  };
  const onListKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    if (e.key === "ArrowDown") { e.preventDefault(); focusOption(i + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); if (i === 0) document.getElementById("ws-place-search")?.focus(); else focusOption(i - 1); }
    else if (e.key === "Home") { e.preventDefault(); focusOption(0); }
    else if (e.key === "End") { e.preventDefault(); focusOption(Infinity); }
  };
  const mapLabel = `Map of ${level === "states" ? "the 50 states and DC" : `${focus === "PA" ? "Pennsylvania" : focusName ?? focus} ${levelLabel.toLowerCase()}`}, shaded by ${m.short.toLowerCase()}${sel ? `; ${sel.name} outlined` : ""}. The same figures are in the area list, and every area can be chosen from the place list.`;

  return (
    <div className="ws-scope">
      <div className="ws-scope-controls">
        <fieldset className="ws-seg">
          <legend>Map</legend>
          {MAP_LEVELS.filter((l) => levels.includes(l.id)).map((l) => (
            <button key={l.id} type="button" aria-pressed={level === l.id} onClick={() => onLevel(l.id)}>{l.label}</button>
          ))}
        </fieldset>
        <label className="ws-field ws-field-wide"><span>{unranked ? "Shade by" : "Shade and rank by"}</span>
          <select value={measure} onChange={(e) => onMeasure(e.target.value as Measure)}>
            {MEASURES.map((x) => <option key={x.id} value={x.id} disabled={(currentOnly && x.id !== "current") || (localDistrict && x.id === "share")}>{x.label}</option>)}
          </select>
        </label>
      </div>
      <p className="ws-sub">{context}</p>
      {levelNote && <p className="ws-note">{levelNote}</p>}

      <div className="ws-map-actions">{actions}</div>
      <div className="ws-scope-cols">
        <div className="ws-scope-mapcol">
          <WorkspaceMap geo={geo} areas={areas} level={level} focus={focus} selId={selId} classes={cls.classOf} onPick={pickArea} label={mapLabel} />
          <div className="ws-choro-legend" role="group" aria-label="Map legend">
            <p className="ws-legend-title" data-breaks="fixed">{m.label}{share ? "" : ", median"}. Shades: five fixed classes for the {levelLabel.toLowerCase()}, the same under every policy and economy, so a shade always means the same number{cls.counts.some((n) => n > 0) ? "" : "; no area has a figure under this choice"}.</p>
            <ul>
              {cls.labels.map((l, i) => (
                <li key={l} data-class={i}><span className={`ws-swatch ${CHORO[i] ?? ""}`} aria-hidden="true" />{l}{share ? "" : " homes"} <small>({cls.counts[i]} {cls.counts[i] === 1 ? "area" : "areas"})</small></li>
              ))}
              {naCount > 0 && <li><span className="ws-swatch ws-choro-na" aria-hidden="true" />{NOT_AVAILABLE} ({naCount} {naCount === 1 ? "area" : "areas"})</li>}
              {unsure > 0 && <li data-reach="uncertain"><span className="ws-swatch ws-choro-na" aria-hidden="true" />{UNCERTAIN_REACH}: the bill's reach here is a question for counsel, so no figure is shaded ({unsure} {unsure === 1 ? "area" : "areas"})</li>}
            </ul>
            {measure !== "current" && <p className="ws-note" data-uniform="map">{UNIFORM_NOTE}</p>}
          </div>
          <CaveatLine set={caveats} where="map" />

          <div className="ws-places">
            <label htmlFor="ws-place-search" className="ws-h3">Find a place</label>
            <input id="ws-place-search" type="search" value={query} autoComplete="off" placeholder="County, city, town, district or number"
              aria-describedby="ws-place-hint" aria-controls="ws-place-list"
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); focusOption(0); } else if (e.key === "Enter" && found[0]) { e.preventDefault(); pickPlace(found[0]); } }} />
            <p id="ws-place-hint" className="ws-note">{found.length} of {places.length} places. Down arrow moves into the list; Enter chooses.</p>
            <ul id="ws-place-list" ref={listRef} className="ws-place-list" aria-label="Places">
              {found.slice(0, 80).map((p, i) => {
                const key = `${p.kind}:${p.id ?? ""}`;
                const rowKey = `${key}:${p.kindLabel}`;
                return (
                  <li key={rowKey}>
                    <button type="button" aria-current={key === placeKey ? "true" : undefined} onClick={() => pickPlace(p)} onKeyDown={(e) => onListKey(e, i)}>
                      <span>{p.name}</span> <small>{p.kindLabel}</small>
                    </button>
                  </li>
                );
              })}
            </ul>
            {found.length > 80 && <p className="ws-note">{found.length - 80} more; type more of the name to narrow the list.</p>}
          </div>
        </div>

        <div className="ws-rank">
          <div className="ws-rank-head">
            <h3 className="ws-h3" id="ws-rank-title">{levelLabel} by {m.short.toLowerCase()}</h3>
            <span className="ws-rank-count" role="status" aria-atomic="true">
              {sel && <span className="visually-hidden">{sel.name}. </span>}
              {!unranked && sel && sel.value !== null ? `Rank ${selectedIndex + 1} of ${ranked.length}` : `${ranked.length} areas`}
            </span>
          </div>
          <div className="ws-rank-wrap" ref={rankList}>
            <table className="ws-rank-table" aria-labelledby="ws-rank-title">
              <thead><tr>{!unranked && <th scope="col">#</th>}<th scope="col">Area</th><th scope="col">{share ? "Share" : "Median"}</th><th scope="col">Range (P10 to P90)</th></tr></thead>
              <tbody>
                {ranked.map((r, i) => (
                  <tr key={r.id} ref={r.id === selId ? selectedRow : null} className={r.id === selId ? "ws-rank-sel" : undefined} aria-current={r.id === selId ? "true" : undefined}>
                    {!unranked && <td>{r.value === null ? "" : i + 1}</td>}
                    <th scope="row"><button type="button" className="ws-linkish"
                      tabIndex={i === Math.max(0, selectedIndex) ? 0 : -1}
                      onKeyDown={e => moveRank(e, i)} onClick={() => pickArea(r.id)}>{r.name}</button></th>
                    <td title={namedCodes(r.src)}>{r.reach === "uncertain" ? <span className="ws-na" data-reach="uncertain">{UNCERTAIN_REACH}</span> : r.value === null ? <span className="ws-na">{r.label ?? NOT_AVAILABLE}</span> : r.reached === false ? "0 (not reached)" : fmt(r.value)}</td>
                    <td title={namedCodes(r.note ?? r.cite)}>{r.q ? `${formatCount(r.q[0])} to ${formatCount(r.q[2])}` : <span className="ws-na">{r.value === null ? r.note ?? NOT_AVAILABLE : "no range"}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {unranked && <p className="ws-note">Areas are listed by name. These scenarios are not ranked.</p>}
          {!unranked && measure !== "current" && <p className="ws-note" data-uniform="rank">Ranks follow the medians; where two areas' ranges overlap, their order is not settled. The note under the map says why places differ.</p>}
          {share && <p className="ws-note">Share change: the added-homes median over the current-path median (display arithmetic on two published medians). The runs carry no range for the share, so none is shown.</p>}
          <p className="ws-note">Use the arrow keys to browse and Enter to select. Hover over a figure for its source.</p>
          <PanelSources panel="ranked" lines={[`Source: ${source}`]} />
        </div>
      </div>
    </div>
  );
}
