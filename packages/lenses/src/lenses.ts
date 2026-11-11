/**
 * The five lenses (LENSES-MOTOR-BUILD.md §1–2, step V3; D-237 and its amendment).
 *
 * What:   reviewLenses() computes every check of the threshold register (thresholds.yaml) for one result block of one
 *         state's run: the block for the state as a whole, and for every county and district in the run. Each check
 *         returns a view (colored, "interim, likely understated", not assessed, not colored, no input, not
 *         applicable), a color where it has one, its value, a one-line reason and the pointers it read. County-level
 *         checks roll up to the state and to districts by the register's rule (homes-weighted majority color, with
 *         a "mixed" marker when red counties hold 10% or more of the homes). A lens's status is its worst colored
 *         check. Masked states (D-157) get pass/fail only: maskedPassFail() keeps nothing but pass or fail per lens.
 * Why:    Calculated checks with documented thresholds over numbers the model and the law package already publish:
 *         no new forecasting, no opinion. The documents read are never written to (a test freezes them).
 * Inputs: a validated run document, the law documents for its state, the register, the result block, and the lever
 *         library's subsidy entries. Output: plain JSON.
 */

import type { Check, Color, Register } from "./thresholds.ts";

export type View = "colored" | "interim_likely_understated" | "interim_uncolored" | "not_assessed" | "not_colored" | "no_input" | "not_applicable" | "not_used";
export const INTERIM_LABEL = "interim, likely understated";
/** A check in a lens on interim basis (Money, Builder until the developer-choice layer is adopted): never colored. */
export const INTERIM_UNCOLORED = "interim, uncolored";
/**
 * The pre-declared fallback for Money and Builder (F5-FUNNEL-PLAN.md section 3.4, fixed before the building-economics
 * layer was tested): when the layer has not passed, the two lenses are colored only from the checks that do not need
 * it, and read "limited" with this label. The other checks of the two lenses are listed as not used, with the reason.
 */
export const FALLBACK_LABEL = "limited: does not test whether the building pays";
export const FALLBACK_CHECKS: ReadonlySet<string> = new Set(["money.buyer_affordability", "money.subsidy_layers", "builder.value_gap", "builder.capacity"]);
export const LAYER_REASON = "Needs the building-economics layer (the building's own rent, cost and loan terms), which has not passed its registered test, so it does not set the colour.";
/** Money and Builder basis: "interim" (the package's default since D-237) or "fallback" (plan section 3.4). */
export interface ReviewOptions { moneyBuilder?: "interim" | "fallback" }
export interface Product { label: string; homes_per_building: number; replaces_a_home: boolean; residential_code: boolean; lot_reference: string }
export interface Block { id: string; run: string; block: string; kind: "scenario" | "bill" | "lever"; label: string; product: string; bill?: string;
  /** The scenario's own parking requirement where it sets one (results.json); otherwise rules.parking reads current law. */
  parking_rule?: { spaces_required_per_home: number; basis: string } }
export interface Entry {
  id: string; view: View; color: Color | null; value: number | string | null; reason: string;
  inputs?: Record<string, unknown>; rollup?: { majority: Color | null; shares: Record<Color, number>; mixed: boolean; counties: number };
}
export interface LensResult { id: string; name: string; status: Color | "interim" | "no_input" | "not_assessed"; basis: string; checks: Entry[];
  /** Approved rule (D-244): the threshold lines and parameters, within their approved ranges, that change this color; empty: not fragile. Set by compute. */
  fragile?: string[] }
export interface Result {
  id: string; kind: "scenario" | "bill" | "lever" | "county" | "district"; label: string; state_fips: string; block: string; product: string;
  geography: { level: "state" | "county" | "district"; id: string; name?: string; chamber?: "lower" | "upper" };
  lenses: LensResult[];
}
export interface LawDocs { reach: any | null; loopholes: any | null; durability: any | null }
export interface Subsidy { id: string; status: string }

type Doc = Record<string, any>;
const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const p50 = (r: any): number | null => num(r?.p50);
const RANK: Record<Color, number> = { green: 0, yellow: 1, red: 2 };

/** The register's parameters by id. */
export function params(reg: Register): Record<string, number> {
  return Object.fromEntries(reg.parameters.map((p) => [p.id, p.value]));
}

/** The color of a numeric value under a numeric rule. */
export function colorOf(c: Check, v: number): Color {
  const g = c.rule.green as number, r = c.rule.red as number;
  if (c.rule.direction === "higher_is_better") return v >= g ? "green" : v < r ? "red" : "yellow";
  return v <= g ? "green" : v > r ? "red" : "yellow";
}

function categorical(c: Check, value: string): Color | null {
  for (const col of ["green", "yellow", "red"] as Color[]) if ((((c.rule as any)[col] as unknown[] | undefined) ?? []).some((x) => String(x) === value)) return col;
  return null;
}

const fmt = (v: number) => (Math.abs(v) >= 100 ? String(Math.round(v)) : String(+v.toFixed(3)));

/** One-line reason for an entry, from the register's band text and the value. */
function reason(c: Check, view: View, color: Color | null, value: number | string | null, extra = ""): string {
  const v = value === null ? "" : typeof value === "number" ? ` (${fmt(value)} ${c.units})` : ` (${value})`;
  if (view === "colored" && color) return `${c.bands[color]}${v}${extra}`;
  if (view === "interim_likely_understated") return `${INTERIM_LABEL}: the interim inputs understate feasibility (${c.basis.interim_input?.split(". ")[0] ?? "county inputs"}), so no color until the turbocharger supplies the product's own rent, cost and loan${v}${extra}`;
  if (view === "not_assessed") return `not assessed: ${c.basis.no_input ?? "no published input yet"}${c.required_from_turbo ? ` Required from the turbocharger ${c.required_from_turbo}.` : ""}`;
  if (view === "not_colored") return `shown for context, not colored${v}${extra}`;
  if (view === "no_input") return `no input${extra}`;
  return "not applicable to this result";
}

function entry(c: Check, value: number | string | null, inputs: Record<string, unknown>, extra = ""): Entry {
  if (value === null) return { id: c.id, view: "no_input", color: null, value: null, reason: reason(c, "no_input", null, null, extra), inputs };
  if (c.rule.kind === "not_colored") return { id: c.id, view: "not_colored", color: null, value, reason: reason(c, "not_colored", null, value, extra), inputs };
  if (c.basis.interim_view === "likely_understated") return { id: c.id, view: "interim_likely_understated", color: null, value, reason: reason(c, "interim_likely_understated", null, value, extra), inputs };
  const color = c.rule.kind === "numeric" ? colorOf(c, value as number) : categorical(c, String(value));
  return { id: c.id, view: "colored", color, value, reason: reason(c, "colored", color, value, extra), inputs };
}

const byGeoid = (arr: any[] | undefined) => new Map<string, any>((arr ?? []).map((x) => [String(x.geoid), x]));

/** County-level check values for one county (null = no input). */
function countyValue(c: Check, run: Doc, block: Block, prod: Product, geoid: string, P: Record<string, number>, idx: Record<string, Map<string, any>>): number | string | null {
  const vg = idx["vg"]!.get(geoid), da = idx["da"]!.get(geoid), el = idx["el"]!.get(geoid), hz = idx["hz"]!.get(geoid), rent = idx["rent"]!.get(geoid), lr = idx["lr"]!.get(geoid);
  const product = block.product;
  const t = num(run["treasury_10y_used"]?.pct);
  const cost = p50(vg?.cost_floor_per_home), value = p50(vg?.market_value_new_home);
  const noi = num(rent?.acs_median_gross_rent_usd) !== null ? 12 * rent.acs_median_gross_rent_usd * (1 - P["opex_share"]!) : null;
  switch (c.id) {
    case "site.lot_fit": { const ref = num(run["eligible_lots"]?.reference_lot_room?.[prod.lot_reference]); const s = p50(el?.lot_room_share); return ref && s !== null ? s / ref : null; }
    case "site.hazard_cost": { const m = p50(hz?.[product]?.cost_multiplier); return m === null ? null : m - 1; }
    case "site.hazard_insurance": return num(hz?.[product]?.extra_insurance_per_home_year?.central);
    case "market.absorption": return p50(da?.absorption);
    case "market.vacancy": return num(da?.available_vacancy);
    case "market.five_year_balance": {
      // Option D (D-246): the flow balance less the headship gap; P10 less the upper (2000-rate) gap, P90 less the lower.
      const b = lr?.[block.block]?.balance_2027_2031, st = idx["st"]!.get(geoid);
      const lo0 = num(b?.p10), hi0 = num(b?.p90), dl = num(st?.d_low), dh = num(st?.d_high);
      if (lo0 === null || hi0 === null || dl === null || dh === null) return null;
      const lo = lo0 - Math.max(dl, dh), hi = hi0 - Math.min(dl, dh); // the larger gap takes the low end
      return hi < 0 ? "shortage across the range" : lo >= 0 ? "surplus across the range" : "either way";
    }
    case "market.vacancy_gap": { const st = idx["st"]!.get(geoid); const g = num(st?.gap_a), u = num(st?.housing_units); return g !== null && u ? g / u : null; }
    case "market.long_range": { const f = lr?.[block.block]?.likely_tips_into_surplus_2030s; return typeof f === "boolean" ? String(f) : null; }
    case "money.dscr": {
      if (noi === null || cost === null || value === null || t === null) return null;
      const loan = Math.min((1 - P["equity_share"]!) * cost, P["max_ltv"]! * value);
      const mr = (t + P["lender_spread"]!) / 100 / 12, n = 12 * P["amortization_years"]!;
      const annual = 12 * loan * mr / (1 - Math.pow(1 + mr, -n));
      return annual > 0 ? noi / annual : null;
    }
    case "money.ltv": return cost !== null && value ? cost * (1 - P["equity_share"]!) / value : null;
    case "money.buyer_affordability": { const a = p50(vg?.affordable_price_new_home_buyer); return a !== null && value ? a / value : null; }
    case "builder.margin": return noi !== null && cost && t !== null ? 100 * noi / cost - (t + P["required_return_premium"]!) : null;
    case "builder.value_gap": { const g = p50(vg?.gap_per_home); return g !== null && value ? g / value : null; }
  }
  throw new Error(`no county formula for ${c.id}`);
}

const LAW_CATEGORY: Record<string, string> = { "rules.approval_path": "review_type", "rules.decision_deadline": "decision_deadline", "rules.parking_loophole": "parking", "site.infrastructure": "utility" };

function blockData(run: Doc, block: Block): Doc | undefined {
  return block.block.endsWith("_scenario") ? run[block.block] : (run["scenarios"] as Doc[] | undefined)?.find((s) => s.scenario === block.block);
}

/** Homes the block adds in the state (p50; office conversion's programme block publishes its range under homes_added_by_programme). */
export function blockIncrement(run: Doc, block: Block): number | null {
  const d = blockData(run, block);
  return p50(d?.increment_vs_baseline?.five_year_total) ?? p50(d?.homes_added_by_programme?.increment_vs_baseline?.five_year_total);
}

/** Result-level check entries for the state-level result of a block. */
function resultEntry(c: Check, run: Doc, law: LawDocs, block: Block, prod: Product, subsidies: Subsidy[]): Entry {
  const findings = block.bill ? (law.loopholes?.findings?.[block.bill] as any[] | undefined) : undefined;
  if (c.id in LAW_CATEGORY) {
    if (!findings) return entry(c, null, {}, block.bill ? ` (limited: the law package has no findings for ${block.bill})` : "");
    const f = findings.find((x) => x.category === LAW_CATEGORY[c.id]);
    return entry(c, f?.status ?? null, { [`law_loopholes:/findings/${block.bill}/${LAW_CATEGORY[c.id]}/status`]: f?.status ?? null });
  }
  switch (c.id) {
    case "rules.reach": {
      const r = (law.reach?.results as any[] | undefined)?.find((x) => block.bill && (String(x.target) === block.bill || String(x.target).startsWith(`${block.bill} `)));
      if (!r) return entry(c, null, {}, block.bill ? ` (limited: the law package has no reach check for ${block.bill})` : "");
      const rows = r.reach.rows as { local_government_class: string; covered: string; examples?: string[] }[];
      const named = rows.filter((x) => x.examples?.length);
      const v = named.some((x) => x.covered === "n") ? "some not reached" : named.some((x) => x.covered === "uncertain") ? "some uncertain" : "all reached";
      const unnamed = rows.filter((x) => !x.examples?.length && x.covered !== "y").map((x) => x.local_government_class);
      return entry(c, v, { [`law_reach:/results/${r.target}/reach/rows`]: named.map((x) => `${x.examples!.join(", ")}: ${x.covered}`) },
        unnamed.length ? ` (also outside its reach, naming no place: ${unnamed.join("; ")})` : "");
    }
    case "rules.open_loopholes": {
      if (!findings) return entry(c, null, {}, block.bill ? ` (limited: the law package has no findings for ${block.bill})` : "");
      const open = findings.filter((f) => f.status !== "closed");
      if (!open.length) return entry(c, 0, { open: [] });
      const lib = new Map<string, string>(((law.loopholes?.library as any[]) ?? []).map((l) => [l.label, l.id]));
      const ests = [...((law.loopholes?.estimates as any[]) ?? []).filter((e) => e.bill === block.bill).map((e) => ({ cat: e.category, p50: num(e.p50) })),
        ...((law.durability?.estimates as any[]) ?? []).filter((e) => e.bill === block.bill).map((e) => ({ cat: lib.get(e.label), p50: num(e.p50) }))];
      const openCats = new Set(open.map((f) => f.category)); // open and partly open (register: rules.open_loopholes)
      const stake = [...new Map(ests.filter((e) => e.cat && openCats.has(e.cat) && e.p50 !== null).map((e) => [e.cat, e.p50!])).values()].reduce((a, b) => a + b, 0);
      const inc = blockIncrement(run, block);
      const share = inc && inc > 0 ? stake / inc : 0;
      // Open loopholes put homes at stake: red at the register's red line; otherwise yellow, including loopholes with
      // no estimate (register: rules.open_loopholes).
      const color: Color = share > (c.rule.red as number) ? "red" : "yellow";
      const tail = ` (${open.length} open or partly open; homes at stake ${Math.round(stake)} of ${inc === null ? "?" : Math.round(inc)} added)`;
      return { id: c.id, view: "colored", color, value: share, reason: c.bands[color] + tail, inputs: { open: open.map((f) => `${f.category} ${f.status}`), homes_at_stake_p50: stake, increment_p50: inc } };
    }
    case "rules.parking": {
      if (block.parking_rule) return entry(c, block.parking_rule.spaces_required_per_home, { "results.json:parking_rule": block.parking_rule.basis }, " (the scenario's own rule)");
      const s = (run["scenarios"] as Doc[] | undefined)?.find((x) => x.scenario === "parking_benchmark");
      return entry(c, p50(s?.spaces_required_per_home), { "run:/scenarios/parking_benchmark/spaces_required_per_home/p50": p50(s?.spaces_required_per_home) });
    }
    case "site.teardown": return entry(c, prod.replaces_a_home ? "replaces a home" : "adds to a lot", { product: block.product }, " (interim basis: the product's prototype)");
    case "market.substitution": {
      const d = blockData(run, block); const a = p50(d?.current_law_alone_five_year), inc = blockIncrement(run, block);
      return entry(c, a !== null && inc !== null && a + inc > 0 ? a / (a + inc) : null, { current_law_alone_p50: a, increment_p50: inc }, a === null ? " (the run publishes no current-law-alone homes for this block)" : " (interim basis)");
    }
    case "market.price_effect": {
      const s = (run["rent_price_effects"]?.scenarios as any[] | undefined)?.find((x) => x.scenario === block.block);
      return entry(c, s?.status ?? null, { "run:/rent_price_effects/scenarios/*/status": s?.status ?? null });
    }
    case "money.loan_type": return entry(c, prod.homes_per_building >= 5 ? "commercial 5+" : "residential 1-4", { product: block.product }, " (interim basis: the product's prototype)");
    case "money.subsidy_layers": return entry(c, subsidies.map((s) => `${s.id} (${s.status})`).join(", ") || "none", { "lever_library:/*/mechanisms/*/mechanism": "M3" });
    case "builder.code_cost_jump": return entry(c, prod.residential_code ? "residential code" : "commercial code", { product: block.product }, " (interim basis: the product's prototype)");
    case "builder.capacity": {
      const inc = blockIncrement(run, block), pace = num(run["baseline"]?.recent_annual_mean);
      return entry(c, inc !== null && pace ? inc / 5 / pace : null, { increment_p50: inc, "run:/baseline/recent_annual_mean": pace });
    }
  }
  throw new Error(`no result formula for ${c.id}`);
}

const NOT_ASSESSED = (c: Check): Entry => ({ id: c.id, view: "not_assessed", color: null, value: null, reason: reason(c, "not_assessed", null, null) });
const NOT_APPLICABLE = (c: Check): Entry => ({ id: c.id, view: "not_applicable", color: null, value: null, reason: reason(c, "not_applicable", null, null) });

/** Homes-weighted roll-up of per-county entries (register: rollup). */
export function rollUp(c: Check, reg: Register, parts: { entry: Entry; weight: number }[]): Entry {
  const ok = parts.filter((p) => p.weight > 0 && p.entry.view !== "no_input");
  if (!ok.length) return entry(c, null, {}, " (no county with homes added and an input)");
  const total = ok.reduce((a, p) => a + p.weight, 0);
  const mean = ok.every((p) => typeof p.entry.value === "number") ? ok.reduce((a, p) => a + (p.entry.value as number) * p.weight, 0) / total : null;
  const view = ok[0]!.entry.view;
  if (view !== "colored") {
    const vals = new Set(ok.map((p) => String(p.entry.value)));
    const e = entry(c, mean ?? (vals.size === 1 ? (ok[0]!.entry.value as string | null) : null), {}, mean !== null ? " (homes-weighted mean of counties)" : vals.size === 1 ? "" : " (counties differ)");
    e.rollup = { majority: null, shares: { green: 0, yellow: 0, red: 0 }, mixed: false, counties: ok.length };
    return e;
  }
  const shares: Record<Color, number> = { green: 0, yellow: 0, red: 0 };
  for (const p of ok) if (p.entry.color) shares[p.entry.color] += p.weight / total;
  // The color holding the largest share of homes; a tie goes to the worse color.
  const majority = (["red", "yellow", "green"] as Color[]).reduce((best, col) => (shares[col] > shares[best] + 1e-12 ? col : best), "red" as Color);
  // Ruling 3: "mixed" whenever red counties hold the register's share of homes or more (a red majority included).
  const mixed = shares.red >= reg.rollup.mixed_marker.red_share_at_least;
  const r3 = (x: number) => +x.toFixed(3);
  const sh = { green: r3(shares.green), yellow: r3(shares.yellow), red: r3(shares.red) };
  const tail = ` (homes-weighted: green ${Math.round(sh.green * 100)}%, yellow ${Math.round(sh.yellow * 100)}%, red ${Math.round(sh.red * 100)}%${mixed ? "; mixed" : ""})`;
  return { id: c.id, view: "colored", color: majority, value: mean, reason: `${c.bands[majority]}${tail}`, rollup: { majority, shares: sh, mixed, counties: ok.length } };
}

/** Approved rule "interim inputs shown uncoloured": every check of a lens on interim basis loses its color and roll-up tally. */
function uncolor(e: Entry): Entry {
  const { rollup: _r, ...rest } = e;
  if (e.view !== "colored") return rest;
  const v = typeof e.value === "number" ? ` (${fmt(e.value)})` : e.value === null ? "" : ` (${e.value})`;
  return { ...rest, view: "interim_uncolored", color: null, reason: `${INTERIM_UNCOLORED}: interim basis until the developer-choice layer is adopted${v}` };
}

/** Fallback basis (plan section 3.4): a Money or Builder check that needs the building-economics layer sets no color. */
function notUsed(e: Entry): Entry {
  const { rollup: _r, ...rest } = e;
  return { ...rest, view: "not_used", color: null, reason: LAYER_REASON };
}

function lensStatus(entries: Entry[]): LensResult["status"] {
  const colored = entries.filter((e) => e.view === "colored" && e.color);
  if (colored.length) return colored.reduce((w, e) => (RANK[e.color!] > RANK[w] ? e.color! : w), "green" as Color);
  if (entries.some((e) => e.view === "interim_likely_understated" || e.view === "interim_uncolored")) return "interim";
  return entries.some((e) => e.view === "no_input") ? "no_input" : "not_assessed";
}

const applies = (c: Check, kinds: string[]) => c.applies_to.some((k) => kinds.includes(k));
/** A check with no published input yet: not assessed (e.g. approval time, whose only input is the turbocharger). */
const unassessed = (c: Check) => c.rule.kind === "not_assessed" || c.inputs.every((i) => i.startsWith("turbo:"));

/** Every result for one block: the state, each county, each district (lower and upper chambers). */
export function reviewLenses(run: Doc, law: LawDocs, reg: Register, block: Block, products: Record<string, Product>, subsidies: Subsidy[] = [], stock: Doc | null = null, opts: ReviewOptions = {}): Result[] {
  const fallback = opts.moneyBuilder === "fallback";
  const P = params(reg);
  const prod = products[block.product];
  if (!prod) throw new Error(`${block.id}: unknown product ${block.product}`);
  const idx: Record<string, Map<string, any>> = {
    vg: byGeoid(run["value_gap"]?.counties), da: byGeoid(run["demand_absorption"]?.counties), el: byGeoid(run["eligible_lots"]?.counties),
    hz: byGeoid(run["hazards"]?.counties), rent: byGeoid(run["rent_price_effects"]?.context?.rent_cross_check?.counties), lr: byGeoid(run["long_range_context"]?.counties),
    st: byGeoid(stock?.["counties"]),
  };
  const counties = ((blockData(run, block)?.counties as any[] | undefined) ?? []).map((x) => ({ geoid: String(x.geoid), name: String(x.name ?? ""), homes: Math.max(0, p50(x.five_year_total) ?? 0) }));
  const fips = String(run["state_fips"]);
  // The model's long-range block covers the benchmark scenarios only; for other blocks its two checks have no input.
  const LR_CHECKS = new Set(["market.five_year_balance", "market.long_range"]);
  const lrCovers = [...idx["lr"]!.values()].some((x) => x && typeof x === "object" && block.block in x);
  const noLR = (c: Check) => entry(c, null, {}, " (the run's long-range block does not cover this block)");
  const lawLimited = !law.reach && !law.loopholes;
  const basis = (lensId: string) => lensId === "money" || lensId === "builder" ? (fallback ? "limited" : "interim basis")
    : lensId === "rules" && (lawLimited || (block.bill && !law.loopholes?.findings?.[block.bill])) ? "limited" : lensId === "market" && !lrCovers ? "limited" : "full";
  const perCounty = new Map<string, Map<string, Entry>>(); // check id -> geoid -> entry
  for (const lens of reg.lenses) for (const c of lens.checks) if (c.level === "county" && !unassessed(c)) {
    const m = new Map<string, Entry>();
    for (const k of counties) m.set(k.geoid, entry(c, countyValue(c, run, block, prod, k.geoid, P, idx), {}));
    perCounty.set(c.id, m);
  }
  const build = (kinds: string[], countyEntry: (c: Check) => Entry, resultLevel: (c: Check) => Entry) =>
    reg.lenses.map((lens) => {
      const raw = lens.checks.map((c) => !applies(c, kinds) ? NOT_APPLICABLE(c) : unassessed(c) ? NOT_ASSESSED(c) : LR_CHECKS.has(c.id) && !lrCovers ? noLR(c) : c.level === "county" ? countyEntry(c) : resultLevel(c));
      const checks = basis(lens.id) === "interim basis" ? raw.map(uncolor)
        : fallback && (lens.id === "money" || lens.id === "builder") ? raw.map((e) => (FALLBACK_CHECKS.has(e.id) || e.view === "not_applicable" ? e : notUsed(e))) : raw;
      return { id: lens.id, name: lens.name, status: lensStatus(checks), basis: basis(lens.id), checks };
    });
  const stateKinds = block.kind === "scenario" ? ["state", "scenario"] : [block.kind];
  const out: Result[] = [];
  const noCounties = (c: Check) => entry(c, null, {}, " (the block publishes no county breakdown)");
  out.push({ id: block.id, kind: block.kind, label: block.label, state_fips: fips, block: block.block, product: block.product, geography: { level: "state", id: fips },
    lenses: build(stateKinds, (c) => counties.length ? rollUp(c, reg, counties.map((k) => ({ entry: perCounty.get(c.id)!.get(k.geoid)!, weight: k.homes }))) : noCounties(c),
      (c) => resultEntry(c, run, law, block, prod, subsidies)) });
  for (const k of counties) out.push({ id: `${block.id}.county.${k.geoid}`, kind: "county", label: `${block.label}: ${k.name}`, state_fips: fips, block: block.block, product: block.product,
    geography: { level: "county", id: k.geoid, name: k.name }, lenses: build(["county"], (c) => perCounty.get(c.id)!.get(k.geoid)!, NOT_APPLICABLE) });
  const dkey = block.block === "adu_all_types_scenario" ? "adu_all_types" : block.block;
  for (const chamber of ["lower", "upper"] as const) for (const d of (run["district_increments"]?.[chamber] as any[] | undefined) ?? []) {
    if (!d?.homes_added_five_year || !(dkey in d.homes_added_five_year)) continue;
    // Each county part is weighted by the homes the block adds there: the district's share of the county x the county's homes.
    const homes = new Map(counties.map((k) => [k.geoid, k.homes]));
    const parts = ((d.parts as any[] | undefined) ?? []).map((p) => ({ geoid: String(p.geoid), weight: (num(p.share) ?? 0) * (homes.get(String(p.geoid)) ?? 0) }));
    const reached = d.homes_added_five_year[dkey]?.reached !== false;
    out.push({ id: `${block.id}.${chamber}.${d.district}`, kind: "district", label: `${block.label}: ${chamber === "lower" ? "House" : "Senate"} district ${d.district}`, state_fips: fips,
      block: block.block, product: block.product, geography: { level: "district", id: String(d.district), chamber },
      lenses: build(["district"], (c) => !reached ? entry(c, null, {}, " (the block does not reach this district)") : counties.length ? rollUp(c, reg, parts.map((p) => ({ entry: perCounty.get(c.id)!.get(p.geoid) ?? entry(c, null, {}), weight: p.weight }))) : noCounties(c), NOT_APPLICABLE) });
  }
  return out;
}

/**
 * The market balance's uncolored diagnostic for a state-level result (D-246; the check itself is not assessed): the
 * state's flow balance for the block (P10, P90), the headship gaps summed over its counties (lower at current national
 * rates, upper at Census 2000 rates), the range they give, and the vacancy gap (option A). Null without inputs.
 */
export function marketDiagnostic(run: Doc, block: Block, stock: Doc | null): Record<string, number> | null {
  const b = run["long_range_context"]?.state?.[block.block]?.balance_2027_2031;
  const fips = String(run["state_fips"]);
  const cs = ((stock?.["counties"] as any[] | undefined) ?? []).filter((c) => String(c.geoid).startsWith(fips));
  if (num(b?.p10) === null || num(b?.p90) === null || !cs.length) return null;
  const sum = (k: string) => cs.reduce((a, c) => a + (num(c[k]) ?? 0), 0);
  const dl = sum("d_low"), dh = sum("d_high");
  return { flow_p10: b.p10, flow_p90: b.p90, d_low: dl, d_high: dh, range_p10: b.p10 - Math.max(dl, dh), range_p90: b.p90 - Math.min(dl, dh), gap_a: sum("gap_a") };
}

/** Pass/fail only, per lens, for a no-inspection state (D-157): pass = green or yellow, fail = red; nothing else kept. */
export function maskedPassFail(results: Result[]): { id: string; lenses: Record<string, "pass" | "fail" | "not assessed"> }[] {
  return results.map((r) => ({ id: r.id, lenses: Object.fromEntries(r.lenses.map((l) => [l.id, l.status === "red" ? "fail" : l.status === "green" || l.status === "yellow" ? "pass" : "not assessed"])) }));
}
