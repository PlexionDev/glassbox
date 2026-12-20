import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseAnswers } from "../../app/lib/answers.ts";
import { parseClaim, claimIssue } from "../../app/lib/claimCheck.ts";

const a = parseAnswers(JSON.parse(readFileSync(new URL("../../app/public/bundles/pa/answers.json", import.meta.url), "utf8")));
const issue = (text: string, pick = "auto") => claimIssue(text, parseClaim(text), a, pick);

test("The checker distinguishes sites, floor area, and documents from homes permitted", () => {
  for (const unit of ["square feet", "sq. ft.", "sqft", "eligible lots", "residential parcels", "properties", "new building permits"]) {
    const text = "HB 2186 would cover 7,500 " + unit;
    assert.equal(issue(text)?.reason, "measure", text);
    assert.equal(issue(text, "hb2186")?.reason, "measure", text);
  }
  assert.equal(issue("HB 2186 would permit 7,500 more homes on residential lots"), null);
});

test("A denial or minimum is not an affirmative point estimate", () => {
  for (const verb of ["won’t add", "wouldn't permit", "does not create", "cannot deliver", "could prevent", "would destroy"]) {
    assert.equal(issue("HB 2186 " + verb + " 7,500 homes")?.reason, "measure", verb);
  }
  for (const count of ["7,500+", "7.5k+", "7500 or more"]) {
    assert.equal(issue("HB 2186 would add " + count + " homes")?.reason, "ambiguous", count);
  }
  assert.equal(issue("HB 2186 would add +7,500 homes"), null);
  assert.equal(issue("HB 2186 would permit 7,500 additional homes"), null);
  assert.equal(issue("HB 2186 could prevent delays and add 7,500 homes"), null);
});
