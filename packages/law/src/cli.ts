/**
 * Command line of the law package (runs with or without the forecasting model present).
 *
 * What:   levers <doc.json>                        check a lever-settings document; print the model command it maps to
 *         bundle <run.json> [--levers <doc.json>] [--out <file>]   run-bundle reference from a model run file
 *         impact [<bundle.json>]                   impact section ("impact not computed" without a bundle)
 *         status                                   package version, model pin, whether a model is present and matches it
 *         snapshot [<snapshot.json>]               check a law snapshot (schema, citations, provenance, coverage tier) and
 *                                                  print its coverage; default: the latest Pennsylvania snapshot
 *                                                  (data/law/pa/latest.json), else the committed fixture
 * Why:    The law package works standalone (LAW-MOTOR-BUILD.md §1.2); the model is reached only through documents.
 * Usage:  node packages/law/src/cli.ts <command> ...
 */

import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { checkSnapshot } from "./corpus.ts";
import { checkLeverSettings, impactSection, MODEL_PIN, PACKAGE_VERSION, runBundleFromRunFile, toModelCommand, type LeverSettings, type RunBundleRef } from "./contract.ts";

const readJson = (p: string): unknown => JSON.parse(readFileSync(p, "utf8"));

/** SHA-256 (first 16 hex) of <root>/model/src/*.ts, the way a run file's model_code_sha256 is made; null if absent. */
export function modelCodeHash(root: string): string | null {
  const dir = join(root, "model", "src");
  if (!existsSync(dir)) return null;
  const h = createHash("sha256");
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".ts")).sort()) h.update(readFileSync(join(dir, f)));
  return h.digest("hex").slice(0, 16);
}

export function main(argv: string[]): number {
  const [cmd, ...rest] = argv;
  const { values, positionals } = parseArgs({ args: rest, allowPositionals: true, options: { levers: { type: "string" }, out: { type: "string" }, root: { type: "string" } } });
  const USAGE = "usage: node packages/law/src/cli.ts levers <doc.json> | bundle <run.json> [--levers <doc.json>] [--out <file>] | impact [<bundle.json>] | status [--root <repo>] | snapshot [<snapshot.json>]";
  if ((cmd === "levers" || cmd === "bundle") && !positionals[0]) { console.error(USAGE); return 2; }
  for (const f of [positionals[0], values.levers]) if (f && !existsSync(f)) { console.error(`no such file: ${f}`); return 2; }
  if (cmd === "levers") {
    const doc = readJson(positionals[0]!);
    const errs = checkLeverSettings(doc);
    if (errs.length) { console.error(errs.join("\n")); return 1; }
    console.log(toModelCommand(doc as LeverSettings));
    return 0;
  }
  if (cmd === "bundle") {
    const ref = runBundleFromRunFile(readJson(positionals[0]!) as Record<string, unknown>, values.levers ? readJson(values.levers) as LeverSettings : undefined);
    const text = JSON.stringify(ref, null, 2) + "\n";
    if (values.out) writeFileSync(values.out, text); else process.stdout.write(text);
    return 0;
  }
  if (cmd === "impact") {
    console.log(impactSection(positionals[0] ? readJson(positionals[0]) as RunBundleRef : null).join("\n"));
    return 0;
  }
  if (cmd === "snapshot") {
    const root = resolve(values.root ?? fileURLToPath(new URL("../../../", import.meta.url)));
    const latest = join(root, "data/law/pa/latest.json");
    const path = positionals[0] ?? (existsSync(latest) ? join(root, "data/law/pa", (readJson(latest) as { snapshot: string }).snapshot)
      : fileURLToPath(new URL("../fixtures/pa/snapshot_fixture.json", import.meta.url)));
    const snap = readJson(path) as { jurisdiction: { name: string }; snapshot_date: string; fixture?: boolean; coverage: { tier: string; items: Record<string, { status: string; note: string }> }; records: Record<string, unknown[]> };
    const errs = checkSnapshot(snap);
    console.log(`${snap.jurisdiction.name} law snapshot ${snap.snapshot_date}${snap.fixture ? " (FIXTURE)" : ""}: ${Object.entries(snap.records).map(([k, v]) => `${v.length} ${k}`).join(", ")}`);
    console.log(`coverage: ${snap.coverage.tier}`);
    for (const [k, v] of Object.entries(snap.coverage.items)) console.log(`  ${k}: ${v.status} (${v.note})`);
    if (errs.length) { console.error(errs.join("\n")); return 1; }
    console.log("checks: schema, citations, provenance, coverage tier PASS");
    return 0;
  }
  if (cmd === "status") {
    const root = resolve(values.root ?? fileURLToPath(new URL("../../../", import.meta.url)));
    const found = modelCodeHash(root);
    console.log(`law package ${PACKAGE_VERSION}; tested against model code ${MODEL_PIN.model_code_sha256} (commit ${MODEL_PIN.integration_commit}, ${MODEL_PIN.tested})`);
    console.log(found === null ? "model: not present (law package runs standalone; impact not computed)"
      : found === MODEL_PIN.model_code_sha256 ? `model: present, code ${found} (matches the pin)` : `model: present, code ${found} (differs from the pin)`);
    return 0;
  }
  console.error(USAGE);
  return 2;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) process.exitCode = main(process.argv.slice(2));
