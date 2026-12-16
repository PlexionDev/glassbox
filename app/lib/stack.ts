/**
 * Combine bills (D-442): stack encoded bills, your own scenario and your mapped bill. Each item alone comes from the
 * lever grid (lib/ownScenario.ts; an encoded bill's own stored run); two or more encoded bills combined, with the
 * interaction, come from the combined-bills file (lib/combos.ts, D-367: one lot ledger, a lot counted once). Anything
 * the combined-bills file does not hold (a stack with your own settings or a mapped bill) is outside what is
 * precomputed: the view says so and gives the exact commands. Figures narrow to the county or district in scope where
 * stored; otherwise the next level up, labelled.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { COMBO_BILLS, comboFor, type ComboBill, type ComboCite, type CombosFile, type Q } from "./combos.ts";
import { commandFor, type LeversFile } from "./levers.ts";
import { AUTO_LABEL, sameStoredBill } from "./billMapper.ts";
import { baseOf, fromBlock, officialBlock, ownResult, publishedResult, type AreaFigure, type OwnState } from "./ownScenario.ts";
import type { Geo, PolicyId, WorkspaceFile } from "./workspace.ts";

/** run and how: a mapped part whose settings equal a reviewed bill's carries that bill's published run (D-550 follow-up 3) */
export interface StackItem { id: string; label: string; figure: AreaFigure | null; kind: "encoded" | "own" | "mapped"; note: string | null; run?: string | null; how?: string | null }
export interface StackView {
  items: StackItem[];
  combined: { figure: AreaFigure; interaction: AreaFigure; clock: Q | null; comboId: string } | null;
  outside: { reason: string; commands: string[] } | null;
}
export const BILL_LABEL: Record<ComboBill, string> = { hb2186: "HB 2186 (House ADU bill)", sb1346: "SB 1346 (Senate ADU bill)", hb2185: "HB 2185 (missing middle)", hb2155: "HB 2155 (parking minimums)" };

const at = (c: ComboCite, level: AreaFigure["level"], note: string | null): AreaFigure => ({ q: c.q, level, fallback: !!note, note });

export function stackView(combos: CombosFile | null, f: LeversFile | null, bills: ComboBill[], own: OwnState | null, mapped: OwnState[], geo: Geo, areaName: string, mappedNote: string = AUTO_LABEL, published: WorkspaceFile | null = null): StackView {
  const picked = COMBO_BILLS.filter((b) => bills.includes(b));
  const items: StackItem[] = [];
  for (const b of picked) {
    const o = f ? officialBlock(f, b as PolicyId) : null;
    items.push({ id: b, label: BILL_LABEL[b], kind: "encoded", figure: o ? fromBlock(o.block, geo, areaName) : null, note: null });
  }
  if (own && f) items.push({ id: "own", label: `Your scenario: ${baseOf(own.base).label}`, kind: "own", figure: ownResult(f, own, geo, areaName).figure, note: "Your assumptions, not the bill as encoded" });
  // D-550 follow-up 3: a mapped part whose settings equal a reviewed bill's exactly shows that bill's own published
  // figure and run ID (the one in the documents and on the answer card); any other part keeps the lever grid's figure
  if (f) mapped.forEach((m, i) => {
    const same = sameStoredBill(m);
    const pub = same && published ? publishedResult(published, same.policy, same.name, geo, areaName) : null;
    items.push({ id: `mapped-${i}`, label: `Your pasted bill: ${baseOf(m.base).label}`, kind: "mapped", figure: (pub ?? ownResult(f, m, geo, areaName)).figure, note: mappedNote,
      run: pub?.run ?? null, how: pub?.how ?? null });
  });
  const custom = items.some((x) => x.kind !== "encoded");
  if (items.length < 2) return { items, combined: null, outside: null };
  if (!custom && combos) {
    const c = comboFor(combos, picked);
    const e = c?.economies.typical;
    if (c && e) {
      let fig: AreaFigure, inter: AreaFigure;
      const county = geo.kind === "county" && geo.id ? c.counties.find((x) => x.geoid === geo.id) : undefined;
      if (county) { fig = at(county.combined, "county", null); inter = at(county.interaction, "county", null); }
      else {
        const note = geo.kind === "state" ? null : geo.kind === "county" ? `No combined figure is stored for ${areaName}; shown: the whole state.` : `Combined figures are not split by legislative district; shown: the whole state.`;
        fig = at(e.combined, "state", note); inter = at(e.interaction, "state", note);
      }
      // each bill alone from the same file, so alone, combined and interaction read one source
      for (const it of items) {
        const a = county ? county.alone[it.id as ComboBill] : e.alone[it.id as ComboBill];
        if (a) it.figure = at(a, county ? "county" : "state", fig.note);
      }
      return { items, combined: { figure: fig, interaction: inter, clock: e.clock?.q ?? null, comboId: c.id }, outside: null };
    }
  }
  const commands: string[] = [];
  for (const b of picked) { const r = combos?.runs[b === "hb2155" ? "current" : b]; if (r) commands.push(`${r.command} --ledger-dump outputs/combos/dumps/${b === "hb2155" ? "current" : b}`); }
  const run = (s: OwnState) => commandFor(baseOf(s.base).policy, s.user);
  for (const [i, s] of [own, ...mapped].entries()) { const cmd = s ? run(s) : null; if (cmd) commands.push(`${cmd} --ledger-dump outputs/combos/dumps/yours_${i}`); }
  return {
    items, combined: null,
    outside: {
      reason: custom
        ? "This stack includes your own settings, so its combined total and interaction are outside what is precomputed: the combined-bills step (one lot ledger, each lot counted once) is stored only for the four encoded bills at their own settings. Each item alone is shown above; adding them could count shared lots twice, so no total is shown. The commands below make each full run with its lot ledger; the combining step (node app/scripts/build-combos.ts) reads the four encoded bills' stored runs only, so combining your runs needs that step extended."
        : "No combined figure is stored for this stack.",
      commands,
    },
  };
}
