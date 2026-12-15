/**
 * Builds app/public/bundles/precedents.json ("Who already did this", f7/record) from the hand-written list
 * bills/precedents/precedents.json.
 *
 * What: for each place, re-reads every figure from its committed record file by JSON Pointer (the calibration card, and
 *       the Spokane test's forecast and result files that the test record already shows), words it, and records each
 *       source file's SHA-256. A case pointer must land on the case it names. Nothing is computed from a model run and
 *       nothing is scored; a missing or moved figure stops the build.
 * Run:  node app/scripts/build-precedents.ts [--check]   (--check: fail if the committed bundle differs from a rebuild)
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { anchorValue, countText, pointer, type Anchored, type PartSpec, type Precedent, type PrecedentsFile } from "../lib/precedents.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const LIST = "bills/precedents/precedents.json";
const OUT = "app/public/bundles/precedents.json";

interface Ref { src: string; ptr: string }
interface Source {
  about: string; links_source: string; sources: Record<string, string>; kinds: PrecedentsFile["kinds"]; none_note: PrecedentsFile["none_note"];
  places: {
    id: string; case: (Ref & { case_id: string }) | null; place: string; law: string; year: number; kinds: Precedent["kinds"]; like: string; unlike: string;
    links: Precedent["links"]; links_note?: string; test: string; quantity: string;
    before: { template: string; parts: PartSpec[] } | null; before_note?: string;
    after: { years: Ref; total: PartSpec; by_year: Ref | null }; forecast: Ref; inside: Ref;
  }[];
}

export function buildPrecedents(root = ROOT): PrecedentsFile {
  const list = JSON.parse(readFileSync(join(root, LIST), "utf8")) as Source;
  const docs: Record<string, unknown> = {};
  const sources: PrecedentsFile["sources"] = {};
  for (const [k, path] of Object.entries(list.sources)) {
    const raw = readFileSync(join(root, path));
    docs[k] = JSON.parse(raw.toString("utf8"));
    sources[k] = { path, sha256: createHash("sha256").update(raw).digest("hex") };
  }
  const doc = (src: string) => { if (!(src in docs)) throw new Error(`unknown source ${src}`); return docs[src]; };
  const fig = (p: PartSpec): Anchored => ({ text: countText(Math.round(anchorValue(doc(p.src), p))), src: p.src, ptr: p.ptr });
  const places: Precedent[] = list.places.map((s) => {
    if (s.case && (pointer(doc(s.case.src), s.case.ptr) as { case?: string }).case !== s.case.case_id) throw new Error(`${s.id}: ${s.case.ptr} is not ${s.case.case_id}`);
    const years = pointer(doc(s.after.years.src), s.after.years.ptr) as number[];
    const byYear = s.after.by_year ? pointer(doc(s.after.by_year.src), s.after.by_year.ptr) as Record<string, number> : null;
    const q = (k: string): Anchored => fig({ src: s.forecast.src, ptr: `${s.forecast.ptr}/${k}`, rule: "int" });
    const inside = pointer(doc(s.inside.src), s.inside.ptr);
    if (typeof inside !== "boolean") throw new Error(`${s.id}: inside is not a yes or no`);
    let before: Precedent["before"] = null;
    if (s.before) {
      const anchors = s.before.parts.map(fig);
      before = { text: s.before.template.replace(/\{(\d+)\}/g, (_, i: string) => anchors[Number(i)]!.text), anchors };
    }
    return {
      id: s.id, place: s.place, law: s.law, year: s.year, kinds: s.kinds, like: s.like, unlike: s.unlike, links: s.links,
      links_note: s.links_note ?? null, test: s.test, quantity: s.quantity, before, before_note: s.before_note ?? null,
      after: {
        first: years[0]!, last: years[years.length - 1]!, total: fig(s.after.total),
        by_year: byYear ? Object.entries(byYear).map(([y, n]) => ({ year: Number(y), text: countText(n) })) : null,
        by_year_src: s.after.by_year,
      },
      forecast: { p10: q("p10"), p50: q("p50"), p90: q("p90") },
      inside, inside_src: s.inside,
    };
  });
  return { schema_version: 1, about: list.about, links_source: list.links_source, sources, kinds: list.kinds, none_note: list.none_note, places };
}

if (import.meta.main) {
  const text = JSON.stringify(buildPrecedents(), null, 1) + "\n";
  if (process.argv.includes("--check")) {
    if (readFileSync(join(ROOT, OUT), "utf8") !== text) { console.error(`${OUT} differs from a rebuild: run node app/scripts/build-precedents.ts`); process.exit(1); }
    console.log(`${OUT} matches a rebuild`);
  } else {
    writeFileSync(join(ROOT, OUT), text);
    console.log(`wrote ${OUT}`);
  }
}
