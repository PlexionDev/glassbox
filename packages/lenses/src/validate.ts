/**
 * Validation of the lenses (LENSES-MOTOR-BUILD.md §7, step V7): consistency, sanity cases, threshold sensitivity, and
 * the material for Paul's usability check.
 *
 * What:   consistency() counts, over every result, (1) lenses shown green with a red check of their own, (2) Money shown
 *         green while its interim debt coverage says income does not cover the payment (below 1), and Builder shown
 *         green while its interim margin is below the hurdle (below 0): the "green where its own inputs say the project
 *         doesn't work" cases ruling 1 (interim checks uncolored) can produce; recompute equality is checked by the
 *         caller. sensitivity() moves each numeric threshold, and each parameter, to both ends of its documented range
 *         and counts the results whose lens colors or bottleneck change. No cut-off for "fragile" is set here: that is a
 *         threshold judgment left to Paul; the counts are reported.
 * Why:    §7: report agreement and fragility; adjust thresholds only through logged decisions, never to make a case look
 *         better. Nothing here changes a threshold.
 * Inputs: a function that reviews every result under a given register (the caller binds the runs), the register.
 */

import type { Register } from "./thresholds.ts";
import { findBottleneck } from "./bottleneck.ts";
import type { Result } from "./lenses.ts";

export interface Consistency { results: number; green_with_red_check: string[]; money_green_dscr_below_1: string[]; builder_green_margin_below_0: string[] }

const check = (r: Result, id: string) => r.lenses.flatMap((l) => l.checks).find((c) => c.id === id);
const lens = (r: Result, id: string) => r.lenses.find((l) => l.id === id)!;

export function consistency(results: Result[]): Consistency {
  const out: Consistency = { results: results.length, green_with_red_check: [], money_green_dscr_below_1: [], builder_green_margin_below_0: [] };
  for (const r of results) {
    for (const l of r.lenses) if (l.status === "green" && l.checks.some((c) => c.view === "colored" && c.color === "red")) out.green_with_red_check.push(`${r.id} ${l.id}`);
    const d = check(r, "money.dscr")?.value, m = check(r, "builder.margin")?.value;
    if (lens(r, "money").status === "green" && typeof d === "number" && d < 1) out.money_green_dscr_below_1.push(r.id);
    if (lens(r, "builder").status === "green" && typeof m === "number" && m < 0) out.builder_green_margin_below_0.push(r.id);
  }
  return out;
}

/** A signature of a result's colors: each lens status and the bottleneck lens. */
export function signature(r: Result): string {
  return `${r.lenses.map((l) => l.status).join(",")}|${findBottleneck(r).lens ?? "none"}`;
}

export interface Variant { what: string; id: string; boundary: "green" | "red" | "value"; from: number; to: number; changed_lens: number; changed_bottleneck: number; changed_state_level: number; skipped?: string }

/** Every threshold line and parameter moved to each end of its range in the register, one at a time (skipping a move
 *  that would cross the other line); categorical checks are not varied. */
export function variantRegisters(reg: Register): { v: Omit<Variant, "changed_lens" | "changed_bottleneck" | "changed_state_level">; reg?: Register }[] {
  const out: { v: Omit<Variant, "changed_lens" | "changed_bottleneck" | "changed_state_level">; reg?: Register }[] = [];
  for (const l of reg.lenses) for (const c of l.checks) {
    if (c.rule.kind !== "numeric") continue;
    for (const boundary of ["green", "red"] as const) {
      const range = c.plausible_range[boundary];
      if (!range) continue;
      for (const to of range) {
        const from = c.rule[boundary] as number;
        if (to === from) continue;
        const v = { what: c.label, id: c.id, boundary, from, to };
        const other = c.rule[boundary === "green" ? "red" : "green"] as number;
        const g = boundary === "green" ? to : other, r = boundary === "red" ? to : other;
        if (c.rule.direction === "higher_is_better" ? g < r : g > r) { out.push({ v: { ...v, skipped: "the moved line would cross the other line" } }); continue; }
        const reg2 = structuredClone(reg);
        reg2.lenses.flatMap((x) => x.checks).find((x) => x.id === c.id)!.rule[boundary] = to;
        out.push({ v, reg: reg2 });
      }
    }
  }
  for (const p of reg.parameters) for (const to of p.plausible_range) {
    if (to === p.value) continue;
    const reg2 = structuredClone(reg);
    reg2.parameters.find((x) => x.id === p.id)!.value = to;
    out.push({ v: { what: p.label, id: p.id, boundary: "value", from: p.value, to }, reg: reg2 });
  }
  return out;
}

/** Every threshold and parameter moved to both ends of its documented range, with the results that change. */
export function sensitivity(reg: Register, review: (reg: Register) => Result[]): { results: number; variants: Variant[] } {
  const base = review(reg);
  const sig = new Map(base.map((r) => [r.id, { s: signature(r), b: findBottleneck(r).lens, state: r.geography.level === "state" }]));
  const variants: Variant[] = [];
  for (const { v, reg: reg2 } of variantRegisters(reg)) {
    if (!reg2) { variants.push({ ...v, changed_lens: 0, changed_bottleneck: 0, changed_state_level: 0 }); continue; }
    let lensN = 0, bN = 0, stN = 0;
    for (const r of review(reg2)) {
      const b = sig.get(r.id)!;
      if (signature(r) !== b.s) { lensN++; if (b.state) stN++; }
      if ((findBottleneck(r).lens ?? null) !== b.b) bN++;
    }
    variants.push({ ...v, changed_lens: lensN, changed_bottleneck: bN, changed_state_level: stN });
  }
  return { results: base.length, variants };
}

const COLORS = ["green", "yellow", "red"];
/**
 * Fragility (approved rule, D-244): a lens color is fragile when it changes anywhere within the approved ranges. Colors
 * are monotone in each line and parameter, so moving each one to the ends of its range, one at a time, finds every
 * change. Returns, per result and colored lens, the lines and parameters that change it (none: not fragile).
 */
export function fragility(reg: Register, review: (reg: Register) => Result[]): Map<string, Record<string, string[]>> {
  const base = review(reg);
  const out = new Map<string, Record<string, string[]>>(base.map((r) => [r.id, Object.fromEntries(r.lenses.filter((l) => COLORS.includes(l.status)).map((l) => [l.id, [] as string[]]))]));
  const status = new Map(base.map((r) => [r.id, Object.fromEntries(r.lenses.map((l) => [l.id, l.status]))]));
  for (const { v, reg: reg2 } of variantRegisters(reg)) {
    if (!reg2) continue;
    const tag = `${v.what}${v.boundary === "value" ? "" : ` (${v.boundary} line)`} at ${v.to}`;
    for (const r of review(reg2)) {
      const f = out.get(r.id), s0 = status.get(r.id);
      if (!f || !s0) continue;
      for (const l of r.lenses) if (l.id in f && l.status !== s0[l.id]) f[l.id]!.push(tag);
    }
  }
  return out;
}

export interface ValidationReport {
  lenses_package_version: string; register: string; runs: Record<string, string | null>; recompute_identical: boolean;
  consistency: { results: number; green_with_red_check: number; money_green_dscr_below_1: string[]; builder_green_margin_below_0: string[] };
  sanity: { case: string; expected: string; result: string; outcome: "pass" | "fail" | "not assessed"; per_lens: Record<string, string>; run_id: string | null }[];
  sensitivity: { results: number; variants: Variant[] };
  usability: { id: string; label: string; strip: string; sentence: string }[];
  fragile?: { colored: number; fragile: number; by_lens: Record<string, number> };
  /** The registered market-balance sanity rule (validation/lenses/market_sanity_rule.json, D-246) and its result once run. */
  market_rule?: { rule: Record<string, any>; result?: Record<string, any> | null; diagnosis?: string | null };
}

const pct = (n: number, d: number) => (d ? `${(100 * n / d).toFixed(1)}%` : "n/a");
const list = (xs: string[], n = 8) => (xs.length ? `${xs.slice(0, n).join(", ")}${xs.length > n ? ` and ${xs.length - n} more` : ""}` : "none");

/** docs/LENSES-VALIDATION.md, generated by `node packages/lenses/src/cli.ts validate` (do not edit by hand). */
export function validationMarkdown(r: ValidationReport): string {
  const L: string[] = [];
  L.push("# LENSES-VALIDATION.md — Five Lenses validation (V7)", "");
  L.push(`Generated by \`node packages/lenses/src/cli.ts validate\` (lenses package ${r.lenses_package_version}, register ${r.register}); do not edit by hand. Spec: LENSES-MOTOR-BUILD.md §7. Runs: ${Object.entries(r.runs).map(([k, v]) => `${k} ${v}`).join(", ")}.`, "");
  L.push("Nothing here changed a threshold. The sanity cases are tuning cases, not blind tests. States on the no-inspection list (D-157; empty since D-284) are not reviewed.", "");
  L.push("## 1. Consistency", "");
  L.push(`- Results reviewed: ${r.consistency.results}.`);
  L.push(`- Flags recompute identically from the same runs: ${r.recompute_identical ? "yes" : "NO"}.`);
  L.push(`- A lens shown green with one of its own checks red: ${r.consistency.green_with_red_check} (a lens shows its worst colored check).`);
  L.push(`- Money shown green while its interim debt coverage is below 1 (income does not cover the payment): ${r.consistency.money_green_dscr_below_1.length} results (${list(r.consistency.money_green_dscr_below_1)}).`);
  L.push(`- Builder shown green while its interim margin is below the hurdle (below 0): ${r.consistency.builder_green_margin_below_0.length} results (${list(r.consistency.builder_green_margin_below_0)}).`);
  L.push("", "Under the approved rule (interim inputs shown uncolored), Money and Builder are never green or red while they are on interim basis, so the last two counts are zero by rule; they stay as a check.", "");
  L.push("## 2. Sanity cases (tuning cases, not blind)", "");
  L.push("Per lens: pass, fail, or not assessed where the lens has no valid colored check yet (Money and Builder on interim basis; checks not assessed). A case is not assessed when none of the lenses it names is.", "");
  L.push("| Case | Expected | Result (per lens) | Outcome |", "| --- | --- | --- | --- |");
  for (const s of r.sanity) L.push(`| ${s.case}${s.run_id ? ` (run ${s.run_id})` : ""} | ${s.expected} | ${s.result} | ${s.outcome} |`);
  L.push("");
  L.push("The Market lens's five-year balance (`market.five_year_balance`) is not assessed (Paul's ruling, 2026-10-21): the model's 2027–2031 balance counts new homes against household growth and ignores the existing shortage, so a tight market with slow household growth reads as a surplus. In Los Angeles County, households change by about −31,000 against about 110,000 permits, a balance of about +143,000, while absorption (0.98) and available vacancy (2.4%) say the market is tight. It awaits Paul's choice of a stock-based measure.", "");
  if (r.market_rule) {
    const m = r.market_rule.rule;
    L.push("### Market balance: registered sanity rule (D-246)", "");
    L.push(`Registered ${m.registered} and pushed before option D was computed for any county; run once, nothing tuned after its result. ${m.california}`, "");
    L.push(`- **Counties:** ${m.selection.decile} Rental vacancy rate: ${m.selection.rental_vacancy_rate}, from ${m.selection.source}. Size floor: at least ${m.selection.size_floor.renter_units_at_least} renter units (${m.selection.size_floor.reason}) Excluded: ${m.selection.excluded.join(" ").replace(/ \(\d{2}\)/g, "")}`);
    L.push(`- **Measure:** ${m.measure}`);
    L.push(`- **Expected:** shortage across the range in at least ${100 * m.expected.shortage_share_at_least}% of them. ${m.expected.reason}`);
    L.push(`- **Pass or fail:** ${m.pass_fail}`);
    L.push(`- **Result:** ${r.market_rule.result ? r.market_rule.result.text : "not run yet."}`);
    if (r.market_rule.result?.spent) L.push(`- **Consequence:** ${r.market_rule.result.consequence} Rule pushed 2026-10-21T17:35:14Z.`);
    if (r.market_rule.diagnosis) L.push(`- **Why it failed (diagnosis on development data only):** ${r.market_rule.diagnosis}`);
    L.push("");
  }
  L.push("## 3. Threshold sensitivity", "");
  L.push(`Each numeric threshold and each parameter is moved to both ends of its documented range (thresholds.yaml), one at a time; the table counts the ${r.sensitivity.results} results whose lens colors change, whose bottleneck changes, and the state-level results (benchmark scenarios, bills, levers) whose colors change. Categorical checks are not varied (each states its alternative mapping in the register). Fragility (approved rule, D-244): a lens color is fragile when it changes anywhere within these ranges; ${r.fragile ? `${r.fragile.fragile} of ${r.fragile.colored} colored lens results are fragile (${Object.entries(r.fragile.by_lens).map(([k, v]) => `${k} ${v}`).join(", ") || "none"}), and each is marked "fragile" in the strip with the lines that change it.` : "not computed."}`, "");
  L.push("| Threshold or parameter | Line | From | To | Results changing color | Bottleneck changes | State-level results changing |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |");
  const sorted = [...r.sensitivity.variants].sort((a, b) => b.changed_lens - a.changed_lens || a.id.localeCompare(b.id));
  for (const v of sorted) L.push(`| ${v.what} (\`${v.id}\`) | ${v.boundary} | ${v.from} | ${v.to} | ${v.skipped ? v.skipped : `${v.changed_lens} (${pct(v.changed_lens, r.sensitivity.results)})`} | ${v.skipped ? "" : v.changed_bottleneck} | ${v.skipped ? "" : v.changed_state_level} |`);
  L.push("");
  L.push("## 4. Usability check (Paul's area): not yet done", "");
  L.push("For a first-time, non-technical reader: after the strip and one sentence, can they say what the bottleneck is and why? The material for the check, one line per state-level result:", "");
  for (const u of r.usability) L.push(`- **${u.label}** (\`${u.id}\`): ${u.strip}. ${u.sentence}`);
  L.push("");
  return L.join("\n");
}
