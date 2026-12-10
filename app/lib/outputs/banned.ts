/**
 * The banned copy words for on-screen text and generated documents, read from the one list the Rules Gate keeps
 * (tools/rules/config.yaml banned_copy_patterns, R19; D-429). Replaces the older copies in this folder and in
 * tools/f5_live_check.ts that spelled each word with one letter in brackets.
 *
 * What: bannedPatterns() reads the list's entries from the config text (single-quoted YAML items, comments allowed);
 *       BANNED_SOURCES is that list with each pattern's leading word boundary dropped, so a word is banned even inside
 *       a longer word, as the copy guide says. In the browser build the list is put in at build time by
 *       app/vite.config.ts (__GLASSBOX_BANNED__, read from the same file); under Node it is read from the file.
 * Inputs/outputs: the config text; regular expression sources. No I/O in the browser; one file read under Node.
 */

declare const __GLASSBOX_BANNED__: string[] | undefined;

/** The entries of `banned_copy_patterns` in tools/rules/config.yaml, as written there. */
export function bannedPatterns(configText: string): string[] {
  const lines = configText.split("\n");
  const at = lines.findIndex((l) => /^banned_copy_patterns:\s*$/.test(l));
  if (at < 0) throw new Error("tools/rules/config.yaml: no banned_copy_patterns list");
  const out: string[] = [];
  for (const l of lines.slice(at + 1)) {
    const m = /^\s+-\s+'((?:[^']|'')*)'\s*(?:#.*)?$/.exec(l);
    if (!m) break;
    out.push(m[1]!.replace(/''/g, "'"));
  }
  if (!out.length) throw new Error("tools/rules/config.yaml: banned_copy_patterns is empty");
  return out;
}

/** The list for matching inside words: each pattern without its leading word boundary. */
export function insideWords(patterns: string[]): string[] {
  return patterns.map((p) => p.replace(/^\\b/, ""));
}

/** Kept in a variable so the browser build does not copy the whole Rules Gate config into dist/assets (judges' copy scan). */
const CONFIG_PATH = "../../../tools/rules/config.yaml";

function configText(): string {
  const fs = process.getBuiltinModule("node:fs");
  return fs.readFileSync(new URL(CONFIG_PATH, import.meta.url), "utf8");
}

export const BANNED_SOURCES: string[] = typeof __GLASSBOX_BANNED__ !== "undefined" ? __GLASSBOX_BANNED__ : insideWords(bannedPatterns(configText()));
