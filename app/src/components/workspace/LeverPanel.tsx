/**
 * The policy panel's levers (docs/GLASSBOX-DASHBOARD-SPEC.md Sections 7 and 12; Phase F). For the policy in the question
 * bar: its live levers (sliders and choices) with the official setting and its source; every other lever in the spec,
 * marked "coming later" with the reason and whether it needs a model change; the options shown to increase likely homes,
 * each "not yet available". A changed setting is "your assumptions": the panel lists each change (from, to), offers one
 * click back to official, and says how the figure was made: a stored full model run at exactly these settings, or, between
 * two stored runs, a straight-line estimate labelled approximate with its error measured against held-out full runs.
 * "Run full model" gives the exact command for any setting and the nearest stored full runs (this static site has no
 * server). Every figure comes from app/public/bundles/pa/levers.json (lib/levers.ts).
 */
import { formatCount } from "../../../lib/stats.ts";
import {
  LEVER_GROUPS, OPTIONS, OPT_SHARE_DEFINITION, POLICY_LEVERS, SEPARATE_LINES, commandFor, effectiveSettings, ledger, optOutShareExample, optOutView, separateLines, settingText,
  type LeverId, type LeversFile, type Resolved, type Settings,
} from "../../../lib/levers.ts";
import type { Geo, PolicyId } from "../../../lib/workspace.ts";
import { useState } from "react";
import { PanelSources } from "./Sources.tsx";

const pct1 = (x: number) => `${(Math.abs(x) * 100).toFixed(1)}%`;

/** D-396 M4: shown with any opt-out result in a district view. */
export const OPT_DISTRICT_NOTE = "District ranges are narrower here because the E-181 spread is not applied in counties with towns that opt out (what-if setting).";

export function LeverPanel({ f, policy, policyLabel, user, onChange, onReset, resolved, areaName, available, geo }: {
  f: LeversFile; policy: PolicyId; policyLabel: string | null; user: Settings; onChange: (s: Settings) => void; onReset: () => void;
  resolved: Resolved; areaName: string; available: boolean; geo: Geo;
}) {
  const [full, setFull] = useState(false);
  const p = POLICY_LEVERS[policy];
  const eff = effectiveSettings(policy, user);
  const changes = ledger(policy, user);
  const set = (k: LeverId, v: unknown) => onChange({ ...user, [k]: v });
  const own = new Set(p?.levers ?? []);
  const cmd = commandFor(policy, user);
  const err = resolved.kind === "approximate" ? resolved.error : null;
  const opt = optOutView(f, resolved, geo);
  const example = p && (p.family === "fee" || p.family === "parking") ? optOutShareExample(f) : null;
  return (
    <div className="ws-levers">
      {!available ? <p className="ws-note">Live levers: not available for New Hampshire yet (stored full runs exist for Pennsylvania only).</p>
        : !p || !p.family ? <p className="ws-note">{policy === "current" ? "Current law is chosen. Choose a bill or a contest preset in the question bar to move its levers." : `${policyLabel ?? "This policy"} has no live lever yet; its figures are official.`}</p>
        : <>
          <p className={`ws-badge ${changes.length ? "ws-badge-yours" : "ws-badge-official"}`} data-yours={changes.length ? "true" : "false"}>
            {changes.length ? "Your assumptions" : "Official settings"}
          </p>
          {changes.length > 0 && <button type="button" className="ws-more ws-reset" onClick={onReset} data-reset="levers">Back to official settings</button>}
          <fieldset className="ws-lever-set">
            <legend className="ws-h3">Levers for {policyLabel}</legend>
            {LEVER_GROUPS.filter((d) => d.control && own.has(d.control.lever)).map((d) => {
              const c = d.control!;
              const v = eff[c.lever];
              const off = p.official[c.lever];
              const changed = v !== off;
              return (
                <div key={d.id} className={`ws-lever ${changed ? "ws-lever-yours" : ""}`} data-lever={c.lever}>
                  <div className="ws-lever-head">
                    <span className="ws-lever-name" id={`lv-${d.id}`}>{d.label}</span>
                    <span className="ws-lever-val">{settingText(c.lever, v)}{changed ? " (yours)" : " (official)"}</span>
                  </div>
                  {c.kind === "slider" && c.stops
                    // D-396 M2: snaps to the stored settings (each a full run); no straight line between them
                    ? <input type="range" aria-labelledby={`lv-${d.id}`} aria-valuetext={settingText(c.lever, v)} min={0} max={c.stops.length - 1} step={1}
                      value={Math.max(0, c.stops.findIndex((x) => Math.abs(x - Number(v)) < 1e-9))} onChange={(e) => set(c.lever, c.stops![Number(e.target.value)])} data-stops={c.stops.join(" ")} />
                    : c.kind === "slider"
                    ? <input type="range" aria-labelledby={`lv-${d.id}`} aria-valuetext={settingText(c.lever, v)} min={c.min} max={c.max} step={c.step} value={Number(v)} onChange={(e) => set(c.lever, Number(e.target.value))} />
                    : <div role="radiogroup" aria-labelledby={`lv-${d.id}`} className="ws-lever-choices">
                      {c.options.filter((o) => !o.only || o.only.includes(policy)).map((o) => <label key={o.value}><input type="radio" name={`lv-${d.id}`} value={o.value} checked={v === o.value} onChange={() => set(c.lever, o.value)} /> {o.label}</label>)}
                    </div>}
                  <p className="ws-note">{d.plain} Official: {settingText(c.lever, off)} ({d.source}). Evidence: {d.evidence}.</p>
                  {d.caveat && <p className="ws-caveat" data-lever-caveat={c.lever}>{d.caveat}</p>}
                  {c.lever === "opt_out_share" && example && <p className="ws-caveat" data-opt-share-note="1">{OPT_SHARE_DEFINITION} For example, at a 25% share the statewide fee result falls by {example.map((x) => `${Math.round(x.low * 100)}% to ${Math.round(x.high * 100)}%${x.scenario === "fee_benchmark" ? "" : " for parking"}`).join(" and ")} (both opt-out forms, three choices of towns).</p>}
                </div>
              );
            })}
          </fieldset>
          <div className="ws-lever-result" aria-live="polite" data-result-kind={resolved.kind}>
            {resolved.kind === "official" && <p className="ws-note">Every figure is official: the published run, no setting changed.</p>}
            {opt && <p className="ws-note" data-seed-spread="1">Which towns opt out is one seeded choice. Across three such choices the central estimate for {areaName} is {opt.p50.map((x) => formatCount(x)).join(", ")} homes (the first is shown).</p>}
            {opt?.largestOut && <p className="ws-caveat" data-largest-out="1">In the choice of towns shown, {areaName}'s largest town, {opt.largestOut}, opts out.</p>}
            {opt && (geo.kind === "house" || geo.kind === "senate") && <p className="ws-note" data-opt-district="1">{OPT_DISTRICT_NOTE}</p>}
            {resolved.kind === "exact" && <p>Your settings match a stored full model run (run {f.runs[resolved.run]!.run_id}, {formatCount(f.draws)} simulated futures). Figures marked "your assumptions" below come from it: an untested combination, so no confidence grade is given.</p>}
            {resolved.kind === "approximate" && <>
              <p><strong>Approximate.</strong> No stored full run at exactly {settingText(resolved.lever, resolved.value)}; the figures are a straight line between the full runs at {resolved.nearest.map((n) => settingText(resolved.lever, n.value)).join(" and ")}.</p>
              {err && <p className="ws-note" data-emulator-error={resolved.lever}>How close the straight line is to the full model: on {err.checks.length} settings left out of the grid and run in full, the statewide median was off by at most {pct1(err.max_abs_rel_error_state[1])} (80% range ends: at most {pct1(err.max_abs_rel_error_state[0])} and {pct1(err.max_abs_rel_error_state[2])}); a county's median was typically off by {err.checks.map((c) => c.county_p50_median_abs_error).sort((a, b) => a - b)[Math.floor((err.checks.length - 1) / 2)]} homes and at most {Math.max(...err.checks.map((c) => c.county_p50_max_abs_error))} homes.</p>}
              <button type="button" className="ws-more" aria-expanded={full} onClick={() => setFull(!full)} data-run-full="1">Run full model</button>
              {full && <div className="ws-runfull">
                <p className="ws-note">This site has no server, so the full model runs on your computer with this command (about a minute):</p>
                <pre className="mono ws-cmd">{cmd}</pre>
                <p className="ws-note">Or use a stored full run nearby:</p>
                {resolved.nearest.map((n) => <button key={n.run} type="button" className="ws-more" onClick={() => set(resolved.lever, n.value)}>Use the full run at {settingText(resolved.lever, n.value)}</button>)}
              </div>}
            </>}
            {resolved.kind === "none" && <p role="status" className="ws-caveat">{resolved.reason}</p>}
          </div>
          {changes.length > 0 && (
            <table className="ws-ledger">
              <caption>Your changes (assumption ledger)</caption>
              <thead><tr><th scope="col">Lever</th><th scope="col">Official</th><th scope="col">Yours</th></tr></thead>
              <tbody>{changes.map((r) => <tr key={r.lever}><th scope="row">{r.label}</th><td>{r.from}</td><td>{r.to}</td></tr>)}</tbody>
            </table>
          )}
          {resolved.kind === "approximate" && err && <p className="ws-note">Measured on held-out full runs: {err.checks.filter((c) => c.scenario === resolved.scenario).map((c) => `${settingText(resolved.lever, c.value)}: full model ${formatCount(c.full_state[1])}, straight line ${formatCount(c.estimate_state[1])}`).join("; ")}.</p>}
        </>}
      {available && policy === "current" && (
        // D-394: the what-if lines of their own, read from their stored full runs; never added to a headline
        <fieldset className="ws-lever-set" data-separate-lines="1">
          <legend className="ws-h3">What-if lines of their own (never added to a headline)</legend>
          {LEVER_GROUPS.filter((d) => d.control && SEPARATE_LINES.some((l) => l.lever === d.id)).map((d) => {
            const c = d.control!;
            if (c.kind !== "choice") return null;
            const v = eff[c.lever] ?? p?.official[c.lever];
            return (
              <div key={d.id} className="ws-lever" data-lever={c.lever}>
                <div className="ws-lever-head"><span className="ws-lever-name" id={`lv-${d.id}`}>{d.label}</span><span className="ws-lever-val">{settingText(c.lever, v)}</span></div>
                <div role="radiogroup" aria-labelledby={`lv-${d.id}`} className="ws-lever-choices">
                  {c.options.map((o) => <label key={o.value}><input type="radio" name={`lv-${d.id}`} value={o.value} checked={v === o.value} onChange={() => set(c.lever, o.value)} /> {o.label}</label>)}
                </div>
                <p className="ws-note">{d.plain} Official: {settingText(c.lever, p?.official[c.lever])} ({d.source}). Evidence: {d.evidence}.</p>
                {d.caveat && <p className="ws-caveat" data-lever-caveat={c.lever}>{d.caveat}</p>}
              </div>
            );
          })}
          {separateLines(f, eff).map((x) => {
            const q = x.block.state.added_five_year.typical?.q as [number, number, number] | undefined;
            return q ? <p key={x.lever} className="ws-note" data-separate-line={x.lever}>{x.label}: about {formatCount(q[1])} homes over five years statewide ({formatCount(q[0])} to {formatCount(q[2])}), a stored full model run (run {f.runs[x.run]!.run_id}); its own line, not added to any headline.</p> : null;
          })}
        </fieldset>
      )}
      <details className="ws-table ws-lever-all">
        <summary>All levers ({LEVER_GROUPS.filter((d) => d.status === "live").length} live, {LEVER_GROUPS.filter((d) => d.status !== "live").length} coming later)</summary>
        {(["What's allowed", "Costs and requirements", "Where it applies", "Process"] as const).map((g) => (
          <div key={g}>
            <h4 className="ws-h4">{g}</h4>
            <ul className="ws-lever-list">
              {LEVER_GROUPS.filter((d) => d.group === g).map((d) => (
                <li key={d.id} data-lever-status={d.status}>
                  <strong>{d.label}</strong> <span className={`ws-chip ${d.status === "live" ? "ws-chip-live" : "ws-chip-later"}`}>{d.status === "live" ? `live${d.control && !own.has(d.control.lever) ? " for other policies" : ""}` : "coming later"}</span>
                  <span className="ws-note"> {d.plain} Official: {d.source}. Evidence: {d.evidence}.{d.why ? ` Why not yet: ${d.why}` : ""}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </details>
      <details className="ws-table ws-options">
        <summary>Options shown to increase likely homes ({OPTIONS.length}, not yet available)</summary>
        <ul className="ws-lever-list">
          {OPTIONS.map((o) => <li key={o.id} data-option-status={o.status}><strong>{o.label}</strong> <span className="ws-chip ws-chip-later">not yet available</span><span className="ws-note"> {o.plain} Evidence: {o.evidence}. Cost: {o.cost}. {o.why}</span></li>)}
        </ul>
      </details>
      <PanelSources panel="levers" lines={[
        `Levers: app/lib/levers.ts; stored runs: bundles/pa/levers.json (${Object.keys(f.runs).length} full runs on the live path at ${f.draws} draws; ${f.held_out.length} held out to measure the straight-line error)`,
        resolved.kind === "exact" ? `This result: run ${f.runs[resolved.run]!.run_id} (${resolved.run}), ${f.runs[resolved.run]!.command}; file SHA-256 ${f.runs[resolved.run]!.sha256}` : null,
        resolved.kind === "approximate" ? `This result: straight line between ${resolved.nearest.map((n) => `${n.run} (run ${f.runs[n.run]!.run_id})`).join(" and ")}; error check bundles/pa/levers.json#/emulator/${resolved.lever}` : null,
        cmd ? `Reproduce: ${cmd}` : null,
        `Area in scope: ${areaName}`,
      ]} codes={["D-350"]} />
    </div>
  );
}
