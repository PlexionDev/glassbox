// Range words (Paul's ruling, 2026-12-11, lead's call): a result range is never called "80%" anywhere a reader sees it.
// Back-tests show the ranges do not hold four outcomes in five everywhere (states about 94%, bust windows 49 to 64%, small
// counties about 40%), so every surface says "range", explained once as "between X and Y in four of every five of the
// model's simulated futures" (app/lib/knownFacts.ts RANGE_CHANCE). This test fails if "80%" (or "80 percent") is used to
// name a range, interval or band in any committed bundle, any generated document, the submission documents, or any
// string the app renders (the law package's own text is checked in its tests). Data keys (inside_80pct, forecast_80pct) and code comments are not text a
// reader sees and are not checked. Sealed paths are never opened (docs/generated/runs/mt.json is skipped by name).
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { plainRange, rangeBetween, RANGE_CHANCE } from "../../app/lib/knownFacts.ts";

const ROOT = join(import.meta.dirname, "..", "..");
/** "80% range", "80 percent ranges", "80%</span> range", "80% likely range", "80% interval", "80% band", "middle 80% of". */
export const EIGHTY_RANGE = /\b80 ?(?:%|percent)(?:<\/span>)?\s+(?:likely\s+)?(?:ranges?|intervals?|bands?)\b|\bmiddle 80 ?%/i;
const SEALED = new Set(["docs/generated/runs/mt.json"]);

function walk(dir: string, exts: string[], out: string[] = []): string[] {
  for (const name of readdirSync(join(ROOT, dir))) {
    const rel = `${dir}/${name}`;
    if (SEALED.has(rel)) continue;
    if (statSync(join(ROOT, rel)).isDirectory()) walk(rel, exts, out);
    else if (exts.some((e) => name.endsWith(e))) out.push(rel);
  }
  return out;
}
function hits(rel: string, text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(new RegExp(EIGHTY_RANGE.source, "gi"))) out.push(`${rel}: ...${text.slice(Math.max(0, m.index! - 60), m.index! + 40)}...`);
  return out;
}
/** Source text with comments removed: what can reach a reader is in the strings. */
const noComments = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").split("\n").filter((l) => !/^\s*\/\//.test(l)).join("\n");

test("the pattern catches the old wording and passes the new", () => {
  for (const s of ["80% range 4,563 to 14,143", "the 80% ranges held", '<span class="k" data-lit="interval">80%</span> range', "80% likely range", "middle 80% of draws", "an 80 percent interval"])
    assert.match(s, EIGHTY_RANGE, s);
  for (const s of ["range 4,563 to 14,143, median 8,232", "0.563 vs 80% target (band 70 to 90%)", "80% loan-to-value", "At least 80% of the reference place's lot room.", rangeBetween("4,563", "14,143")])
    assert.doesNotMatch(s, EIGHTY_RANGE, s);
  assert.equal(rangeBetween("4,563", "14,143"), `between 4,563 and 14,143 ${RANGE_CHANCE}`);
  assert.equal(plainRange("Inside the 80% range, below the 50% range; an 80% range; 80% ranges"), "Inside the range, below the 50% range; a range; ranges");
});

test("no committed bundle calls a range 80%", () => {
  const files = walk("app/public/bundles", [".json"]);
  assert.ok(files.length > 100, "the bundles are there");
  const bad = files.flatMap((f) => hits(f, readFileSync(join(ROOT, f), "utf8")));
  assert.deepEqual(bad.slice(0, 10), [], `${bad.length} place(s)`);
});

test("no generated document or submission document calls a range 80%", () => {
  const files = [...walk("docs/generated", [".md", ".html", ".json"]),
    "docs/MODEL_ASSUMPTIONS_OVERVIEW.md", "docs/POLICY_SCENARIO_COMPARISON.md", "docs/MODEL_AND_ASSUMPTIONS.md", "docs/DISCLOSURES.md",
    "docs/WEAKNESSES.md", "README.md", "app/README.md"];
  assert.ok(files.length > 100, "the generated documents are there");
  const bad = files.flatMap((f) => hits(f, readFileSync(join(ROOT, f), "utf8")));
  assert.deepEqual(bad.slice(0, 10), [], `${bad.length} place(s)`);
});

test("no string the app or its builders render calls a range 80%", () => {
  const files = [...walk("app/src", [".ts", ".tsx"]), ...walk("app/lib", [".ts"]), ...walk("app/scripts", [".ts"]),
    "app/display_rules.json"];
  const bad = files.flatMap((f) => hits(relative(ROOT, join(ROOT, f)), noComments(readFileSync(join(ROOT, f), "utf8"))));
  assert.deepEqual(bad, []);
});

test("the Python generators of the briefs, the Overview blocks and the funnel bundles do not write the old wording", () => {
  for (const f of ["pipeline/briefs.py", "pipeline/funnel_geo.py"]) {
    const code = readFileSync(join(ROOT, f), "utf8").split("\n").filter((l) => !/^\s*#/.test(l)).join("\n");
    assert.deepEqual(hits(f, code), [], f);
    assert.doesNotMatch(code, /Lit\("interval", "80%"\)/, f);
  }
  // pipeline/doc_blocks.py keeps the literal only for the registered texts (old=True) and the calibration card's record
  const blocks = readFileSync(join(ROOT, "pipeline/doc_blocks.py"), "utf8");
  assert.equal((blocks.match(/Lit\("interval", "80%"\)/g) ?? []).length, 1, "one literal, behind _iv(old)");
});
