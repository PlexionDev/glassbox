// P3 dated rules register (D-248): the lookup "what was in force here on this date?" and the county loan limits.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { loanLimit, ruleIdsForUnits, rulesInForce, type RulesRegister } from "../../turbo/src/rules.ts";

const reg = JSON.parse(readFileSync("validation/rules_register.json", "utf8")) as RulesRegister;
const ids = (xs: { id: string }[]) => xs.map((r) => r.id);

test("Pennsylvania code editions follow their effective dates", () => {
  const at = (d: string) => ids(rulesInForce(reg, { jurisdiction: "42", date: d, topic: "building_code" }).inForce);
  assert.ok(at("2010-06-30").includes("pa_ucc_first_in_force") && !at("2010-06-30").includes("pa_ucc_2015_codes"));
  assert.ok(at("2018-10-01").includes("pa_ucc_2015_codes") && !at("2018-10-01").includes("pa_ucc_first_in_force"));
  assert.ok(at("2022-02-13").includes("pa_ucc_2015_codes") && !at("2022-02-13").includes("pa_ucc_2018_codes"));
  assert.ok(at("2022-02-14").includes("pa_ucc_2018_codes") && !at("2022-02-14").includes("pa_ucc_2015_codes"));
  assert.ok(at("2026-01-01").includes("pa_ucc_triennial_2026") && !at("2026-01-01").includes("pa_ucc_2018_codes"));
  assert.ok(!at("2003-12-31").some((x) => x.startsWith("pa_ucc_")), "nothing statewide before 2004-04-09");
});

test("federal accessibility: 4+ unit buildings, first occupancy after 1991-03-13; applies in every state", () => {
  for (const st of ["42", "33", "06"]) {
    assert.ok(ids(rulesInForce(reg, { jurisdiction: st, date: "2020-06-30" }).inForce).includes("fha_accessibility_covered"));
    assert.ok(!ids(rulesInForce(reg, { jurisdiction: st, date: "1990-06-30" }).inForce).includes("fha_accessibility_covered"));
  }
  const r = reg.rules.find((x) => x.id === "fha_accessibility_covered")!;
  assert.deepEqual(r.value, { min_units_per_building: 4, with_elevator: "all units", without_elevator: "ground-floor units" });
  assert.ok(ruleIdsForUnits(reg, "42", "2024-06-30", 4).includes("fha_accessibility_covered"));
  assert.ok(!ruleIdsForUnits(reg, "42", "2024-06-30", 2).includes("fha_accessibility_covered"));
});

test("a rule with no start date is unknown before it is known in force, never assumed", () => {
  const before = rulesInForce(reg, { jurisdiction: "33", date: "2020-06-30", topic: "building_code" });
  assert.ok(before.unknown.some((u) => u.rule.id === "nh_state_building_code_2024"));
  assert.ok(!ids(before.inForce).includes("nh_state_building_code_2024"));
  assert.ok(ids(rulesInForce(reg, { jurisdiction: "33", date: "2026-10-21" }).inForce).includes("nh_state_building_code_2024"));
  assert.ok(rulesInForce(reg, { jurisdiction: "42", date: "2015-06-30" }).unknown.some((u) => u.rule.id === "pa_ucc_2009_edition" && u.why === "not sourced"));
  assert.ok(!ids(rulesInForce(reg, { jurisdiction: "42", date: "2026-10-21" }).inForce).some((x) => x.startsWith("nh_")), "state rules stay in their state");
});

test("loan limits: baseline and high-cost counties; a missing year throws", () => {
  assert.equal(loanLimit(reg, { program: "fhfa", geoid: "42043", year: 2026, units: 1 }), 832750);
  assert.equal(loanLimit(reg, { program: "fhfa", geoid: "42043", year: 2026, units: 4 }), 1601750);
  assert.equal(loanLimit(reg, { program: "fha", geoid: "42043", year: 2026, units: 1 }), 541287);
  assert.equal(loanLimit(reg, { program: "fha", geoid: "42101", year: 2026, units: 1 }), 630200);
  assert.throws(() => loanLimit(reg, { program: "fha", geoid: "42043", year: 2019, units: 1 }), /not in the rules register/);
  assert.throws(() => loanLimit(reg, { program: "fhfa", geoid: "42999", year: 2026, units: 1 }), /not in that year's file/);
  assert.throws(() => loanLimit(reg, { program: "fhfa", geoid: "09001", year: 2026, units: 1 }), /not in that year's file/); // CT planning regions in 2026
});

test("annual items: the current calendar year is in both loan-limit tables", () => {
  const y = new Date().getUTCFullYear();
  for (const p of ["fhfa", "fha"] as const) assert.ok(reg.loan_limits[p].tables.some((t) => t.year === y), `${p} loan limits for ${y} missing from validation/rules_register.json: run pipeline/rules_register.py fetch and build`);
});

test("jurisdiction is validated; states outside the register report their state rules as unknown; earlier history is unknown", () => {
  assert.throws(() => rulesInForce(reg, { jurisdiction: "PA", date: "2020-06-30" }), /2-digit state FIPS/);
  assert.ok(rulesInForce(reg, { jurisdiction: "06", date: "2020-06-30" }).unknown.some((u) => u.why.includes("out of scope")));
  const early = rulesInForce(reg, { jurisdiction: "42", date: "2012-06-30" });
  assert.ok(early.unknown.some((u) => u.rule.id === "fha_owner_occupancy" && u.why.startsWith("before 2015-09-14")));
  assert.ok(early.unknown.some((u) => u.rule.id === "pa_ucc_accessibility_2018"));
  assert.ok(ids(rulesInForce(reg, { jurisdiction: "42", date: "2022-10-25" }).inForce).includes("pa_ucc_accessibility_2021_enjoined"));
  assert.ok(!ids(rulesInForce(reg, { jurisdiction: "42", date: "2022-10-26" }).inForce).includes("pa_ucc_accessibility_2021_enjoined"));
});
