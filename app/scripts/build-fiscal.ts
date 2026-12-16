/**
 * Builds the public-budgets bundles (win plan N7, W8a; D-357): app/public/bundles/<abbr>/fiscal.json for the states with
 * fiscal outputs (Pennsylvania, New Hampshire, Indiana, Kansas, Oklahoma and, D-460 and D-545, every other covered state with a
 * fiscal output; Montana is sealed), from validation/fiscal/fiscal_<fips>.json (pipeline/fiscal.py,
 * D-354, D-355, D-356).
 *
 * What: a pruned copy of the fiscal output, at the same JSON Pointers: every kept value is copied as stored, nothing is
 *       computed, rounded or renamed. Dropped: the school-millage cross-check (a check of the inputs, not shown) and
 *       each closure level's per-county rows (the statewide summary of the consistency check is kept). The source's
 *       SHA-256 is recorded under "_bundle". The Rules Gate's number check (tools/brief_check.py fiscal_bundle_problems)
 *       re-reads the source and compares every kept value at its pointer, so the panel and the generated outputs, which
 *       read this bundle, are anchored to validation/fiscal.
 * Run:  node app/scripts/build-fiscal.ts [--check]   (--check: fail if a committed bundle differs from a fresh build)
 */
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
/** D-460: the 44 states and DC (45) added to the fiscal calculation (pipeline/fiscal_states.py NEW, same order). */
export const NEW_STATES: { fips: string; abbr: string }[] = (
  "01al 02ak 04az 05ar 06ca 08co 09ct 10de 11dc 12fl 13ga 15hi 16id 17il 19ia 21ky 22la 23me 24md 25ma 26mi 27mn 28ms 29mo " +
  "31ne 32nv 34nj 35nm 36ny 37nc 38nd 39oh 41or 44ri 45sc 46sd 47tn 48tx 49ut 50vt 51va 53wa 54wv 55wi 56wy"
).split(" ").map((x) => ({ fips: x.slice(0, 2), abbr: x.slice(2) }));
export const FISCAL_BUNDLES: { fips: string; abbr: string }[] = [
  { fips: "42", abbr: "pa" },
  { fips: "33", abbr: "nh" }, // freeze-5 (D-404): New Hampshire from Census and ACS inputs
  { fips: "18", abbr: "in" },
  { fips: "20", abbr: "ks" },
  { fips: "40", abbr: "ok" }, // D-416: Oklahoma from Census and ACS inputs and its published run
  // D-460 (fiscal states lane): every other covered state, once pipeline/fiscal.py has written its output from the
  // version 6 run (Montana, 30, is sealed and never listed)
  ...NEW_STATES.filter((s) => existsSync(join(ROOT, `validation/fiscal/fiscal_${s.fips}.json`))),
];
export const DROPPED = ["/crosscheck_school_millage", "/closure/levels/<level>/by_county"];
type Json = Record<string, unknown>;

export function buildFiscal(fips: string): Json {
  const src = `validation/fiscal/fiscal_${fips}.json`;
  const buf = readFileSync(join(ROOT, src));
  const doc = JSON.parse(buf.toString("utf8")) as Json;
  if ("_bundle" in doc) throw new Error(`${src}: already has a _bundle key`);
  delete doc.crosscheck_school_millage;
  const levels = ((doc.closure as Json | undefined)?.levels ?? {}) as Record<string, Json>;
  for (const l of Object.values(levels)) if (l) delete l.by_county; // a level with no county to check is stored as null
  return {
    _bundle: {
      about: "Public budgets by level of government for the app (D-357): a pruned copy of the fiscal output at the same JSON Pointers, values as stored. Built by app/scripts/build-fiscal.ts; checked against the source by the Rules Gate's number check.",
      decision: "D-357",
      source: { path: src, sha256: createHash("sha256").update(buf).digest("hex") },
      dropped: DROPPED,
    },
    ...doc,
  };
}

export const bundlePath = (abbr: string) => join(ROOT, "app", "public", "bundles", abbr, "fiscal.json");

/** D-402: each scenario's district file (validation/fiscal/districts_<fips>/<scenario>.json), copied whole with its
 *  source's SHA-256 to app/public/bundles/<abbr>/fiscal_districts/<scenario>.json (checked by the Rules Gate). */
export function districtBundles(fips: string): { name: string; text: string }[] {
  const doc = JSON.parse(readFileSync(join(ROOT, `validation/fiscal/fiscal_${fips}.json`), "utf8")) as { scenarios: Record<string, { districts?: { file?: string } }> };
  return Object.entries(doc.scenarios).filter(([, s]) => s.districts?.file).map(([key, s]) => {
    const src = s.districts!.file!;
    const buf = readFileSync(join(ROOT, src));
    const body = JSON.parse(buf.toString("utf8")) as Json;
    return { name: `${key}.json`, text: JSON.stringify({ _bundle: { about: "District public budgets (D-402): a copy of the district file at the same JSON Pointers, values as stored.", decision: "D-402", source: { path: src, sha256: createHash("sha256").update(buf).digest("hex") } }, ...body }) + "\n" };
  });
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const check = process.argv.includes("--check");
  const bad: string[] = [];
  for (const s of FISCAL_BUNDLES) {
    const text = JSON.stringify(buildFiscal(s.fips)) + "\n";
    const out = bundlePath(s.abbr);
    if (check) { if (!existsSync(out) || readFileSync(out, "utf8") !== text) bad.push(out); continue; }
    mkdirSync(dirname(out), { recursive: true }); // D-545: a state's folder may come from its run lane's branch
    writeFileSync(out, text);
    console.log(`wrote app/public/bundles/${s.abbr}/fiscal.json (${Math.round(text.length / 1024)} KB) from validation/fiscal/fiscal_${s.fips}.json`);
  }
  for (const s of FISCAL_BUNDLES) for (const d of districtBundles(s.fips)) {
    const out = join(ROOT, "app", "public", "bundles", s.abbr, "fiscal_districts", d.name);
    if (check) { if (!existsSync(out) || readFileSync(out, "utf8") !== d.text) bad.push(out); continue; }
    mkdirSync(dirname(out), { recursive: true });
    writeFileSync(out, d.text);
  }
  if (check) {
    if (bad.length) { console.error(`fiscal bundles differ from a fresh build: ${bad.join(", ")}; rerun node app/scripts/build-fiscal.ts`); process.exit(1); }
    console.log("fiscal bundles current");
  }
}
