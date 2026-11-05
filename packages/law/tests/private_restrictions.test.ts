/**
 * private_restrictions_override (Part A, E-185; docs/ACCURACY-PARTA-REGISTRATION.md §4; D-319): golden findings for the
 * five PA bills in every version; only language voiding private covenants closes the category; the Montana pattern
 * (a ban on towns requiring a covenant) and a negated override do not; the loophole library is unchanged.
 */

import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { checkBill, checkPaBills, oB, PA_BILLS } from "../src/private_restrictions.ts";

const dir = new URL("../fixtures/private_restrictions/", import.meta.url);
const FX = JSON.parse(readFileSync(new URL("pa_bill_clauses.json", dir), "utf8"));
const GOLDEN = JSON.parse(readFileSync(new URL("pa_private_restrictions_golden.json", dir), "utf8"));
const clause = (text: string, v = "PN 1") => [{ id: `PA:X:HB9999:${v} § 1`, source: "PA:X:HB9999", source_version: v, section: `${v} § 1`, text }];

test("golden: the five PA bills, every version, match the committed findings", () => {
  assert.deepEqual(checkPaBills(FX.clauses), GOLDEN.findings);
  assert.deepEqual([...new Set(GOLDEN.findings.map((f: any) => f.bill))], [...PA_BILLS]);
});

test("registration §4 readings: HB 2186 and SB 1346 carve out, HB 2185, HB 2155 and HB 2109 silent; o_b = 0 for all five", () => {
  const f = checkPaBills(FX.clauses);
  for (const b of ["HB 2186", "SB 1346"]) assert.ok(f.filter((x) => x.bill === b).every((x) => x.reading === "carve_out"), b);
  for (const b of ["HB 2185", "HB 2155", "HB 2109"]) assert.ok(f.filter((x) => x.bill === b).every((x) => x.reading === "silent" && x.label.startsWith("judgment")), b);
  for (const b of PA_BILLS) assert.equal(oB(f, b), 0, b);
  const sb = f.find((x) => x.bill === "SB 1346")!;
  assert.match(sb.quote!, /may not supersede/); // the ADU permission's carve-out (§ 603(m)), not the home-business one
});

test("only an override of private covenants closes the category", () => {
  assert.equal(checkBill("HB 9999", clause("A municipality may not require a restrictive covenant concerning an accessory dwelling unit."))[0]!.reading, "silent");
  assert.equal(checkBill("HB 9999", clause("Any deed restriction or covenant that prohibits an accessory dwelling unit shall be void and unenforceable."))[0]!.o_b, 1);
  assert.equal(checkBill("HB 9999", clause("Notwithstanding any covenant, declaration or bylaw of a planned community, an accessory dwelling unit is permitted."))[0]!.reading, "override");
  assert.equal(checkBill("HB 9999", clause("The permission shall not override any covenant of a planned community."))[0]!.o_b, 0);
  // Negative fixtures (review, D-319): a rule of construction and a negation elsewhere in the sentence are not overrides.
  assert.equal(checkBill("HB 9999", clause("Nothing in this section shall be construed to supersede any covenant of a planned community."))[0]!.o_b, 0);
  assert.equal(checkBill("HB 9999", clause("A deed restriction or covenant of an association is void only if the association has not adopted a bylaw."))[0]!.o_b, 0);
  assert.equal(checkBill("HB 9999", clause("This chapter supersedes any municipal rule but no deed restriction or covenant."))[0]!.o_b, 0);
});

test("the loophole library keeps its twelve categories (no new category added there)", () => {
  const lib = JSON.parse(readFileSync(new URL("../data/loopholes.json", import.meta.url), "utf8"));
  assert.equal(lib.categories.length, 12);
  assert.ok(!lib.categories.some((c: any) => c.id === "private_restrictions_override"));
});

test("the findings document the eligible-lot stack reads equals the golden", () => {
  const doc = JSON.parse(readFileSync(new URL("../../../validation/parta/private_restrictions_override.json", import.meta.url), "utf8"));
  assert.deepEqual(doc, GOLDEN);
});

test("versions sort by printer's number, not lexically", () => {
  const two = [...clause("silent text", "PN 999"), ...clause("Any covenant that prohibits an accessory dwelling unit shall be void.", "PN 1000")];
  const f = checkBill("HB 9999", two);
  assert.deepEqual(f.map((x) => x.version), ["PN 999", "PN 1000"]);
});
