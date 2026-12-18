/** The front door's dialogs (D-437): "How was this made?" (the calculation, the run and its sources, from the bundle)
 *  and "Find a district" (a keyboard-searchable list of every area at the chosen level with its figure; choosing one
 *  centres the map on it and pins its reading). Native <dialog>. D-443: "How was this made?" shows the shared readable
 *  sources view (Provenance.tsx) for the choice: its calculation chain and assumptions as inputs, their sources, the run,
 *  the command and a citation. */
import { matchPlaces, type CountyDistricts, type Muni } from "./findPlaces.ts";
import { useEffect, useMemo, useRef, useState } from "react";
import { periodLabel, type AnswersFile, type Choice, type Economy } from "../../../lib/answers.ts";
import { ProvenanceFor } from "../Provenance.tsx";
import { recordName } from "../../../lib/provenance.ts";
import { plain, type AreaSet } from "../../../lib/hero.ts";
import { formatCount } from "../../../lib/stats.ts";
import { figureWords } from "./findWords.ts";
import { DISTRICT_SPLIT_LINE } from "../../../lib/select.ts";

function useDialog(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    const h = () => onClose();
    d.addEventListener("close", h);
    return () => d.removeEventListener("close", h);
  }, [onClose]);
  return ref;
}

/** The map's figures in plain words: what they are and the record they are read from, with no file path (D-443). */
function mapSourceWords(areas: AreaSet, state: string): string {
  const path = /\b(?:app\/public\/)?((?:bundles|docs\/generated|outputs)\/[\w./-]+\.json)/.exec(areas.source)?.[1];
  const record = path ? recordName(path.replace(/^outputs\/app-runs\//, "app-runs/")) : "the published run";
  const level = areas.level === "counties" ? "county" : areas.level === "senate" ? "Senate district" : "House district";
  return `Each ${level} figure on the map is that area's median over five years, with its range, from ${state}'s published run, read from the record \u201c${record}\u201d.`;
}

export function HowDialog({ open, onClose, answers, choice, economy, areas, fullHref }: {
  open: boolean; onClose: () => void; answers: AnswersFile | null; choice: Choice | null; economy: Economy; areas: AreaSet | null; fullHref: string;
}) {
  const ref = useDialog(open, onClose);
  const run = answers && choice ? answers.runs[choice.run] : null;
  return (
    <dialog ref={ref} className="hero-dialog" aria-labelledby="how-title">
      <div className="hero-dialog-body">
        <button type="button" className="hero-btn hero-btn-ghost hero-dialog-close" onClick={onClose}>Close</button>
        {answers && choice && run && (
          <>
            <h2 id="how-title">How was this made?</h2>
            <p>{plain(choice.description)}</p>
            <h3>Where the map's figures come from</h3>
            <p>{areas?.source ? mapSourceWords(areas, answers.state) : "No area figures are drawn for this choice."} {areas?.level !== "counties" && areas?.source ? DISTRICT_SPLIT_LINE : ""} {areas?.source ? "The exact file and position are under Reproduce this, below." : ""}</p>
            {economy !== "typical" && <p>Economy: {economy}. {plain(answers.economy_limits[0] ?? "")}</p>}
            {/* D-443: the calculation, its inputs and sources, the run, the command and a citation, in the shared sources view */}
            <ProvenanceFor headingLevel={3} meta={{
              id: `how-${choice.id}`,
              topic: choice.kind === "bill" ? "bills" : "reform",
              title: `${answers.state}: ${choice.label}`,
              figure: `${choice.label}, ${answers.state}`,
              what: `median and range of added homes likely permitted over five years, ${periodLabel(answers.forecast_years)}, relative to current law, ${economy} economy`,
              lines: [`published run ${run.run_id}`, `bundles/${answers.state_abbr.toLowerCase()}/answers.json#/choices/${answers.choices.indexOf(choice)}/math`],
              runIds: [run.run_id],
              rawSources: areas?.source ? [areas.source] : undefined,
              steps: choice.math.steps,
              assumptions: choice.assumptions,
            }} />
            <p><a href={fullHref}>Open the full result</a> for every figure's calculation, the editable assumptions and the odds.</p>
          </>
        )}
      </div>
    </dialog>
  );
}

export type FindPlaces = {
  counties: { id: string; name: string }[]; munis: Muni[];
  /** a county's own districts (places.json, every state but Pennsylvania); without it, those of its municipalities */
  countyDistricts?: CountyDistricts;
  /** the tab: a place lists its House or Senate districts, or on the Counties tab its county */
  level: "counties" | "house" | "senate"; one: string;
};

export function FindDialog({ open, onClose, areas, names, onPick, levelLabel, title, places, alreadyLaw = null }: {
  open: boolean; onClose: () => void; areas: AreaSet | null; names: { id: string; name: string }[]; onPick: (id: string) => void; levelLabel: string; title: string; places?: FindPlaces | null;
  /** r6fix: the result's "already state law" line (answers.json already_law), when the state's law already does what the reform does */
  alreadyLaw?: string | null;
}) {
  const ref = useDialog(open, onClose);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { if (open) input.current?.focus(); }, [open]);
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return names.filter((n) => !s || n.name.toLowerCase().includes(s) || n.id === s.padStart(3, "0"));
  }, [names, q]);
  const hits = useMemo(() => (places ? matchPlaces(q, places.counties, places.munis, places.countyDistricts) : []), [places, q]);
  const nameOf = useMemo(() => new Map(names.map((n) => [n.id, n.name])), [names]);
  return (
    <dialog ref={ref} className="hero-dialog" aria-labelledby="find-title">
      <div className="hero-dialog-body">
        <button type="button" className="hero-btn hero-btn-ghost hero-dialog-close" onClick={onClose}>Close</button>
        <h2 id="find-title">{title}</h2>
        <p>{areas ? `${levelLabel}, with each one's median added homes. Choose one to centre the map on it and read its range.` : `${levelLabel}. Choose one to centre the map on it.`}{places ? " Type a county or town to see the districts that cover it." : ""}</p>
        {alreadyLaw && areas && <p className="hero-meta" data-find-already-law="1">{alreadyLaw.replace(/^Read this first: /, "")}</p>}
        <label className="visually-hidden" htmlFor="find-q">{places ? "Search by name, number, county or municipality" : "Search by name or number"}</label>
        {/* a11y lane (docs/ACCESSIBILITY-CHECK.md): the dialog opens in the search box, so typing filters at once (a space typed on the Close button closed it) */}
        <input id="find-q" className="hero-find-input" type="search" placeholder={places ? "Name, number, county or town" : "Name or number"} value={q} onChange={(e) => setQ(e.target.value)} ref={input} aria-controls="find-list" />
        <p className="visually-hidden" role="status">{list.length + hits.length} {list.length + hits.length === 1 ? "match" : "matches"}</p>
        {places && hits.length > 0 && (
          <div className="hero-find-places" data-find-places="1">
            {hits.map((h) => {
              const ids = (places.level === "counties" ? [h.county] : places.level === "house" ? h.house : h.senate).filter((id) => nameOf.has(id));
              return (
                <section key={h.key} className="hero-find-place">
                  <h3>{h.name}</h3>
                  <p className="hero-meta">{places.level === "counties"
                    ? (h.kind === "county" ? "This county:" : `${h.name} is in ${h.countyName}:`)
                    : ids.length ? `${places.one[0]!.toUpperCase()}${places.one.slice(1)}${ids.length > 1 ? "s" : ""} covering ${h.kind === "municipality" ? `${h.name} (${h.countyName})` : h.name}:`
                    : `No ${places.one} is listed for ${h.name}.`}</p>
                  <ul className="hero-find-chips">{ids.map((id) => <li key={id}><button type="button" onClick={() => { onPick(id); onClose(); }}>{nameOf.get(id) ?? id}{areas ? <span>: {figureWords(areas, id, !!alreadyLaw)}</span> : null}</button></li>)}</ul>
                </section>
              );
            })}
          </div>
        )}
        <ul className="hero-find-list" id="find-list">
          {list.map((n) => {
            const fig = areas ? figureWords(areas, n.id, !!alreadyLaw) : "";
            return <li key={n.id}><button type="button" onClick={() => { onPick(n.id); onClose(); }}>{n.name}<span>{fig}</span></button></li>;
          })}
        </ul>
      </div>
    </dialog>
  );
}
