/**
 * Build your own scenario (D-442): a staffer starts from one kind of change, sets the levers the model supports, and
 * reads the result from the precomputed lever grid (app/public/bundles/pa/levers.json through lib/levers.ts, the same
 * stored full runs and straight-line rule the workspace's policy panel uses). Nothing is computed here but the choice of
 * stored run, the straight line lib/levers.ts already defines, and the choice of area.
 *
 * What: OWN_BASES lists the starting points (each a policy whose levers lib/levers.ts already knows); ownResult resolves
 *       the settings to a stored run, a labelled straight-line estimate or "outside the stored grid", and reads the
 *       five-year added homes for the area in scope, or, where no figure is stored at that level, the next level up,
 *       labelled. gridValues lists, for each lever, the settings that have a stored full run (the grid's limits).
 *       parseOwn and ownQuery keep the settings in the address (own=<base>&olv=<lever>:<value>,...), so a link keeps them.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import {
  F5_OFFICIAL, LEVER_GROUPS, POLICY_LEVERS, effectiveSettings, findRun, ledger, parseLevers, resolveLevers, separateLines,
  type LeverBlock, type LeverId, type LeversFile, type Q, type Resolved, type Settings,
} from "./levers.ts";
import { forecastFor, triple, type Geo, type PolicyId, type WorkspaceFile } from "./workspace.ts";

export const OWN_LABEL = "Your assumptions, not the bill as encoded";
export const OFFICIAL_LABEL = "Official settings: the stored run as encoded, before any change";

export interface OwnBase { id: string; policy: PolicyId; label: string; starts: string }
export const OWN_BASES: OwnBase[] = [
  { id: "adu", policy: "hb2186", label: "ADUs on single-family lots", starts: "HB 2186's settings as encoded" },
  { id: "middle", policy: "middle", label: "Two to six homes on single-family lots", starts: "the contest's missing-middle settings" },
  { id: "parking", policy: "hb2155", label: "Parking requirements", starts: "HB 2155's settings as encoded" },
  { id: "fees", policy: "fees", label: "Development fees", starts: "the contest's fee settings" },
  { id: "tod", policy: "tod", label: "Homes near transit", starts: "the contest's transit settings" },
  { id: "lots", policy: "current", label: "Minimum lot size and single-stair buildings (lines of their own)", starts: "current law" },
];
export const baseOf = (id: string | null | undefined): OwnBase => OWN_BASES.find((b) => b.id === id) ?? OWN_BASES[0]!;

export interface OwnState { base: string; user: Settings }

/** own=<base>&olv=k:v,... (only levers of that base, only values a control offers). */
export function parseOwn(search: string): OwnState | null {
  const p = new URLSearchParams(search);
  const id = p.get("own");
  if (!id || !OWN_BASES.some((b) => b.id === id)) return null;
  const b = baseOf(id);
  const all = parseLevers(`?lv=${p.get("olv") ?? ""}`);
  const own = new Set(POLICY_LEVERS[b.policy]?.levers ?? []);
  return { base: id, user: Object.fromEntries(Object.entries(all).filter(([k]) => own.has(k as LeverId))) as Settings };
}
export function ownQuery(s: OwnState | null): string {
  if (!s) return "";
  const b = baseOf(s.base);
  const eff = effectiveSettings(b.policy, s.user);
  const rows = ledger(b.policy, s.user);
  return `own=${b.id}${rows.length ? `&olv=${rows.map((r) => `${r.lever}:${String(eff[r.lever])}`).join(",")}` : ""}`;
}

/** The settings with a stored full run, per lever (the grid's limits); sliders also say whether a straight line is drawn between them. */
export function gridValues(f: Pick<LeversFile, "runs">, lever: LeverId): string[] {
  const d = LEVER_GROUPS.find((x) => x.control?.lever === lever);
  if (!d?.control) return [];
  if (d.control.kind === "choice") return d.control.options.map((o) => o.label);
  const vals = new Set<number>();
  for (const r of Object.values(f.runs)) {
    const v = (r.settings as Record<string, unknown>)[lever] ?? (F5_OFFICIAL as Record<string, unknown>)[lever];
    if (typeof v === "number") vals.add(v);
  }
  const c = d.control;
  return [...vals].sort((a, b) => a - b).filter((v) => v >= c.min - 1e-9 && v <= c.max + 1e-9).map((v) => c.format(v));
}

/** Upload lane: the lowest and highest setting with a stored full run, for a slider lever (null for a choice or no runs). */
export function gridRange(f: Pick<LeversFile, "runs">, lever: LeverId): [number, number] | null {
  const d = LEVER_GROUPS.find((x) => x.control?.lever === lever);
  if (d?.control?.kind !== "slider") return null;
  const vals: number[] = [];
  for (const r of Object.values(f.runs)) {
    const v = (r.settings as Record<string, unknown>)[lever] ?? (F5_OFFICIAL as Record<string, unknown>)[lever];
    if (typeof v === "number") vals.push(v);
  }
  return vals.length ? [Math.min(...vals), Math.max(...vals)] : null;
}

export interface AreaFigure { q: Q; level: "state" | "county" | "house" | "senate"; fallback: boolean; note: string | null }
export interface OwnResult {
  kind: Resolved["kind"] | "lines";
  label: string;
  how: string;
  /** The added homes over five years (typical economy) for the area, or the next level up. */
  figure: AreaFigure | null;
  /** Lines of their own (minimum lot size, single stair): never added to anything. */
  lines: { label: string; figure: AreaFigure | null; run: string }[];
  run: string | null;
  reason: string | null;
}

const five = (b: LeverBlock): Q | null => (b.state.added_five_year.typical?.q as Q | undefined) ?? null;
export function fromBlock(b: LeverBlock, geo: Geo, areaName: string): AreaFigure | null {
  const st = five(b);
  if (b.not_available) return null; // Paul (2026-11-30): no figure (rail stop data missing); ownResult gives the reason
  if (b.area_not_available && geo.kind !== "state" && geo.id && (geo.kind === "county" ? b.counties[geo.id] === null : b.districts[geo.kind]?.[geo.id]?.added === null)) return null;
  if (geo.kind === "county" && geo.id && b.counties[geo.id]) return { q: b.counties[geo.id]!.q as Q, level: "county", fallback: false, note: null };
  if ((geo.kind === "house" || geo.kind === "senate") && geo.id && b.districts[geo.kind]?.[geo.id]?.added) return { q: b.districts[geo.kind][geo.id]!.added!.q as Q, level: geo.kind, fallback: false, note: null };
  if (!st) return null;
  return { q: st, level: "state", fallback: geo.kind !== "state", note: geo.kind !== "state" ? `No figure is stored for ${areaName} under these settings; shown: the whole state.` : null };
}
/**
 * A stored policy's own published figure (D-550 follow-up), read from workspace.json, the same extract the answer card
 * and the workspace headline read: used by the bill reader when the settings read from a text equal that policy's
 * exactly, so the reader shows one figure with the bill's own run ID, not a separate grid run with the same settings.
 * The next level up, labelled, where the area has no figure; null where the policy has no published figure.
 */
export function publishedResult(w: WorkspaceFile, policy: PolicyId, name: string, geo: Geo, areaName: string): OwnResult | null {
  const area = geo.kind === "state" ? null : forecastFor(w, geo, policy, "typical")?.addedFive ?? null;
  const cite = area ?? forecastFor(w, { kind: "state", id: null }, policy, "typical")?.addedFive ?? null;
  const q = triple(cite);
  if (!cite || !q) return null;
  const run = w.runs[cite.run]?.run_id ?? null;
  const figure: AreaFigure = area ? { q, level: geo.kind, fallback: false, note: null }
    : { q, level: "state", fallback: geo.kind !== "state", note: geo.kind !== "state" ? `No figure is stored for ${areaName} under these settings; shown: the whole state.` : null };
  return { kind: "official", label: OFFICIAL_LABEL, how: `${name}'s own published run${run ? ` (${run})` : ""}, the same figure as its answer card.`, figure, lines: [], run, reason: null };
}
/** Paul (2026-11-30): why a block has no figure for the area (rail stop data missing), or null. */
export function blockReason(b: LeverBlock, geo: Geo): string | null {
  if (b.not_available) return b.not_available;
  if (!b.area_not_available || geo.kind === "state" || !geo.id) return null;
  return (geo.kind === "county" ? b.counties[geo.id] === null : b.districts[geo.kind]?.[geo.id]?.added === null) ? b.area_not_available : null;
}
function fromEstimate(e: { state: Q; counties: Record<string, Q>; districts: Record<"house" | "senate", Record<string, Q>> }, geo: Geo, areaName: string): AreaFigure {
  if (geo.kind === "county" && geo.id && e.counties[geo.id]) return { q: e.counties[geo.id]!, level: "county", fallback: false, note: null };
  if ((geo.kind === "house" || geo.kind === "senate") && geo.id && e.districts[geo.kind]?.[geo.id]) return { q: e.districts[geo.kind][geo.id]!, level: geo.kind, fallback: false, note: null };
  return { q: e.state, level: "state", fallback: geo.kind !== "state", note: geo.kind !== "state" ? `No estimate is stored for ${areaName}; shown: the whole state.` : null };
}

/** The official stored run of a base (no lever changed), or null. */
export function officialBlock(f: LeversFile, policy: PolicyId): { run: string; block: LeverBlock } | null {
  const p = POLICY_LEVERS[policy];
  if (!p?.family) return null;
  const run = findRun(f, p.family, effectiveSettings(policy, {}), { scenario: p.scenario });
  const block = run ? f.blocks[run]?.[p.scenario] : undefined;
  return run && block ? { run, block } : null;
}

export function ownResult(f: LeversFile, s: OwnState, geo: Geo, areaName: string): OwnResult {
  const b = baseOf(s.base);
  if (b.policy === "current") {
    const eff = effectiveSettings("current", s.user);
    const lines = separateLines(f, eff).map((x) => ({ label: x.label, figure: fromBlock(x.block, geo, areaName), run: x.run }));
    return { kind: "lines", label: lines.length ? OWN_LABEL : OFFICIAL_LABEL, how: lines.length ? "Each line is a stored full model run at your setting, shown on its own and never added to a headline." : "Choose a minimum lot size or a single-stair height to see its line.", figure: null, lines, run: null, reason: null };
  }
  const r = resolveLevers(f, b.policy, s.user);
  if (r.kind === "official") {
    const o = officialBlock(f, b.policy);
    return { kind: "official", label: OFFICIAL_LABEL, how: "No lever is changed yet: this is the stored run at the starting settings. Change a lever to build your own scenario.", figure: o ? fromBlock(o.block, geo, areaName) : null, lines: [], run: o?.run ?? null, reason: o ? blockReason(o.block, geo) : null };
  }
  if (r.kind === "exact") return { kind: "exact", label: OWN_LABEL, how: "A stored full model run at exactly your settings (an untested combination, not checked against past reforms).", figure: fromBlock(r.block, geo, areaName), lines: [], run: r.run, reason: blockReason(r.block, geo) };
  if (r.kind === "approximate") return { kind: "approximate", label: `${OWN_LABEL} (approximate)`, how: "Between two stored full runs: a straight line between them, labelled approximate, with its error measured on runs left out of the grid.", figure: fromEstimate(r.estimate, geo, areaName), lines: [], run: null, reason: null };
  return { kind: "none", label: OWN_LABEL, how: "Outside the stored grid: no figure is shown.", figure: null, lines: [], run: null, reason: r.reason };
}
