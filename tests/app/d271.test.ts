// D-271: the district note follows the split the runs carry; not-assessed measures are never shown as values; odds
// only for back-tested results; interim lenses never read "no bottleneck"; the paired HB 2186 minus SB 1346
// difference; district pages follow the state in the address.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { NOT_ASSESSED_BALANCE, backTested, districtNote, exclusionNote, lensesInterim, pairedDifference, type DistrictDrawsDoc, type StateConfig } from "../../app/scripts/build-bundles.ts";
import { derivedSteps, oddsSentences, parseAnswers, showsOdds, type AnswersFile } from "../../app/lib/answers.ts";
import { ADOPTED_DISTRICT_SPLIT } from "../../app/lib/select.ts";
import { stateFolder, stateQuery } from "../../app/src/components/url.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
const json = (p: string): any => JSON.parse(readFileSync(p, "utf8"));
const STATES = ["pa", "nh"];

test("C1: the district note describes the adopted split, and the committed bundles carry it", () => {
  assert.notEqual(ADOPTED_DISTRICT_SPLIT, "");
  const note = districtNote({ experiment: ADOPTED_DISTRICT_SPLIT, decision: "D-269" });
  assert.match(note, new RegExp(`split ${ADOPTED_DISTRICT_SPLIT}`));
  assert.match(note, /where homes were built/);
  assert.doesNotMatch(note, /by population/);
  assert.match(districtNote(null), /by population/, "a run with no split says population");
  assert.throws(() => districtNote({ experiment: "E-999" }), /no district note/, "a split with no wording stops the build");
  for (const st of STATES) {
    const m = json(join(B, st, "districts", "manifest.json"));
    assert.equal(m.allocation_experiment, ADOPTED_DISTRICT_SPLIT, `${st}: bundle runs carry the adopted split`);
    assert.ok(m.note.includes(`split ${m.allocation_experiment}`), `${st}: note names the split the runs carry`);
    assert.doesNotMatch(m.note, /by population \(ACS\)|not as zero|share of the population outside/, `${st}: no wording from an earlier split`);
  }
  const ex = exclusionNote({ bill: "SB 1346" }, ["4260000:42101"], { "42101": { homes_reached: 0 } }, { "4260000": "Philadelphia", "42101": "Philadelphia County" }, "E-181");
  assert.match(ex, /show 0 homes \(not reached by the bill/);
  assert.match(ex, /where homes were built outside/);
});

test("C2: no not-assessed measure is shown as a value (district balance and counts short of homes)", () => {
  for (const st of STATES) {
    const m = json(join(B, st, "districts", "manifest.json"));
    assert.deepEqual(m.not_assessed, [NOT_ASSESSED_BALANCE], `${st}: the balance is listed as not assessed, with its reason`);
    const draws = readFileSync(join(B, st, "districts", "draws.json"), "utf8");
    assert.doesNotMatch(draws, /balance_current_law|balance_with|short_term_shortage/, `${st}: no balance figure in the bundle`);
    // the long-range statuses rest on the same five-year balance: no long-range file is published
    assert.equal(m.files.long_range, undefined, `${st}: no long-range file`);
    assert.equal(existsSync(join(B, st, "districts", "long-range.json")), false, `${st}: no long-range file`);
  }
  // the app components name the measure and its reason, never a figure
  for (const f of ["DistrictFigure.tsx", "DistrictMap.tsx", "ChamberView.tsx"]) {
    const src = readFileSync(join(ROOT, "app", "src", "components", f), "utf8");
    assert.doesNotMatch(src, /balance_current_law|balance_with|Short-term shortage|lr\.note/, `${f} shows no balance figure`);
  }
  // the briefs: no balance column and no count of areas short of homes
  for (const st of ["pa-adu", "pa-current-law", "pa-hb2186", "pa-sb1346", "pa-fee", "nh-current-law"]) {
    for (const kind of ["brief.md", "full.md"]) {
      const md = readFileSync(join(ROOT, "docs", "generated", st, kind), "utf8");
      assert.doesNotMatch(md, /Short of homes|Balance, current law|Balance, with this reform|short_term_shortage|balance_2027_2031/, `${st}/${kind}`);
    }
    assert.match(readFileSync(join(ROOT, "docs", "generated", st, "full.md"), "utf8"), /Shortage balance by district and county[^.]*: not assessed/);
  }
});

test("odds (Paul, 2026-10-22): no odds wording next to a result that is not back-tested", () => {
  for (const st of STATES) {
    const a = parseAnswers(json(join(B, st, "answers.json"))) as AnswersFile;
    for (const c of a.choices) {
      assert.equal(c.back_tested, backTested(a.display_rules, c.mechanism), `${st} ${c.id}: flag from the display rules`);
      if (c.back_tested === false) {
        assert.equal(showsOdds(c), false);
        assert.equal(oddsSentences(a, c, "typical"), null, `${st} ${c.id}: no odds lines`);
        assert.ok(!derivedSteps(a, c, "typical").some((s) => /chance|odds|meaningful threshold/i.test(s.label)), `${st} ${c.id}: no odds in the math`);
      }
    }
    assert.ok(a.choices.some((c) => c.back_tested === false), `${st}: some results are not back-tested`);
  }
  const pa = parseAnswers(json(join(B, "pa", "answers.json"))) as AnswersFile;
  const adu = pa.choices.find((c) => c.id === "hb2186")!;
  assert.equal(adu.back_tested, true);
  assert.notEqual(oddsSentences(pa, adu, "typical"), null, "a back-tested result keeps its odds");
  // briefs: a result that is not back-tested carries no odds anchor (odds_q / odds_qle) and no "in 20" wording
  const notTested = ["pa-tod", "pa-parking", "pa-fee", "pa-lever-approval-clock", "pa-lever-commercial-by-right", "pa-lever-lot-size-cap", "pa-lever-single-stair", "pa-lever-manufactured-housing"];
  for (const st of notTested) for (const kind of ["brief.md", "full.md", "brief.html", "full.html"]) {
    const t = readFileSync(join(ROOT, "docs", "generated", st, kind), "utf8");
    assert.doesNotMatch(t, /data-rule="odds_q|\b(?:1|9|19) in (?:2|10|20)\b|^Odds:/m, `${st}/${kind}: odds wording next to a result that is not back-tested`);
    assert.match(t, /not back-tested/, `${st}/${kind}: says it is not back-tested`);
  }
  assert.match(readFileSync(join(ROOT, "docs", "generated", "pa-adu", "brief.md"), "utf8"), /data-rule="odds_q"/, "the back-tested ADU result keeps its odds");
  // app pages that print chances gate them on showsOdds (guided answer through oddsSentences, comparison directly)
  assert.match(readFileSync(join(ROOT, "app", "src", "components", "Compare.tsx"), "utf8"), /showsOdds\(c\) && <p className="text-small">Chance it adds any homes/);
  assert.match(readFileSync(join(ROOT, "app", "src", "components", "AnswerCard.tsx"), "utf8"), /const o = oddsSentences\(/);
});

// D-410: the answer bundles' lens lines no longer copy the interim strip; Pennsylvania reads the freeze-5 lens bundle,
// other states show an interim lens as limited with its reason (app/scripts/build-bundles.ts lensesFor). The check on
// the old wording ("not assessed (interim lenses)") became: no lens line says interim, and a line with no red lens
// names the limited lenses, so "no red lens" still never reads as "no bottleneck".
test("H10: no lens line says interim; with no red lens it names the limited lenses, never 'none'", () => {
  assert.equal(lensesInterim([{ outcome: "green", basis: "full" }, { outcome: "interim, uncolored", basis: "interim basis" }]), true);
  assert.equal(lensesInterim([{ outcome: "green", basis: "full" }]), false);
  for (const st of STATES) {
    const a = json(join(B, st, "answers.json"));
    let n = 0;
    for (const c of a.choices) if (c.lenses) {
      n++;
      const t = `${c.lenses.strip} ${c.lenses.bottleneck}`;
      assert.doesNotMatch(t, /interim|uncolou?red|not assessed|[\u2013\u2014]/i, `${st} ${c.id}`);
      assert.notEqual(c.lenses.bottleneck, "No lens is red: no bottleneck.", `${st} ${c.id}`);
      if (!/^Bottleneck: (Rules|Site|Market|Money|Builder)\b/.test(c.lenses.bottleneck) && /limited/.test(c.lenses.strip))
        assert.match(c.lenses.bottleneck, /(is|are) limited \(.+\), so a bottleneck there cannot be named/, `${st} ${c.id}: names the limited lenses`);
    }
    assert.ok(n > 0, `${st}: no lens line`);
  }
  for (const d of ["pa-hb2185", "pa-current-law", "nh-current-law", "pa-adu"]) for (const kind of ["brief.md", "full.md"]) {
    const t = readFileSync(join(ROOT, "docs", "generated", d, kind), "utf8");
    assert.doesNotMatch(t, /Bottleneck: none|bottleneck none|>no bottleneck</, `${d}/${kind}`);
  }
});

test("H9: the paired difference is computed draw by draw from the two runs' own district draws, and refused otherwise", () => {
  const s = { fips: "42", abbr: "PA", name: "Pennsylvania", districts: { run: "current", scenarios: [{ choice: "a", bill: "Bill A" }, { choice: "b", bill: "Bill B" }] } } as StateConfig;
  const runOf = (id: string, d1: number[]) => ({ run_id: id, baseline: { five_year_total: { p10: 1, p50: 2, p90: 3 } }, district_increments: {
    upper: [{ district: "01", homes_added_five_year: { x: { reached: true, homes_added_five_year: { p10: Math.min(...d1), p50: d1[2], p90: Math.max(...d1) } } } }], lower: [] } });
  const va = [0, 10, 20, 30, 40], vb = [0, 10, 20, 30, 0];
  const runs = { ra: { run: runOf("A1", va) }, rb: { run: runOf("B1", vb) } };
  const answers = { choices: [{ id: "a", run: "ra", scenario: "x" }, { id: "b", run: "rb", scenario: "x" }] } as unknown as AnswersFile;
  const doc = (id: string, v: number[]): DistrictDrawsDoc => ({ run_id: id, draws: 5, scenarios: ["x"], series: { upper: { x: { "01": v } }, lower: { x: {} } } });
  // the run JSON's own ranges are p10/p50/p90 of the draws: make them match exactly
  const fix = (r: any, v: number[]) => { const q = (p: number) => { const z = [...v].sort((x, y) => x - y); const k = (z.length - 1) * p, lo = Math.floor(k); return Math.round(z[lo]! + (z[Math.ceil(k)]! - z[lo]!) * (k - lo)); };
    r.district_increments.upper[0].homes_added_five_year.x.homes_added_five_year = { p10: q(0.1), p50: q(0.5), p90: q(0.9) }; };
  fix(runs.ra.run, va); fix(runs.rb.run, vb);
  const drawsFor = (k: string) => (k === "ra" ? doc("A1", va) : doc("B1", vb));
  const x = pairedDifference(s, { id: "a_minus_b", a: "a", b: "b" }, runs, answers, drawsFor);
  assert.deepEqual(x.districts.senate["01"], { p10: 0, p50: 0, p90: 24 }, "differences 0,0,0,0,40: paired, not a difference of medians");
  assert.equal(x.label, "Bill A minus Bill B");
  assert.throws(() => pairedDifference(s, { id: "d", a: "a", b: "b" }, runs, answers, (k) => (k === "ra" ? doc("OTHER", va) : doc("B1", vb))), /not A1/);
  assert.throws(() => pairedDifference(s, { id: "d", a: "a", b: "b" }, runs, answers, (k) => (k === "ra" ? doc("A1", [9, 9, 9, 9, 9]) : doc("B1", vb))), /do not reproduce/);
  const other = { ...runs, rb: { run: { ...runs.rb.run, baseline: { five_year_total: { p10: 9, p50: 9, p90: 9 } } } } };
  assert.throws(() => pairedDifference(s, { id: "d", a: "a", b: "b" }, other, answers, drawsFor), /do not share their draws/);
  // the committed Pennsylvania bundle: every district of both chambers; where SB 1346 reaches nothing, the difference is HB 2186's own range
  const m = json(join(B, "pa", "districts", "manifest.json"));
  const dr = json(join(B, "pa", "districts", "draws.json"));
  assert.deepEqual(m.differences.map((d: any) => d.id), ["hb2186_minus_sb1346"]);
  const diff = dr.differences.hb2186_minus_sb1346;
  for (const ch of ["house", "senate"]) {
    assert.deepEqual(Object.keys(diff[ch]).sort(), Object.keys(dr.districts[ch]).sort());
    for (const [id, det] of Object.entries(dr.detail[ch]) as [string, any][]) {
      if (det.sb1346.reached === false && det.hb2186.reached) assert.deepEqual(diff[ch][id], dr.districts[ch][id].hb2186, `${ch} ${id}`);
    }
  }
});

test("H9: district pages follow the state in the address, and links carry it", () => {
  assert.equal(stateFolder("NH"), "nh");
  assert.equal(stateFolder(null), "pa");
  assert.equal(stateFolder("../x"), "pa");
  assert.equal(stateQuery("nh"), "?state=NH");
  assert.equal(stateQuery(null), "");
  const ga = readFileSync(join(ROOT, "app", "src", "components", "GuidedAnswer.tsx"), "utf8");
  assert.match(ga, /chamber\/\?state=\$\{answers\.state_abbr\}/);
  assert.match(ga, /map\/\?state=\$\{answers\.state_abbr\}/);
  for (const e of ["map.tsx", "chamber.tsx"]) assert.doesNotMatch(readFileSync(join(ROOT, "app", "src", "entries", e), "utf8"), /Pennsylvania|HB 2186/, `${e}: title from the bundle`);
});
