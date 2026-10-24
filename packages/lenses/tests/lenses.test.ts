/**
 * The five lenses (LENSES-MOTOR-BUILD.md V3): formulas as the register states them, Paul's rulings in the output
 * (interim checks uncolored, mixed marker, turbo-required checks not assessed), masked states pass/fail only, and no
 * model number touched: the documents the lenses read are frozen and unchanged afterwards.
 */

import "./masked-fixture.ts"; // D-284: masking machinery tested on the fixture list
import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { INTERIM_LABEL, marketDiagnostic, maskedPassFail, params, reviewLenses, rollUp, type Block, type Entry, type Product, type Result } from "../src/lenses.ts";
import { loadRegister } from "../src/thresholds.ts";
import { findBottleneck } from "../src/bottleneck.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const reg = loadRegister();
const CFG = JSON.parse(readFileSync(join(PKG, "results.json"), "utf8")) as { products: Record<string, Product> };
const readJson = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const RUN = readJson(join(PKG, "fixtures/run/synthetic_run_42.json"));
const LAW = { reach: readJson(join(PKG, "fixtures/law/reach.json")), loopholes: readJson(join(PKG, "fixtures/law/loopholes.json")), durability: null };
const ADU: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" };
const BILL: Block = { id: "t.bill", run: "t", block: "adu_benchmark", kind: "bill", bill: "Synthetic Bill 1", label: "Synthetic Bill 1", product: "adu" };

function deepFreeze<T>(x: T): T {
  if (x && typeof x === "object") { Object.values(x).forEach(deepFreeze); Object.freeze(x); }
  return x;
}
const check = (r: Result, id: string) => r.lenses.flatMap((l) => l.checks).find((c) => c.id === id)!;
const county = (rs: Result[]) => rs.find((r) => r.geography.level === "county")!;

test("county formulas match the register (debt coverage, loan to value, margin, value gap, absorption, lot fit)", () => {
  const P = params(reg);
  const rs = reviewLenses(RUN, LAW, reg, ADU, CFG.products);
  const c = county(rs);
  const noi = 12 * 1100 * (1 - P["opex_share"]!);
  const loan = Math.min((1 - P["equity_share"]!) * 450000, P["max_ltv"]! * 400000);
  const mr = (4.3 + P["lender_spread"]!) / 1200, n = 12 * P["amortization_years"]!;
  assert.ok(Math.abs((check(c, "money.dscr").value as number) - noi / (12 * loan * mr / (1 - (1 + mr) ** -n))) < 1e-9);
  assert.ok(Math.abs((check(c, "money.ltv").value as number) - 450000 * (1 - P["equity_share"]!) / 400000) < 1e-12);
  assert.ok(Math.abs((check(c, "builder.margin").value as number) - (100 * noi / 450000 - (4.3 + P["required_return_premium"]!))) < 1e-9);
  assert.deepEqual([check(c, "builder.value_gap").value, check(c, "builder.value_gap").view], [0.125, "interim_uncolored"], "interim lens: value kept, no color");
  assert.deepEqual([check(c, "market.absorption").value, check(c, "market.absorption").color], [0.88, "yellow"]);
  assert.equal(check(c, "site.lot_fit").color, "green");
  assert.equal(P["equity_share"], 0.25, "ruling 2");
});

test("ruling 1: interim debt coverage, loan to value and builder margin show 'interim, likely understated' with no color, at every level", () => {
  for (const r of reviewLenses(RUN, LAW, reg, ADU, CFG.products)) for (const id of ["money.dscr", "money.ltv", "builder.margin"]) {
    const e = check(r, id);
    if (e.view === "not_applicable") continue;
    assert.equal(e.view, "interim_likely_understated", `${r.id} ${id}`);
    assert.equal(e.color, null);
    assert.ok(e.reason.startsWith(INTERIM_LABEL));
  }
});

test("interim inputs shown uncolored: no check of an interim-basis lens has a color or a roll-up tally, at any level, and the lens is never green or red", () => {
  for (const b of [ADU, BILL, { ...ADU, id: "t.lever", kind: "lever" as const }]) for (const r of reviewLenses(RUN, LAW, reg, b, CFG.products)) for (const l of r.lenses) {
    if (l.basis !== "interim basis") continue;
    assert.equal(l.status === "green" || l.status === "red" || l.status === "yellow", false, `${r.id} ${l.id}`);
    for (const e of l.checks) assert.ok(e.color === null && !e.rollup, `${r.id} ${e.id}`);
  }
});

test("a not-assessed check never gets a color and never counts toward a bottleneck", () => {
  for (const b of [ADU, BILL, { ...ADU, id: "t.lever", kind: "lever" as const }]) for (const r of reviewLenses(RUN, LAW, reg, b, CFG.products)) {
    for (const e of r.lenses.flatMap((l) => l.checks)) if (e.view === "not_assessed") assert.ok(e.color === null && !e.rollup, `${r.id} ${e.id}`);
    // A lens whose only checks are not assessed has no color, so it cannot be a bottleneck.
    const only: Result = { ...r, lenses: r.lenses.map((l) => ({ ...l, status: "not_assessed" as const, checks: l.checks.map((e) => ({ ...e, view: "not_assessed" as const, color: null })) })) };
    assert.equal(findBottleneck(only).lens, null);
  }
});

test("market balance (D-246): failed its registered sanity check, so not assessed everywhere; the range stays as an uncolored diagnostic", () => {
  const run = structuredClone(RUN);
  run.long_range_context.counties[0].adu_benchmark = { balance_2027_2031: { p10: 100, p50: 200, p90: 300 } };
  run.long_range_context.state = { adu_benchmark: { balance_2027_2031: { p10: 100, p50: 200, p90: 300 } } };
  const stock = { counties: [{ geoid: "42001", housing_units: 1000, available_vacant: 10, gap_a: 30, d_low: 200, d_high: 400, renter_units: 400, rental_vacancy_rate: 0.02 }] };
  for (const r of reviewLenses(run, LAW, reg, ADU, CFG.products, [], stock)) {
    const e = check(r, "market.five_year_balance");
    if (e.view === "not_applicable") continue;
    assert.deepEqual([e.view, e.color], ["not_assessed", null], r.id);
    assert.match(e.reason, /failed its registered sanity check \(26 of 92 low-vacancy counties showed shortage; the bar was 50%\)/);
  }
  assert.equal(reg.lenses[2]!.checks.find((c) => c.id === "market.five_year_balance")!.review, "proposed", "sign-off removed");
  assert.deepEqual(marketDiagnostic(run, ADU, stock), { flow_p10: 100, flow_p90: 300, d_low: 200, d_high: 400, range_p10: -300, range_p90: 100, gap_a: 30 });
  const a = check(reviewLenses(run, LAW, reg, ADU, CFG.products, [], stock).find((r) => r.id === "t.adu.county.42001")!, "market.vacancy_gap");
  assert.deepEqual([a.view, a.color, a.value], ["not_colored", null, 0.03]);
  assert.match(reg.lenses[2]!.checks.find((c) => c.id === "market.five_year_balance")!.disclosure!, /multigenerational and immigrant households.*students.*military/s);
});

test("ruling 5 and turbo-only checks: thin comps, versus single-family and approval time are not assessed", () => {
  const s = reviewLenses(RUN, LAW, reg, BILL, CFG.products)[0]!;
  for (const id of ["money.thin_comps", "builder.vs_single_family", "builder.approval_time"]) assert.equal(check(s, id).view, "not_assessed", id);
  assert.match(check(s, "money.thin_comps").reason, /next model freeze/);
});

test("rules lens reads the law package: statuses, named reach rows, open loopholes", () => {
  const s = reviewLenses(RUN, LAW, reg, BILL, CFG.products)[0]!;
  assert.deepEqual([check(s, "rules.approval_path").value, check(s, "rules.approval_path").color], ["closed", "green"]);
  assert.equal(check(s, "rules.reach").value, "all reached", "the synthetic n and uncertain rows name no place, so they do not set the color");
  assert.match(check(s, "rules.reach").reason, /class B; class C/);
  assert.equal(check(s, "rules.open_loopholes").color, "yellow");
  const noLaw = reviewLenses(RUN, { reach: null, loopholes: null, durability: null }, reg, BILL, CFG.products)[0]!;
  assert.equal(noLaw.lenses.find((l) => l.id === "rules")!.basis, "limited");
  assert.equal(check(noLaw, "rules.approval_path").view, "no_input");
});

test("ruling 3: homes-weighted majority color with a 'mixed' marker when red counties hold 10% or more", () => {
  const c = reg.lenses[4]!.checks.find((x) => x.id === "builder.value_gap")!;
  const e = (color: "green" | "yellow" | "red", value: number): Entry => ({ id: c.id, view: "colored", color, value, reason: "" });
  const r1 = rollUp(c, reg, [{ entry: e("green", -0.1), weight: 85 }, { entry: e("red", 0.2), weight: 15 }]);
  assert.deepEqual([r1.color, r1.rollup!.mixed, r1.rollup!.shares.red], ["green", true, 0.15]);
  assert.match(r1.reason, /mixed/);
  const r2 = rollUp(c, reg, [{ entry: e("green", -0.1), weight: 95 }, { entry: e("red", 0.2), weight: 5 }]);
  assert.equal(r2.rollup!.mixed, false);
  const r3 = rollUp(c, reg, [{ entry: e("red", 0.2), weight: 60 }, { entry: e("green", -0.1), weight: 40 }]);
  assert.deepEqual([r3.color, r3.rollup!.mixed], ["red", true], "ruling 3, literally: mixed whenever red holds 10% or more, a red majority included");
  const tie = rollUp(c, reg, [{ entry: e("red", 0.2), weight: 50 }, { entry: e("green", -0.1), weight: 50 }]);
  assert.equal(tie.color, "red", "a tie goes to the worse color");
});

test("no lens changes any model number: the run and law documents are frozen and byte-identical afterwards", () => {
  const before = createHash("sha256").update(JSON.stringify([RUN, LAW])).digest("hex");
  const run = deepFreeze(structuredClone(RUN)), law = deepFreeze(structuredClone(LAW));
  assert.doesNotThrow(() => { for (const b of [ADU, BILL]) reviewLenses(run, law, reg, b, CFG.products); });
  assert.equal(createHash("sha256").update(JSON.stringify([run, law])).digest("hex"), before);
});

test("every check of the register has a formula and every lens a status, for every result kind", () => {
  for (const b of [ADU, BILL, { ...ADU, id: "t.lever", kind: "lever" as const }, { ...ADU, id: "t.mm", block: "parking_benchmark", product: "middle" }]) {
    const rs = reviewLenses(RUN, LAW, reg, b, CFG.products);
    for (const r of rs) {
      assert.equal(r.lenses.length, 5);
      assert.equal(r.lenses.flatMap((l) => l.checks).length, reg.lenses.reduce((a, l) => a + l.checks.length, 0));
      for (const l of r.lenses) assert.ok(["green", "yellow", "red", "interim", "no_input", "not_assessed"].includes(l.status));
      for (const e of r.lenses.flatMap((l) => l.checks)) assert.ok(e.reason.length > 0 && (e.view === "colored") === (e.color !== null), `${r.id} ${e.id}`);
    }
  }
});

test("districts: county parts weighted by the homes the block adds there; unreached districts have no input", () => {
  const run = structuredClone(RUN);
  const sc = run.scenarios.find((x: any) => x.scenario === "adu_benchmark");
  sc.counties.push({ geoid: "42003", name: "Second County", five_year_total: { p10: 0, p50: 0, p90: 0 } });
  run.value_gap.counties.push({ ...run.value_gap.counties[0], geoid: "42003", gap_per_home: { p10: -90000, p50: -80000, p90: -70000 } });
  run.district_increments = { lower: [
    { district: "001", parts: [{ geoid: "42001", share: 0.5 }, { geoid: "42003", share: 0.5 }], homes_added_five_year: { adu_benchmark: { reached: true, homes_added_five_year: { p10: 1, p50: 2, p90: 3 } } } },
    { district: "002", parts: [{ geoid: "42003", share: 1 }], homes_added_five_year: { adu_benchmark: { reached: false, homes_added_five_year: null } } }] };
  const rs = reviewLenses(run, LAW, reg, ADU, CFG.products);
  const d1 = rs.find((r) => r.id === "t.adu.lower.001")!, d2 = rs.find((r) => r.id === "t.adu.lower.002")!;
  // Equal population shares, but the block adds homes only in 42001 (value gap 0.125 there, negative in 42003).
  assert.ok(Math.abs((check(d1, "builder.value_gap").value as number) - 0.125) < 1e-12);
  assert.equal(check(d2, "site.lot_fit").view, "no_input");
  assert.match(check(d2, "site.lot_fit").reason, /does not reach this district/);
});

test("bills and levers the long-range block does not cover: no input, said plainly, Market basis limited", () => {
  const s = reviewLenses(RUN, LAW, reg, { ...BILL, block: "adu_all_types_scenario" }, CFG.products)[0]!;
  assert.match(check(s, "market.long_range").reason, /long-range block does not cover this block/);
  assert.equal(s.lenses.find((l) => l.id === "market")!.basis, "limited");
});

test("parking: the parking benchmark reads its own rule (no minimums), so parking never makes Rules its bottleneck", () => {
  const cfg = JSON.parse(readFileSync(join(PKG, "results.json"), "utf8"));
  const pb: Block = cfg.states["42"].blocks.find((b: Block) => b.block === "parking_benchmark");
  assert.equal(pb.parking_rule?.spaces_required_per_home, 0);
  const s = reviewLenses(RUN, LAW, reg, { ...pb, run: "t" }, CFG.products)[0]!;
  assert.deepEqual([check(s, "rules.parking").value, check(s, "rules.parking").color], [0, "green"]);
  const b = findBottleneck(s);
  assert.ok(!(b.lens === "rules" && b.reason.startsWith(reg.lenses[0]!.checks.find((c) => c.id === "rules.parking")!.bands.red)), b.sentence);
  // A block with no rule of its own still reads current law.
  const mm = reviewLenses(RUN, LAW, reg, { ...ADU, id: "t.mm", block: "missing_middle_benchmark", product: "middle" }, CFG.products)[0]!;
  assert.equal(check(mm, "rules.parking").value, RUN.scenarios.find((x: any) => x.scenario === "parking_benchmark").spaces_required_per_home.p50);
});

test("masked states (D-157): pass or fail per lens only", () => {
  const pf = maskedPassFail(reviewLenses(RUN, LAW, reg, ADU, CFG.products));
  for (const r of pf) for (const v of Object.values(r.lenses)) assert.ok(["pass", "fail", "not assessed"].includes(v));
  assert.deepEqual(Object.keys(pf[0]!).sort(), ["id", "lenses"]);
  assert.ok(!/\d+\.\d|green|yellow|red|reason|value/.test(JSON.stringify(pf.map((r) => r.lenses))), "nothing but pass, fail or not assessed");
});

test("masked states through compute: the run is not read, nothing but the input hashes is written", () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-masked-"));
  try {
    const masked = { ...RUN, state_fips: "53", reproduce: { ...RUN.reproduce, command: "node cli/run.ts --state 53" } };
    writeFileSync(join(dir, "run.json"), JSON.stringify(masked));
    writeFileSync(join(dir, "results.json"), JSON.stringify({ products: CFG.products, states: { "53": { abbr: "WA", law: {}, runs: { t: "run.json" }, blocks: [ADU] } } }));
    execFileSync(process.execPath, [join(PKG, "src/cli.ts"), "compute", "--results", join(dir, "results.json"), "--root", dir, "--out-dir", join(dir, "out")], { encoding: "utf8" });
    const doc = readJson(join(dir, "out/wa.json"));
    assert.equal(doc.view, "pass_fail_only");
    assert.ok(!("results" in doc));
    assert.ok(!/450000|0\.88|\breason\b|"value"/.test(JSON.stringify(doc)), "no value or reason written");
    assert.equal(doc.pass_fail, null, "withheld: the run is not read");
    assert.equal(doc.note, "withheld until the no-inspection rule lifts (D-157)");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

const FULL = ["pa/run_42.json", "nh/run_33.json"].map((f) => join(ROOT, "outputs/briefs/runs", f));
test("PA and NH from the published full runs: every benchmark scenario, bill, lever, county and district; run files unchanged",
  { skip: !FULL.every(existsSync) && "full runs not present (uv run python -m pipeline.brief_runs --skip-pins)", timeout: 300_000 }, () => {
    const hash = (f: string) => createHash("sha256").update(readFileSync(f)).digest("hex");
    const runs = ["pa", "pa_hb2186", "pa_sb1346", "pa_hb2185", "pa_levers"].map((k) => join(ROOT, `outputs/briefs/runs/${k}/run_42.json`)).concat(FULL[1]!);
    const before = runs.map(hash);
    const dir = mkdtempSync(join(tmpdir(), "glassbox-lenses-v3-"));
    try {
      execFileSync(process.execPath, [join(PKG, "src/cli.ts"), "compute", "--out-dir", dir, "--root", ROOT], { encoding: "utf8" });
      for (const st of ["pa", "nh"]) {
        const doc = readJson(join(dir, `${st}.json`));
        const kinds = new Set(doc.results.map((r: Result) => r.kind));
        for (const k of st === "pa" ? ["scenario", "bill", "lever", "county", "district"] : ["scenario", "county", "district"]) assert.ok(kinds.has(k), `${st}: no ${k} result`);
        for (const r of doc.results as Result[]) for (const l of r.lenses) if (l.id === "money" || l.id === "builder") {
          assert.equal(l.basis, "interim basis");
          assert.ok(!["green", "yellow", "red"].includes(l.status) && l.checks.every((e) => e.color === null), `${r.id} ${l.id}: interim inputs uncolored`);
        }
        // V5: every state-level result carries its public impact summary (compute re-reads every number from its run).
        for (const r of doc.results as (Result & { impact?: { homes_added: unknown } })[]) assert.equal(r.geography.level === "state", !!r.impact?.homes_added, r.id);
        // D-246: no Market balance color anywhere.
        for (const r of doc.results as Result[]) { const e = check(r, "market.five_year_balance"); assert.ok(e.color === null, `${r.id}: market balance colored`); }
        // The parking benchmark's own rule: parking never names Rules as its bottleneck.
        const pk = (doc.results as Result[]).find((r) => r.id === `${st}.parking_benchmark`)!;
        assert.equal(check(pk, "rules.parking").color, "green", `${st} parking benchmark`);
        // V4: every result names its bottleneck (or says there is none) in one sentence.
        for (const r of doc.results as (Result & { bottleneck: { lens: string | null; sentence: string } })[]) assert.ok(r.bottleneck && r.bottleneck.sentence.length > 0 && (r.bottleneck.lens === null || r.lenses.find((l) => l.id === r.bottleneck.lens)!.status === "red"), r.id);
      }
      assert.deepEqual(runs.map(hash), before, "the lenses wrote nothing into a run file");
    } finally { rmSync(dir, { recursive: true, force: true }); }
  });
