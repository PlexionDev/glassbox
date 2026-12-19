// f7/ui (D-561) review follow-up: the chamber table's median cell is a plain number; the extra-figure note in Show the
// math says the figure is not added to the headline; a district page carries the card's own label for any bill (the
// reform read from the state's bundle, with the locked ADU figures); the current-law figure on Compare opens Show the
// math under its own title, never a reform's.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { lockedAdu, resultLabel } from "../../app/lib/resultLabels.ts";
import { currentLawHeading, districtLabel, mechanismsOf } from "../../app/src/components/labelText.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const SRC = (p: string) => readFileSync(join(ROOT, p), "utf8");
const J = (p: string) => JSON.parse(SRC(p));
const B = "app/public/bundles";

test("item 1: the chamber table's median cell is the median alone, the range cell keeps the range words", () => {
  const c = SRC("app/src/components/ChamberView.tsx");
  assert.match(c, /<td className="num"><span data-path=\{p && `\$\{p\}\/p50`\} data-run=\{s\.run_id\}>\{formatCount\(st\.p50\)\}<\/span><\/td>/);
  assert.doesNotMatch(c, /between <span data-path=\{p && `\$\{p\}\/p50`\}/);
  assert.match(c, /<td className="num">between <span data-path=\{p && `\$\{p\}\/p10`\}/);
});

test("item 2: a figure's own chain in Show the math says it is not added to the headline", () => {
  const s = SRC("app/src/components/ShowMath.tsx");
  assert.match(s, /<Steps steps=\{focus\.extra\.steps\} \/>\s*<p className="text-note">The headline's chain follows for context; this figure is not added to it\.<\/p>/);
});

test("item 4: a district carries the card's label for every bill, the reform read from the bundle and the ADU figures locked", () => {
  const adu = lockedAdu(J(`${B}/accuracy.json`));
  assert.ok(adu, "the locked ADU figures are in the record");
  for (const st of ["pa", "nh"]) {
    const a = parseAnswers(J(`${B}/${st}/answers.json`)) as AnswersFile;
    const m = mechanismsOf(a.choices);
    for (const c of a.choices) assert.deepEqual(districtLabel(c.id, m, adu), resultLabel(c, adu), `${st} ${c.id}`);
  }
  const pa = parseAnswers(J(`${B}/pa/answers.json`)) as AnswersFile;
  const hb = districtLabel("hb2186", mechanismsOf(pa.choices), adu)!;
  assert.ok(hb.text.includes(`about ${adu!.ratio} times the estimate`), "the district label quotes the held-back test, as the card does");
  for (const s of J(`${B}/pa/districts/manifest.json`).scenarios as { id: string }[]) assert.ok(districtLabel(s.id, mechanismsOf(pa.choices), adu), `${s.id} has a label`);
  const f = SRC("app/src/components/DistrictFigure.tsx");
  assert.doesNotMatch(f, /"hb2186"|"sb1346"|"middle"/, "no hard-coded bill to reform map");
  assert.match(f, /const adu = useLockedAdu\(\);/);
  assert.match(SRC("app/src/components/DistrictMap.tsx"), /\{!bundle\.manifest\.fixture && <DistrictLabel id=\{s\.id\} mechanisms=\{mechanisms\} \/>\}\s*<p>\{head\}/, "the label again in the district panel, before the figure");
});

test("item 5: the current-law figure on Compare opens Show the math under its own title", () => {
  const pa = parseAnswers(J(`${B}/pa/answers.json`)) as AnswersFile;
  const h = currentLawHeading(pa.state);
  assert.match(h, /^Current law/);
  for (const c of pa.choices) assert.ok(!h.includes(c.label), c.label);
  const cmp = SRC("app/src/components/Compare.tsx");
  assert.equal((cmp.match(/<CurrentLaw [^>]*onShowMath=\{openBaseline\} \/>/g) ?? []).length, 2, "both current-law blocks");
  assert.doesNotMatch(cmp, /<CurrentLaw [^>]*onShowMath=\{openMath\}/);
  assert.match(cmp, /heading: currentLawHeading\(/);
  assert.match(SRC("app/src/components/ShowMath.tsx"), /Show the math: \{focus\.heading \?\? c\.label\}/);
  assert.match(cmp, /setStateAbbr\(e\.target\.value\); setPicks\(\[\]\);/, "picks clear when the state changes");
});
