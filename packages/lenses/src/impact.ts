/**
 * Public impact summary (LENSES-MOTOR-BUILD.md §1 "on top, for the legislator", step V5).
 *
 * What:   publicImpact() summarises one state-level result (benchmark scenario, bill or lever) from its run: homes
 *         added against current law (P10/P50/P90, and current law's own five-year homes), where they go (districts
 *         reached in each chamber and the five with the most homes at the median, listed as places, not ranked for
 *         action), public cost per added home where the run itself publishes public money, who benefits, and the
 *         limits the run states for the block plus the lenses' own bases. Every number is a Num: its value, the run it
 *         came from and the JSON Pointer that holds it, so the number validator can re-read it (validateNumbers).
 * Why:    §1: homes, districts, public cost per added home, beneficiaries and the honest limits, all validated numbers.
 * Inputs: the run document of the result, its key in results.json, the block and the lens result (for the bases).
 * Limits: "who benefits", and public cost where the run publishes no public money (a fee cut included), are shown as
 *         "not estimated in this version". A cost only counts as public money when the run labels it so.
 */

import type { Block, Result } from "./lenses.ts";

type Doc = Record<string, any>;
export interface Num { value: number; run: string; pointer: string }
export interface RangeNum { p10: Num; p50: Num; p90: Num }
export interface DistrictPlace { district: string; homes_p50: Num }
export interface Impact {
  id: string; label: string;
  homes_added: RangeNum | null; homes_basis: string;
  /** Paul (2026-11-30): the reason the run publishes no figure for this block (rail stop data missing); homes_added is null. */
  not_available?: string;
  current_law_five_year: RangeNum | null;
  districts: { chamber: "lower" | "upper"; reached: number; of: number; most_homes: DistrictPlace[] }[] | null; districts_note: string;
  public_cost_per_added_home: { range: RangeNum; definition: string } | null; public_cost_note: string;
  beneficiaries: null; beneficiaries_note: string;
  limits: string[];
}

const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
function get(doc: Doc, pointer: string): unknown {
  return pointer.split("/").slice(1).reduce<any>((v, k) => (v == null ? undefined : v[k.replace(/~1/g, "/").replace(/~0/g, "~")]), doc);
}
function rangeAt(doc: Doc, run: string, ptr: string): RangeNum | null {
  const r = get(doc, ptr) as Doc | undefined;
  if (!r || !isNum(r["p10"]) || !isNum(r["p50"]) || !isNum(r["p90"])) return null;
  return { p10: { value: r["p10"], run, pointer: `${ptr}/p10` }, p50: { value: r["p50"], run, pointer: `${ptr}/p50` }, p90: { value: r["p90"], run, pointer: `${ptr}/p90` } };
}

/** The JSON Pointer of a block in its run (benchmark scenarios sit in /scenarios, the others at the top level). */
export function blockPointer(run: Doc, block: string): string | null {
  if (block.endsWith("_scenario")) return block in run ? `/${block}` : null;
  const i = ((run["scenarios"] as Doc[] | undefined) ?? []).findIndex((s) => s.scenario === block);
  return i >= 0 ? `/scenarios/${i}` : null;
}

export const BENEFICIARIES_NOTE = "not estimated in this version";
export const PUBLIC_COST_NOT_ESTIMATED = "not estimated in this version";

export function publicImpact(run: Doc, block: Block, lens: Result): Impact {
  const bp = blockPointer(run, block.block);
  if (!bp) throw new Error(`${block.id}: block ${block.block} not in run`);
  let homes = rangeAt(run, block.run, `${bp}/increment_vs_baseline/five_year_total`);
  let homes_basis = "homes added against current law over five years (P10, P50, P90)";
  if (!homes) {
    homes = rangeAt(run, block.run, `${bp}/homes_added_by_programme/increment_vs_baseline/five_year_total`);
    if (homes) homes_basis = `homes the programme adds against current law over five years (P10, P50, P90); ${String(get(run, `${bp}/headline_basis`) ?? "")}`.replace(/; $/, "");
  }
  const dkey = block.block === "adu_all_types_scenario" ? "adu_all_types" : block.block;
  const di = run["district_increments"] as Doc | undefined;
  const districts = di ? (["lower", "upper"] as const).map((chamber) => {
    const list = (di[chamber] as Doc[] | undefined) ?? [];
    const rows = list.map((d, i) => ({ d, i, h: d?.homes_added_five_year?.[dkey] })).filter((x) => x.h);
    const reached = rows.filter((x) => x.h.reached !== false && isNum(x.h.homes_added_five_year?.p50) && x.h.homes_added_five_year.p50 > 0);
    const most = [...reached].sort((a, b) => b.h.homes_added_five_year.p50 - a.h.homes_added_five_year.p50 || String(a.d.district).localeCompare(String(b.d.district))).slice(0, 5)
      .map((x) => ({ district: String(x.d.district), homes_p50: { value: x.h.homes_added_five_year.p50 as number, run: block.run, pointer: `/district_increments/${chamber}/${x.i}/homes_added_five_year/${dkey}/homes_added_five_year/p50` } }));
    return { chamber, reached: reached.length, of: list.length, most_homes: most, split: rows.length > 0 };
  }).filter((c) => c.of > 0 && c.split).map(({ split: _s, ...c }) => c) : null;
  const pm = get(run, `${bp}/public_money_per_home_induced`) as Doc | undefined;
  const pmRange = pm ? rangeAt(run, block.run, `${bp}/public_money_per_home_induced`) : null;
  const limits = [get(run, `${bp}/limits`), ...(((get(run, `${bp}/notes`) as unknown[]) ?? []))].flatMap((x) => (Array.isArray(x) ? x : [x])).filter((x): x is string => typeof x === "string" && x.length > 0);
  for (const l of lens.lenses) if (l.basis !== "full") limits.push(`${l.name}: ${l.basis}.`);
  const na = get(run, `${bp}/not_available`);
  if (typeof na === "string") { homes = null; homes_basis = na; }
  return {
    id: block.id, label: block.label, homes_added: homes, homes_basis, ...(typeof na === "string" ? { not_available: na } : {}),
    current_law_five_year: rangeAt(run, block.run, "/baseline/five_year_total"),
    districts: typeof na !== "string" && districts && districts.length ? districts : null,
    districts_note: typeof na === "string" ? na : districts && districts.length ? "districts where the median adds at least one home; the five with the most homes are listed as places, not ranked for action" : "the run publishes no district split for this block",
    public_cost_per_added_home: pmRange ? { range: pmRange, definition: String(pm?.["definition"] ?? "") } : null,
    public_cost_note: pmRange ? "public money per home that needs some, as the run publishes it (USD)" : PUBLIC_COST_NOT_ESTIMATED,
    beneficiaries: null, beneficiaries_note: BENEFICIARIES_NOTE,
    limits,
  };
}

/** Every Num in a value, with where it sits. */
export function numbers(x: unknown, at = ""): { at: string; n: Num }[] {
  if (x && typeof x === "object") {
    const o = x as Doc;
    if (isNum(o["value"]) && typeof o["run"] === "string" && typeof o["pointer"] === "string") return [{ at, n: o as Num }];
    return Object.entries(o).flatMap(([k, v]) => numbers(v, `${at}/${k}`));
  }
  return [];
}

/** The number validator: each Num must equal the value at its pointer in its run; returns the problems. */
export function validateNumbers(x: unknown, runs: Record<string, Doc>): string[] {
  return numbers(x).flatMap(({ at, n }) => {
    const doc = runs[n.run];
    if (!doc) return [`${at}: unknown run ${n.run}`];
    const v = get(doc, n.pointer);
    return v === n.value ? [] : [`${at}: ${n.run}${n.pointer} holds ${String(v)}, shown ${n.value}`];
  });
}
