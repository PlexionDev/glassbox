/**
 * Lever map of the starter bills (LAW-MOTOR-BUILD.md §4c, §4e; D-201): one row per template provision, carried or
 * turned off by a setting, with compound provisions split one row per item.
 *
 * What:   leverRows(state, kind, provisions, s) gives the rows of a bill's lever-settings document: each row maps a
 *         provision (or one item of it) to a model lever ("set", "option", "default", "structural") or marks it not
 *         modeled with the direction of the bias that leaves ("over", "under", "unknown") and why. A provision a
 *         setting turns off gets its own row (included: false), with the bias of leaving it out. A row that describes
 *         a practice the bill leaves open names its loophole category (data/loopholes.json); its bias must then be
 *         the category's.
 *         leverGaps(bill) lists what §4e fails on: a carried or omitted provision with no row, a split item with no
 *         row, a row whose bias differs from its loophole category, or "unknown" where the category gives one.
 * Why:    Every provision of a starter bill reaches the model or says how leaving it out biases the estimate.
 */

import { readFileSync } from "node:fs";
import { MODEL_LIMITS } from "./contract.ts";

const LIB = JSON.parse(readFileSync(new URL("../data/loopholes.json", import.meta.url), "utf8"));
/** A model limit's bias, from the pinned interface file (model-limits.json); one source with Model and Assumptions (D-228). */
export function limitBias(kind: string, limit: string): Bias {
  const e = MODEL_LIMITS[kind];
  const b = e && typeof e !== "string" ? e.limits[limit] : undefined;
  if (b !== "over" && b !== "under" && b !== "unknown") throw new Error(`model-limits.json: no bias for ${kind} limit ${limit}`);
  return b;
}

export const CATEGORY_BIAS: Record<string, string | undefined> = Object.fromEntries(LIB.categories.map((c: any) => [c.id, c.bias]));

/** Review procedure carried by a bill (hearing or none, administrative approval, a decision deadline the model does not
 *  run): one bias source, Model and Assumptions limit 12 through model-limits.json (D-274; the clause tables give the same). */
const PROCEDURE_BIAS = (): Bias => limitBias("procedure", "12");
const PROCEDURE_TEXT = (what: string, rate: string) => `${what}: review procedure is not a model setting, and the ${rate} rate carries the procedures of its reference places (Model and Assumptions, limit twelve), so the direction of the bias is not known.`;

type Mapping = "set" | "option" | "default" | "structural" | "not_modeled";
export type Bias = "over" | "under" | "unknown";
export interface LeverRow { id: string; lever: string; mapping: Mapping; bias?: Bias; text: string; category?: string; included?: false; setting?: string }

const row = (id: string, lever: string, mapping: Mapping, text: string, extra: Partial<LeverRow> = {}): LeverRow => ({ id, lever, mapping, text, ...extra });
const nm = (id: string, lever: string, bias: Bias, text: string, category?: string): LeverRow => ({ id, lever, mapping: "not_modeled", bias, text, ...(category ? { category } : {}) });

/** Items a compound provision is split into (row ids), by bill kind; §4e fails when one has no row. */
export const SPLITS: Record<string, Record<string, (s: Record<string, any>) => string[]>> = {
  adu: {
    by_right_use: () => ["by_right_use", "covenant_carve_out"],
    ordinance_required: () => ["ordinance_required", "reasonable_regulation"],
    ministerial_deadline: () => ["ministerial_deadline", "no_hearing", "deemed_approval", "review_fee", "no_permit_renewals"],
    maximum_floor_area: () => ["maximum_floor_area", "half_house_cap"],
  },
  missing_middle: {
    by_right_use: () => ["by_right_use", "objective_standards", "parity_with_single_family"],
    prohibited_regulations: (s) => [1, 2, 3, 4, 5, 6, 7].filter((n) => !(n === 6 && s.include_owner_residency_ban === false) && !(n === 7 && s.include_no_parking_minimums === false)).map((n) => `prohibited_regulations_item_${n}`),
    administrative_approval: () => ["administrative_approval", "no_hearing"],
    decision_deadline: () => ["decision_deadline", "written_deficiency_list", "deemed_approval"],
  },
};

/** Rows of one carried provision. */
function carried(state: string, kind: string, id: string, s: Record<string, any>): LeverRow[] {
  // D-276: the floor clause states what the run already assumes (the permission applies in every reached municipality
  // at once, over conflicting local rules); whether a court reads it so is a question for counsel.
  if (id === "floor_clause") return [row(id, kind === "adu" ? "adu_by_right" : "missing_middle", "default", "Floor clause: minimum standards, more permissive local rules allowed, more restrictive local provisions void to the extent of the conflict; the run applies the permission everywhere it reaches at once, as the clause states (D-276; template wording, a question for counsel).")];
  if (kind === "adu" && state === "PA") {
    const sizeOk = s.min_floor_area_cap_sqft <= 600 && s.max_floor_area_floor_sqft >= 600;
    const clock = s.deadline_days === 14;
    const m: Record<string, LeverRow[]> = {
      definitions: [row(id, "adu_by_right", "structural", "ADU and dwelling-unit definitions: the ADU types the run counts (all types, D-175).")],
      by_right_use: [row(id, "adu_by_right", "option", "Permitted use by right: the ADU run (--adu-headline all_types)."),
        nm("covenant_carve_out", "adu_by_right", "over", "The permission may not supersede a deed restriction, covenant or planned-community document: recorded restrictions are not model inputs, so where they bar ADUs the estimate overstates.", "str_deed")],
      ordinance_required: [row(id, "adu_by_right", "option", "One ADU per single-family detached home: the ADU run's eligible lots."),
        nm("reasonable_regulation", "adu_by_right", "over", "'Subject to reasonable regulation': local rules within that limit are not model inputs, so where towns use them the estimate overstates.", "reasonable_regulation")],
      ministerial_deadline: clock
        ? [row(id, "permit_shot_clocks", "option", "14-day decision deadline: --approval-clock pa_sb1346 (E-080), reported separately."),
          nm("no_hearing", "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("Ministerial review with no hearing", "ADU")),
          row("deemed_approval", "permit_shot_clocks", "option", "14-day deemed approval: the approval clock's own increment (--approval-clock pa_sb1346), reported separately."),
          nm("review_fee", "impact_fees", "over", "A fee to reimburse review costs is allowed: fees above typical levels are not priced, so where towns set them high the estimate overstates.", "fees"),
          nm("no_permit_renewals", "permit_shot_clocks", "unknown", "No permit renewals: not a model input; its effect on approvals is not estimated.")]
        : [nm(id, "permit_shot_clocks", "under", "A deadline other than the modeled clause's has no approval-clock variant: the homes it adds are not counted."),
          nm("no_hearing", "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("Ministerial review with no hearing", "ADU")),
          nm("deemed_approval", "permit_shot_clocks", "under", "A deemed approval on a deadline other than the modeled clause's is not modeled: the homes it adds are not counted."),
          nm("review_fee", "impact_fees", "over", "A fee to reimburse review costs is allowed: fees above typical levels are not priced, so where towns set them high the estimate overstates.", "fees"),
          nm("no_permit_renewals", "permit_shot_clocks", "unknown", "No permit renewals: not a model input; its effect on approvals is not estimated.")],
      written_denial: [nm(id, "permit_shot_clocks", "unknown", "Written reasons for denial are not a model input; their effect on approvals is not estimated.")],
      attached_or_detached: [row(id, "adu_by_right", "option", "Attached and detached units: headlined on all ADU types.")],
      minimum_floor_area: [sizeOk ? row(id, "adu_by_right", "default", "The 600 sq ft benchmark unit fits the minimum-size cap.") : nm(id, "adu_by_right", "over", "The size limits exclude the 600 sq ft benchmark unit.", "design_size")],
      maximum_floor_area: [sizeOk ? row(id, "adu_by_right", "default", "The 600 sq ft benchmark unit fits the maximum-size floor.") : nm(id, "adu_by_right", "over", "The size limits exclude the 600 sq ft benchmark unit.", "design_size"),
        nm("half_house_cap", "adu_by_right", "over", "The half-the-house cap is not applied (house sizes are not in the model): on small houses the estimate overstates.", "design_size")],
      height: [nm(id, "adu_by_right", "over", "A town may still set a height limit within the floor: height limits are not a model input, so where they bind the estimate overstates.", "design_size")],
      setbacks: [nm(id, "adu_by_right", "over", "A town may still require a setback of up to four feet: setbacks are not a model input (lots are counted from parcel data), so where they bind the estimate overstates.", "design_size")],
      passageway: [nm(id, "adu_by_right", "over", "Passageways required by the building or fire code stay: not a model input, so where they bind the estimate overstates.", "design_size")],
      nonconformity_sprinklers: [nm(id, "adu_by_right", "under", "Sprinkler and nonconformity costs the bill removes are not taken off the ADU cost: the estimate understates.")],
      utility_fee_relief: [nm(id, "impact_fees", "under", "Connection-fee relief for ADUs is not a model input; the ADU cost is all-in with typical fees, so the relief is not credited.")],
      owner_occupancy_ban: [row(id, "adu_by_right", "default", "The run assumes no owner-occupancy rule, as the bill requires.")],
      rental_and_conveyance: [row(id, "adu_by_right", "default", "Rental allowed: the ADU is valued on rent.")],
      no_added_parking: [row(id, "parking_minimums", "default", "The ADU benchmark prices no added parking, as the bill requires.")],
      conformity: [row(id, "adu_by_right", "structural", "The ADU does not count against density: eligibility is by lot, not density.")],
      adoption_default: [row(id, "adu_by_right", "default", "Towns that have not adopted rules by the date review under the section, and non-complying rules are void: the run applies the permission everywhere, as the default makes it apply.")],
      mpc_reach: [row(id, "adu_by_right", "option", "An MPC amendment: the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (D-093): --exclude-places.")],
    };
    return m[id] ?? [nm(id, "adu_by_right", "unknown", "No mapping recorded.")];
  }
  if (kind === "adu") {  // New Hampshire
    const both = s.include_no_added_parking && s.include_owner_occupancy_ban;
    const m: Record<string, LeverRow[]> = {
      no_added_parking: [both ? row(id, "parking_minimums", "structural", "New Hampshire's ADU run reports the benchmark beyond current law, which removes towns' option to require one added space (nh_adu_parking_required_share, D-052).")
        : nm(id, "parking_minimums", "over", "The run removes both current-law options (parking and owner occupancy); with only one closed it overstates.", "parking")],
      owner_occupancy_ban: [both ? row(id, "adu_by_right", "structural", "The ADU run beyond current law removes towns' option to require owner occupancy (nh_adu_owner_occupancy_share, D-052).")
        : nm(id, "adu_by_right", "over", "The run removes both current-law options (parking and owner occupancy); with only one closed it overstates.", "owner_occupancy")],
      local_limits: [nm(id, "impact_fees", "under", "Limits on impact fees and recorded covenants are not model inputs; the ADU cost is all-in, so lower fees are not credited.")],
      adu_types: [row(id, "adu_by_right", "option", "Attached and detached ADUs and conversions (RSA 674:71-72): the run is headlined on all ADU types (--adu-headline all_types, D-175).")],
      nh_reach: [row(id, "adu_by_right", "structural", "The planning and zoning title reaches every municipality: no place is excluded from the run.")],
    };
    return m[id] ?? [nm(id, "adu_by_right", "unknown", "No mapping recorded.")];
  }
  // Missing middle (Pennsylvania and New Hampshire).
  const m: Record<string, LeverRow[]> = {
    definitions: [row(id, "missing_middle", "structural", "Building types counted by the missing-middle run.")],
    shared_definitions: [row(id, "missing_middle", "structural", "The dwelling-unit definition shared with the ADU starter bill (one definition in the act's definitions section): the homes the run counts.")],
    by_right_use: [row(id, "missing_middle", "set", `Up to ${s.max_units} homes per building where single-family homes are allowed: --set middle_max_units=${s.max_units}.`),
      nm("objective_standards", "missing_middle", "over", "Objective standards are required but are not model inputs: local standards that stay in force are not priced, so where they bind the estimate overstates.", "design_size"),
      nm("parity_with_single_family", "missing_middle", "over", "Rules no stricter than for single-family homes: local rules are not model inputs, so where towns keep rules the parity test allows the estimate overstates.", "design_size")],
    planning_agency_review: [nm(id, "infrastructure_funds", "over", "Planning-agency review may require infrastructure improvements as a condition: not a model input, so where it applies the estimate overstates.", "utility")],
    proof_of_concurrency: [nm(id, "infrastructure_funds", "over", "Proof of infrastructure capacity before a permit: not a model input, so where capacity is short the estimate overstates.", "utility")],
    // D-428: in Pennsylvania the official HB 2185 run applies section 602(d)'s tiers by whole municipality (--reach-population
    // hb2185, freeze-5); a draft that carries them is run with that setting. New Hampshire has no such setting.
    population_thresholds: state === "PA"
      ? [row(id, "missing_middle", "option", "Section 602(d)'s population and density tiers, applied by whole municipality from census population and land area, as the official HB 2185 run applies them: --reach-population hb2185."),
        nm("density_test_by_district", "missing_middle", "under", "The density test names a zoning district, but the run reads density over the whole municipality, so a district denser than its municipality is not seen and the estimate there reads low; whether it is a district or a municipal test is a question for counsel.")]
      : [nm(id, "missing_middle", "over", "Population and density thresholds need town-level inputs the model does not have, and the run applies the permission in every municipality: sparse municipalities below the thresholds are overstated.")],
    administrative_approval: [nm(id, "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("Administrative approval of a complying application", "middle-housing")),
      nm("no_hearing", "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("No added meeting, hearing or board approval", "middle-housing"))],
    decision_deadline: [nm(id, "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("The decision deadline", "middle-housing")),
      nm("written_deficiency_list", "permit_shot_clocks", "unknown", "A written list of deficiencies on denial: not a model input; its effect is not estimated."),
      nm("deemed_approval", "permit_shot_clocks", PROCEDURE_BIAS(), PROCEDURE_TEXT("Deemed approval after the deadline", "middle-housing"))],
    permitting_parity: [nm(id, "missing_middle", "over", "Permitting and licensing no stricter than for a single-family home: local permitting rules are not model inputs, so where towns keep rules the parity test allows the estimate overstates.", "design_size")],
    reasonable_accommodations: [nm(id, "missing_middle", "over", "Reasonable accommodations: not a model input; local rules that stay in force are not priced, so where they bind the estimate overstates.", "design_size")],
    prohibited_exactions: [nm(id, "impact_fees", "under", "Limits on park land, park fees, transportation studies and impact fees are not model inputs; lower exactions are not credited, so the estimate understates.")],
    construction: [row(id, "missing_middle", "default", "Generally applicable sewer and water, building-code, storm-water and historic-preservation rules stay in force, as the run assumes.")],
    mpc_reach: [row(id, "missing_middle", "option", "An MPC amendment: the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (D-093): --exclude-places.")],
    nh_reach: [row(id, "missing_middle", "structural", "The planning and zoning title reaches every municipality: no place is excluded from the run.")],
  };
  for (let n = 1; n <= 5; n += 1) m[`prohibited_regulations_item_${n}`] = [nm(`prohibited_regulations_item_${n}`, "missing_middle", "over", "A limit on local rules (parity, physical preclusion, conversion, minimum unit size): local rules are not model inputs, so where towns keep rules the limit does not reach the estimate overstates.", "design_size")];
  m["prohibited_regulations_item_6"] = [row("prohibited_regulations_item_6", "missing_middle", "default", "The run assumes no owner-residency rule, as the bill requires.")];
  m["prohibited_regulations_item_7"] = [row("prohibited_regulations_item_7", "parking_minimums", "option", "No parking minimums for these buildings: --middle-parking market.")];
  if (id === "prohibited_regulations") return SPLITS["missing_middle"]!["prohibited_regulations"]!(s).flatMap((x) => m[x]!);
  return m[id] ?? [nm(id, "missing_middle", "unknown", "No mapping recorded.")];
}

/** Row of a provision a setting turns off, or a source part not carried: the bias of leaving it out. */
function omittedRow(state: string, kind: string, id: string, setting: string | null): LeverRow {
  const off = { included: false as const, ...(setting ? { setting } : {}) };
  const m: Record<string, LeverRow> = {
    // ADU (Pennsylvania)
    utility_fee_relief: nm(id, "infrastructure_funds", "over", "Left out: towns may treat the ADU as a new connection; hookup charges are not model inputs, so the estimate overstates.", "utility"),
    owner_occupancy_ban: nm(id, "adu_by_right", "over", "Left out: towns may keep owner-occupancy rules, which are not a model input, so the estimate overstates.", "owner_occupancy"),
    no_added_parking: nm(id, "parking_minimums", "over", "Left out: towns may require an added space; the ADU benchmark prices none, so the estimate overstates.", "parking"),
    not_carried_l: row(id, "adu_by_right", "structural", "MPC section 603(l) as in force (no-impact home-based businesses), reprinted by SB 1346; unchanged by the bill."),
    adoption_default: nm(id, "adu_by_right", "over", "Left out: no adoption default or conflict rule, so a town that never adopts an ordinance leaves the permission unapplied; the run applies it everywhere at once, so the estimate overstates.", "non_adoption"),
    // Missing middle
    planning_agency_review: row(id, "infrastructure_funds", "default", "Left out: the bill has no planning-agency review, as the run assumes."),
    proof_of_concurrency: row(id, "infrastructure_funds", "default", "Left out: the bill has no proof-of-concurrency step, as the run assumes."),
    // D-428: this draft's own run has no population tiers; in Pennsylvania the official HB 2185 run has them, so this draft is
    // paired with the stored statewide what-if run, not the official one.
    population_thresholds: state === "PA"
      ? row(id, "missing_middle", "default", "Left out: the permission applies wherever single-family homes are allowed, as this draft's own run applies it (no population tiers). The official HB 2185 run applies section 602(d)'s tiers instead (--reach-population hb2185), so this draft's estimate is the statewide what-if run's, not the official run's.")
      : row(id, "missing_middle", "default", "Left out: the permission applies wherever single-family homes are allowed, as the run applies it."),
    permitting_parity: nm(id, "missing_middle", "over", "Left out: towns may keep stricter permitting for these buildings; not a model input, so the estimate overstates.", "design_size"),
    reasonable_accommodations: nm(id, "missing_middle", "over", "Left out: no duty of reasonable accommodation; local rules are not model inputs, so the estimate overstates.", "design_size"),
    administrative_approval: nm(id, "permit_shot_clocks", "over", "Left out: towns may keep a hearing or board approval for these buildings; the missing-middle rate carries its reference places' by-right approval, so the estimate overstates.", "review_type"),
    prohibited_exactions: nm(id, "impact_fees", "over", "Left out: towns may require park land, park fees, studies or impact fees; fees above typical levels are not priced, so the estimate overstates.", "fees"),
    construction: nm(id, "missing_middle", "unknown", "Left out: the bill no longer says generally applicable sewer and water, building-code, storm-water and historic-preservation rules stay in force; whether a town may still apply them is a question for counsel, and its effect is not estimated."),
    prohibited_regulations_item_6: nm(id, "missing_middle", "over", "Left out: towns may require the owner to live on the property; not a model input, so the estimate overstates.", "owner_occupancy"),
    prohibited_regulations_item_7: row(id, "parking_minimums", "default", "Left out: towns may keep parking minimums; the run keeps the model's default middle-housing parking (no --middle-parking market)."),
    // ADU (New Hampshire): items of Montana's list not carried
    local_limits_item_b: nm(id, "adu_by_right", "over", "Left out (design matching): local design rules are not model inputs, so the estimate overstates.", "design_size"),
    local_limits_item_c: nm(id, "adu_by_right", "over", "Left out (owner occupancy, in this list): towns' owner-occupancy rules are not a model input, so the estimate overstates.", "owner_occupancy"),
    local_limits_item_d: nm(id, "adu_by_right", "over", "Left out (relationship of the occupants): an occupancy rule, not a model input, so the estimate overstates.", "owner_occupancy"),
    local_limits_item_f: nm(id, "impact_fees", "over", "Left out (street improvements): an exaction above typical costs is not priced, so the estimate overstates.", "fees"),
    local_limits_item_g: nm(id, "adu_by_right", "over", "Left out (height, setback, lot size and coverage parity): local rules are not model inputs, so the estimate overstates.", "design_size"),
    local_limits_item_h: nm(id, "adu_by_right", "over", "Left out (other development standards): local rules are not model inputs, so the estimate overstates.", "design_size"),
    local_limits_item_a: nm(id, "parking_minimums", "over", "Left out (parking): towns may require an added space; the ADU benchmark prices none, so the estimate overstates.", "parking"),
    local_limits_item_e: nm(id, "impact_fees", "over", "Left out (impact fees): fees above typical levels are not priced, so the estimate overstates.", "fees"),
    local_limits_item_i: nm(id, "adu_by_right", "over", "Left out (covenants): recorded restrictions are not model inputs, so the estimate overstates.", "str_deed"),
  };
  const r = m[id] ?? nm(id, kind === "adu" ? "adu_by_right" : "missing_middle", "unknown", "Left out; no mapping recorded.");
  return { ...r, ...off };
}

/** Rows of a bill: each carried provision (split into its items), each provision or part left out, and the
 *  structural rows (reach; the commercial building code for three or more homes). */
export function leverRows(state: string, kind: string, carriedIds: string[], omitted: { provision: string; setting: string | null }[], s: Record<string, any>): LeverRow[] {
  const out = carriedIds.flatMap((id) => carried(state, kind, id, s));
  for (const o of omitted) out.push(omittedRow(state, kind, o.provision, o.setting));
  // D-228: the bias comes from the model's own limits (model-limits.json, kept equal to Model and Assumptions limit 3 by a test).
  if (kind === "missing_middle" && s.max_units >= 3) out.push(nm("building_code_threshold", "missing_middle", limitBias("missing_middle", "3"), "Buildings of three or more homes fall under the commercial building code, not the residential code; the bill does not change that, and the model's middle-housing cost is one benchmark with no separate cost step for them (Model and Assumptions, limit three), so the direction of the bias is not known."));
  return out;
}

/** §4e gaps of a lever-settings document against its bill (empty = complete). */
export function leverGaps(kind: string, carriedIds: string[], omitted: { provision: string; effect?: string }[], s: Record<string, any>, rows: { id: string; mapping: string; bias?: string; category?: string; lever?: string; included?: false }[]): string[] {
  const have = new Set(rows.map((r) => r.id));
  const want = [...carriedIds.flatMap((id) => SPLITS[kind]?.[id]?.(s) ?? [id]), ...omitted.map((o) => o.provision)];
  const errs = want.filter((id) => !have.has(id)).map((id) => `${id} has no lever row`);
  // D-274: leaving out a procedural step that expands the permission keeps the towns' own review, which the model's
  // rates do not carry: its row is not modeled, with a loophole category (and so that category's bias).
  for (const o of omitted.filter((x) => x.effect === "expands")) {
    const r = rows.find((x) => x.id === o.provision && x.included === false);
    if (r && r.lever === "permit_shot_clocks" && (r.mapping !== "not_modeled" || !r.category)) errs.push(`${o.provision}: a procedural step left out must be not modeled with a loophole category`);
  }
  for (const r of rows) {
    const cat = r.category ? CATEGORY_BIAS[r.category] : undefined;
    if (r.category && r.mapping === "not_modeled" && cat && r.bias !== cat) errs.push(`${r.id}: bias ${r.bias}, but loophole category ${r.category} gives ${cat}`);
    if (r.mapping === "not_modeled" && /no mapping recorded/i.test((r as any).reason ?? "")) errs.push(`${r.id}: no mapping recorded`);
  }
  return errs;
}
