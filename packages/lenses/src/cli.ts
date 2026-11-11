/**
 * Command line of the lenses package (LENSES-MOTOR-BUILD.md).
 *
 * Usage:  node packages/lenses/src/cli.ts inputs --run <run file> [--law-reach f] [--law-loopholes f] [--law-durability f]
 *           prints the input record (schemas/lens-inputs.schema.json): what a lens review would read and each lens's basis
 *         node packages/lenses/src/cli.ts thresholds-check     checks thresholds.yaml (exit 1 on any problem)
 *         node packages/lenses/src/cli.ts thresholds-md [--out <file>]   writes the readable register (default docs/LENSES-THRESHOLDS.md)
 *         node packages/lenses/src/cli.ts status               package version and whether the model and law package are present
 *         node packages/lenses/src/cli.ts f5-bundle [--runs-dir outputs/levers|outputs/lenses/levers] [--out-dir app/public/bundles/pa/lenses] [--check]
 *           the freeze-5 lens bundle (src/f5.ts) from the stored lever runs; --check recomputes and compares with the
 *           files on disk, writing nothing (exit 1 on any difference)
 *         node packages/lenses/src/cli.ts compute [--state 42|33] [--out-dir outputs/lenses]
 *           all five lenses for every result block in results.json (the state, each county and district), from the
 *           published full runs and law outputs it names -> outputs/lenses/<abbr>.json
 * Reads only published outputs; writes the readable register (thresholds-md) and the lens results (compute) only.
 */

import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { validate } from "./jsonschema.ts";
import { loadInputs, MASKED_STATES, PACKAGE_VERSION, SCHEMAS, STATE_ABBR } from "./inputs.ts";
import { loadRegister, registerErrors, registerMarkdown, type Register } from "./thresholds.ts";
import { INTERIM_LABEL, INTERIM_UNCOLORED, marketDiagnostic, reviewLenses, type Block, type Product, type Result, type Subsidy } from "./lenses.ts";
import { findBottleneck, reviewBottleneck, type Bottleneck, type ChangesMap, type Lever } from "./bottleneck.ts";
import { publicImpact, validateNumbers, type Impact } from "./impact.ts";
import { consistency, fragility, sensitivity, validationMarkdown } from "./validate.ts";
import { buildF5, f5Inputs, serialize } from "./f5.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");

/** Levers in the library whose mechanisms include M3 (value and subsidy), read as text (levers/*.yaml). */
export function leverSubsidies(root: string): Subsidy[] {
  const dir = join(root, "levers");
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => f.endsWith(".yaml")).sort().flatMap((f) => {
    const t = readFileSync(join(dir, f), "utf8");
    const id = /^id:\s*(\S+)/m.exec(t)?.[1];
    return id && /^\s*- mechanism:\s*M3\b/m.test(t) ? [{ id, status: /^status:\s*(\S+)/m.exec(t)?.[1] ?? "unknown" }] : [];
  });
}

/** Every lever-library entry (levers/*.yaml) with its name, status and mechanisms, read as text, in id order. */
export function leverLibrary(root: string): Lever[] {
  const dir = join(root, "levers");
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => f.endsWith(".yaml")).sort().flatMap((f) => {
    const t = readFileSync(join(dir, f), "utf8");
    const id = /^id:\s*(\S+)/m.exec(t)?.[1];
    if (!id) return [];
    const name = /^name:\s*(.+)$/m.exec(t)?.[1]?.trim().replace(/^["']|["']$/g, "") ?? id;
    const mechanisms = [...new Set([...t.matchAll(/^\s*- mechanism:\s*(M\d)\b/gm)].map((m) => m[1]!))];
    return [{ id, name, status: /^status:\s*(\S+)/m.exec(t)?.[1] ?? "unknown", mechanisms }];
  });
}

const OUTCOME: Record<string, string> = { interim_likely_understated: INTERIM_LABEL, interim_uncolored: INTERIM_UNCOLORED, not_assessed: "not assessed", not_colored: "shown for context, not colored", no_input: "no input" };

/**
 * The published lens document the briefs and the app read (V6): docs/generated/runs/<abbr>_lenses.json. State-level
 * results only, with digit-free outcome words, the register's own band text and citation (quoted), numbers as values,
 * the bottleneck, the options with their paired-run effects, the public impact summary, and per chamber how many
 * districts have each lens as their bottleneck.
 */
export function publishDoc(fips: string, reg: Register, runs: Record<string, string>, results: (Result & { bottleneck: Bottleneck; impact?: Impact; market_diagnostic?: Record<string, number> | null })[], changesReview = "approved (D-244, 2026-10-21)") {
  const checks = new Map(reg.lenses.flatMap((l) => l.checks.map((c) => [c.id, c] as const)));
  const counts = (blockId: string, chamber: "lower" | "upper") => {
    const out: Record<string, number> = { rules: 0, site: 0, market: 0, money: 0, builder: 0, none: 0 };
    for (const r of results) if (r.geography.level === "district" && r.geography.chamber === chamber && r.id.startsWith(`${blockId}.`)) out[r.bottleneck.lens ?? "none"]! += 1;
    return out;
  };
  return {
    kind: "glassbox.lens_brief", schema_version: 1, lenses_package_version: PACKAGE_VERSION, register: reg.version, state_fips: fips,
    runs: Object.entries(runs).map(([key, run_id]) => ({ key, run_id })),
    note: "Calculated checks with documented thresholds over the model's and the law package's published outputs; Money and Builder on interim basis until the developer-choice layer is adopted; never a recommendation.",
    results: results.filter((r) => r.geography.level === "state").map((r) => ({
      id: r.id, kind: r.kind, label: r.label, block: r.block,
      strip: r.lenses.map((l) => ({ lens: l.id, label: l.name, outcome: l.status === "interim" ? INTERIM_UNCOLORED : l.status.replace("_", " "), basis: l.basis,
        fragile: (l.fragile?.length ?? 0) > 0, fragile_on: l.fragile ?? [] })),
      bottleneck: { lens: r.bottleneck.lens, label: r.bottleneck.name, red_lenses: r.bottleneck.red_lenses.map((x) => x.id),
        lens_band: r.bottleneck.lens ? checks.get(r.lenses.find((l) => l.id === r.bottleneck.lens)!.checks.find((e) => e.view === "colored" && e.color === "red")!.id)!.bands.red : null,
        check: r.bottleneck.lens ? r.lenses.find((l) => l.id === r.bottleneck.lens)!.checks.find((e) => e.view === "colored" && e.color === "red")!.id : null },
      checks: r.lenses.flatMap((l) => l.checks.filter((e) => e.view !== "not_applicable").map((e) => {
        const c = checks.get(e.id)!;
        return { lens: l.id, id: e.id, label: c.label, outcome: e.view === "colored" ? e.color : OUTCOME[e.view], value: typeof e.value === "number" ? e.value : null, units: c.units,
          lens_band: e.view === "colored" && e.color ? c.bands[e.color] : null, source: c.source.citation, source_kind: c.source.type.replace(/_/g, " "), ...(c.disclosure ? { disclosure: c.disclosure } : {}),
          ...(e.rollup && e.view === "colored" ? { homes_share: e.rollup.shares, mixed: e.rollup.mixed } : {}) };
      })),
      options_review: changesReview.startsWith("approved") ? "project mapping" : `project mapping, ${changesReview}`, options: r.bottleneck.options.map((o) => ({ lever: o.lever, label: o.name, status: o.status.replace(/_/g, " "),
        effect: o.effect?.homes ? { ...o.effect.homes, run: o.effect.run, pointer: o.effect.pointer, label: o.effect.label } : null, note: o.effect_note })),
      district_bottlenecks: { lower: counts(r.id, "lower"), upper: counts(r.id, "upper") },
      impact: r.impact ?? null,
      market_diagnostic: r.market_diagnostic ? { ...r.market_diagnostic, note: checks.get("market.five_year_balance")!.basis.no_input } : null,
    })),
  };
}

/** The benchmark blocks every state's run carries, with the products results.json gives them (V8). */
export const BENCHMARK_BLOCKS: Omit<Block, "id" | "run">[] = [
  { block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" },
  { block: "missing_middle_benchmark", kind: "scenario", label: "Missing-middle benchmark", product: "middle" },
  { block: "parking_benchmark", kind: "scenario", label: "Parking benchmark", product: "middle" },
  { block: "tod_benchmark", kind: "scenario", label: "Transit-area benchmark", product: "midrise" },
  { block: "fee_benchmark", kind: "scenario", label: "Fee benchmark", product: "middle" },
];

/**
 * V8: the five lenses for every state and DC from one run per state (<runs-dir>/<fips>/run_<fips>.json), state level,
 * with each lens's coverage (its basis and how many applicable checks had an input). A no-inspection state (D-157) is
 * withheld before its path is even formed: nothing is read, nothing computed.
 */
export function allStates(root: string, runsDir: string, cfg: { products: Record<string, Product>; market_stock?: string; states: Record<string, { law: Record<string, string | null> }> }) {
  const reg = loadRegister();
  const subsidies = leverSubsidies(root);
  const stock = loadMarketStock(root, cfg.market_stock);
  return Object.keys(STATE_ABBR).sort().map((fips) => {
    const abbr = STATE_ABBR[fips]!;
    if (MASKED_STATES.includes(fips)) return { state_fips: fips, abbr, status: "withheld until the no-inspection rule lifts (D-157)" as const };
    const f = join(runsDir, fips, `run_${fips}.json`);
    if (!existsSync(f)) return { state_fips: fips, abbr, status: "no run" as const };
    const lawCfg = cfg.states[fips]?.law ?? {};
    const law = (k: string) => (lawCfg[k] && existsSync(join(root, lawCfg[k]!)) ? join(root, lawCfg[k]!) : null);
    const inp = loadInputs({ run: f, lawReach: law("reach"), lawLoopholes: law("loopholes"), lawDurability: law("durability"), root });
    if (inp.record.masked || !inp.run) return { state_fips: fips, abbr, status: "withheld until the no-inspection rule lifts (D-157)" as const };
    const blocks = BENCHMARK_BLOCKS.map((b) => ({ ...b, id: `${abbr.toLowerCase()}.${b.block}`, run: abbr.toLowerCase() }));
    return { state_fips: fips, abbr, status: "computed" as const, run_id: inp.record.run_id ?? null,
      results: blocks.map((b) => {
        const s = reviewLenses(inp.run!, inp.law, reg, b, cfg.products, subsidies, stock?.doc ?? null)[0]!;
        return { id: s.id, label: s.label, strip: s.lenses.map((l) => ({ lens: l.id, status: l.status, basis: l.basis,
          coverage: { with_input: l.checks.filter((c) => !["no_input", "not_assessed", "not_applicable"].includes(c.view)).length, applicable: l.checks.filter((c) => c.view !== "not_applicable").length } })),
          bottleneck: findBottleneck(s).lens };
      }) };
  });
}

/** The published market stock measures (D-246), validated against their schema; null when absent. */
export function loadMarketStock(root: string, rel: string | undefined): { doc: Record<string, any>; source: { path: string; sha256: string } } | null {
  if (!rel || !existsSync(join(root, rel))) return null;
  const bytes = readFileSync(join(root, rel));
  const doc = JSON.parse(bytes.toString("utf8"));
  const errs = validate(SCHEMAS.marketStock, doc);
  if (errs.length) throw new Error(`${rel}: ${errs.slice(0, 3).join("; ")}`);
  return { doc, source: { path: rel, sha256: createHash("sha256").update(bytes).digest("hex") } };
}

export function main(argv: string[]): number {
  const [cmd, ...rest] = argv;
  const { values } = parseArgs({ args: rest, options: { run: { type: "string" }, "law-reach": { type: "string" }, "law-loopholes": { type: "string" }, "law-durability": { type: "string" }, out: { type: "string" }, root: { type: "string" }, state: { type: "string" }, "out-dir": { type: "string" }, results: { type: "string" }, publish: { type: "boolean" }, "runs-dir": { type: "string" }, "run-market-rule": { type: "boolean" }, check: { type: "boolean" } } });
  const root = resolve(values.root ?? ROOT);
  if (cmd === "inputs") {
    if (!values.run) { console.error("inputs: --run <run file> is required"); return 2; }
    const { record } = loadInputs({ run: values.run, lawReach: values["law-reach"], lawLoopholes: values["law-loopholes"], lawDurability: values["law-durability"], root });
    console.log(JSON.stringify(record, null, 1));
    return 0;
  }
  if (cmd === "thresholds-check") {
    const errs = registerErrors(loadRegister(), SCHEMAS as unknown as Record<string, Record<string, unknown>>);
    for (const e of errs) console.error("FAIL " + e);
    console.log(errs.length ? `threshold register: ${errs.length} problem(s)` : "threshold register: PASS");
    return errs.length ? 1 : 0;
  }
  if (cmd === "thresholds-md") {
    const out = resolve(values.out ?? join(root, "docs/LENSES-THRESHOLDS.md"));
    writeFileSync(out, registerMarkdown(loadRegister()));
    console.log(`wrote ${out}`);
    return 0;
  }
  if (cmd === "compute") {
    const cfg = JSON.parse(readFileSync(resolve(values.results ?? join(PKG, "results.json")), "utf8")) as { products: Record<string, Product>; market_stock?: string; states: Record<string, { abbr: string; law: Record<string, string | null>; runs: Record<string, string>; blocks: Block[] }> };
    const reg = loadRegister();
    const subsidies = leverSubsidies(root);
    const stock = loadMarketStock(root, cfg.market_stock);
    const levers = leverLibrary(root);
    const changes = JSON.parse(readFileSync(join(PKG, "changes.json"), "utf8")) as ChangesMap;
    const outDir = resolve(values["out-dir"] ?? join(root, "outputs/lenses"));
    mkdirSync(outDir, { recursive: true });
    for (const [fips, st] of Object.entries(cfg.states)) {
      if (values.state && values.state !== fips) continue;
      const law = (k: string) => (st.law[k] && existsSync(join(root, st.law[k]!)) ? join(root, st.law[k]!) : null);
      const loaded = Object.fromEntries(Object.entries(st.runs).map(([k, f]) => [k, loadInputs({ run: join(root, f), lawReach: law("reach"), lawLoopholes: law("loopholes"), lawDurability: law("durability"), root })]));
      const masked = Object.values(loaded).some((v) => v.record.masked);
      if (masked) {
        // D-157: a no-inspection state's run is not read and no lens is computed (D-237 amendment); the output names
        // the state and the inputs' hashes only, until the fresh cases are scored and Paul lifts the masking (lifted for WA, NC, MI and MT, D-284; the list is now empty).
        const out = join(outDir, `${st.abbr.toLowerCase()}.json`);
        writeFileSync(out, JSON.stringify({ kind: "glassbox.lens_results", lenses_package_version: PACKAGE_VERSION, register: reg.version, state_fips: fips, masked: true,
          view: "pass_fail_only", pass_fail: null, note: "withheld until the no-inspection rule lifts (D-157)",
          inputs: Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.record])) }) + "\n");
        console.log(`${st.abbr}: no-inspection state (D-157): withheld until the no-inspection rule lifts (D-157) -> ${out}`);
        continue;
      }
      const reviewAll = (r: Register) => st.blocks.flatMap((b) => reviewLenses(loaded[b.run]!.run!, loaded[b.run]!.law, r, b, cfg.products, subsidies, stock?.doc ?? null));
      // Approved rule (D-244): a colored lens is fragile when it changes anywhere within the approved ranges.
      const fr = fragility(reg, reviewAll);
      const reviewed = reviewAll(reg).map((r) => ({ ...r, lenses: r.lenses.map((l) => (fr.get(r.id)?.[l.id] ? { ...l, fragile: fr.get(r.id)![l.id]! } : l)) }));
      // V4: the bottleneck of every result and the levers that address it, with effects from the state's paired runs.
      const paired = new Map(st.blocks.filter((b) => b.kind !== "bill").map((b) => [b.block, { block: b, run: loaded[b.run]!.run! }]));
      // V5: the public impact summary on top of every state-level result; its numbers are re-read from the runs.
      const byId = new Map(st.blocks.map((b) => [b.id, b]));
      const results = reviewed.map((r) => ({ ...r, bottleneck: reviewBottleneck(r, levers, changes, paired),
        ...(r.geography.level === "state" ? { impact: publicImpact(loaded[byId.get(r.id)!.run]!.run!, byId.get(r.id)!, r),
          market_diagnostic: marketDiagnostic(loaded[byId.get(r.id)!.run]!.run!, byId.get(r.id)!, stock?.doc ?? null) } : {}) }));
      const problems = validateNumbers(results.map((r) => ("impact" in r ? r.impact : null)), Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.run!])));
      if (problems.length) { for (const p of problems) console.error(`FAIL ${p}`); return 1; }
      const doc = { kind: "glassbox.lens_results", lenses_package_version: PACKAGE_VERSION, register: reg.version, state_fips: fips,
        inputs: Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.record])), market_stock: stock?.source ?? null, results };
      const out = join(outDir, `${st.abbr.toLowerCase()}.json`);
      writeFileSync(out, JSON.stringify(doc) + "\n");
      if (values.publish) {
        const pub = join(root, "docs/generated/runs", `${st.abbr.toLowerCase()}_lenses.json`);
        writeFileSync(pub, JSON.stringify(publishDoc(fips, reg, Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.record.run_id ?? ""])), results, changes.review), null, 1) + "\n");
        console.log(`${st.abbr}: published ${pub}`);
      }
      const counts = { scenario: 0, bill: 0, lever: 0, county: 0, district: 0 } as Record<string, number>;
      for (const r of results) counts[r.kind]! += 1;
      console.log(`${st.abbr}: ${results.length} results (${Object.entries(counts).map(([k, n]) => `${n} ${k}`).join(", ")}) -> ${out}`);
      for (const r of results.filter((x) => x.geography.level === "state"))
        console.log(`  ${r.label}: ${r.lenses.map((l) => `${l.name} ${l.status === "interim" ? "interim, likely understated" : l.status.replace("_", " ")}${l.basis !== "full" ? ` (${l.basis})` : ""}`).join("; ")}. ${r.bottleneck.lens ? `Bottleneck: ${r.bottleneck.name}` : "No bottleneck"}`);
    }
    return 0;
  }
  if (cmd === "validate") {
    // V7: consistency, recompute equality, sanity cases, threshold sensitivity and the usability material, for the
    // unmasked states in results.json, plus the sanity runs in outputs/lenses/sanity when present (tuning cases, not blind).
    const cfg = JSON.parse(readFileSync(resolve(values.results ?? join(PKG, "results.json")), "utf8")) as { products: Record<string, Product>; market_stock?: string; states: Record<string, { abbr: string; law: Record<string, string | null>; runs: Record<string, string>; blocks: Block[] }> };
    const reg = loadRegister();
    const subsidies = leverSubsidies(root);
    const stock = loadMarketStock(root, cfg.market_stock);
    const sets: { fips: string; abbr: string; blocks: Block[]; loaded: Record<string, ReturnType<typeof loadInputs>> }[] = [];
    for (const [fips, st] of Object.entries(cfg.states)) {
      const law = (k: string) => (st.law[k] && existsSync(join(root, st.law[k]!)) ? join(root, st.law[k]!) : null);
      const loaded = Object.fromEntries(Object.entries(st.runs).map(([k, f]) => [k, loadInputs({ run: join(root, f), lawReach: law("reach"), lawLoopholes: law("loopholes"), lawDurability: law("durability"), root })]));
      if (Object.values(loaded).some((v) => v.record.masked)) continue; // D-157: withheld, never reviewed
      sets.push({ fips, abbr: st.abbr, blocks: st.blocks, loaded });
    }
    const review = (r: Register) => sets.flatMap((x) => x.blocks.flatMap((b) => reviewLenses(x.loaded[b.run]!.run!, x.loaded[b.run]!.law, r, b, cfg.products, subsidies, stock?.doc ?? null)));
    const base = review(reg);
    const h = (x: unknown) => createHash("sha256").update(JSON.stringify(x)).digest("hex");
    const recompute_identical = h(base) === h(review(reg));
    const cons = consistency(base);
    // Sanity cases (§7): tuning cases, not blind. Runs: outputs/lenses/sanity/<or|ca>/run_<fips>.json (node cli/run.ts).
    const sanityRun = (dir: string, fips: string) => { const f = join(root, "outputs/lenses/sanity", dir, `run_${fips}.json`); return existsSync(f) ? loadInputs({ run: f, root }) : null; };
    type Out = "pass" | "fail" | "not assessed" | "not part of the case";
    const ASSESSED = ["green", "yellow", "red"];
    // Per lens: pass, fail, or not assessed where the lens has no colored check yet (interim, not assessed, no input).
    const perLens = (r: Result | undefined, want: Record<string, "green" | "red">) => Object.fromEntries((r?.lenses ?? []).map((l): [string, Out] =>
      [l.id, !(l.id in want) ? "not part of the case" : !ASSESSED.includes(l.status) ? "not assessed" : l.status === want[l.id] ? "pass" : "fail"]));
    const fmtLens = (r: Result | undefined, pl: Record<string, Out>) => r ? r.lenses.map((l) => `${l.name} ${l.status.replace("_", " ")}${pl[l.id] === "not part of the case" ? "" : ` (${pl[l.id]})`}`).join(", ") : "not computed";
    const sanity: { case: string; expected: string; result: string; outcome: "pass" | "fail" | "not assessed"; per_lens: Record<string, Out>; run_id: string | null }[] = [];
    const or = sanityRun("or", "41");
    {
      const m = or?.run ? reviewLenses(or.run, or.law, reg, { id: "or.missing_middle_benchmark", run: "or", block: "missing_middle_benchmark", kind: "scenario", label: "Missing-middle benchmark", product: "middle" }, cfg.products, subsidies, stock?.doc ?? null)
        .find((r) => r.geography.level === "county" && r.geography.id === "41051") : undefined;
      const pl = perLens(m, { money: "red", builder: "red" });
      const vals = ["money", "builder"].map((k) => pl[k]);
      sanity.push({ case: "Portland missing middle (Multnomah County, OR, missing-middle benchmark)", expected: "Builder and/or Money red", result: m ? fmtLens(m, pl) : "no run (node cli/run.ts --state 41 --out-dir outputs/lenses/sanity/or)",
        outcome: !m || vals.every((v) => v === "not assessed") ? "not assessed" : vals.includes("pass") ? "pass" : "fail", per_lens: pl, run_id: or?.record.run_id ?? null });
    }
    const ca = sanityRun("ca", "06");
    {
      const s = ca?.run ? reviewLenses(ca.run, ca.law, reg, { id: "ca.adu_benchmark", run: "ca", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu", parking_rule: (cfg.states["42"]?.blocks.find((b) => b.block === "adu_benchmark") as Block | undefined)?.parking_rule }, cfg.products, subsidies, stock?.doc ?? null)[0] : undefined;
      const pl = perLens(s, { rules: "green", site: "green", market: "green", money: "green", builder: "green" });
      const assessed = Object.values(pl).filter((v) => v === "pass" || v === "fail");
      const passN = assessed.filter((v) => v === "pass").length;
      sanity.push({ case: "California ADUs, a strong market (statewide, ADU benchmark)", expected: "mostly green: more than half of the assessed lenses green", result: s ? `${fmtLens(s, pl)} (${passN} of ${assessed.length} assessed lenses green)` : "no run (node cli/run.ts --state 06 --out-dir outputs/lenses/sanity/ca)",
        outcome: !s || !assessed.length ? "not assessed" : passN * 2 > assessed.length ? "pass" : "fail", per_lens: pl, run_id: ca?.record.run_id ?? null });
    }
    {
      const vg = base.filter((r) => r.geography.level === "county" && r.lenses.flatMap((l) => l.checks).some((c) => c.id === "builder.value_gap" && c.value !== null && typeof c.value === "number" && c.value >= 0.05));
      const pls = vg.map((r) => perLens(r, { money: "red", builder: "red" }));
      const assessed = pls.filter((pl) => pl["money"] !== "not assessed" || pl["builder"] !== "not assessed");
      sanity.push({ case: "Value-gap counties (PA and NH county results whose cost exceeds value by 5% or more)", expected: "Money or Builder red",
        result: `${vg.length} counties; Money and Builder ${assessed.length ? "assessed in " + assessed.length : "not assessed in any (interim basis, uncolored)"}`,
        outcome: assessed.length ? (assessed.every((pl) => pl["money"] === "pass" || pl["builder"] === "pass") ? "pass" : "fail") : "not assessed", per_lens: { money: "not assessed", builder: "not assessed" }, run_id: null });
    }
    // D-246: the registered market-balance sanity rule, run once (validation/lenses/market_sanity_rule.json).
    const ruleFile = join(root, "validation/lenses/market_sanity_rule.json");
    let marketResult: Record<string, any> | null = null;
    const resultFile = join(root, "validation/lenses/market_sanity_result.json");
    // Run once (D-246): a recorded result is never overwritten.
    if (values["run-market-rule"] && existsSync(resultFile)) { console.error("market sanity rule: already run (validation/lenses/market_sanity_result.json); a result is never overwritten"); return 1; }
    if (existsSync(ruleFile) && stock && values["run-market-rule"]) {
      const rule = JSON.parse(readFileSync(ruleFile, "utf8"));
      const floor = rule.selection.size_floor.renter_units_at_least as number;
      const eligible = (stock.doc["counties"] as any[]).filter((c) => c.rental_vacancy_rate !== null && c.renter_units >= floor && c.geoid.slice(0, 2) !== "06" && !MASKED_STATES.includes(c.geoid.slice(0, 2)));
      const rates = eligible.map((c) => c.rental_vacancy_rate as number).sort((a, b) => a - b);
      const cut = rates[Math.max(0, Math.ceil(0.1 * rates.length) - 1)]!;
      const selected = eligible.filter((c) => c.rental_vacancy_rate <= cut);
      const runsDir = resolve(values["runs-dir"] ?? join(root, "outputs/lenses/states"));
      const byState = new Map<string, any>();
      const rows = selected.map((c) => {
        const fips = c.geoid.slice(0, 2);
        if (!byState.has(fips)) { const f = join(runsDir, fips, `run_${fips}.json`); const inp = existsSync(f) ? loadInputs({ run: f, root }) : null; byState.set(fips, inp?.record.masked ? null : inp?.run ?? null); }
        const run = byState.get(fips);
        const b = (run?.long_range_context?.counties as any[] | undefined)?.find((x) => String(x.geoid) === c.geoid)?.baseline?.balance_2027_2031;
        if (!run || typeof b?.p10 !== "number" || typeof b?.p90 !== "number") return { geoid: c.geoid, rental_vacancy_rate: c.rental_vacancy_rate, result: null };
        const lo = b.p10 - c.d_high, hi = b.p90 - c.d_low;
        return { geoid: c.geoid, rental_vacancy_rate: c.rental_vacancy_rate, run_id: run.run_id, flow: { p10: b.p10, p90: b.p90 }, d_low: c.d_low, d_high: c.d_high, gap_a: c.gap_a,
          range: { p10: lo, p90: hi }, shortage: hi < 0, flow_shortage: b.p90 < 0 };
      });
      const withResult = rows.filter((r) => r.result !== null);
      const short = withResult.filter((r: any) => r.shortage).length, flowShort = withResult.filter((r: any) => r.flow_shortage).length;
      const missingShare = rows.length ? (rows.length - withResult.length) / rows.length : 1;
      const share = withResult.length ? short / withResult.length : 0;
      const outcome = missingShare > 0.2 ? "not assessed" : share >= rule.expected.shortage_share_at_least ? "pass" : "fail";
      marketResult = { rule: "validation/lenses/market_sanity_rule.json", run_at: new Date().toISOString(),
        inputs_sha256: { rule: createHash("sha256").update(readFileSync(ruleFile)).digest("hex"), market_stock: stock.source.sha256 }, eligible: eligible.length, rental_vacancy_cut: cut, selected: rows.length,
        with_result: withResult.length, shortage: short, shortage_share: +share.toFixed(3), flow_only_shortage: flowShort, outcome, counties: rows,
        text: `${outcome}: ${short} of ${withResult.length} selected counties (${(100 * share).toFixed(0)}%) show shortage across the range under option D (rule: at least ${100 * rule.expected.shortage_share_at_least}%); ${rows.length} counties selected from ${eligible.length} eligible (rental vacancy at or below ${(100 * cut).toFixed(2)}%), ${rows.length - withResult.length} without a result; the flow balance alone shows shortage in ${flowShort}.` };
      writeFileSync(resultFile, JSON.stringify(marketResult, null, 1) + "\n");
    } else if (existsSync(resultFile)) marketResult = JSON.parse(readFileSync(resultFile, "utf8"));
    const sens = sensitivity(reg, review);
    const fr = fragility(reg, review);
    const fragile = { colored: 0, fragile: 0, by_lens: {} as Record<string, number> };
    for (const lenses of fr.values()) for (const [id, on] of Object.entries(lenses)) { fragile.colored++; if (on.length) { fragile.fragile++; fragile.by_lens[id] = (fragile.by_lens[id] ?? 0) + 1; } }
    const usability = base.filter((r) => r.geography.level === "state").map((r) => { const b = findBottleneck(r); return { id: r.id, label: r.label, strip: b.strip, sentence: b.sentence }; });
    const report = { kind: "glassbox.lens_validation", lenses_package_version: PACKAGE_VERSION, register: reg.version,
      runs: Object.fromEntries(sets.flatMap((x) => Object.entries(x.loaded).map(([k, v]) => [k, v.record.run_id ?? null]))),
      recompute_identical, consistency: { results: cons.results, green_with_red_check: cons.green_with_red_check.length, money_green_dscr_below_1: cons.money_green_dscr_below_1, builder_green_margin_below_0: cons.builder_green_margin_below_0 },
      sanity, sensitivity: sens, usability, fragile,
      market_rule: existsSync(join(root, "validation/lenses/market_sanity_rule.json")) ? { rule: JSON.parse(readFileSync(join(root, "validation/lenses/market_sanity_rule.json"), "utf8")), result: marketResult,
        diagnosis: existsSync(join(root, "validation/lenses/market_d_diagnosis.json")) ? (() => {
          const d = JSON.parse(readFileSync(join(root, "validation/lenses/market_d_diagnosis.json"), "utf8"));
          const p = d.proxy_deciles_2_3;
          return `household formation in tight rental counties is not below the national rate: it is at or above it in ${Math.round(100 * p.raw_lower_gap_below_zero)}% of the ${p.counties} decile 2-3 development counties, so the headship gap is zero there, and five-year permits keep the flow balance in surplus (median P90 ${Math.round(p.median_flow_p90_per_1000_homes)} per 1,000 homes). The measure cannot see county-level shortage: a design limit, not a code defect (not the zero floor: ${Math.round(100 * p.shortage_share_if_unfloored)}% unfloored; not the household data; not the 2000 benchmark: ${Math.round(100 * p.shortage_share_if_upper_gap_used)}% if used). Scope pushed 2026-10-21T18:43:04Z before looking, the 92 held out (validation/lenses/market_d_diagnosis_dev.json; tools/market-d-diagnosis.ts; validation/lenses/market_d_diagnosis.json). The check stays not assessed through model-freeze-3; no redesign, no further attempt.`;
        })() : null } : undefined };
    const outDir = resolve(values["out-dir"] ?? join(root, "outputs/lenses"));
    mkdirSync(outDir, { recursive: true });
    writeFileSync(join(outDir, "validation.json"), JSON.stringify(report, null, 1) + "\n");
    writeFileSync(resolve(values.out ?? join(root, "docs/LENSES-VALIDATION.md")), validationMarkdown(report));
    console.log(`validation: ${base.length} results; recompute identical: ${recompute_identical}; green with a red check: ${cons.green_with_red_check.length}; Money green with interim coverage below 1: ${cons.money_green_dscr_below_1.length}; Builder green with interim margin below 0: ${cons.builder_green_margin_below_0.length}; sanity ${sanity.map((s) => s.outcome).join(", ")}; ${sens.variants.length} sensitivity variants`);
    return 0;
  }
  if (cmd === "f5-bundle") {
    // the stored lever runs: outputs/levers (lever-grid.ts) or a copy in outputs/lenses/levers
    const runsDir = resolve(values["runs-dir"] ?? [join(root, "outputs/levers"), join(root, "outputs/lenses/levers")].find((d) => existsSync(join(d, "official_current/run_42.json"))) ?? join(root, "outputs/levers"));
    const outDir = resolve(values["out-dir"] ?? join(root, "app/public/bundles/pa/lenses"));
    const t0 = Date.now();
    const b = buildF5(f5Inputs(root, runsDir, loadRegister(), leverSubsidies(root)));
    const files = serialize(b);
    if (values.check) {
      const bad = [...files].filter(([k, v]) => !existsSync(join(outDir, k)) || readFileSync(join(outDir, k), "utf8") !== v).map(([k]) => k);
      console.log(bad.length ? `f5-bundle: ${bad.length} of ${files.size} files differ (first: ${bad.slice(0, 5).join(", ")})` : `f5-bundle: all ${files.size} files recompute identically`);
      return bad.length ? 1 : 0;
    }
    for (const k of ["state", "county", "house", "senate", "municipality"]) rmSync(join(outDir, k), { recursive: true, force: true });
    let bytes = 0;
    for (const [k, v] of files) { mkdirSync(dirname(join(outDir, k)), { recursive: true }); writeFileSync(join(outDir, k), v); bytes += Buffer.byteLength(v); }
    writeFileSync(join(PKG, "f5-record.json"), JSON.stringify({ ...b.record, files: files.size, bytes }, null, 1) + "\n");
    console.log(`f5-bundle: ${files.size} files, ${(bytes / 1e6).toFixed(1)} MB, ${b.record.results} results, ${b.record.fragility_variants} fragility variants, ${((Date.now() - t0) / 1000).toFixed(0)} s -> ${outDir}`);
    const st = b.files.get("state/42.json")!;
    for (const [pid, r] of Object.entries(st.results as Record<string, { settings: Record<string, { strip: { lens: string; outcome: string; fragile: boolean }[]; bottleneck: { text: string } }> }>)) {
      const o = r.settings["official"]!;
      console.log(`  ${pid}: ${o.strip.map((x) => `${x.lens} ${x.outcome}${x.fragile ? " (fragile)" : ""}`).join(", ")}. ${o.bottleneck.text}`);
    }
    return 0;
  }
  if (cmd === "unmasked-states") {
    // The state FIPS codes a run may be made for (every state and DC, less the no-inspection states; D-157).
    console.log(Object.keys(STATE_ABBR).sort().filter((f) => !MASKED_STATES.includes(f)).join("\n"));
    return 0;
  }
  if (cmd === "all-states") {
    const cfg = JSON.parse(readFileSync(resolve(values.results ?? join(PKG, "results.json")), "utf8"));
    const rows = allStates(root, resolve(values["runs-dir"] ?? join(root, "outputs/lenses/states")), cfg);
    const outDir = resolve(values["out-dir"] ?? join(root, "outputs/lenses"));
    mkdirSync(outDir, { recursive: true });
    writeFileSync(join(outDir, "all_states.json"), JSON.stringify({ kind: "glassbox.lens_all_states", lenses_package_version: PACKAGE_VERSION, register: loadRegister().version, states: rows }) + "\n");
    const n = (s: string) => rows.filter((r) => r.status === s).length;
    console.log(`all states: ${n("computed")} computed, ${n("no run")} with no run, ${rows.length - n("computed") - n("no run")} withheld (D-157) -> ${join(outDir, "all_states.json")}`);
    return 0;
  }
  if (cmd === "status") {
    const model = existsSync(join(root, "cli/run.ts")) && existsSync(join(root, "model/src"));
    const law = existsSync(join(root, "packages/law/package.json"));
    console.log(`lenses package ${PACKAGE_VERSION}; model: ${model ? "present" : "not present"}; law package: ${law ? "present" : "not present"}; turbocharger: not adopted (Money and Builder on interim basis)`);
    return 0;
  }
  console.error("usage: cli.ts inputs|thresholds-check|thresholds-md|status (see the header of packages/lenses/src/cli.ts)");
  return 2;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) process.exitCode = main(process.argv.slice(2));
