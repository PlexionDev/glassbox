/**
 * Committee-room presenter mode (D-537): a setup form (state, chamber, the member's district, the results to show), then
 * one result per screen in big type with the member's district highlighted on its chamber's map. Keyboard and clicker:
 * right, down, Page Down, space or Enter for the next screen; left, up, Page Up or Backspace for the one before; Home and
 * End; F for full screen; Escape back to the setup. Light theme only. The slide text is lib/presenter.ts slidesFor(),
 * the cards' own labels and range wording; the page sends nothing anywhere.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import type { WorkspaceFile } from "../../lib/workspace.ts";
import { parseAnswers, ECONOMIES, ECONOMY_LABEL, type Economy, type AnswersFile } from "../../lib/answers.ts";
import { keyAction, orderedChoices, outline, slidesFor, slideRunId, step, type Chamber, type DistrictDraws, type Shapes, type Slide } from "../../lib/presenter.ts";
import { FREEZE } from "../../lib/freeze.ts";
import { MEMBERS_SOURCE, memberDistrictId, type MembersFile } from "../../lib/members.ts";
import { useLockedAdu } from "./workspace/RangeContext.tsx";
import { ResultLabel } from "./ResultLabel.tsx";
import { diedLine } from "./hero/rulings.ts";
import { readParam } from "./url.ts";
import { NotCovered } from "./NotCovered.tsx";

const BASE = import.meta.env.BASE_URL;
interface IndexFile { states: { abbr: string; name: string; folder: string; districts?: boolean }[] }
interface DistrictRow { district: string; chamber: Chamber; name: string }
interface StateData { abbr: string; workspace: WorkspaceFile | null; answers: AnswersFile; draws: DistrictDraws | null; shapes: Shapes | null; rows: DistrictRow[]; members: MembersFile | null; bills: unknown }

function useStateData(abbr: string, folder: string | undefined): { data: StateData | null; error: string | null } {
  const [data, setData] = useState<StateData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!folder) return;
    let live = true;
    const r = fetchReader(`${BASE}bundles/${folder}`);
    const opt = (p: Promise<unknown>) => p.catch(() => null);
    setError(null);
    Promise.all([r.json("answers.json"), opt(r.json("districts/draws.json")), opt(r.json("districts/shapes.json")), opt(r.json("districts/districts.json")),
      opt(fetchReader(`${BASE}bundles/members`).json(`${abbr.toLowerCase()}.json`)), abbr === "PA" ? opt(r.json("bills.json")) : null, abbr === "PA" ? opt(r.json("workspace.json")) : null])
      .then(([a, d, s, rows, m, b, workspace]) => {
        if (!live) return;
        setData({ abbr, workspace: workspace as WorkspaceFile | null, answers: parseAnswers(a), draws: d as DistrictDraws | null, shapes: s as Shapes | null, rows: (rows as DistrictRow[] | null) ?? [], members: m as MembersFile | null, bills: b });
      })
      .catch(() => { if (live) { setData(null); setError(`The published results for ${abbr} could not be read.`); } });
    return () => { live = false; };
  }, [abbr, folder]);
  return { data: data?.abbr === abbr ? data : null, error };
}

function DistrictMap({ shapes, chamber, id }: { shapes: Shapes; chamber: Chamber; id: string }) {
  const o = useMemo(() => outline(shapes, chamber), [shapes, chamber]);
  return (
    <svg className="present-map" viewBox={`0 0 ${o.w} ${o.h}`} role="img" aria-label={`Map of the ${chamber === "house" ? "House" : "Senate"} districts with this district highlighted`}>
      {o.paths.filter((p) => p.id !== id).map((p) => <path key={p.id} d={p.d} className="present-map-other" />)}
      {o.paths.filter((p) => p.id === id).map((p) => <path key={p.id} d={p.d} className="present-map-member" />)}
    </svg>
  );
}

/** Keep the entire unit on a readable line even on a small projector. */
function Count({ text, local = false }: { text: string; local?: boolean }) {
  const split = text.indexOf(" more ");
  return <p className={local ? "present-district-big" : "present-big"}>
    {split < 0 ? text : <>{text.slice(0, split)} <span className="present-unit">{text.slice(split + 1)} permitted</span></>}
  </p>;
}

function SlideView({ s, data, chamber, district }: { s: Slide; data: StateData; chamber: Chamber; district: string | null }) {
  if (s.kind === "title") return (
    <div className="present-slide present-title">
      <h1>{s.title}</h1>
      <p className="present-sub">{s.subtitle}</p>
      {s.member && <p className="present-member">{s.member}</p>}
      {data.shapes && district && <DistrictMap shapes={data.shapes} chamber={chamber} id={district} />}
      <p className="present-note">{s.note}</p>
    </div>
  );
  if (s.kind === "close") return (
    <div className="present-slide present-close">
      <h1>{s.title}</h1>
      <ul>{s.lines.map((l) => <li key={l}>{l}</li>)}</ul>
    </div>
  );
  return (
    <div className={`present-slide present-result${s.district ? " present-has-district" : ""}`} data-present-result={s.id}>
      <h1>{s.title}</h1>
      {s.died && <p className="present-died" data-bill-status="died">{s.died}</p>}
      <ResultLabel label={s.label} className="present-label" />
      {s.scenario && <p className="present-scenario">{s.scenario}</p>}
      <div className="present-figures">
        <section className="present-state" aria-label="Statewide">
          <Count text={s.big} />
          <p className="present-what">{s.what}</p>
          <p className="present-range">{s.range}</p>
        </section>
        {(s.district || s.districtNote) && (
          <section className="present-district" aria-label="The member's district">
            {data.shapes && district && <DistrictMap shapes={data.shapes} chamber={chamber} id={district} />}
            {s.district ? <>
              <p className="present-district-name">{s.district.name}</p>
              <Count text={s.district.big} local />
              <p className="present-range">{s.district.range}</p>
              <p className="present-local-note">District estimates share out county results. The local range may be too narrow.</p>
            </> : <p className="present-what">{s.districtNote}</p>}
          </section>
        )}
      </div>
    </div>
  );
}

export function Presenter() {
  const [index, setIndex] = useState<IndexFile["states"]>([]);
  const [abbr, setAbbr] = useState((readParam("state") ?? "PA").toUpperCase());
  const [chamber, setChamber] = useState<Chamber>(readParam("chamber") === "senate" ? "senate" : "house");
  const [district, setDistrict] = useState<string | null>(readParam("district"));
  const [picks, setPicks] = useState<string[] | null>(readParam("results")?.split(",").filter(Boolean) ?? null);
  const [economy, setEconomy] = useState<Economy>(() => {
    const key = readParam("economy");
    return abbr === "PA" && (key === "expansion" || key === "downturn") ? key : "typical";
  });
  const [on, setOn] = useState(false);
  const [at, setAt] = useState(0);
  const [watch, setWatch] = useState<unknown>(null);
  const adu = useLockedAdu();
  const stage = useRef<HTMLDivElement>(null);
  const screen = useRef<HTMLDivElement>(null);
  const start = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    fetchReader(`${BASE}bundles`).json("index.json").then((x) => setIndex((x as IndexFile).states.slice().sort((a, b) => a.name.localeCompare(b.name, "en")))).catch(() => setIndex([]));
    fetchReader(`${BASE}bundles`).json("bill_watch.json").then(setWatch).catch(() => undefined);
  }, []);
  const folder = index.find((s) => s.abbr === abbr)?.folder;
  const { data, error } = useStateData(abbr, folder);
  const choices = data ? orderedChoices(data.answers) : [];
  const economies = ECONOMIES.filter(e => choices.every(c => c.conditions[e]?.five_year));
  const picked = picks ?? choices.map((c) => c.id);
  const rows = (data?.rows ?? []).filter((r) => r.chamber === chamber);
  const row = rows.find((r) => r.district === district) ?? null;
  const member = row ? data?.members?.members.find((m) => m.chamber === chamber && memberDistrictId(m) === row.district)?.name ?? null : null;

  const slides = useMemo(() => data ? slidesFor({
    answers: data.answers, picks: picked, draws: data.draws, workspace: data.workspace, economy,
    district: row ? { chamber, id: row.district, name: row.name, member } : null,
    adu, died: (id) => diedLine(data.bills, watch, abbr, id),
  }) : [], [data, economy, picked.join(","), row, chamber, member, adu, watch, abbr]);

  const fullscreen = useCallback(() => {
    const el = stage.current;
    if (!el) return;
    if (document.fullscreenElement) void document.exitFullscreen?.();
    else void el.requestFullscreen?.().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!on) return;
    stage.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      // Leave native activation to the focused presentation control.
      if ((e.key === " " || e.key === "Enter") && e.target instanceof HTMLElement && e.target.closest("button, a")) return;
      // A zoomed or small screen may need to scroll. Leave the vertical
      // arrows available there. Left/right and clickers still change slides.
      if (screen.current && screen.current.scrollHeight > screen.current.clientHeight &&
        (e.key === "ArrowUp" || e.key === "ArrowDown") && e.target === screen.current) return;
      const m = keyAction(e.key);
      if (!m || e.altKey || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      if (m === "exit") { if (document.fullscreenElement) void document.exitFullscreen?.(); setOn(false); return; }
      if (m === "fullscreen") { fullscreen(); return; }
      setAt((x) => step(x, slides.length, m));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [on, slides.length, fullscreen]);

  useEffect(() => {
    if (screen.current) screen.current.scrollTop = 0;
  }, [at]);

  const wasPresenting = useRef(false);
  useEffect(() => {
    if (!on && wasPresenting.current) start.current?.focus();
    wasPresenting.current = on;
  }, [on]);

  // keep the address in step with the setup, so a staff member can bookmark a member's deck
  useEffect(() => {
    const u = new URL(window.location.href);
    u.searchParams.set("state", abbr); u.searchParams.set("chamber", chamber);
    if (economy !== "typical") u.searchParams.set("economy", economy); else u.searchParams.delete("economy");
    if (district) u.searchParams.set("district", district); else u.searchParams.delete("district");
    if (picks) u.searchParams.set("results", picks.join(",")); else u.searchParams.delete("results");
    window.history.replaceState(null, "", u.toString());
  }, [abbr, chamber, district, picks, economy]);

  if (on && data && slides.length) {
    const s = slides[Math.min(at, slides.length - 1)]!;
    const run = slideRunId(data.answers, s);
    const citation = s.kind !== "result" ? FREEZE.tag : run ? `run ${run}` : "Run ID unavailable";
    return (
      <div className="present-stage" ref={stage} tabIndex={-1} role="region" aria-roledescription="presentation" aria-label={`Screen ${at + 1} of ${slides.length}`}>
        <div ref={screen} className="present-screen" tabIndex={0} role="region" aria-label="Slide content" aria-live="polite"><SlideView key={at} s={s} data={data} chamber={chamber} district={row?.district ?? null} /></div>
        <nav className="present-nav" aria-label="Presentation">
          <button type="button" className="button" onClick={() => setAt((x) => step(x, slides.length, "prev"))} disabled={at === 0}>Back</button>
          <span className="present-count">{at + 1} of {slides.length} · {data.answers.state} · {citation}</span>
          <button type="button" className="button" onClick={fullscreen}>Full screen</button>
          <button type="button" className="button" onClick={() => setOn(false)}>End</button>
          <button type="button" className="button button-primary" onClick={() => setAt((x) => step(x, slides.length, "next"))} disabled={at === slides.length - 1}>Next</button>
        </nav>
      </div>
    );
  }

  const stateMenu = <label>State
    <select value={abbr === "MT" ? "" : abbr} onChange={(e) => { setAbbr(e.target.value); setEconomy("typical"); setDistrict(null); setPicks(null); }}>
      {abbr === "MT" && <option value="" disabled>Choose a state</option>}
      {(index.length ? index : [{ abbr: "PA", name: "Pennsylvania", folder: "pa" }]).map((s) => <option key={s.abbr} value={s.abbr}>{s.name}</option>)}
    </select>
  </label>;
  if (abbr === "MT") return <NotCovered abbr={abbr} page="Presenter mode" covered={index}
    hrefFor={a => `${BASE}present/?state=${a}`} h1>{stateMenu}</NotCovered>;

  return (
    <section className="present-setup" aria-labelledby="present-title">
      <h1 id="present-title">Presenter mode</h1>
      <p className="landing-lede">For a committee room or a hearing: one result per screen in big type, with the member's district shown on the map. Use a clicker or the arrow keys to move, F for full screen and Escape to stop. The figures, labels and ranges are the same as on the result cards.</p>
      {error && <p className="notice" role="alert">{error}</p>}
      <form className="present-form" onSubmit={(e) => { e.preventDefault(); setAt(0); setOn(true); }}>
        {stateMenu}
        <label>Chamber
          <select value={chamber} onChange={(e) => { setChamber(e.target.value as Chamber); setDistrict(null); }}>
            <option value="house">House</option>
            <option value="senate">Senate</option>
          </select>
        </label>
        <label>The member's district
          <select value={district ?? ""} onChange={(e) => setDistrict(e.target.value || null)}>
            <option value="">No district (statewide only)</option>
            {rows.map((r) => <option key={r.district} value={r.district}>{r.name}</option>)}
          </select>
        </label>
        {abbr === "PA" && <label>Economy
          <select value={economy} onChange={e => setEconomy(e.target.value as Economy)}>
            {economies.map(e => <option key={e} value={e}>{ECONOMY_LABEL[e]}</option>)}
          </select>
        </label>}
        {member && <p className="text-note">Member for this district: {member} ({MEMBERS_SOURCE}).</p>}
        <fieldset className="present-picks">
          <legend>Results to show, one per screen</legend>
          {choices.map((c) => (
            <label key={c.id} className="present-pick">
              <input type="checkbox" checked={picked.includes(c.id)} onChange={(e) => setPicks(e.target.checked ? [...picked, c.id] : picked.filter((x) => x !== c.id))} />
              {c.label}
            </label>
          ))}
        </fieldset>
        <button ref={start} type="submit" className="button button-primary" disabled={!data || !economies.includes(economy) || !choices.some((choice) => picked.includes(choice.id))}>Start presenting</button>
      </form>
    </section>
  );
}
