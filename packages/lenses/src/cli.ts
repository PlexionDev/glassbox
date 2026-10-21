/**
 * Command line of the lenses package (LENSES-MOTOR-BUILD.md).
 *
 * Usage:  node packages/lenses/src/cli.ts inputs --run <run file> [--law-reach f] [--law-loopholes f] [--law-durability f]
 *           prints the input record (schemas/lens-inputs.schema.json): what a lens review would read and each lens's basis
 *         node packages/lenses/src/cli.ts thresholds-check     checks thresholds.yaml (exit 1 on any problem)
 *         node packages/lenses/src/cli.ts thresholds-md [--out <file>]   writes the readable register (default docs/LENSES-THRESHOLDS.md)
 *         node packages/lenses/src/cli.ts status               package version and whether the model and law package are present
 *         node packages/lenses/src/cli.ts compute [--state 42|33] [--out-dir outputs/lenses]
 *           all five lenses for every result block in results.json (the state, each county and district), from the
 *           published full runs and law outputs it names -> outputs/lenses/<abbr>.json
 * Reads only published outputs; writes the readable register (thresholds-md) and the lens results (compute) only.
 */

import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { loadInputs, PACKAGE_VERSION, SCHEMAS } from "./inputs.ts";
import { loadRegister, registerErrors, registerMarkdown } from "./thresholds.ts";
import { reviewLenses, type Block, type Product, type Subsidy } from "./lenses.ts";
import { reviewBottleneck, type ChangesMap, type Lever } from "./bottleneck.ts";
import { publicImpact, validateNumbers } from "./impact.ts";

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

export function main(argv: string[]): number {
  const [cmd, ...rest] = argv;
  const { values } = parseArgs({ args: rest, options: { run: { type: "string" }, "law-reach": { type: "string" }, "law-loopholes": { type: "string" }, "law-durability": { type: "string" }, out: { type: "string" }, root: { type: "string" }, state: { type: "string" }, "out-dir": { type: "string" }, results: { type: "string" } } });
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
    const cfg = JSON.parse(readFileSync(resolve(values.results ?? join(PKG, "results.json")), "utf8")) as { products: Record<string, Product>; states: Record<string, { abbr: string; law: Record<string, string | null>; runs: Record<string, string>; blocks: Block[] }> };
    const reg = loadRegister();
    const subsidies = leverSubsidies(root);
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
        // the state and the inputs' hashes only, until the fresh cases are scored and Paul lifts the masking.
        const out = join(outDir, `${st.abbr.toLowerCase()}.json`);
        writeFileSync(out, JSON.stringify({ kind: "glassbox.lens_results", lenses_package_version: PACKAGE_VERSION, register: reg.version, state_fips: fips, masked: true,
          view: "pass_fail_only", pass_fail: null, note: "withheld until the no-inspection rule lifts (D-157)",
          inputs: Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.record])) }) + "\n");
        console.log(`${st.abbr}: no-inspection state (D-157): withheld until the no-inspection rule lifts (D-157) -> ${out}`);
        continue;
      }
      const reviewed = st.blocks.flatMap((b) => reviewLenses(loaded[b.run]!.run!, loaded[b.run]!.law, reg, b, cfg.products, subsidies));
      // V4: the bottleneck of every result and the levers that address it, with effects from the state's paired runs.
      const paired = new Map(st.blocks.filter((b) => b.kind !== "bill").map((b) => [b.block, { block: b, run: loaded[b.run]!.run! }]));
      // V5: the public impact summary on top of every state-level result; its numbers are re-read from the runs.
      const byId = new Map(st.blocks.map((b) => [b.id, b]));
      const results = reviewed.map((r) => ({ ...r, bottleneck: reviewBottleneck(r, levers, changes, paired),
        ...(r.geography.level === "state" ? { impact: publicImpact(loaded[byId.get(r.id)!.run]!.run!, byId.get(r.id)!, r) } : {}) }));
      const problems = validateNumbers(results.map((r) => ("impact" in r ? r.impact : null)), Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.run!])));
      if (problems.length) { for (const p of problems) console.error(`FAIL ${p}`); return 1; }
      const doc = { kind: "glassbox.lens_results", lenses_package_version: PACKAGE_VERSION, register: reg.version, state_fips: fips,
        inputs: Object.fromEntries(Object.entries(loaded).map(([k, v]) => [k, v.record])), results };
      const out = join(outDir, `${st.abbr.toLowerCase()}.json`);
      writeFileSync(out, JSON.stringify(doc) + "\n");
      const counts = { scenario: 0, bill: 0, lever: 0, county: 0, district: 0 } as Record<string, number>;
      for (const r of results) counts[r.kind]! += 1;
      console.log(`${st.abbr}: ${results.length} results (${Object.entries(counts).map(([k, n]) => `${n} ${k}`).join(", ")}) -> ${out}`);
      for (const r of results.filter((x) => x.geography.level === "state"))
        console.log(`  ${r.label}: ${r.lenses.map((l) => `${l.name} ${l.status === "interim" ? "interim, likely understated" : l.status.replace("_", " ")}${l.basis !== "full" ? ` (${l.basis})` : ""}`).join("; ")}. ${r.bottleneck.lens ? `Bottleneck: ${r.bottleneck.name}` : "No bottleneck"}`);
    }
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
