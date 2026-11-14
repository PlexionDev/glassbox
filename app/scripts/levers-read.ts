/**
 * Reads app/public/bundles/pa/levers.json with its block shards joined (freeze-5: the per-run blocks are written in
 * shards under levers_blocks/ so no committed file is over 5 MB, Rules Gate R4). For scripts and tests (Node only).
 */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { joinLevers, type LeversFile } from "../lib/levers.ts";

export function readLeversSync(file: string): LeversFile {
  const head = JSON.parse(readFileSync(file, "utf8")) as LeversFile & { block_files?: string[] };
  return joinLevers(head, (head.block_files ?? []).map((f) => JSON.parse(readFileSync(join(dirname(file), f), "utf8"))));
}
