// D-205: per-district increments (cli/district-increments.ts).
import { strict as assert } from "node:assert";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { districtIncrements, outsidePlaceShares, type Shares } from "../../cli/district-increments.ts";
import { ADOPTED_DISTRICT_SPLIT } from "../../app/lib/select.ts";

const D = 4;
const yd = (...v: number[]) => [Float64Array.from(v)]; // one year, D draws
// Two counties: A (no excluded place), B (holds excluded place P). Lower districts: 1 = all A, 2 = half of B (wholly inside P), 3 = other half of B.
const shares: Shares = {
  lower: [{ district: "1", parts: [{ county: "A", share: 1 }] }, { district: "2", parts: [{ county: "B", share: 0.5 }] }, { district: "3", parts: [{ county: "B", share: 0.5 }] }],
  upper: [{ district: "9", parts: [{ county: "A", share: 1 }, { county: "B", share: 1 }] }],
};
const outside = { lower: new Map([["B", new Map([["3", 1]])]]), upper: new Map([["B", new Map([["9", 1]])]]) };
const exclude = [{ place: "P", county: "B" }];
const scen = (id: string, applies: boolean) => ({ id, exclusionApplies: applies, counties: [{ geoid: "A" }, { geoid: "B" }],
  countyYearDraws: [yd(10, 20, 30, 40), yd(4, 8, 12, 16)] });
const base = { lower: new Map([["1", Float64Array.from([-5, -5, -5, -5])], ["2", Float64Array.from([-1, -2, -3, -4])], ["3", Float64Array.from([0, 0, 0, 0])]]), upper: new Map() };

test("allocation: exclusion zeroes districts wholly inside the place, TOD keeps ACS shares, districts add to the state per draw", () => {
  const out = districtIncrements({ shares, outside, exclude, scenarios: [scen("adu_benchmark", true), scen("tod_benchmark", false)], draws: D, baselineBalance2031: base }) as any;
  const row = (id: string) => out.lower.find((r: any) => r.district === id);
  assert.equal(row("2").homes_added_five_year.adu_benchmark.reached, false);
  assert.deepEqual(row("2").homes_added_five_year.adu_benchmark.homes_added_five_year, { p10: 0, p50: 0, p90: 0 }); // D-241: not reached = 0
  assert.equal(row("3").homes_added_five_year.adu_benchmark.reached, true);
  assert.equal(row("2").homes_added_five_year.tod_benchmark.reached, true, "TOD is not reached by the exclusion: ACS shares");
  assert.deepEqual(out.checks.districts_not_reached, { "lower:adu_benchmark": ["2"] });
  for (const k of ["lower:adu_benchmark", "lower:tod_benchmark", "upper:adu_benchmark", "upper:tod_benchmark"]) assert.equal(out.checks.districts_sum_to_state_per_draw[k], true, k);
  // district 3 gets all of B under the exclusion; balance with = current law + increment
  const inc = row("3").homes_added_five_year.adu_benchmark.homes_added_five_year;
  assert.equal(inc.p50 >= 8 && inc.p50 <= 12, true);
  const bal = row("3").balance_2027_2031;
  assert.deepEqual(bal.current_law, { p10: 0, p50: 0, p90: 0 });
  assert.deepEqual(bal.adu_benchmark, inc);
  assert.equal(out.decision, "D-205");
});

test("the per-draw sum check fails when shares do not cover a county", () => {
  const partial: Shares = { lower: [{ district: "1", parts: [{ county: "A", share: 0.5 }] }], upper: [{ district: "9", parts: [{ county: "A", share: 1 }, { county: "B", share: 1 }] }] };
  const out = districtIncrements({ shares: partial, outside: { lower: new Map(), upper: new Map() }, exclude: [], scenarios: [scen("adu_benchmark", true)], draws: D }) as any;
  assert.equal(out.checks.districts_sum_to_state_per_draw["lower:adu_benchmark"], false);
  assert.equal(out.checks.districts_sum_to_state_per_draw["upper:adu_benchmark"], true);
});

const BLOCKS = "data/processed/districts/sld_block_assignment.parquet";
test("outside-place shares: Philadelphia leaves no district outside; Allegheny's shares outside Pittsburgh sum to one", { skip: !existsSync(BLOCKS) && "no block assignment" }, async () => {
  const o = await outsidePlaceShares("data/processed", [{ place: "4260000", county: "42101" }, { place: "4261000", county: "42003" }]);
  for (const ch of ["lower", "upper"] as const) {
    assert.equal([...(o[ch].get("42101")?.values() ?? [])].reduce((a, b) => a + b, 0), 0);
    assert.ok(Math.abs([...o[ch].get("42003")!.values()].reduce((a, b) => a + b, 0) - 1) < 1e-9);
  }
});

// D-229: one allocation basis for nested reach. County B holds basis place P. Lower districts: 2 wholly inside P,
// 3 wholly outside, 4 straddles. The subset bill excludes P; the superset bill reaches it with the same parameters, so its
// county increment is the subset's divided by the reach share.
test("nested reach: with increments proportional to reach, a bill reaching a superset of places never shows fewer homes in a district", () => {
  const sh: Shares = { lower: [{ district: "1", parts: [{ county: "A", share: 1 }] }, { district: "2", parts: [{ county: "B", share: 0.5 }] },
    { district: "3", parts: [{ county: "B", share: 0.3 }] }, { district: "4", parts: [{ county: "B", share: 0.2 }] }], upper: [] };
  const out = { lower: new Map([["B", new Map([["3", 0.7], ["4", 0.3]])]]), upper: new Map([["B", new Map()]]) };
  const ins = { lower: new Map([["B", new Map([["2", 0.9], ["4", 0.1]])]]), upper: new Map([["B", new Map()]]) };
  // E-176: the same holds with the hurdle split (common random numbers; outside and inside components split separately)
  for (const alloc of [undefined, { seed: 3, kappa: () => 3, zeroLogit: () => [0.4, -0.8] as [number, number], experiment: "E-176" }])
  for (const [basis, id] of [["lots", "adu_all_types"], ["units", "fee_benchmark"]] as const) {
    const f = { lots: 0.62, units: 0.48 }[basis];
    const full = [yd(10, 20, 30, 40), yd(100, 150, 220, 300)];
    const narrow = [full[0]!, [Float64Array.from(full[1]![0]!, (x) => x * f)]];
    const run = (exclude: { place: string; county: string }[], draws: Float64Array[][], split?: boolean) => districtIncrements({ shares: sh, outside: out, exclude,
      scenarios: [{ id, exclusionApplies: true, counties: [{ geoid: "A" }, { geoid: "B" }], countyYearDraws: draws }], draws: D,
      ...(split ? { split: { reach: new Map([["B", { lots: 0.62, units: 0.48 }]]), inside: ins } } : {}), ...(alloc ? { allocation: alloc } : {}) }) as any;
    const sub = run([{ place: "P", county: "B" }], narrow), sup = run([], full, true);
    for (const o of [sub, sup]) assert.equal(o.checks.districts_sum_to_state_per_draw[`lower:${id}`], true);
    for (const r of sup.lower) {
      const a = r.homes_added_five_year[id].homes_added_five_year, b = sub.lower.find((x: any) => x.district === r.district).homes_added_five_year[id].homes_added_five_year;
      for (const q of ["p10", "p50", "p90"] as const) assert.ok((a?.[q] ?? 0) >= (b?.[q] ?? 0), `${basis} district ${r.district} ${q}: ${a?.[q]} < ${b?.[q]}`);
    }
    // the outside part is shared exactly as the excluding run shares it: district 3 gets the same homes under both
    assert.deepEqual(sup.lower.find((x: any) => x.district === "3").homes_added_five_year[id].homes_added_five_year,
      sub.lower.find((x: any) => x.district === "3").homes_added_five_year[id].homes_added_five_year);
  }
});

test("basis places: Pennsylvania's are the places any bill run excludes (Philadelphia, Pittsburgh); none elsewhere", async () => {
  const { basisPlaces } = await import("../../cli/district-increments.ts");
  assert.deepEqual(basisPlaces("42"), [{ place: "4260000", county: "42101" }, { place: "4261000", county: "42003" }]);
  assert.deepEqual(basisPlaces("33"), []);
});

// D-229 on the real bill runs (full runs from `make briefs-runs` or the freeze regeneration; skipped until they carry
// the D-229 basis). HB 2186 reaches Philadelphia and Pittsburgh, SB 1346 excludes them; the ADU all-types scenario has
// the same parameters in both, so SB 1346 may not show more homes in any district. Documented exceptions (parameters that
// differ between the two runs): none for this scenario; SB 1346's approval clock is its own scenario and not compared.
// GLASSBOX_D229_RUNS_DIR points the check at other bill runs (E-177's hard condition: runs with the split applied).
const FULL = (k: string) => `${process.env.GLASSBOX_D229_RUNS_DIR ?? "outputs/briefs/runs"}/${k}/run_42.json`;
const fullRun = (k: string) => (existsSync(FULL(k)) ? JSON.parse(readFileSync(FULL(k), "utf8")) : undefined);
const hb = fullRun("pa_hb2186"), sb = fullRun("pa_sb1346");
test("real runs: SB 1346 never shows more ADU homes than HB 2186 in a district (D-229)",
  { skip: !process.env.GLASSBOX_REQUIRE_BILL_RUNS && !process.env.GLASSBOX_D229_RUNS_DIR && !(hb?.district_increments?.allocation_basis && sb?.district_increments?.allocation_basis) && "full bill runs with the D-229 basis not present" }, () => {
  assert.ok(hb?.district_increments?.allocation_basis && sb?.district_increments?.allocation_basis, "GLASSBOX_REQUIRE_BILL_RUNS: the remade bill runs with the D-229 basis are required");
  // E-177 (D-241): the runs carry the split they are meant to check - by default the adopted one
  // (ADOPTED_DISTRICT_SPLIT; none adopted = no split), or GLASSBOX_D229_EXPERIMENT when set
  const want = process.env.GLASSBOX_D229_EXPERIMENT ?? (ADOPTED_DISTRICT_SPLIT || undefined);
  for (const r of [hb, sb]) assert.equal(r.district_increments.allocation_uncertainty?.experiment, want);
  for (const ch of ["lower", "upper"] as const) for (const r of [hb, sb]) assert.ok(r.district_increments[ch]?.length > 0, `no ${ch} district rows`);
  let compared = 0;
  const DOCUMENTED: string[] = [];
  for (const ch of ["lower", "upper"] as const) {
    const H = new Map(hb.district_increments[ch].map((r: any) => [r.district, r]));
    for (const r of sb.district_increments[ch]) {
      if (DOCUMENTED.includes(`${ch}:${r.district}`)) continue;
      const b = r.homes_added_five_year.adu_all_types?.homes_added_five_year, a = (H.get(r.district) as any)?.homes_added_five_year.adu_all_types?.homes_added_five_year;
      // D-241 (Paul 2026-10-21): SB 1346 never exceeds HB 2186 in any district, for the median and each 80% range end
      assert.ok(b && a, `${ch} ${r.district}: a bill has no adu_all_types figure`);
      compared++;
      for (const q of ["p10", "p50", "p90"] as const) assert.ok(b[q] <= a[q], `${ch} ${r.district} ${q}: SB 1346 ${b[q]} > HB 2186 ${a[q]}`);
    }
  }
  // Pennsylvania: 203 House and 50 Senate districts, every one compared (no vacuous pass)
  assert.equal(compared, 253);
});

// D-239: a chamber with no districts is skipped, not checked; a county with no district part (a BPS pseudo-county,
// FIPS ending 000) is shared over the districts by their share of the state's population, so districts add to the state.
test("D-239: no lower chamber (DC, Nebraska) is skipped; a pseudo-county is shared by district population", () => {
  const sh: Shares = { lower: [], upper: [{ district: "1", parts: [{ county: "A", share: 1, pop: 300 }] }, { district: "2", parts: [{ county: "B", share: 1, pop: 100 }] }] };
  const s = { id: "fee_benchmark", exclusionApplies: true, counties: [{ geoid: "A" }, { geoid: "B" }, { geoid: "S000" }],
    countyYearDraws: [yd(10, 20, 30, 40), yd(4, 8, 12, 16), yd(8, 8, 8, 8)] };
  const out = districtIncrements({ shares: sh, outside: { lower: new Map(), upper: new Map() }, exclude: [], scenarios: [s], draws: D }) as any;
  assert.deepEqual(out.chambers_without_districts.map((x: any) => x.chamber), ["lower"]);
  assert.equal("lower:fee_benchmark" in out.checks.districts_sum_to_state_per_draw, false);
  assert.equal(out.checks.districts_sum_to_state_per_draw["upper:fee_benchmark"], true);
  assert.deepEqual(out.counties_shared_by_state_population, { upper: ["S000"] });
  const d1 = out.upper.find((r: any) => r.district === "1");
  assert.equal(d1.parts.find((p: any) => p.geoid === "S000").share, 0.75);
});

// E-176: with the hurdle split (and draws where every part is zero), each county's parts add to its draw in every draw,
// so districts add to their counties; and an all-zero draw uses the fixed shares.
test("E-176: hurdle split keeps every county's parts summing to its draw, draw by draw", () => {
  const sh: Shares = { lower: [{ district: "1", parts: [{ county: "A", share: 0.5, pop: 50 }, { county: "B", share: 0.2, pop: 20 }] },
    { district: "2", parts: [{ county: "A", share: 0.3, pop: 30 }, { county: "B", share: 0.8, pop: 80 }] },
    { district: "3", parts: [{ county: "A", share: 0.2, pop: 20 }] }], upper: [] };
  const s = { id: "adu_benchmark", exclusionApplies: true, counties: [{ geoid: "A" }, { geoid: "B" }],
    countyYearDraws: [yd(10, 20, 30, 40), yd(4, 8, 12, 16)] };
  for (const zl of [[0.5, -0.9], [50, 0]] as [number, number][]) { // [50, 0]: every part zero in every draw -> fixed shares
    const out = districtIncrements({ shares: sh, outside: { lower: new Map(), upper: new Map() }, exclude: [], scenarios: [s], draws: D,
      allocation: { seed: 7, kappa: () => 4, zeroLogit: () => zl, experiment: "E-176" } }) as any;
    assert.equal(out.allocation_uncertainty.experiment, "E-176");
    assert.deepEqual(out.allocation_uncertainty.districts_sum_to_county_per_draw, { "lower:adu_benchmark": true });
    assert.equal(out.checks.districts_sum_to_state_per_draw["lower:adu_benchmark"], true);
    if (zl[0] === 50) {
      const fixed = districtIncrements({ shares: sh, outside: { lower: new Map(), upper: new Map() }, exclude: [], scenarios: [s], draws: D }) as any;
      assert.deepEqual(out.lower.map((r: any) => r.homes_added_five_year), fixed.lower.map((r: any) => r.homes_added_five_year));
    }
  }
});
