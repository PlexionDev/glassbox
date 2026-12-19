/**
 * District map: polygons shaded by a chosen measure. MapLibre GL, no basemap
 * and no tile service; district polygons only. A table below carries the same
 * numbers for keyboard and screen-reader use.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as MlMap, GeoJSONSource, MapMouseEvent } from "maplibre-gl";
import type { Bundle, Chamber } from "../../lib/contract.ts";
import { DISTRICT_CAVEAT, showDistrictCaveat, MAP_MEASURES, chamberScale, chambersPresent, detailFor, differenceFor, differencesOf, districtIds, districtName, measureValue, statFor, type MapMeasure } from "../../lib/select.ts";
import { formatCount } from "../../lib/stats.ts";
import { mapColors } from "../theme/map-colors.ts";
import { MarketContext, MarketContextError, hasMarketContext, usePulse } from "./MarketContext.tsx";
import { Tabs } from "./Tabs.tsx";
import { districtMechanism, DistrictLabel, useScenarioMechanisms, DistrictDetailLines, NotAssessedLines, RangeText } from "./DistrictFigure.tsx";
import { RangesNote } from "./RangesNote.tsx";
import { REACH_READINGS, uncertainReachText } from "../../lib/scope.ts";
import { UNIFORM_NOTE } from "../../lib/results.ts";
import { plainCodes } from "../../lib/plain.ts";
import { DistrictMembers, useMembersRecord } from "./DistrictMembers.tsx";
import { labelCanvas } from "./mapA11y.ts";

/** D-360: where a bill's reading leaves places out and that reading is a question for counsel, its unreached districts read "uncertain reach". */
const isUncertain = (scenario: string) => REACH_READINGS[scenario as keyof typeof REACH_READINGS]?.modelled === "excluded";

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


/** stateAbbr: the two-letter state, for its members record (a11y lane, docs/ACCESSIBILITY-CHECK.md); none for a fixture bundle. */
export function DistrictMap({ bundle, stateAbbr }: { bundle: Bundle; stateAbbr?: string }) {
  const chambers = chambersPresent(bundle);
  const scenarios = bundle.manifest.scenarios;
  const diffs = differencesOf(bundle);
  const [chamber, setChamber] = useState<Chamber>(chambers[0] ?? "house");
  const [scenario, setScenario] = useState(scenarios[0]?.id ?? "");
  const [measure, setMeasure] = useState<MapMeasure>("p50");
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState("estimate");
  const pulse = usePulse();
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const [ready, setReady] = useState(false);
  const [mapFailed, setMapFailed] = useState(false);
  const mechanisms = useScenarioMechanisms(bundle.manifest.fixture ? null : bundle.manifest.state);
  const membersRec = useMembersRecord(stateAbbr && !bundle.manifest.fixture ? stateAbbr : null);

  // D-271: the shading is one bill or a paired difference ("diff:<id>", one bill minus another, draw by draw).
  const diff = scenario.startsWith("diff:") ? diffs.find((x) => `diff:${x.id}` === scenario) ?? null : null;
  // D-205, D-241: a district the bill does not reach adds 0 homes in every draw; it is hatched as "not reached" and labelled 0 homes.
  const unsure = !diff && isUncertain(scenario);
  const notReached = useMemo(() => new Set(diff ? [] : districtIds(bundle, chamber).filter((id) => detailFor(bundle, chamber, id, scenario)?.reached === false)), [bundle, chamber, scenario, diff]);
  const values = useMemo(() => {
    const v: Record<string, number> = {};
    for (const id of districtIds(bundle, chamber)) if (!notReached.has(id)) {
      const st = diff ? differenceFor(bundle, diff.id, chamber, id) : statFor(bundle, chamber, id, scenario);
      if (st) v[id] = measureValue(st, measure);
    }
    return v;
  }, [bundle, chamber, scenario, measure, notReached, diff]);
  // D-271: every bill and measure in a chamber shares one scale, so shades compare across views; a difference has its own, labelled.
  const [lo, hi] = useMemo(() => {
    if (!diff) return chamberScale(bundle, chamber);
    const a = Object.values(values);
    return a.length ? [Math.min(...a), Math.max(...a)] as const : [0, 0] as const;
  }, [bundle, chamber, values, diff]);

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
    setMapFailed(false);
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
            { id: "selection-halo", type: "line", source: "d", filter: ["==", ["get", "district"], ""], paint: { "line-color": colors.background, "line-width": 5 } },
            { id: "selection-line", type: "line", source: "d", filter: ["==", ["get", "district"], ""], paint: { "line-color": colors.selection, "line-width": 2.5 } },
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
      m.on("load", () => { labelCanvas(m); m.resize(); m.fitBounds(boundsOf(bundle.geometry), { padding: 20, animate: false }); setReady(true); });
      m.on("click", "fill", (e: MapMouseEvent & { features?: { properties?: Record<string, unknown> }[] }) => {
        const d = e.features?.[0]?.properties?.district;
        if (typeof d === "string") setSelected(d);
      });
      m.on("mouseenter", "fill", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "fill", () => (m.getCanvas().style.cursor = ""));
      map.current = m;
    }).catch(() => { if (!dead) setMapFailed(true); });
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

  useEffect(() => {
    if (!ready) return;
    for (const layer of ["selection-halo", "selection-line"]) {
      map.current?.setFilter(layer, ["==", ["get", "district"], selected ?? ""]);
    }
  }, [ready, selected]);

  useEffect(() => setSelected(null), [chamber]);
  useEffect(() => setTab("estimate"), [selected]);

  const sc = scenarios.find((s) => s.id === scenario);
  // The two bills in a paired view can have the same label. Keep it visible once, above the map.
  const labelled = new Set((diff ? [diff.a, diff.b] : [scenario]).map((id) => districtMechanism(id, mechanisms)));
  const viewLabel = diff ? diff.label : sc?.bill ?? "";
  const unit = sc?.unit ?? scenarios[0]?.unit ?? "homes";
  const measureLabel = MAP_MEASURES.find((m) => m.id === measure)?.label ?? "";
  const detail = selected ? scenarios.map((s) => ({ s, st: statFor(bundle, chamber, selected, s.id) })) : null;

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
            {diffs.map((x) => <option key={x.id} value={`diff:${x.id}`}>{x.label} (paired difference)</option>)}
          </select>
        </label>
        <label>Shade by{" "}
          <select value={measure} onChange={(e) => setMeasure(e.target.value as MapMeasure)}>
            {MAP_MEASURES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          </select>
        </label>
      </div>

      {!bundle.manifest.fixture && [...labelled].map((id) => <DistrictLabel id={id} mechanisms={mechanisms} key={id} />)}
      <div className="map-grid">
        {bundle.geometry ? (
          <div>
            {mapFailed && <p role="status" className="notice">The map could not load. The table below has the same district figures.</p>}
            <div hidden={mapFailed} ref={el} className="map-canvas" role="group" aria-label={`Map of ${chamber} districts shaded by ${measureLabel} for ${viewLabel}${notReached.size ? `; ${notReached.size} districts ${unsure ? "where the bill's reach is uncertain" : "the bill does not reach"} are hatched` : ""}. A table with the same numbers follows.`} />
            <div className="map-legend" aria-hidden="true">
              <span>{formatCount(lo)}</span>
              <span className="map-ramp" />
              <span>{formatCount(hi)}</span>
              <span className="text-small"> {unit}, {measureLabel.toLowerCase()}{diff ? `, ${diff.label}` : ""}</span>
              {notReached.size > 0 && <><span className="map-not-reached" /><span className="text-small">{unsure ? "uncertain reach: a question for counsel (no homes counted under the reading Glassbox uses)" : "0 homes (not reached by the bill)"}</span></>}
            </div>
            <p className="text-small">{diff
              ? `Colour scale for this difference only (its lowest to its highest district value); it is not comparable with the bill views. ${plainCodes(diff.method)}`
              : `One colour scale for every bill and every measure in the ${chamber === "house" ? "House" : "Senate"}: ${formatCount(lo)} to ${formatCount(hi)} ${unit}, so the same shade means the same number across views.`}</p>
            <p className="text-small" data-uniform="district-map">{UNIFORM_NOTE}</p>
            {showDistrictCaveat(bundle.manifest) && <p className="text-small"><strong>{DISTRICT_CAVEAT}</strong>: each county's homes are shared out to its districts by population, with no allowance for where in the county they are built.</p>}
          </div>
        ) : (
          <p className="notice">District shapes are not in this bundle (they come from the districts build, <code>make districts</code>, which has not run here), so the map is not drawn. The table below holds every district; select one to see its range.</p>
        )}
        <section className="panel" aria-label="Selected district">
          {detail && selected ? (() => {
            const estimate = (
            <div aria-live="polite">
              {detail.map(({ s, st }) => (
                <div key={s.id}>
                  {(() => {
                    const dt = detailFor(bundle, chamber, selected, s.id);
                    const head = <><strong>{s.bill}</strong>{s.stand_in && <> <span className="badge badge-stand-in">{s.stand_in}</span></>}</>;
                    if (dt && !dt.reached) return isUncertain(s.id) ? <p data-reach="uncertain">{head}: {uncertainReachText(s.id)}.</p> : <p>{head}: 0 homes (not reached by the bill).</p>;
                    return (
                      <>
                        {/* the label again in the district's own panel, before its figure */}
                        {!bundle.manifest.fixture && <DistrictLabel id={s.id} mechanisms={mechanisms} />}
                        <p>{head}: additional {s.unit} likely to be permitted over five years relative to current law, <RangeText s={st} path={dt ? `${dt.source}/homes_added_five_year` : undefined} run={dt ? s.run_id : undefined} />.{s.run_id && <span className="text-small"> Run {s.run_id}: {s.command}</span>}</p>
                        {dt && <DistrictDetailLines d={dt} runId={s.run_id} caveat={showDistrictCaveat(bundle.manifest)} />}
                      </>
                    );
                  })()}
                </div>
              ))}
              {diffs.map((x) => {
                const st = differenceFor(bundle, x.id, chamber, selected);
                return st && <p key={x.id}><strong>{x.label}</strong> (paired draws, {unit}): <RangeText s={st} />. <span className="text-small">{x.method} Runs {x.run_ids.join(" and ")}.</span></p>;
              })}
              {/* D-246: the shortage balance (and the long-range shortage note built on it) is not assessed; named, not shown */}
              <NotAssessedLines items={bundle.manifest.not_assessed} />
              {bundle.manifest.fixture && <p className="text-small">Fixture numbers, not model output.</p>}
            </div>
            );
            const fips = bundle.manifest.state_fips;
            // Market context (D-193): the district's state readings plus its metro where one maps cleanly; no tab for a
            // state without readings (masked states, D-157) or for a fixture bundle.
            return (
              <>
                <h2>{districtName(bundle, chamber, selected)}</h2>
                {stateAbbr && !bundle.manifest.fixture && <DistrictMembers f={membersRec === "failed" ? null : membersRec} failed={membersRec === "failed"} chamber={chamber} districtId={selected} districtName={districtName(bundle, chamber, selected)} heading={chamber === "house" ? "Represented in the House by" : "Represented in the Senate by"} />}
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
        </section>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <caption>{chamber === "house" ? "House" : "Senate"} districts, {viewLabel}: {measureLabel.toLowerCase()}</caption>
          <thead><tr><th scope="col">District</th><th scope="col">Value ({unit})</th></tr></thead>
          <tbody>
            {districtIds(bundle, chamber).map((id) => (
              <tr key={id} aria-selected={selected === id}>
                <th scope="row"><button type="button" className="link-button" onClick={() => setSelected(id)}>{districtName(bundle, chamber, id)}</button></th>
                <td className="num">{notReached.has(id) ? (unsure ? "uncertain reach" : "0 homes (not reached)") : formatCount(values[id] ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bundle.manifest.fixture && <p className="text-note">Shapes are invented rectangles in a fixture bundle. Real boundaries (Census state legislative districts, public domain) come from the districts build.</p>}
      {sc?.stand_in && <p className="text-note">{sc.bill}: {sc.stand_in}.</p>}
      <RangesNote ranges={bundle.manifest.ranges} />
      {bundle.manifest.note && <p className="text-note">{plainCodes(bundle.manifest.note)}</p>}
    </>
  );
}
