/**
 * The workspace funnel (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.2), read-only: the next-version Part A eligible-lot
 * stack (app/public/bundles/pa/next_funnel.json, D-319) beside the official published figures (workspace.json).
 *
 * What: picks the stack block for a geography and bill and lays it out as stages L0 to L8, each with its level, the
 *       step that leads to it (removed and stand-alone counts; null where the step has no data, which the screen shows
 *       as "not available", never 0), its label, source and status. The judgment values are listed with their
 *       registered low, central and high sensitivity results for the bill. Nothing is computed: every number is read
 *       as stored. Districts have no stack figures (the stack is built for counties and the state).
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { Geo, PolicyId } from "./workspace.ts";

export interface Trio { p10: number; p50: number; p90: number }
export interface FunnelStep {
  name: string; label: string; source: string; status: string; note?: string;
  removed: Trio | null; standalone: Trio | null;
  counted?: Trio | null; standalone_counted?: Trio | null;
  wording?: string; passed_through?: string;
}
export interface FunnelBlock { ptr: string; levels: Record<string, Trio | null>; steps: Record<string, FunnelStep> }
export interface Judgment {
  key: string; ptr: string; step: number; low: number | string; central: number | string; high: number | string;
  effect?: string; why?: string;
  settings?: Record<string, Record<string, { L8_p50: number; step_removed_p50: number } | null>>;
}
export interface NextFunnelFile {
  label: string; decision: string; source: { path: string; sha256: string };
  what: string; status: string; counting_rule: string; draws: number; seed: number; l0_seed: number;
  bills: Record<string, { name: string; housing_type: string }>;
  results: Record<string, { state: FunnelBlock; counties: Record<string, FunnelBlock> }>;
  judgment: Judgment[];
}

export interface Stage { level: string; index: number; count: Trio | null; step: FunnelStep | null }

export type FunnelPick = { ok: true; block: FunnelBlock; bill: string } | { ok: false; reason: string };

export function funnelFor(f: NextFunnelFile, geo: Geo, policy: PolicyId): FunnelPick {
  if (policy === "current") return { ok: false, reason: "Choose a bill in the question bar to see its funnel." };
  const r = f.results[policy];
  const bill = f.bills[policy]?.name ?? policy;
  if (!r) return { ok: false, reason: `Not available: the next-version stack has no figures for ${bill}.` };
  if (geo.kind === "state") return { ok: true, block: r.state, bill };
  if (geo.kind === "county") {
    const b = geo.id ? r.counties[geo.id] : undefined;
    return b ? { ok: true, block: b, bill } : { ok: false, reason: "Not available for this county." };
  }
  return { ok: false, reason: "Not available for districts: the next-version stack is built for the state and its counties only." };
}

/** L0 to L8 in order; stage k > 0 carries step k, the step that leads to it. */
export function stages(b: FunnelBlock): Stage[] {
  return Object.keys(b.levels)
    .map((level) => ({ level, index: Number(level.replace(/^L/, "")) }))
    .filter((s) => Number.isInteger(s.index))
    .sort((x, y) => x.index - y.index)
    .map(({ level, index }) => ({ level, index, count: b.levels[level] ?? null, step: index > 0 ? b.steps[String(index)] ?? null : null }));
}

/** A judgment value's sensitivity results for one bill, or why it has none in this build. */
export function judgmentFor(j: Judgment, policy: PolicyId): { low: number | null; central: number | null; high: number | null } | { none: string } {
  if (!j.settings) return { none: j.why ? `no effect in this build: ${j.why}` : "no effect in this build" };
  const v = (s: string) => j.settings?.[s]?.[policy]?.L8_p50 ?? null;
  return { low: v("low"), central: v("central"), high: v("high") };
}

/**
 * Which area the judgment values' sensitivity results describe. The Part A output (funnel_pa.json "s1") registers them
 * for the state only (tests/app/workspace.test.ts fails if county results appear, so the screen is then changed to
 * show them), so under a county they are labelled statewide and never set beside the county's own L8 as if comparable.
 */
export interface JudgmentScope { statewide: boolean; heading: string; column: string; note: string | null }
export function judgmentScope(f: NextFunnelFile, geo: Geo): JudgmentScope {
  if (geo.kind !== "county") return { statewide: false, heading: "", column: "Median of lots left after the last step (low, central, high)", note: null };
  return {
    statewide: true,
    heading: "statewide sensitivity (lots left after the last step, for Pennsylvania)",
    column: "Statewide median of lots left after the last step, for Pennsylvania (low, central, high)",
    note: "These are statewide results for Pennsylvania, not this county's: they are not comparable with the county's lots left after the last step above. County-level sensitivity results are not available.",
  };
}
