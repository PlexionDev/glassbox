/**
 * P3 dated rules register lookup (docs/MODEL-V2-SPEC.md §P3; D-248): "what was in force here on this date?"
 *
 * What:   Reads validation/rules_register.json (built by pipeline/rules_register.py from official sources) and answers,
 *         for a jurisdiction (a state FIPS; federal rules apply everywhere) and a date, which rules were in force, which
 *         rules' dates are not determined (unknown on that date), and the county loan limits for a year. Pure functions.
 * Rules:  a rule is in force on date d when effective_date <= d and (no end_date or d <= end_date). A rule with no
 *         effective date but a known_in_force_on date is known in force only from that date on; before it, it is
 *         reported as unknown, never assumed. "Not sourced" rules are always reported as unknown for their topic, and
 *         linked items as links. A loan-limit year missing from the register throws: the caller must not guess.
 * Use:    the shelved choice layer's loaders (turbo/src/t1-inputs.ts) record the rules in force at each origin; no
 *         production number reads it (D-248: the model's current thresholds are compared with it in model_thresholds).
 */

export interface RuleCitation { source: string; section: string; anchor: string; url: string; retrieved: string; sha256: string; archive_path: string }
export interface Rule {
  id: string; topic: string; what: string; jurisdiction: { level: string; code: string };
  effective_date: string | null; end_date: string | null; known_in_force_on?: string;
  status: "sourced" | "partly sourced" | "not sourced" | "linked";
  value: unknown; sources: RuleCitation[]; model_steps: string[]; links?: string[]; notes?: string; earlier_history?: string;
}
export interface LimitTable { year: number; source: string; counties: number; baseline: number[]; above_baseline: Record<string, number[]>; codes_absent: string[] }
export interface LimitProgram { county_codes: string[]; tables: LimitTable[] }
export interface RulesRegister { rules: Rule[]; loan_limits: { fhfa: LimitProgram; fha: LimitProgram }; not_sourced: string[] }

/** States whose own (state-level) rules the register covers; elsewhere state rules are reported as out of scope. */
export const STATES_COVERED = ["42", "33"];

const ISO = /^\d{4}-\d{2}-\d{2}$/;

export function appliesTo(r: Rule, jurisdiction: string): boolean {
  return r.jurisdiction.code === "US" || r.jurisdiction.code === jurisdiction;
}

/** Rules in force on `date` for `jurisdiction` (a state FIPS or "US"), and those whose standing on that date is unknown. */
export function rulesInForce(reg: RulesRegister, q: { jurisdiction: string; date: string; topic?: string }): { inForce: Rule[]; unknown: { rule: Rule; why: string }[]; links: Rule[] } {
  if (!ISO.test(q.date)) throw new Error(`date must be YYYY-MM-DD (got ${q.date})`);
  if (!/^(\d{2}|US)$/.test(q.jurisdiction)) throw new Error(`jurisdiction must be a 2-digit state FIPS code or "US" (got ${q.jurisdiction})`);
  const inForce: Rule[] = [], unknown: { rule: Rule; why: string }[] = [], links: Rule[] = [];
  if (q.jurisdiction !== "US" && !STATES_COVERED.includes(q.jurisdiction))
    unknown.push({ rule: { id: `state_rules_${q.jurisdiction}`, topic: "building_code", what: "state building-code rules", jurisdiction: { level: "state", code: q.jurisdiction },
      effective_date: null, end_date: null, status: "not sourced", value: null, sources: [], model_steps: [] }, why: "state not in the register (out of scope)" });
  for (const r of reg.rules) {
    if (!appliesTo(r, q.jurisdiction) || (q.topic && r.topic !== q.topic)) continue;
    if (r.status === "not sourced") { unknown.push({ rule: r, why: "not sourced" }); continue; }
    if (r.status === "linked" && !r.effective_date && !r.sources.length) { links.push(r); continue; }
    if (r.end_date && q.date > r.end_date) continue;
    if (r.effective_date) {
      if (q.date >= r.effective_date) inForce.push(r);
      else if (r.earlier_history) unknown.push({ rule: r, why: `before ${r.effective_date}: earlier history ${r.earlier_history}` });
      continue;
    }
    if (r.known_in_force_on && q.date >= r.known_in_force_on) inForce.push(r);
    else unknown.push({ rule: r, why: r.known_in_force_on ? `start date not determined; known in force from ${r.known_in_force_on}` : "no date" });
  }
  return { inForce, unknown, links };
}

/** The county loan limit for a calendar year and number of units (1-4). Throws when the year is not in the register. */
export function loanLimit(reg: RulesRegister, q: { program: "fhfa" | "fha"; geoid: string; year: number; units: 1 | 2 | 3 | 4 }): number {
  const p = reg.loan_limits[q.program];
  const t = p.tables.find((x) => x.year === q.year);
  if (!t) throw new Error(`${q.program} loan limits for ${q.year} are not in the rules register`);
  if (!(q.units >= 1 && q.units <= 4)) throw new Error("units must be 1-4");
  if (!p.county_codes.includes(q.geoid) || t.codes_absent.includes(q.geoid)) throw new Error(`${q.program} ${q.year}: county ${q.geoid} is not in that year's file`);
  return (t.above_baseline[q.geoid] ?? t.baseline)[q.units - 1]!;
}

/** The register's rule ids in force that bear on a building of `units` homes at a date: the state's code rules and code
 *  scope (which code applies is in the scope rule's value), Fair Housing Act accessibility at 4+ units, the financing
 *  definition, and for 1-4 units the residential lending rules (the 3-4 unit self-sufficiency rule from 3 units). */
export function ruleIdsForUnits(reg: RulesRegister, jurisdiction: string, date: string, units: number): string[] {
  const { inForce } = rulesInForce(reg, { jurisdiction, date });
  const want = (r: Rule) => {
    if (r.topic === "building_code" || r.topic === "code_scope") return true;
    if (r.topic === "accessibility") return units >= 4; // the register's accessibility rules are for 4+ unit buildings
    if (r.id === "single_family_vs_multifamily_definition") return true;
    if (r.topic === "lending" || r.topic === "loan_limit") return units <= 4 && (r.id !== "fha_self_sufficiency_3_4" || units >= 3);
    return false;
  };
  return inForce.filter(want).map((r) => r.id).sort();
}
