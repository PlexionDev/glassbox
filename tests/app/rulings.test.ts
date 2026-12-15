// D-460 (states lane), Paul's rulings of 2026-12-10: missing middle, fees, parking and transit never lead and are never
// ranked; transit is never the largest effect; the rollout's states carry the labels lane's labels. build-bundles.ts
// refuses a bundle that breaks them; here the rule itself and every committed bundle.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { REQUIRED_LABEL_PHRASES, rulingsProblems } from "../../app/lib/rulings.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const BUNDLES = join(ROOT, "app", "public", "bundles");
const EARLIER = new Set(["pa", "nh", "in", "ks", "ok"]);

const labelled = (m: keyof typeof REQUIRED_LABEL_PHRASES) => `Plain label. ${REQUIRED_LABEL_PHRASES[m]}.`;
const good = () => ({
  state_abbr: "XX",
  choices: [
    { id: "adu", mechanism: "adu" },
    { id: "middle", mechanism: "missing_middle", headline_caution: labelled("missing_middle") },
    { id: "parking", mechanism: "parking", headline_caution: labelled("parking") },
    { id: "tod", mechanism: "tod", headline_caution: labelled("tod") },
    { id: "fees", mechanism: "fees", headline_caution: labelled("fees") },
  ],
});

test("a bundle led by ADUs with the four labels passes", () => {
  assert.deepEqual(rulingsProblems(good(), { requireLabels: true }), []);
});

test("any of the four as the headline is refused", () => {
  for (const m of ["missing_middle", "fees", "parking", "tod"]) {
    const b = good();
    const i = b.choices.findIndex((c) => c.mechanism === m);
    b.choices.unshift(...b.choices.splice(i, 1));
    assert.match(rulingsProblems(b, { requireLabels: true }).join("\n"), /headline/);
  }
});

test("a ranking key or text calling transit the largest is refused", () => {
  assert.match(rulingsProblems({ ...good(), ranking: ["tod", "adu"] } as never, { requireLabels: true }).join("\n"), /ranking/);
  const b = good();
  (b.choices[3] as Record<string, unknown>).description = "Zoning near transit stations gives the largest effect of the reforms.";
  assert.match(rulingsProblems(b, { requireLabels: true }).join("\n"), /transit as the largest/);
});

test("a missing label is refused only when labels are required", () => {
  const b = good();
  b.choices[4]!.headline_caution = "Some other wording.";
  assert.match(rulingsProblems(b, { requireLabels: true }).join("\n"), /fees.*required label/);
  assert.deepEqual(rulingsProblems(b, { requireLabels: false }), []);
});

test("every committed bundle keeps the rulings", () => {
  for (const s of readdirSync(BUNDLES)) {
    const f = join(BUNDLES, s, "answers.json");
    if (!existsSync(f)) continue;
    const a = JSON.parse(readFileSync(f, "utf8"));
    assert.deepEqual(rulingsProblems(a, { requireLabels: !EARLIER.has(s) }), [], s);
  }
});

test("parking needs only the no-past-reform phrase; transit needs the full phrase with the study", () => {
  assert.equal(REQUIRED_LABEL_PHRASES.parking, "no past reform to test against");
  assert.match(REQUIRED_LABEL_PHRASES.tod, /no past reform to test against; the one direct US study found no effect/);
  const b = good();
  b.choices[2]!.headline_caution = "No past reform to test against yet: no past reform to test against.";
  assert.deepEqual(rulingsProblems(b, { requireLabels: true }), []);
  b.choices[3]!.headline_caution = "no past reform to test against.";
  assert.match(rulingsProblems(b, { requireLabels: true }).join("\n"), /tod.*required label/);
});
