/**
 * Build your own scenario (D-442), mountable anywhere that has Pennsylvania's lever file (the workspace mounts it; the
 * front door can mount OwnScenarioMount, which loads the file itself). A staffer picks a starting point, sets the levers
 * the model supports there (lot size, homes allowed, parking, fees, approval time and the rest in lib/levers.ts), and
 * reads the result from the precomputed lever grid, labelled "Your assumptions, not the bill as encoded"; a setting the
 * grid does not hold says so. The figure narrows to the county or district in scope where one is stored, and otherwise
 * shows the whole state, labelled. The settings live in the address (own=, olv=), so a copied link keeps them.
 */
import { useEffect, useState } from "react";
import { LEVER_GROUPS, POLICY_LEVERS, commandFor, effectiveSettings, ledger, loadLevers, settingText, type LeverId, type LeversFile, type Settings } from "../../lib/levers.ts";
import { OWN_BASES, baseOf, gridValues, ownResult, type AreaFigure, type OwnResult, type OwnState } from "../../lib/ownScenario.ts";
import { fetchReader } from "../../lib/loader.ts";
import { formatCount } from "../../lib/stats.ts";
import type { Geo, PolicyId } from "../../lib/workspace.ts";

const LEVEL = { state: "the whole state", county: "this county", house: "this House district", senate: "this Senate district" } as const;

export function FigureLine({ fig, what }: { fig: AreaFigure | null; what: string }) {
  if (!fig) return <p className="ws-note" data-own-figure="none">No figure: {what} has no stored result here.</p>;
  return (
    <p className="own-figure" data-own-figure={fig.level}>
      <strong>{formatCount(fig.q[1])}</strong> added homes over five years in {LEVEL[fig.level]} (80% range {formatCount(fig.q[0])} to {formatCount(fig.q[2])}), typical economy, relative to current law.
      {fig.note && <span className="ws-caveat" data-fallback="true"> {fig.note}</span>}
    </p>
  );
}

/** The controls for one starting point's levers (the same controls and stored settings as the policy panel). */
export function LeverControls({ policy, user, onChange, idPrefix }: { policy: PolicyId; user: Settings; onChange: (s: Settings) => void; idPrefix: string }) {
  const p = POLICY_LEVERS[policy];
  if (!p) return null;
  const eff = effectiveSettings(policy, user);
  const own = new Set(p.levers);
  const set = (k: LeverId, v: unknown) => onChange({ ...user, [k]: v });
  return (
    <div className="ws-lever-set">
      {LEVER_GROUPS.filter((d) => d.control && own.has(d.control.lever)).map((d) => {
        const c = d.control!;
        const v = eff[c.lever];
        const changed = v !== p.official[c.lever];
        const id = `${idPrefix}-${d.id}`;
        return (
          <div key={d.id} className={`ws-lever ${changed ? "ws-lever-yours" : ""}`} data-lever={c.lever}>
            <div className="ws-lever-head"><span className="ws-lever-name" id={id}>{d.label}</span><span className="ws-lever-val">{settingText(c.lever, v)}{changed ? " (yours)" : ""}</span></div>
            {c.kind === "slider" && c.stops
              ? <input type="range" aria-labelledby={id} aria-valuetext={settingText(c.lever, v)} min={0} max={c.stops.length - 1} step={1} value={Math.max(0, c.stops.findIndex((x) => Math.abs(x - Number(v)) < 1e-9))} onChange={(e) => set(c.lever, c.stops![Number(e.target.value)])} />
              : c.kind === "slider"
                ? <input type="range" aria-labelledby={id} aria-valuetext={settingText(c.lever, v)} min={c.min} max={c.max} step={c.step} value={Number(v)} onChange={(e) => set(c.lever, Number(e.target.value))} />
                : <div role="radiogroup" aria-labelledby={id} className="ws-lever-choices">
                  {c.options.filter((o) => !o.only || o.only.includes(policy)).map((o) => <label key={o.value}><input type="radio" name={id} value={o.value} checked={v === o.value} onChange={() => set(c.lever, o.value)} /> {o.label}</label>)}
                </div>}
            <p className="ws-note">{d.plain}</p>
          </div>
        );
      })}
    </div>
  );
}

export function ResultBox({ r, labelOverride, howOverride }: { r: OwnResult; labelOverride?: string; howOverride?: string }) {
  return (
    <div className="own-result" aria-live="polite" data-own-kind={r.kind}>
      <p className={`ws-badge ${r.kind === "official" ? "ws-badge-official" : "ws-badge-yours"}`} data-own-label="1">{labelOverride ?? r.label}</p>
      <p className="ws-note">{howOverride ?? r.how}</p>
      {r.kind === "none" && <p role="status" className="ws-caveat" data-out-of-grid="true">{r.reason}</p>}
      {r.kind !== "none" && r.kind !== "lines" && (r.reason ? <p className="ws-note" data-not-available="figure">{r.reason}</p> : <FigureLine fig={r.figure} what="this setting" />)}
      {r.lines.map((l) => <div key={l.run}><p className="ws-note">{l.label}, a line of its own:</p><FigureLine fig={l.figure} what={l.label} /></div>)}
    </div>
  );
}

export function OwnScenario({ f, state, onChange, geo, areaName }: { f: LeversFile | null; state: OwnState | null; onChange: (s: OwnState | null) => void; geo: Geo; areaName: string }) {
  const s = state ?? { base: OWN_BASES[0]!.id, user: {} };
  const b = baseOf(s.base);
  const [copied, setCopied] = useState(false);
  if (!f) return <p className="ws-note">Loading the stored runs for your own scenario.</p>;
  const r = ownResult(f, s, geo, areaName);
  const changes = ledger(b.policy, s.user);
  const cmd = commandFor(b.policy, s.user);
  const p = POLICY_LEVERS[b.policy];
  return (
    <div className="own" data-own-scenario={b.id}>
      <p className="ws-note">Start from one kind of change, then set the levers the model supports. Results come from stored full model runs (the lever grid); a setting the grid does not hold says so and shows no figure.</p>
      <label className="ws-field ws-field-wide"><span>Start from</span>
        <select value={b.id} onChange={(e) => onChange({ base: e.target.value, user: {} })} data-own-base="1">
          {OWN_BASES.map((x) => <option key={x.id} value={x.id}>{x.label} ({x.starts})</option>)}
        </select>
      </label>
      <LeverControls policy={b.policy} user={s.user} onChange={(u) => onChange({ base: b.id, user: u })} idPrefix={`own-${b.id}`} />
      <ResultBox r={r} />
      {changes.length > 0 && (
        <table className="ws-ledger">
          <caption>Your settings against the starting point</caption>
          <thead><tr><th scope="col">Lever</th><th scope="col">Starting point</th><th scope="col">Yours</th></tr></thead>
          <tbody>{changes.map((x) => <tr key={x.lever}><th scope="row">{x.label}</th><td>{x.from}</td><td>{x.to}</td></tr>)}</tbody>
        </table>
      )}
      <details className="ws-table" data-grid-limits="1">
        <summary>What the stored grid holds</summary>
        <ul className="ws-lever-list">
          {(p?.levers ?? []).map((k) => { const d = LEVER_GROUPS.find((x) => x.control?.lever === k); const vals = gridValues(f, k); return d ? <li key={k}><strong>{d.label}:</strong> {d.control?.kind === "slider" ? `stored full runs at ${vals.join(", ")}; between two of them a straight line, labelled approximate, only where its error check passed` : `every option (${vals.join("; ")}), one change at a time from the starting point`}.</li> : null; })}
        </ul>
        <p className="ws-note">Combinations of several changes are stored only where the grid ran them; any other combination is outside the stored grid and shows no figure.</p>
      </details>
      {cmd && changes.length > 0 && <details className="ws-table"><summary>Run the full model at these settings</summary><p className="ws-note">This site has no server; the full model runs on your computer with:</p><pre className="mono ws-cmd">{cmd}</pre></details>}
      <div className="own-actions">
        <button type="button" className="ws-more" onClick={() => { void navigator.clipboard?.writeText(window.location.href); setCopied(true); }} data-own-share="1">Copy a link with these settings</button>
        {changes.length > 0 && <button type="button" className="ws-more ws-reset" onClick={() => onChange({ base: b.id, user: {} })}>Back to the starting point</button>}
        {copied && <span className="ws-note" role="status"> Link copied.</span>}
      </div>
    </div>
  );
}

/** For pages without the lever file: loads it (bundles/pa) and keeps the settings in local state. */
export function OwnScenarioMount({ base = import.meta.env.BASE_URL, geo = { kind: "state", id: null }, areaName = "Pennsylvania" }: { base?: string; geo?: Geo; areaName?: string }) {
  const [f, setF] = useState<LeversFile | null>(null);
  const [s, setS] = useState<OwnState | null>(null);
  useEffect(() => { const r = fetchReader(`${base}bundles/pa`); loadLevers((p) => r.json(p)).then(setF).catch(() => setF(null)); }, [base]);
  return <OwnScenario f={f} state={s} onChange={setS} geo={geo} areaName={areaName} />;
}
