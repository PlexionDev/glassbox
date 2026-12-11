// Front lane, Paul's rulings of 2026-12-10 on the map page: the ADU bills lead with a "likely high" label; missing
// middle, the fee response, parking and transit are labeled scenarios, never ranked; a bill that died says so, from
// the bill-status data.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { diedLine, leadFirst, scenarioLabel } from "../../app/src/components/hero/rulings.ts";
import type { Choice } from "../../app/lib/answers.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const answers = JSON.parse(read("app/public/bundles/pa/answers.json")) as { choices: Choice[] };
const watch = JSON.parse(read("app/public/bundles/bill_watch.json")) as { states: Record<string, { session: string; encoded: { bill: string }[] }> };

test("the ADU bills lead: first in the menu and the bill the front page opens on", () => {
  const { lead, scenarios } = leadFirst(answers.choices);
  assert.deepEqual(lead.map((c) => c.id), ["hb2186", "sb1346"]);
  assert.ok(scenarios.every((c) => c.mechanism !== "adu" || c.kind !== "bill"));
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /const first = leadFirst\(answers\.choices\)\.lead\[0\]/);
  assert.match(fd, /<optgroup label="Accessory dwelling unit bills">/);
  assert.match(fd, /<optgroup label="Other bills, shown as scenarios">/);
  assert.match(fd, /<optgroup label="Benchmark reforms, shown as scenarios">/);
});

test("labels in Paul's words, before the number, on the card and the area card", () => {
  assert.match(scenarioLabel({ mechanism: "adu" })!, /^Likely high/);
  assert.equal(scenarioLabel({ mechanism: "missing_middle" }), "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.");
  assert.match(scenarioLabel({ mechanism: "fees" })!, /fails its check against published studies/);
  for (const m of ["parking", "tod"]) assert.match(scenarioLabel({ mechanism: m })!, /no past reform to test against; the one direct US study found no effect/);
  const hp = read("app/src/components/hero/HeroPanel.tsx");
  assert.ok(hp.indexOf("data-ruling-label") < hp.indexOf('<h2 id="hero-answer"'), "label before the headline number");
  // scenarios leave the headline slot: their sentence is set small, not as the headline
  assert.match(hp, /scenario \? " hero-sentence-scenario" : ""/);
  assert.match(read("app/src/components/hero/FrontDoor.tsx"), /scenario=\{!!choice && !menu\.lead\.includes\(choice\)\}/);
  assert.match(read("app/src/theme/hero.css"), /\.hero-sentence\.hero-sentence-scenario \{ font-size: 16px/);
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.ok(fd.indexOf("{pickedFig?.q && ruling &&") < fd.indexOf('<p className="hero-area-figure">About'), "label before the area number");
  for (const m of ["adu", "missing_middle", "fees", "parking", "tod"]) {
    const t = scenarioLabel({ mechanism: m })!;
    assert.doesNotMatch(t, /[–—]|\b[DER]-\d/);
  }
});

test("no ranking of effects on the map page, so transit is never ranked largest", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.doesNotMatch(fd, /largest effect|biggest effect|ranked|\.sort\(\(a, b\) => b\.(p50|q)/);
});

test("a bill that died: the line comes from the bill-status data, never fixed text", () => {
  // today's file marks no bill as dead, so nothing shows
  for (const c of watch.states.PA!.encoded) assert.equal(diedLine(watch, "PA", c.bill), null);
  const dead = structuredClone(watch) as unknown as { states: Record<string, { session_ended?: boolean; encoded: { bill: string; died?: boolean }[] }> };
  dead.states.PA!.encoded[0]!.died = true;
  assert.equal(diedLine(dead, "PA", dead.states.PA!.encoded[0]!.bill), "Died at the end of the 2025 to 2026 session; analyzed as a proposal.");
  const ended = structuredClone(watch) as unknown as { states: Record<string, { session_ended?: boolean; session: string }> };
  ended.states.PA!.session_ended = true;
  assert.match(diedLine(ended, "PA", "hb2186")!, /died at the end of the 2025 to 2026 session; analyzed as a proposal/i);
  assert.equal(diedLine(null, "PA", "hb2186"), null);
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /json\("bill_watch\.json"\)/);
  assert.match(fd, /billStatus=\{died\}/);
  assert.doesNotMatch(fd, /2025 to 2026/);
});
