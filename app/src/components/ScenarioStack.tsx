/**
 * Combine bills (D-442), mountable: pick any of the encoded bills, your own scenario and your mapped bill. Each alone
 * from the lever grid; two or more encoded bills combined with the interaction from the combined-bills file (one lot
 * ledger, no lot counted twice; lib/combos.ts); a stack outside what is precomputed says so and gives the exact
 * commands (lib/stack.ts). Figures narrow to the area in scope where stored, else the next level up, labelled.
 */
import { useState } from "react";
import { COMBO_BILLS, COMBO_LIMITS, explain, comboFor, fmt, type ComboBill, type CombosFile } from "../../lib/combos.ts";
import type { LeversFile } from "../../lib/levers.ts";
import { BILL_LABEL, stackView } from "../../lib/stack.ts";
import type { OwnState } from "../../lib/ownScenario.ts";
import type { Geo, WorkspaceFile } from "../../lib/workspace.ts";
import { FigureLine } from "./OwnScenario.tsx";
import { formatCount } from "../../lib/stats.ts";

export function ScenarioStack({ combos, f, own, mapped, mappedBlocked = false, mappedLabel, geo, areaName, published = null }: { combos: CombosFile | null; f: LeversFile | null; own: OwnState | null; mapped: OwnState[]; /** upload lane: a pasted bill that shows no figure (not modelled, out of range or contradictory) */ mappedBlocked?: boolean; mappedLabel?: string; geo: Geo; areaName: string; /** the published extract (workspace.json), for a mapped part equal to a reviewed bill */ published?: WorkspaceFile | null }) {
  const [bills, setBills] = useState<ComboBill[]>([]);
  const [useOwn, setUseOwn] = useState(false);
  const [useMapped, setUseMapped] = useState(false);
  const v = stackView(combos, f, bills, useOwn ? own : null, useMapped ? mapped : [], geo, areaName, mappedLabel, published);
  const c = combos && v.combined ? comboFor(combos, bills) : null;
  const toggle = (b: ComboBill) => setBills((x) => (x.includes(b) ? x.filter((y) => y !== b) : [...x, b]));
  return (
    <div className="stk" data-stack="1">
      <fieldset className="stk-picks">
        <legend className="ws-h3">Stack</legend>
        {COMBO_BILLS.map((b) => <label key={b}><input type="checkbox" checked={bills.includes(b)} onChange={() => toggle(b)} /> {BILL_LABEL[b]}</label>)}
        <label><input type="checkbox" checked={useOwn} disabled={!own} onChange={(e) => setUseOwn(e.target.checked)} /> Your own scenario{own ? "" : " (build one first)"}</label>
        <label><input type="checkbox" checked={useMapped} disabled={mapped.length === 0} onChange={(e) => setUseMapped(e.target.checked)} /> Your pasted bill{mapped.length ? "" : mappedBlocked ? " (no figure: see Map a bill's text)" : " (paste one first)"}</label>
      </fieldset>
      {v.items.length === 0 && <p className="ws-note">Pick two or more to see each alone, combined, and the interaction.</p>}
      {v.items.map((it) => (
        <div key={it.id} className="stk-item" data-stack-item={it.kind}>
          <p className="ws-lever-name">{it.label} alone{it.note ? <span className="ws-badge ws-badge-yours"> {it.note}</span> : null}</p>
          <FigureLine fig={it.figure} what={it.label} />
          {it.how && <p className="ws-note" data-stack-run={it.run ?? ""}>{it.how}</p>}
        </div>
      ))}
      {v.combined && (
        <div className="stk-combined" data-stack-combined={v.combined.comboId}>
          <p className="ws-lever-name">Combined, each lot counted once</p>
          <FigureLine fig={v.combined.figure} what="the combination" />
          <p className="ws-lever-name">Interaction (combined minus the sum alone, draw by draw)</p>
          <p className="own-figure"><strong>{fmt(v.combined.interaction.q[1])}</strong> homes (range {fmt(v.combined.interaction.q[0])} to {fmt(v.combined.interaction.q[2])}){v.combined.interaction.note ? <span className="ws-caveat"> {v.combined.interaction.note}</span> : null}</p>
          <p className="ws-note">The combined median need not equal the medians alone plus the interaction's median: medians do not add, and the interaction is taken draw by draw.</p>
          {v.combined.clock && <p className="ws-note">SB 1346's 14-day approval deadline, its own line, not added: {formatCount(v.combined.clock[1])} homes statewide (range {formatCount(v.combined.clock[0])} to {formatCount(v.combined.clock[2])}).</p>}
          {combos && c && <ul className="ws-lever-list">{explain(combos, c).map((x, i) => <li key={i}>{x}</li>)}</ul>}
          <details className="ws-table"><summary>Limits of combined results</summary><ul className="ws-lever-list">{COMBO_LIMITS.map((x, i) => <li key={i}>{x}</li>)}</ul></details>
        </div>
      )}
      {v.outside && (
        <div className="stk-outside" data-stack-outside="1">
          <p role="status" className="ws-caveat">{v.outside.reason}</p>
          {v.outside.commands.length > 0 && <pre className="mono ws-cmd">{v.outside.commands.join("\n")}</pre>}
        </div>
      )}
    </div>
  );
}
