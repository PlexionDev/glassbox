// Front lane, states core lane's request: Montana (FIPS 30) is sealed, so no hero, bundle or map file carries a row of
// it. Files are scanned by key only; an assertion names the file and the path, never a value.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";

const ROOT = join(import.meta.dirname, "..", "..");
const DIRS = ["app/public/bundles", "app/public/hero"].map((d) => join(ROOT, d));
const FIG = /^(p10|p50|p90|five_year_total|baseline|baseline_five_year|fig|figures|draws|quantiles|median)$/i;

function jsonFiles(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? jsonFiles(p) : n.endsWith(".json") ? [p] : [];
  });
}
const isMontana = (o: Record<string, unknown>) =>
  ["abbr", "state_abbr", "state"].some((k) => o[k] === "MT") || ["fips", "state_fips", "statefp", "STATEFP"].some((k) => String(o[k] ?? "") === "30");
const hasFigures = (o: Record<string, unknown>) => Object.keys(o).some((k) => FIG.test(k));

function scan(v: unknown, path: string, out: string[]): void {
  if (Array.isArray(v)) { v.forEach((x, i) => scan(x, `${path}[${i}]`, out)); return; }
  if (!v || typeof v !== "object") return;
  const o = v as Record<string, unknown>;
  if (isMontana(o) && hasFigures(o)) out.push(`${path}: a Montana row with figures`);
  for (const [k, x] of Object.entries(o)) {
    if (/^(MT|30|published_MT|all_states_MT|mt)$/.test(k) && x && typeof x === "object") out.push(`${path}.${k}: keyed by Montana`);
    scan(x, `${path}.${k}`, out);
  }
}

test("no hero, bundle or map file carries Montana (FIPS 30)", () => {
  assert.equal(existsSync(join(ROOT, "app/public/bundles/mt")), false, "no Montana bundle folder");
  const problems: string[] = [];
  for (const f of DIRS.flatMap(jsonFiles)) scan(JSON.parse(readFileSync(f, "utf8")), relative(ROOT, f), problems);
  assert.deepEqual(problems, []);
});

test("hero.json: Montana dropped by key, and its generator never writes it", () => {
  const h = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/hero.json"), "utf8")) as { runs: Record<string, unknown>; baselines: { abbr: string }[]; baselines_missing: { abbr: string }[] };
  assert.ok(!("published_MT" in h.runs) && !("all_states_MT" in h.runs));
  assert.ok(!h.baselines.some((b) => b.abbr === "MT") && !h.baselines_missing.some((b) => b.abbr === "MT"));
  const gen = readFileSync(join(ROOT, "app/scripts/build-hero-bundles.ts"), "utf8");
  assert.match(gen, /export const SEALED_STATES = new Set\(\["MT"\]\);/);
  assert.match(gen, /if \(SEALED_STATES\.has\(s\.abbr\)\) continue;\n    const ptr/);
});
