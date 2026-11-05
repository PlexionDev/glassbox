/**
 * Field diff of run files before and after a reporting change (D-318): lists every field added, removed or changed
 * between two run JSON files, and checks byte for byte that the after file, with its added top-level fields taken out
 * and written the way cli/run.ts writes it (JSON, 2-space indent, final newline), is the before file.
 * Usage: node cli/field-diff.ts --pair <name>=<before.json>,<after.json> [--pair ...] [--out <file>]
 */

import { readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";

type V = unknown;
const isObj = (v: V): v is Record<string, V> => !!v && typeof v === "object" && !Array.isArray(v);

/** Paths (JSON Pointer) added, removed and changed from a to b; a changed array or leaf is one path. */
export function fieldDiff(a: V, b: V, path = ""): { added: string[]; removed: string[]; changed: string[] } {
  const out = { added: [] as string[], removed: [] as string[], changed: [] as string[] };
  if (isObj(a) && isObj(b)) {
    for (const k of Object.keys(a)) {
      const p = `${path}/${k.replace(/~/g, "~0").replace(/\//g, "~1")}`;
      if (!(k in b)) out.removed.push(p);
      else { const d = fieldDiff(a[k], b[k], p); out.added.push(...d.added); out.removed.push(...d.removed); out.changed.push(...d.changed); }
    }
    for (const k of Object.keys(b)) if (!(k in a)) out.added.push(`${path}/${k.replace(/~/g, "~0").replace(/\//g, "~1")}`);
    return out;
  }
  if (Array.isArray(a) && Array.isArray(b) && a.length === b.length) {
    a.forEach((x, i) => { const d = fieldDiff(x, b[i], `${path}/${i}`); out.added.push(...d.added); out.removed.push(...d.removed); out.changed.push(...d.changed); });
    return out;
  }
  if (JSON.stringify(a) !== JSON.stringify(b)) out.changed.push(path || "/");
  return out;
}

function main(): void {
  const { values } = parseArgs({ options: { pair: { type: "string", multiple: true }, out: { type: "string" } } });
  const res: Record<string, unknown> = {};
  let pass = true;
  for (const p of values.pair ?? []) {
    const [name, files] = p.split("=") as [string, string];
    const [bf, af] = files.split(",") as [string, string];
    const beforeText = readFileSync(bf, "utf8"), afterText = readFileSync(af, "utf8");
    const before = JSON.parse(beforeText) as Record<string, V>, after = JSON.parse(afterText) as Record<string, V>;
    const d = fieldDiff(before, after);
    const topAdded = d.added.filter((x) => x.split("/").length === 2).map((x) => x.slice(1));
    const stripped = Object.fromEntries(Object.entries(after).filter(([k]) => !topAdded.includes(k)));
    const bytesSame = JSON.stringify(stripped, null, 2) + "\n" === beforeText;
    const ok = !d.removed.length && !d.changed.length && d.added.every((x) => x.split("/").length === 2) && bytesSame;
    pass &&= ok;
    res[name] = { pass: ok, before: bf, after: af, before_bytes: beforeText.length, after_bytes: afterText.length, added_top_level_fields: topAdded,
      added_nested_fields: d.added.filter((x) => x.split("/").length > 2), removed_fields: d.removed, changed_fields: d.changed,
      existing_fields_byte_identical: bytesSame };
    console.log(`${name}: ${ok ? "only new top-level fields" : "DIFFERS"} (added ${topAdded.join(", ") || "none"}; removed ${d.removed.length}; changed ${d.changed.length}; bytes of existing fields ${bytesSame ? "identical" : "DIFFER"})`);
  }
  const doc = { decision: "D-318", pass, rule: "only new top-level fields; every existing field byte-identical (the after file without the new fields, written as cli/run.ts writes it, equals the before file byte for byte)", runs: res };
  if (values.out) writeFileSync(values.out, JSON.stringify(doc, null, 1) + "\n");
  if (!pass) process.exitCode = 1;
}

main();
