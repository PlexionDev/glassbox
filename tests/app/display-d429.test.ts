// D-429: display fixes from the review panel. Display and labelling only: every figure drawn or named here is read as
// stored (bundles, the regeneration record, the experiments register); no figure moves.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parse } from "yaml";
import { EIGHT_IN_TEN, TOD_LAND_PRICE, dataGrade, literatureText, parseAnswers, stepDown, zoningLine, type DisplayRules } from "../../app/lib/answers.ts";
import { censusBasis, middleBand, parseDisplayFigures } from "../../app/lib/displayFigures.ts";
import { COLUMN_RADIUS_KM, LEVELS, scaleText } from "../../app/lib/hero.ts";
import { classify, fixedBreaks, paAreaRows, breakLabels } from "../../app/lib/scope.ts";
import { SAMPLING_ERROR, parseMarket, samplingError } from "../../app/lib/market.ts";
import { FREEZE, freezeFrom, freezeLabel, tagFor } from "../../app/lib/freeze.ts";
import { BANNED_SOURCES, bannedPatterns, insideWords } from "../../app/lib/outputs/banned.ts";
import { BANNED } from "../../app/lib/outputs/doc.ts";
import { registeredStatus, parseScorecard } from "../../app/lib/scorecard.ts";
import { buildScorecard, at } from "../../app/scripts/build-scorecard.ts";
import { zoningCounts } from "../../app/scripts/build-bundles.ts";
import { scaleFloor, sourceShort } from "../../app/lib/chartMarks.ts";
import type { WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const json = (p: string) => JSON.parse(read(p));
const CONFIG = parse(read("tools/rules/config.yaml")) as { banned_copy_patterns: string[] };
const RULE_BANNED = CONFIG.banned_copy_patterns.map((p) => new RegExp(p.replace(/^\\b/, ""), "i"));
/** Plain on-screen copy: no en or em dash, no internal code, no banned word. */
function plain(t: string, where: string): void {
  assert.doesNotMatch(t, /[–—]/, `${where}: dash`);
  assert.doesNotMatch(t, /\b[DE]-\d/, `${where}: internal code`);
  for (const rx of RULE_BANNED) assert.doesNotMatch(t, rx, `${where}: ${rx}`);
}
const pa = parseAnswers(json("app/public/bundles/pa/answers.json"));
const nh = parseAnswers(json("app/public/bundles/nh/answers.json"));
const figs = parseDisplayFigures(json("app/public/bundles/display_figures.json"));

test("1. missing-middle ranges carry the Census-basis mark and the band to the median, in plain words", () => {
  for (const [a, st] of [[pa, "PA"], [nh, "NH"]] as const) {
    for (const c of a.choices.filter((x) => x.mechanism === "missing_middle")) {
      const m = censusBasis(figs, st, c.id);
      assert.ok(m, `${st} ${c.id}: a Census-basis estimate`);
      const f = figs.figures[m.cite.includes("hb2185") ? "census_basis_pa_hb2185" : st === "NH" ? "census_basis_nh_middle" : "census_basis_pa_middle"]!;
      assert.equal(m.text, f.text, "the mark is the stored figure");
      const q = c.conditions.typical!.five_year;
      const b = middleBand([q.p10, q.p50, q.p90], m);
      assert.deepEqual(b.band, [Math.min(m.value, q.p50), Math.max(m.value, q.p50)]);
      assert.equal(b.outside, m.value < q.p10 || m.value > q.p90);
      assert.match(b.lines.band, /not the whole uncertainty/);
      assert.match(b.lines.mark, new RegExp(`near ${m.text.replace(",", "\\,")} homes`));
      for (const l of Object.values(b.lines)) plain(l, `${st} ${c.id}`);
    }
  }
  assert.equal(censusBasis(figs, "PA", "hb2186"), null, "no mark beside an ADU range");
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/Compare.tsx", "app/src/components/workspace/Workspace.tsx"]) assert.match(read(f), /MiddleRange|mark=\{censusBasis/, f);
});

test("2. rent and home-value ranges are named in plain words, the same way everywhere in the app", () => {
  let n = 0;
  for (const a of [pa, nh]) for (const c of a.choices) {
    if (!c.literature) continue;
    const t = literatureText(c.literature);
    if (!t) continue;
    n++;
    assert.equal(t.split(EIGHT_IN_TEN).length - 1, c.literature.value_change_pct ? 2 : 1, c.id);
    assert.doesNotMatch(t, /80% range|\bP10\b|\bP90\b/, c.id);
    plain(t, c.id);
  }
  assert.ok(n > 0);
  assert.doesNotMatch(read("app/src/components/AnswerCard.tsx"), /an 80% range of/);
});

test("3. hero columns had one fixed footprint per level; the front lane's heat-topo surface has no per-area footprint at all", () => {
  for (const l of LEVELS) assert.ok(COLUMN_RADIUS_KM[l.id] > 0, l.id);
  assert.match(scaleText(100, "median added homes"), /same footprint/);
  const src = read("app/src/components/hero/FrontDoor.tsx");
  // the area's size is never a tower's width; D-519: nor a divisor in a bill view (each area's added homes, not per square mile)
  assert.doesNotMatch(src, /columnRadiusKm\(|COLUMN_RADIUS_KM|fill-extrusion/);
  assert.doesNotMatch(src, /q\.p50 \/ km2/);
  assert.match(src, /s\.figures\.get\(id\)\?\.q\?\.p50 \?\? 0/);
  assert.match(read("app/src/theme/hero.css"), /\.hero-panel \{ font-variant-numeric: tabular-nums; \}/);
});

test("4. map shades use fixed breaks stated in the legend, the same under every policy and economy", () => {
  const w = json("app/public/bundles/pa/workspace.json") as WorkspaceFile;
  const a = classify(paAreaRows(w, {}, "county", "hb2186", "typical", "added"), fixedBreaks("PA", "county", "added"));
  const b = classify(paAreaRows(w, {}, "county", "hb2185", "downturn", "added"), fixedBreaks("PA", "county", "added"));
  assert.deepEqual(a.labels, b.labels);
  assert.deepEqual(a.labels, ["under 10", "10 to 49", "50 to 199", "200 to 999", "1,000 or more"]);
  assert.deepEqual(breakLabels(fixedBreaks("PA", "house", "share")), ["under 1.0%", "1.0% to under 2.5%", "2.5% to under 5.0%", "5.0% to under 10%", "10% or more"]);
  for (const st of ["PA", "NH"] as const) for (const lv of ["states", "county", "house", "senate"] as const) for (const m of ["added", "current", "share"] as const) {
    const c = fixedBreaks(st, lv, m).cuts;
    for (let i = 1; i < c.length; i++) assert.ok(c[i - 1]! < c[i]!, `${st} ${lv} ${m}: rising cuts`);
  }
  const panel = read("app/src/components/workspace/ScopePanel.tsx");
  assert.match(panel, /fixedBreaks\(focus, level, measure\)/);
  assert.match(panel, /data-breaks="fixed"/);
  assert.doesNotMatch(panel, /quantiles/);
});

test("5. charts draw a zero line and show their source on the card", () => {
  const src = read("app/src/components/workspace/Charts.tsx");
  assert.equal(src.match(/className="ws-zero-line"/g)?.length, 3, "band chart, range rows and sensitivity rows");
  assert.equal(src.match(/<ChartSource /g)?.length, 3);
  assert.equal(scaleFloor(0), 0);
  assert.equal(scaleFloor(-130), -150);
  assert.equal(sourceShort("published run fb48d51c9c37, /counties/42003/added"), "published run fb48d51c9c37");
  assert.equal(sourceShort("validation/calibration_card.json#/fresh_cases/0"), "validation/calibration_card.json");
  assert.equal(sourceShort("bundles/pa/answers.json, hb2185 separate line two_to_four"), "bundles/pa/answers.json");
  assert.match(read("app/src/components/RangeBar.tsx"), /range-zero/);
});

test("6. the transit-oriented cards carry the land-price caveat in plain words", () => {
  plain(TOD_LAND_PRICE, "TOD land price");
  assert.doesNotMatch(TOD_LAND_PRICE, /\d/);
  assert.match(TOD_LAND_PRICE, /land/i);
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/Compare.tsx", "app/src/components/workspace/Workspace.tsx"]) assert.match(read(f), /mechanism === "tod" && <p[^>]*data-caveat="tod-land"/, f);
  assert.ok(pa.choices.some((c) => c.mechanism === "tod"));
});

test("7. the market card states the sampling error of every survey it shows", () => {
  const m = parseMarket(json("app/public/bundles/market.json"));
  for (const s of m.signals) {
    assert.ok(SAMPLING_ERROR[s.source], `${s.source}: a sampling-error line`);
    assert.match(samplingError(s.source), /^Sampling error: /);
    assert.doesNotMatch(samplingError(s.source), /\d/, "no figure the bundle does not carry");
    plain(samplingError(s.source), s.source);
  }
  assert.match(read("app/src/components/workspace/MarketPanel.tsx"), /data-sampling-error=\{s\.source\}/);
});

test("8. a zoning share borrowed from other places lowers the data grade, with one line saying why", () => {
  // D-430: the PA and NH bundles are rebuilt with the borrowed count (build-bundles zoningCounts), so their missing-middle
  // choices carry the lower data grade and the line; no other choice does.
  const rules = pa.display_rules as DisplayRules;
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }, { assumed: 0, borrowed: 10, of: 10 }).grade, "medium");
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }, { assumed: 0, borrowed: 4, of: 10 }).grade, "high", "most counties measured");
  assert.equal(dataGrade(rules, "T2", "missing_middle", { high: 10 }, { assumed: 0, of: 10 }).grade, "high", "no borrowed count: as before");
  assert.equal(dataGrade(rules, "T2", "adu", { high: 10 }, { assumed: 0, borrowed: 10, of: 10 }).grade, "high", "ADU does not read the zoning share");
  assert.equal(stepDown("high"), "medium"); assert.equal(stepDown("low"), "low");
  const c = pa.choices.find((x) => x.mechanism === "missing_middle")!;
  const g = dataGrade(rules, "T3", "missing_middle", { high: 4, medium: 60, low: 3 }, { assumed: 0, borrowed: 61, of: 67 });
  const line = zoningLine({ ...c, confidence_inputs: { ...c.confidence_inputs, data: g } });
  assert.equal(line, "Zoning borrowed, not measured: the share of land zoned for single homes only comes from similar places in 61 of the 67 counties the model fits.");
  plain(line!, "zoning line");
  // D-432: a county count says what it counts (the counties the model fits)
  const want: Record<string, string> = {
    PA: "Zoning borrowed, not measured: the share of land zoned for single homes only comes from similar places in 61 of the 67 counties the model fits.",
    NH: "Zoning borrowed, not measured: the share of land zoned for single homes only comes from similar places in 10 of the 10 counties the model fits.",
  };
  for (const a of [pa, nh]) {
    const mm = a.choices.filter((x) => x.mechanism === "missing_middle");
    assert.ok(mm.length, `${a.state_abbr}: a missing-middle choice`);
    for (const x of a.choices) {
      if (x.mechanism === "missing_middle") {
        assert.equal(zoningLine(x), want[a.state_abbr], `${a.state_abbr} ${x.id}`);
        assert.equal(x.confidence_inputs.data.grade, "low", `${a.state_abbr} ${x.id}: lowered one step from medium`);
      } else assert.equal(zoningLine(x), null, `${a.state_abbr} ${x.id}: no borrowed zoning line`);
    }
  }
  // build-bundles counts the borrowed rows from the run's zoning basis (D-430)
  assert.deepEqual(zoningCounts({ zoning_single_family_only_share: { counties: [{ basis: "borrowed from 4 siblings" }, { basis: "own layer" }, { basis: "no sibling zoning data for this state" }] } }), { assumed: 1, borrowed: 1, of: 3 });
});

test("9. the footer names the current model version from the regeneration record, not a written-in number", () => {
  const rec = json("validation/regeneration_record.json");
  assert.deepEqual(FREEZE, freezeFrom(rec));
  assert.equal(FREEZE.tag, rec.tag.tag);
  assert.equal(freezeLabel(), `Model version ${rec.tag.tag} (model code ${rec.model_code_sha256}).`);
  assert.equal(tagFor(rec.model_code_sha256), rec.tag.tag);
  assert.equal(tagFor("0000"), null);
  assert.match(read("app/src/components/Shell.tsx"), /freezeLabel\(\)/);
  assert.match(read("app/src/components/workspace/Workspace.tsx"), /freezeLabel\(\)/);
  for (const f of ["app/src/components/Shell.tsx", "app/src/components/workspace/Workspace.tsx", "app/src/components/BundleGate.tsx"]) assert.doesNotMatch(read(f), /model freeze 3|freeze-3\b/i, f);
  assert.match(read("app/vite.config.ts"), /__GLASSBOX_FREEZE__/);
});

test("10 and 11. one banned-word list: the Rules Gate's, read by the documents and the live check", () => {
  for (const w of ["engin" + "eer", "compet" + "itor", "outr" + "each"]) assert.ok(CONFIG.banned_copy_patterns.some((p) => new RegExp(p, "i").test(w)), w);
  assert.deepEqual(bannedPatterns(read("tools/rules/config.yaml")), CONFIG.banned_copy_patterns);
  assert.deepEqual(BANNED_SOURCES, insideWords(CONFIG.banned_copy_patterns));
  assert.deepEqual(BANNED.map((r) => r.source), BANNED_SOURCES.map((s) => new RegExp(s, "i").source));
  assert.ok(BANNED.some((r) => r.test("reverse-engineered")), "inside other words");
  // the older copies spelled each word with one letter in brackets; none is left
  for (const f of ["app/lib/outputs/doc.ts", "tools/f5_live_check.ts"]) {
    assert.doesNotMatch(read(f), /[a-z]\[[a-z]\][a-z]/i, f);
    assert.match(read(f), /BANNED_SOURCES/, f);
  }
});

test("12. the test record lists the registered tests with no score, each anchored to its register row", () => {
  const f = parseScorecard(json("app/public/bundles/scorecard.json"));
  assert.deepEqual(JSON.parse(JSON.stringify(buildScorecard())), f);
  const reg = f.registered ?? [];
  assert.deepEqual(reg.map((r) => r.key).sort(), ["E-106", "E-184", "E-186", "E-193"]);
  const register = json(f.sources.register!.path);
  for (const r of reg) {
    assert.equal(at(register, r.status.ptr), r.status.raw, r.key);
    assert.equal(r.status.text, registeredStatus(r.status.raw), r.key);
    assert.equal(at(register, r.registered.ptr), r.registered.raw, r.key);
    assert.equal(at(register, r.status.ptr.replace(/decision$/, "id")), r.key, `${r.key}: the row is its own`);
    for (const s of [r.name, r.reason]) { assert.doesNotMatch(s, /\d/, `${r.key}: a figure in fixed copy`); plain(s, r.key); }
    assert.ok(r.files.length >= 1);
  }
  assert.equal(reg.find((r) => r.key === "E-184")!.status.text, "Retired, never scored");
  assert.throws(() => registeredStatus("keep"));
  assert.match(read("app/src/components/Scorecard.tsx"), /Registered, not yet scored/);
});

test("coordinator additions: bundles name the current freeze; freeze-3 reads as an earlier version; a scored-once tuning case is never a blind test", async () => {
  const rec = json("validation/regeneration_record.json");
  for (const f of ["app/public/bundles/pa/workspace.json", "app/public/bundles/hero.json"]) {
    const b = json(f);
    assert.equal(b.freeze_tag, rec.tag.tag, f);
    assert.doesNotMatch(b.about, /model freeze 3|freeze-3/i, f);
  }
  const { plainCodes } = await import("../../app/lib/plain.ts");
  for (const t of ["freeze-3's rate stays", "beside model-freeze-3", "runs (model freeze 3)"]) {
    const p = plainCodes(t);
    assert.match(p, /third model freeze/, t);
    assert.doesNotMatch(p, /current model/, t);
  }
  const { shownRole, ROLE_LABEL, accuracyFor } = await import("../../app/lib/accuracy.ts");
  assert.equal(shownRole({ role: "tuning", kind: "tuning case, scored once against freeze-5 as pre-registered (not blind evidence)" }), "scored_once");
  assert.equal(shownRole({ role: "tuning", kind: "tuning case" }), "tuning");
  assert.equal(shownRole({ role: "blind", kind: "blind test" }), "blind");
  assert.doesNotMatch(ROLE_LABEL.scored_once, /^blind/);
  const acc = { about: "", decision: "", source: { path: "x", sha256: "", approved: "" }, items: [{ kind: "record", id: "spokane_boca_2022", ptr: "/accuracy_record/rows/17", value: { role: "tuning", kind: "tuning case, scored once against freeze-5 as pre-registered (not blind evidence)", scored_first: 2023, scored_last: 2025, inside_80pct: true, verdict: "FAIL" } }] };
  const a = accuracyFor(acc as never, null);
  assert.equal(a.blind.length, 0, "never in the blind tests");
  assert.equal(a.tests.find((t) => t.id === "spokane_boca_2022")?.role, "scored_once");
  // the Census-basis mark says which model version it was worked out on, from the same record
  const f2 = parseDisplayFigures(json("app/public/bundles/display_figures.json"));
  const m = censusBasis(f2, "PA", "hb2185")!;
  assert.equal(m.earlierMedian, f2.figures.earlier_median_pa_hb2185!.text);
  assert.match(middleBand([1, 2, 3], m).lines.mark, /earlier model version \(whose median was [\d,]+\) and not rerun/);
});
