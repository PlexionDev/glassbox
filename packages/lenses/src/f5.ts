/**
 * The freeze-5 lens bundle (F5-FUNNEL-PLAN.md section 3; app/schemas/lenses-*.schema.json; docs/f5-wiring/APP.md).
 *
 * What:   buildF5() computes the Five Lenses for every area the funnel bundle lists (the state, 67 counties, 203 House
 *         and 50 Senate districts, and every municipality) and for every policy and stored setting the app shows:
 *         the four bills, the benchmarks, and each stored lever run of app/public/bundles/pa/levers.json whose
 *         settings belong to the policy's lever family. It returns lenses/index.json and one file per area.
 *         - Every result is the package's own review (reviewLenses) of a stored full run, with Money and Builder on
 *           the pre-declared fallback basis (plan 3.4): their checks that do not need the building-economics layer keep
 *           their own colors, bands and values, but the two lenses read "limited" (FALLBACK_LABEL) and never take a
 *           color (coordinator ruling 1, 2026-11-11); the layer checks are listed as not used, with the reason.
 *         - A rolled-up check (state, district) states the share of homes behind each color and the color rule in
 *           its band (coordinator ruling 2).
 *         - market.five_year_balance is listed as not used with its reason (FIVE_YEAR_REASON); the Market lens takes
 *           its color from its other checks, with its basis limited (MARKET_LABEL).
 *         - The bottleneck sentence names any limited Rules, Money or Builder lens and any of their checks that reads as
 *           a barrier (coordinator review ruling 1).
 *         - Counties and districts carry the bill's statewide Rules checks (the law's terms are the same in every
 *           place); the reach check takes the area's own reach from the funnel bundle where it has one, with its own
 *           words and band, and says why when it differs from the statewide reading (review ruling 2).
 *         - Municipalities (plan 3.3 item 3): each bill at its official setting, the bundle's only setting at
 *           municipal level. Rules takes the municipality's own reach; Site, Market, Money and Builder take the
 *           county's values, marked county_value (coordinator ruling: the room model is validated on counties); where
 *           the bill does not reach the municipality, those four lenses read "does not apply" and show no county value.
 *         - Every check carries its source: the file and JSON Pointers its figure was read from (checked by the
 *           anchor test, tests/f5.test.ts L4). Fragile marks a colored lens whose color changes anywhere within the
 *           register's approved ranges (D-244 rule, applied to the colors shipped here).
 * Why:    Plan section 3.3: store a lens result for every place, computed only from run files, with the register and
 *         thresholds unchanged.
 * Inputs: the stored lever runs (outputs/levers/<id>/run_42.json, or a copy in another folder, checked against the
 *         SHA-256 in levers.json; anchors always name outputs/levers, where app/scripts/lever-grid.ts writes them), the
 *         law outputs (committed copies in validation/lenses/law/), the market stock file, the funnel bundle (area list
 *         and reach). Output: plain JSON values.
 */

import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { loadInputs, PACKAGE_VERSION } from "./inputs.ts";
import { FALLBACK_CHECKS, FALLBACK_LABEL, LAYER_REASON, reviewLenses, type Block, type Entry, type Product, type Result, type Subsidy } from "./lenses.ts";
import type { Check, Color, Register } from "./thresholds.ts";
import { variantRegisters } from "./validate.ts";
import { pack } from "./f5pack.ts";

type Doc = Record<string, any>;
export type PolicyId = "hb2186" | "sb1346" | "hb2185" | "hb2155" | "middle" | "tod" | "fees" | "fees_documented";
export type AreaKind = "state" | "county" | "house" | "senate" | "municipality";
type Family = "adu" | "mm" | "fee" | "tod" | "parking";
type Outcome = Color | "limited";

export const MARKET_LABEL = "limited: does not test homes against households over five years";
export const RULES_LIMITED_LABEL = "limited: the law package has not read this bill's terms";
export const NO_INPUT_LABEL = "its checks have no input in this area";
export const NOT_REACHED_LABEL = "does not apply: the bill does not reach this municipality";
export const NOT_REACHED_REASON = "Does not apply: the bill does not reach this municipality, so no county figure is shown.";
export const COUNTY_LABEL = "county value";
export const FIVE_YEAR_REASON = "The five-year balance check is being rebuilt as a stock-plus-flow measure; until a registered check on fresh counties passes, it does not set the color.";
export const CONTEXT_REASON = "Shown for context; the register gives it no color.";
const contextReason = (shown: string) => (shown ? `Shown for context (${shown}); the register gives it no color.` : CONTEXT_REASON);

export interface PolicyDef { id: PolicyId; label: string; block: string; kind: Block["kind"]; bill?: string; product: string; family: Family; official: string; parking_rule?: Block["parking_rule"] }
/** The policies the app shows (app/schemas/common.schema.json policy_id), each with the block its run carries. */
export function policies(cfg: { states: Record<string, { blocks: Block[] }> }): PolicyDef[] {
  const pa = new Map(cfg.states["42"]!.blocks.map((b) => [b.block + (b.bill ?? ""), b]));
  const bench = (block: string) => pa.get(block)!;
  return [
    { id: "hb2186", label: "HB 2186", block: "adu_all_types_scenario", kind: "bill", bill: "HB 2186", product: "adu", family: "adu", official: "official_hb2186" },
    { id: "sb1346", label: "SB 1346", block: "adu_all_types_scenario", kind: "bill", bill: "SB 1346", product: "adu", family: "adu", official: "official_sb1346" },
    { id: "hb2185", label: "HB 2185", block: "missing_middle_benchmark", kind: "bill", bill: "HB 2185", product: "middle", family: "mm", official: "official_hb2185" },
    // HB 2155 runs as the parking benchmark unchanged (bills/definitions/hb2155.json overlay: section 511 bars every
    // minimum), so it reads the benchmark's own parking rule (results.json).
    { id: "hb2155", label: "HB 2155", block: "parking_benchmark", kind: "scenario", bill: "HB 2155", product: bench("parking_benchmark").product, family: "parking", official: "official_current",
      parking_rule: bench("parking_benchmark").parking_rule },
    { id: "middle", label: "Missing-middle benchmark", block: "missing_middle_benchmark", kind: "scenario", product: bench("missing_middle_benchmark").product, family: "mm", official: "official_current" },
    { id: "tod", label: "Transit-area benchmark", block: "tod_benchmark", kind: "scenario", product: bench("tod_benchmark").product, family: "tod", official: "official_current" },
    { id: "fees", label: "Fee benchmark", block: "fee_benchmark", kind: "scenario", product: bench("fee_benchmark").product, family: "fee", official: "official_current" },
    { id: "fees_documented", label: "Documented-fee companion", block: "fee_companion_documented_fees", kind: "scenario", product: bench("fee_companion_documented_fees").product, family: "fee", official: "official_current" },
  ];
}

/** The lever family a stored run's recorded settings belong to (levers.json runs[*].settings). */
export function familiesOf(settings: Record<string, unknown>): Family[] {
  const out: Family[] = [];
  if ("adu_min_size" in settings) out.push("adu");
  if ("homes_per_lot" in settings) out.push("mm");
  if ("fee_cut" in settings) out.push("fee");
  if ("tod_radius" in settings) out.push("tod");
  return out;
}

/** D-411: the key of a run that holds the all-types ADU block, shown on its detached ADU benchmark (app/lib/levers.ts f5SettingKey). */
export const DETACHED_SUFFIX = "__detached";
const allTypes = (r: Doc) => /--adu-headline all_types\b/.test(String(r["command"] ?? ""));

/**
 * Every (policy, setting key, run id): official, then each stored run of the policy's family in levers.json order. For
 * the ADU bills, each run that holds the all-types block is also shown on its detached ADU benchmark (Kinds of ADU
 * counted: detached only), a result of its own under the key <run>__detached (D-411), the bill's official run included.
 */
export function settingsPlan(levers: Doc, pols: PolicyDef[]): { policy: PolicyDef; key: string; run: string; detached?: boolean }[] {
  const out: { policy: PolicyDef; key: string; run: string; detached?: boolean }[] = [];
  for (const p of pols) {
    out.push({ policy: p, key: "official", run: p.official });
    const runs = Object.entries(levers["runs"] as Record<string, Doc>).filter(([, r]) => familiesOf(r["settings"]).includes(p.family));
    for (const [id] of runs) if (id !== p.official) out.push({ policy: p, key: id, run: id });
    if (p.family === "adu") for (const [id, r] of runs) if (allTypes(r)) out.push({ policy: p, key: `${id}${DETACHED_SUFFIX}`, run: id, detached: true });
  }
  return out;
}

// ---------------------------------------------------------------- text and numbers

/** No en or em dash in any shipped string (APP.md): a range dash reads "to". */
export const nodash = (s: string) => s.replace(/(\d)\s*[–—]\s*(\d)/g, "$1 to $2").replace(/\s*[–—]\s*/g, ", ");
export const r4 = (v: number) => { const x = Math.abs(v) >= 1000 ? Math.round(v) : Number(v.toFixed(4)); return Object.is(x, -0) ? 0 : x; };
/** Percent with one decimal, no sign. */
const pct1 = (v: number) => `${(Math.abs(v) * 100).toFixed(1)}%`;
/**
 * A figure shown in plain words where a bare number would mislead (review minor): flags, and the checks whose value can
 * fall below zero. Every other figure stays a number. Applied to the rounded value, so the anchor test recomputes it.
 */
export function plainValue(id: string, v: number | string | null): number | string | null {
  if (id === "market.long_range" && (v === "true" || v === "false")) return v === "true" ? "likely tips into surplus in the 2030s" : "no likely surplus in the 2030s";
  if (typeof v !== "number" || v >= 0) return v;
  switch (id) {
    case "site.hazard_cost": return `${pct1(v)} of hard cost below the reference (no hazard add-on)`;
    case "site.hazard_insurance": return `$${Math.round(-v).toLocaleString("en-US")} a year below the reference insurance`;
    case "builder.value_gap": return `value exceeds cost by ${pct1(v)} of value`;
    case "market.vacancy_gap": return `homes above a healthy vacancy: ${pct1(v)} of homes`;
  }
  return v;
}
const enc = (s: string) => s.replace(/~/g, "~0").replace(/\//g, "~1").replace(/ /g, "%20");

// ---------------------------------------------------------------- sources (file and JSON Pointers)

interface RunCtx { id: string; path: string; run: Doc; idx: Record<string, Map<string, number>>; stockIdx: Map<string, number>; stockPath: string }
const geoIndex = (arr: any[] | undefined) => new Map<string, number>((arr ?? []).map((x, i) => [String(x.geoid), i]));

function blockPtr(run: Doc, block: string): string {
  return block.endsWith("_scenario") ? `/${block}` : `/scenarios/${(run["scenarios"] as Doc[]).findIndex((s) => s.scenario === block)}`;
}
function blockData(run: Doc, block: string): Doc | undefined {
  return block.endsWith("_scenario") ? run[block] : (run["scenarios"] as Doc[] | undefined)?.find((s) => s.scenario === block);
}
function incrementPtr(run: Doc, block: string): string {
  const d = blockData(run, block);
  return `${blockPtr(run, block)}${typeof d?.increment_vs_baseline?.five_year_total?.p50 === "number" ? "" : "/homes_added_by_programme"}/increment_vs_baseline/five_year_total/p50`;
}

/** The pointers a county check reads, for one county (`i`) or every county (`*`). */
function countyPtrs(id: string, c: RunCtx, p: PolicyDef, prod: Product, at: (k: string) => string): string | null {
  const f = c.path, s = c.stockPath;
  switch (id) {
    case "site.lot_fit": return `${f}#/eligible_lots/counties/${at("el")}/lot_room_share/p50 ÷ #/eligible_lots/reference_lot_room/${prod.lot_reference}`;
    case "site.hazard_cost": return `${f}#/hazards/counties/${at("hz")}/${p.product}/cost_multiplier/p50 less one`;
    case "site.hazard_insurance": return `${f}#/hazards/counties/${at("hz")}/${p.product}/extra_insurance_per_home_year/central`;
    case "market.absorption": return `${f}#/demand_absorption/counties/${at("da")}/absorption/p50`;
    case "market.vacancy": return `${f}#/demand_absorption/counties/${at("da")}/available_vacancy`;
    case "market.vacancy_gap": return `${s}#/counties/${at("st")}/gap_a ÷ #/counties/${at("st")}/housing_units`;
    case "market.long_range": return `${f}#/long_range_context/counties/${at("lr")}/${p.block}/likely_tips_into_surplus_2030s`;
    case "money.buyer_affordability": return `${f}#/value_gap/counties/${at("vg")}/affordable_price_new_home_buyer/p50 ÷ #/value_gap/counties/${at("vg")}/market_value_new_home/p50`;
    case "builder.value_gap": return `${f}#/value_gap/counties/${at("vg")}/gap_per_home/p50 ÷ #/value_gap/counties/${at("vg")}/market_value_new_home/p50`;
  }
  return null;
}

/** The source of one check of one result. */
function sourceOf(e: Entry, c: Check, ctx: RunCtx, p: PolicyDef, prod: Product, law: { reach: string; loopholes: string; durability: string }, geo: { level: string; id: string; chamber?: string; dIndex?: number }): string {
  const reg = `packages/lenses/thresholds.yaml (${c.id})`;
  if (e.view === "not_used" || e.view === "not_assessed" || (e.value === null && e.view !== "colored")) return reg;
  const f = ctx.path, run = ctx.run;
  if (c.level === "county") {
    if (geo.level === "county") {
      const at = (k: string) => String((k === "st" ? ctx.stockIdx : ctx.idx[k]!).get(geo.id) ?? "?");
      return countyPtrs(c.id, ctx, p, prod, at) ?? reg;
    }
    const base = countyPtrs(c.id, ctx, p, prod, () => "*") ?? reg;
    const w = geo.level === "state" ? `${f}#${blockPtr(run, p.block)}/counties/*/five_year_total/p50`
      : `${f}#/district_increments/${geo.chamber}/${geo.dIndex}/parts/*/share × #${blockPtr(run, p.block)}/counties/*/five_year_total/p50`;
    return `${base}; homes-weighted by ${w}`;
  }
  const bill = p.bill ? enc(p.bill) : "";
  const lp = (law.loopholes ?? "");
  switch (c.id) {
    case "rules.approval_path": case "rules.decision_deadline": case "rules.parking_loophole": case "site.infrastructure": {
      const cat = { "rules.approval_path": "review_type", "rules.decision_deadline": "decision_deadline", "rules.parking_loophole": "parking", "site.infrastructure": "utility" }[c.id]!;
      const k = (lawDocs.loopholes?.findings?.[p.bill!] as any[] | undefined)?.findIndex((x) => x.category === cat) ?? -1;
      return `${lp}#/findings/${bill}/${k}/status`;
    }
    case "rules.reach": {
      const k = (lawDocs.reach?.results as any[] | undefined)?.findIndex((x) => String(x.target) === p.bill || String(x.target).startsWith(`${p.bill} `)) ?? -1;
      return `${law.reach}#/results/${k}/reach/rows/*/covered (rows naming places)`;
    }
    case "rules.open_loopholes": {
      // the exact estimates summed: open and partly open categories, the last estimate of each category (lenses.ts)
      const findings = (lawDocs.loopholes?.findings?.[p.bill!] as any[] | undefined) ?? [];
      const open = new Set(findings.filter((x) => x.status !== "closed").map((x) => x.category));
      const lib = new Map<string, string>(((lawDocs.loopholes?.library as any[]) ?? []).map((l) => [l.label, l.id]));
      const ests = [...((lawDocs.loopholes?.estimates as any[]) ?? []).map((e, i) => ({ bill: e.bill, cat: e.category, p50: e.p50, src: `${lp}#/estimates/${i}/p50` })),
        ...((lawDocs.durability?.estimates as any[]) ?? []).map((e, i) => ({ bill: e.bill, cat: lib.get(e.label), p50: e.p50, src: `${law.durability}#/estimates/${i}/p50` }))]
        .filter((e) => e.bill === p.bill && e.cat && open.has(e.cat) && typeof e.p50 === "number");
      const last = [...new Map(ests.map((e) => [e.cat, e.src])).values()];
      return `open: ${lp}#/findings/${bill}/*/status; at stake: ${last.length ? last.join(" + ") : "none"}; over ${f}#${incrementPtr(run, p.block)}`;
    }
    case "rules.parking": return p.parking_rule ? `packages/lenses/results.json#/states/42/blocks/${cfgBlockIndex(p.block)}/parking_rule/spaces_required_per_home`
      : `${f}#/scenarios/${(run["scenarios"] as Doc[]).findIndex((s) => s.scenario === "parking_benchmark")}/spaces_required_per_home/p50`;
    case "site.teardown": return `packages/lenses/results.json#/products/${p.product}/replaces_a_home`;
    case "money.loan_type": return `packages/lenses/results.json#/products/${p.product}/homes_per_building`;
    case "builder.code_cost_jump": return `packages/lenses/results.json#/products/${p.product}/residential_code`;
    case "market.substitution": return `${f}#${blockPtr(run, p.block)}/current_law_alone_five_year/p50 ÷ (itself + #${incrementPtr(run, p.block)})`;
    case "market.price_effect": return `${f}#/rent_price_effects/scenarios/${(run["rent_price_effects"]?.scenarios as Doc[]).findIndex((s) => s.scenario === p.block)}/status`;
    case "money.subsidy_layers": return "levers/*.yaml (entries with mechanism M3)";
    case "builder.capacity": return `${f}#${incrementPtr(run, p.block)} ÷ five years ÷ #/baseline/recent_annual_mean`;
  }
  return reg;
}
// set per build: the law documents and results.json blocks the sources point into
let lawDocs: { reach: Doc | null; loopholes: Doc | null; durability: Doc | null } = { reach: null, loopholes: null, durability: null };
let mixedAt = 0.1;
let cfgBlocks: Block[] = [];
const cfgBlockIndex = (block: string) => cfgBlocks.findIndex((b) => b.block === block && !b.bill);

// ---------------------------------------------------------------- one result, assembled

export interface F5Check { lens: string; id: string; label: string; outcome: Color | "not_used"; value: number | string | null; units: string; band: string; source: string; used: boolean; not_used_reason?: string; county_value?: boolean }
export interface F5Strip { lens: string; outcome: Outcome; basis: "full" | "limited" | "county_value"; basis_label?: string; fragile: boolean }
export interface F5Result { strip: F5Strip[]; bottleneck: { lens: string | null; text: string }; checks: F5Check[] }
interface Lens { id: string; name: string; outcome: Outcome; basis: F5Strip["basis"]; label?: string; checks: F5Check[]; severity: number }
type Assembled = Lens[];

const LENS_NAMES: Record<string, string> = { rules: "Rules", site: "Site", market: "Market", money: "Money", builder: "Builder" };
const RANK: Record<Color, number> = { green: 0, yellow: 1, red: 2 };

function reasonOf(e: Entry, c: Check, shown: string): string {
  if (c.id === "market.five_year_balance") return FIVE_YEAR_REASON;
  if (e.view === "not_used") return LAYER_REASON;
  if (e.view === "not_colored") return contextReason(shown);
  if (e.view === "no_input") {
    const d = e.reason.replace(/^no input\s*/, "").replace(/^\((.*)\)$/, "$1").trim();
    return d ? `No input here: ${nodash(d)}.` : "No input here: the run publishes no figure for this check in this area.";
  }
  return LAYER_REASON;
}

function shownOf(v: number | string | null, units: string): string {
  if (v === null) return "";
  if (typeof v === "string") return v;
  return /share/.test(units) ? `${(v * 100).toFixed(1)}% (${units})` : `${v} ${units}`;
}

function toCheck(e: Entry, c: Check, lens: string, source: string, countyValue: boolean): F5Check {
  const colored = e.view === "colored" && !!e.color;
  const layer = e.view === "not_used" || e.view === "not_assessed";
  const value = layer ? null : plainValue(c.id, typeof e.value === "number" ? r4(e.value) : e.value);
  const units = nodash(c.units);
  let band = colored ? nodash(c.bands[e.color!]) : c.rule.kind === "numeric" || c.rule.kind === "categorical" ? nodash(c.bands.green) : "";
  if (colored && e.rollup) band += ` ${rollupText(e.rollup, value !== null)}`;
  const out: F5Check = { lens, id: c.id, label: nodash(c.label), outcome: colored ? e.color! : "not_used", value, units, band, source, used: colored };
  if (!colored) out.not_used_reason = reasonOf(e, c, shownOf(value, units));
  if (countyValue) out.county_value = true;
  return out;
}

/** Whole percents that sum to 100 (largest remainder), from shares that sum to one. */
export function percents(sh: Record<Color, number>): Record<Color, number> {
  const cols: Color[] = ["red", "yellow", "green"];
  const tot = cols.reduce((a, k) => a + sh[k], 0) || 1;
  const raw = cols.map((k) => (100 * sh[k]) / tot);
  const fl = raw.map(Math.floor);
  let left = 100 - fl.reduce((a, b) => a + b, 0);
  const order = raw.map((x, i) => ({ i, r: x - fl[i]! })).sort((a, b) => b.r - a.r || a.i - b.i);
  for (const o of order) { if (left <= 0) break; fl[o.i]! += 1; left--; }
  return { red: fl[0]!, yellow: fl[1]!, green: fl[2]! };
}

export const COLOR_WORD: Record<Color, string> = { red: "a barrier", yellow: "a partial barrier", green: "clear" };
/**
 * Coordinator ruling 2 and the review: a rolled-up check (state, district) states the share of homes behind each color
 * (whole percents summing to 100), the register's mixed marker, and the color rule; the mean sentence only when a value
 * is shown. A district inside one county says so.
 */
export function rollupText(r: { shares: Record<Color, number>; mixed: boolean; counties: number }, hasValue: boolean): string {
  if (r.counties === 1) return "This area lies in one county; the figure and color are that county's.";
  const pc = percents(r.shares);
  const parts = (["red", "yellow", "green"] as Color[]).filter((k) => pc[k] > 0).map((k) => `${pc[k]}% of homes ${COLOR_WORD[k]}`);
  return `Across the counties, homes-weighted: ${parts.join("; ")}.${r.mixed ? ` Mixed: counties that read as a barrier hold ${Math.round(100 * mixedAt)}% of the homes or more.` : ""}${hasValue ? " The figure shown is the homes-weighted mean;" : ""} the color is the one that holds the most homes.`.replace(/\. the color/, ". The color");
}

/** Coordinator ruling 1 (2026-11-11): on the fallback basis Money and Builder never take a color; their checks keep theirs. */
const NEVER_COLORED = new Set(["money", "builder"]);

function lensOf(id: string, checks: { f5: F5Check; share: number }[], basis: F5Strip["basis"], label: string | undefined): Lens {
  const used = checks.filter((x) => x.f5.used);
  let outcome: Outcome = "limited";
  if (used.length && !NEVER_COLORED.has(id)) outcome = used.reduce((w, x) => (RANK[x.f5.outcome as Color] > RANK[w] ? x.f5.outcome as Color : w), "green" as Color);
  let b = basis, l = label;
  if (outcome === "limited" && b === "full") { b = "limited"; l = NO_INPUT_LABEL; }
  // an uncolored lens shows "limited (<label>)", so its label does not repeat the word (review minor); the fallback
  // label is the app's contract and stays as it is
  else if (outcome === "limited" && l && l !== FALLBACK_LABEL && l !== NOT_REACHED_LABEL) l = `${l.replace(/(^|; )limited: /, "$1")}; ${NO_INPUT_LABEL}`;
  const severity = used.filter((x) => x.f5.outcome === "red").reduce((m, x) => Math.max(m, x.share), 0);
  return { id, name: LENS_NAMES[id]!, outcome, basis: b, ...(l ? { label: l } : {}), checks: checks.map((x) => x.f5), severity };
}

const LIMIT_WHY: Record<string, string> = { money: "they do not test whether the building pays", builder: "they do not test whether the building pays" };
/**
 * Bottleneck (D-244 rule on the colors shipped): the earliest red lens, or the most severe of several; no digits.
 * Review ruling 1: when no colored lens is red, the sentence names each limited Rules, Money or Builder lens and any of
 * their checks that reads as a barrier, so "no bottleneck" never hides one.
 */
export function bottleneckOf(lenses: { id: string; name: string; outcome: Outcome; basis?: string; label?: string; severity: number; checks: F5Check[] }[]): { lens: string | null; text: string } {
  const red = lenses.filter((l) => l.outcome === "red");
  if (!red.length) {
    const lim = lenses.filter((l) => ["rules", "money", "builder"].includes(l.id) && (l.outcome === "limited" || l.basis === "limited"));
    if (!lim.length) return { lens: null, text: "No lens reads as a barrier, so there is no bottleneck." };
    const why = [...new Set(lim.map((l) => LIMIT_WHY[l.id] ?? (l.label ?? "").replace(/^limited: /, "")))].filter(Boolean).join("; ");
    const names = lim.map((l) => l.name);
    const nm = names.length === 1 ? names[0]! : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
    const bars = lim.flatMap((l) => l.checks.filter((c) => c.used && c.outcome === "red").map((c) => c.label.replace(/\.$/, "")));
    const tail = bars.length ? `; ${bars.length === 1 ? (names.length === 1 ? "one of its checks reads" : "one of their checks reads") : (names.length === 1 ? "some of its checks read" : "some of their checks read")} as a barrier: ${[...new Set(bars)].join(", ")}.` : ".";
    return { lens: null, text: `No colored lens reads as a barrier. ${nm} ${names.length === 1 ? "is" : "are"} limited (${why}), so a bottleneck there cannot be named${tail}` };
  }
  const b = red.reduce((best, x) => (x.severity > best.severity + 1e-12 ? x : best), red[0]!);
  const first = b.checks.find((c) => c.used && c.outcome === "red")!;
  const why = b === red[0] ? (red.length > 1 ? "the earliest of the lenses that read as a barrier" : "the earliest lens that reads as a barrier") : "the lens with the largest share of homes behind a barrier";
  return { lens: b.id, text: `Bottleneck: ${b.name}, ${why} (${first.label.replace(/\.$/, "")}).` };
}

// ---------------------------------------------------------------- the build

export interface F5Inputs {
  root: string; reg: Register; cfg: { products: Record<string, Product>; states: Record<string, { blocks: Block[] }> }; levers: Doc; runsDir: string; runsRel: string;
  funnelIndex: Doc; funnelArea: (kind: AreaKind, id: string) => Doc; stock: Doc; stockPath: string; subsidies: Subsidy[];
  law: { reach: string; loopholes: string; durability: string };
}
export interface F5Build { index: Doc; files: Map<string, Doc>; record: Doc }

const key = (kind: AreaKind, id: string) => `${kind}/${id}`;

/** Every area's assembled result for one policy and setting, under one register (the base, or a variant for fragility). */
function assembleBlock(inp: F5Inputs, ctx: RunCtx, lawLoaded: Doc, p: PolicyDef, settingKey: string, runSettings: Doc, reg: Register): Map<string, Assembled> {
  const block: Block = { id: `pa.${p.id}`, run: ctx.id, block: p.block, kind: p.kind, label: p.label, product: p.product, ...(p.bill ? { bill: p.bill } : {}), ...(p.parking_rule ? { parking_rule: p.parking_rule } : {}) };
  const prod = inp.cfg.products[p.product]!;
  const results = reviewLenses(ctx.run, lawLoaded as any, reg, block, inp.cfg.products, inp.subsidies, inp.stock, { moneyBuilder: "fallback" });
  const checksById = new Map(reg.lenses.flatMap((l) => l.checks.map((c) => [c.id, c] as const)));
  const lowerIdx = new Map(((ctx.run["district_increments"]?.lower as Doc[]) ?? []).map((d, i) => [String(d.district), i]));
  const upperIdx = new Map(((ctx.run["district_increments"]?.upper as Doc[]) ?? []).map((d, i) => [String(d.district), i]));
  // the funnel bill whose reach applies: the policy's own; ADU settings that exclude the two cities read SB 1346's
  const funnelBill = p.family === "adu" ? (runSettings["adu_reach"] === "excluded" ? "sb1346" : "hb2186") : p.id === "hb2185" ? "hb2185" : null;
  const reachCheck = checksById.get("rules.reach")!;
  // the register's reach categories, for the color only; the area reading has its own words (review ruling 2)
  const REACH: Record<string, string> = { reached: "all reached", uncertain: "some uncertain", partly_reached: "some not reached", not_reached: "some not reached" };
  const AREA_WORD: Record<AreaKind, string> = { state: "the state", county: "this county", house: "this district", senate: "this district", municipality: "this municipality" };
  const reachText = (r: string, kind: AreaKind): { value: string; band: string } => {
    const a = AREA_WORD[kind];
    if (r === "reached") return { value: `${a} is inside the bill's reach`, band: `The bill reaches all of ${a}.` };
    if (r === "partly_reached") return { value: `part of ${a} is outside the bill's reach`, band: `Part of ${a} is outside the bill's reach (homes the bill allows: none there).` };
    if (r === "not_reached") return { value: `${a} is outside the bill's reach`, band: `The bill does not reach ${a} (homes the bill allows: none).` };
    return { value: `whether the bill reaches ${a} is a question for counsel`, band: `Whether the bill reaches part of ${a} is a question for counsel; the funnel shows both readings.` };
  };
  const stateReach = state0().lenses.find((l) => l.id === "rules")!.checks.find((e) => e.id === "rules.reach");

  const out = new Map<string, Assembled>();
  const state = results[0]!;
  function state0() { return results[0]!; }
  const stateRules = state.lenses.find((l) => l.id === "rules")!;
  const share = (e: Entry) => (e.rollup ? e.rollup.shares.red : 1);
  const lensBasis = (id: string, pkgBasis: string, muni: boolean): { basis: F5Strip["basis"]; label?: string } => {
    if (id === "money" || id === "builder") return { basis: "limited", label: FALLBACK_LABEL };
    if (id === "market") return muni ? { basis: "county_value", label: `${COUNTY_LABEL}; ${MARKET_LABEL}` } : { basis: "limited", label: MARKET_LABEL };
    if (id === "site") return muni ? { basis: "county_value", label: COUNTY_LABEL } : { basis: "full" };
    return pkgBasis === "full" ? { basis: "full" } : { basis: "limited", label: RULES_LIMITED_LABEL };
  };
  /** Rules for an area below the state: the bill's statewide checks, with the area's own reach where the funnel has it. */
  const rulesFor = (kind: AreaKind, id: string): { f5: F5Check; share: number }[] => stateRules.checks.filter((e) => e.view !== "not_applicable").map((e) => {
    const c = checksById.get(e.id)!;
    if (e.id === "rules.reach" && funnelBill) {
      const fa = inp.funnelArea(kind, id);
      const r = fa?.["bills"]?.[funnelBill]?.settings?.official?.reach as string | undefined;
      if (r && REACH[r]) {
        const col = (["green", "yellow", "red"] as Color[]).find((x) => (((reachCheck.rule as any)[x] as unknown[]) ?? []).map(String).includes(REACH[r]!))!;
        const t = reachText(r, kind);
        const src = `app/public/bundles/pa/funnel_geo/${kind}/${id}.json#/bills/${funnelBill}/settings/official/reach, where ${r} reads ${t.value}`;
        // one sentence where the area reading differs from the statewide law-row reading, saying why
        const sv = stateReach && typeof stateReach.value === "string" ? stateReach.value : null;
        const differs = sv !== null && sv !== REACH[r];
        const band = t.band + (differs ? ` The statewide reading differs ("${sv}") because the law's reach rows cover every class of local government in the state; this reading is for the places in ${AREA_WORD[kind]}.` : "");
        return { f5: { lens: "rules", id: e.id, label: "Whether the bill reaches this area (funnel reading)", outcome: col, value: t.value, units: "area reach", band, source: src, used: true }, share: 1 };
      }
    }
    const src = `statewide reading: ${sourceOf(e, c, ctx, p, prod, inp.law, { level: "state", id: "42" })}`;
    return { f5: toCheck(e, c, "rules", src, false), share: share(e) };
  });
  const assemble = (r: Result, kind: AreaKind, id: string, geo: { level: string; id: string; chamber?: string; dIndex?: number }): Assembled => r.lenses.map((l) => {
    const checks = l.id === "rules" && kind !== "state" ? rulesFor(kind, id)
      : l.checks.filter((e) => e.view !== "not_applicable").map((e) => ({ f5: toCheck(e, checksById.get(e.id)!, l.id, sourceOf(e, checksById.get(e.id)!, ctx, p, prod, inp.law, geo), false), share: share(e) }));
    const b = lensBasis(l.id, l.basis, false);
    return lensOf(l.id, checks, b.basis, b.label);
  });
  for (const r of results) {
    if (r.geography.level === "state") out.set(key("state", "42"), assemble(r, "state", "42", { level: "state", id: "42" }));
    else if (r.geography.level === "county") out.set(key("county", r.geography.id), assemble(r, "county", r.geography.id, { level: "county", id: r.geography.id }));
    else {
      const kind: AreaKind = r.geography.chamber === "lower" ? "house" : "senate";
      const dIndex = (r.geography.chamber === "lower" ? lowerIdx : upperIdx).get(r.geography.id);
      out.set(key(kind, r.geography.id), assemble(r, kind, r.geography.id, { level: "district", id: r.geography.id, chamber: r.geography.chamber!, dIndex: dIndex! }));
    }
  }
  // municipalities: the bills at their official setting (the funnel's only municipal setting), county values elsewhere
  if (settingKey === "official" && (p.id === "hb2186" || p.id === "sb1346" || p.id === "hb2185")) {
    for (const m of inp.funnelIndex["areas"].municipality as { id: string; county: string }[]) {
      const county = out.get(key("county", m.county));
      if (!county) throw new Error(`${p.id}: no county result for ${m.county} (municipality ${m.id})`);
      const reach = funnelBill ? inp.funnelArea("municipality", m.id)?.["bills"]?.[funnelBill]?.settings?.official?.reach : undefined;
      const lenses = county.map((l) => {
        if (l.id === "rules") return lensOf("rules", rulesFor("municipality", m.id), lensBasis("rules", stateRules.basis, true).basis, lensBasis("rules", stateRules.basis, true).label);
        if (reach === "not_reached") {
          // review ruling 2: no county figure where the bill does not reach; Money and Builder keep the fallback label
          const checks = l.checks.map((c) => ({ f5: { lens: c.lens, id: c.id, label: c.label, outcome: "not_used" as const, value: null, units: c.units, band: "", source: `app/public/bundles/pa/funnel_geo/municipality/${m.id}.json#/bills/${funnelBill}/settings/official/reach`, used: false, not_used_reason: NOT_REACHED_REASON }, share: 0 }));
          const mb = l.id === "money" || l.id === "builder";
          return lensOf(l.id, checks, "limited", mb ? FALLBACK_LABEL : NOT_REACHED_LABEL);
        }
        const b = lensBasis(l.id, "full", true);
        const checks = l.checks.map((c) => ({ f5: { ...c, county_value: true }, share: 1 }));
        // severity of a county value is the county's own (a single place: the whole of it)
        return lensOf(l.id, checks, b.basis, b.label);
      });
      out.set(key("municipality", m.id), lenses);
    }
  }
  return out;
}

/**
 * The block a policy reads in one stored run (D-410). The ADU runs on detached ADUs only (the hearing and design-review
 * settings, and the missing-middle runs that serve the detached ADU setting) carry no all-types ADU block: their ADU
 * result, the one the app shows for that setting, is the detached ADU benchmark, so the lenses review that block.
 */
export function blockFor(p: PolicyDef, run: Doc): PolicyDef {
  if (p.family !== "adu" || p.block !== "adu_all_types_scenario" || run[p.block]) return p;
  if (!blockData(run, "adu_benchmark")) throw new Error(`${p.id}: the run has neither the all-types ADU block nor the detached ADU benchmark`);
  return { ...p, block: "adu_benchmark" };
}

function sha256(p: string): string { return createHash("sha256").update(readFileSync(p)).digest("hex"); }

/** The whole bundle: lenses/index.json and one file per area of the funnel index. */
export function buildF5(inp: F5Inputs, opts: { fragility?: boolean } = {}): F5Build {
  const pols = policies(inp.cfg);
  cfgBlocks = inp.cfg.states["42"]!.blocks;
  mixedAt = inp.reg.rollup.mixed_marker.red_share_at_least;
  const plan = settingsPlan(inp.levers, pols);
  const byRun = new Map<string, typeof plan>();
  for (const x of plan) byRun.set(x.run, [...(byRun.get(x.run) ?? []), x]);
  const variants = opts.fragility === false ? [] : variantRegisters(inp.reg).filter((v) => v.reg);
  const areaResults = new Map<string, Map<PolicyId, Map<string, F5Result>>>();
  const runsUsed: Doc[] = [];
  const stockIdx = geoIndex(inp.stock["counties"]);
  for (const [runId, items] of byRun) {
    const meta = inp.levers["runs"][runId] as Doc;
    const file = join(inp.runsDir, runId, "run_42.json");
    if (!existsSync(file)) throw new Error(`no stored run ${runId} at ${file} (levers.json ${meta["path"]})`);
    const hash = sha256(file);
    if (hash !== meta["sha256"]) throw new Error(`${file}: SHA-256 ${hash} differs from levers.json (${meta["sha256"]})`);
    const loaded = loadInputs({ run: file, lawReach: join(inp.root, inp.law.reach), lawLoopholes: join(inp.root, inp.law.loopholes), lawDurability: join(inp.root, inp.law.durability), root: inp.root });
    const run = loaded.run! as Doc;
    if (run["run_id"] !== meta["run_id"]) throw new Error(`${file}: run id ${run["run_id"]} differs from levers.json`);
    lawDocs = { reach: loaded.law.reach as Doc | null, loopholes: loaded.law.loopholes as Doc | null, durability: loaded.law.durability as Doc | null };
    runsUsed.push({ id: runId, path: `${inp.runsRel}/${runId}/run_42.json`, run_id: meta["run_id"], sha256: hash, command: meta["command"] });
    const ctx: RunCtx = { id: runId, path: `${inp.runsRel}/${runId}/run_42.json`, run,
      idx: { vg: geoIndex(run["value_gap"]?.counties), da: geoIndex(run["demand_absorption"]?.counties), el: geoIndex(run["eligible_lots"]?.counties), hz: geoIndex(run["hazards"]?.counties), lr: geoIndex(run["long_range_context"]?.counties) },
      stockIdx, stockPath: inp.stockPath };
    for (const item of items) {
      const it = { ...item, policy: item.detached ? { ...item.policy, block: "adu_benchmark" } : blockFor(item.policy, run) };
      const base = assembleBlock(inp, ctx, loaded.law, it.policy, it.key, meta["settings"], inp.reg);
      const fragile = new Map<string, Set<string>>();
      for (const v of variants) {
        const alt = assembleBlock(inp, ctx, loaded.law, it.policy, it.key, meta["settings"], v.reg!);
        for (const [k, lenses] of base) {
          const a = alt.get(k)!;
          lenses.forEach((l, i) => { if (l.outcome !== "limited" && a[i]!.outcome !== l.outcome) { if (!fragile.has(k)) fragile.set(k, new Set()); fragile.get(k)!.add(l.id); } });
        }
      }
      for (const [k, lenses] of base) {
        const res: F5Result = {
          strip: lenses.map((l) => ({ lens: l.id, outcome: l.outcome, basis: l.basis, ...(l.label ? { basis_label: l.label } : {}), fragile: !!fragile.get(k)?.has(l.id) })),
          bottleneck: bottleneckOf(lenses), checks: lenses.flatMap((l) => l.checks),
        };
        if (!areaResults.has(k)) areaResults.set(k, new Map());
        const byP = areaResults.get(k)!;
        if (!byP.has(it.policy.id)) byP.set(it.policy.id, new Map());
        byP.get(it.policy.id)!.set(it.key, res);
      }
    }
  }
  // files, in the funnel index's area order; policies in the plan's order, official first
  const order = pols.map((p) => p.id);
  const fi = inp.funnelIndex["areas"];
  const areas: { kind: AreaKind; id: string; name: string }[] = [
    { kind: "state", id: "42", name: String(inp.funnelArea("state", "42")["name"]) },
    ...(fi.county as string[]).map((id) => ({ kind: "county" as const, id, name: String(inp.funnelArea("county", id)["name"]) })),
    ...(fi.house as string[]).map((id) => ({ kind: "house" as const, id, name: String(inp.funnelArea("house", id)["name"]) })),
    ...(fi.senate as string[]).map((id) => ({ kind: "senate" as const, id, name: String(inp.funnelArea("senate", id)["name"]) })),
    ...(fi.municipality as { id: string; name: string }[]).map((m) => ({ kind: "municipality" as const, id: m.id, name: m.name })),
  ];
  const files = new Map<string, Doc>();
  for (const a of areas) {
    const byP = areaResults.get(key(a.kind, a.id));
    if (!byP) throw new Error(`no lens result for ${a.kind} ${a.id}`);
    const results: Doc = {};
    for (const pid of order) {
      const s = byP.get(pid);
      if (!s) continue;
      const settings: Doc = {};
      for (const x of plan.filter((y) => y.policy.id === pid)) if (s.has(x.key)) settings[x.key] = s.get(x.key);
      results[pid] = { settings };
    }
    files.set(`${a.kind}/${a.id}.json`, { schema_version: "f5-lenses-1", kind: a.kind, id: a.id, name: a.name, results });
  }
  const index = {
    schema_version: "f5-lenses-1", fixture: false, register: inp.reg.version, package_version: PACKAGE_VERSION, money_builder_basis: "fallback",
    results: Object.fromEntries(pols.map((p) => [p.id, { label: p.label, settings: plan.filter((x) => x.policy.id === p.id).map((x) => x.key) }])),
  };
  const record = {
    kind: "glassbox.lens_f5_bundle", lenses_package_version: PACKAGE_VERSION, register: inp.reg.version, money_builder_basis: "fallback",
    runs: runsUsed, funnel_index_sha256: sha256(join(inp.root, "app/public/bundles/pa/funnel_geo/index.json")),
    law: Object.fromEntries(Object.entries(inp.law).map(([k, v]) => [k, { path: v, sha256: sha256(join(inp.root, v)) }])),
    law_snapshot: existsSync(join(inp.root, "data/law/pa/latest.json")) ? JSON.parse(readFileSync(join(inp.root, "data/law/pa/latest.json"), "utf8")) : null,
    market_stock: { path: inp.stockPath, sha256: sha256(join(inp.root, inp.stockPath)) },
    fragility_variants: variants.length, areas: areas.length, results: [...areaResults.values()].reduce((n, m) => n + [...m.values()].reduce((a, s) => a + s.size, 0), 0),
  };
  return { index, files, record };
}

/** The bundle's inputs from the repository (the stored runs in runsDir, git-ignored). */
export function f5Inputs(root: string, runsDir: string, reg: Register, subsidies: Subsidy[]): F5Inputs {
  const J = (p: string) => JSON.parse(readFileSync(join(root, p), "utf8"));
  const fg = "app/public/bundles/pa/funnel_geo";
  // anchors name each run where the lever grid stores it (levers.json path under outputs/), wherever this build read it
  const rel = "outputs/levers";
  const cache = new Map<string, Doc>();
  const area = (kind: AreaKind, id: string) => { const k = `${kind}/${id}`; if (!cache.has(k)) cache.set(k, J(`${fg}/${k}.json`)); return cache.get(k)!; };
  return {
    root, reg, cfg: J("packages/lenses/results.json"), levers: J("app/public/bundles/pa/levers.json"), runsDir, runsRel: rel,
    funnelIndex: J(`${fg}/index.json`), funnelArea: area,
    stock: J("validation/lenses/market_stock.json"), stockPath: "validation/lenses/market_stock.json", subsidies,
    // committed copies of the law package's outputs (review ruling 5), made from the PA law snapshot named in the record
    law: { reach: "validation/lenses/law/reach.json", loopholes: "validation/lenses/law/loopholes.json", durability: "docs/generated/runs/pa_durability.json" },
  };
}

/**
 * Serialized files, as written (an indented index; compact area files in the packed form of f5pack.ts, D-410: each
 * policy's official setting plain, the lever settings packed), keyed by path under lenses/.
 */
export function serialize(b: F5Build): Map<string, string> {
  const out = new Map<string, string>([["index.json", JSON.stringify(b.index, null, 1) + "\n"]]);
  for (const [k, v] of b.files) out.set(k, JSON.stringify(pack(v)) + "\n");
  return out;
}

export { FALLBACK_CHECKS };
