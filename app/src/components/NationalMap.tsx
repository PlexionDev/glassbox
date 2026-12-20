/**
 * National map (/national/): every state's current-law five-year baseline on a plain 2D SVG map (no WebGL), shaded by
 * five fixed classes with a legend, with a reading for the chosen state beside the map and a table of every figure
 * with its run file below it.
 *
 * Keyboard: the map is one tab stop (a list of states); the arrow keys move between states in alphabetical order, Home
 * and End jump to the first and last, and the reading beside the map follows. Tap or click a state, pick one from the
 * State list, or use the table's buttons: each shows the same reading. The table needs only the figures file, so a
 * failure to load the shapes still leaves every figure on the page.
 * Inputs: bundles/hero.json (lib/national.ts reads it), hero/geo.json (Census state shapes).
 */
import { Fragment, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { fetchReader } from "../../lib/loader.ts";
import type { HeroBundle } from "../../lib/hero.ts";
import { FREEZE } from "../../lib/freeze.ts";
import { recordName } from "../../lib/provenance.ts";
import { FigureSources } from "./Provenance.tsx";
import { formatCount, formatWhole } from "../../lib/stats.ts";
import { rangeBetween, RANGE_CHANCE } from "../../lib/knownFacts.ts";
import { NATIONAL_CLASSES, SMALL_AREA, nationalRows, runWords, statePaths, yearsWords, type NationalRow, type StateShape } from "../../lib/national.ts";
import { readParam, writeParams } from "./url.ts";
import { useStateIndex } from "./useAnswers.ts";
import { NotCovered } from "./NotCovered.tsx";
import { coverageText, gradeShort, menuName } from "../../lib/coverage.ts";

const BASE = import.meta.env.BASE_URL;
const W = 960, H = 600;
type GeoFile = { land: { features: { properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }[] } };

function Num({ v, row, q }: { v: number; row: NationalRow; q: "p10" | "p50" | "p90" }) {
  return <span className="num" data-path={`${row.path}#${row.pointer}/${q}`} data-run={row.runId}>{formatCount(v)}</span>;
}

function Reading({ row, years }: { row: NationalRow; years: string }) {
  const cls = NATIONAL_CLASSES[row.cls]!;
  return (
    <>
      <h2 id="nat-reading-title">{row.name}</h2>
      <p className="nat-outcome">Homes likely to be permitted over five years under current law ({years}):
        <strong><span>Median</span> <Num v={row.p50} row={row} q="p50" />.</strong>
        Between <Num v={row.p10} row={row} q="p10" /> and <Num v={row.p90} row={row} q="p90" /> {RANGE_CHANCE}.
      </p>
      <p className="text-small">Map shade: <span className={`nat-swatch nat-c${row.cls}`} aria-hidden="true" /> {cls.label} homes (median).</p>
      {row.coverage && <p className="text-small" data-coverage={row.coverage.level}>Coverage on this site: {coverageText(row.coverage)}</p>}
      {row.grade && <p className="text-small" data-grade={row.grade.grade}>{gradeShort(row.grade)}. <a href={`${BASE}states/?state=${row.abbr}#grade-title`}>How the data grade is set</a>.</p>}
      {row.hasPages
        ? <p><a href={`${BASE}?state=${row.abbr}`}>Bills and reforms for {row.name}</a>{row.abbr !== "PA" && <>{" | "}<a href={`${BASE}states/?state=${row.abbr}`}>State data for {row.name}</a></>}</p>
        : <p className="text-small" data-coverage="not yet">{row.notCovered ?? `Bill and reform results are not on this site for ${row.abbr === "DC" ? "the District of Columbia" : row.name}; this map shows its current-law baseline.`}</p>}
      <p className="text-small nat-src" data-path={`${row.path}#${row.pointer}`}>Source: {recordName(row.path)}, {runWords(row)}.</p>
      <FigureSources key={row.abbr} label="Show sources" meta={{
        id: `state-${row.abbr.toLowerCase()}`, topic: "national",
        title: `${row.name}: homes likely permitted under current law`,
        figure: `${row.name}: median ${formatCount(row.p50)} homes, ${rangeBetween(formatCount(row.p10), formatCount(row.p90))}`,
        what: `median and range of homes likely permitted over five years under current law (${years}), no reform`,
        lines: [`${row.path}#${row.pointer}`, runWords(row)],
      }} />
    </>
  );
}

export function NationalMap() {
  const [hero, setHero] = useState<HeroBundle | null>(null);
  const [heroError, setHeroError] = useState<string | null>(null);
  const [shapes, setShapes] = useState<StateShape[] | null>(null);
  const [geoError, setGeoError] = useState(false);
  const [sel, setSel] = useState<string>(() => (readParam("show") ?? readParam("state") ?? "PA").toUpperCase());
  const [focusIn, setFocusIn] = useState(false);
  const pathRefs = useRef(new Map<string, SVGPathElement>());

  useEffect(() => {
    let live = true;
    fetchReader(`${BASE}bundles`).json("hero.json").then((h) => live && setHero(h as HeroBundle)).catch((e: unknown) => live && setHeroError(String(e)));
    fetchReader(`${BASE}hero`).json("geo.json")
      .then((g) => { if (live) setShapes(statePaths((g as GeoFile).land.features, W, H)); })
      .catch(() => live && setGeoError(true));
    return () => { live = false; };
  }, []);

  const { index } = useStateIndex();
  const rows = useMemo(() => (hero ? nationalRows(hero, index) : []), [hero, index]);
  const byAbbr = useMemo(() => new Map(rows.map((r) => [r.abbr, r])), [rows]);
  const row = byAbbr.get(sel) ?? byAbbr.get("PA") ?? rows[0] ?? null;
  const years = hero ? yearsWords(hero.forecast_years) : "";
  // shapes in the same alphabetical order as the table, so the arrow keys and the tab order follow the names
  const ordered = useMemo(() => (shapes ? rows.map((r) => shapes.find((s) => s.abbr === r.abbr)).filter((s): s is StateShape => !!s) : []), [shapes, rows]);
  const shapeOf = (abbr: string) => ordered.find((s) => s.abbr === abbr);

  const choose = (abbr: string, focus = false) => {
    setSel(abbr);
    writeParams({ show: abbr === "PA" ? null : abbr, state: null });
    if (focus) pathRefs.current.get(abbr)?.focus();
  };

  const onKey = (e: KeyboardEvent<SVGPathElement>, abbr: string) => {
    const i = rows.findIndex((r) => r.abbr === abbr);
    let j = -1;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") j = Math.min(rows.length - 1, i + 1);
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") j = Math.max(0, i - 1);
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = rows.length - 1;
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(abbr); return; }
    if (j < 0) return;
    e.preventDefault();
    choose(rows[j]!.abbr, true);
  };

  if (heroError) return <p className="notice" role="alert">The state figures could not be loaded ({heroError}). Reload the page to try again.</p>;
  if (!hero || !row) return <p aria-live="polite">Loading the state figures.</p>;

  const stateMenu = <label>State{" "}
    <select value={sel === "MT" ? "" : row.abbr} onChange={(e) => choose(e.target.value)}>
      {sel === "MT" && <option value="" disabled>Choose a state</option>}
      {rows.map((r) => <option key={r.abbr} value={r.abbr}>{menuName(r)}{!r.coverage && index ? " (not yet)" : ""}</option>)}
    </select>
  </label>;
  if (sel === "MT") return <NotCovered abbr={sel} page="The national map" covered={rows}
    hrefFor={a => `${BASE}national/?show=${a}`}>{stateMenu}</NotCovered>;

  const selShape = shapeOf(row.abbr);
  // the runs' simulated futures, named only when every state's run has the same number (hero.json runs[].draws)
  const drawSet = new Set(rows.map((r) => r.draws));
  const draws = drawSet.size === 1 ? [...drawSet][0] : undefined;
  return (
    <>
      {hero.freeze_tag && hero.freeze_tag !== FREEZE.tag && <p className="notice">These figures come from model version {hero.freeze_tag}; the rest of the site shows {FREEZE.tag}.</p>}
      <div className="controls">
        {stateMenu}
        <a href="#nat-table">Skip to the table of 49 states and DC</a>
      </div>

      <div className="nat-grid">
        <div className="nat-map-col">
          {shapes ? (
            <figure className="nat-figure">
              <svg className="nat-map" viewBox={`0 0 ${W} ${H}`} aria-labelledby="nat-map-title" onFocus={() => setFocusIn(true)} onBlur={() => setFocusIn(false)}>
                <title id="nat-map-title">Map of the states shaded by homes likely to be permitted over five years under current law. Use the arrow keys to move between states.</title>
                <g role="listbox" aria-label="States">
                  {ordered.map((s) => {
                    const r = byAbbr.get(s.abbr)!;
                    return (
                      <path key={s.abbr} ref={(n) => { if (n) pathRefs.current.set(s.abbr, n); else pathRefs.current.delete(s.abbr); }}
                        d={s.d} className={`nat-state nat-c${r.cls}`} role="option" aria-selected={r.abbr === row.abbr}
                        tabIndex={r.abbr === row.abbr ? 0 : -1}
                        aria-label={`${r.name}: median ${formatCount(r.p50)} homes, ${rangeBetween(formatCount(r.p10), formatCount(r.p90))}`}
                        onClick={() => choose(r.abbr)} onKeyDown={(e) => onKey(e, r.abbr)} />
                    );
                  })}
                </g>
                {/* Washington DC is too small to tap: a marker over it does the same as its shape */}
                {ordered.filter((s) => s.area < SMALL_AREA).map((s) => (
                  <circle key={`m-${s.abbr}`} cx={s.cx} cy={s.cy} r={9} className={`nat-marker nat-c${byAbbr.get(s.abbr)!.cls}`} aria-hidden="true" onClick={() => choose(s.abbr)} />
                ))}
                <g aria-hidden="true" className="nat-labels">
                  {ordered.filter((s) => s.area > 900).map((s) => (
                    <text key={`t-${s.abbr}`} x={s.cx} y={s.cy} className={`nat-label nat-label-c${byAbbr.get(s.abbr)!.cls}`}>{s.abbr}</text>
                  ))}
                </g>
                {/* the chosen state: a halo in the page colour under a coloured line, so it shows on every shade */}
                {selShape && ["nat-halo", `nat-outline${focusIn ? " nat-outline-focus" : ""}`].map((k) => (
                  selShape.area < SMALL_AREA
                    ? <circle key={k} cx={selShape.cx} cy={selShape.cy} r={9} className={k} aria-hidden="true" />
                    : <path key={k} d={selShape.d} className={k} aria-hidden="true" />
                ))}
              </svg>
              <figcaption className="text-small">Alaska and Hawaii are drawn in the lower left, not to scale or position. Tap or click a state, pick one from the State list, or move with the arrow keys.</figcaption>
            </figure>
          ) : geoError
            ? <p className="notice">The state shapes could not be loaded, so the map is not drawn. The figures for 49 states and DC are in the table below.</p>
            : <p aria-live="polite">Loading the map.</p>}
        </div>
        <aside className="panel nat-reading" aria-live="polite" aria-labelledby="nat-reading-title">
          <Reading row={row} years={years} />
        </aside>
        <div className="nat-legend" role="group" aria-labelledby="nat-legend-title">
          <p id="nat-legend-title" className="nat-legend-title">Median homes over five years, current law</p>
          <ul>
            {NATIONAL_CLASSES.map((c) => (
              <li key={c.index}><span className={`nat-swatch nat-c${c.index}`} aria-hidden="true" /> {c.label}</li>
            ))}
          </ul>
          <p className="text-small">Fixed classes: the same shade always means the same range of homes. The shade shows the count of homes, not homes per resident, so states with more people shade darker.</p>
        </div>
      </div>

      <div className="table-wrap" id="nat-table" tabIndex={-1}>
        <table className="data-table nat-table">
          <caption>49 states and DC, in homes: homes likely to be permitted over five years under current law, {years}, with the run file each figure is read from</caption>
          <thead>
            <tr><th scope="col">State</th><th scope="col" className="num">Median</th><th scope="col">Range</th><th scope="col" className="nat-shade-col">Map shade</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <Fragment key={r.abbr}>
                <tr className={`nat-fig-row${r.abbr === row.abbr ? " nat-row-sel" : ""}`}>
                  <th scope="row"><button type="button" className="link-button" aria-label={`Show ${r.name} on the map`} onClick={() => choose(r.abbr)}>{r.name}</button></th>
                  <td className="num"><Num v={r.p50} row={r} q="p50" /></td>
                  <td className="nat-range">between <Num v={r.p10} row={r} q="p10" /> and <Num v={r.p90} row={r} q="p90" /></td>
                  <td className="nat-shade-col"><span className={`nat-swatch nat-c${r.cls}`} aria-hidden="true" /> {NATIONAL_CLASSES[r.cls]!.label}</td>
                </tr>
                <tr className={`nat-src-row${r.abbr === row.abbr ? " nat-row-sel" : ""}`}>
                  <td colSpan={4} className="nat-src" data-path={`${r.path}#${r.pointer}`} data-run={r.runId}>Source for {r.name}: {recordName(r.path)}, {runWords(r)}</td>
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-note">Current law means no reform: each figure is the number of new homes the state's own published run{draws ? ` (${formatWhole(draws)} simulated futures)` : ""} finds likely to be permitted over the five years without any bill, as its median and range (the result falls inside the range {RANGE_CHANCE}; one in ten of those futures falls below the low end and one in ten above the high end). No national total is shown: each state's range comes from its own run, and ranges do not add up.</p>
      <p className="text-note">Every figure is copied from its run file, through the figures file bundles/hero.json, which records each run file's SHA-256. Boundaries: Census Bureau cartographic boundary files, 1:500,000 (public domain).</p>
    </>
  );
}
