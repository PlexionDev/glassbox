/**
 * The lenses package's own rules check (LENSES-MOTOR-BUILD.md §4–5), run by `make test` and `make rules-check`.
 *
 * What:   V1 banned words (CLAUDE.md §18 / Rules Gate R19) in every text file of packages/lenses and in
 *            docs/LENSES-*.md, matched inside words as the law package does;
 *         V2 email addresses: only the project address may appear;
 *         V3 neutrality: no vote-counting, persuasion or legislator-targeting language anywhere in the package;
 *         V4 threshold register: thresholds.yaml passes its checks, and docs/LENSES-THRESHOLDS.md is the copy the
 *            package generates from it.
 * Why:    The package keeps its own checks so it can change while the model is frozen.
 * Usage:  node packages/lenses/tools/rules.ts [--root <repo>]   (exit 1 on any failure)
 */

import { existsSync, readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { parseArgs } from "node:util";
import { fileURLToPath } from "node:url";
import { SCHEMAS } from "../src/inputs.ts";
import { loadRegister, registerErrors, registerMarkdown } from "../src/thresholds.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");

// Built from parts so this file does not trip the checks it defines.
const j = (...p: string[]) => p.join("");
export const BANNED: RegExp[] = [
  new RegExp(j("AI[- ]pow", "ered"), "i"), new RegExp(j("algo", "rithm\\w*"), "i"), new RegExp(j("eng", "ine"), "i"),
  new RegExp(j("black[- ]b", "ox\\w*"), "i"), new RegExp(j("propri", "etary"), "i"), new RegExp(j("pre", "dict\\w*"), "i"),
  new RegExp(j("guaran", "tee\\w*"), "i"), new RegExp(j("mag", "ic\\w*"), "i"), new RegExp(j("sma", "rt\\w*"), "i"),
];
export const NEUTRALITY: RegExp[] = [
  new RegExp(j("\\bpersua", "\\w*"), "i"), new RegExp(j("\\bvote (count|whip|strat", ")\\w*"), "i"), new RegExp(j("\\bwhip ", "count\\w*"), "i"),
  new RegExp(j("\\btarget(ing|ed)? (legislators?|members?|senators?|representatives?", ")\\b"), "i"), new RegExp(j("\\bswing ", "(vote|district)s?\\b"), "i"),
];
const AT = String.fromCharCode(64);
const EMAIL = new RegExp(j("[A-Za-z0-9._%+-]+", AT, "[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)*\\.[A-Za-z]{2,}"), "g");
const ALLOWED_EMAILS = new Set([j("paul", AT, "plexion.com")]);
const TEXT = [".ts", ".md", ".json", ".yaml", ".yml", ".txt"];

function walk(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    if (n === "node_modules" || n.startsWith(".")) return [];
    return statSync(p).isDirectory() ? walk(p) : TEXT.some((e) => n.endsWith(e)) ? [p] : [];
  });
}

/** Failures for one text: banned words, non-project emails and neutrality wording. */
export function textFailures(text: string, where: string): string[] {
  const out: string[] = [];
  text.split("\n").forEach((line, i) => {
    for (const rx of BANNED) { const m = rx.exec(line); if (m) out.push(`${where}:${i + 1}: banned word "${m[0]}" (R19; say "model", "estimate", "method")`); }
    for (const m of line.matchAll(EMAIL)) if (!ALLOWED_EMAILS.has(m[0].toLowerCase())) out.push(`${where}:${i + 1}: email address not allowed (R5/R13)`);
    for (const rx of NEUTRALITY) { const m = rx.exec(line); if (m) out.push(`${where}:${i + 1}: not neutral ("${m[0]}"): feasibility and tradeoffs only`); }
  });
  return out;
}

export function run(root: string): string[] {
  const docs = existsSync(join(root, "docs")) ? readdirSync(join(root, "docs")).filter((n) => /^LENSES-.*\.md$/.test(n)).map((n) => join(root, "docs", n)) : [];
  const files = [...walk(join(root, "packages", "lenses")), ...docs];
  const fails: string[] = [];
  for (const f of files) {
    const rel = relative(root, f);
    if (rel === join("packages", "lenses", "tools", "rules.ts")) continue;
    fails.push(...textFailures(readFileSync(f, "utf8"), rel));
  }
  const reg = loadRegister();
  fails.push(...registerErrors(reg, SCHEMAS as unknown as Record<string, Record<string, unknown>>).map((e) => `packages/lenses/thresholds.yaml: ${e}`));
  const mdPath = join(root, "docs", "LENSES-THRESHOLDS.md");
  if (existsSync(join(root, "docs")) && (!existsSync(mdPath) || readFileSync(mdPath, "utf8") !== registerMarkdown(reg)))
    fails.push("docs/LENSES-THRESHOLDS.md is not the copy generated from thresholds.yaml (run: node packages/lenses/src/cli.ts thresholds-md)");
  return fails;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values } = parseArgs({ options: { root: { type: "string" } } });
  const fails = run(resolve(values.root ?? join(PKG, "../..")));
  for (const f of fails) console.error("FAIL " + f);
  console.log(fails.length ? `lenses rules: ${fails.length} failure(s)` : "lenses rules: PASS (banned words, emails, neutrality, threshold register)");
  process.exitCode = fails.length ? 1 : 0;
}
