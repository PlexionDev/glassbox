// Front lane, Paul's rulings of 2026-12-10 on the map page: the ADU bills lead with a "likely high" label; missing
// middle, the fee response, parking and transit are labeled scenarios, never ranked; a bill that died says so, from
// the bill-status data.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { diedLine, leadFirst } from "../../app/src/components/hero/rulings.ts";
import { parseAnswers, type Choice } from "../../app/lib/answers.ts";
import { heroAnswer } from "../../app/lib/hero.ts";
import { leadChoice } from "../../app/lib/resultLabels.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const answers = JSON.parse(read("app/public/bundles/pa/answers.json")) as { choices: Choice[] };
const watch = JSON.parse(read("app/public/bundles/bill_watch.json")) as { states: Record<string, { session: string; encoded: { bill: string }[] }> };

test("the ADU bills lead: first in the menu and the bill the front page opens on", () => {
  const { lead, scenarios } = leadFirst(answers.choices);
  assert.deepEqual(lead.map((c) => c.id), ["hb2186", "sb1346"]);
  assert.ok(scenarios.every((c) => c.mechanism !== "adu" || c.kind !== "bill"));
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /const first = leadChoice\(answers\.choices\) \?\? answers\.choices\[0\];/);
  assert.equal(leadChoice(answers.choices)!.id, "hb2186");
  assert.match(fd, /<optgroup label="Accessory dwelling unit bills">/);
  assert.match(fd, /<optgroup label="Other bills, shown as scenarios">/);
  assert.match(fd, /<optgroup label="Benchmark reforms, shown as scenarios">/);
});

test("the labels lane's label before the number; a result with headline false is never the big number", () => {
  const pa = parseAnswers(JSON.parse(read("app/public/bundles/pa/answers.json")));
  for (const c of pa.choices) {
    const a = heroAnswer(pa, c, "typical");
    if (!a) continue;
    const demoted = ["missing_middle", "fees", "parking", "tod"].includes(String(c.mechanism));
    assert.equal(a.headline, !demoted && !c.not_available, c.id);
    if (demoted) assert.equal(a.label?.kind, "demoted", c.id);
    if (c.mechanism === "adu") assert.equal(a.label?.kind, "likely_high", c.id);
  }
  const hp = read("app/src/components/hero/HeroPanel.tsx");
  assert.ok(hp.indexOf("<ResultLabel label={a.label}") < hp.indexOf('<h2 id="hero-answer"'), "label before the number");
  assert.match(hp, /!a\.headline \? " hero-sentence-scenario" : ""/);
  assert.ok(hp.indexOf('<div className="hero-range">') < hp.indexOf("{a.known && <KnownFacts facts={a.known}") && hp.indexOf("{a.known && <KnownFacts") < hp.indexOf("{a.caveats.map("), "KnownFacts after the range, before the caveats");
  assert.match(hp, /import \{ ResultLabel \} from "\.\.\/ResultLabel\.tsx";/);
  assert.match(hp, /import \{ KnownFacts \} from "\.\.\/KnownFacts\.tsx";/);
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /heroAnswer\(answers, choice, econ, backtests\(figs\), lockedAdu\)/);
  assert.match(fd, /const lockedAdu = useLockedAdu\(\);/);
  assert.ok(fd.indexOf("{pickedFig?.q && answer?.label && <ResultLabel") < fd.indexOf('<p className="hero-area-figure">About'), "label before the area number");
  assert.match(read("app/src/theme/hero.css"), /\.hero-sentence\.hero-sentence-scenario \{ font-size: 16px/);
  assert.doesNotMatch(read("app/lib/hero.ts"), /HERO_BILLS/);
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
