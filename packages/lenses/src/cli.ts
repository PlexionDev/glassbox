/**
 * Command line of the lenses package (LENSES-MOTOR-BUILD.md).
 *
 * Usage:  node packages/lenses/src/cli.ts inputs --run <run file> [--law-reach f] [--law-loopholes f] [--law-durability f]
 *           prints the input record (schemas/lens-inputs.schema.json): what a lens review would read and each lens's basis
 *         node packages/lenses/src/cli.ts thresholds-check     checks thresholds.yaml (exit 1 on any problem)
 *         node packages/lenses/src/cli.ts thresholds-md [--out <file>]   writes the readable register (default docs/LENSES-THRESHOLDS.md)
 *         node packages/lenses/src/cli.ts status               package version and whether the model and law package are present
 * Reads only published outputs; writes nothing but the readable register.
 */

import { existsSync, realpathSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { loadInputs, PACKAGE_VERSION, SCHEMAS } from "./inputs.ts";
import { loadRegister, registerErrors, registerMarkdown } from "./thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");

export function main(argv: string[]): number {
  const [cmd, ...rest] = argv;
  const { values } = parseArgs({ args: rest, options: { run: { type: "string" }, "law-reach": { type: "string" }, "law-loopholes": { type: "string" }, "law-durability": { type: "string" }, out: { type: "string" }, root: { type: "string" } } });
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
