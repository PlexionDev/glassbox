/**
 * Scenario increment — homes a reform adds relative to current law.
 *
 * What:   Two mechanisms, matching how reforms work (CLAUDE.md §4.3–4.4):
 *         1. adoptionIncrement — a reform makes a NEW building type legal on
 *            lots where it wasn't (ADUs, missing middle, TOD upzoning).
 *            Year t adds: remaining eligible lots × P_pencil × uptake(t)
 *            × demand absorption × builder capacity × net new homes per
 *            project × (1 − share that would have been built anyway).
 *         2. costChangeIncrement — a reform makes EXISTING projects cheaper
 *            (fee cuts, parking-minimum repeal). Baseline production scales
 *            with the share of projects that pencil, so the increment is
 *            baseline × (P_pencil after / P_pencil before − 1), phased in.
 * Why:    The same pro forma drives both, so scenarios are comparable and
 *         stack consistently.
 * Inputs: numbers from proforma.ts, assumptions/*.yaml and pipeline tables.
 * Output: net new homes per reported year (array, one per horizon year).
 * Invariants (tested): no eligible lots ⇒ no homes; projects never exceed
 *         eligible lots; a cost cut never reduces output; outputs ≥ 0.
 */

export interface AdoptionInputs {
  /** Lots where the reform newly allows the prototype. */
  eligibleLots: number;
  /** Share of eligible projects that pencil (from proForma). */
  pPencil: number;
  /** Share of eligible, penciling lots that build per year once the reform is mature. */
  matureAnnualUptake: number;
  /** Years for uptake to reach maturity (owners learn, designs and lenders adapt). */
  rampYears: number;
  /** Share of the added supply the local market absorbs (0–1; demand layer). */
  demandAbsorption: number;
  /** Share builders can deliver given local capacity (0–1). */
  capacityLimiter: number;
  /** Share of these homes that would have been built under current law anyway (0–1). */
  substitutionShare: number;
  /** Net new homes per project. */
  netNewUnits: number;
}

/** Linear ramp: year t (1-based) of a reform reaches t / rampYears of mature uptake. */
export function ramp(t: number, rampYears: number): number {
  return rampYears <= 0 ? 1 : Math.min(1, t / rampYears);
}

function share(x: number, name: string): number {
  if (!(x >= 0 && x <= 1)) throw new Error(`${name} must be between 0 and 1 (got ${x})`);
  return x;
}

export function adoptionIncrement(inp: AdoptionInputs, years: number): number[] {
  const perLot =
    share(inp.pPencil, "pPencil") *
    share(inp.demandAbsorption, "demandAbsorption") *
    share(inp.capacityLimiter, "capacityLimiter");
  share(inp.matureAnnualUptake, "matureAnnualUptake");
  share(inp.substitutionShare, "substitutionShare");
  if (!(inp.eligibleLots >= 0)) throw new Error("eligibleLots must be ≥ 0");
  let remaining = inp.eligibleLots;
  const out: number[] = [];
  for (let t = 1; t <= years; t++) {
    const projects = remaining * perLot * inp.matureAnnualUptake * ramp(t, inp.rampYears);
    remaining -= projects; // a lot that has built is no longer eligible
    out.push(projects * inp.netNewUnits * (1 - inp.substitutionShare));
  }
  return out;
}

export interface CostChangeInputs {
  /** Baseline homes per reported year for the affected project types. */
  baselineUnits: number[];
  pPencilBefore: number;
  pPencilAfter: number;
  /** Years for builders to respond fully (projects in the pipeline take time). */
  rampYears: number;
  demandAbsorption: number;
}

export function costChangeIncrement(inp: CostChangeInputs): number[] {
  share(inp.pPencilBefore, "pPencilBefore");
  share(inp.pPencilAfter, "pPencilAfter");
  share(inp.demandAbsorption, "demandAbsorption");
  // No projects pencil today ⇒ there is no baseline flow to scale up; adoption
  // of newly feasible projects is the adoption mechanism's job, not this one's.
  if (inp.pPencilBefore === 0) return inp.baselineUnits.map(() => 0);
  const uplift = inp.pPencilAfter / inp.pPencilBefore - 1;
  return inp.baselineUnits.map((u, i) => u * uplift * ramp(i + 1, inp.rampYears) * inp.demandAbsorption);
}
