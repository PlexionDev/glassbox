/**
 * Phase I outputs in bulk (docs/GLASSBOX-DASHBOARD-SPEC.md Section 11): the same generators the outputs page runs
 * (app/lib/outputs), from the committed bundles, written as standalone HTML (print to PDF from a browser), CSV for
 * every table and chart, and shareable chart images (SVG).
 *
 * Usage:
 *   node app/scripts/build-outputs.ts --sample [--out docs/generated/outputs]   the sample set (HTML only): the state,
 *       House District 12, Senate District 37 and Allegheny County, each for HB 2186 and HB 2185, all six outputs
 *   node app/scripts/build-outputs.ts --sample --check                         fails if the committed samples differ
 *   node app/scripts/build-outputs.ts --all [--docs report,memo] [--out outputs/app-outputs]
 *       standing pages: every PA county, House and Senate district and the state, for each tracked bill, with CSVs and
 *       chart images (default docs: report)
 *   node app/scripts/build-outputs.ts --one --geo house:012 --policy hb2185 [--economy typical] [--lv homes_per_lot:3]
 *       [--out dir] [--extras]   one area and policy, all six outputs (--extras: CSVs and chart images too)
 * Every document passes checkDoc (every number anchored to its file and pointer and matching it under its rule; no
 * dash, no banned word; the your-assumptions banner exactly when settings changed) before it is written, or the run
 * fails. The samples are checked again by the Rules Gate's R14 (tools/brief_check.py).
 */
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import type { Economy } from "../lib/answers.ts";
import { parseLevers } from "../lib/levers.ts";
import { readLeversSync } from "./levers-read.ts";
import { parseExhibit } from "../lib/economicEvidence.ts";
import { parseEvidence } from "../lib/evidence.ts";
import type { Geo, PolicyId } from "../lib/workspace.ts";
import { checkDoc, docCsvs, docHtml } from "../lib/outputs/doc.ts";
import { chartImageFor, DOC_KINDS, f5Paths, generate, makeCtx, placePath, TRACKED_BILLS, type Bundles, type DocKind, type OutView } from "../lib/outputs/generate.ts";
import type { Palette } from "../lib/outputs/chart.ts";
import type { LensArea } from "../lib/funnel.ts";
import { decodeLensArea } from "../lib/lensFormat.ts";
import { decodeFunnelArea } from "../lib/funnelPacked.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as never;
export const CSS = readFileSync(join(ROOT, "app/src/theme/outputs-doc.css"), "utf8");
const PALETTE = J("app/src/theme/chart-palette.json") as Palette;

let base: Omit<Bundles, "place"> | null = null;
export function bundles(geo: Geo): Bundles {
  const ev = base?.ev ?? parseEvidence(J("app/public/bundles/evidence.json"));
  base ??= {
    ws: J("app/public/bundles/pa/workspace.json"), hist: J("app/public/bundles/pa/history.json"), ans: J("app/public/bundles/pa/answers.json"),
    acc: J("app/public/bundles/accuracy.json"), lv: readLeversSync(join(ROOT, "app/public/bundles/pa/levers.json")) as never, bills: J("app/public/bundles/pa/bills.json"),
    stplace: J("app/public/bundles/pa/places/state/42.json"), lit: J("knowledge/econ-style/sources.json"), traps: J("knowledge/traps/catalog.json"),
    fiscal: J("app/public/bundles/pa/fiscal.json"), pair: J("app/public/bundles/pa/districts/draws.json"), figs: J("app/public/bundles/display_figures.json"), ev,
    economic: parseExhibit(J("app/public/bundles/economic_evidence.json"), ev),
  };
  return { ...base, place: J(placePath(geo)), ...f5For(geo), ...(geo.kind === "house" || geo.kind === "senate" ? { fiscalDistricts: fiscalDistricts() } : {}) };
}

/** D-402: every scenario's district public budgets (bundles/pa/fiscal_districts), read once. */
let fdCache: Record<string, unknown> | null = null;
function fiscalDistricts(): Record<string, unknown> {
  if (fdCache) return fdCache;
  const dir = join(ROOT, "app/public/bundles/pa/fiscal_districts");
  fdCache = existsSync(dir) ? Object.fromEntries(readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => [f.replace(/\.json$/, ""), J(`app/public/bundles/pa/fiscal_districts/${f}`)])) : {};
  return fdCache;
}

/** D-392: the freeze-5 funnel files for the area when they are in the build (the funnel and Pencils files both, the lenses optional). */
function f5For(geo: Geo): Pick<Bundles, "f5"> {
  const p = f5Paths(geo);
  if (![p.fi, p.fa, p.pi, p.pa].every((f) => existsSync(join(ROOT, f)))) return {};
  const lens = p.la && p.li && existsSync(join(ROOT, p.la)) && existsSync(join(ROOT, p.li));
  const la = lens ? decodeLensArea<LensArea>(J(p.la!)) : null, li = lens ? J(p.li!) : null;
  return { f5: { fi: J(p.fi), fa: decodeFunnelArea(J(p.fa)), pi: J(p.pi), pa: J(p.pa), la, li, paths: lens ? { fi: p.fi, fa: p.fa, pi: p.pi, pa: p.pa, la: p.la } : { fi: p.fi, fa: p.fa, pi: p.pi, pa: p.pa } } };
}

export const SAMPLES: { slug: string; geo: Geo }[] = [
  { slug: "state", geo: { kind: "state", id: null } },
  { slug: "house-012", geo: { kind: "house", id: "012" } },
  { slug: "senate-037", geo: { kind: "senate", id: "037" } },
  { slug: "county-42003", geo: { kind: "county", id: "42003" } },
];
export const SAMPLE_BILLS: PolicyId[] = ["hb2186", "hb2185"];

export function render(v: OutView, kind: DocKind): { html: string; csvs: { name: string; csv: string }[]; image: { name: string; svg: string } } {
  const c = makeCtx(bundles(v.geo), v);
  const d = generate(c, kind);
  const probs = checkDoc(d, c.r, { yours: c.yours });
  if (probs.length) throw new Error(`${kind} for ${v.geo.kind}:${v.geo.id ?? ""} ${v.policy}: ${probs.slice(0, 5).join(" | ")}`);
  return { html: docHtml(d, CSS), csvs: docCsvs(d), image: chartImageFor(c, PALETTE) };
}

function write(dir: string, v: OutView, kinds: DocKind[], extras: boolean, files: Map<string, string>): void {
  for (const k of kinds) {
    const o = render(v, k);
    files.set(join(dir, `${k}.html`), o.html);
    if (extras) {
      for (const f of o.csvs) files.set(join(dir, "data", `${k}-${f.name}`), f.csv);
      files.set(join(dir, o.image.name), o.image.svg);
    }
  }
}
const flush = (files: Map<string, string>) => { for (const [p, t] of files) { mkdirSync(dirname(p), { recursive: true }); writeFileSync(p, t); } };
const KINDS = DOC_KINDS.map((d) => d.id);

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const { values } = parseArgs({ options: { sample: { type: "boolean" }, all: { type: "boolean" }, one: { type: "boolean" }, check: { type: "boolean" }, extras: { type: "boolean" },
    out: { type: "string" }, docs: { type: "string" }, geo: { type: "string" }, policy: { type: "string" }, economy: { type: "string" }, lv: { type: "string" } } });
  const files = new Map<string, string>();
  if (values.sample) {
    const out = values.out ?? join(ROOT, "docs/generated/outputs");
    for (const s of SAMPLES) for (const b of SAMPLE_BILLS) write(join(out, `pa-${b}-${s.slug}`), { geo: s.geo, policy: b, economy: "typical", user: {} }, KINDS, !!values.extras, files);
    if (values.check) {
      const bad = [...files].filter(([p, t]) => !existsSync(p) || readFileSync(p, "utf8") !== t).map(([p]) => p);
      const extra = existsSync(out) ? readdirSync(out, { recursive: true }).map(String).filter((f) => f.endsWith(".html")).map((f) => join(out, f)).filter((p) => !files.has(p)) : [];
      if (bad.length || extra.length) { console.error(`outputs: ${bad.length} sample(s) differ, ${extra.length} not generated: ${[...bad, ...extra].slice(0, 5).join(", ")}; rerun node app/scripts/build-outputs.ts --sample`); process.exit(1); }
      console.log(`outputs: ${files.size} samples current`);
      process.exit(0);
    }
  } else if (values.all) {
    const out = values.out ?? join(ROOT, "outputs/app-outputs");
    const kinds = (values.docs ?? "report").split(",") as DocKind[];
    const ws = bundles({ kind: "state", id: null }).ws;
    const geos: Geo[] = [{ kind: "state", id: null }, ...Object.keys(ws.counties).map((id): Geo => ({ kind: "county", id })),
      ...(["house", "senate"] as const).flatMap((ch) => Object.keys(ws.districts[ch]).map((id): Geo => ({ kind: ch, id })))];
    for (const g of geos) for (const b of TRACKED_BILLS) write(join(out, `pa-${b}-${g.kind === "state" ? "state" : `${g.kind}-${g.id}`}`), { geo: g, policy: b, economy: "typical", user: {} }, kinds, true, files);
    flush(files);
    console.log(`outputs: ${geos.length} areas x ${TRACKED_BILLS.length} bills, ${files.size} files in ${out}`);
    process.exit(0);
  } else if (values.one) {
    const [k, id] = (values.geo ?? "state").split(":");
    const geo: Geo = k === "state" ? { kind: "state", id: null } : { kind: k as Geo["kind"], id: id ?? null };
    const v: OutView = { geo, policy: (values.policy ?? "current") as PolicyId, economy: (values.economy ?? "typical") as Economy, user: parseLevers(values.lv ? `?lv=${values.lv}` : "") };
    write(values.out ?? join(ROOT, "outputs/app-outputs/one"), v, KINDS, !!values.extras, files);
  } else {
    console.error("usage: build-outputs.ts --sample [--check] | --all [--docs report,memo] | --one --geo house:012 --policy hb2185 [--lv k:v]");
    process.exit(2);
  }
  flush(files);
  console.log(`outputs: wrote ${files.size} files`);
}
