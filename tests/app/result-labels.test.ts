// Paul's rulings of 2026-12-10 (after the judging panel; D-480 row): missing middle, the fee response, parking and
// transit leave every headline and every ranking, stay fully shown as scenarios and carry a plain label before any
// number; the ADU results lead with a "likely high" label from the held-back ADU test (figures from the committed record
// only); transit is never ranked as the largest effect. Checked here on the label data, the shipped bundles, the hero
// answer, and the order in which the guided answer, the comparison cards and the workspace answer render them.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { heroAnswer } from "../../app/lib/hero.ts";
import {
  DEMOTED, REQUIRED_WORDS, RESULT_LABELS, SCENARIO_NOTE, aduLikelyHigh, repeatsLabel, headlineEligible, isDemoted, leadChoice, lockedAdu, rankEffects, resultLabel,
} from "../../app/lib/resultLabels.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as any;
const pa = parseAnswers(J("app/public/bundles/pa/answers.json"));
const nh = parseAnswers(J("app/public/bundles/nh/answers.json"));
const acc = J("app/public/bundles/accuracy.json");
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");
const plain = (where: string, s: string) => {
  assert.doesNotMatch(s, /[–—]/, `${where}: a dash`);
  assert.doesNotMatch(s, /\b[DER]-\d{2,4}\b/, `${where}: a record code`);
  assert.doesNotMatch(s, BANNED, `${where}: a banned word`);
  assert.doesNotMatch(s, /\b(?:low|medium|high) confidence\b/i, where);
};

test("Paul's label wording: missing middle verbatim, the others containing his quoted words", () => {
  assert.equal(RESULT_LABELS.missing_middle, "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.");
  assert.ok(RESULT_LABELS.fees.includes("fails its check against published studies"));
  assert.ok(RESULT_LABELS.tod.includes("no past reform to test against; the one direct US study found no effect"));
  // parking: only "no past reform to test against"; the study clause is about transit and Paul has not confirmed parking's wording
  assert.ok(RESULT_LABELS.parking.includes("no past reform to test against"));
  assert.doesNotMatch(RESULT_LABELS.parking, /study/);
  for (const k of DEMOTED) { assert.ok(RESULT_LABELS[k].includes(REQUIRED_WORDS[k]), k); plain(k, RESULT_LABELS[k]); }
  plain("scenario note", SCENARIO_NOTE);
  assert.deepEqual([...DEMOTED].sort(), ["fees", "missing_middle", "parking", "tod"]);
});

test("the published label data (app/display_rules.json result_labels) is the data the code uses", () => {
  const r = J("app/display_rules.json").result_labels;
  assert.deepEqual(r.demoted, [...DEMOTED]);
  assert.deepEqual(r.labels, RESULT_LABELS);
  assert.deepEqual(r.required_words, REQUIRED_WORDS);
  assert.equal(r.scenario_note, SCENARIO_NOTE);
  assert.equal(r.adu_label.replace("{ratio}", "0.69").replace("{low}", "0.5").replace("{high}", "2.0"), aduLikelyHigh({ ratio: "0.69", low: "0.5", high: "2.0", cite: "" }));
});

test("the labels are each kind's headline_caution in the display rules, which the bundle build copies into its results", () => {
  const m = J("app/display_rules.json").confidence.validation.mechanisms;
  for (const k of DEMOTED) assert.equal(m[k].headline_caution, RESULT_LABELS[k], k);
  assert.ok(m.missing_middle.headline_caution.includes("Treat the figure as an upper end"));
  for (const k of Object.keys(m)) if (!(DEMOTED as readonly string[]).includes(k)) assert.equal(m[k].headline_caution, undefined, k);
  // once a bundle carries the label as its caution, the screen shows it once, as the label
  for (const k of DEMOTED) assert.ok(repeatsLabel(m[k].headline_caution, resultLabel({ mechanism: k })), k);
  assert.equal(repeatsLabel("Likely high: missing-middle results likely run high.", resultLabel({ mechanism: "missing_middle" })), false);
});

test("the ADU likely-high label takes 0.69 and the band from the committed test record, as copied into the accuracy bundle", () => {
  assert.equal(acc.source.path, "validation/calibration_card.json");
  const l = lockedAdu(acc)!;
  assert.deepEqual([l.ratio, l.low, l.high], ["0.69", "0.5", "2.0"]);
  assert.equal(l.cite, "validation/calibration_card.json#/locked_test_set/adu_uptake");
  // the bundle's copy is the committed card's own text (the published record; no sealed file is read)
  const card = J("validation/calibration_card.json").locked_test_set.adu_uptake;
  assert.deepEqual(acc.items.find((x: any) => x.id === "locked_adu").value, card);
  assert.match(card.result, /observed ÷ estimated 0\.688\b/);
  assert.equal(aduLikelyHigh(l), "Likely high: in the held-back ADU test, actual permits came in at about 0.69 times the estimate, inside the registered band of 0.5 to 2.0. No reform case forecast before its outcome was known has passed yet (test record). This check was scored once on an earlier model version; the current figures were not rescored.");
  plain("adu label", aduLikelyHigh(l));
  plain("adu label without the record", aduLikelyHigh(null));
  assert.equal(lockedAdu(null), null);
  assert.equal(lockedAdu({ items: [] }), null);
});

test("every shipped result: demoted ones carry their label and no headline; ADU results carry likely high and lead", () => {
  const l = lockedAdu(acc);
  for (const a of [pa, nh]) {
    for (const c of a.choices) {
      const lab = resultLabel(c, l);
      if (isDemoted(c)) {
        assert.equal(lab?.kind, "demoted", `${a.state_abbr} ${c.id}`);
        assert.equal(lab!.text, RESULT_LABELS[c.mechanism as keyof typeof RESULT_LABELS]);
        assert.equal(headlineEligible(c), false, `${a.state_abbr} ${c.id}: never a headline`);
      } else if (c.mechanism === "adu") {
        assert.equal(lab?.kind, "likely_high", `${a.state_abbr} ${c.id}`);
        assert.match(lab!.text, /about 0\.69 times the estimate/);
      }
      const h = heroAnswer(a, c, "typical", null, l);
      if (h) { assert.deepEqual(h.label, lab); assert.equal(h.headline, headlineEligible(c), `${a.state_abbr} ${c.id}: hero headline flag`); }
    }
  }
  // the four in Pennsylvania's list: HB 2185 and the missing-middle reform, the parking bill, transit, both fee results
  assert.deepEqual(pa.choices.filter(isDemoted).map((c) => c.id).sort(), ["fees", "fees_documented", "hb2155", "hb2185", "middle", "tod"]);
  assert.equal(leadChoice(pa.choices)!.id, "hb2186", "an ADU bill leads");
  assert.equal(leadChoice(nh.choices)!.mechanism, "adu");
});

test("rankings of effects leave the demoted results out, so transit is never ranked first", () => {
  for (const a of [pa, nh]) for (const e of ["typical", "expansion", "downturn"] as const) {
    const ranked = rankEffects(a.choices, (c) => c, (c) => c.not_available ? null : c.conditions[e]?.five_year.p50 ?? null);
    assert.ok(ranked.every((c) => !isDemoted(c)), `${a.state_abbr} ${e}`);
    if (ranked.length) assert.notEqual(ranked[0]!.mechanism, "tod");
    // a demoted result has the largest median in Pennsylvania's typical run (fees since D-486, σ drawn around its fitted
    // value; transit before): the ranking must still not lead with it, nor with transit
    if (a === pa && e === "typical") {
      const all = [...a.choices].filter((c) => !c.not_available).sort((x, y) => y.conditions.typical!.five_year.p50 - x.conditions.typical!.five_year.p50);
      assert.ok(isDemoted(all[0]!), "the case the rule exists for");
      assert.notEqual(ranked[0]!.id, all[0]!.id);
      assert.notEqual(ranked[0]!.mechanism, "tod");
    }
  }
  // even a list where only transit and a non-demoted result appear never leads with transit
  const fake = [{ mechanism: "tod", v: 100 }, { mechanism: "adu", v: 1 }];
  assert.deepEqual(rankEffects(fake, (x) => x, (x) => x.v).map((x) => x.mechanism), ["adu"]);
});

test("the guided answer, comparison cards and workspace answer render the label before any number, and demote the four", () => {
  const src = (p: string) => readFileSync(join(ROOT, p), "utf8");
  const card = src("app/src/components/AnswerCard.tsx");
  const iLabel = card.indexOf("<ResultLabel label={resultLabel(choice, adu)} />");
  assert.ok(iLabel > 0 && iLabel < card.indexOf("<Parts parts={parts}"), "guided answer: label before the answer sentence");
  assert.match(card, /className=\{isDemoted\(choice\) \? "answer-line" : "answer-sentence"\}/, "a demoted result is not set as the headline sentence");
  const cmp = src("app/src/components/Compare.tsx");
  const iC = cmp.indexOf("<ResultLabel label={resultLabel(c, adu)}");
  assert.ok(iC > 0 && iC < cmp.indexOf("<KnownFacts facts={knownFacts(answers, c, econ"), "comparison: label before the card's figures");
  assert.ok(iC < cmp.indexOf("five_year.p50", iC), "comparison: label before the median");
  const ws = src("app/src/components/workspace/Workspace.tsx");
  const branch = ws.slice(ws.indexOf("{demoted ? <>"), ws.indexOf("</> : <>"));
  assert.ok(branch.indexOf("<ResultLabel") > 0 && branch.indexOf("<ResultLabel") < branch.indexOf("{answer}"), "workspace: label before the figure");
  assert.doesNotMatch(branch, /<h1[^>]*>[^<]*<span className="ws-fig"/, "workspace: a demoted figure is not in the heading");
});
