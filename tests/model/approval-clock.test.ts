/** Permit shot clocks / third-party review (E-080): closed form, coverage, directions, ranges, ADU path off = identical. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import {
  APPROVAL_CLOCK_VARIANTS, DAYS_PER_MONTH, approvalCarry, clockEffect, expectedExcess, missingOwnStateExclusions, pencilAfterCostRatio, ramp, runApprovalClock,
  type ApprovalClockVariant, type CountyContext, type Draws,
} from "../../model/index.ts";

const D = 4;
const fill = (x: number) => new Float64Array(D).fill(x);
function params(over: Record<string, number | number[]> = {}): Draws {
  const base: Record<string, number | number[]> = {
    ac_permit_months_now: [1, 2.5, 4, 6], ac_permit_months_log_sd: [0.75, 1.25, 1.5, 2], ac_site_permit_months_now: [1, 2, 3, 4], ac_third_party_review_months: 0.6,
    ac_time_cut_deemed: 0.8, ac_time_cut_third_party: 0.5, ac_time_cut_fee_refund: 0.2, ac_certainty_deemed: 0.65, ac_certainty_third_party: 0.4, ac_certainty_fee_refund: 0.15,
    ac_permit_risk_share: [0, 0.05, 0.1, 0.15], ac_share_under_3000_sqft: 0.78, ac_az_scope_share_urban: 0.6, ac_az_scope_share_suburban: 0.35, ac_az_scope_share_rural: 0.05,
    ac_ks_opt_in_share: 0.2, ac_ga_site_permit_share: 0.55, ac_ks_by_right_excluded_share: [0.3, 0.6, 0.9, 0.5], ac_ks_deemed_permit_stage_share: [0, 0.5, 1, 0.25],
    risk_premium_small_builder: 0.035, construction_rate_spread: 0.03, land_share_of_cost: 0.2, vg_predevelopment_share_of_direct: 0.1,
    share_penciling_now: 0.45, yield_dispersion: [0.35, 0.57, 1, 2], fee_response_ramp_years: [1, 2, 2, 3], ...over,
  };
  return new Map(Object.entries(base).map(([k, v]) => [k, Array.isArray(v) ? Float64Array.from(v) : fill(v)]));
}
const county = (extra: Partial<CountyContext> = {}): CountyContext => ({
  geoid: "00001", name: "Test", sfDetached: 100000, medianGrossRent: 1100, costScaler: 1, valuationPerUnit: 0, medianValue: 230000,
  valuationMultiPerUnit: 0, shareMultiUnit: 0.2, densityClass: "suburban", absorptionDraws: Float64Array.from([0.6, 0.8, 0.9, 1]), ...extra,
});
const years = [2027, 2028, 2029, 2030, 2031];
const baseline = (n: number, perYear = 1000) => Array.from({ length: n }, () => years.map(() => fill(perYear)));
const NEW_HOME: ApprovalClockVariant[] = ["wy_hb2", "az_sb1353", "ks_sb418", "ks_hb2088", "ks_sb418_hb2088", "ga_sb447"];
const T10 = 0.043;
const run = (variant: ApprovalClockVariant, c: CountyContext[], p = params(), terms = APPROVAL_CLOCK_VARIANTS[variant]) =>
  runApprovalClock({ counties: c, baselineCountyYear: baseline(c.length), variant, terms, years, draws: D, params: p, treasury10y: T10 });

test("expected excess: log-normal partial expectation, bounded by the mean, zero far beyond the tail", () => {
  // The closed form against its s → 0 limit and a numerical integral over the log-normal.
  assert.ok(Math.abs(expectedExcess(3, 1, 1e-9) - 2) < 1e-6);
  assert.equal(expectedExcess(1, 3, 1e-9), 0);
  const M = 2.5, C = 1.45, s = 1.25, mu = Math.log(M) - (s * s) / 2;
  let num = 0;
  for (let i = 0; i < 200000; i++) {
    const z = -8 + (16 * (i + 0.5)) / 200000, t = Math.exp(mu + s * z);
    num += Math.max(0, t - C) * Math.exp(-(z * z) / 2) / Math.sqrt(2 * Math.PI) * (16 / 200000);
  }
  assert.ok(Math.abs(expectedExcess(M, C, s) - num) < 1e-4, `${expectedExcess(M, C, s)} vs ${num}`);
  for (const [m, c, sd] of [[1, 0.1, 2], [6, 0.46, 0.75], [0.5, 2, 1]] as const) {
    const e = expectedExcess(m, c, sd);
    assert.ok(e >= 0 && e <= m);
  }
  assert.ok(expectedExcess(2.5, 0.46, 1) > expectedExcess(2.5, 1.45, 1), "an earlier clock leaves more time to cut");
});

test("new-home closed form (WY): baseline × 1-unit share × coverage × pencil uplift × ramp × absorption", () => {
  const p = params(), c = county();
  const r = run("wy_hb2", [c], p);
  const g = (id: string, d: number) => p.get(id)![d]!;
  for (let d = 0; d < D; d++) {
    const M = g("ac_permit_months_now", d), C = (30 + 10 * 7 / 5) / DAYS_PER_MONTH;
    const ex = expectedExcess(M, C, g("ac_permit_months_log_sd", d)), saved = 0.8 * ex, rate = T10 + 0.03;
    const cost = (1 + approvalCarry(M, 0.2, 0.1, rate)) / (1 + approvalCarry(M - saved, 0.2, 0.1, rate));
    const cut = 0.035 * g("ac_permit_risk_share", d) * 0.65 * ex / M;
    const ret = cut > 0 ? (T10 + 0.035) / (T10 + 0.035 - cut) : 1;
    const up = pencilAfterCostRatio(0.45, cost * ret, g("yield_dispersion", d)) / 0.45 - 1;
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * 0.8 * 0.78 * up * ramp(h + 1, g("fee_response_ramp_years", d)) * c.absorptionDraws![d]!;
      const got = r.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * Math.max(1, want), `draw ${d} year ${h}: ${got} vs ${want}`);
    }
  }
});

test("outputs never negative and effects inside their ranges, every variant and county type", () => {
  const cs = (["urban", "suburban", "rural"] as const).map((k, i) => county({ geoid: `0000${i}`, densityClass: k }));
  for (const v of NEW_HOME) {
    const r = run(v, cs);
    assert.ok(r.countyYearDraws!.every((cy) => cy.every((yd) => yd.every((u) => u >= 0))), v);
    const e = r.effect, p = params();
    for (let d = 0; d < D; d++) {
      assert.ok(e.saved[d]! <= e.excess[d]! + 1e-12 && e.excess[d]! <= e.monthsNow[d]! + 1e-12, v);
      assert.ok(e.premiumCut[d]! <= 0.035 * p.get("ac_permit_risk_share")![d]! + 1e-15, v);
      assert.ok(e.costRatio[d]! >= 1 && e.aduCostRatio[d]! >= 1 && e.returnRatio[d]! >= 1, v);
    }
  }
  const e = clockEffect(APPROVAL_CLOCK_VARIANTS.pa_sb1346, params(), T10, D);
  for (let d = 0; d < D; d++) assert.ok(e.aduCostRatio[d]! >= 1 && e.aduCostRatio[d]! <= e.costRatio[d]! + 1e-12, "ADUs carry predevelopment only");
});

test("no coverage, or no time cut and no certainty ⇒ no homes", () => {
  assert.equal(run("wy_hb2", [county()], params({ ac_share_under_3000_sqft: 0 })).state.total.p90, 0);
  assert.equal(run("az_sb1353", [county({ densityClass: "rural" })], params({ ac_az_scope_share_rural: 0 })).state.total.p90, 0);
  assert.equal(run("ks_sb418", [county()], params({ ac_ks_opt_in_share: 0, ac_ks_by_right_excluded_share: 1 })).state.total.p90, 0);
  assert.equal(run("ks_sb418", [county()], params({ ac_ks_opt_in_share: 0, ac_ks_deemed_permit_stage_share: 0 })).state.total.p90, 0);
  assert.equal(run("ga_sb447", [county()], params({ ac_ga_site_permit_share: 0 })).state.total.p90, 0);
  const none = params({ ac_time_cut_deemed: 0, ac_certainty_deemed: 0 });
  assert.equal(run("wy_hb2", [county()], none).state.total.p90, 0);
});

test("direction: a later clock never raises homes; more months today never lowers them; deemed approval beats a fee refund on the same terms", () => {
  for (const v of NEW_HOME) {
    const t = APPROVAL_CLOCK_VARIANTS[v];
    const a = run(v, [county()]), b = run(v, [county()], params(), { ...t, clockDays: t.clockDays * 2, ...(t.fallbacks ? { fallbacks: t.fallbacks.map((f) => ({ ...f, clockDays: f.clockDays * 2 })) } : {}) });
    for (let d = 0; d < D; d++) assert.ok(b.stateTotalDraws[d]! <= a.stateTotalDraws[d]! + 1e-9, v);
    const slow = run(v, [county()], params({ ac_permit_months_now: [2, 3.5, 5, 7], ac_site_permit_months_now: [2, 3, 4, 5] }));
    for (let d = 0; d < D; d++) assert.ok(slow.stateTotalDraws[d]! >= a.stateTotalDraws[d]! - 1e-9, v);
  }
  const t = APPROVAL_CLOCK_VARIANTS.wy_hb2;
  const deemed = run("wy_hb2", [county()]), refund = run("wy_hb2", [county()], params(), { ...t, remedy: "fee_refund" });
  for (let d = 0; d < D; d++) assert.ok(deemed.stateTotalDraws[d]! >= refund.stateTotalDraws[d]! - 1e-9);
});

test("the ADU variant is refused by the new-home runner (it runs through the ADU benchmark)", () => {
  assert.throws(() => run("pa_sb1346", [county()]), /ADU benchmark/);
});

test("statute terms: register ids exist with verdict verified or corrected (PA SB 1346: not enacted, run as a proposal)", () => {
  const reg = JSON.parse(readFileSync("validation/statute_register.json", "utf8")) as { statutes: { id: string; claims: { verdict: string }[] }[] };
  const verdicts = new Map(reg.statutes.map((x) => [x.id, new Set(x.claims.map((c) => c.verdict))]));
  for (const [k, t] of Object.entries(APPROVAL_CLOCK_VARIANTS)) {
    for (const id of t.register) {
      const v = verdicts.get(id);
      assert.ok(v, `${k}: ${id} not in the register`);
      if (t.proposal) assert.ok(v.has("not enacted"), `${k}: a proposal must be a pending bill`);
      else assert.ok([...v].every((x) => x === "verified" || x === "corrected"), `${k}: ${id} verdicts ${[...v]}`);
    }
  }
  assert.equal(APPROVAL_CLOCK_VARIANTS.pa_sb1346.clockDays, 14);
  assert.equal(APPROVAL_CLOCK_VARIANTS.ga_sb447.remedy, "fee_refund");
  assert.equal(APPROVAL_CLOCK_VARIANTS.az_sb1353.remedy, "third_party_review");
  const file = parse(readFileSync("assumptions/levers/approval_clocks.yaml", "utf8")) as { parameters: { id: string }[] };
  for (const id of ["ac_permit_months_now", "ac_permit_risk_share", "ac_share_under_3000_sqft"]) assert.ok(file.parameters.some((q) => q.id === id));
});

test("SB 1346 scope (E-083): every ADU permit the clause covers; Planning Code municipalities only in Pennsylvania", () => {
  const t = APPROVAL_CLOCK_VARIANTS.pa_sb1346;
  assert.equal(t.aduScope, "covered");
  // In Pennsylvania the run must leave out Philadelphia and Pittsburgh (the bill overlay's exclusions); elsewhere a what-if.
  assert.deepEqual(missingOwnStateExclusions(t, "42", []), ["4260000:42101", "4261000:42003"]);
  assert.deepEqual(missingOwnStateExclusions(t, "42", ["4261000:42003", "4260000:42101"]), []);
  assert.deepEqual(missingOwnStateExclusions(t, "33", []), []);
  for (const v of NEW_HOME) assert.deepEqual(missingOwnStateExclusions(APPROVAL_CLOCK_VARIANTS[v], "42", []), []);
  // The exclusions match the bill definition's jurisdiction clause.
  const bill = JSON.parse(readFileSync("bills/definitions/sb1346.json", "utf8")) as { overlay: { flags: Record<string, string> } };
  assert.deepEqual(bill.overlay.flags["exclude-places"]!.split(",").sort(), [...t.ownStateExclusions!.places].sort());
});

test("KS SB 418 (E-084): deemed approval on the by-right, permit-stage share; opt-in third-party review on the rest", () => {
  const t = APPROVAL_CLOCK_VARIANTS.ks_sb418, f = t.fallbacks![0]!;
  assert.equal(t.fallbacks!.length, 1);
  assert.equal(t.remedy, "deemed_approval");
  assert.equal(t.clockDays, 30);
  assert.equal(t.coverage, "ks_by_right");
  assert.equal(f.remedy, "third_party_review");
  assert.equal(f.clockDays, 45);
  assert.equal(f.coverage, "ks_opt_in");
  // Closed form, draw by draw: baseline × 1-unit share × (c1 u1 + (1 − c1) c2 u2) × ramp × absorption.
  const p = params(), c = county();
  const r = run("ks_sb418", [c], p);
  const g = (id: string, d: number) => p.get(id)![d]!;
  const up = (cut: number, cert: number, days: number, d: number) => {
    const M = g("ac_permit_months_now", d), ex = expectedExcess(M, days / DAYS_PER_MONTH, g("ac_permit_months_log_sd", d)), rate = T10 + 0.03;
    const cost = (1 + approvalCarry(M, 0.2, 0.1, rate)) / (1 + approvalCarry(M - cut * ex, 0.2, 0.1, rate));
    const pc = 0.035 * g("ac_permit_risk_share", d) * cert * ex / M;
    const ret = pc > 0 ? (T10 + 0.035) / (T10 + 0.035 - pc) : 1;
    return pencilAfterCostRatio(0.45, cost * ret, g("yield_dispersion", d)) / 0.45 - 1;
  };
  let own = 0, rest = 0;
  for (let d = 0; d < D; d++) {
    const c1 = (1 - g("ac_ks_by_right_excluded_share", d)) * g("ac_ks_deemed_permit_stage_share", d), c2 = 0.2;
    const mix = c1 * up(0.8, 0.65, 30, d) + (1 - c1) * c2 * up(0.5, 0.4, 45, d);
    for (let h = 0; h < years.length; h++) {
      const want = 1000 * 0.8 * mix * ramp(h + 1, g("fee_response_ramp_years", d)) * c.absorptionDraws![d]!;
      const got = r.countyYearDraws![0]![h]![d]!;
      assert.ok(Math.abs(got - want) <= 1e-9 * Math.max(1, want), `draw ${d} year ${h}: ${got} vs ${want}`);
    }
    own += r.ownStateTotalDraws![d]!; rest += r.fallbacks![0]!.stateTotalDraws[d]!;
    assert.ok(Math.abs(r.ownStateTotalDraws![d]! + r.fallbacks![0]!.stateTotalDraws[d]! - r.stateTotalDraws[d]!) <= 1e-9 * Math.max(1, r.stateTotalDraws[d]!));
  }
  assert.ok(own > 0 && rest > 0);
  // No reach by the deemed approval (stage share 0, or every home excluded) gives the third-party clause alone (E-082's ks_sb418).
  for (const over of [{ ac_ks_deemed_permit_stage_share: 0 }, { ac_ks_by_right_excluded_share: 1 }] as Record<string, number>[]) {
    const a = run("ks_sb418", [c], params(over)), b = run("ks_sb418", [c], params(over), f);
    for (let d = 0; d < D; d++) assert.ok(Math.abs(a.stateTotalDraws[d]! - b.stateTotalDraws[d]!) <= 1e-9 * Math.max(1, b.stateTotalDraws[d]!), JSON.stringify(over));
  }
  // More reach by the deemed approval never lowers homes when its uplift is at least the third party's (same draws).
  const lo = run("ks_sb418", [c], params({ ac_ks_deemed_permit_stage_share: 0.2 })), hi = run("ks_sb418", [c], params({ ac_ks_deemed_permit_stage_share: 0.8 }));
  for (let d = 0; d < D; d++) assert.ok(hi.stateTotalDraws[d]! >= lo.stateTotalDraws[d]! - 1e-9);
  // Single-clause variants carry no fallback block, and their draws are exactly the E-080 expression (bit for bit).
  assert.equal(run("wy_hb2", [c]).fallbacks, undefined);
  for (const v of ["wy_hb2", "az_sb1353", "ga_sb447"] as ApprovalClockVariant[]) {
    const t1 = APPROVAL_CLOCK_VARIANTS[v], r1 = run(v, [c], p), e1 = clockEffect(t1, p, T10, D);
    for (let d = 0; d < D; d++) {
      const after = pencilAfterCostRatio(p.get("share_penciling_now")![d]!, e1.costRatio[d]! * e1.returnRatio[d]!, g("yield_dispersion", d));
      const u = Math.max(0, after / p.get("share_penciling_now")![d]! - 1), cov = r1.coverage[0]!.p50;
      for (let h = 0; h < years.length; h++) {
        const want = 1000 * (1 - c.shareMultiUnit) * cov * u * ramp(h + 1, g("fee_response_ramp_years", d)) * c.absorptionDraws![d]! * 1;
        assert.equal(r1.countyYearDraws![0]![h]![d]!, want, `${v} draw ${d} year ${h}`);
      }
    }
  }
  const file = parse(readFileSync("assumptions/levers/approval_clocks.yaml", "utf8")) as { parameters: { id: string; evidence: string }[] };
  for (const id of ["ac_ks_by_right_excluded_share", "ac_ks_deemed_permit_stage_share"]) assert.equal(file.parameters.find((q) => q.id === id)?.evidence, "judgment");
});

test("D-375 KS HB 2088 and the Kansas law line: larger uplift per home, at least each act alone, parts add up, varied inputs", () => {
  const h = APPROVAL_CLOCK_VARIANTS.ks_hb2088, k = APPROVAL_CLOCK_VARIANTS.ks_sb418_hb2088;
  assert.deepEqual([h.remedy, h.clockDays, h.coverage, h.stage], ["deemed_approval", 60, "ks_single_family_permits", "building_permit"]);
  assert.deepEqual(h.register, ["KS-HB2088-2025"]);
  assert.deepEqual(k.register, ["KS-SB418-2026", "KS-HB2088-2025"]);
  assert.equal(k.combine, "larger_uplift");
  assert.deepEqual([k.coverage, ...k.fallbacks!.map((f) => f.coverage)], ["ks_by_right", "ks_single_family_permits"]);
  assert.deepEqual(k.fallbacks!.map((f) => !!f.priorLaw), [true]);
  // Varied inputs: a seeded generator draws every share, cut, certainty, duration and spread anew in each trial.
  let seed = 375;
  const rnd = (lo: number, hi: number) => { seed = (seed * 1103515245 + 12345) % 2147483648; return lo + (hi - lo) * (seed / 2147483648); };
  const vec = (lo: number, hi: number) => Array.from({ length: D }, () => rnd(lo, hi));
  // Trials 0-24 run the variant as published (HB 2088 coverage 1); trials 25-49 override HB 2088's coverage to a share
  // below 1 (the opt-in share, drawn anew), so the brute force also covers homes no clause reaches.
  for (let trial = 0; trial < 50; trial++) {
    const p = params({ ac_ks_by_right_excluded_share: vec(0, 1), ac_ks_deemed_permit_stage_share: vec(0, 1), ac_ks_opt_in_share: vec(0, 0.95),
      ac_time_cut_deemed: vec(0, 1), ac_time_cut_third_party: vec(0, 1), ac_certainty_deemed: vec(0, 1), ac_certainty_third_party: vec(0, 1),
      ac_permit_months_now: vec(0.5, 8), ac_permit_months_log_sd: vec(0.3, 2.5), ac_permit_risk_share: vec(0, 0.2), ac_third_party_review_months: vec(0, 2),
      yield_dispersion: vec(0.3, 2), share_penciling_now: vec(0.1, 0.9) });
    const c = county({ shareMultiUnit: rnd(0, 0.6) });
    const partial = trial >= 25;
    const hbTerms = partial ? { ...h, coverage: "ks_opt_in" as const } : h;
    const kTerms = partial ? { ...k, fallbacks: [{ ...k.fallbacks![0]!, coverage: "ks_opt_in" as const }] } : k;
    const r = run("ks_sb418_hb2088", [c], p, kTerms), s418 = run("ks_sb418", [c], p), hb = run("ks_hb2088", [c], p, hbTerms);
    // Independent brute force over the subsets of clauses that can reach a home, from each clause's one-clause run on
    // every home (coverage 1), whose total is that clause's uplift times the same factors.
    const one = (t: typeof h) => run("ks_hb2088", [c], p, { ...t, fallbacks: undefined, combine: undefined, coverage: "ks_single_family_permits" });
    const uOwn = one(k), uHb = one(k.fallbacks![0]!);
    const g = (id: string, d: number) => p.get(id)![d]!;
    for (let d = 0; d < D; d++) {
      const cs = [(1 - g("ac_ks_by_right_excluded_share", d)) * g("ac_ks_deemed_permit_stage_share", d), partial ? g("ac_ks_opt_in_share", d) : 1];
      const us = [uOwn.stateTotalDraws[d]!, uHb.stateTotalDraws[d]!];
      let want = 0, shareSum = 0;
      for (let m = 1; m < 4; m++) {
        let pr = 1, best = 0;
        for (let j = 0; j < 2; j++) { const inS = (m >> j) & 1; pr *= inS ? cs[j]! : 1 - cs[j]!; if (inS) best = Math.max(best, us[j]!); }
        want += pr * best; shareSum += pr;
      }
      assert.ok(shareSum >= 0 && shareSum <= 1 + 1e-12, `trial ${trial} draw ${d}: shares ${shareSum}`);
      if (partial) assert.ok(shareSum < 1 + 1e-12);
      const tol = 1e-9 * Math.max(1, want);
      assert.ok(Math.abs(r.stateTotalDraws[d]! - want) <= tol, `trial ${trial} draw ${d}: ${r.stateTotalDraws[d]} vs brute force ${want}`);
      // At least HB 2088 alone in every draw; at least SB 418's deemed-approval clause alone (ks_sb418 without New Sec. 2).
      assert.ok(r.stateTotalDraws[d]! >= hb.stateTotalDraws[d]! - tol, `trial ${trial} draw ${d}: below HB 2088 alone`);
      assert.ok(r.stateTotalDraws[d]! >= s418.ownStateTotalDraws![d]! - tol, `trial ${trial} draw ${d}: below SB 418's clock alone`);
      const parts = r.ownStateTotalDraws![d]! + r.fallbacks!.reduce((a, f) => a + f.stateTotalDraws[d]!, 0);
      assert.ok(Math.abs(parts - r.stateTotalDraws[d]!) <= tol, `trial ${trial} draw ${d}: parts`);
      assert.ok(r.fallbacks![0]!.stateTotalDraws[d]! <= hb.stateTotalDraws[d]! + tol, `trial ${trial} draw ${d}: HB 2088 part above HB 2088 alone`);
      assert.ok(Math.abs(r.priorLawStateTotalDraws![d]! - hb.stateTotalDraws[d]!) <= tol, `trial ${trial} draw ${d}: prior law`);
      assert.ok(r.ownStateTotalDraws![d]! >= 0 && r.fallbacks!.every((f) => f.stateTotalDraws[d]! >= 0));
    }
  }
  assert.equal(run("ks_hb2088", [county()]).coverage[0]!.p50, 1);
  assert.throws(() => run("ks_sb418_hb2088", [county()], params(), { ...k, fallbacks: [{ ...h, fallbacks: [h] }] }), /no fallbacks of its own/);
});

test("D-375 SB 418 New Sec. 2 is credited 0 in every draw of the Kansas law line (a reviewer substitution, not a clock)", () => {
  const k = APPROVAL_CLOCK_VARIANTS.ks_sb418_hb2088;
  // No third-party-review clause is in the line.
  assert.ok([k, ...k.fallbacks!].every((t) => t.remedy !== "third_party_review" && t.coverage !== "ks_opt_in"));
  for (const over of [{}, { ac_ks_opt_in_share: 1, ac_time_cut_third_party: 1, ac_certainty_third_party: 1 }] as Record<string, number>[]) {
    const p = params(over), c = county();
    const r = run("ks_sb418_hb2088", [c], p);
    assert.equal(r.fallbacks!.length, 1);
    for (let d = 0; d < D; d++) {
      // The line is its two clauses and nothing else: SB 418 New Sec. 1(c)(2) plus HB 2088, so Sec. 2 is credited 0.
      const sec2 = r.stateTotalDraws[d]! - r.ownStateTotalDraws![d]! - r.fallbacks![0]!.stateTotalDraws[d]!;
      assert.ok(Math.abs(sec2) <= 1e-9 * Math.max(1, r.stateTotalDraws[d]!), `draw ${d}: Sec. 2 credited ${sec2}`);
    }
    // Raising the opt-in share and the review's strength leaves the line unchanged.
    const base = run("ks_sb418_hb2088", [c], params());
    if (Object.keys(over).length) assert.deepEqual(Array.from(r.stateTotalDraws), Array.from(base.stateTotalDraws));
  }
});
