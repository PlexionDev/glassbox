// Run from the project root with node --test tests/app/claim-and-draft-scope.test.ts.
// Tiny, isolated fixture for display and scope tests. The production checker reads the published bundle.
import { test } from "node:test";
import { strict as assert } from "node:assert";
import type { AnswersFile } from "../../app/lib/answers.ts";
import { parseClaim, claimIssue, matchTargets, checkClaim, ratioWords } from "../../app/lib/claimCheck.ts";
import { reviewDraft, draftFigureGate } from "../../app/lib/draftReview.ts";
import { mapBill, figureGate, readCountLine } from "../../app/lib/billMapper.ts";

const answers = {
  state: "Pennsylvania", state_abbr: "PA", forecast_years: [2027, 2028, 2029, 2030, 2031],
  choices: [{ id: "hb2186", kind: "bill", mechanism: "adu", label: "HB 2186",
    conditions: { typical: { five_year: { p10: 3872, p50: 7501, p90: 13477 } } },
    assumptions: [], sensitivity_measure: { label: "Detached units", same_as_headline: false, p50: 3293 } }],
  context: { baseline_five_year: { p10: 120183, p50: 138064, p90: 168972 } },
} as unknown as AnswersFile;
const issue = (text: string, pick = "auto", repeat = false) => claimIssue(text, parseClaim(text), answers, pick, repeat);
const target = matchTargets(answers, parseClaim("HB 2186"))[0]!;

test("Local scope precludes a statewide verdict, including a manual result selection", () => {
  const q = "HB 2186 would add 110 homes in Pennsylvania House District 29";
  assert.equal(parseClaim(q).number, 110);
  assert.deepEqual(issue(q)?.district, { chamber: "house", id: "029" });
  assert.equal(issue(q, "hb2186")?.reason, "place");
  for (const place of ["Pittsburgh", "Doylestown", "Bucks County", "Reading", "Senate District 17"]) {
    assert.equal(issue("HB 2186 means 110 homes in " + place)?.reason, "place");
  }
  assert.equal(parseClaim("HB 2186 in West Virginia").state?.abbr, "WV");
});

test("A single year cannot be extrapolated. Repeated rates require explicit consent", () => {
  for (const span of ["in one year", "in 1 year", "in 2031", "in 2026", "for ten years", "in the next year"]) {
    assert.equal(issue("HB 2186 adds 7,500 homes " + span, "auto", true)?.reason, "time", span);
  }
  const text = "HB 2186 would add 7,500 homes per year";
  assert.equal(issue(text)?.reason, "annual");
  assert.equal(issue(text, "auto", true), null);
  assert.equal(checkClaim({ answers, target, claim: 7500, perYear: true })?.compared, 37500);
});

test("Annual rate synonyms require the same confirmation as per year, including manual selection", () => {
  for (const rate of ["per annum", "p.a.", "per yr", "/year"]) {
    const q = "HB 2186 would authorize 7,500 homes " + rate;
    assert.equal(parseClaim(q).perYear, true, q);
    assert.equal(issue(q)?.reason, "annual", q);
    assert.equal(issue(q, "hb2186")?.reason, "annual", q);
    assert.equal(issue(q, "hb2186", true), null, q);
  }
  assert.equal(parseClaim("7,500 homes in PA.").perYear, false);
});

test("Explicit housing subtypes cannot be checked against the bill or baseline total", () => {
  for (const kind of ["detached ADUs", "single-family homes", "multi‑family units", "junior accessory dwelling units",
    "attached homes", "garage conversions", "JADUs"]) {
    const q = "HB 2186 would add 7,500 " + kind + " in Pennsylvania";
    assert.equal(issue(q)?.reason, "measure", q);
    assert.equal(issue(q, "hb2186", true)?.reason, "measure", q);
  }
  assert.equal(issue("Under current law PA will permit 138,000 single family homes", "baseline")?.reason, "measure");
  assert.equal(issue("Under current law PA will permit 138,000 homes", "baseline"), null);
  assert.equal(issue("HB 2186 would add 7,500 ADUs in Pennsylvania"), null);
  assert.equal(issue("Changing single-family zoning would add 7,500 homes under HB 2186"), null);
});

test("Bounds cannot be compared as exact counts", () => {
  for (const bound of ["no more than", "at least", "up to", "at most", "more than", "as many as", "over", "under", "≤"]) {
    const q = "HB 2186 would add " + bound + " 7,500 homes";
    assert.equal(issue(q)?.reason, "ambiguous", q);
    assert.equal(issue(q, "hb2186", true)?.reason, "ambiguous", q);
  }
  assert.equal(issue("HB 2186 would add about 7,500 more homes over 5 years"), null);
  assert.equal(issue("HB 2186 would add about 7,500 more homes over 2027 to 2031"), null);
});

test("Declines, totals, mixed scopes, subsets and multiple counts do not inherit the positive range", () => {
  for (const t of ["Housing will fall by 7,500 homes under HB 2186", "HB 2186 adds -7,500 homes",
      "HB 2186 will add 7,500 affordable apartments", "HB 2186 produced 7,500 new homes in 2026",
      "HB 2186 adds 7,500 homes in a downturn", "HB 2186 allows 7,500 homes in total"]) {
    assert.equal(issue(t)?.reason, "measure", t);
  }
  for (const t of ["HB 2186 adds 3,900 to 13,500 homes", "HB 2186 and SB 1346 will add 700 homes",
      "HB 2186 adds 100 homes to PA and WV", "HB 2186 adds 100 homes to Pennsylvania and Ohio"]) {
    assert.equal(issue(t)?.reason, "ambiguous", t);
  }
  assert.equal(issue("HB 2186 adds 7,500 homes", "baseline")?.reason, "ambiguous");
  assert.equal(checkClaim({ answers, target, claim: -7500 }), null);
});

test("Match the published precision. No extrapolation from detached-only sensitivities", () => {
  for (const q of ["HB 2186 will add 7,500 homes in Pennsylvania by 2031", "HB 2186 adds 7,500 homes in PA over 5 years",
    "HB 2186 adds 7,500 homes from 2027 to 2031", "HB 2186 adds 50,000 homes"]) assert.equal(issue(q), null, q);
  assert.match(checkClaim({ answers, target, claim: 7500 })!.verdict, /at its displayed middle estimate/);
  assert.match(ratioWords(110, 7500), /1\.5%/);
  assert.match(checkClaim({ answers, target, claim: 50000 })!.holds.join(" "), /cannot establish/);
});

const mandate = "A municipality shall permit one accessory dwelling unit by right on any lot containing a single-family dwelling.";
test("Optional adoption and place exceptions cannot be lifted by edits to a matched setting", () => {
  for (const q of [mandate.replace("shall", "may"), mandate.slice(0, -1) + ", except in cities of the first and second class.",
    mandate + " This act shall not apply in Philadelphia.", mandate + " The provisions apply only to cities."]) {
    const mapping = reviewDraft(q);
    assert.ok(mapping.notModelled.some((n) => n.reachQuestion), q);
    assert.equal(draftFigureGate(mapping, {}).show, false);
    assert.equal(draftFigureGate(mapping, { [mapping.proposals[0]!.id]: "by_right" }).show, false);
  }
  assert.equal(draftFigureGate(reviewDraft(mandate), {}).show, true);
  assert.equal(draftFigureGate(reviewDraft(mandate.replace("shall", "shall not")), {}).show, false);
});

test("A clause flagged as unread is also unread in the sentence count", () => {
  const clause = "No additional off-street parking shall be required.";
  const m = reviewDraft(mandate + " " + clause);
  assert.equal(readCountLine(m), "Read 1 of 2 sentences.");
  assert.equal(m.unread?.[0]?.text, clause);
  assert.equal(draftFigureGate(m, {}).partial, true);
});

test("Draft review is additive. A historical watch reading remains unchanged", () => {
  const text = mandate.replace("shall", "may");
  const original = mapBill(text);
  const before = structuredClone(original);
  const checked = reviewDraft(text);
  assert.deepEqual(checked.proposals, original.proposals);
  assert.deepEqual(draftFigureGate(original, {}), figureGate(original, {}));
  assert.deepEqual(original, before);
  assert.equal(draftFigureGate(checked, {}).show, false);
  assert.deepEqual(draftFigureGate(checked, {}).sameAs, []);
});
