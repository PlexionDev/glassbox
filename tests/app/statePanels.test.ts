// State panels (D-353; win plan W4, W8): the committed baseline and data panels for Indiana, Kansas, Oklahoma and New
// Hampshire read their runs as stored, agree with the committed answer and district bundles, label each gap, and keep
// on-screen text free of dashes and banned words; the builder's helpers count, cite and classify as documented.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { FULL_DATA_SHARE, RULE, STATES, at, cite, count, countyCoverage, coverageSentence, dataPanel, gazetteerCounties, ofCounties, plain } from "../../app/scripts/build-state-panels.ts";
import { fittedCounties } from "../../app/lib/answers.ts";
import { NOT_AVAILABLE, PANEL_STATES, citeText, filledClass, parseStatePanel, rangeText, rankedCounties, type StatePanelFile } from "../../app/lib/statePanel.ts";
import { loadMaskedStates } from "../../app/scripts/no-inspection-check.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8"));
const panel = (abbr: string) => parseStatePanel(read(`app/public/bundles/${abbr.toLowerCase()}/state_panel.json`)) as StatePanelFile;
// the copy guide's words (CLAUDE.md section 18; the Rules Gate R19 holds the full list)
const BANNED = /engine|predict|algorithm|smart|proprietary|guarantee|magic|black box|ai-powered/i;

test("every panel state is configured, bundled, and not a no-inspection state", () => {
  const cfg = read("app/bundles.config.json") as { states: { abbr: string }[] };
  const index = read("app/public/bundles/index.json") as { states: { abbr: string }[] };
  const masked = new Set(loadMaskedStates(join(ROOT, "validation", "no_inspection.json")).map((m) => m.abbr));
  // D-460 (states lane): the builder covers every configured state but Pennsylvania (its panels are its workspace);
  // PANEL_STATES lists the panels committed so far, all among them.
  assert.deepEqual(STATES.map((s) => s.abbr), cfg.states.map((s) => s.abbr).filter((s) => s !== "PA"));
  for (const s of PANEL_STATES) assert.ok(STATES.some((x) => x.abbr === s), `${s} built by build-state-panels.ts`);
  for (const s of PANEL_STATES) {
    assert.ok(cfg.states.some((x) => x.abbr === s), `${s} in bundles.config.json`);
    assert.ok(index.states.some((x) => x.abbr === s), `${s} in index.json`);
    assert.ok(!masked.has(s), `${s} is masked`);
  }
  // D-284 lifted the rule for Washington, North Carolina and Michigan; Montana stays sealed (D-374) and out of the config.
  assert.ok(!cfg.states.some((x) => x.abbr === "MT"), "MT must stay out (sealed)");
});

test("each panel reads the runs behind its committed answer bundle; the baseline equals the bundle's", () => {
  for (const s of PANEL_STATES) {
    const p = panel(s);
    const a = read(`app/public/bundles/${s.toLowerCase()}/answers.json`);
    assert.equal(p.runs.current!.run_id, a.runs.current.run_id, s);
    assert.equal(p.runs.current!.sha256, a.runs.current.run_json_sha256, s);
    assert.equal(p.runs.current!.model_code_sha256, a.runs.current.model_code_sha256, s);
    const c = a.context.baseline_five_year;
    assert.deepEqual(p.baseline.state.five_year.q, [c.p10, c.p50, c.p90], s);
    assert.equal(p.baseline.state.by_year.length, p.baseline.years.length);
    // the district panel covers the district bundle's districts
    const d = read(`app/public/bundles/${s.toLowerCase()}/districts/draws.json`);
    assert.deepEqual(p.baseline.districts.house.map((x) => x.district).sort(), Object.keys(d.districts.house).sort(), `${s} house`);
    assert.deepEqual(p.baseline.districts.senate.map((x) => x.district).sort(), Object.keys(d.districts.senate).sort(), `${s} senate`);
    for (const x of [p.baseline.state, ...p.baseline.counties, ...p.baseline.districts.house, ...p.baseline.districts.senate])
      for (const c2 of [x.five_year, ...x.by_year]) assert.ok(c2.q[0] <= c2.q[1] && c2.q[1] <= c2.q[2], `${s} ${c2.ptr}`);
  }
});

// D-363: Indiana's parcel rows were removed (its host refuses the source guard and no same-publisher copy passes it),
// so under the same rule it is thin data now, like Kansas, Oklahoma and New Hampshire.
test("data mode follows the stated rule: Indiana, Kansas, Oklahoma and New Hampshire thin (Indiana since D-363)", () => {
  const want: Record<string, string> = { IN: "thin", KS: "thin", OK: "thin", NH: "thin" };
  for (const s of PANEL_STATES) {
    const p = panel(s);
    assert.equal(p.data_mode.rule, RULE);
    const m = p.data_mode.measured_lots;
    assert.equal(p.data_mode.mode, m.n >= FULL_DATA_SHARE * m.of ? "full" : "thin");
    assert.equal(p.data_mode.mode, want[s], s);
  }
});

test("every data panel row says what is available, used, missing and how it was filled, with a known label", () => {
  for (const s of PANEL_STATES) {
    const p = panel(s);
    assert.ok(p.data_panel.length >= 10);
    for (const r of p.data_panel) {
      for (const k of ["input", "available", "used", "missing", "how"] as const) assert.ok(r[k].length > 0, `${s} ${r.id} ${k}`);
      for (const f of r.filled.split(", ")) assert.ok(["measured", "borrowed", "assumed", "not filled"].includes(f), `${s} ${r.id}: ${r.filled}`);
    }
    const ids = p.data_panel.map((r) => r.id);
    for (const id of ["permits", "eligible_lots", "zoning", "fees", "adu_uptake", "laws", "state_sources"]) assert.ok(ids.includes(id), `${s} ${id}`);
  }
  assert.match(panel("KS").data_panel.find((r) => r.id === "zoning")!.filled, /assumed/);
  assert.match(panel("NH").data_panel.find((r) => r.id === "zoning")!.filled, /borrowed/);
  assert.match(panel("IN").data_panel.find((r) => r.id === "eligible_lots")!.filled, /borrowed/);  // D-363: no measured lots left
});

test("laws: Kansas SB 418 and HB 2088 (D-375) as their own lines, never added to the path; states without a law say not available", () => {
  const ks = panel("KS");
  assert.equal(ks.laws.length, 4);
  for (const l of ks.laws) { assert.equal(l.effect?.run, "law"); assert.match(l.in_trend, /never added to the path/); }
  assert.ok(ks.runs.law, "the law run is recorded");
  assert.match(String(ks.runs.law.command), /--approval-clock ks_sb418_hb2088/);
  // The clocks line names both acts; HB 2088 alone (prior law) and SB 418's increment over it are parts, each at most the line.
  const both = ks.laws[1]!, hb = ks.laws[2]!, inc = ks.laws[3]!;
  assert.match(both.law, /HB 2088 .* and SB 418/);
  assert.match(both.in_trend, /HB 2088/); assert.match(both.in_trend, /SB 418/); assert.match(both.in_trend, /date not retrieved/);
  assert.match(hb.law, /^HB 2088 \(2025-2026 Legislature/);
  assert.equal(hb.effect!.ptr, "/approval_clock_scenario/prior_law_alone/five_year_total");
  assert.equal(inc.effect!.ptr, "/approval_clock_scenario/increment_over_prior_law/five_year_total");
  assert.ok(hb.effect!.q[1] <= both.effect!.q[1] && inc.effect!.q[1] <= both.effect!.q[1] && inc.effect!.q[0] >= 0);
  // Both acts' citations and status on the line that runs them together; the increment line has its own label.
  assert.match(both.citation, /HB 2088: .*; SB 418: /); assert.match(both.status, /HB 2088: enacted.*; SB 418: enacted/);
  assert.equal(inc.effect_label, "Added homes over HB 2088 alone (five years, typical economy)");
  assert.match(inc.in_trend, /SB 418/); assert.match(inc.in_trend, /HB 2088/);
  for (const s of ["IN", "OK"]) { assert.equal(panel(s).laws.length, 0); assert.match(panel(s).laws_note, /so no law line is shown/); }
  const nh = panel("NH");
  assert.ok(nh.laws.some((l) => l.effect === null && /no effect figure is shown/.test(l.in_trend)), "a register law with no stored run says it shows no effect figure");
});

test("on-screen text has no dashes and no banned words", () => {
  for (const s of PANEL_STATES) {
    const p = panel(s);
    const text = [p.data_mode.label, p.data_mode.confidence, p.baseline.note, p.laws_note, p.ranges_note,
      ...p.laws.flatMap((l) => [l.law, l.citation, l.status, l.clause ?? "", l.effect_label, l.in_trend]),
      ...p.data_panel.flatMap((r) => [r.input, r.available, r.used, r.missing, r.how, r.filled])].join(" ");
    assert.doesNotMatch(text, /[–—]/, s);
    assert.doesNotMatch(text, BANNED, s);
    assert.doesNotMatch(readFileSync(join(ROOT, `app/public/bundles/${s.toLowerCase()}/state_panel.json`), "utf8"), /[–—]/, `${s} file`);
  }
});

test("helpers: cite, count, plain and the screen formatters", () => {
  const run = { baseline: { five_year_total: { p10: 1, p50: 2, p90: 3 } }, rows: [{ b: "x" }, { b: "y" }, { b: "x" }] };
  assert.deepEqual(cite(run, "r", "/baseline/five_year_total"), { run: "r", ptr: "/baseline/five_year_total", q: [1, 2, 3] });
  assert.throws(() => cite({ a: { p10: 3, p50: 2, p90: 1 } }, "r", "/a"), /ordered/);
  assert.throws(() => at(run, "/nope"), /not found/);
  assert.deepEqual(count(run, "/rows", "b", ["x"]), { n: 2, of: 3, ptr: "/rows", field: "b", values: ["x"] });
  assert.equal(plain("2000–2025 and a — b"), "2000 to 2025 and a, b");
  assert.equal(rangeText(null), NOT_AVAILABLE);
  assert.equal(rangeText({ run: "r", ptr: "/x", q: [1000, 2000, 3000] }), "2,000 homes (80% range 1,000 to 3,000)");
  assert.equal(filledClass("not filled"), "not-filled");
  const p = panel("KS");
  assert.match(citeText(p, p.baseline.state.five_year), /^run [0-9a-f]{12} \(outputs\/app-runs\/ks-current\/run_20\.json\), \/baseline\/five_year_total$/);
  const r = rankedCounties(p);
  for (let i = 1; i < r.length; i++) assert.ok(r[i - 1]!.five_year.q[1] >= r[i]!.five_year.q[1]);
  assert.throws(() => parseStatePanel({ schema_version: "1.0" }), /not a state panel/);
});

test("data panel rows from a synthetic thin run: borrowed lots, assumed zoning, a gap year not filled", () => {
  const run = {
    baseline: { counties: [{}, {}] }, excluded_counties: [{ name: "Gap County" }],
    eligible_lots: { counties: [{ basis: "national estimate", lot_room_basis: "model (density, housing age)" }, { basis: "national estimate", lot_room_basis: "model (density, housing age)" }] },
    zoning_single_family_only_share: { counties: [{ basis: "no sibling zoning data for this state" }, { basis: "no sibling zoning data for this state" }] },
    not_estimated_outputs: [{ output: "fee_companion_documented_fees" }], demand_absorption: { counties: [{}, {}] }, value_gap: { counties: [{}, {}] }, scenarios: [],
    assumptions: [{ id: "parking_spaces_required_per_unit" }],
  };
  const rows = dataPanel(run, { abbr: "ZZ", fips: "99", name: "Test", lawRuns: [] }, { overall_tier: "T4", parcels_tier: "T4", zoning_tier: "T4", land_use_tier: "T4", transit_gtfs: "national only" }, [], []);
  const by = (id: string) => rows.find((r) => r.id === id)!;
  assert.equal(by("eligible_lots").filled, "borrowed");
  assert.equal(by("zoning").filled, "assumed");
  assert.equal(by("permits").filled, "not filled");
  assert.match(by("permits").missing, /Gap County/);
  assert.equal(by("laws").filled, "not filled");
  assert.equal(by("state_sources").filled, "not filled");
});

// D-432: a county count on screen says what it counts. The model fits the counties with a full permit history; the state
// may have more (Kansas 105, the model fits 102), and the rest are named with the reason.
test("county counts say they count the counties the model fits, with the state's own total from the Gazetteer", () => {
  const want: Record<string, { state: number; fitted: number; names: string[] }> = {
    KS: { state: 105, fitted: 102, names: ["Hodgeman County", "Elk County", "Sheridan County"] },
    OK: { state: 77, fitted: 74, names: ["Dewey County", "Harmon County", "Jefferson County"] },
    IN: { state: 92, fitted: 91, names: ["Greene County"] },
    NH: { state: 10, fitted: 10, names: [] },
  };
  for (const s of PANEL_STATES) {
    const p = panel(s);
    const w = want[s]!;
    const cc = p.data_mode.counties;
    assert.equal(cc.state, w.state, s);
    assert.equal(cc.fitted, w.fitted, s);
    assert.equal(cc.fitted, p.baseline.counties.length, `${s}: fitted = the baseline's counties`);
    assert.equal(p.data_mode.measured_lots.of, cc.fitted, `${s}: the measured-lots count is out of the fitted counties`);
    assert.deepEqual([...cc.missing_year, ...cc.no_permit_rows].sort(), [...w.names].sort(), s);
    const t = p.data_mode.counted;
    if (cc.fitted < cc.state) {
      assert.ok(t.startsWith(`${p.data_mode.measured_lots.n} of the ${cc.fitted} counties the model fits have eligible lots measured`), `${s}: ${t}`);
      assert.match(t, new RegExp(`${p.state} has ${cc.state} counties`), s);
      for (const n of w.names) assert.ok(t.includes(n), `${s}: ${n} named`);
    } else {
      assert.ok(t.startsWith(`${p.data_mode.measured_lots.n} of ${p.state}'s ${cc.state} counties have`), `${s}: ${t}`);
    }
    for (const r of p.data_panel) assert.doesNotMatch(r.used, /\b\d+ of \d+ counties\b/, `${s} ${r.id}: a bare "n of m counties"`);
    assert.doesNotMatch(t, /[\u2013\u2014]/);
  }
  const ks = panel("KS");
  assert.match(ks.data_panel.find((r) => r.id === "permits")!.missing, /Elk County and Sheridan County have no rows in the Census county permit files/);
  assert.match(ks.data_panel.find((r) => r.id === "permits")!.used, /^Fitted for 102 of Kansas's 105 counties\.$/);
});

test("county coverage helpers: Gazetteer rows, fitted and left-out counties, and the sentence", () => {
  const gaz = "USPS\tGEOID\tANSICODE\tNAME\n" + ["99001\tA County", "99003\tB County", "99005\tC County", "98001\tOther"].map((r) => `ZZ\t${r.split("\t")[0]}\t0\t${r.split("\t")[1]}  `).join("\n");
  const all = gazetteerCounties("99", gaz);
  assert.deepEqual(all.map((c) => c.name), ["A County", "B County", "C County"]);
  const run = { baseline: { counties: [{ geoid: "99001" }] }, excluded_counties: [{ geoid: "99003", name: "B County" }] };
  const cc = countyCoverage(run, all);
  assert.deepEqual([cc.state, cc.fitted, cc.missing_year, cc.no_permit_rows], [3, 1, ["B County"], ["C County"]]);
  assert.equal(ofCounties(0, cc, "Test"), "0 of the 1 counties the model fits");
  assert.equal(coverageSentence(cc, "Test"), "Test has 3 counties; 2 are not fitted: B County has a year missing from its permit history in the years the model is fitted to; C County has no rows in the Census county permit files the model reads.");
  const full = countyCoverage({ baseline: { counties: [{ geoid: "99001" }] }, excluded_counties: [] }, all.slice(0, 1));
  assert.equal(ofCounties(0, full, "Test"), "0 of Test's 1 counties");
  assert.equal(coverageSentence(full, "Test"), "The model fits all 1.");
  assert.equal(fittedCounties("eligible-lot counts at high confidence in 0 of 102 counties and at medium in 102"), "eligible-lot counts at high confidence in 0 of the 102 counties the model fits and at medium in 102");
  assert.equal(fittedCounties("in 4 of the 67 counties the model fits"), "in 4 of the 67 counties the model fits");
});
