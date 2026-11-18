/**
 * The current model version the screens name (D-429): the freeze tag and the model code hash, read from the one record
 * that ties the published runs to a tagged state, validation/regeneration_record.json (pipeline/regeneration_record.py,
 * D-362). No screen writes a freeze number of its own.
 *
 * What: freezeFrom() takes the tag and model code hash from the record; FREEZE holds them (put in at build time by
 *       app/vite.config.ts as __GLASSBOX_FREEZE__, read from the same file; under Node read from the file);
 *       freezeLabel() is the footer line; tagFor() names the version a run's model code hash belongs to.
 * Inputs/outputs: the record's JSON; plain strings. No I/O in the browser; one file read under Node.
 */

declare const __GLASSBOX_FREEZE__: Freeze | undefined;

export interface Freeze { tag: string; model: string }

export function freezeFrom(record: unknown): Freeze {
  const r = record as { tag?: { tag?: unknown }; model_code_sha256?: unknown };
  const tag = r?.tag?.tag, model = r?.model_code_sha256;
  if (typeof tag !== "string" || !tag || typeof model !== "string" || !model) throw new Error("validation/regeneration_record.json: no tag or model code hash");
  return { tag, model };
}

function recordText(): string {
  const fs = process.getBuiltinModule("node:fs");
  return fs.readFileSync(new URL("../../validation/regeneration_record.json", import.meta.url), "utf8");
}

export const FREEZE: Freeze = typeof __GLASSBOX_FREEZE__ !== "undefined" ? __GLASSBOX_FREEZE__ : freezeFrom(JSON.parse(recordText()));

/** The footer line: the model version every figure on the page comes from. */
export function freezeLabel(f: Freeze = FREEZE): string {
  return `Model version ${f.tag} (model code ${f.model}).`;
}

/** The version a run's model code hash belongs to: the current tag when the hashes match, else null. */
export function tagFor(modelCode: string | null | undefined, f: Freeze = FREEZE): string | null {
  return modelCode && modelCode === f.model ? f.tag : null;
}
