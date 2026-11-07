/**
 * E-188 refusing reader for the back-test (docs/FREEZE-4-REGISTRATION.md section 6; D-326, hardened under D-328): the
 * rule of pipeline/e188_unlock.py, line for line (tests/python/test_e188.py checks the two agree on the same cases).
 *
 * What:   Every origin before 2005 (the confirmation origins 1995 to 2004, the pool origin 1994 and anything earlier) is
 *         refused unless validation/accuracy/e188_scoring_unlock.json exists, names experiment E-188 and a decision
 *         (D-nnn), names a 40-hex merge commit that exists and is an ancestor of HEAD, carries the current SHA-256 of the
 *         registration and of the protocol (equal to the registration's protocol_sha256), and (D-328) binds the
 *         SHA-256 of every E-188 amendment file present, a code manifest naming at least E188_CODE_MANIFEST with each
 *         file's current SHA-256, and the adopted specification ID and state series rule (e188AdoptedSpecification);
 *         D-327 (amendment 2): also the adopted state shock regime rule, C5 gap form and no-worse cap.
 * Why:    The confirmation set is scored once, at the scoring commit, with the specification and code that were adopted;
 *         nothing may compute an error there before.
 */
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export const E188_UNLOCK = "validation/accuracy/e188_scoring_unlock.json";
export const E188_FIRST_UNLOCKED_ORIGIN = 2005;
const REG = "validation/accuracy/e188_registration.json";
const PROTOCOL = "validation/protocol_v2.json";
const AMENDMENT_DIR = "validation/accuracy";
const AMENDMENT_RE = /^e188_amendment_(\d+)\.json$/;
export const E188_CODE_MANIFEST = ["model/src/e188.ts", "model/src/baseline.ts", "pipeline/e188_pools.py", "pipeline/e188_gate.py",
  "pipeline/e188_score.py", "cli/baseline-backtest.ts", "pipeline/e188_unlock.py", "cli/e188-unlock.ts", "pipeline/e137_longbt.py"];
export const E188_SPECIFICATIONS = ["registered", "c5_half", "c5_within"];
export const E188_STATE_SPLICES = ["registered", "ratio_1993"];
// D-327 (amendment 2): the regime-conditioned state shock, the C5 gap form and the gate's no-worse point cap.
export const E188_STATE_REGIMES = ["off", "last3_vs_normal"];
export const E188_C5_GAPS = ["raw", "state_demeaned"];
export const E188_NO_WORSE_CAPS = ["margin", "margin_plus_1645se"];
/** [field, amendment key, allowed values, default] (pipeline/e188_unlock.py SPEC_FIELDS, in the same order). */
const SPEC_FIELDS: [keyof E188Spec, string, string[], string][] = [
  ["specification_id", "adopted_specification", E188_SPECIFICATIONS, "registered"],
  ["state_splice", "adopted_state_splice", E188_STATE_SPLICES, "registered"],
  ["state_regime", "adopted_state_regime", E188_STATE_REGIMES, "off"],
  ["c5_gap", "adopted_c5_gap", E188_C5_GAPS, "raw"],
  ["no_worse_cap", "adopted_no_worse_cap", E188_NO_WORSE_CAPS, "margin"]];
export type E188Spec = { specification_id: string; state_splice: string; state_regime: string; c5_gap: string; no_worse_cap: string; source: string | null };
const sha = (f: string) => createHash("sha256").update(readFileSync(f)).digest("hex");
const isFile = (f: string) => { try { return statSync(f).isFile(); } catch { return false; } };
const git = (root: string, args: string[]) => { try { execFileSync("git", ["-C", root, ...args], { stdio: "ignore" }); return true; } catch { return false; } };
const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);
const pyRepr = (x: unknown) => (typeof x === "string" ? `'${x}'` : JSON.stringify(x));

/** Every E-188 amendment file present (drafts included), in amendment order. */
export function e188AmendmentFiles(root = "."): string[] {
  const d = join(root, AMENDMENT_DIR);
  let names: string[];
  try { names = readdirSync(d); } catch { return []; }
  return names.map((n) => [n, AMENDMENT_RE.exec(n)] as const).filter(([n, m]) => m && isFile(join(d, n)))
    .map(([n, m]) => [Number(m![1]), n] as const).sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1)).map(([, n]) => `${AMENDMENT_DIR}/${n}`);
}

/** The specification in force (point rule, state series, state shock regime, C5 gap, no-worse cap): the registered rule
 * until a decided amendment adopts another (pipeline/e188_unlock.py adopted_specification, line for line). */
export function e188AdoptedSpecification(root = "."): E188Spec {
  const out: E188Spec = { specification_id: "registered", state_splice: "registered", state_regime: "off", c5_gap: "raw", no_worse_cap: "margin", source: null };
  for (const rel of e188AmendmentFiles(root)) {
    const rec = JSON.parse(readFileSync(join(root, rel), "utf8")) as unknown;
    if (!isObj(rec) || !String(rec.status ?? "").toUpperCase().startsWith("ADOPTED") || !/^D-\d{3}$/.test(String(rec.decision ?? ""))) continue;
    for (const [f, key, allowed] of SPEC_FIELDS) {
      if (!(key in rec)) continue;
      if (!allowed.includes(rec[key] as string)) throw new Error(`${rel}: ${key} ${pyRepr(rec[key])} is not one of ['${[...allowed].sort().join("', '")}']`);
      (out as Record<string, unknown>)[f] = rec[key]; out.source = rel;
    }
  }
  if (out.c5_gap !== "raw" && out.specification_id !== "c5_within") throw new Error(`adopted specification: c5_gap '${out.c5_gap}' applies only to specification c5_within (not '${out.specification_id}')`);
  return out;
}

/** undefined if the scoring unlock is valid, else why not. */
export function e188UnlockProblem(root = "."): string | undefined {
  const f = join(root, E188_UNLOCK);
  if (!existsSync(f)) return `${E188_UNLOCK} does not exist`;
  let rec: unknown;
  try { rec = JSON.parse(readFileSync(f, "utf8")); } catch { return `${E188_UNLOCK} is not JSON`; }
  if (!isObj(rec)) return `${E188_UNLOCK} is not JSON`;
  const merge = String(rec.merge_sha ?? "");
  if (rec.experiment !== "E-188") return "unlock does not name experiment E-188";
  if (!/^D-\d{3}$/.test(String(rec.decision ?? ""))) return "unlock has no decision record (D-nnn)";
  if (!/^[0-9a-f]{40}$/.test(merge)) return "unlock merge_sha is not a 40-hex commit";
  const reg = JSON.parse(readFileSync(join(root, REG), "utf8")) as { protocol_sha256?: string };
  if (rec.registration_sha256 !== sha(join(root, REG))) return "unlock registration_sha256 is not the registration file's SHA-256";
  if (rec.protocol_sha256 !== sha(join(root, PROTOCOL)) || rec.protocol_sha256 !== reg.protocol_sha256) return "unlock protocol_sha256 does not match the protocol file and the registration";
  const am = rec.amendment_sha256;
  if (!isObj(am)) return "unlock has no amendment_sha256 record";
  const present = e188AmendmentFiles(root);
  for (const rel of present) {
    if (!(rel in am)) return `unlock amendment_sha256 does not name ${rel}`;
    if (am[rel] !== sha(join(root, rel))) return `unlock amendment_sha256 for ${rel} is not the file's SHA-256`;
  }
  for (const rel of Object.keys(am).sort()) if (!present.includes(rel)) return `unlock amendment_sha256 names ${rel}, which is not an amendment file here`;
  const cm = rec.code_manifest;
  if (!isObj(cm)) return "unlock has no code_manifest record";
  for (const rel of E188_CODE_MANIFEST) if (!(rel in cm)) return `unlock code_manifest does not name ${rel}`;
  for (const rel of [...E188_CODE_MANIFEST, ...Object.keys(cm).filter((k) => !E188_CODE_MANIFEST.includes(k)).sort()]) {
    const p = join(root, rel);
    if (!isFile(p) || cm[rel] !== sha(p)) return `unlock code_manifest for ${rel} is not the file's SHA-256`;
  }
  let spec: ReturnType<typeof e188AdoptedSpecification>;
  try { spec = e188AdoptedSpecification(root); } catch (e) { return `adopted specification unreadable: ${(e as Error).message}`; }
  if (rec.specification_id !== spec.specification_id) return `unlock specification_id is not the adopted specification (${spec.specification_id})`;
  if (rec.state_splice !== spec.state_splice) return `unlock state_splice is not the adopted state series rule (${spec.state_splice})`;
  if (rec.state_regime !== spec.state_regime) return `unlock state_regime is not the adopted state shock regime rule (${spec.state_regime})`;
  if (rec.c5_gap !== spec.c5_gap) return `unlock c5_gap is not the adopted C5 gap form (${spec.c5_gap})`;
  if (rec.no_worse_cap !== spec.no_worse_cap) return `unlock no_worse_cap is not the adopted no-worse cap (${spec.no_worse_cap})`;
  if (!git(root, ["cat-file", "-e", `${merge}^{commit}`])) return "unlock merge_sha is not a commit in this repository";
  if (!git(root, ["merge-base", "--is-ancestor", merge, "HEAD"])) return "unlock merge_sha is not an ancestor of HEAD (not the current merge)";
  return undefined;
}
