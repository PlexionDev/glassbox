/**
 * The packed lens area file (format f5-lenses-2; app/lib/lensFormat.ts decodes it; docs/f5-wiring/APP.md).
 *
 * What:   pack() turns one area file of buildF5 (schema f5-lenses-1: results.<policy>.settings.<key> = { strip,
 *         bottleneck, checks }) into the shipped form, losslessly:
 *         - results.<policy>.settings.official stays exactly as built (plain JSON, so every document anchor into
 *           /results/<policy>/settings/official resolves in the file itself and a reader can open it by hand);
 *         - every other setting (one stored lever run each) goes into `packed`: a string table, a table of distinct
 *           checks, a table of distinct results, and per policy the setting key and the result it reads.
 *         Sources name the run they were read from (outputs/levers/<run>/run_42.json); for a lever setting the run is
 *         the setting key itself (less "__detached", D-411), so the packed source holds "{run}" and decoding puts the run back.
 *         Nothing is rounded or recomputed: numbers are stored as built, so decoding gives the built file byte for
 *         byte (tests/f5pack.test.ts checks every area and run against buildF5).
 * Why:    265 stored runs made the plain bundle 1.5 GB; the same checks repeat across settings and areas, and the
 *         same strings across checks (D-410).
 * Inputs: one built area document. Output: plain JSON value.
 */

type Doc = Record<string, any>;

export const PACKED_SCHEMA = "f5-lenses-2";
export const RUN_SLOT = "{run}";

/** Check field order as buildF5 writes it (toCheck, the reach check, the not-reached rows). */
const CHECK_KEYS = ["lens", "id", "label", "outcome", "value", "units", "band", "source", "used", "not_used_reason", "county_value"] as const;

export function pack(area: Doc): Doc {
  const strings: string[] = [], sIdx = new Map<string, number>();
  const s = (x: string) => { let i = sIdx.get(x); if (i === undefined) { i = strings.length; strings.push(x); sIdx.set(x, i); } return i; };
  const checks: unknown[][] = [], cIdx = new Map<string, number>();
  const results: unknown[][] = [], rIdx = new Map<string, number>();
  const settings: Record<string, Record<string, number>> = {};
  const plain: Doc = {};
  for (const [policy, x] of Object.entries(area["results"] as Record<string, { settings: Record<string, Doc> }>)) {
    plain[policy] = { settings: { official: x.settings["official"] } };
    for (const [key, r] of Object.entries(x.settings)) {
      if (key === "official") continue;
      const runPath = `outputs/levers/${key.replace(/__detached$/, "")}/`;
      const ids = (r["checks"] as Doc[]).map((c) => {
        const keys = Object.keys(c);
        if (keys.some((k, i) => k !== CHECK_KEYS.filter((q) => q in c)[i]) || keys.length > CHECK_KEYS.length) throw new Error(`pack: unexpected check fields ${keys.join(",")}`);
        if (String(c["source"]).includes(RUN_SLOT)) throw new Error("pack: a source already holds the run slot");
        const v = c["value"];
        const t = [s(c["lens"]), s(c["id"]), s(c["label"]), s(c["outcome"]), v === null || typeof v === "number" ? v : [s(String(v))], s(c["units"]), s(c["band"]),
          s(String(c["source"]).split(runPath).join(`outputs/levers/${RUN_SLOT}/`)), c["used"] ? 1 : 0,
          "not_used_reason" in c ? s(c["not_used_reason"]) : -1, "county_value" in c ? (c["county_value"] ? 1 : 0) : -1];
        if (typeof v !== "number" && v !== null && typeof v !== "string") throw new Error(`pack: value ${String(v)}`);
        const k = JSON.stringify(t);
        let i = cIdx.get(k);
        if (i === undefined) { i = checks.length; checks.push(t); cIdx.set(k, i); }
        return i;
      });
      const strip = (r["strip"] as Doc[]).map((l) => {
        if (Object.keys(l).join(",") !== ["lens", "outcome", "basis", ..."basis_label" in l ? ["basis_label"] : [], "fragile"].join(",")) throw new Error(`pack: unexpected strip fields ${Object.keys(l).join(",")}`);
        return [s(l["lens"]), s(l["outcome"]), s(l["basis"]), "basis_label" in l ? s(l["basis_label"]) : -1, l["fragile"] ? 1 : 0];
      });
      const b = r["bottleneck"] as { lens: string | null; text: string };
      if (Object.keys(r).join(",") !== "strip,bottleneck,checks" || Object.keys(b).join(",") !== "lens,text") throw new Error("pack: unexpected result fields");
      const t = [strip, b.lens === null ? -1 : s(b.lens), s(b.text), ids];
      const k = JSON.stringify(t);
      let i = rIdx.get(k);
      if (i === undefined) { i = results.length; results.push(t); rIdx.set(k, i); }
      (settings[policy] ??= {})[key] = i;
    }
  }
  const out: Doc = { schema_version: PACKED_SCHEMA, kind: area["kind"], id: area["id"], name: area["name"], results: plain };
  if (Object.keys(settings).length) out["packed"] = { strings, checks, results, settings };
  return out;
}
