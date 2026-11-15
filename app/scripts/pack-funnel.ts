/**
 * Packs the funnel bundle's area files (D-411): plain files from pipeline/funnel_levers.py in, the shipped bundle out.
 *
 * What:   Reads outputs/funnel_geo/plain/ (index.json and <kind>/<id>.json, format f5-funnel-geo-1, every setting plain)
 *         and writes app/public/bundles/pa/funnel_geo/: the index as it is; an area file with no lever setting as it
 *         is; an area file with lever settings in format f5-funnel-geo-2 (app/lib/funnelPacked.ts documents it), its
 *         official settings plain and its lever settings packed. Nothing is rounded: every file is decoded again with
 *         the app's own reader and must give the plain document exactly (JSON text compared), or nothing is written.
 *         Writes app/scripts/funnel-packed-record.json: each file's SHA-256 of the plain document's JSON text, which
 *         tests/app/funnel-format.test.ts checks the shipped files decode to.
 * Run:    node app/scripts/pack-funnel.ts [--plain outputs/funnel_geo/plain] [--out app/public/bundles/pa/funnel_geo]
 */
import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { decodeFunnelArea, FUNNEL_PACKED, type PackedFunnel } from "../lib/funnelPacked.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
export const RECORD = join(ROOT, "app/scripts/funnel-packed-record.json");
export const KINDS = ["state", "county", "house", "senate", "municipality"] as const;
type Doc = Record<string, any>;

export const plainSha = (doc: unknown) => createHash("sha256").update(JSON.stringify(doc)).digest("hex");

/** The packed form of one plain area document (lever settings are every setting other than official). */
export function packFunnelArea(doc: Doc, index: Doc): Doc {
  const strings: string[] = [], sIdx = new Map<string, number>();
  const shapes: number[][] = [], shIdx = new Map<string, number>();
  const nodes: unknown[][] = [], nIdx = new Map<string, number>();
  const runs: Record<string, [string, string]> = {};
  const settings: Record<string, Record<string, string>> = {};
  const str = (s: string) => { let i = sIdx.get(s); if (i === undefined) { i = strings.length; strings.push(s); sIdx.set(s, i); } return i; };
  const enc = (v: unknown, run: [string, string]): unknown => {
    if (v === null || typeof v === "number" || typeof v === "boolean") return v;
    if (typeof v === "string") {
      if (v.includes("{run}") || v.includes("{run_id}")) throw new Error("pack-funnel: a string already holds a run slot");
      return `$${str(v.split(`levers/${run[0]}/`).join("levers/{run}/").split(`/blocks/${run[0]}/`).join("/blocks/{run}/").split(run[1]).join("{run_id}"))}`;
    }
    let node: unknown[];
    if (Array.isArray(v)) node = [-1, ...v.map((x) => enc(x, run))];
    else {
      const keys = Object.keys(v as object);
      const shape = keys.map(str);
      const sk = JSON.stringify(shape);
      let si = shIdx.get(sk);
      if (si === undefined) { si = shapes.length; shapes.push(shape); shIdx.set(sk, si); }
      node = [si, ...keys.map((k) => enc((v as Doc)[k], run))];
    }
    const nk = JSON.stringify(node);
    let ni = nIdx.get(nk);
    if (ni === undefined) { ni = nodes.length; nodes.push(node); nIdx.set(nk, ni); }
    return `#${ni}`;
  };
  const out: Doc = {};
  for (const [k, v] of Object.entries(doc)) {
    if (k === "schema_version") { out[k] = FUNNEL_PACKED; continue; }
    if (k !== "bills") { out[k] = v; continue; }
    const bills: Doc = {};
    for (const [b, x] of Object.entries(v as Record<string, { settings: Doc }>)) {
      if (Object.keys(x).join(",") !== "settings") throw new Error(`pack-funnel: bill ${b} holds more than settings`);
      bills[b] = { settings: { official: x.settings["official"] } };
      for (const [key, block] of Object.entries(x.settings)) {
        if (key === "official") continue;
        const runName = index["settings"]?.[key]?.["lever_run"] as string | undefined;
        const runId = index["settings"]?.[key]?.["run_id"] as string | undefined;
        if (!runName || !runId) throw new Error(`pack-funnel: setting ${key} has no run in the index`);
        runs[key] = [runName, runId];
        (settings[b] ??= {})[key] = enc(block, runs[key]!) as string;
      }
    }
    out[k] = bills;
  }
  const packed: PackedFunnel = { strings, shapes, nodes, runs, settings };
  return { ...out, packed };
}

function main(): void {
  const { values } = parseArgs({ options: { plain: { type: "string" }, out: { type: "string" } } });
  const plain = values.plain ?? join(ROOT, "outputs/funnel_geo/plain");
  const out = values.out ?? join(ROOT, "app/public/bundles/pa/funnel_geo");
  const indexText = readFileSync(join(plain, "index.json"), "utf8");
  const index = JSON.parse(indexText) as Doc;
  const files = new Map<string, string>([["index.json", indexText]]);
  const record: Record<string, string> = {};
  let packedN = 0, plainBytes = 0, outBytes = 0;
  for (const kind of KINDS) for (const name of readdirSync(join(plain, kind)).filter((x) => x.endsWith(".json")).sort()) {
    const rel = `${kind}/${name}`;
    const text = readFileSync(join(plain, rel), "utf8");
    const doc = JSON.parse(text) as Doc;
    plainBytes += text.length;
    record[rel] = plainSha(doc);
    const lever = Object.values(doc["bills"] as Record<string, { settings: Doc }>).some((x) => Object.keys(x.settings).some((k) => k !== "official"));
    if (!lever) { files.set(rel, text); outBytes += text.length; continue; }
    const p = JSON.stringify(packFunnelArea(doc, index)) + "\n";
    if (JSON.stringify(decodeFunnelArea(JSON.parse(p))) !== JSON.stringify(doc)) throw new Error(`pack-funnel: ${rel} does not decode to its plain document`);
    files.set(rel, p);
    outBytes += p.length;
    packedN++;
  }
  const big = [...files].filter(([, t]) => t.length > 5_000_000).map(([k]) => k);
  if (big.length) throw new Error(`pack-funnel: files over 5 MB: ${big.join(", ")}`);
  for (const kind of KINDS) rmSync(join(out, kind), { recursive: true, force: true });
  for (const [rel, text] of files) { mkdirSync(dirname(join(out, rel)), { recursive: true }); writeFileSync(join(out, rel), text); }
  writeFileSync(RECORD, JSON.stringify({ what: "SHA-256 of each funnel area file's plain document (JSON text), which the shipped file must decode to (D-411)", format: FUNNEL_PACKED, files: record }, null, 1) + "\n");
  const max = Math.max(...[...files.values()].map((t) => t.length));
  console.log(`pack-funnel: ${files.size} files (${packedN} packed), plain ${(plainBytes / 1e6).toFixed(1)} MB -> ${(outBytes / 1e6).toFixed(1)} MB, largest ${(max / 1e6).toFixed(2)} MB -> ${out}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
