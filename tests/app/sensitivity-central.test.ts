// D-444: every "Change an assumption" panel shows one measure. Its central figure ("As configured") is the median of
// the scenario the panel was computed on: the headline when the panel is the headline's; for an all-types ADU headline,
// which has no panel of its own, the detached ADUs' line, named in the panel's title and in the "Why" line. Before
// D-444 the HB 2186 panel showed the all-types headline (8,248) beside detached-only low and high settings.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, sensitivityMeasure, whyLine } from "../../app/lib/answers.ts";
import { formatCount } from "../../app/lib/stats.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const BUNDLES = join(ROOT, "app", "public", "bundles");
const states = readdirSync(BUNDLES, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name)
  .filter((s) => { try { readFileSync(join(BUNDLES, s, "answers.json")); return true; } catch { return false; } });

test("every sensitivity panel's central figure is its own scenario's median", () => {
  assert.ok(states.includes("pa"));
  const problems: string[] = [];
  for (const s of states) {
    const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, s, "answers.json"), "utf8")));
    for (const c of a.choices) {
      if (!c.assumptions.length) continue;
      const sc = c.sensitivity_measure;
      if (!sc) { problems.push(`${s} ${c.id}: no sensitivity_measure`); continue; }
      const headline = c.conditions.typical?.five_year.p50;
      if (sc.same_as_headline) {
        if (sc.scenario !== c.scenario || sc.p50 !== headline) problems.push(`${s} ${c.id}: central ${sc.p50} (${sc.scenario}) is not the headline ${headline} (${c.scenario})`);
        if (c.scenario === "adu_all_types") problems.push(`${s} ${c.id}: an all-types ADU headline has no panel of its own`);
      } else {
        const line = c.separate_lines.find((l) => l.id === sc.scenario);
        if (!line || line.five_year.p50 !== sc.p50) problems.push(`${s} ${c.id}: central ${sc.p50} is not the ${sc.scenario} line's median ${line?.five_year.p50}`);
        if (line && line.label !== sc.label) problems.push(`${s} ${c.id}: the panel is titled ${sc.label}, the line ${line.label}`);
        if (!whyLine(c)?.includes(formatCount(sc.p50))) problems.push(`${s} ${c.id}: the Why line does not state the panel's own median`);
      }
      const k = sensitivityMeasure(c)!;
      if (k.p50 !== sc.p50) problems.push(`${s} ${c.id}: the app reads ${k.p50}, the bundle ${sc.p50}`);
      // the low and high settings sit on the same measure: the central figure lies between the panel's extremes
      const lo = Math.min(...c.assumptions.flatMap((r) => [r.result_at_low, r.result_at_high]));
      const hi = Math.max(...c.assumptions.flatMap((r) => [r.result_at_low, r.result_at_high]));
      if (!(lo <= k.p50 && k.p50 <= hi)) problems.push(`${s} ${c.id}: central ${k.p50} outside the panel's settings ${lo} to ${hi}`);
    }
  }
  assert.deepEqual(problems, []);
});

test("HB 2186: the panel is the detached ADUs' and shows their median, 3,293 (shown as 3,300)", () => {
  const a = parseAnswers(JSON.parse(readFileSync(join(BUNDLES, "pa", "answers.json"), "utf8")));
  const c = a.choices.find((x) => x.id === "hb2186")!;
  const k = sensitivityMeasure(c)!;
  assert.equal(k.p50, 3293); // D-488: σ drawn around its fitted value (was 3,905)
  assert.equal(k.sameAsHeadline, false);
  assert.match(whyLine(c)!, /^Why: for detached ADUs \(the ADU benchmark\), part of the headline, the median \(3,300\)/); // D-537: 3,293 in the run, shown rounded
});
