/**
 * E-188 refusing reader for the back-test (docs/FREEZE-4-REGISTRATION.md section 6; D-326): the rule of
 * pipeline/e188_unlock.py, line for line (tests/python/test_e188.py checks the two agree on the same cases).
 *
 * What:   The confirmation origins 1995 to 2004 (and the pool origin 1994 before them) are refused unless
 *         validation/accuracy/e188_scoring_unlock.json exists, names experiment E-188 and a decision (D-nnn), names a
 *         40-hex merge commit that exists and is an ancestor of HEAD, and carries the current SHA-256 of the
 *         registration and of the protocol (equal to the registration's protocol_sha256).
 * Why:    The confirmation set is scored once, at the scoring commit; nothing may compute an error there before.
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const E188_UNLOCK = "validation/accuracy/e188_scoring_unlock.json";
const REG = "validation/accuracy/e188_registration.json";
const PROTOCOL = "validation/protocol_v2.json";
const sha = (f: string) => createHash("sha256").update(readFileSync(f)).digest("hex");
const git = (root: string, args: string[]) => { try { execFileSync("git", ["-C", root, ...args], { stdio: "ignore" }); return true; } catch { return false; } };

/** undefined if the scoring unlock is valid, else why not. */
export function e188UnlockProblem(root = "."): string | undefined {
  const f = join(root, E188_UNLOCK);
  if (!existsSync(f)) return `${E188_UNLOCK} does not exist`;
  let rec: Record<string, unknown>;
  try { rec = JSON.parse(readFileSync(f, "utf8")) as Record<string, unknown>; } catch { return `${E188_UNLOCK} is not JSON`; }
  const merge = String(rec.merge_sha ?? "");
  if (rec.experiment !== "E-188") return "unlock does not name experiment E-188";
  if (!/^D-\d{3}$/.test(String(rec.decision ?? ""))) return "unlock has no decision record (D-nnn)";
  if (!/^[0-9a-f]{40}$/.test(merge)) return "unlock merge_sha is not a 40-hex commit";
  const reg = JSON.parse(readFileSync(join(root, REG), "utf8")) as { protocol_sha256?: string };
  if (rec.registration_sha256 !== sha(join(root, REG))) return "unlock registration_sha256 is not the registration file's SHA-256";
  if (rec.protocol_sha256 !== sha(join(root, PROTOCOL)) || rec.protocol_sha256 !== reg.protocol_sha256) return "unlock protocol_sha256 does not match the protocol file and the registration";
  if (!git(root, ["cat-file", "-e", `${merge}^{commit}`])) return "unlock merge_sha is not a commit in this repository";
  if (!git(root, ["merge-base", "--is-ancestor", merge, "HEAD"])) return "unlock merge_sha is not an ancestor of HEAD (not the current merge)";
  return undefined;
}
