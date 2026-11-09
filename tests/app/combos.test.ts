// Combined bills on the compare page (D-367; win plan W7, N2): picking two or more of the four Pennsylvania bills finds
// their combination; each bill alone equals its own published figure; the explanation and the reach rule are plain
// words with no figure, no internal code and no dash; medians are never added; the clock is its own line.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { COMBO_BILLS, COMBO_LIMITS, comboFor, comboIdOf, explain, interactionIsMinusSb1346, mediansAdd, rangeText, reachLine, type CombosFile } from "../../app/lib/combos.ts";
import { hasCode } from "../../app/lib/plain.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => JSON.parse(readFileSync(join(ROOT, "app", "public", "bundles", p), "utf8"));
const f = read("pa/combos.json") as CombosFile;
const pa = parseAnswers(read("pa/answers.json"));
const DASH = /[\u2013\u2014]/;

test("every pick of two or more bills finds its combination; other picks are ignored; one bill finds none", () => {
  for (let m = 1; m < 16; m++) {
    const bills = COMBO_BILLS.filter((_, k) => m & (1 << k));
    const c = comboFor(f, [...bills, "middle", "fees"]);
    if (bills.length < 2) assert.equal(c, null);
    else assert.equal(c?.id, comboIdOf(bills));
  }
  assert.equal(comboFor(f, ["hb2186", "middle"]), null);
});

test("each bill alone is its published figure under every economy; combined and interaction carry their own ranges", () => {
  for (const c of f.combos) for (const [e, ec] of Object.entries(c.economies)) {
    for (const b of c.bills) {
      const want = pa.choices.find((x) => x.id === b)!.conditions[e as "typical"]!.five_year;
      assert.deepEqual(ec!.alone[b]!.q, [want.p10, want.p50, want.p90], `${c.id} ${e} ${b}`);
    }
    for (const q of [ec!.combined.q, ec!.interaction.q]) assert.ok(q[0] <= q[1] && q[1] <= q[2]);
  }
});

test("plain words: explanation, reach rule and limits hold no figure, code or dash; the clock is a separate line", () => {
  for (const c of f.combos) {
    const lines = [...explain(f, c), reachLine(c), ...COMBO_LIMITS];
    for (const l of lines) {
      assert.ok(!/\d/.test(l.replace(/\b(HB|SB) \d{4}\b/g, "").replace("14-day", "").replace(/limit \d+/g, "")), `figure in: ${l}`);
      assert.ok(!hasCode(l), `code in: ${l}`);
      assert.ok(!DASH.test(l), `dash in: ${l}`);
    }
    assert.match(reachLine(c), /wider reach applies/);
    assert.equal(c.bills.includes("sb1346"), explain(f, c).some((l) => l.includes("not added to it")));
    if (c.shared_lots) assert.ok(explain(f, c).some((l) => l.startsWith("Competition for the same lots") && l.includes("That rule alone") && !l.includes("a little below")));
    if (c.bills.includes("sb1346") && c.bills.includes("hb2186")) assert.ok(explain(f, c).some((l) => l.includes("in the model") && l.includes("without zoning")));
  }
  assert.equal(rangeText([-13731, -8004, -4432]), "minus 8,004 (80% range minus 13,731 to minus 4,432)");
});

test("the compare page renders the combined panel from the bundle with sources behind the toggle", () => {
  const src = readFileSync(join(ROOT, "app", "src", "components", "CombinedPanel.tsx"), "utf8");
  const cmp = readFileSync(join(ROOT, "app", "src", "components", "Compare.tsx"), "utf8");
  assert.match(cmp, /<CombinedPanel /);
  assert.match(src, /PanelSources panel="combined-bills"/);
  assert.match(src, /Interaction/);
  assert.ok(!DASH.test(src));
});

test("medians: the 'medians do not add' line only where they do not; HB 2186 with SB 1346 alone reads as minus SB 1346", () => {
  const pair = f.combos.find((c) => c.id === "hb2186+sb1346")!;
  for (const e of Object.values(pair.economies)) assert.ok(interactionIsMinusSb1346(e!));
  const ledger = f.combos.find((c) => c.id === "hb2186+hb2185")!;
  assert.ok(!interactionIsMinusSb1346(ledger.economies.typical!));
  assert.ok(!mediansAdd(ledger, ledger.economies.typical!), "combined median minus the medians alone is not the interaction's median here");
  const src = readFileSync(join(ROOT, "app", "src", "components", "CombinedPanel.tsx"), "utf8");
  assert.match(src, /interactionIsMinusSb1346\(e\)/);
  assert.match(src, /!mediansAdd\(combo, e\)/);
  assert.match(src, /typical economy/);
  assert.match(src, /lever grid's runs, whose figures equal the published runs'/);
});

test("limits state the shared-demand lean and SB 1346's two provisions not modelled", () => {
  assert.ok(COMBO_LIMITS.some((l) => l.includes("competition for the same lots only") && l.includes("likely runs high") && l.includes("limit 49")));
  assert.ok(COMBO_LIMITS.some((l) => l.includes("without zoning") && l.includes("likely run low")));
  assert.ok(COMBO_LIMITS.some((l) => l.includes("more than one ADU") && l.includes("likely run low")));
});
