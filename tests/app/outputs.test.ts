// Phase I outputs (docs/GLASSBOX-DASHBOARD-SPEC.md Section 11; D-352): each of the six outputs generates for the state,
// a county and House and Senate districts; every number is an anchor that reads back from its committed bundle and, for
// the workspace extract, sits in a cite of a recorded published run (R14 ties those cites to the run files); your
// assumptions mark every document and every printed page; the draft bill carries the floor clause and the counsel
// caveat or says why it is coming later; the committed samples are current. Also the Phase I caveat cleanup.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { caveats, caveatSet, MIDDLE_SHORT } from "../../app/lib/results.ts";
import { E191_NOTE } from "../../app/lib/scope.ts";
import { BANNED, checkDoc, docCsvs, docHtml, figuresOf, ptrGet } from "../../app/lib/outputs/doc.ts";
import { billFor, DOC_KINDS, generate, makeCtx, type DocKind, type OutView } from "../../app/lib/outputs/generate.ts";
import type { Geo, PolicyId } from "../../app/lib/workspace.ts";
import { bundles, CSS, render, SAMPLES, SAMPLE_BILLS } from "../../app/scripts/build-outputs.ts";

const ROOT = join(import.meta.dirname, "..", "..");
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
  for (const [policy, user, kindWanted] of [["hb2185", { homes_per_lot: 3 }, "exact"], ["fees", { fee_cut: 0.3 }, "approximate"]] as const) {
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
  for (const u of [2, 3, 4]) for (const park of ["none", "required"] as const) {
    const pick = billFor("hb2185", { homes_per_lot: u, mm_parking: park });
    assert.ok(pick.ok);
    const { d } = build(GEOS[0]!, "hb2185", "bill", { homes_per_lot: u, mm_parking: park });
    const html = docHtml(d, CSS);
    assert.match(html, /Floor clause\. /);
    assert.match(html, /legislative counsel/);
    assert.match(html, /void to the extent of the conflict/);
  }
  const later = docHtml(build(GEOS[2]!, "hb2186", "bill").d, CSS);
  assert.match(later, /Not available yet/);
  assert.match(later, /Coming later/);
  assert.match(docHtml(build(GEOS[1]!, "hb2185", "bill").d, CSS), /local ordinance form is coming later/);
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
