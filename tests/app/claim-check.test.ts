// D-537 (senator): the claim checker compares a number someone said with a result Glassbox has already published, says
// below, inside or above the range, and what would have to be true for it to hold. Checked here: reading claims (bills,
// kinds of reform, states, yearly figures, years that are not counts); the verdict against every shipped state bundle's
// published ranges; that every home count it shows is a stored bundle figure under the display rule (it makes no new
// figure); Paul's labels before the number; and that with no matching published result it says so and shows no figure.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile, type Quant } from "../../app/lib/answers.ts";
import { checkClaim, matchTargets, noMatchText, parseClaim, ratioWords, targets } from "../../app/lib/claimCheck.ts";
import { formatCount } from "../../app/lib/stats.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { RESULT_LABELS } from "../../app/lib/resultLabels.ts";

const PUB = join(import.meta.dirname, "..", "..", "app", "public", "bundles");
const STATES = ["pa", "nh", "in", "ks", "ok"];
const load = (s: string): AnswersFile => parseAnswers(JSON.parse(readFileSync(join(PUB, s, "answers.json"), "utf8")));
const PA = load("pa");

test("reads the number, the bill or kind of reform, the state and a yearly figure", () => {
  const a = parseClaim("HB 2186 would add 50,000 homes in Pennsylvania by 2031");
  assert.equal(a.number, 50000); assert.equal(a.bill, "hb2186"); assert.equal(a.state?.abbr, "PA"); assert.equal(a.perYear, false);
  const b = parseClaim("missing middle zoning: 2,000 new homes a year");
  assert.equal(b.number, 2000); assert.equal(b.mechanism, "missing_middle"); assert.equal(b.perYear, true);
  assert.equal(parseClaim("ADUs could bring 8k units").number, 8000);
  assert.equal(parseClaim("transit reform, 1.2 million homes").number, 1_200_000);
  assert.equal(parseClaim("2000 homes from parking reform").number, 2000, "a year-like number followed by homes is a count");
  assert.equal(parseClaim("By 2030 parking reform adds homes").number, null, "a bare year is not a count");
  assert.equal(parseClaim("Senate Bill 1346 adds 7,000").bill, "sb1346");
  assert.equal(parseClaim("Pennsylvania will permit 150,000 homes under current law").baseline, true);
  assert.equal(parseClaim("Texas ADU law adds 40,000 homes").state?.abbr, "TX");
  assert.equal(parseClaim("fees cut 50% adds $10,000 a home").number, null, "percentages and dollars are not home counts");
});

test("every shipped state: the verdict follows the published range, and nothing shown is a new figure", () => {
  for (const s of STATES) {
    const a = load(s);
    const stored = new Set<string>();
    const add = (q: Quant | undefined | null) => { if (q) for (const v of [q.p10, q.p50, q.p90, ...Object.values(q.quantiles ?? {})]) stored.add(formatCount(v)); };
    add(a.context.baseline_five_year);
    for (const c of a.choices) {
      for (const e of Object.values(c.conditions)) { add(e?.five_year); add(e?.baseline_five_year); }
      for (const r of c.assumptions) { stored.add(formatCount(r.result_at_low)); stored.add(formatCount(r.result_at_high)); }
      if (c.sensitivity_measure) stored.add(formatCount(c.sensitivity_measure.p50));
    }
    for (const t of targets(a)) {
      const q = t.choice ? t.choice.conditions.typical!.five_year : a.context.baseline_five_year;
      const tries: [number, string[]][] = [[q.p90 * 3 + 1000, ["above"]], [Math.round(q.p50), ["inside"]], [q.p10 > 400 ? Math.floor(q.p10 / 4) : -1, ["below"]]];
      for (const [n, want] of tries) {
        if (n < 0) continue;
        const r = checkClaim({ answers: a, target: t, claim: n })!;
        assert.ok(want.includes(r.where), `${s} ${t.id} ${n}: ${r.where}`);
        assert.ok(r.published.includes(`between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}`), `${s} ${t.id}: the cards' range words`);
        // stored text (result and setting names) is quoted, not a figure: take it out before reading numbers
        const quoted = [...a.choices.map((c) => c.label), ...a.choices.flatMap((c) => [...c.assumptions.map((x) => x.label), c.sensitivity_measure?.label ?? ""]), t.choice?.stand_in ?? ""].filter(Boolean);
        const text = quoted.reduce((acc, q2) => acc.split(q2).join(""), [r.verdict, r.published, ...r.holds, ...r.notes].join(" "));
        assert.doesNotMatch(text, /[–—]/, "no dashes");
        assert.doesNotMatch(text, /\b(engine|predict|algorithm|smart|guarantee|magic)/i);
        // every number shown, other than the claim, the years and the forecast period, is a stored figure under the display rule
        const claimText = n.toLocaleString("en-US");
        for (const m of text.matchAll(/\b\d{1,3}(?:,\d{3})+\b|\b\d+\b/g)) {
          const x = m[0];
          if (x === claimText || a.forecast_years.map(String).includes(x) || /^\d$/.test(x)) continue;
          if (/^\d+$/.test(x) && Number(x) <= 100 && /%|times/.test(text.slice((m.index ?? 0), (m.index ?? 0) + x.length + 7))) continue; // a ratio in words
          assert.ok(stored.has(x), `${s} ${t.id}: ${x} is not a stored figure (claim ${n}): ${text}`);
        }
      }
    }
  }
});

test("labels come before the number: scenarios and ADU likely high", () => {
  const parking = checkClaim({ answers: PA, target: targets(PA).find((t) => t.id === "hb2155")!, claim: 300 })!;
  assert.equal(parking.label?.text, RESULT_LABELS.parking);
  assert.ok(parking.scenario);
  const adu = checkClaim({ answers: PA, target: targets(PA).find((t) => t.id === "hb2186")!, claim: 50000 })!;
  assert.equal(adu.label?.kind, "likely_high");
  assert.equal(adu.where, "above");
  assert.ok(adu.holds.some((h) => /would have to be about \d+ times the middle estimate/.test(h)));
  const died = checkClaim({ answers: PA, target: targets(PA).find((t) => t.id === "hb2186")!, claim: 8000, died: "Died at the end of the 2025 to 2026 session; analyzed as a proposal." })!;
  assert.equal(died.died, "Died at the end of the 2025 to 2026 session; analyzed as a proposal.");
});

test("a yearly claim is compared as a five-year total and says so", () => {
  const t = targets(PA).find((x) => x.id === "hb2185")!;
  const r = checkClaim({ answers: PA, target: t, claim: 2000, perYear: true })!;
  assert.equal(r.compared, 2000 * PA.forecast_years.length);
  assert.ok(r.notes[0]!.includes("You entered a yearly figure"));
});

test("no matching result: says so, and shows no figure of Glassbox's", () => {
  const covered = STATES.map((s) => ({ abbr: load(s).state_abbr, name: load(s).state }));
  const tx = parseClaim("Texas ADU law adds 40,000 homes");
  assert.match(noMatchText(tx, tx.state, covered), /no published result for Texas/);
  const sb = parseClaim("SB 999 adds 5000 homes");
  assert.deepEqual(matchTargets(PA, sb), []);
  const words = noMatchText(sb, null, covered);
  assert.match(words, /no published result for SB 999/);
  for (const m of words.matchAll(/\d+(?:,\d{3})*/g)) assert.ok(["5,000", "999", "2186"].includes(m[0]), m[0]);
  assert.match(noMatchText(parseClaim("a lot of homes"), null, covered), /No number of homes found/);
});

test("ratios are said in words, never as a home count", () => {
  assert.equal(ratioWords(50000, 8232), "about 6 times");
  assert.equal(ratioWords(300, 1532), "about one fifth of");
  assert.equal(ratioWords(5662, 3905), "about 40% more than");
  assert.equal(ratioWords(8232, 8232), "about the same as");
});
