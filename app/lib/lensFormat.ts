/**
 * Reads a lens area file (bundles/pa/lenses/<kind>/<id>.json) into the plain result document the lens views read.
 *
 * What:   The shipped files use format f5-lenses-2 (the lens bundle builder packs them; D-410): each policy's
 *         official setting stays plain under results.<policy>.settings.official, and every stored lever setting sits
 *         in `packed` (a string table, distinct checks, distinct results). decodeLensArea rebuilds the plain document
 *         (schema f5-lenses-1, app/schemas/lenses-area.schema.json) exactly as the builder made it, key order
 *         included: nothing is rounded or computed here. A file already in the plain form (the synthetic fixtures)
 *         is returned as it is.
 *         The app and the lens bundle builder share no code (each side's separation test), so the builder keeps a copy
 *         of this file that must stay identical byte for byte; its tests check that, and decode every shipped area
 *         file with it against a fresh build.
 * Inputs/outputs: plain JSON values; no I/O.
 */

type Doc = Record<string, any>;

export const PACKED_SCHEMA = "f5-lenses-2";
export const PLAIN_SCHEMA = "f5-lenses-1";
const RUN_SLOT = "{run}";

export function decodeLensArea<T = Doc>(file: unknown): T {
  const f = file as Doc;
  if (f["schema_version"] === PLAIN_SCHEMA) return f as T;
  if (f["schema_version"] !== PACKED_SCHEMA) throw new Error(`lens file ${String(f["kind"])}/${String(f["id"])}: unknown schema ${String(f["schema_version"])}`);
  const p = f["packed"] as { strings: string[]; checks: unknown[][]; results: unknown[][]; settings: Record<string, Record<string, number>> } | undefined;
  const S = p?.strings ?? [];
  const str = (i: unknown) => { const v = S[i as number]; if (v === undefined) throw new Error(`lens file: string ${String(i)} missing`); return v; };
  const check = (i: number, run: string): Doc => {
    const t = p!.checks[i];
    if (!t) throw new Error(`lens file: check ${i} missing`);
    const [lens, id, label, outcome, v, units, band, source, used, reason, county] = t as [number, number, number, number, number | null | [number], number, number, number, number, number, number];
    const c: Doc = { lens: str(lens), id: str(id), label: str(label), outcome: str(outcome), value: Array.isArray(v) ? str(v[0]) : v, units: str(units), band: str(band),
      source: str(source).split(`outputs/levers/${RUN_SLOT}/`).join(`outputs/levers/${run}/`), used: used === 1 };
    if (reason !== -1) c["not_used_reason"] = str(reason);
    if (county !== -1) c["county_value"] = county === 1;
    return c;
  };
  const result = (i: number, run: string): Doc => {
    const t = p!.results[i];
    if (!t) throw new Error(`lens file: result ${i} missing`);
    const [strip, bl, bt, ids] = t as [number[][], number, number, number[]];
    return {
      strip: strip.map(([lens, outcome, basis, label, fragile]) => ({ lens: str(lens), outcome: str(outcome), basis: str(basis), ...(label !== -1 ? { basis_label: str(label) } : {}), fragile: fragile === 1 })),
      bottleneck: { lens: bl === -1 ? null : str(bl), text: str(bt) },
      checks: ids.map((x) => check(x, run)),
    };
  };
  const results: Doc = {};
  for (const [policy, x] of Object.entries(f["results"] as Record<string, { settings: Doc }>)) {
    const settings: Doc = { official: x.settings["official"] };
    // a lever setting's key is the stored run it was read from (with "__detached" when shown on its detached ADU
    // benchmark, D-414)
    for (const [key, i] of Object.entries(p?.settings[policy] ?? {})) settings[key] = result(i, key.replace(/__detached$/, ""));
    results[policy] = { settings };
  }
  return { schema_version: PLAIN_SCHEMA, kind: f["kind"], id: f["id"], name: f["name"], results } as T;
}
