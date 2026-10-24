/**
 * No-inspection rule (D-157, Paul 2026-10-18): one list with pipeline/no_inspection.py, read from
 * validation/no_inspection.json. Until the fresh cases are scored, production outputs (county outputs and state totals)
 * for the listed states are never shown: tools report only hashes or pass/fail for them.
 *
 * Masked hashes are salted with the state and field name and cut to 16 hex digits. They are not encryption: a small
 * integer can be recovered by trying every candidate, and doing so is inspection, which the rule forbids.
 */

import { createHash } from "node:crypto";
import { appendFileSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";

// D-284: tests point the masking machinery at a fixture rule (tests/fixtures/no_inspection_fixture.json); production never
// sets GLASSBOX_NO_INSPECTION_FILE, so the live file is read.
export const NO_INSPECTION_FILE = process.env.GLASSBOX_NO_INSPECTION_FILE || join(import.meta.dirname, "..", "validation", "no_inspection.json");
export const OVERRIDE_ENV = "GLASSBOX_NO_INSPECT_OVERRIDE";
export const OVERRIDE_LOG = "outputs/logs/no_inspect_overrides.jsonl";
export const MASK_PREFIX = "masked:";

export type MaskedState = { fips: string; abbr: string; name: string };
type RuleFile = { decision: string; until: string; states: MaskedState[] };

export function noInspectionRule(file = NO_INSPECTION_FILE): RuleFile {
  return JSON.parse(readFileSync(file, "utf8")) as RuleFile;
}

export function maskedStates(file = NO_INSPECTION_FILE): MaskedState[] {
  return noInspectionRule(file).states;
}

/** True when `fips` (a state FIPS, or a county / place id that starts with one) is a masked state. */
export function isMasked(fips: string, states = maskedStates()): boolean {
  return states.some((s) => String(fips).startsWith(s.fips));
}

/** Salted, shortened SHA-256 of one value (canonical JSON), prefixed "masked:". */
export function maskValue(state: string, key: string, value: unknown): string {
  if (typeof value === "string" && value.startsWith(MASK_PREFIX)) return value; // already masked
  return MASK_PREFIX + createHash("sha256").update(`${state}|${key}|${JSON.stringify(value)}`).digest("hex").slice(0, 16);
}

/** Every value of a flat summary replaced by its masked hash. */
export function maskSummary(state: string, summary: Record<string, unknown>): Record<string, string> {
  return Object.fromEntries(Object.entries(summary).map(([k, v]) => [k, maskValue(state, k, v)]));
}

export function noticeFor(state: string): string {
  const r = noInspectionRule();
  const s = r.states.find((x) => state.startsWith(x.fips));
  return `No-inspection rule (${r.decision}): ${s ? `${s.name} (${s.fips})` : state} production outputs are not shown ${r.until}. `
    + `The numeric summary is suppressed; the JSON file is still written for the golden tests. Do not open it.`;
}

/**
 * The logged override for authorised scoring: the reason in GLASSBOX_NO_INSPECT_OVERRIDE, or undefined (rule applies).
 * A set override is printed to stderr and appended to outputs/logs/no_inspect_overrides.jsonl.
 */
export function overrideReason(what: string, env: NodeJS.ProcessEnv = process.env, logPath = OVERRIDE_LOG): string | undefined {
  const reason = env[OVERRIDE_ENV]?.trim();
  if (!reason) return undefined;
  console.error(`NO-INSPECTION OVERRIDE (D-157): ${what}: ${reason}`);
  mkdirSync(dirname(logPath), { recursive: true });
  appendFileSync(logPath, JSON.stringify({ at: new Date().toISOString(), what, reason }) + "\n");
  return reason;
}

/** cli/run.ts: true when the terminal summary must be suppressed (a masked state and no logged override). */
export function suppressTerminal(state: string, env: NodeJS.ProcessEnv = process.env, logPath = OVERRIDE_LOG): boolean {
  return isMasked(state) && !overrideReason(`cli/run.ts --state ${state}: terminal summary shown`, env, logPath);
}
