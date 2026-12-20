/** Link existing outputs to their sources. No model fitting or interpolation between recorded runs. */
import { ECONOMIES, parseAnswers, type Choice, type Economy, type Quant } from "./answers.ts";
import { parseExhibit, triplet, type Exhibit } from "./economicEvidence.ts";
import { FAMILY_OF, LEVER_OF, type EvidenceFile } from "./evidence.ts";
import type { FunnelArea } from "./funnel.ts";
import { decodeFunnelArea } from "./funnelPacked.ts";
import { studyAreas, type LabChecks } from "./labHistory.ts";

export const labFiles = {
  forecasts: "pa/answers.json", comparisons: "current_checks.json", record: "economic_evidence.json",
  research: "evidence.json", lots: "pa/funnel_geo/state/42.json",
} as const;
export const labels = {
  hb2186: "HB 2186 · Accessory homes", sb1346: "SB 1346 · Accessory homes",
  hb2185: "HB 2185 · Missing middle", hb2155: "HB 2155 · Parking requirements",
  middle: "Missing middle", tod: "Transit density",
  fees: "Fee cut from $50,000", fees_documented: "Fee cut from local estimates",
} as const;
export type LabPolicy = keyof typeof labels;
export const options = Object.keys(labels) as LabPolicy[];
export const validPolicy = (id: string | null): id is LabPolicy => !!id && Object.hasOwn(labels, id);
export const labTabs = {
  lab: "Policy stress test", "lab-project": "Project feasibility",
  "lab-history": "Permit history", "lab-reforms": "Reform comparisons",
};
export type LabTab = keyof typeof labTabs;

function requireLab(v: unknown, what: string): asserts v {
  if (!v) throw new Error("Evidence Lab records disagree on " + what);
}
function validRange(q: Quant) {
  return triplet(q).every(n => Number.isSafeInteger(n) && n >= 0) && q.p10 <= q.p50 && q.p50 <= q.p90;
}
const matches = (q: Quant, row: number[]) => row.length === 3 && triplet(q).every((v,i) => v === row[i]);
const resultKey: Record<string, string> = { hb2155: "parking" };
const keyOf = (id: LabPolicy) => resultKey[id] ?? id;
export const release = "f8f9e6babeabb1b4";

export function loadLab(evidence: EvidenceFile, answers: unknown, checksFile: unknown, records: unknown, area: unknown) {
  const pa = parseAnswers(answers);
  const checks = checksFile as LabChecks;
  const exhibit = parseExhibit(records, evidence);
  const lots = decodeFunnelArea<FunnelArea>(area);
  const state = checks.national.states.find(r => r.abbr === "PA");
  const registration = checks.fees.evidence_limit;
  requireLab(state && pa.state_abbr === "PA" && !pa.fixture && checks.fees.model_code_sha256 === release
    && exhibit.model_code_sha256 === release && pa.forecast_years.join() === "2027,2028,2029,2030,2031"
    && checks.national.years.join() === pa.forecast_years.join() && registration.eligible_episodes === 0
    && checks.national.full_quantiles === 204661 && studyAreas(checks), "release");
  requireLab(lots.kind === "state" && lots.id === "42" && new Set(pa.choices.map(c => c.id)).size === options.length
    && pa.choices.length === options.length, "geography");
  const choices = options.map(id => {
    const c = pa.choices.find(row => row.id === id);
    requireLab(c && !c.not_available, id);
    const run = pa.runs[c.run];
    const proposal = checks.national.proposals.find(p => p.bill === id);
    const expected = proposal?.q ?? (state.q as Record<string, number[]>)[keyOf(id)];
    const lever = evidence.effects.levers.find(l => l.id === LEVER_OF[c.mechanism]);
    requireLab(run && run.model_code_sha256 === release && run.run_id === (proposal?.run ?? state.run_id)
      && lever && evidence.effects.grades[lever.grade] && lever.studies.length && c.confidence_inputs.data.reason
      && c.conditions.typical && expected && matches(c.conditions.typical.five_year, expected)
      && matches(c.conditions.typical.baseline_five_year, state.q.baseline), id + " record");
    for (const economy of ECONOMIES) {
      const q = c.conditions[economy];
      const common = pa.choices[0]!.conditions[economy]!;
      requireLab(q && validRange(q.five_year) && validRange(q.baseline_five_year)
        && matches(q.baseline_five_year, triplet(common.baseline_five_year))
        && (!q.same_as_typical || matches(q.five_year, expected)), id + " economy");
      const grid = q.five_year.quantiles;
      if (grid) requireLab(matches(q.five_year, [grid.p10!, grid.p50!, grid.p90!]), id + " percentiles");
    }
    const prior = exhibit.by_family.find(f => f.label === FAMILY_OF[c.mechanism]);
    const trials = exhibit.bills.find(b => b.id === id);
    let fitLots: number | undefined;
    if (id === "hb2186" || id === "sb1346") {
      const geo = lots.bills[id]?.settings.official;
      requireLab(geo && geo.homes_per_lot?.min === 1 && geo.homes_per_lot.max === 1 &&
        validRange(geo.fits.lots) && geo.fits.lots.p50 > 0 &&
        matches(geo.likely_built.homes, expected) && trials && matches(trials.published, expected), "ADU basis");
      fitLots = geo.fits.lots.p50;
    }
    const sensitivity = stressRows(c, exhibit);
    const rate = evidence.outside.reform_rates.find(r => r.choice === id);
    if (rate) requireLab(rate.five_year_p50 === expected[1] && rate.run === c.run, "outside rate");
    return { id, choice: c, run, lever, prior, trials, fitLots, sensitivity, rate };
  });
  const clock = evidence.effects.levers.find(l => l.id === "approval_clock");
  requireLab(clock && clock.grade, "approval deadline");
  const observed = evidence.calibration.locked_adu.actual_over_estimate;
  requireLab(observed != null && observed > 0 && observed < 1, "earlier comparison");
  return { checks, exhibit, choices, registration, state, clock, observedPct: Math.round(100 * observed) };
}
export type LabData = ReturnType<typeof loadLab>;
export type LabRecord = LabData["choices"][number];
export type Stress = {
  label: string; from: string; to: string; low: number; high: number; run?: string; range?: Quant;
};
function stressRows(c: Choice, exhibit: Exhibit): Stress[] {
  const trial = exhibit.bills.find(r => r.id === c.id);
  if (trial) {
    // The standard ADU sensitivity panel is detached only. Use recorded all-type variants instead.
    const rows: Stress[] = [];
    for (const t of trial.one_at_a_time) {
      if (!t.forecast) {
        requireLab(c.id === "sb1346" && t.run_id === null && t.delta === null, "unavailable result");
        continue;
      }
      requireLab(t.run_id && validRange(t.forecast) && trial.published.p50 + t.delta! === t.forecast.p50,
        "alternate run");
      rows.push({ label: t.label, from: t.from, to: t.to, low: trial.published.p50, high: t.forecast.p50,
        run: t.run_id, range: t.forecast });
    }
    return sortBySwing(rows);
  }
  if (!c.sensitivity_measure?.same_as_headline) return [];
  requireLab(c.conditions.typical!.five_year.p50 === c.sensitivity_measure.p50, "sensitivity basis");
  return sortBySwing(c.assumptions.map(row => {
    requireLab([row.result_at_low,row.result_at_high].every(x => Number.isSafeInteger(x) && x >= 0)
      && [row.low_value,row.high_value].every(Number.isFinite), "pinned values");
    const human = (x: number) => x.toLocaleString("en-US", { maximumSignificantDigits: 5 });
    return { label: row.label, from: human(row.low_value), to: human(row.high_value),
      low: row.result_at_low, high: row.result_at_high };
  }));
}
function sortBySwing(rows: Stress[]) {
  return rows.sort((a,b) => Math.abs(b.high-b.low) - Math.abs(a.high-a.low));
}
export function labSelection(search: string) {
  const p = new URLSearchParams(search);
  const id = p.get("policy") ?? p.get("bill");
  const economy = p.get("economy") as Economy;
  return { policy: validPolicy(id) ? id : "hb2186" as const,
    economy: ECONOMIES.includes(economy) ? economy : "typical" as const };
}
export function comparison(record: LabRecord, economy: Economy) {
  const conditions = record.choice.conditions;
  const q = conditions[economy]!;
  const baseline = conditions.typical!.five_year.p50;
  const scale = Math.max(1, ...ECONOMIES.map(id => conditions[id]!.five_year.p90));
  return { q: q.five_year, currentLaw: q.baseline_five_year, scale,
    change: q.five_year.p50 - baseline, deltaPct: baseline ? (q.five_year.p50 / baseline - 1) * 100 : null };
}
