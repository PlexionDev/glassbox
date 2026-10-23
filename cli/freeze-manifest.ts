/**
 * Freeze manifest (D-280), TypeScript twin of pipeline/freeze_manifest.py: the inputs model-freeze-3 pins by SHA-256
 * (validation/freeze3/freeze_manifest.json). `pinnedProblems` lists each pinned file that is missing or differs;
 * cli/golden.ts refuses a live golden run on any (fixture mode reads only the committed samples).
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const FREEZE_MANIFEST = "validation/freeze3/freeze_manifest.json";

export function pinnedProblems(root = "."): string[] {
  const man = join(root, FREEZE_MANIFEST);
  if (!existsSync(man)) return [`${FREEZE_MANIFEST} missing: the freeze manifest pins the inputs (D-280)`];
  const out: string[] = [];
  for (const x of (JSON.parse(readFileSync(man, "utf8")) as { pinned_inputs: { path: string; sha256: string }[] }).pinned_inputs) {
    const p = join(root, x.path);
    if (!existsSync(p)) { out.push(`${x.path} is missing (pinned SHA-256 ${x.sha256.slice(0, 16)}...)`); continue; }
    const got = createHash("sha256").update(readFileSync(p)).digest("hex");
    if (got !== x.sha256) out.push(`${x.path} has SHA-256 ${got.slice(0, 16)}..., not the pinned ${x.sha256.slice(0, 16)}... (D-280)`);
  }
  return out;
}
