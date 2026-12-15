// D-543 (statesa lane; coordinator, after California's transit median came out above its ADU median): no surface
// orders a state's results by figure in a way that puts transit first, for any committed state, and California's
// transit result carries its full scenario label. The surfaces on this branch that order results: the answers file
// itself (menu order everywhere), the map page's menu (leadFirst), the lead result (leadChoice), the comparison's
// default picks (the first two choices) and the one ranking helper (rankEffects).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { leadChoice, rankEffects, RESULT_LABELS } from "../../app/lib/resultLabels.ts";
import { leadFirst } from "../../app/src/components/hero/rulings.ts";
import { REQUIRED_LABEL_PHRASES } from "../../app/lib/rulings.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as J;
const bundles: J[] = readdirSync(B).filter((s) => existsSync(join(B, s, "answers.json"))).map((s) => JSON.parse(readFileSync(join(B, s, "answers.json"), "utf8")));
const p50 = (c: J): number | null => (c.not_available ? null : c.conditions?.typical?.five_year?.p50 ?? null);

test("there are committed bundles to check, California among them", () => {
  assert.ok(bundles.length >= 5);
  assert.ok(bundles.some((a) => a.state_abbr === "CA"));
});

for (const a of bundles) {
  test(`${a.state_abbr}: transit is never first, whatever the figures`, () => {
    const cs = a.choices as J[];
    const tod = cs.find((c) => c.mechanism === "tod");
    if (!tod) return;
    // answers order is the configured order, never a sort by figure
    const conf = (cfg.states.find((s: J) => s.abbr === a.state_abbr)?.choices ?? cfg.default_choices) as J[];
    if (!cfg.states.find((s: J) => s.abbr === a.state_abbr)?.choices) assert.deepEqual(cs.map((c) => c.id), conf.map((c) => c.id), "answers keep the configured order");
    assert.notEqual(cs[0]!.mechanism, "tod", "answers file leads with transit");
    const menu = leadFirst(cs as never[]) as { lead: J[]; scenarios: J[] };
    assert.notEqual([...menu.lead, ...menu.scenarios][0]!.mechanism, "tod", "map page menu leads with transit");
    assert.notEqual((leadChoice(cs as never[]) as J | null)?.mechanism, "tod", "lead result is transit");
    assert.ok(!cs.slice(0, 2).some((c) => c.mechanism === "tod"), "comparison's default picks include transit");
    const ranked = rankEffects(cs, (c) => c as never, p50) as J[];
    assert.ok(!ranked.some((c) => c.mechanism === "tod"), "transit appears in a ranking");
  });
}

test("California: transit's median is above the ADU benchmark's, and it is still never first and fully labelled", () => {
  const ca = bundles.find((a) => a.state_abbr === "CA")!;
  const tod = (ca.choices as J[]).find((c) => c.mechanism === "tod")!;
  const adu = (ca.choices as J[]).find((c) => c.mechanism === "adu")!;
  assert.ok(p50(tod)! > p50(adu)!, "the case this test exists for");
  assert.equal(tod.label, "Transit-oriented benchmark");
  assert.ok(tod.headline_caution.startsWith("Shown as a scenario only"), tod.headline_caution);
  assert.ok(tod.headline_caution.includes(REQUIRED_LABEL_PHRASES.tod));
  assert.ok(tod.read_first.includes(REQUIRED_LABEL_PHRASES.tod.replace(/^n/, "N")) || tod.read_first.includes(REQUIRED_LABEL_PHRASES.tod));
  assert.ok(RESULT_LABELS.tod.length > 0);
});
