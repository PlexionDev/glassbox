/**
 * D-252 (Paul, 2026-10-21): retrocasts run on production settings only. A refit overlay that replaces or adds an
 * assumption is an override; it runs only with the explicit --override-settings <reason> flag, which stamps the run
 * "override settings, not production" (pipeline/override_settings.py then refuses to pre-register, score, publish or
 * record it as a validation result). Without the flag, any override stops the run.
 * D-253 (Paul, 2026-10-21): "facts allowed, settings blocked". An overlay may set case facts (validation/
 * overlay_field_classes.json `facts`, less the fields still pending for that case); those are not overrides and are
 * listed as case_facts. Any other field is a model setting. --override-settings is never allowed for a fresh case.
 */

import { readFileSync } from "node:fs";

export const CLASSES_FILE = "validation/overlay_field_classes.json";

/** The overlay fields that are case facts for this case: the listed facts, less any pending for it (`id` or `id@case`). */
export function factsFor(caseId: string | undefined, file = CLASSES_FILE): Set<string> {
  const c = JSON.parse(readFileSync(file, "utf8")) as { facts: Record<string, string>; ambiguous_pending_paul: Record<string, string> };
  const pending = Object.keys(c.ambiguous_pending_paul);
  return new Set(Object.keys(c.facts).filter((id) => !pending.includes(id) && !(caseId && pending.includes(`${id}@${caseId}`))));
}

export const OVERRIDE_LABEL = "override settings, not production";

export type Settings =
  | { status: "production"; case_facts?: string[] }
  | { status: typeof OVERRIDE_LABEL; replaced: string[]; added: string[]; pinned: string[]; reason: string; decision: "D-252" };

/** Pins a retrocast may set without overriding production: scenario definitions fixed by the challenge
 *  (assumptions/benchmarks.yaml) and the forecast's start year. Any other --set on an assumption id is an override. */
export function overridingPins(pinned: string[], definitionIds: Set<string>, assumptionIds: Set<string>): string[] {
  return pinned.filter((id) => assumptionIds.has(id) && !definitionIds.has(id) && id !== "horizon_start_year").sort();
}

export function settingsFor(overlay0: { replaced: string[]; added: string[]; pinned?: string[] } | undefined, flag: string | undefined, where = "overlay",
  opts: { facts?: Set<string>; fresh?: boolean } = {}): Settings {
  if (opts.fresh && flag !== undefined) throw new Error(`--override-settings is never allowed for a fresh case (D-253): ${where}`);
  const isFact = (id: string) => opts.facts?.has(id) ?? false;
  const facts = overlay0 ? [...overlay0.replaced, ...overlay0.added].filter(isFact).sort() : [];
  const overlay = overlay0 && { replaced: overlay0.replaced.filter((id) => !isFact(id)), added: overlay0.added.filter((id) => !isFact(id)), pinned: overlay0.pinned };
  const n = overlay ? overlay.replaced.length + overlay.added.length + (overlay.pinned?.length ?? 0) : 0;
  if (n === 0) {
    if (flag !== undefined) throw new Error(`--override-settings: ${where} changes no setting; run without the flag (D-252)`);
    return facts.length ? { status: "production", case_facts: facts } : { status: "production" };
  }
  if (!flag || !flag.trim()) {
    throw new Error(`${where} overrides production settings (replaced: ${overlay!.replaced.join(", ") || "none"}; added: ${overlay!.added.join(", ") || "none"}; pinned with --set: ${overlay!.pinned?.join(", ") || "none"}). `
      + `Retrocasts run on production settings only (D-252; overlays may set case facts only, D-253)${opts.fresh ? "; a fresh case cannot take the override flag" : ""}; pass --override-settings "<reason>" to run it as "${OVERRIDE_LABEL}", which can never be scored, published or recorded as a validation result`);
  }
  return { status: OVERRIDE_LABEL, replaced: [...overlay!.replaced].sort(), added: [...overlay!.added].sort(), pinned: [...(overlay!.pinned ?? [])].sort(), reason: flag.trim(), decision: "D-252" };
}
