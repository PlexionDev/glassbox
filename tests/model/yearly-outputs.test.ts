// D-318: yearly outputs (cli/yearly-outputs.ts) and the yearly totals check (cli/yearly-check.ts). A unit's years must add
// to its five-year draws draw by draw, districts included under every allocation the district split supports, and the
// check must fail on any difference.
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { districtIncrements, type AllocationUncertainty, type E181County, type ScenarioDraws, type Shares } from "../../cli/district-increments.ts";
import { YearlyCheck, districtYearDraws, plusYears, stateYears, sumYears, type Allocate } from "../../cli/yearly-outputs.ts";
import { committedPairs, sameRunPairs } from "../../cli/yearly-check.ts";
import { makeRng } from "../../model/index.ts";

const D = 60, H = 3;
const rng = makeRng(11);
const years = (scale: number) => Array.from({ length: H }, () => Float64Array.from({ length: D }, () => scale * (0.2 + rng())));
const shares: Shares = {
  lower: [{ district: "1", parts: [{ county: "A", share: 0.6, pop: 60 }] }, { district: "2", parts: [{ county: "A", share: 0.4, pop: 40 }, { county: "B", share: 0.5, pop: 50 }] },
    { district: "3", parts: [{ county: "B", share: 0.5, pop: 50 }] }],
  upper: [{ district: "9", parts: [{ county: "A", share: 1, pop: 100 }, { county: "B", share: 1, pop: 100 }] }],
};
const outside = { lower: new Map([["B", new Map([["3", 1]])]]), upper: new Map([["B", new Map([["9", 1]])]]) };
const exclude = [{ place: "P", county: "B" }];
const grid = [-0.8, -0.3, 0, 0.25, 0.9];
const allocations: Record<string, AllocationUncertainty | undefined> = {
  fixed: undefined,
  dirichlet: { seed: 5, kappa: () => 4 },
  e181: { seed: 9, kappa: () => 0, experiment: "E-181", e181: {
    counties: new Map<string, E181County>([["A", { class: "x", parts: { lower: { "1": { all: 0.55 }, "2": { all: 0.45 } }, upper: { "9": { all: 1 } } } }],
      ["B", { class: "x", parts: { lower: { "2": { all: 0.5 }, "3": { all: 0.5 } }, upper: { "9": { all: 1 } } } }]]),
    grids: () => [grid, grid, grid, grid, grid] } },
};

// E-181 with an exclusion needs inside/outside components in its county table; the real runs check that case (run checks).
for (const [name, allocation] of Object.entries(allocations)) for (const applies of name === "e181" ? [false] : [false, true]) {
  test(`district years add to the district split's five-year draws (${name} allocation, exclusion ${applies ? "applied" : "not applied"})`, () => {
    const sc: ScenarioDraws = { id: "adu_benchmark", exclusionApplies: applies, counties: [{ geoid: "A" }, { geoid: "B" }], countyYearDraws: [years(30), years(12)] };
    const common = { outside, exclude: applies ? exclude : [], draws: D, ...(allocation ? { allocation } : {}) };
    const five = new Map<string, Float64Array>();
    districtIncrements({ shares, ...common, scenarios: [sc], drawsSink: (ch, id, d, v) => five.set(`${ch}|${d}`, v) });
    const allocate: Allocate = (sh, s, sink) => { districtIncrements({ shares: sh, ...common, scenarios: s, drawsSink: sink }); };
    const y = districtYearDraws({ shares, outside, scenario: sc, draws: D, allocate });
    const check = new YearlyCheck();
    for (const ch of ["lower", "upper"] as const) for (const [d, yd] of y[ch]) check.unit("districts", `${ch} ${d}`, yd, { five: five.get(`${ch}|${d}`)! });
    const r = check.result();
    assert.equal(r.pass, true, JSON.stringify(r.families));
    assert.equal(r.families.districts!.units, 4);
    // districts add to the state by year, draw by draw
    const st = stateYears(sc.countyYearDraws, H, D);
    for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) {
      const lower = [...y.lower.values()].reduce((t, v) => t + v[h]![d]!, 0);
      const want = st[h]![d]!;
      assert.ok(Math.abs(lower - want) <= 1e-9 * want, `lower districts add to the state, year ${h} draw ${d}`);
    }
  });
}

test("a county whose years add to zero with a non-zero year stops the run", () => {
  const cy = [Float64Array.from({ length: D }, () => 1), Float64Array.from({ length: D }, () => -1), Float64Array.from({ length: D }, () => 0)];
  const sc: ScenarioDraws = { id: "x", exclusionApplies: false, counties: [{ geoid: "A" }], countyYearDraws: [cy] };
  const allocate: Allocate = (sh, s, sink) => { districtIncrements({ shares: sh, outside, exclude: [], scenarios: s, draws: D, drawsSink: sink }); };
  assert.throws(() => districtYearDraws({ shares, outside, scenario: sc, draws: D, allocate }), /add to 0/);
});

test("the check: exact sums pass; a moved draw or a published figure that differs fails", () => {
  const yd = years(100);
  const five = sumYears(yd, D);
  const ok = new YearlyCheck();
  const u = ok.unit("state", "s", yd, { five });
  ok.unit("state", "s2", yd, { published: u.five_year_from_years });
  assert.equal(ok.result().pass, true);
  assert.equal(ok.result().families.state!.draws_bitwise_equal, D);
  const moved = Float64Array.from(five); moved[3]! += 1e-3;
  const bad = new YearlyCheck();
  bad.unit("state", "s", yd, { five: moved });
  assert.equal(bad.result().pass, false);
  const pub = new YearlyCheck();
  pub.unit("state", "s", yd, { published: { ...u.five_year_from_years, p50: u.five_year_from_years.p50 + 1 } });
  assert.equal(pub.result().pass, false);
  assert.equal(pub.result().families.state!.published_mismatches.length, 1);
  // the bill line: per draw, current path + increment, percentiles over draws (not medians stacked)
  const base = years(1000), inc = years(10);
  const line = plusYears(base, inc);
  for (let h = 0; h < H; h++) for (let d = 0; d < D; d++) assert.equal(line[h]![d], base[h]![d]! + inc[h]![d]!);
});

test("the totals check compares the yearly block with the run's fields and the committed bundle", () => {
  const r = (p50: number) => ({ p10: p50 - 1, p50, p90: p50 + 1 });
  const run = {
    run_id: "abc",
    baseline: { five_year_total: r(100), counties: [{ geoid: "A", five_year_total: r(60) }] },
    scenarios: [{ scenario: "adu_benchmark", increment_vs_baseline: { five_year_total: r(10) }, counties: [{ geoid: "A", five_year_total: r(6) }] }],
    district_increments: { lower: [{ district: "1", baseline_homes_permitted_five_year: r(50), homes_added_five_year: { adu_benchmark: { reached: true, homes_added_five_year: r(5) } } }], upper: [] },
    economy_conditions: { conditions: { typical: { baseline_five_year: r(100), increments_five_year: { adu_benchmark: r(10) }, with_reform_five_year: { adu_benchmark: r(110) } } } },
    yearly_outputs: {
      state: { current_law: { five_year_from_years: r(100) }, scenarios: { adu_benchmark: { added_five_year_from_years: r(10) } } },
      counties: [{ geoid: "A", current_law: { five_year_from_years: r(60) }, scenarios: { adu_benchmark: { added_five_year_from_years: r(6) } } }],
      districts: { lower: [{ district: "1", current_law: { five_year_from_years: r(50) }, scenarios: { adu_benchmark: { added_five_year_from_years: r(5) } } }], upper: [] },
      economies: { conditions: { typical: { current_law: { five_year_from_years: r(100) }, scenarios: { adu_benchmark: { added_five_year_from_years: r(10), with_reform_five_year_from_years: r(110) } } } } },
    },
  };
  const pairs = sameRunPairs(run);
  assert.equal(pairs.length, 9);
  assert.ok(pairs.every((p) => JSON.stringify(p.years) === JSON.stringify(p.committed)));
  const answers = { choices: [{ id: "adu", run: "current", scenario: "adu_benchmark", conditions: { typical: { five_year: r(10), baseline_five_year: r(100) } } }] };
  const districts = { manifest: { scenarios: [{ id: "adu", run_id: "abc" }] }, draws: { state_total: { adu: r(10) }, districts: { house: { "1": { adu: r(6) } } } } };
  const c = committedPairs(run, "current", answers, districts);
  assert.equal(c.length, 4);
  const bad = c.filter((p) => JSON.stringify(p.years) !== JSON.stringify(p.committed));
  assert.deepEqual(bad.map((p) => p.label), ["districts bundle adu house 1"], "a committed district figure that differs is caught");
});
