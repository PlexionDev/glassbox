/**
 * Bottleneck and "what would change it" (LENSES-MOTOR-BUILD.md §3, step V4).
 *
 * What:   findBottleneck() names, for one result, the lens that holds the project back: the earliest red lens in the
 *         sequence Rules → Site → Market → Money → Builder, or, when several are red, the most severe. Severity is
 *         the largest share of the result's homes behind a red check in that lens (a result-level red check covers
 *         the whole result, 1; a county roll-up covers its red share), ties going to the earlier lens. No red lens: no
 *         bottleneck, said plainly. whatWouldChange() lists the lever-library entries whose mechanisms address the
 *         bottleneck lens (changes.json), by name, never ranked, each with its effect from a paired model run already
 *         published (homes added against current law at the result's own geography), or "no paired run".
 * Why:    §3: name the bottleneck and show options and their effects; never recommend.
 * Inputs: a lens result (lenses.ts), the lever library's entries, the paired-run map, and the run documents that
 *         carry the paired blocks. Output: plain JSON; no model number is changed.
 */

import type { Block, LensResult, Result } from "./lenses.ts";

type Doc = Record<string, any>;
export interface Lever { id: string; name: string; status: string; mechanisms: string[] }
export interface ChangesMap {
  review: string;
  lens_mechanisms: Record<string, { mechanisms: string[]; basis: string }>;
  paired_runs: Record<string, { block: string; evidence: string }>;
}
export interface Range { p10: number; p50: number; p90: number }
export interface Effect { run: string; block: string; label: string; geography: string; homes: Range | null; pointer: string; note?: string }
export interface Option { lever: string; name: string; status: string; mechanisms: string[]; effect: Effect | null; effect_note: string }
export interface Bottleneck {
  lens: string | null; name: string | null; severity: number | null; red_lenses: { id: string; severity: number }[];
  reason: string; strip: string; sentence: string; options: Option[]; options_basis: string;
}

export const LENS_SEQUENCE = ["rules", "site", "market", "money", "builder"];
const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const range = (r: any): Range | null => (num(r?.p10) !== null && num(r?.p50) !== null && num(r?.p90) !== null ? { p10: r.p10, p50: r.p50, p90: r.p90 } : null);

/** Share of the result's homes behind the lens's red checks (1 for a result-level or single-county red check). */
export function severity(l: LensResult): number {
  return l.checks.filter((e) => e.view === "colored" && e.color === "red").reduce((m, e) => Math.max(m, e.rollup ? e.rollup.shares.red : 1), 0);
}

const STATUS_WORD: Record<string, string> = { green: "green", yellow: "yellow", red: "red", interim: "interim, uncolored", no_input: "no input", not_assessed: "not assessed" };
/** The compact five-lens strip: each lens and its status, in sequence. */
export function strip(r: Result): string {
  return r.lenses.map((l) => `${l.name} ${STATUS_WORD[l.status] ?? l.status}${l.basis === "full" || l.status === "interim" ? "" : ` (${l.basis})`}${l.fragile?.length ? " (fragile)" : ""}`).join(" · ");
}

export function findBottleneck(r: Result): Omit<Bottleneck, "options" | "options_basis"> {
  const red = r.lenses.filter((l) => l.status === "red").map((l) => ({ id: l.id, name: l.name, severity: +severity(l).toFixed(3), lens: l }));
  if (!red.length) {
    const interim = r.lenses.filter((l) => l.status === "interim").map((l) => l.name);
    const tail = interim.length ? ` ${interim.join(" and ")} ${interim.length > 1 ? "are" : "is"} on interim basis and not colored, so a bottleneck there cannot be named yet.` : "";
    return { lens: null, name: null, severity: null, red_lenses: [], reason: "no lens is red", strip: strip(r), sentence: `No lens is red: no bottleneck.${tail}` };
  }
  // Earliest red lens; when several are red, the most severe (ties to the earlier lens, red is already in sequence order).
  const b = red.reduce((best, x) => (x.severity > best.severity + 1e-12 ? x : best), red[0]!);
  const first = b.lens.checks.find((e) => e.view === "colored" && e.color === "red")!;
  const why = red.length > 1 ? ` (${red.length} lenses are red; this one holds the largest share of homes behind a red check, ties to the earlier lens)` : "";
  return { lens: b.id, name: b.name, severity: b.severity, red_lenses: red.map((x) => ({ id: x.id, severity: x.severity })), reason: first.reason,
    strip: strip(r), sentence: `Bottleneck: ${b.name}. ${first.reason.replace(/\.(\s*\()/g, "$1").replace(/\.$/, "")}${why}.` };
}

/** Homes a paired block adds at a geography (state, county or district), with the pointer read. */
export function pairedEffect(run: Doc, runKey: string, block: Block, geo: Result["geography"]): Effect {
  const base = { run: runKey, block: block.block, label: block.label, geography: geo.level };
  const isScenario = !block.block.endsWith("_scenario");
  const data = isScenario ? (run["scenarios"] as Doc[] | undefined)?.find((s) => s.scenario === block.block) : run[block.block];
  const bPtr = isScenario ? `/scenarios/${(run["scenarios"] as Doc[] | undefined)?.findIndex((s) => s.scenario === block.block)}` : `/${block.block}`;
  if (geo.level === "state") {
    const own = range(data?.increment_vs_baseline?.five_year_total);
    if (own) return { ...base, homes: own, pointer: `${bPtr}/increment_vs_baseline/five_year_total` };
    const prog = range(data?.homes_added_by_programme?.increment_vs_baseline?.five_year_total);
    return { ...base, homes: prog, pointer: `${bPtr}/homes_added_by_programme/increment_vs_baseline/five_year_total`, ...(prog ? { note: "homes the programme grant adds" } : {}) };
  }
  if (geo.level === "county") {
    const i = ((data?.counties as Doc[] | undefined) ?? []).findIndex((c) => String(c.geoid) === geo.id);
    return { ...base, homes: i >= 0 ? range(data.counties[i].five_year_total) : null, pointer: i >= 0 ? `${bPtr}/counties/${i}/five_year_total` : "" };
  }
  const dkey = block.block === "adu_all_types_scenario" ? "adu_all_types" : block.block;
  const list = (run["district_increments"]?.[geo.chamber!] as Doc[] | undefined) ?? [];
  const i = list.findIndex((d) => String(d.district) === geo.id);
  const h = i >= 0 ? list[i]!.homes_added_five_year?.[dkey] : undefined;
  return { ...base, homes: h?.reached === false ? { p10: 0, p50: 0, p90: 0 } : range(h?.homes_added_five_year), pointer: i >= 0 ? `/district_increments/${geo.chamber}/${i}/homes_added_five_year/${dkey}` : "",
    ...(h?.reached === false ? { note: "the lever's run does not reach this district" } : {}) };
}

/**
 * Options for the bottleneck lens: every lever whose mechanisms address it, in library order (alphabetical by id),
 * each with its paired-run effect where one is published for the state. `paired` maps a block key to the block and
 * run document that carry it (from results.json).
 */
export function whatWouldChange(lens: string | null, r: Result, levers: Lever[], map: ChangesMap,
  paired: Map<string, { block: Block; run: Doc }>): { options: Option[]; options_basis: string } {
  if (!lens) return { options: [], options_basis: "no bottleneck" };
  const mech = map.lens_mechanisms[lens];
  if (!mech) throw new Error(`changes.json: no mechanisms for lens ${lens}`);
  const options = levers.filter((l) => l.mechanisms.some((m) => mech.mechanisms.includes(m))).map((l): Option => {
    const pr = map.paired_runs[l.id];
    const p = pr ? paired.get(pr.block) : undefined;
    if (!pr || !p) return { lever: l.id, name: l.name, status: l.status, mechanisms: l.mechanisms, effect: null, effect_note: pr ? "no paired run for this state" : "no paired run" };
    if (r.id === p.block.id || r.id.startsWith(`${p.block.id}.`))
      return { lever: l.id, name: l.name, status: l.status, mechanisms: l.mechanisms, effect: null, effect_note: "this is the result under review" };
    return { lever: l.id, name: l.name, status: l.status, mechanisms: l.mechanisms, effect: pairedEffect(p.run, p.block.run, p.block, r.geography),
      effect_note: "its own paired run against current law, not added to this result" };
  });
  return { options, options_basis: `${mech.basis} Mapping ${map.review}.` };
}

/** Bottleneck and options for one result. */
export function reviewBottleneck(r: Result, levers: Lever[], map: ChangesMap, paired: Map<string, { block: Block; run: Doc }>): Bottleneck {
  const b = findBottleneck(r);
  const w = whatWouldChange(b.lens, r, levers, map, paired);
  const withRuns = w.options.filter((o) => o.effect?.homes);
  const opt = b.lens ? ` ${w.options.length} lever${w.options.length === 1 ? "" : "s"} in the library address ${b.name}; ${withRuns.length} ${withRuns.length === 1 ? "has" : "have"} a paired model run.` : "";
  return { ...b, sentence: b.sentence + opt, ...w };
}
