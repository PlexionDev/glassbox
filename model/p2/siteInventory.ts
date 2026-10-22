/**
 * Shared site inventory (MODEL-V2-SPEC §P2 item 1; docs/P2-1-INVENTORY-DESIGN.md). Candidate, not production:
 * no run reads this module until it is wired and adopted through a registered experiment.
 *
 * What:   One ledger of single-family lots per county and draw, shared by every lever that builds on a lot (ADU,
 *         missing middle, lot splits), plus the composition rule for levers that change the cost of baseline
 *         projects (parking, single-stair, new subdivisions). A package is a set of levers run together:
 *           - lots sit in cells (attributes such as "room", "sf_only", "split"); each cell counts its lots by
 *             status: U untouched house, A house + ADU, S split, SA split + no-yard ADU, M middle housing;
 *           - each year every active lot action takes remaining × its own yearly hazard from the lots in a status
 *             and cell it may use; when several actions share lots their hazards add, scaled down in proportion
 *             only if they would take more than every lot (design J3);
 *           - a lot leaves a status at most once a year, so incompatible projects cannot use the same site, and a
 *             transition may lead to a status a later action can use (a split, then a no-yard ADU).
 * Why:    Today each lever draws its own sites and package effects are summed (P1 audit fix 12; P2-CONTRACTS
 *         mismatch 3). The spec asks that package effects come from one combined run.
 * Invariants (tested, tests/model/site-inventory.test.ts): one action alone reproduces adoptionIncrement
 *         (model/src/scenario.ts), with or without a delay, to floating-point rounding (about 1e-12 relative, not bit
 *         for bit: wiring keeps standalone runs on adoptionIncrement itself); listing an action twice changes nothing; the order of
 *         actions changes nothing; lots are conserved in every year; outputs ≥ 0.
 */

import { pencilAfterCostRatio } from "../src/benchmarks.ts";
import { ramp } from "../src/scenario.ts";

export type LotStatus = "U" | "A" | "S" | "SA" | "M";
export const LOT_STATUSES: readonly LotStatus[] = ["U", "A", "S", "SA", "M"];

export interface LotCell {
  id: string;
  /** Lots in the cell at the start, in the units production's lever bases use. */
  lots: number;
  attrs: readonly string[];
}

/** One lever's project on a lot: adoptionIncrement's inputs, plus which lots it may use and what it leaves. */
export interface LotAction {
  /** Lever id; a package is a set of ids, so an id listed twice is one action. */
  lever: string;
  /** Status each lot it acts on starts from → the status it leaves (one lever, several transitions: a no-yard ADU
   *  takes U → A and S → SA). */
  transitions: Partial<Record<LotStatus, LotStatus>>;
  /** Reported years before the lever acts (production's ls_delay_years): no projects then, and the ramp restarts. */
  delayYears?: number;
  /** Cell attributes the lot must have (all of them). */
  requires: readonly string[];
  /** P_pencil × demand absorption × capacity limiter, as adoptionIncrement multiplies them. */
  perLot: number;
  matureAnnualUptake: number;
  rampYears: number;
  netNewUnits: number;
  substitutionShare: number;
}

export interface LedgerResult {
  /** Net new homes per lever and reported year (projects × net new homes × (1 − substitution), as production). */
  homes: Map<string, number[]>;
  /** Projects (lots acted on) per lever and reported year. */
  projects: Map<string, number[]>;
  /** Lots by cell and status at the end of each reported year. */
  status: { cell: string; byYear: Record<LotStatus, number>[] }[];
}

const key = (a: LotAction) => JSON.stringify([LOT_STATUSES.map((s) => a.transitions[s] ?? null), [...a.requires].sort(), a.perLot,
  a.matureAnnualUptake, a.rampYears, a.netNewUnits, a.substitutionShare, a.delayYears ?? 0]);
function sameAction(a: LotAction, b: LotAction): boolean {
  return key(a) === key(b);
}

/** The package as a set: one action per lever id, in a fixed order (so the input order cannot matter). */
export function packageSet(actions: readonly LotAction[]): LotAction[] {
  const byId = new Map<string, LotAction>();
  for (const a of actions) {
    const seen = byId.get(a.lever);
    if (seen && !sameAction(seen, a)) throw new Error(`site inventory: lever ${a.lever} listed twice with different settings`);
    byId.set(a.lever, a);
  }
  return [...byId.keys()].sort().map((k) => byId.get(k)!);
}

/** Run a package on the lot cells over `years` reported years. */
export function runLedger(cells: readonly LotCell[], actions: readonly LotAction[], years: number): LedgerResult {
  const acts = packageSet(actions);
  for (const a of acts) {
    for (const [name, x] of [["perLot", a.perLot], ["matureAnnualUptake", a.matureAnnualUptake], ["substitutionShare", a.substitutionShare]] as const)
      if (!(x >= 0 && x <= 1)) throw new Error(`site inventory: ${a.lever} ${name} must be between 0 and 1 (got ${x})`);
    const tr = Object.entries(a.transitions);
    if (!tr.length || tr.some(([f, t]) => f === t)) throw new Error(`site inventory: ${a.lever} needs transitions that leave the status they start from`);
    if (!(a.rampYears >= 0) || !(a.netNewUnits >= 0) || !(Number.isInteger(a.delayYears ?? 0) && (a.delayYears ?? 0) >= 0)) throw new Error(`site inventory: ${a.lever} rampYears, netNewUnits and delayYears must be ≥ 0`);
  }
  if (!(Number.isInteger(years) && years >= 0)) throw new Error("site inventory: years must be an integer ≥ 0");
  if (new Set(cells.map((c) => c.id)).size !== cells.length) throw new Error("site inventory: duplicate cell ids");
  const homes = new Map(acts.map((a) => [a.lever, new Array<number>(years).fill(0)]));
  const projects = new Map(acts.map((a) => [a.lever, new Array<number>(years).fill(0)]));
  const status = cells.map((c) => {
    if (!(c.lots >= 0)) throw new Error(`site inventory: cell ${c.id} lots must be ≥ 0`);
    const now: Record<LotStatus, number> = { U: c.lots, A: 0, S: 0, SA: 0, M: 0 };
    const users = acts.filter((a) => a.requires.every((r) => c.attrs.includes(r)));
    const byYear: Record<LotStatus, number>[] = [];
    for (let t = 1; t <= years; t++) {
      const moves: { a: LotAction; from: LotStatus; to: LotStatus; n: number }[] = [];
      const left: Partial<Record<LotStatus, number>> = {};
      for (const s of LOT_STATUSES) {
        const here = users.filter((a) => a.transitions[s] !== undefined && t > (a.delayYears ?? 0));
        if (!here.length || !(now[s] > 0)) continue;
        // Each action's yearly hazard, as adoptionIncrement forms it (ramp restarts after a delay); moves use
        // start-of-year counts, so a lot acts at most once a year.
        const h = here.map((a) => a.perLot * a.matureAnnualUptake * ramp(t - (a.delayYears ?? 0), a.rampYears));
        const sum = h.reduce((x, y) => x + y, 0);
        if (sum >= 1) {
          // Every lot is taken: shares h_k ÷ Σh, the last action taking the remainder so the status ends at exactly 0.
          let rest = now[s];
          here.forEach((a, i) => {
            const n = i === here.length - 1 ? rest : Math.min(rest, now[s] * (h[i]! / sum));
            rest -= n;
            moves.push({ a, from: s, to: a.transitions[s]!, n });
          });
          left[s] = 0;
        } else here.forEach((a, i) => moves.push({ a, from: s, to: a.transitions[s]!, n: now[s] * h[i]! }));
      }
      for (const m of moves) {
        now[m.from] = left[m.from] ?? Math.max(0, now[m.from] - m.n);
        now[m.to] += m.n;
        projects.get(m.a.lever)![t - 1]! += m.n;
        homes.get(m.a.lever)![t - 1]! += m.n * m.a.netNewUnits * (1 - m.a.substitutionShare);
      }
      byYear.push({ ...now });
    }
    return { cell: c.id, byYear };
  });
  return { homes, projects, status };
}

/** Package total net new homes per reported year: the sum over levers of one combined run. */
export function packageHomes(r: LedgerResult, years: number): number[] {
  const out = new Array<number>(years).fill(0);
  for (const v of r.homes.values()) v.forEach((x, i) => (out[i] = (out[i] ?? 0) + x));
  return out;
}

/**
 * The lot cells of one county and draw, from production's own lever bases (design J1 default):
 *   lots     eligible single-family lots × reform reach (the base of no-yard ADU types);
 *   room     lots × room share ÷ reference room share (`lotsWithRoom`, the detached-ADU base);
 *   sfOnly   share of lots zoned single-family-only, independent of lot size (production's own product for
 *            missing middle: room × sfOnly);
 *   split    share of lots that can split under a lot-size variant (lotSizeCap.ts), nested inside the lots with
 *            room (larger lots first), any remainder in the lots without room.
 * When room exceeds lots (the county's room share above the reference's), the excess carries "room" but not "lot":
 * it exists only in the detached-ADU and missing-middle bases, exactly as production sizes them.
 */
export function standardCells(lots: number, room: number, sfOnly: number, split: number): LotCell[] {
  if (!(lots >= 0 && room >= 0 && sfOnly >= 0 && sfOnly <= 1 && split >= 0 && split <= 1)) throw new Error("site inventory: invalid cell inputs");
  const realRoom = Math.min(room, lots), excess = room - realRoom, noRoom = lots - realRoom;
  const splitLots = lots * split;
  const splitInRoom = Math.min(splitLots, realRoom), splitNoRoom = splitLots - splitInRoom;
  const parts: [string, number, string[]][] = [
    ["room_split", splitInRoom, ["lot", "room", "split"]],
    ["room", realRoom - splitInRoom, ["lot", "room"]],
    ["room_excess", excess, ["room"]],
    ["noroom_split", splitNoRoom, ["lot", "split"]],
    ["noroom", noRoom - splitNoRoom, ["lot"]],
  ];
  return parts.flatMap(([id, n, attrs]) => [
    { id: `${id}|sf_only`, lots: n * sfOnly, attrs: [...attrs, "sf_only"] },
    { id: `${id}|mixed`, lots: n * (1 - sfOnly), attrs },
  ]);
}

/**
 * Cost levers on the same baseline flow (design J5 default): each lever's cost ratio (before ÷ after, on its own
 * production cost basis) shifts project yields; ratios multiply, so log-yield shifts add and order cannot matter.
 * One ratio alone gives pencilAfterCostRatio exactly; none gives pBefore.
 */
export function composedPencil(pBefore: number, costRatios: readonly number[], sigma: number): number {
  if (costRatios.some((x) => !(x > 0))) throw new Error("site inventory: cost ratios must be > 0");
  const r = [...costRatios].sort((a, b) => a - b).reduce((x, y) => x * y, 1);
  return pencilAfterCostRatio(pBefore, r, sigma);
}
