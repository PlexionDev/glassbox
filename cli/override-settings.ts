/**
 * D-252 (Paul, 2026-10-21): retrocasts run on production settings only. A refit overlay that replaces or adds an
 * assumption is an override; it runs only with the explicit --override-settings <reason> flag, which stamps the run
 * "override settings, not production" (pipeline/override_settings.py then refuses to pre-register, score, publish or
 * record it as a validation result). Without the flag, any override stops the run.
 */

export const OVERRIDE_LABEL = "override settings, not production";

export type Settings =
  | { status: "production" }
  | { status: typeof OVERRIDE_LABEL; replaced: string[]; added: string[]; reason: string; decision: "D-252" };

export function settingsFor(overlay: { replaced: string[]; added: string[] } | undefined, flag: string | undefined, where = "overlay"): Settings {
  const n = overlay ? overlay.replaced.length + overlay.added.length : 0;
  if (n === 0) {
    if (flag !== undefined) throw new Error(`--override-settings: ${where} changes no setting; run without the flag (D-252)`);
    return { status: "production" };
  }
  if (!flag || !flag.trim()) {
    throw new Error(`${where} overrides production settings (replaced: ${overlay!.replaced.join(", ") || "none"}; added: ${overlay!.added.join(", ") || "none"}). `
      + `Retrocasts run on production settings only (D-252); pass --override-settings "<reason>" to run it as "${OVERRIDE_LABEL}", which can never be scored, published or recorded as a validation result`);
  }
  return { status: OVERRIDE_LABEL, replaced: [...overlay!.replaced].sort(), added: [...overlay!.added].sort(), reason: flag.trim(), decision: "D-252" };
}
