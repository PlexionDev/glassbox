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
import { dirname, join } from "node:path";

export const E188_UNLOCK = "validation/accuracy/e188_scoring_unlock.json";
export const E188_FIRST_UNLOCKED_ORIGIN = 2005;
const REG = "validation/accuracy/e188_registration.json";
const PROTOCOL = "validation/protocol_v2.json";
const AMENDMENT_DIR = "validation/accuracy";
const AMENDMENT_RE = /^e188_amendment_(\d+)\.json$/;
export const E188_CODE_MANIFEST = ["model/src/e188.ts", "model/src/baseline.ts", "pipeline/e188_pools.py", "pipeline/e188_gate.py",
  "pipeline/e188_score.py", "cli/baseline-backtest.ts", "pipeline/e188_unlock.py", "cli/e188-unlock.ts", "pipeline/e137_longbt.py"];
// D-327: the import-closure roots, the input data and the start marker (pipeline/e188_unlock.py, the same lists).
const PY_ROOTS = ["pipeline/e188_score.py", "pipeline/e188_pools.py", "pipeline/e188_gate.py", "pipeline/e188_unlock.py"];
const TS_ROOTS = ["cli/baseline-backtest.ts", "cli/e188-unlock.ts"];
export const E188_DATA_MANIFEST = ["data/processed/permits_county_annual.parquet", "data/processed/acs5_housing.parquet",
  "data/processed/county_land_area.parquet", "data/asof/ca_adu_2017/permits_county_annual.parquet",
  "validation/county_successors.json", "validation/accuracy/e188_inputs.json", "assumptions/baseline.yaml"];
const STARTED = "validation/accuracy/e188_scoring_started.json";
export const E188_SPECIFICATIONS = ["registered", "c5_half", "c5_within"];
export const E188_STATE_SPLICES = ["registered", "ratio_1993"];
// D-327 (amendment 2): the regime-conditioned state shock, the C5 gap form and the gate's no-worse point cap.
export const E188_STATE_REGIMES = ["off", "last3_vs_normal"];
export const E188_C5_GAPS = ["raw", "state_demeaned"];
export const E188_NO_WORSE_CAPS = ["margin", "margin_plus_1645se"];
export const E188_C4_TROUGH_GUARDS = ["off", "below_normal_negative_g"];
/** [field, amendment key, allowed values, default] (pipeline/e188_unlock.py SPEC_FIELDS, in the same order). */
const SPEC_FIELDS: [keyof E188Spec, string, string[], string][] = [
  ["specification_id", "adopted_specification", E188_SPECIFICATIONS, "registered"],
  ["state_splice", "adopted_state_splice", E188_STATE_SPLICES, "registered"],
  ["state_regime", "adopted_state_regime", E188_STATE_REGIMES, "off"],
  ["c5_gap", "adopted_c5_gap", E188_C5_GAPS, "raw"],
  ["no_worse_cap", "adopted_no_worse_cap", E188_NO_WORSE_CAPS, "margin"],
  ["c4_trough_guard", "adopted_c4_trough_guard", E188_C4_TROUGH_GUARDS, "off"]];
export type E188Spec = { specification_id: string; state_splice: string; state_regime: string; c5_gap: string; no_worse_cap: string; c4_trough_guard: string; source: string | null };
const sha = (f: string) => createHash("sha256").update(readFileSync(f)).digest("hex");
const isFile = (f: string) => { try { return statSync(f).isFile(); } catch { return false; } };
const git = (root: string, args: string[]) => { try { execFileSync("git", ["-C", root, ...args], { stdio: "ignore" }); return true; } catch { return false; } };
const gitOut = (root: string, args: string[]) => { try { return execFileSync("git", ["-C", root, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }); } catch { return ""; } };
const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);
const pyRepr = (x: unknown) => (typeof x === "string" ? `'${x}'` : JSON.stringify(x));

const PY_FROM = /^[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]*)/gm;
const PY_IMPORT = /^[ \t]*import[ \t]+([^\n#]+)/gm;
const TS_IMPORT = /(?:\bfrom|\bimport)\s*\(?\s*["'](\.{1,2}\/[^"']+)["']/g;

function pyModuleFiles(root: string, mod: string): string[] {
  const parts = mod.split("."), out: string[] = [];
  for (let i = 1; i < parts.length; i++) { const init = `${parts.slice(0, i).join("/")}/__init__.py`; if (isFile(join(root, init))) out.push(init); }
  for (const cand of [`${parts.join("/")}.py`, `${parts.join("/")}/__init__.py`]) if (isFile(join(root, cand))) { out.push(cand); break; }
  return out;
}

/** D-327: E188_CODE_MANIFEST plus the first-party import closure of the scorer and the back-test, sorted
 * (pipeline/e188_unlock.py code_files, the same text rules). */
export function e188CodeFiles(root = "."): string[] {
  const seen = new Set<string>();
  const todo = [...PY_ROOTS, ...TS_ROOTS];
  while (todo.length) {
    const rel = todo.pop()!;
    if (seen.has(rel) || !isFile(join(root, rel))) continue;
    seen.add(rel);
    const text = readFileSync(join(root, rel), "utf8");
    if (rel.endsWith(".py")) {
      for (const m of text.matchAll(PY_FROM)) {
        const base = m[1]!;
        todo.push(...pyModuleFiles(root, base));
        for (const name of m[2]!.split(/[\s,()]+/)) { const nm = name.trim(); if (/^\w+$/.test(nm) && nm !== "as" && nm !== "import") todo.push(...pyModuleFiles(root, `${base}.${nm}`)); }
      }
      for (const m of text.matchAll(PY_IMPORT)) for (const part of m[1]!.split(",")) { const t = part.trim().split(/\s+/); if (t[0] && /^[\w.]+$/.test(t[0])) todo.push(...pyModuleFiles(root, t[0])); }
    } else if (rel.endsWith(".ts")) {
      const d = dirname(rel);
      for (const m of text.matchAll(TS_IMPORT)) {
        const norm: string[] = [];
        for (const seg of `${d}/${m[1]!}`.split("/")) { if (seg === "..") norm.pop(); else if (seg !== "." && seg !== "") norm.push(seg); }
        todo.push(norm.join("/"));
      }
    }
  }
  for (const f of E188_CODE_MANIFEST) seen.add(f);
  return [...seen].sort();
}

/** D-327: E188_DATA_MANIFEST plus every BPS raw file validation/accuracy/e188_inputs.json lists, sorted. */
export function e188DataFiles(root = "."): string[] {
  const inp = join(root, "validation/accuracy/e188_inputs.json");
  const raw = isFile(inp) ? (JSON.parse(readFileSync(inp, "utf8")) as { files: { path: string }[] }).files.map((f) => f.path) : [];
  return [...new Set([...E188_DATA_MANIFEST, ...raw])].sort();
}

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
  const out: E188Spec = { specification_id: "registered", state_splice: "registered", state_regime: "off", c5_gap: "raw", no_worse_cap: "margin", c4_trough_guard: "off", source: null };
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
  const need = e188CodeFiles(root);
  for (const rel of need) if (!(rel in cm)) return `unlock code_manifest does not name ${rel}`;
  for (const rel of [...need, ...Object.keys(cm).filter((k) => !need.includes(k)).sort()]) {
    const p = join(root, rel);
    if (!isFile(p) || cm[rel] !== sha(p)) return `unlock code_manifest for ${rel} is not the file's SHA-256`;
  }
  const dm = rec.data_manifest;
  if (!isObj(dm)) return "unlock has no data_manifest record";
  const dneed = e188DataFiles(root);
  for (const rel of dneed) if (!(rel in dm)) return `unlock data_manifest does not name ${rel}`;
  for (const rel of [...dneed, ...Object.keys(dm).filter((k) => !dneed.includes(k)).sort()]) {
    const p = join(root, rel);
    if (!isFile(p) || dm[rel] !== sha(p)) return `unlock data_manifest for ${rel} is not the file's SHA-256`;
  }
  let spec: ReturnType<typeof e188AdoptedSpecification>;
  try { spec = e188AdoptedSpecification(root); } catch (e) { return `adopted specification unreadable: ${(e as Error).message}`; }
  if (rec.specification_id !== spec.specification_id) return `unlock specification_id is not the adopted specification (${spec.specification_id})`;
  if (rec.state_splice !== spec.state_splice) return `unlock state_splice is not the adopted state series rule (${spec.state_splice})`;
  if (rec.state_regime !== spec.state_regime) return `unlock state_regime is not the adopted state shock regime rule (${spec.state_regime})`;
  if (rec.c5_gap !== spec.c5_gap) return `unlock c5_gap is not the adopted C5 gap form (${spec.c5_gap})`;
  if (rec.no_worse_cap !== spec.no_worse_cap) return `unlock no_worse_cap is not the adopted no-worse cap (${spec.no_worse_cap})`;
  if (rec.c4_trough_guard !== spec.c4_trough_guard) return `unlock c4_trough_guard is not the adopted C4 trough guard (${spec.c4_trough_guard})`;
  if (!git(root, ["cat-file", "-e", `${merge}^{commit}`])) return "unlock merge_sha is not a commit in this repository";
  // D-327: merge_sha is HEAD, or HEAD is the start-marker commit on top of it (adding only the unlock and the marker)
  const head = gitOut(root, ["rev-parse", "HEAD"]).trim();
  if (head !== merge) {
    const parent = gitOut(root, ["rev-parse", "HEAD^"]).trim();
    const changed = gitOut(root, ["diff", "--name-only", merge, "HEAD"]).split(/\s+/).filter(Boolean);
    if (parent !== merge || !changed.length || !changed.every((f) => f === E188_UNLOCK || f === STARTED || /^validation\/accuracy\/e188_scoring_started_[0-9a-f]{12}\.json$/.test(f))) return "unlock merge_sha is not HEAD (nor the parent of a start-marker commit that adds only the unlock and the marker)";
  }
  if (gitOut(root, ["status", "--porcelain", "--untracked-files=no"]).trim()) return "the git tree is not clean (tracked files modified)";
  return undefined;
}
