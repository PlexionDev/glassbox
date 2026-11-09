/**
 * Combined pending bills (D-367; win plan W7, N2): the reader for app/public/bundles/pa/combos.json, built by
 * app/scripts/build-combos.ts from the bills' own stored runs (cli/bill-package.ts).
 *
 * What: for every combination of two or more Pennsylvania bills and each economy, each bill's effect alone, the bills
 *       combined (one lot ledger: a lot is counted once), and the interaction (combined minus the sum of the alone
 *       effects, draw by draw, with its own range); SB 1346's 14-day clock as its own line; county figures (typical
 *       economy). Every figure is a cite { run, ptr, q }: q is P10, P50, P90 found at JSON Pointer ptr of that run file
 *       (a bill's run) or of the combinations' results file (outputs/combos/results.json), checked by the Rules Gate.
 *       The plain-language explanation is built here from the combination's bills and its figures; template text holds
 *       no digit.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { Economy } from "./answers.ts";

export type Q = [number, number, number];
export interface ComboCite { run: string; ptr: string; q: Q }
export type ComboBill = "hb2186" | "sb1346" | "hb2185" | "hb2155";
export const COMBO_BILLS: ComboBill[] = ["hb2186", "sb1346", "hb2185", "hb2155"];

export interface ComboEconomy {
  alone: Partial<Record<ComboBill, ComboCite>>;
  combined: ComboCite;
  interaction: ComboCite;
  /** The 14-day clock's own line (SB 1346 only; typical economy figure under every economy). */
  clock?: ComboCite;
}
export interface ComboCounty { geoid: string; name: string; alone: Partial<Record<ComboBill, ComboCite>>; combined: ComboCite; interaction: ComboCite }
export interface Combo {
  id: string;
  bills: ComboBill[];
  /** True where an ADU bill and HB 2185 share single-family lots on one ledger. */
  shared_lots: boolean;
  /** Which bill's reach each lever takes (plain words). */
  reach: { lever: string; bill: string; where: string }[];
  economies: Partial<Record<Economy, ComboEconomy>>;
  counties: ComboCounty[];
  checks: Record<string, unknown>;
}
export interface CombosFile {
  schema_version: string;
  decision: string;
  model_code_sha256: string;
  draws: number;
  runs: Record<string, { run_id: string; command: string; sha256: string; lever_official_run: string }>;
  results: { path: string; sha256: string | null };
  bills: Record<ComboBill, { label: string; scenario: string; reach: string }>;
  combos: Combo[];
}

export const comboIdOf = (bills: readonly string[]): string => COMBO_BILLS.filter((b) => bills.includes(b)).join("+");

/** The combination for a set of picked choices (two or more of the four bills), or null. */
export function comboFor(f: CombosFile, picks: readonly string[]): Combo | null {
  const bills = COMBO_BILLS.filter((b) => picks.includes(b));
  if (bills.length < 2) return null;
  return f.combos.find((c) => c.id === comboIdOf(bills)) ?? null;
}

const nf = new Intl.NumberFormat("en-US");
export const fmt = (n: number) => (n < 0 ? `minus ${nf.format(-n)}` : nf.format(n));
export const rangeText = (q: Q) => `${fmt(q[1])} (80% range ${fmt(q[0])} to ${fmt(q[2])})`;

/** Where the interaction comes from, in plain words, for this combination (no figures in the template). */
export function explain(f: CombosFile, c: Combo): string[] {
  const has = (b: ComboBill) => c.bills.includes(b);
  const out: string[] = [];
  if (has("hb2186") && has("sb1346"))
    out.push("Overlap on the same lots: HB 2186 and SB 1346 both allow ADUs on single-family lots, and a lot gets at most one ADU. Together they add what HB 2186 adds on its wider reach (it also covers Philadelphia and Pittsburgh); SB 1346 adds no lot HB 2186 does not already reach, so adding the two would count those ADUs twice. The interaction takes that double count back out.");
  if ((has("hb2186") || has("sb1346")) && has("hb2185"))
    out.push("Competition for the same lots: ADUs and duplexes to quadplexes both build on single-family lots, and a lot takes one project (shared-lot rules). Where both could go, some lots that would get an ADU get a small multi-home building instead, or the reverse, so the combined total is a little below the sum. Which project a shared lot gets follows fixed rules (each at its own yearly rate), not builder economics.");
  if (has("hb2155"))
    out.push(has("hb2185")
      ? "No overlap from parking: HB 2155's repeal of parking minimums acts on buildings of two or more homes that would be built anyway, not on lots, so it adds in full. HB 2185 already drops parking minimums for its own duplexes to quadplexes, so the repeal does not make them pencil any further."
      : "No overlap from parking: HB 2155's repeal of parking minimums acts on buildings of two or more homes that would be built anyway, not on lots, so it adds in full. The ADU runs already require no parking for an ADU, so the repeal does not change them.");
  if (has("sb1346")) out.push("SB 1346's 14-day deemed approval is its own line on SB 1346's reach, shown beside the combined total and not added to it.");
  out.push("Medians do not add: the combined median is not the sum of the medians. Each range comes from the same simulated futures (paired draws), and the interaction's range is that of the difference, draw by draw.");
  void f;
  return out;
}

/** The reach rule, in plain words, with this combination's reach per lever. */
export function reachLine(c: Combo): string {
  return "Reach: each part of the package keeps the reach of the bill that carries it; where two bills carry the same part, the wider reach applies. Here: "
    + c.reach.map((r) => `${r.lever}, ${r.where} (${r.bill})`).join("; ") + ".";
}

export const COMBO_LIMITS = [
  "No combined reform has been observed, so the combined effect and the interaction cannot be back-tested: the interaction comes from the model's accounting (one project per lot), not from measured evidence.",
  "Which project a shared lot gets follows the shared-lot rules (each project type at its own yearly rate), not a ranking by builder economics; that ranking is not applied.",
  "County figures are under the typical economy only, and combined figures are not split by legislative district: each bill's district figures are on its own page.",
];
