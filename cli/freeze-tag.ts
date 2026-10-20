/**
 * The model freeze tag (D-229).
 *
 * What:   The freeze tag is an annotated git tag named model-freeze-<n> (digits only; a candidate tag such as
 *         model-freeze-candidate-1 is not a freeze) pointing at HEAD. Steps that may run only on the frozen model
 *         (the locked ADU set's one-time score, the freeze-time regeneration) call `requireFreezeTag` before reading
 *         anything else. The Python twin is pipeline/freeze_tag.py.
 */

import { execFileSync } from "node:child_process";

export const FREEZE_TAG = /^model-freeze-\d+$/;

/** The annotated model-freeze-<n> tag on HEAD, or null (lightweight and candidate tags do not count). */
export function freezeTagAtHead(cwd = "."): string | null {
  const git = (...a: string[]) => execFileSync("git", a, { cwd, encoding: "utf8" }).trim();
  const head = git("rev-parse", "HEAD");
  for (const line of git("for-each-ref", "refs/tags/model-freeze-*", "--format=%(objecttype) %(*objectname) %(refname:short)").split("\n")) {
    const [type, target, name] = line.split(" ");
    if (type === "tag" && target === head && name && FREEZE_TAG.test(name)) return name;
  }
  return null;
}

/** Code and inputs that make the published numbers: the freeze regeneration rewrites published outputs, never these. */
export const CODE_PATHS = ["model", "cli", "assumptions", "bills", "levers", "pipeline", "packages", "app/scripts", "app/lib", "app/src"];

/** No tracked file differs from HEAD (untracked files are ignored); with `paths`, only under those paths. */
export function treeClean(cwd = ".", paths: string[] = []): boolean {
  return execFileSync("git", ["status", "--porcelain", "--untracked-files=no", "--", ...paths], { cwd, encoding: "utf8" }).trim() === "";
}

/** The freeze tag, only when HEAD carries it and no tracked file differs from it (a dirty tree is not the frozen model). */
export function requireFreezeTag(what: string, cwd = "."): string {
  const t = freezeTagAtHead(cwd);
  if (!t) throw new Error(`${what}: refused until the freeze tag exists (an annotated model-freeze-<n> tag on HEAD; candidate tags do not count; D-229)`);
  if (!treeClean(cwd)) throw new Error(`${what}: refused: tracked files differ from the freeze commit ${t} (commit or discard them; D-229)`);
  return t;
}
