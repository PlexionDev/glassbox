/**
 * Reads a funnel area file (bundles/pa/funnel_geo/<kind>/<id>.json) into the plain document the funnel views read.
 *
 * What:   The shipped area files that hold stored lever settings use format f5-funnel-geo-2 (app/scripts/pack-funnel.ts
 *         writes it; D-414). Each bill's official setting stays plain under bills.<bill>.settings.official; every lever
 *         setting sits in `packed`: `strings` (each distinct string once; a lever setting's run name and run id appear
 *         as {run} and {run_id}), `shapes` (each distinct list of object keys once, as string numbers), `nodes` (each
 *         distinct object or array once: [shape number, ...values] for an object, [-1, ...values] for an array; a value
 *         is a number, true, false or null as it is, "$n" for string n, "#n" for node n), `runs` (setting key -> [run
 *         name, run id]) and `settings` (bill -> setting key -> "#n"). decodeFunnelArea rebuilds the plain document
 *         (schema f5-funnel-geo-1, app/schemas/funnel-geo-area.schema.json) exactly, key order included: nothing is
 *         rounded or computed. A plain f5-funnel-geo-1 file (official settings only, the fixtures, municipalities) is
 *         returned as it is. tests/app/funnel-format.test.ts checks every shipped file against its recorded hash.
 * Inputs/outputs: plain JSON values; no I/O.
 */

type Doc = Record<string, any>;

export const FUNNEL_PACKED = "f5-funnel-geo-2";
export const FUNNEL_PLAIN = "f5-funnel-geo-1";

export interface PackedFunnel { strings: string[]; shapes: number[][]; nodes: unknown[][]; runs: Record<string, [string, string]>; settings: Record<string, Record<string, string>> }

export function decodeFunnelArea<T = Doc>(file: unknown): T {
  const f = file as Doc;
  if (f["schema_version"] === FUNNEL_PLAIN) return f as T;
  if (f["schema_version"] !== FUNNEL_PACKED) throw new Error(`funnel file ${String(f["kind"])}/${String(f["id"])}: unknown schema ${String(f["schema_version"])}`);
  const p = f["packed"] as PackedFunnel;
  const value = (v: unknown, run: [string, string]): unknown => {
    if (typeof v !== "string") return v;
    const n = Number(v.slice(1));
    if (v[0] === "$") {
      const s = p.strings[n];
      if (s === undefined) throw new Error(`funnel file: string ${v} missing`);
      return s.split("{run}").join(run[0]).split("{run_id}").join(run[1]);
    }
    if (v[0] !== "#") throw new Error(`funnel file: bad value ${v}`);
    const node = p.nodes[n];
    if (!node) throw new Error(`funnel file: node ${v} missing`);
    const [shape, ...vals] = node as [number, ...unknown[]];
    if (shape === -1) return vals.map((x) => value(x, run));
    const keys = p.shapes[shape];
    if (!keys || keys.length !== vals.length) throw new Error(`funnel file: shape ${shape} does not fit node ${v}`);
    const o: Doc = {};
    keys.forEach((k, i) => { o[p.strings[k]!] = value(vals[i], run); });
    return o;
  };
  const out: Doc = {};
  for (const [k, v] of Object.entries(f)) {
    if (k === "packed") continue;
    if (k === "schema_version") { out[k] = FUNNEL_PLAIN; continue; }
    if (k !== "bills") { out[k] = v; continue; }
    const bills: Doc = {};
    for (const [b, x] of Object.entries(v as Record<string, { settings: Doc }>)) {
      const settings: Doc = { ...x.settings };
      for (const [key, ref] of Object.entries(p.settings[b] ?? {})) {
        const run = p.runs[key];
        if (!run) throw new Error(`funnel file: no run for setting ${key}`);
        settings[key] = value(ref, run);
      }
      bills[b] = { ...x, settings };
    }
    out[k] = bills;
  }
  return out as T;
}
