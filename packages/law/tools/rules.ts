/**
 * The law package's own rules check (LAW-MOTOR-BUILD.md §1.1, §2, §10), run by `make test` and `make rules-check`.
 *
 * What:   L1 banned words (CLAUDE.md §18 / Rules Gate R19) in every text file of packages/law and pipeline/law;
 *         L2 email addresses: only the project address may appear;
 *         L3 neutrality: no vote-counting, persuasion or legislator-targeting language in data and fixtures;
 *         L4 terms first: every acquisition source in pipeline/law/sources.json records its terms and robots check
 *            and an access decision (automated, limited or not_used); only automated sources list downloads.
 * Why:    The package keeps its own checks so it can change while the model is frozen.
 * Usage:  node packages/law/tools/rules.ts [--root <repo>]   (exit 1 on any failure)
 */

import { existsSync, readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, join, relative, resolve, sep } from "node:path";
import { parseArgs } from "node:util";
import { fileURLToPath } from "node:url";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");

// Built from parts so this file does not trip the checks it defines.
const j = (...p: string[]) => p.join("");
// Matched inside words too (e.g. a word that merely contains one of them still fails).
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
const TEXT = [".ts", ".md", ".json", ".py", ".yaml", ".yml", ".txt"];

function walk(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    if (n === "node_modules" || n === "__pycache__" || n.startsWith(".")) return [];
    return statSync(p).isDirectory() ? walk(p) : TEXT.some((e) => n.endsWith(e)) ? [p] : [];
  });
}

/** Failures for one text: banned words, non-project emails and (for data) neutrality wording. */
export function textFailures(text: string, where: string, data: boolean): string[] {
  const out: string[] = [];
  text.split("\n").forEach((line, i) => {
    for (const rx of BANNED) { const m = rx.exec(line); if (m) out.push(`${where}:${i + 1}: banned word "${m[0]}" (R19; say "model", "estimate", "method")`); }
    for (const m of line.matchAll(EMAIL)) if (!ALLOWED_EMAILS.has(m[0].toLowerCase())) out.push(`${where}:${i + 1}: email address not allowed (R5/R13)`);
    if (data) for (const rx of NEUTRALITY) { const m = rx.exec(line); if (m) out.push(`${where}:${i + 1}: not neutral ("${m[0]}"): effects and tradeoffs only`); }
  });
  return out;
}

/** L4: each source records terms, robots and an access decision; limited sources list nothing to download. */
export function sourceFailures(doc: { sources?: Record<string, unknown>[] }, where: string): string[] {
  const out: string[] = [];
  for (const s of doc.sources ?? []) {
    const id = String(s["id"] ?? "?");
    for (const k of ["publisher", "terms_url", "terms_checked", "terms_summary", "robots_url", "robots_checked", "robots_result", "access"]) {
      if (s[k] === undefined || s[k] === null || s[k] === "") out.push(`${where}: source ${id} has no ${k} (terms are recorded before any download)`);
    }
    if (!["automated", "limited", "not_used"].includes(String(s["access"]))) out.push(`${where}: source ${id}: access must be automated, limited or not_used`);
    if (s["access"] !== "automated" && !s["limited_reason"]) out.push(`${where}: source ${id} is ${s["access"]} without a limited_reason`);
    if (s["access"] !== "automated" && Array.isArray(s["downloads"]) && (s["downloads"] as unknown[]).length) out.push(`${where}: source ${id} is ${s["access"]} but lists downloads`);
    // An automated source has a reviewed terms excerpt hash, or terms_url "none" (no terms page exists) with a summary saying where it looked.
    if (s["access"] === "automated" && s["terms_url"] !== "none" && !/^[0-9a-f]{64}$/.test(String(s["terms_page_sha256"] ?? ""))) out.push(`${where}: source ${id} has no terms_page_sha256 (the reviewed terms excerpt)`);
  }
  return out;
}

export function run(root: string): string[] {
  const files = [...walk(join(root, "packages", "law")), ...walk(join(root, "pipeline", "law"))];
  const fails: string[] = [];
  for (const f of files) {
    const rel = relative(root, f);
    if (rel === join("packages", "law", "tools", "rules.ts")) continue;
    const data = rel.split(sep).includes("fixtures") || (rel.startsWith(join("pipeline", "law")) && /\.(json|ya?ml|txt)$/.test(rel));
    fails.push(...textFailures(readFileSync(f, "utf8"), rel, data));
  }
  const srcPath = join(root, "pipeline", "law", "sources.json");
  if (existsSync(srcPath)) fails.push(...sourceFailures(JSON.parse(readFileSync(srcPath, "utf8")), relative(root, srcPath)));
  return fails;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values } = parseArgs({ options: { root: { type: "string" } } });
  const fails = run(resolve(values.root ?? join(PKG, "../..")));
  for (const f of fails) console.error("FAIL " + f);
  console.log(fails.length ? `law rules: ${fails.length} failure(s)` : "law rules: PASS (banned words, emails, neutrality, terms recorded)");
  process.exitCode = fails.length ? 1 : 0;
}
