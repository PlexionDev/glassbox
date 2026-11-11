/**
 * Shared site inventory (MODEL-V2-SPEC §P2 item 1; docs/P2-1-INVENTORY-DESIGN.md; Phase B, D-288: a disclosed
 * post-freeze accounting fix, not a validated model change). Runs only where a result combines levers on the same lots
 * (the all-ADU-types headline, `--adu-headline all_types`); a single lever never reaches it, so single-lever results
 * are unchanged.
 *
 * What:   One ledger of single-family lots per county and draw, shared by every lever that builds on a lot (ADU,
 *         missing middle, lot splits), plus the composition rule for levers that change the cost of baseline
 *         projects (parking, single-stair, new subdivisions). A package is a set of levers run together:
 *           - lots sit in cells (attributes such as "room", "sf_only", "split"); each cell counts its lots by
 *             status: U untouched house, A house + ADU, S split, SA split + no-yard ADU, M middle housing, AA house +
 *             two ADUs (only when a package allows two ADUs per lot, F4 lever adu_per_lot, model/src/aduRules.ts);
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

import { pencilAfterCostRatio, type AduLedgerInputs } from "./benchmarks.ts";
import { ramp } from "./scenario.ts";
import { secondAduAction, ADU_PER_LOT_VALUES, type AduPerLot } from "./aduRules.ts";

/** AA (house + two ADUs) is reached only by a second-ADU action (aduRules.ts secondAduAction); with none, it stays 0
 *  and every other status, project and home is the same as before it existed (tests/model/adu-rules.test.ts). */
export type LotStatus = "U" | "A" | "S" | "SA" | "M" | "AA";
export const LOT_STATUSES: readonly LotStatus[] = ["U", "A", "S", "SA", "M", "AA"];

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
    const now: Record<LotStatus, number> = { U: c.lots, A: 0, S: 0, SA: 0, M: 0, AA: 0 };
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

/**
 * ADUs-per-lot rule for the all-ADU-types ledger (F4 lever adu_per_lot, aduRules.ts). Omitted, or setting 1, is
 * production: one ADU per lot (design J2). Setting 0: no ADU action. Setting 2: each type also takes lots that hold one
 * ADU (A → AA) at its own hazard × the draw's second-unit factor (aduRules.ts secondUnitFactorDraws); only types
 * that add a unit (detached and attached, needsYardRoom) do, since a conversion cannot repeat on one lot.
 */
export interface AduLotRules {
  aduPerLot: AduPerLot;
  /** Second-unit factor per draw; needed for setting 2. */
  secondUnitFactor?: Float64Array;
  /** Owner factor [county][draw] (aduRules.ts ownerRuleFactors); omitted = 1 (owner rules barred, official). */
  ownerFactor?: Float64Array[];
}

/** One county and draw of the all-ADU-types package: its lot cells and one action per type (see aduTypesOnOneLedger). */
export function aduLedgerCase(parts: { name: string; inputs: AduLedgerInputs[] }[], i: number, d: number, rules?: AduLotRules): { cells: LotCell[]; actions: LotAction[] } {
  const yard = parts.filter((p) => p.inputs[i]!.needsYardRoom), open = parts.filter((p) => !p.inputs[i]!.needsYardRoom);
  const room = yard.length ? yard[0]!.inputs[i]!.core[d]! : open[0]!.inputs[i]!.core[d]!;
  for (const p of yard) if (Math.abs(p.inputs[i]!.core[d]! - room) > 1e-9 * Math.max(1, room)) throw new Error(`site inventory: ${p.name} has a different room base`);
  const lots = open.length ? open[0]!.inputs[i]!.core[d]! : room;
  for (const p of open) if (Math.abs(p.inputs[i]!.core[d]! - lots) > 1e-9 * Math.max(1, lots)) throw new Error(`site inventory: ${p.name} has a different lot base`);
  let cells: LotCell[] = standardCells(lots, yard.length ? room : lots, 1, 0).filter((c) => c.lots > 0);
  // Independent availability attributes for types possible on only a share of lots.
  for (const p of parts) {
    const sh = p.inputs[i]!.lotShare[d]!;
    if (sh >= 1) continue;
    cells = cells.flatMap((c) => [
      { id: `${c.id}|${p.name}`, lots: c.lots * sh, attrs: [...c.attrs, `has:${p.name}`] },
      { id: `${c.id}|no_${p.name}`, lots: c.lots * (1 - sh), attrs: c.attrs },
    ]);
  }
  const actions: LotAction[] = parts.map((p) => {
    const x = p.inputs[i]!;
    return { lever: p.name, transitions: { U: "A" }, requires: [x.needsYardRoom ? "room" : "lot", ...(x.lotShare[d]! < 1 ? [`has:${p.name}`] : [])],
      perLot: x.perLot[d]!, matureAnnualUptake: x.uptake[d]!, rampYears: x.rampYears[d]!, netNewUnits: x.netNewUnits[d]!, substitutionShare: x.substitution[d]! };
  });
  if (!rules || rules.aduPerLot === 1) return { cells, actions };
  if (!ADU_PER_LOT_VALUES.includes(rules.aduPerLot)) throw new Error(`site inventory: ADUs per lot must be 0, 1 or 2 (got ${rules.aduPerLot})`);
  if (rules.aduPerLot === 0) return { cells, actions: [] };
  const f = rules.secondUnitFactor?.[d];
  if (f === undefined) throw new Error("site inventory: two ADUs per lot needs the second-unit factor per draw");
  // D-384 review H2: only types that add a unit (detached, attached: needsYardRoom) take a second; conversions cannot repeat.
  const repeat = actions.filter((_, k) => parts[k]!.inputs[i]!.needsYardRoom);
  return { cells, actions: [...actions, ...repeat.map((a) => secondAduAction(a, f))] };
}

/**
 * Phase B (D-288): the all-ADU-types package on one lot ledger per county and draw. Every ADU type keeps its own
 * production inputs (adoptionIncrement's, captured by runAduBenchmark); the types compete for the same lots, one ADU
 * per lot (design J2: a lot with an ADU takes no second one), with no payoff ranking between them (J3). Cells (J1):
 * lots with room (the detached and attached base) inside the eligible lots (the conversions' base), any excess of the
 * room base carrying the room attribute only; each type possible on only a share of lots (garage and interior
 * conversions) gets an attribute of that share, independent of room and of each other. Each type's homes are then its
 * increment over current law, × (1 − its current-law share), as runAduBenchmark reports them.
 * Returns per type [county][year][draw] increments; their sum is the package. `rules` (F4 levers adu_per_lot and
 * owner_occupancy, aduRules.ts): omitted, or one ADU per lot with no owner factor, is the code path above unchanged; with
 * two per lot a type's homes are its first and second units; the owner factor multiplies each type's increment.
 */
export function aduTypesOnOneLedger(parts: { name: string; inputs: AduLedgerInputs[] }[], years: number, draws: number, rules?: AduLotRules): Map<string, Float64Array[][]> {
  if (!parts.length) throw new Error("site inventory: no ADU types");
  const nC = parts[0]!.inputs.length;
  if (parts.some((p) => p.inputs.length !== nC)) throw new Error("site inventory: ADU types cover different counties");
  if (new Set(parts.map((p) => p.name)).size !== parts.length) throw new Error("site inventory: duplicate ADU type names");
  if (rules?.ownerFactor && rules.ownerFactor.length !== nC) throw new Error("site inventory: owner factors cover different counties");
  const out = new Map(parts.map((p) => [p.name, Array.from({ length: nC }, () => Array.from({ length: years }, () => new Float64Array(draws)))]));
  for (let i = 0; i < nC; i++) {
    for (let d = 0; d < draws; d++) {
      const { cells, actions } = aduLedgerCase(parts, i, d, rules);
      const r = runLedger(cells, actions, years);
      const of = rules?.ownerFactor?.[i]?.[d];
      for (const p of parts) {
        const keep = of === undefined ? 1 - p.inputs[i]!.lawShare[d]! : (1 - p.inputs[i]!.lawShare[d]!) * of;
        const h = r.homes.get(p.name), h2 = r.homes.get(`${p.name}#second`);
        const o = out.get(p.name)![i]!;
        if (!h) { for (let t = 0; t < years; t++) o[t]![d] = 0; continue; } // ADUs per lot 0: no action
        for (let t = 0; t < years; t++) o[t]![d] = (h2 ? h[t]! + h2[t]! : h[t]!) * keep;
      }
    }
  }
  return out;
}

/**
 * The P2.1 checks on a run's real inputs (D-288): for each county and the given draws, each type alone reproduces its
 * standalone run; listing every type twice changes nothing; reversing the order changes nothing; lots are conserved
 * and never negative; the package uses at most every lot and is at or below the sum of the types alone.
 * Returns the worst deviations found (0 = exact).
 */
export function checkAduLedgerOnRealInputs(parts: { name: string; inputs: AduLedgerInputs[]; standaloneCountyYear: Float64Array[][] }[], years: number, drawsToCheck: number[]) {
  const nC = parts[0]!.inputs.length;
  let nullRel = 0, repeatDiff = 0, orderDiff = 0, conserveRel = 0, minStatus = Infinity, overUse = 0, aboveSum = 0, cases = 0;
  for (let i = 0; i < nC; i++) for (const d of drawsToCheck) {
    cases++;
    const { cells, actions } = aduLedgerCase(parts, i, d);
    const all = runLedger(cells, actions, years);
    const keep = (p: (typeof parts)[number]) => 1 - p.inputs[i]!.lawShare[d]!;
    let pkg = 0, sumAlone = 0;
    for (const p of parts) {
      const alone = runLedger(cells, actions.filter((a) => a.lever === p.name), years).homes.get(p.name)!;
      for (let t = 0; t < years; t++) {
        const ref = p.standaloneCountyYear[i]![t]![d]!, got = alone[t]! * keep(p);
        nullRel = Math.max(nullRel, Math.abs(got - ref) / Math.max(1e-9, Math.abs(ref), 1e-6));
        pkg += all.homes.get(p.name)![t]! * keep(p); sumAlone += ref;
      }
    }
    aboveSum = Math.max(aboveSum, pkg - sumAlone);
    const rep = runLedger(cells, [...actions, ...actions], years), rev = runLedger(cells, [...actions].reverse(), years);
    for (const p of parts) for (let t = 0; t < years; t++) {
      repeatDiff = Math.max(repeatDiff, Math.abs(rep.homes.get(p.name)![t]! - all.homes.get(p.name)![t]!));
      orderDiff = Math.max(orderDiff, Math.abs(rev.homes.get(p.name)![t]! - all.homes.get(p.name)![t]!));
    }
    let lots = 0, used = 0;
    cells.forEach((c, k) => {
      lots += c.lots;
      for (const s of all.status[k]!.byYear) {
        const tot = LOT_STATUSES.reduce((x, y) => x + s[y], 0);
        conserveRel = Math.max(conserveRel, Math.abs(tot - c.lots) / Math.max(1, c.lots));
        for (const y of LOT_STATUSES) minStatus = Math.min(minStatus, s[y]);
      }
    });
    for (const v of all.projects.values()) used += v.reduce((a, b) => a + b, 0);
    overUse = Math.max(overUse, used - lots);
  }
  return { cases, null_recovery_max_rel_dev: nullRel, repeat_max_abs_dev: repeatDiff, order_max_abs_dev: orderDiff, lots_conserved_max_rel_dev: conserveRel,
    min_lot_status: minStatus, projects_beyond_lots_max: overUse, package_above_sum_of_alone_max: aboveSum };
}
