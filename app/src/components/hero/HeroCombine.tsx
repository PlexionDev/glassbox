/**
 * Combining bills on the front door (D-437): the compare page's combined-bills panel (CombinedPanel.tsx, D-367),
 * mounted under the answer card for a Pennsylvania bill. Tick one or more of the other tracked bills; the panel shows
 * each bill alone, the bills combined (each lot counted once) and the interaction, from bundles/pa/combos.json.
 */
import { useState } from "react";
import type { Economy } from "../../../lib/answers.ts";
import { COMBO_BILLS, comboFor } from "../../../lib/combos.ts";
import { CombinedPanel, useCombos } from "../CombinedPanel.tsx";

export function HeroCombine({ state, billId, economy }: { state: string; billId: string; economy: Economy }) {
  const [open, setOpen] = useState(false);
  const [others, setOthers] = useState<string[]>([]);
  const f = useCombos(open && state === "PA" ? "pa" : null);
  if (state !== "PA" || !(COMBO_BILLS as readonly string[]).includes(billId)) return null;
  const combo = f ? comboFor(f, [billId, ...others]) : null;
  return (
    <details className="hero-more hero-combine" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>Combine with other bills</summary>
      <fieldset className="hero-combine-picks">
        <legend>Add to this bill</legend>
        {COMBO_BILLS.filter((b) => b !== billId).map((b) => (
          <label key={b}><input type="checkbox" checked={others.includes(b)} onChange={(e) => setOthers((o) => (e.target.checked ? [...o, b] : o.filter((x) => x !== b)))} /> {f?.bills[b]?.label ?? b.toUpperCase().replace(/^([A-Z]+)/, "$1 ")}</label>
        ))}
      </fieldset>
      {open && !f && <p>Reading the combined results.</p>}
      {f && others.length === 0 && <p>Tick a bill to see the two combined, each lot counted once.</p>}
      {f && combo && <div className="hero-combine-panel"><CombinedPanel f={f} combo={combo} economy={economy} /></div>}
    </details>
  );
}
