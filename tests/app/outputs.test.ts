// Phase I outputs (docs/GLASSBOX-DASHBOARD-SPEC.md Section 11; D-352): each of the six outputs generates for the state,
// a county and House and Senate districts; every number is an anchor that reads back from its committed bundle and, for
// the workspace extract, sits in a cite of a recorded published run (R14 ties those cites to the run files); your
// assumptions mark every document and every printed page; the draft bill carries the floor clause and the counsel
// caveat or says why it is coming later; the committed samples are current. Also the Phase I caveat cleanup.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { caveats, caveatSet, MIDDLE_SHORT } from "../../app/lib/results.ts";
import { E191_NOTE } from "../../app/lib/scope.ts";
import { BANNED, checkDoc, docCsvs, docHtml, figuresOf, ptrGet, segsText, type Seg } from "../../app/lib/outputs/doc.ts";
import { chartImage, chartKey, keyLayout, ML, MR, textWidth, wrap, type ChartSpec, type Palette } from "../../app/lib/outputs/chart.ts";
import { answerSegs, billFor, DOC_KINDS, generate, makeCtx, noCodes, type DocKind, type OutView } from "../../app/lib/outputs/generate.ts";
import type { Geo, PolicyId } from "../../app/lib/workspace.ts";
import { bundles, CSS, render, SAMPLES, SAMPLE_BILLS } from "../../app/scripts/build-outputs.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PALETTE = JSON.parse(readFileSync(join(ROOT, "app/src/theme/chart-palette.json"), "utf8")) as Palette;
const KINDS = DOC_KINDS.map((d) => d.id);
const GEOS: Geo[] = [{ kind: "state", id: null }, { kind: "county", id: "42003" }, { kind: "house", id: "012" }, { kind: "senate", id: "037" }];
const build = (geo: Geo, policy: PolicyId, kind: DocKind, user: OutView["user"] = {}) => {
  const c = makeCtx(bundles(geo), { geo, policy, economy: "typical", user });
  return { c, d: generate(c, kind) };
};
const visible = (html: string) => html.replace(/<style>[\s\S]*?<\/style>/, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, " ");

test("every output generates for the state, a county and both kinds of district, and passes the number check", () => {
  for (const geo of GEOS) for (const policy of ["hb2186", "hb2185"] as PolicyId[]) for (const kind of KINDS) {
    const { c, d } = build(geo, policy, kind);
    assert.deepEqual(checkDoc(d, c.r, { yours: false }), [], `${kind} ${geo.kind} ${policy}`);
    assert.ok(figuresOf(d).length > 0, `${kind} ${geo.kind}: has figures`);
    const text = visible(docHtml(d, CSS));
    assert.doesNotMatch(text, /[–—]/, `${kind}: no dashes`);
    for (const w of BANNED) assert.doesNotMatch(text, w, `${kind} ${geo.kind}: banned word`);
    assert.match(text, /does not recommend a vote/);
  }
});

test("every number traces to its run: workspace anchors sit in a cite of a recorded published run, others read back from their file", () => {
  const ws = bundles(GEOS[0]!).ws as unknown as { runs: Record<string, { run_id: string }> };
  for (const geo of GEOS) for (const kind of ["report", "paper"] as DocKind[]) {
    const { c, d } = build(geo, "hb2185", kind);
    let traced = 0;
    for (const n of figuresOf(d)) {
      assert.ok(c.paths[n.src], `${n.src} has a file`);
      const v = c.r.get(n.src, n.ptr);
      assert.notEqual(v, undefined);
      const m = /^(.*)\/q\/\d+(?:\/\d+)?$/.exec(n.ptr);
      if (n.src === "ws" && m) {
        const cite = ptrGet(c.r.docs.ws, m[1]!) as { run: string; ptr: string };
        assert.ok(cite.run in ws.runs && typeof cite.ptr === "string", `${n.ptr}: a cite of a recorded run`);
        traced++;
      }
    }
    assert.ok(traced > 10, `${kind} ${geo.kind}: figures traced to runs (${traced})`);
  }
  // the reproduce block names the run ID, its checksum and its command
  const { d } = build(GEOS[2]!, "hb2185", "report");
  const html = docHtml(d, CSS);
  assert.ok(html.includes(ws.runs.hb2185!.run_id) && html.includes("node cli/run.ts --state 42"));
});

test("your assumptions: every document says so at the top and on every printed page; figures are the lever runs' or a marked straight line", () => {
  for (const [policy, user, kindWanted] of [["hb2185", { reach_population: "statewide", homes_per_lot: 3 }, "exact"], ["fees", { fee_cut: 0.3 }, "approximate"]] as const) {
    for (const kind of KINDS) {
      const { c, d } = build(GEOS[1]!, policy, kind, user);
      assert.equal(c.resolved.kind, kindWanted);
      assert.deepEqual(checkDoc(d, c.r, { yours: true }), [], `${policy} ${kind}`);
      const html = docHtml(d, CSS);
      assert.match(html, /class="yours-banner"/);
      assert.match(html, /class="yours-run"/, "repeated on every printed page");
      assert.match(html, /<thead><tr><td class="yours-run"/, "a repeated table header row: on every printed page");
      assert.match(CSS, /table\.yours-wrap > thead \{ display: table-header-group; \}/);
      if (kindWanted === "approximate" && kind === "report") assert.ok(figuresOf(d).some((n) => n.rule === "lerp"));
      if (kindWanted === "exact" && kind === "report") assert.ok(figuresOf(d).some((n) => n.src === "lv"));
    }
  }
  // an official document refuses a banner, and a your-assumptions one without it fails the check
  const { c, d } = build(GEOS[0]!, "hb2185", "memo", { homes_per_lot: 3 });
  assert.ok(checkDoc({ ...d, banner: null }, c.r, { yours: true }).some((p) => /no banner/.test(p)));
});

test("the number check catches a changed figure, a bare digit and a dash", () => {
  const { c, d } = build(GEOS[0]!, "hb2186", "memo");
  const n = figuresOf(d)[0]!;
  const bad = structuredClone(d);
  const m = figuresOf(bad)[0]!;
  m.text = m.text === "1" ? "2" : "1";
  assert.ok(checkDoc(bad, c.r, { yours: false }).some((p) => p.includes(n.ptr)));
  assert.ok(checkDoc({ ...d, blocks: [...d.blocks, { b: "p", segs: ["about 500 homes"] }] }, c.r, { yours: false }).some((p) => /digit outside/.test(p)));
  assert.ok(checkDoc({ ...d, blocks: [...d.blocks, { b: "p", segs: ["a – b"] }] }, c.r, { yours: false }).some((p) => /dash/.test(p)));
});

test("draft legislation: the starter bill with the floor clause and the counsel caveat, or coming later with the reason", () => {
  assert.equal(billFor("sb1346", {}).ok, true);
  const hb2186 = billFor("hb2186", {});
  assert.ok(!hb2186.ok && /Philadelphia and Pittsburgh/.test(hb2186.why));
  assert.equal(billFor("hb2186", { adu_reach: "excluded", adu_clock: "on" }).ok, true);
  assert.ok(!billFor("hb2185", { homes_per_lot: 5 }).ok);
  assert.ok(!billFor("middle", {}).ok, "the benchmark's six homes per lot is not a template");
  assert.ok(!billFor("tod", {}).ok);
  // D-428: HB 2185's own setting carries its population tiers (one draft, the official run); a statewide reach gives the
  // statewide drafts at two to four homes, with and without parking minimums
  assert.equal(billFor("hb2185", {}).ok, true);
  assert.ok(!billFor("hb2185", { homes_per_lot: 3 }).ok, "the tiered draft is written at the bill's own settings only");
  for (const u of [2, 3, 4]) for (const park of ["none", "required"] as const) {
    const pick = billFor("hb2185", { homes_per_lot: u, mm_parking: park, reach_population: "statewide" });
    assert.ok(pick.ok);
    const { d } = build(GEOS[0]!, "hb2185", "bill", { homes_per_lot: u, mm_parking: park, reach_population: "statewide" });
    const html = docHtml(d, CSS);
    assert.match(html, /Floor clause\. /);
    assert.match(html, /legislative counsel/);
    assert.match(html, /void to the extent of the conflict/);
  }
  const later = docHtml(build(GEOS[2]!, "hb2186", "bill").d, CSS);
  // coordinator ruling: the draft legislation says plainly why no starter text is written, never "coming later"
  assert.match(later, /No starter text for these settings/);
  assert.match(later, /zone under their own city-class statutes, not the Municipalities Planning Code/);
  assert.doesNotMatch(later, /[Cc]oming later|not available yet|[Nn]ot yet/);
  assert.match(docHtml(build(GEOS[1]!, "hb2185", "bill").d, CSS), /the generator writes state bills, which apply in every county/);
});

test("data downloads: every table becomes a CSV with each figure's file and pointer", () => {
  for (const kind of KINDS) {
    const { d } = build(GEOS[2]!, "hb2185", kind);
    const csvs = docCsvs(d);
    for (const f of csvs) {
      const lines = f.csv.trim().split("\n");
      assert.match(lines[0]!, /,sources$/);
      const anchored = lines.slice(1).some((l) => /app\/public\/bundles\/|knowledge\//.test(l));
      assert.ok(anchored || !/\d/.test(lines.slice(1).map((l) => l.replace(/,[^,]*$/, "")).join("")), `${kind} ${f.name}: digits without sources`);
    }
  }
  assert.ok(docCsvs(build(GEOS[0]!, "hb2186", "data").d).length >= 4);
});

test("the committed samples (docs/generated/outputs) are what the generators write", () => {
  for (const s of SAMPLES) for (const b of SAMPLE_BILLS) for (const k of KINDS) {
    const p = join(ROOT, "docs/generated/outputs", `pa-${b}-${s.slug}`, `${k}.html`);
    assert.equal(readFileSync(p, "utf8"), render({ geo: s.geo, policy: b, economy: "typical", user: {} }, k).html, `${p}: rerun node app/scripts/build-outputs.ts --sample`);
  }
});

test("caveat cleanup: one short line beside the answer and under the map, every caveat one click away", () => {
  const pa = parseAnswers(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/answers.json"), "utf8")));
  const hb2185 = pa.choices.find((c) => c.id === "hb2185")!;
  const set = caveatSet(hb2185, "downturn", [E191_NOTE])!;
  assert.equal(set.short, MIDDLE_SHORT);
  assert.doesNotMatch(set.short, /\d/);
  assert.deepEqual(set.full, caveats(hb2185, "downturn", [E191_NOTE]));
  assert.ok(set.full.length >= 5, "likely high, sensitivity, alternative, reach, stress label and the refit note all kept");
  assert.equal(caveatSet(pa.choices.find((c) => c.id === "hb2186")!, "typical"), null);
  const ws = readFileSync(join(ROOT, "app/src/components/workspace/Workspace.tsx"), "utf8");
  const scope = readFileSync(join(ROOT, "app/src/components/workspace/ScopePanel.tsx"), "utf8");
  assert.match(ws, /<CaveatLine set=\{caveatsHere\} where="answer" \/>/);
  assert.match(scope, /<CaveatLine set=\{caveats\} where="map" \/>/);
  assert.doesNotMatch(ws + scope, /\.map\(\(\w\) => <p key=\{\w\} className="ws-caveat">/);
});

// ---------------------------------------------------------------- D-361: charts, the bill pair, district scope, the draft's reach

test("document charts carry a scale, years, a unit and a key, every figure an anchor, and the SVG itself no text", () => {
  for (const geo of GEOS) for (const policy of ["hb2186", "hb2185"] as PolicyId[]) for (const kind of ["report", "summary", "paper"] as DocKind[]) {
    const { d } = build(geo, policy, kind);
    const ch = d.blocks.find((b) => b.b === "chart") as Extract<(typeof d.blocks)[number], { b: "chart" }>;
    assert.ok(ch, `${kind} ${geo.kind}: chart`);
    assert.doesNotMatch(ch.svg, /<text/, "the SVG has no text: labels are anchored HTML");
    const ys = (ch.over ?? []).filter((l) => l.cls === "y"), xs = (ch.over ?? []).filter((l) => l.cls === "x");
    assert.ok(ys.length >= 1 && ys.every((l) => l.segs.length === 1 && typeof l.segs[0] !== "string"), "scale labels are anchored figures");
    assert.equal(xs.length, 4, "first and last counted year, first and last modelled year");
    for (const l of xs) assert.ok(typeof l.segs[0] !== "string" && l.segs[0]!.t === "n" && l.segs[0]!.rule === "exact");
    assert.match(segsText(ch.note ?? []), /homes permitted a year/);
    const key = (ch.key ?? []).map((k) => segsText(k.segs));
    assert.deepEqual(key.slice(0, 3), ["Single-family, permits counted", "Two to four units, permits counted", "Five or more units, permits counted"]);
    assert.ok(key.includes("If nothing changes, median") && key.includes("If nothing changes, range"));
    assert.ok(key.some((k) => /, median$/.test(k) && /^With /.test(k)) && key.some((k) => /^With .*, range$/.test(k)), "the policy's line and band are in the key");
    for (const l of ch.over ?? []) assert.ok((l.left ?? 0) >= 0 && (l.left ?? 0) <= 100 && (l.right ?? 0) >= 0 && l.top >= 0 && l.top <= 100, "labels sit on the plot");
  }
  const html = docHtml(build(GEOS[1]!, "hb2185", "report").d, CSS);
  assert.match(html, /<ul class="doc-chart-key">/);
  assert.match(html, /class="doc-chart-label y"[^>]*><span class="n" data-src="(hist|ws)"/);
});

test("the shareable chart image keeps every key entry, the title and the source inside its canvas", () => {
  const W = 720;
  for (const n of [3, 4]) for (const withPolicy of [false, true]) {
    const stacks = Array.from({ length: n }, (_, k) => ({ key: `t${k}`, label: ["Single-family", "Two to four units", "Five or more units", "Manufactured homes"][k]!, values: [10, 20, 30] }));
    const spec: ChartSpec = { years: [2023, 2024, 2025], stacks, path: { years: [2027, 2028], q: [[5, 10, 20], [6, 11, 22]] }, policy: withPolicy ? { years: [2027, 2028], q: [[7, 12, 25], [8, 13, 26]], label: "With HB 2185" } : null };
    const key = chartKey(spec);
    assert.equal(key.length, n + 2 + (withPolicy ? 2 : 0), "every series has a key entry, the two lines included");
    for (const l of keyLayout(key, ML, W - MR)) assert.ok(l.x >= ML && l.x + l.width <= W - MR + 0.01, `${l.label} inside the canvas (${l.x}, ${l.width})`);
    const svg = chartImage(spec, "Allegheny County: homes permitted each year, and the path ahead with HB 2185, a long title that has to wrap onto a second line", "Glassbox. Census Building Permits Survey; published Glassbox runs (see the report's sources).", PALETTE);
    const vb = /viewBox="0 (-?\d+) (\d+) (\d+)"/.exec(svg)!;
    const [top, , h] = [Number(vb[1]), Number(vb[2]), Number(vb[3])];
    for (const m of svg.matchAll(/<(?:text|rect)[^>]* x="([\d.]+)" y="(-?[\d.]+)"/g)) {
      assert.ok(Number(m[1]) >= 0 && Number(m[1]) < W, `x ${m[1]}`);
      assert.ok(Number(m[2]) >= top && Number(m[2]) <= top + h, `y ${m[2]} in ${top}..${top + h}`);
    }
    for (const k of key) assert.ok(svg.includes(`>${k.label.replace(/&/g, "&amp;")}<`), `${k.label} is drawn`);
  }
  for (const t of wrap("a long line of words that must wrap onto several lines to fit", 120)) assert.ok(textWidth(t) <= 120 || !t.includes(" "));
});

test("HB 2186 and SB 1346 documents carry the other chamber's bill; district documents the paired difference", () => {
  // The briefing memo points to the district report for it (D-371).
  for (const geo of GEOS) assert.match(visible(docHtml(build(geo, "hb2186", "memo").d, CSS)), /District report: [^)]*\): the other chamber's bill side by side/);
  for (const kind of ["report", "summary"] as DocKind[]) {
    for (const geo of GEOS) {
      const t = visible(docHtml(build(geo, "hb2186", kind).d, CSS));
      assert.match(t, /Compared with the other chamber's bill/, `${kind} ${geo.kind}`);
      assert.match(t, /SB 1346/);
      if (geo.kind === "house" || geo.kind === "senate") assert.match(t, /Paired difference in this district/);
      else assert.match(t, /stored by district only/);
    }
    assert.doesNotMatch(visible(docHtml(build(GEOS[2]!, "hb2185", kind).d, CSS)), /Compared with the other chamber's bill/);
  }
  const { c, d } = build({ kind: "senate", id: "037" }, "sb1346", "report");
  assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
  const n = figuresOf(d).filter((x) => x.src === "pair");
  assert.deepEqual(n.map((x) => x.ptr), ["/differences/hb2186_minus_sb1346/senate/037/p50", "/differences/hb2186_minus_sb1346/senate/037/p10", "/differences/hb2186_minus_sb1346/senate/037/p90"]);
  assert.match(visible(docHtml(d, CSS)), /HB 2186/);
});

test("district documents say plainly what is and is not available at district level", () => {
  for (const geo of [GEOS[2]!, GEOS[3]!]) {
    const t = visible(docHtml(build(geo, "hb2185", "report").d, CSS));
    assert.match(t, /What a district document has, and what it does not/);
    assert.match(t, /Available for this district:/); assert.match(t, /Counted for the state or the county, not for a district: the split of added homes by building type/);
    assert.match(t, /Public budgets for a district are shared from the county by the district's share of added homes/);
    assert.match(visible(docHtml(build(geo, "hb2185", "memo").d, CSS)), /what a district document has and does not have/);
  }
  assert.doesNotMatch(visible(docHtml(build(GEOS[1]!, "hb2185", "report").d, CSS)), /What a district document has/);
  assert.doesNotMatch(visible(docHtml(build(GEOS[1]!, "hb2185", "memo").d, CSS)), /what a district document has/);
});

test("draft legislation: the scans' snapshot extract is stated, each check's detail is shown, and the reach gap is bounded from stored runs", () => {
  const bills = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/bills.json"), "utf8"));
  assert.ok(bills.mpc_snapshot.count >= 1 && bills.mpc_snapshot.sections.length === bills.mpc_snapshot.count);
  for (const v of Object.values(bills.variants) as { checks: { check: string; note: string | null; scope: string | null }[] }[]) {
    assert.ok(v.checks.every((x) => typeof x.note === "string" && x.note.length > 0));
    assert.equal(v.checks.find((x) => x.check === "act-wide use of newly defined terms")!.scope, "snapshot extract");
  }
  const state = visible(docHtml(build(GEOS[0]!, "hb2185", "bill").d, CSS));
  assert.match(state, /holds five of its sections \(sections 107, 503, 508, 603 and 604\)/);
  assert.match(state, /the snapshot's extract of the act only/);
  assert.match(state, /Philadelphia County \(all of it the city of Philadelphia\) adds/);
  assert.match(state, /by at least the Philadelphia County homes and by at most those and Allegheny County's together/);
  assert.match(visible(docHtml(build(GEOS[1]!, "hb2185", "bill").d, CSS)), /the stored figure is an upper bound/);
  assert.match(visible(docHtml(build({ kind: "county", id: "42101" }, "hb2185", "bill").d, CSS)), /its own effect here is none/);
  assert.match(visible(docHtml(build({ kind: "county", id: "42001" }, "hb2185", "bill").d, CSS)), /this draft's effect here is the stored figure above/);
  assert.match(visible(docHtml(build(GEOS[2]!, "hb2185", "bill").d, CSS)), /this draft's effect here is the stored figure above/);
  assert.match(visible(docHtml(build(GEOS[3]!, "hb2185", "bill").d, CSS)), /is likely lower than the stored figure above/);
});

test("HB 2186 and SB 1346 documents carry the stored reach notes; SB 1346 places it leaves out read uncertain reach, not 0 homes", () => {
  for (const policy of ["hb2186", "sb1346"] as PolicyId[]) for (const kind of ["memo", "summary", "report"] as DocKind[]) for (const geo of GEOS) {
    const t = visible(docHtml(build(geo, policy, kind).d, CSS));
    assert.match(t, /Reach in Philadelphia and Pittsburgh is a question for counsel/, `${policy} ${kind} ${geo.kind}`);
  }
  for (const geo of [{ kind: "house", id: "180" }, { kind: "county", id: "42101" }] as Geo[]) for (const kind of ["memo", "summary", "report"] as DocKind[]) {
    const { c, d } = build(geo, "sb1346", kind);
    assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
    const t = visible(docHtml(d, CSS));
    assert.match(t, /uncertain reach/, `${kind} ${geo.kind}`);
    assert.doesNotMatch(t, /adds no homes there|about\s+0\s+homes/);
  }
});

const flatText = (html: string) => html.replace(/<style>[\s\S]*?<\/style>/, "").replace(/<head>[\s\S]*?<\/head>/, "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ");

test("the briefing memo keeps the answer, baseline, leans, limits and runs, and every part it moves is in the district report it names (D-371)", () => {
  for (const geo of GEOS) for (const policy of ["hb2186", "hb2185", "sb1346", "middle"] as PolicyId[]) {
    const memo = build(geo, policy, "memo");
    const report = build(geo, policy, "report");
    assert.deepEqual(checkDoc(memo.d, memo.c.r, { yours: false }), []);
    const m = flatText(docHtml(memo.d, CSS));
    const r = flatText(docHtml(report.d, CSS));
    const tag = `${policy} ${geo.kind}`;
    const mm = memo.c.choice?.mechanism === "missing_middle";
    // kept: the answer with its range, the current-law baseline, the short caveat, the policy's own limits, the runs
    const answer = segsText(answerSegs(memo.c));
    const paras = (d: typeof memo.d) => d.blocks.filter((b): b is { b: "p"; segs: Seg[] } => b.b === "p").map((b) => segsText(b.segs));
    assert.ok(paras(memo.d).includes(answer) && paras(report.d).includes(answer), `${tag}: the memo's answer, as in the report`);
    assert.match(m, /If nothing changes \(current law\): .* homes \(range .* to .*\) over five years/, tag);
    assert.match(m, /Homes are Census building permits/, tag);
    const set = caveatSet(memo.c.choice, "typical", mm ? [E191_NOTE] : []);
    if (set) assert.ok(m.includes(set.short.replace(/\s+/g, " ")), `${tag}: short caveat`);
    assert.match(docHtml(memo.d, CSS), /<section class="doc-methods"><h2>Questions staff may hear<\/h2>[\s\S]*?<h2>Sources<\/h2>[\s\S]*?<\/section>/, tag);
    // The Senate memo explains the Pennsylvania provision. The district report
    // must retain every original limit, including the full multi-state study.
    for (const lim of memo.c.choice?.limits ?? []) {
      const quote = noCodes(lim).replace(/\s+/g, " ");
      assert.ok(r.includes(quote), `${tag}: full limit in report`);
      if (policy === "sb1346" && /^(Bill overlay not applied to |Not modeled: entitlement)/.test(lim)) continue;
      assert.ok(m.includes(quote), `${tag}: limit kept`);
    }
    if (policy === "sb1346") {
      assert.match(m, /Only detached ADUs receive the modeled timing effect/);
      assert.match(m, /zoning and subdivision delays/);
      assert.match(m, /estimates for transit areas, development costs or office conversions/);
      assert.doesNotMatch(m, /tod_benchmark|value_gap|office_conversion_scenario|vg_approval_months_sf|KS SB|GA SB|WY's/);
    }
    if (policy === "hb2186" || policy === "sb1346") {
      for (const text of [m,r]) assert.match(text, /Its total is a broader measure/);
    }
    const runs = Object.keys(memo.c.b.ws.runs).filter((k) => k === "current" || k === memo.c.choice?.run);
    assert.ok(runs.length >= (memo.c.choice && memo.c.choice.run !== "current" ? 2 : 1), `${tag}: runs to check`);
    for (const k of runs) assert.ok(m.includes(memo.c.b.ws.runs[k]!.run_id), `${tag}: run ${k}`);
    // missing middle keeps the caveats that size its upward lean (D-287 sensitivity, Portland, held estimate, reach share)
    const caveatList = (d: typeof memo.d) => {
      const i = d.blocks.findIndex((b) => b.b === "h" && segsText(b.segs) === "Caveats in full");
      const l = i >= 0 ? d.blocks[i + 1] : undefined;
      return l && l.b === "list" ? l.items.map((x) => segsText(x)) : [];
    };
    if (mm) {
      const full = caveatList(report.d);
      assert.ok(full.length >= 4, `${tag}: report caveats`);
      for (const k of ["headline_caution", "sensitivity_note", "alternative_estimate", "reach_note"] as const) if (memo.c.choice![k]) assert.ok(full.some((x) => x.includes(segsText([memo.c.r.q("ans", `/choices/${memo.c.ci}/${k}`)]))), `${tag}: ${k}`);
      // D-428: the memo keeps one statewide missing-middle figure (the current run's): the readings that state other
      // statewide figures (sensitivity note, held alternative) are in the report, and the memo says so
      const kept = full.filter((x) => !["sensitivity_note", "alternative_estimate"].some((k) => memo.c.choice![k as "sensitivity_note"] && x === segsText([memo.c.r.q("ans", `/choices/${memo.c.ci}/${k}`)])));
      const memoList = caveatList(memo.d);
      assert.deepEqual(memoList.filter((x) => !/^Other readings of the missing-middle rate/.test(x)), kept, `${tag}: the memo's caveats are the report's less the other readings`);
      if (memo.c.choice!.sensitivity_note || memo.c.choice!.alternative_estimate) assert.ok(memoList.some((x) => /^Other readings of the missing-middle rate, and what they would give, are in the district report/.test(x)), `${tag}: pointer to the other readings`);
    } else assert.doesNotMatch(m, /Caveats in full/, tag);
    // the pointer names the report, which carries each moved part
    const name = segsText(report.d.title);
    assert.ok(m.includes(`(${name}):`), `${tag}: pointer names ${name}`);
    assert.doesNotMatch(m, /Public budgets|From unlocked to likely permitted|From homes allowed to homes likely permitted|How the numbers were made/, tag);
    if (memo.c.district) assert.match(m, /public budgets \(county documents\)/, tag);
    // D-395: with the funnel bundles in the build, the report carries the freeze-5 funnel section
    for (const h of ["Public budgets", "From homes allowed to homes likely permitted", "Limits", "Main drivers", "How the numbers were made"]) assert.ok(r.includes(h), `${tag}: report has ${h}`);
    if (/the caveats in full/.test(m)) assert.ok(r.includes("Caveats in full"), tag);
    if (/other chamber's bill/.test(m)) assert.ok(r.includes("Compared with the other chamber's bill"), tag);
    if (/what a district document has/.test(m)) assert.ok(r.includes("What a district document has"), tag);
    for (const s of ["multiplier effects", "never added across levels", "not tested intervals"]) if (!/not available for districts/.test(r)) assert.ok(r.toLowerCase().includes(s), `${tag}: report fiscal ${s}`);
  }
});

test("the HB 2185 memo points to the Census-basis sensitivity, which the district report states (D-371 review; D-428)", () => {
  for (const geo of GEOS) {
    const { d } = build(geo, "hb2185", "memo");
    const m = flatText(docHtml(d, CSS));
    assert.match(m, /Other readings of the missing-middle rate, and what they would give, are in the district report/, geo.kind);
    const { c, d: r } = build(geo, "hb2185", "report");
    assert.match(flatText(docHtml(r, CSS)), /Sensitivity: blind tests/, geo.kind);
    assert.ok(r.blocks.some((b) => b.b === "list" && b.items.some((x) => segsText(x).includes(segsText([c.r.q("ans", `/choices/${c.ci}/sensitivity_note`)])))), geo.kind);
  }
});

// The printed memo's two-page limit is checked by R16 on the PDFs (make briefs-pdf; D-371). CI does not print, and no
// reliable text-length proxy exists: on 2026-11-10, 88 memos (11 policies x 8 places) printed at one or two pages with
// at most 5,721 characters by this measure (SB 1346, page two nearly full), while a pre-cut memo with 5,752 printed at
// three (tables and lists fill a page differently from prose). So this is a tripwire at the measured maximum, not a
// proof: a memo that grows past it must be reprinted and its pages counted before the budget is raised.
// D-428: the memo's bill status line and labelled answer range added text; the five longest memos (SB 1346 in four
// districts and Philadelphia County, up to 5,768 characters) were printed on 2026-11-17 and each is two pages.
// D-480: the three known-facts lines with the measured back-test hit rates added text; all 88 memos were regenerated and
// the twelve longest (SB 1346 statewide at 5,948 characters, its districts and counties, HB 2185 and HB 2186 statewide)
// were printed with the local Chromium on 2026-12-10 (pipeline/briefs print_pdf): each is two pages.
// D-560 (f7/audit): the card's status, label and track-record lines open every memo; the twenty-one longest (SB 1346,
// HB 2186 and HB 2185 statewide, in four districts and two counties; SB 1346 statewide at 6,278 characters) were printed
// with the local Chromium on 2026-12-19 (pipeline/briefs print_pdf): each is two pages.
const MEMO_CHAR_BUDGET = 6280;
test("every memo kind stays within the two-page text budget (tripwire for R16, D-371)", () => {
  const geos: Geo[] = [...GEOS, { kind: "county", id: "42101" }, { kind: "county", id: "42001" }, { kind: "house", id: "180" }, { kind: "senate", id: "003" }];
  const pols: PolicyId[] = ["hb2186", "sb1346", "hb2185", "hb2155", "adu", "middle", "parking", "tod", "fees", "fees_documented", "current"];
  for (const geo of geos) for (const policy of pols) {
    const n = flatText(docHtml(build(geo, policy, "memo").d, CSS)).length;
    assert.ok(n <= MEMO_CHAR_BUDGET, `${policy} ${geo.kind} ${geo.id ?? ""}: ${n} characters`);
  }
});

test("documents are always light (D-454): no dark colour scheme in the stylesheet or the committed samples", () => {
  const css = readFileSync(join(ROOT, "app", "src", "theme", "outputs-doc.css"), "utf8");
  assert.match(css, /color-scheme: light;/);
  assert.doesNotMatch(css, /prefers-color-scheme|data-theme/);
  const dir = join(ROOT, "docs", "generated", "outputs");
  const samples = readdirSync(dir).flatMap((d) => readdirSync(join(dir, d)).filter((f) => f.endsWith(".html")).map((f) => join(dir, d, f)));
  assert.ok(samples.length >= 18, `samples read: ${samples.length}`);
  for (const f of samples) assert.doesNotMatch(readFileSync(f, "utf8"), /prefers-color-scheme|data-theme="dark"/, f);
});
