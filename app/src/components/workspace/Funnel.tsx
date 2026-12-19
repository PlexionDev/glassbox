/**
 * The funnel card (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.2; F5-FUNNEL-PLAN.md sections 1 to 3; D-392), read-only:
 * for the area in scope, or a municipality picked inside it, the four stages Homes the bill allows (Unlocked), Homes
 * that fit on the land (Fits, with its step rows and basis labels), Homes that pay to build (Pencils, or the observed
 * stand-in under coordinator ruling 4) and Additional homes likely permitted in five years, each with its median and range
 * and its exact source on hover and in the sources view, then the area's Five Lenses strip.
 * Every string shown comes from lib/funnel.ts funnelView and lensView; every number is read from the per-area bundles
 * (bundles/pa/funnel_geo, pencils, lenses) or the workspace extract. The legacy card is removed (D-395); an area whose
 * files are missing says so. Bar widths are geometry only; their look is in theme/workspace.css.
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../../lib/loader.ts";
import { decodeLensArea } from "../../../lib/lensFormat.ts";
import { decodeFunnelArea } from "../../../lib/funnelPacked.ts";
import {
  areaPath, commonSetting, funnelView, lensView, MUNI_OFFICIAL_NOTE, municipalitiesFor, settingFor,
  type Area, type Note, type FunnelArea, type FunnelIndex, type FunnelViewPick, type LensArea, type LensIndex, type LensPick, type PencilsArea, type PencilsIndex,
} from "../../../lib/funnel.ts";
import { citeSource, triple, type Cite, type Geo, type PolicyId, type WorkspaceFile } from "../../../lib/workspace.ts";
import { PanelSources } from "./Sources.tsx";
import { namedCodes } from "../../../lib/plain.ts";

const BASE = import.meta.env.BASE_URL;
const cache = new Map<string, Promise<unknown>>();
const load = <T,>(path: string): Promise<T> => {
  if (!cache.has(path)) cache.set(path, fetchReader(`${BASE}bundles/pa`).json(path));
  return cache.get(path) as Promise<T>;
};
const optional = <T,>(path: string): Promise<T | null> => load<T>(path).catch(() => null);

export interface F5Files {
  fi: FunnelIndex; fa: FunnelArea; pi: PencilsIndex; pa: PencilsArea; li: LensIndex | null; la: LensArea | null;
  paths: { funnel: string; pencils: string; lenses: string };
}
export type F5State = { state: "loading" } | { state: "absent" } | { state: "ready"; files: F5Files };

/** Loads the freeze-5 bundles for one area: the funnel and Pencils files together (both or neither), the lenses on their own. */
export function useF5(area: Area | null): F5State {
  const [st, setSt] = useState<F5State>({ state: "loading" });
  const key = area ? areaPath(area) : "";
  useEffect(() => {
    if (!key) { setSt({ state: "absent" }); return; }
    let live = true;
    setSt({ state: "loading" });
    const paths = { funnel: `funnel_geo/${key}.json`, pencils: `pencils/${key}.json`, lenses: `lenses/${key}.json` };
    Promise.all([optional<FunnelIndex>("funnel_geo/index.json"), optional<unknown>(paths.funnel).then((x) => (x ? decodeFunnelArea<FunnelArea>(x) : null)).catch(() => null), optional<PencilsIndex>("pencils/index.json"), optional<PencilsArea>(paths.pencils),
      optional<LensIndex>("lenses/index.json"), optional<unknown>(paths.lenses).then((x) => (x ? decodeLensArea<LensArea>(x) : null)).catch(() => null)])
      .then(([fi, fa, pi, pa, li, la]) => {
        if (!live) return;
        const lens = li && la ? { li, la } : { li: null, la: null };
        setSt(fi && fa && pi && pa ? { state: "ready", files: { fi, fa, pi, pa, ...lens, paths: { funnel: `bundles/pa/${paths.funnel}`, pencils: `bundles/pa/${paths.pencils}`, lenses: `bundles/pa/${paths.lenses}` } } } : { state: "absent" });
      });
    return () => { live = false; };
  }, [key]);
  return st;
}

/** The setting every file in view holds (the area's, and a picked municipality's), else official. */
export function f5Setting(policy: PolicyId, runKey: string | null, all: F5Files[]): string {
  if (!all.length) return "official";
  return commonSetting(settingFor(all[0]!.fi, runKey), policy, all.map((x) => ({ fa: x.fa, pi: x.pi, pa: x.pa, la: x.la })));
}

/** Both views for one area, policy and setting (from f5Setting, so settings never mix). */
export function f5Views(files: F5Files, policy: PolicyId, setting: string, built: { q: [number, number, number]; src: string } | null, changed: boolean): { funnel: FunnelViewPick; lens: LensPick | null; setting: string } {
  return {
    setting,
    funnel: funnelView({ index: files.fi, area: files.fa, pIndex: files.pi, pArea: files.pa, policy, settingKey: setting, built, changed, paths: files.paths }),
    lens: files.li && files.la ? lensView({ area: files.la, index: files.li, policy, settingKey: setting, path: files.paths.lenses }) : null,
  };
}

/** Sets a bar's width as a share of the first stage (geometry only). */
const barWidth = (share: number) => (node: HTMLSpanElement | null) => { if (node) node.style.width = `${Math.max(0, Math.min(1, share)) * 100}%`; };

function NoteLine({ n, block }: { n: Note; block: boolean }) {
  const p = n.src ? { title: n.src, "data-src": n.src } : {};
  return block ? <p className="ws-note" {...p}>{n.text}</p> : <span className="ws-note" {...p}>{n.text}</span>;
}

export function FunnelStages({ pick }: { pick: FunnelViewPick }) {
  if (!pick.ok) return <p className="ws-note" data-f5="message">{pick.message}</p>;
  const v = pick.view;
  const top = v.stages[0]?.homes?.p50 ?? null;
  return (
    <div className="ws-f5" data-f5="funnel">
      {v.fixture && <p className="ws-caveat" data-f5="fixture">Test fixture: these figures are synthetic and stand in for the funnel bundle.</p>}
      <p className="ws-sub">{v.area}, {v.bill}. Median and range over the run's simulated draws.</p>
      {v.notes.map((n) => <NoteLine key={n.text} n={n} block />)}
      <ol className="ws-f5-stages">
        {v.stages.map((s) => (
          <li key={s.id} className={`ws-f5-stage${s.observed ? " ws-f5-observed" : ""}`} data-stage={s.id}>
            <div className="ws-f5-head">
              <span className="ws-f5-label">{s.label}</span>
              <span className="ws-f5-num ws-fig" title={namedCodes(s.src)} data-src={s.src}><strong>{s.headline}</strong></span>
            </div>
            {s.detail && <span className="ws-f5-detail">{s.detail}</span>}
            {!s.observed && <span className="ws-f5-track" aria-hidden="true"><span className="ws-stage-bar" ref={barWidth(top && s.homes ? s.homes.p50 / top : 0)} /></span>}
            <span className="ws-f5-plain">{s.plain}</span>
            {s.rows.length > 0 && <details className="ws-f5-steps">
              <summary>What stands between allowed and fits ({s.rows.length} steps)</summary>
              <ul>
                {s.rows.map((r) => <li key={r.id} title={namedCodes(r.src)} data-src={r.src} data-step={r.id}><strong>{r.name}</strong>: {r.text}{r.basis ? <span className="ws-f5-basis">; {r.basis}</span> : null}</li>)}
              </ul>
            </details>}
            {s.notes.map((n) => <NoteLine key={n.text} n={n} block={false} />)}
          </li>
        ))}
      </ol>
    </div>
  );
}

export function LensStrip({ pick, detail }: { pick: LensPick; detail: boolean }) {
  if (!pick.ok) return <p className="ws-note" data-f5="lens-message">{pick.message}</p>;
  return (
    <div data-f5="lenses">
      {pick.fixture && <p className="ws-caveat" data-f5="fixture">Test fixture: these lens results are synthetic and stand in for the lens bundle.</p>}
      <ul className="ws-lenses">
        {pick.lenses.map((l) => <li key={l.id} className={`ws-lens ws-lens-${l.outcome}`}><strong>{l.name}</strong>: {l.text}{l.fragile ? ", close to a band edge" : ""}</li>)}
      </ul>
      <p>{pick.bottleneck}</p>
      {detail && pick.lenses.map((l) => (
        <details key={l.id} className="ws-f5-steps">
          <summary>{l.name}: {l.checks.length} {l.checks.length === 1 ? "check" : "checks"}{l.reads ? `; ${l.reads}` : ""}</summary>
          <ul>
            {l.checks.map((c) => <li key={c.id} title={namedCodes(c.src)} data-src={c.src}><strong>{c.label}</strong>: {c.used ? <>{c.value ? `${c.value}, ` : ""}{c.word}. {c.band}{c.countyValue ? " (county value)" : ""}</> : <>not used for the colour: {c.reason}</>}</li>)}
          </ul>
        </details>
      ))}
    </div>
  );
}

export function Funnel({ f5, w, wYours, geo, policy, addedFive, addedFiveYours, runKey, yours, areaName }: {
  f5: F5State; w: WorkspaceFile; wYours: WorkspaceFile; geo: Geo; policy: PolicyId; areaName: string;
  /** Five-year added homes, typical economy: official, and under a stored lever run when the settings are one. */
  addedFive: Cite | null; addedFiveYours: Cite | null; runKey: string | null; yours: boolean;
}) {
  const [muni, setMuni] = useState<string>("");
  useEffect(() => setMuni(""), [geo.kind, geo.id]);
  const mf = useF5(muni ? { kind: "municipality", id: muni } : null);
  if (f5.state === "loading") return <p className="ws-note" aria-live="polite">Loading the funnel.</p>;
  if (f5.state === "absent") return <p className="ws-note">The funnel files for this area are missing from this build.</p>;
  const files = f5.files;
  // D-414: the area's funnel, lenses and figures read one stored run; a picked municipality reads official settings
  // (lever settings are stored for the state, counties and districts), and says so in one line
  const setting = f5Setting(policy, runKey, [files]);
  const cite = setting === "official" ? addedFive : addedFiveYours;
  const q = triple(cite);
  const own = f5Views(files, policy, setting, q ? { q, src: citeSource(setting === "official" ? w : wYours, cite) } : null, yours);
  const munis = municipalitiesFor(files.fi, geo);
  const mSetting = muni && mf.state === "ready" ? f5Setting(policy, runKey, [mf.files]) : "official";
  const m = muni && mf.state === "ready" ? f5Views(mf.files, policy, mSetting, null, yours && mSetting === "official" && !runKey) : null;
  const mOfficial = !!m && !!runKey && mSetting === "official";
  return (
    <div className="ws-f5-card">
      <FunnelStages pick={own.funnel} />
      {own.lens && <><h3 className="ws-h3">Five Lenses for {files.fa.name}</h3><LensStrip pick={own.lens} detail={false} /></>}
      {munis.length > 0 && <section className="ws-f5-muni" aria-labelledby="ws-f5-muni-title">
        <h3 id="ws-f5-muni-title" className="ws-h3">A municipality{geo.kind === "state" ? "" : ` in ${areaName}`}</h3>
        <label className="ws-field"><span>Municipality</span>
          <select value={muni} onChange={(e) => setMuni(e.target.value)} data-f5="muni">
            <option value="">Choose one of {munis.length}</option>
            {munis.map((x) => <option key={x.id} value={x.id}>{geo.kind === "county" ? x.name : `${x.name}, ${w.counties[x.county]?.name ?? x.county}`}</option>)}
          </select>
        </label>
        {muni && mf.state === "loading" && <p className="ws-note" aria-live="polite">Loading the municipality.</p>}
        {mOfficial && <p className="ws-note" data-f5="muni-official">{MUNI_OFFICIAL_NOTE}</p>}
        {m && <><FunnelStages pick={m.funnel} />{m.lens && <><h4 className="ws-h4">Five Lenses</h4><LensStrip pick={m.lens} detail={false} /></>}</>}
      </section>}
      <PanelSources panel="funnel-f5" lines={[...(own.funnel.ok ? own.funnel.view.sources : []), ...(own.lens?.ok ? own.lens.sources : []), ...(m?.funnel.ok ? m.funnel.view.sources : [])]} codes={["D-392", files.pi.registration]} />
    </div>
  );
}
