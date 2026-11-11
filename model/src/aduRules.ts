/**
 * ADU lot rules: ADUs per lot (adu_per_lot) and the owner-occupancy rule (owner_occupancy). F4 levers, wave 1, group H
 * (D-373 register levers/f4/levers_f4.yaml, design docs/F4-LEVER-DESIGN.md sections 4.1 and 4.2; built under D-384).
 * Off by default: at the official settings (one ADU per lot; owner rules barred) every function here returns
 * production's own figures, so no published run changes. The integrator wires these into runAduBenchmark
 * (model/src/benchmarks.ts) and the CLI (docs/f5-wiring/H.md).
 *
 * What:   1. adu_per_lot (0, 1 or 2). Setting 1 is today's run (HB 2186 § 6302, SB 1346 § 603.2(a), the contest's
 *            one ADU per lot). Setting 0 gives no ADU increment. Setting 2 adds a second-unit increment on lots that
 *            already hold one ADU: each year, lots with one ADU × the first-ADU hazard × the second-unit factor
 *              second-unit factor = f4_second_adu_relative_rate × (1 − f4_ca_second_unit_share)
 *            The relative rate is Seattle's 2024 ADU report (28 of 353 ADU-only sites built two); the California share
 *            removes the second units already inside California's fitted ADU rate, from the second-unit increment only,
 *            so setting 1 is unchanged. On the shared lot ledger (siteInventory.ts) the second unit is the transition
 *            A (house + ADU) → AA (house + two ADUs), one per ADU type that may use the lot, at that type's own
 *            per-lot rate (so the ADU types' existing cost, size and rent ratios price each type's second unit).
 *            Only types that add a unit (detached and attached; needsYardRoom) take a second: a garage or interior
 *            conversion cannot repeat on one lot (D-384 review H2).
 *         2. owner_occupancy ("barred" or "towns may require"). HB 2186 § 6305(10) and SB 1346 § 603.2(l) bar the
 *            rule, so "barred" is official. "Towns may require" multiplies an ADU bill's increment, county by county,
 *            by the owner factor
 *              1 − adopting share × (renter share × blocked share + (1 − renter share) × owner-lot drag)
 *            the terms localLawShare and AduCurrentLaw already use for current law (benchmarks.ts), plus a drag on
 *            owner-occupied lots (central 0). ADU runs only: HB 2185's own owner bar (§ 603(a)(6)) and New
 *            Hampshire's current-law path are not touched. Family-only occupancy rules are a separate clause
 *            (HB 2186 § 6305(11)) and are not part of this lever.
 * Inputs: assumptions/levers/adu_rules.yaml (read only with the levers' flags); adu_owner_rule_blocks_share
 *         (assumptions/scenarios.yaml); each county's renter share of detached homes (ACS B25032).
 * Invariants (tested, tests/model/adu-rules.test.ts): setting 1 and "barred" reproduce production exactly; setting 0
 *         gives zero; setting 2 ≥ setting 1, equal when the rate is 0 or the California share is 1; ADUs never exceed
 *         2 × lots; "towns may require" ≤ "barred", equal when the renter share and the drag are 0; adopting and
 *         blocked shares at 1 with drag 0 leave renter-occupied lots adding nothing.
 */

import { adoptionIncrement, ramp, type AdoptionInputs } from "./scenario.ts";
import { get, type Draws } from "./params.ts";
import type { LotAction } from "./siteInventory.ts";

export type AduPerLot = 0 | 1 | 2;
export type OwnerOccupancy = "barred" | "towns may require";
export const ADU_PER_LOT_VALUES: readonly AduPerLot[] = [0, 1, 2];
export const OWNER_OCCUPANCY_VALUES: readonly OwnerOccupancy[] = ["barred", "towns may require"];
export const ADU_PER_LOT_OFFICIAL: AduPerLot = 1;
export const OWNER_OCCUPANCY_OFFICIAL: OwnerOccupancy = "barred";
/** The levers' own parameter file, read only with their flags (not loaded with assumptions/*.yaml). */
export const ADU_RULES_PARAMS = "assumptions/levers/adu_rules.yaml";

/** Evidence label (D-373, coordinator ruling M11), shown beside a result whose spread an assumed input drives. */
export const ASSUMPTION_DRIVEN_LABEL = "assumption-driven: shows direction, not size";

/** The register's disclosure, bias and assumption-driven inputs for each lever (levers/f4/levers_f4.yaml). */
export const ADU_RULES_DISCLOSURE = {
  adu_per_lot: {
    limit: "A second ADU per lot uses Seattle's 2024 share of ADU-only sites that built two (8%). California's reference rate already includes some second units; an assumed share (0 to 30%) is removed from the second-unit increment only.",
    bias: "over",
    assumptionDriven: ["f4_ca_second_unit_share"],
  },
  owner_occupancy: {
    limit: "Where an ADU bill would let towns require owners to live on site, the model removes ADUs on rented houses by an assumed blocked share and an adopting share between Pennsylvania's tracked towns (35%) and New Hampshire's survey (79%).",
    bias: "unknown",
    assumptionDriven: ["adu_owner_rule_blocks_share"],
  },
} as const;

/** Limits lines for the limits list (D-384 review), beside the register's disclosures. */
export const ADU_RULES_LIMITS = {
  adu_per_lot: [
    "Seattle's counts mostly reflect lots that built both units at once, but the model uses them as a yearly rate on lots already holding one ADU. Likely bias: over.",
    "Only detached and attached ADUs may add a second unit on a lot; garage and interior conversions cannot repeat on one lot, so they add no second unit.",
  ],
} as const;

/**
 * The two readings of the adopting share, reported separately (register f4_owner_rule_adopting_share). Pennsylvania:
 * of the 20 tracked towns that allow ADUs and record an occupancy rule (assumptions/local_implementation/42.json),
 * 7 require the owner on site; 12 more allow family occupancy only, which is HB 2186 § 6305(11), a separate clause
 * this lever leaves alone. New Hampshire: OPD 2024 survey, 179 of 227 zoning jurisdictions.
 */
export const OWNER_RULE_READINGS = {
  pa_tracker: { ownerOnly: 7, recorded: 20, share: 0.35, familyOnly: 12, familyOnlyClause: "HB 2186 § 6305(11)" },
  nh_survey: { ownerRequired: 179, jurisdictions: 227, share: 0.79 },
} as const;

/** The evidence label for a setting, or undefined at the official setting and at 0 ADUs per lot (no spread to label). */
export function aduRulesEvidenceLabel(lever: "adu_per_lot", setting: AduPerLot): string | undefined;
export function aduRulesEvidenceLabel(lever: "owner_occupancy", setting: OwnerOccupancy): string | undefined;
export function aduRulesEvidenceLabel(lever: "adu_per_lot" | "owner_occupancy", setting: AduPerLot | OwnerOccupancy): string | undefined {
  if (lever === "adu_per_lot") return setting === 2 ? ASSUMPTION_DRIVEN_LABEL : undefined;
  return setting === "towns may require" ? ASSUMPTION_DRIVEN_LABEL : undefined;
}

function share(x: number, name: string): number {
  if (!(x >= 0 && x <= 1)) throw new Error(`ADU rules: ${name} must be between 0 and 1 (got ${x})`);
  return x;
}

function checkSetting(setting: AduPerLot): void {
  if (!ADU_PER_LOT_VALUES.includes(setting)) throw new Error(`ADU rules: ADUs per lot must be 0, 1 or 2 (got ${setting})`);
}

/** Second-unit factor: relative rate × (1 − California second-unit share). */
export function secondUnitFactor(relativeRate: number, caSecondUnitShare: number): number {
  return share(relativeRate, "f4_second_adu_relative_rate") * (1 - share(caSecondUnitShare, "f4_ca_second_unit_share"));
}

/** The second-unit factor per draw, from the run's draws (needs adu_rules.yaml loaded). */
export function secondUnitFactorDraws(params: Draws): Float64Array {
  const rate = get(params, "f4_second_adu_relative_rate"), ca = get(params, "f4_ca_second_unit_share");
  return Float64Array.from(rate, (r, d) => secondUnitFactor(r, ca[d]!));
}

/**
 * The second-unit increment alone, per reported year, on adoptionIncrement's inputs: lots that hold one ADU at the
 * start of each year × the first-ADU hazard that year × `factor`, × net new homes × (1 − substitution). Uses the
 * same start-of-year counts as the lot ledger, so it equals the ledger's A → AA transition for one ADU type.
 */
export function secondAduIncrement(inp: AdoptionInputs, years: number, factor: number): number[] {
  share(factor, "second-unit factor");
  const first = adoptionIncrement(inp, years); // validates the inputs
  const perLot = inp.pPencil * inp.demandAbsorption * inp.capacityLimiter;
  let remaining = inp.eligibleLots, withOne = 0;
  const out: number[] = [];
  for (let t = 1; t <= years; t++) {
    const h = perLot * inp.matureAnnualUptake * ramp(t, inp.rampYears);
    const firsts = remaining * h, seconds = withOne * h * factor;
    remaining -= firsts;
    withOne += firsts - seconds;
    out.push(seconds * inp.netNewUnits * (1 - inp.substitutionShare));
  }
  if (out.length !== first.length) throw new Error("ADU rules: year count mismatch");
  return out;
}

/**
 * The ADU increment per reported year under an ADUs-per-lot setting, before the current-law split: 0 gives zeros,
 * 1 is adoptionIncrement itself (the same call, so bit for bit production), 2 adds secondAduIncrement.
 */
export function aduPerLotIncrement(inp: AdoptionInputs, years: number, setting: AduPerLot, factor?: number): number[] {
  checkSetting(setting);
  if (setting === 2 && factor === undefined) throw new Error("ADU rules: two ADUs per lot needs the second-unit factor");
  if (setting === 1) return adoptionIncrement(inp, years);
  if (setting === 0) {
    adoptionIncrement(inp, years); // same input checks as the other settings
    return new Array<number>(years).fill(0);
  }
  const first = adoptionIncrement(inp, years), second = secondAduIncrement(inp, years, factor!);
  return first.map((x, t) => x + second[t]!);
}

/** Lot-ledger action for a type's second unit: lots with one ADU (A) → two ADUs (AA), the type's hazard × factor. */
export function secondAduAction(first: LotAction, factor: number): LotAction {
  share(factor, "second-unit factor");
  if (first.transitions.U !== "A") throw new Error(`ADU rules: ${first.lever} is not a first-ADU action (U → A)`);
  return { ...first, lever: `${first.lever}#second`, transitions: { A: "AA" }, matureAnnualUptake: first.matureAnnualUptake * factor };
}

/**
 * Owner factor for one county and draw. "barred" (official) returns exactly 1. "towns may require":
 * 1 − adopting × (renter × blocked + (1 − renter) × drag).
 */
export function ownerRuleFactor(setting: OwnerOccupancy, renterShare: number | undefined, adopting: number, blocked: number, drag: number): number {
  if (setting === "barred") return 1;
  if (setting !== "towns may require") throw new Error(`ADU rules: owner occupancy must be 'barred' or 'towns may require' (got ${String(setting)})`);
  if (renterShare === undefined) throw new Error("ADU rules: a county has no renter share of detached homes (ACS B25032); the owner rule needs it");
  const r = share(renterShare, "renter share");
  return 1 - share(adopting, "f4_owner_rule_adopting_share") * (r * share(blocked, "adu_owner_rule_blocks_share") + (1 - r) * share(drag, "f4_owner_rule_owner_lot_drag"));
}

/**
 * Owner factors [county][draw] for a run (needs adu_rules.yaml loaded under "towns may require"). Under "barred" every
 * factor is exactly 1 and no parameter is read.
 */
export function ownerRuleFactors(setting: OwnerOccupancy, counties: readonly { renterShareDetached?: number }[], params: Draws, draws: number): Float64Array[] {
  if (setting === "barred") return counties.map(() => new Float64Array(draws).fill(1));
  const a = get(params, "f4_owner_rule_adopting_share"), b = get(params, "adu_owner_rule_blocks_share"), g = get(params, "f4_owner_rule_owner_lot_drag");
  return counties.map((c) => Float64Array.from({ length: draws }, (_, d) => ownerRuleFactor(setting, c.renterShareDetached, a[d]!, b[d]!, g[d]!)));
}
