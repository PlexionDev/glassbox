/**
 * Demand layer v1 — how much of the added supply the local market absorbs
 * within five years (DemandAbsorption in CLAUDE.md §4.3).
 *
 * What:   A share between a floor and 1 per county and draw. Scenario
 *         increments are multiplied by it; the baseline is not (past permits
 *         already reflect local demand).
 * Why:    Where homes already sit empty or jobs are shrinking, making more
 *         projects feasible adds fewer homes in five years.
 * Method: absorption = 1 − λ·max(0, vacancy − healthy vacancy)
 *                        − μ·max(0, −job growth) − κ·max(0, −labour-force growth),
 *                        clamped to [floor, 1].
 *         Vacancy = homes for rent or for sale ÷ (occupied + those) (ACS
 *         B25002/B25004); job growth = annual rate 2019–2024 (BLS QCEW);
 *         labour-force growth = annual rate 2019–2024 (BLS LAUS; E-033, E-038:
 *         the one unemployment-data input that adds held-out accuracy).
 *         The response strengths are judgment parameters (no published
 *         estimate found) and sit on the sensitivity panel (D-048).
 */

export interface DemandInput {
  /** Homes for rent or for sale (vacant, available) ÷ (occupied + available). */
  availableVacancy: number;
  /** Annual employment growth rate, e.g. −0.01 = −1% a year. */
  jobGrowth: number;
  /** Annual labour-force growth rate (BLS LAUS); absent = no labour-force term. */
  laborForceGrowth?: number;
}

export interface DemandParams {
  healthyVacancy: number;
  /** Absorption lost per point of vacancy above healthy (share per share). */
  vacancyResponse: number;
  /** Absorption lost per point of annual job decline (share per share). */
  jobDeclineResponse: number;
  /** Absorption lost per point of annual labour-force decline (E-038); absent = 0. */
  laborForceDeclineResponse?: number;
  floor: number;
}

export function absorption(inp: DemandInput, p: DemandParams): number {
  const raw = 1 - p.vacancyResponse * Math.max(0, inp.availableVacancy - p.healthyVacancy) - p.jobDeclineResponse * Math.max(0, -inp.jobGrowth)
    - (p.laborForceDeclineResponse ?? 0) * Math.max(0, -(inp.laborForceGrowth ?? 0));
  return Math.min(1, Math.max(p.floor, raw));
}

/** One absorption share per draw, from per-draw parameter arrays (paired draws). */
export function absorptionDraws(
  inp: DemandInput,
  draws: { healthyVacancy: Float64Array; vacancyResponse: Float64Array; jobDeclineResponse: Float64Array; laborForceDeclineResponse?: Float64Array; floor: Float64Array },
): Float64Array {
  const D = draws.floor.length;
  const out = new Float64Array(D);
  for (let d = 0; d < D; d++) {
    out[d] = absorption(inp, {
      healthyVacancy: draws.healthyVacancy[d]!, vacancyResponse: draws.vacancyResponse[d]!,
      jobDeclineResponse: draws.jobDeclineResponse[d]!, laborForceDeclineResponse: draws.laborForceDeclineResponse?.[d] ?? 0, floor: draws.floor[d]!,
    });
  }
  return out;
}
