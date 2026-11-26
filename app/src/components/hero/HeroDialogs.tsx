/** The front door's dialogs (D-437): "How was this made?" (the calculation, the run and its sources, from the bundle)
 *  and "Find a district" (a keyboard-searchable list of every area at the chosen level with its figure; choosing one
 *  centres the map on it and pins its reading). Native <dialog>. */
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { AnswersFile, Choice, Economy } from "../../../lib/answers.ts";
import { plain, type AreaSet } from "../../../lib/hero.ts";
import { formatCount } from "../../../lib/stats.ts";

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
            <h3>The calculation</h3>
            <p>{plain(choice.math.equation)}</p>
            <dl>
              {choice.math.steps.slice(0, 8).map((s) => (
                <Fragment key={s.label}><dt>{plain(s.label)}</dt><dd>{plain(s.value)}{s.source ? <> <span className="mono">{plain(s.source)}</span></> : null}</dd></Fragment>
              ))}
            </dl>
            <h3>Where the map's figures come from</h3>
            <p>{areas?.source ? plain(areas.source) : "No area figures are drawn for this choice."} {areas?.level !== "counties" && areas?.source ? "District figures share each county's homes out to its districts by population." : ""}</p>
            {economy !== "typical" && <p>Economy: {economy}. {plain(answers.economy_limits[0] ?? "")}</p>}
            <h3>Reproduce</h3>
            <dl>
              <dt>Run</dt><dd className="mono">{run.run_id}</dd>
              <dt>Command</dt><dd className="mono">{run.command}</dd>
              <dt>Model code</dt><dd className="mono">{run.model_code_sha256}</dd>
              <dt>Assumptions</dt><dd>{plain(run.assumptions_versions.join(", "))}</dd>
            </dl>
            <h3>Sources</h3>
            <ul>{run.data_versions.slice(0, 12).map((d) => <li key={d.source}>{plain(d.source)}: {plain(d.version)}</li>)}</ul>
            {run.data_versions.length > 12 && <p>{run.data_versions.length - 12} more sources in the full result.</p>}
            <p><a href={fullHref}>Open the full result</a> for every figure's calculation, the editable assumptions and the odds.</p>
          </>
        )}
      </div>
    </dialog>
  );
}

export function FindDialog({ open, onClose, areas, names, onPick, levelLabel, title }: {
  open: boolean; onClose: () => void; areas: AreaSet | null; names: { id: string; name: string }[]; onPick: (id: string) => void; levelLabel: string; title: string;
}) {
  const ref = useDialog(open, onClose);
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return names.filter((n) => !s || n.name.toLowerCase().includes(s) || n.id === s.padStart(3, "0"));
  }, [names, q]);
  return (
    <dialog ref={ref} className="hero-dialog" aria-labelledby="find-title">
      <div className="hero-dialog-body">
        <button type="button" className="hero-btn hero-btn-ghost hero-dialog-close" onClick={onClose}>Close</button>
        <h2 id="find-title">{title}</h2>
        <p>{levelLabel}, with each one's median added homes. Choose one to centre the map on it and read its range.</p>
        <label className="visually-hidden" htmlFor="find-q">Search by name or number</label>
        <input id="find-q" className="hero-find-input" type="search" placeholder="Name or number" value={q} onChange={(e) => setQ(e.target.value)} />
        <ul className="hero-find-list">
          {list.map((n) => {
            const f = areas?.figures.get(n.id);
            const fig = f ? (f.q ? `median ${formatCount(f.q.p50)}, 80% range ${formatCount(f.q.p10)} to ${formatCount(f.q.p90)}` : "not reached: 0 homes") : "no figure";
            return <li key={n.id}><button type="button" onClick={() => { onPick(n.id); onClose(); }}>{n.name}<span>{fig}</span></button></li>;
          })}
        </ul>
      </div>
    </dialog>
  );
}
