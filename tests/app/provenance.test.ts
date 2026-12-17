// D-443: one readable sources view for every figure (app/lib/provenance.ts, app/src/components/Provenance.tsx).
// Checks that the provenance bundle is current with its records; that every figure's sources view the app builds
// (each answer bundle's choices, the workspace panels for the state, every county and district under each bill, every
// state on the national map, the state pages and the test record) resolves to recorded runs and registered sources,
// and names a gap only where recordGaps() lists it; that raw JSON is shown only behind the closed "Raw data" toggle;
// the citation's format; and that no code, dash or banned word reaches the view's text.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import YAML from "yaml";
import { join } from "node:path";
import { test } from "node:test";
import { buildProvenance } from "../../app/scripts/build-provenance.ts";
import { citation, headingSlug, METHODS, NOT_RECORDED, OVERVIEW, provenanceView, recordGaps, refsIn, runsIn, type ProvenanceFile, type ProvenanceView, type ViewInput } from "../../app/lib/provenance.ts";
import { panelSources } from "../../app/lib/scope.ts";
import { hasCode } from "../../app/lib/plain.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";
import type { AnswersFile } from "../../app/lib/answers.ts";
import type { PolicyId } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = <T>(p: string) => JSON.parse(readFileSync(p, "utf8")) as T;
const P = J<ProvenanceFile>(join(PUB, "provenance.json"));
const GAPS = recordGaps(P).join("\n");
const BANNED = new RegExp(BANNED_SOURCES.map((x) => `(?:${x})`).join("|"), "i");
const BASE: Omit<ViewInput, "lines" | "title" | "figure" | "what" | "topic"> = { p: P, link: "http://localhost/workspace/?state=PA#src-answer", accessed: "2026-11-26" };

/** Every string a view puts on screen before any toggle is opened, and those under the toggles except the raw data. */
function visible(v: ProvenanceView): string[] {
  const out = [v.title, v.figure, v.what, v.method.text, v.method.section, ...v.records, v.citation.text];
  for (const r of [...v.inputs, ...v.data]) {
    out.push(r.name, r.value, r.note ?? "");
    if (r.source) out.push(r.source.agency, r.source.dataset, r.source.table, r.source.vintage, r.source.retrieved, r.source.licence);
  }
  for (const r of v.runs) out.push(r.name, r.modelVersion, r.dataAsOf, r.assumptions);
  for (const r of v.refs) out.push(r.record);
  return out.filter(Boolean);
}

function checkView(where: string, v: ProvenanceView, o: { needRun: boolean }) {
  for (const s of visible(v)) {
    assert.ok(!hasCode(s), `${where}: a code on screen: ${s.slice(0, 160)}`);
    assert.doesNotMatch(s, /[–—]/, `${where}: a dash on screen: ${s.slice(0, 160)}`);
    assert.doesNotMatch(s, BANNED, `${where}: a banned word on screen: ${s.slice(0, 160)}`);
  }
  if (o.needRun) {
    assert.ok(v.runs.length > 0, `${where}: no run resolved`);
    for (const r of v.runs) {
      assert.ok(P.runs[r.runId], `${where}: run ${r.runId} not in the provenance bundle`);
      assert.notEqual(r.command, NOT_RECORDED, `${where}: run ${r.runId} has no command`);
      assert.notEqual(r.modelCode, NOT_RECORDED, `${where}: run ${r.runId} has no model code`);
    }
  }
  assert.ok(v.runs.length + v.refs.length > 0, `${where}: the view names no run and no record`);
  for (const d of v.data) {
    assert.ok(d.source, `${where}: a data row without a source`);
    if (!P.sources[d.source.id]) assert.match(GAPS, new RegExp(`^${d.source.id}:`, "m"), `${where}: ${d.source.id} is shown as not recorded but recordGaps() does not list it`);
    else for (const k of ["agency", "dataset", "vintage", "licence"] as const) assert.notEqual(d.source[k], NOT_RECORDED, `${where}: ${d.source.id} ${k}`);
  }
}

test("the provenance bundle is current with the registry, the run files and the answer bundles", () => {
  assert.equal(JSON.stringify(buildProvenance()) + "\n", readFileSync(join(PUB, "provenance.json"), "utf8"), "run node app/scripts/build-provenance.ts");
});

test("every source a published run read has its registry entry, or is listed as a gap", () => {
  for (const [id, r] of Object.entries(P.runs)) for (const i of r.data) {
    const s = P.data[i]!.source;
    if (!P.sources[s]) assert.match(GAPS, new RegExp(`^${s}:`, "m"), `run ${id} reads ${s}`);
  }
  // the published run files and the app's answer bundles are all there
  const regen = J<{ run_files: { run_id: string }[] }>(join(ROOT, "validation", "regeneration_record.json"));
  // a committed copy (validation/run_ids.json) is reached through the run whose figures it holds (lane oneid)
  for (const f of regen.run_files.filter((x) => x.run_id)) assert.ok(P.runs[f.run_id] ?? P.runs[P.committed_copies?.[f.run_id]?.run_id ?? ""], `published run ${f.run_id}`);
});

test("each answer bundle choice: Show the math's view resolves its run, its inputs and its sources", () => {
  let n = 0;
  for (const st of ["pa", "nh", "ks", "ok", "in"]) {
    const a = J<AnswersFile>(join(PUB, st, "answers.json"));
    a.choices.forEach((c, i) => {
      const run = a.runs[c.run]!;
      const v = provenanceView({
        ...BASE, title: `${c.label}, ${a.state}`, figure: `${run.run_id} median`, what: "median and range over five years, relative to current law", topic: c.kind === "bill" ? "bills" : "reform",
        lines: [`published run ${run.run_id}`, `bundles/${st}/answers.json#/choices/${i}/math`], runIds: [run.run_id], steps: c.math.steps, assumptions: c.assumptions,
      });
      checkView(`${st} ${c.id}`, { ...v, figure: "x" }, { needRun: true });
      assert.equal(v.runs[0]!.runId, run.run_id);
      assert.equal(v.inputs.length, c.math.steps.length + c.assumptions.length, `${st} ${c.id}: every chain step and assumption is an input`);
      assert.ok(v.data.length >= 20, `${st} ${c.id}: the run's data series (${v.data.length})`);
      for (const x of v.inputs.filter((r) => r.kind === "assumed" || r.kind === "estimated" || r.kind === "measured")) assert.ok(x.source || x.note, `${st} ${c.id}: ${x.name} has no source`);
      // the choice's pointer names the choice's own run
      assert.deepEqual(runsIn(P, `bundles/${st}/answers.json#/choices/${i}/math`, refsIn(`bundles/${st}/answers.json#/choices/${i}/math`)), [run.run_id]);
      n++;
    });
  }
  assert.ok(n >= 15, `choices checked: ${n}`);
});

test("workspace panels: every area and bill resolves to its run, and the permit history to its registry sources", () => {
  const ws = J<{ counties: Record<string, unknown>; districts: Record<"house" | "senate", Record<string, unknown>>; runs: Record<string, { run_id: string }> }>(join(PUB, "pa", "workspace.json"));
  const geos = [{ kind: "state" as const, id: null }, ...Object.keys(ws.counties).map((id) => ({ kind: "county" as const, id })),
    ...(["house", "senate"] as const).flatMap((k) => Object.keys(ws.districts[k]).map((id) => ({ kind: k, id })))];
  let n = 0;
  for (const g of geos) for (const policy of ["current", "hb2186", "sb1346", "hb2185"] as PolicyId[]) {
    const s = panelSources("PA", g, policy, "typical");
    const v = provenanceView({ ...BASE, title: "t", figure: "f", what: "w", topic: "reform", lines: [s.results] });
    checkView(`${g.kind} ${g.id} ${policy} results`, v, { needRun: true });
    assert.equal(v.runs[0]!.runId, ws.runs[policy]!.run_id, `${g.kind} ${g.id} ${policy}: the policy's own run`);
    n++;
  }
  const t = provenanceView({ ...BASE, title: "t", figure: "f", what: "w", topic: "history", lines: [panelSources("PA", { kind: "state", id: null }, "current", "typical").timeline] });
  assert.ok(t.data.some((d) => d.source?.id === "census_bps_county"), "the permit history names the Census county files");
  const nh = provenanceView({ ...BASE, title: "t", figure: "f", what: "w", topic: "nh", lines: [panelSources("NH", { kind: "state", id: null }, "current", "typical").results] });
  checkView("nh results", nh, { needRun: true });
  assert.ok(n > 1000, `workspace views checked: ${n}`);
});

test("national map, state pages and the test record: every figure's view names its run or its records", () => {
  const hero = J<{ baselines: { abbr: string; run: string; pointer: string }[]; runs: Record<string, { path: string; run_id: string }> }>(join(PUB, "hero.json"));
  for (const b of hero.baselines) {
    const r = hero.runs[b.run]!;
    const v = provenanceView({ ...BASE, title: b.abbr, figure: b.abbr, what: "w", topic: "national", lines: [`${r.path}#${b.pointer}`, `run ${r.run_id}`] });
    checkView(`national ${b.abbr}`, v, { needRun: true });
    assert.ok(v.data.length >= 20, `national ${b.abbr}: data series`);
  }
  for (const st of ["ks", "ok", "in", "nh"]) {
    let sp: { runs: Record<string, { run_id: string; path: string }> };
    try { sp = J(join(PUB, st, "state_panel.json")); } catch { continue; }
    const v = provenanceView({ ...BASE, title: st, figure: st, what: "w", topic: "baseline", lines: Object.values(sp.runs).map((r) => `run ${r.run_id} (${r.path})`) });
    checkView(`state page ${st}`, v, { needRun: true });
    assert.equal(v.runs.length, Object.keys(sp.runs).length);
  }
  const sc = J<{ tests: { name: string; files: { path: string }[] }[] }>(join(PUB, "scorecard.json"));
  sc.tests.forEach((t, i) => {
    const v = provenanceView({ ...BASE, title: t.name, figure: t.name, what: "w", topic: "validation", lines: [...t.files.map((f) => f.path), `bundles/scorecard.json#/tests/${i}`] });
    checkView(`scorecard ${t.name}`, v, { needRun: false });
    assert.ok(v.refs.length >= 1);
  });
});

test("no raw JSON or path is shown by default: raw values only behind the closed Raw data toggle", () => {
  const c = readFileSync(join(ROOT, "app", "src", "components", "Provenance.tsx"), "utf8");
  const raw = c.slice(c.indexOf("function RawData"), c.indexOf("/** The sources view's body"));
  assert.match(raw, /<details className="pv-raw"/);
  assert.doesNotMatch(raw, /<details className="pv-raw"[^>]*\bopen\b/, "the Raw data toggle starts closed");
  assert.equal(c.split("JSON.stringify").length - 1, 1, "JSON is printed in one place");
  assert.ok(raw.includes("JSON.stringify"), "and that place is the Raw data toggle");
  assert.match(raw, /open && <pre/, "and the JSON is not rendered until the toggle is opened");
  // the file paths and pointers sit under the closed "Reproduce this" toggle
  const body = c.slice(c.indexOf("export function ProvenanceBody"), c.indexOf("export type FigureMeta"));
  const beforeFolds = body.slice(0, body.indexOf('<details className="pv-fold" data-reproduce>'));
  assert.doesNotMatch(beforeFolds, /r\.file|\.pointer|fileSha256/, "no path or pointer outside the folds");
  assert.doesNotMatch(body, /<details className="pv-fold"[^>]*\bopen\b/);
  // the panels no longer print their source lines verbatim, and Show the math has no raw sources table
  const sources = readFileSync(join(ROOT, "app", "src", "components", "workspace", "Sources.tsx"), "utf8");
  assert.doesNotMatch(sources, /className="mono">\{namedCodes\(l\)\}/);
  const math = readFileSync(join(ROOT, "app", "src", "components", "ShowMath.tsx"), "utf8");
  assert.doesNotMatch(math, /data_versions\.map|Table SHA-256/);
  assert.match(math, /<ProvenanceFor/);
});

test("the citation: plain text and BibTeX in a fixed form, with the model version, the run and a stable link", () => {
  const c = citation({ title: "Pennsylvania: HB 2186", figure: "HB 2186 would likely add about 8,248 homes.", what: "median and range over five years, relative to current law", tag: "freeze-5.1", modelCode: "641528e1316813cf", runIds: ["130d5b28db00"], link: "http://localhost:5173/workspace/?state=PA&policy=hb2186#src-answer", accessed: "2026-11-26" });
  assert.equal(c.text, "Glassbox Housing (2026). Pennsylvania: HB 2186. HB 2186 would likely add about 8,248 homes. Median and range over five years, relative to current law. Model version freeze-5.1 (model code 641528e1316813cf), run 130d5b28db00. http://localhost:5173/workspace/?state=PA&policy=hb2186#src-answer (accessed 2026-11-26).");
  assert.match(c.bibtex, /^@misc\{glassbox_130d5b28db00_pennsylvania_hb_2186,\n  author {7}= \{\{Glassbox Housing\}\},\n  title {8}= \{\{Pennsylvania: HB 2186\}\},\n  year {9}= \{2026\},\n  howpublished = \{\\url\{http:\/\/localhost:5173\/workspace\/\?state=PA&policy=hb2186#src-answer\}\},\n  note {9}= \{.+\},\n\}$/s);
  const depth = [...c.bibtex].reduce((d, ch) => (d < 0 ? d : ch === "{" ? d + 1 : ch === "}" ? d - 1 : d), 0);
  assert.equal(depth, 0, "BibTeX braces balance");
  const pct = citation({ title: "t", figure: "f", what: "median and 50% range", tag: "freeze-5.1", modelCode: "641528e1316813cf", runIds: ["130d5b28db00"], link: "http://localhost:5173/", accessed: "2026-11-26" });
  assert.match(pct.bibtex, /50\\% range/, "special characters escaped in BibTeX");
  // every view's citation carries the current model version and each of its runs
  const v = provenanceView({ ...BASE, title: "t", figure: "f", what: "w", topic: "reform", lines: ["published run 71dffcf468e1, /state/policy/hb2186/added_five_year/typical"] });
  assert.match(v.citation.text, new RegExp(`Model version ${P.model.tag} \\(model code ${P.model.model_code}\\), run 71dffcf468e1\\.`));
  assert.equal(v.citation.link, BASE.link);
  assert.deepEqual(v.refs.map((r) => `${r.file}#${r.pointer}`), ["bundles/pa/workspace.json#/state/policy/hb2186/added_five_year/typical"], "a run and pointer resolve to the area bundle for the raw view");
});

test("each method sentence links to a section of the Model and Assumptions Overview that exists", () => {
  const doc = readFileSync(join(ROOT, OVERVIEW), "utf8");
  const slugs = new Set([...doc.matchAll(/^#{1,3} (.+)$/gm)].map((m) => headingSlug(m[1]!)));
  for (const [k, m] of Object.entries(METHODS)) {
    assert.ok(slugs.has(headingSlug(m.section)), `${k}: no heading "${m.section}" in ${OVERVIEW}`);
    assert.ok(!hasCode(m.text) && !/[–—]/.test(m.text) && !BANNED.test(m.text), `${k}: plain words only`);
    const sentences = m.text.split(/(?<=\.)\s+/).length;
    assert.ok(sentences >= 2 && sentences <= 3, `${k}: two or three sentences (${sentences})`);
  }
  assert.equal(headingSlug("4.3 The added homes from a reform"), "43-the-added-homes-from-a-reform");
});

test("the gaps list names each missing record once, and the components wire the shared view in", () => {
  const gaps = recordGaps(P);
  assert.equal(new Set(gaps).size, gaps.length);
  for (const f of ["StatePanels.tsx", "Scorecard.tsx", "NationalMap.tsx", "ShowMath.tsx", "outputs/OutputsPage.tsx", "workspace/Sources.tsx", "AnswerCard.tsx", "hero/HeroDialogs.tsx"]) {
    assert.match(readFileSync(join(ROOT, "app", "src", "components", f), "utf8"), /FigureSources|ProvenanceFor/, f);
  }
  // the builder reads no sealed path (the bundle may quote a record's own words that name one; it never reads it)
  const builder = readFileSync(join(ROOT, "app", "scripts", "build-provenance.ts"), "utf8");
  for (const s of ["locked_test_set", "sealed_county_years", "retrocasts", "fresh_adu", "data/asof", "partc_parcels", "sealed-cases", "permit-private"]) assert.ok(!builder.includes(s), s);
  assert.ok(readdirSync(PUB).includes("provenance.json"));
});

// ---------------------------------------------------------------- the gaps filled at the source (coordinator follow-up)
test("the app's run records: each committed reproduce block belongs to a file whose SHA-256 its bundle records", async () => {
  const { buildRunRecords, wantedRuns, RUN_RECORDS } = await import("../../app/scripts/build-run-records.ts");
  const rec = J<import("../../app/scripts/build-run-records.ts").RunRecordFile>(join(ROOT, RUN_RECORDS));
  const wanted = wantedRuns();
  for (const r of rec.runs) {
    const hashes = wanted.filter((w) => w.run_id === r.run_id).map((w) => w.sha256);
    assert.ok(hashes.includes(r.sha256), `${r.run_id}: SHA-256 ${r.sha256} is not the one its bundle records`);
    assert.ok(r.reproduce.command && r.reproduce.model_code_sha256, `${r.run_id}: command and model code`);
    // the file is generated output (outputs/ is never committed, Rules Gate R4): the committed quantiles a rerun must match
    const label = "app-" + r.path.split("/").slice(1, -1).filter((x) => x !== "app-runs" && x !== "runs").map((x) => x.replace("funnel_geo", "funnel")).join("-");
    const q = join(ROOT, "validation", "repro", "quantiles", `${label}.json`);
    assert.ok(existsSync(q), `${r.run_id}: no quantile file ${label}.json`);
    assert.equal(J<{ run: { run_id: string; full_run_sha256: string } }>(q).run.run_id, r.run_id, `${r.run_id}: ${label}.json is for another run`);
    assert.equal(J<{ run: { run_id: string; full_run_sha256: string } }>(q).run.full_run_sha256, r.sha256, `${r.run_id}: ${label}.json is for another file`);
  }
  assert.deepEqual([...new Set(wanted.map((w) => w.run_id))].sort(), [...rec.runs.map((r) => r.run_id), ...rec.not_found.map((r) => r.run_id)].sort(), "every run a bundle names is recorded or listed as not found");
  // where the run files are present, the record is exactly what they hold
  if (rec.runs.every((r) => existsSync(join(ROOT, r.path)))) assert.deepEqual(buildRunRecords(), rec, "node app/scripts/build-run-records.ts");
});

test("borrowed_from: listed only where the parameter's own source or citation says it is pooled from other places", () => {
  const bf = J<{ parameters: Record<string, { file: string; borrowed_from: string; quote: string }> }>(join(ROOT, "assumptions", "borrowed_from.json"));
  assert.ok(Object.keys(bf.parameters).length > 0);
  for (const [id, x] of Object.entries(bf.parameters)) {
    const y = YAML.parse(readFileSync(join(ROOT, x.file), "utf8")) as { parameters: { id: string; source?: string; citation?: string }[] };
    const prm = y.parameters.find((q) => q.id === id);
    assert.ok(prm, `${id}: not in ${x.file}`);
    const text = `${prm.source ?? ""} ${prm.citation ?? ""}`;
    assert.ok(text.includes(x.quote), `${id}: its record does not say "${x.quote}"`);
    assert.match(x.quote, /pool/i, `${id}: the quoted words must say it is pooled`);
    if (P.assumptions[id]) assert.equal(P.assumptions[id]!.borrowed_from, x.borrowed_from);
  }
});

test("the unregistered source stays listed as a gap with the reason it could not be filled here", () => {
  // D-4xx (docs lane, judging panel): fed_h15_treasury and bts_ntm_rail_stops, which the published runs read and the
  // registry has since replaced, carry their records as the registry held them (RETIRED_SOURCES), so the view names
  // their publisher and licence
  for (const id of ["fed_h15_treasury", "bts_ntm_rail_stops"]) {
    assert.ok(P.sources[id]?.publisher && P.sources[id]?.licence, `${id}: publisher and licence`);
  }
  const text = readFileSync(join(PUB, "provenance.json"), "utf8");
  for (const bad of ["Paul", "widened by and", "never committed, with no source URL", "terms never cleared"]) assert.ok(!text.includes(bad), bad);
  for (const id of ["census_bps_place_national"]) {
    assert.ok(!P.sources[id], `${id} is registered now: drop this test's gap check`);
    assert.match(GAPS, new RegExp(`^${id}: .*vintage_register`, "m"), id);
  }
  assert.doesNotMatch(GAPS, /no command recorded|no data versions|no committed run file path/);
});

test("the front door's map source: plain words in the dialog, the exact path and pointer only under Reproduce this", () => {
  const c = readFileSync(join(ROOT, "app", "src", "components", "hero", "HeroDialogs.tsx"), "utf8");
  assert.doesNotMatch(c, /plain\(areas\.source\)|\{areas\.source\}/, "the dialog's paragraph no longer prints the raw source");
  assert.match(c, /rawSources: areas\?\.source \? \[areas\.source\]/);
  // D-488: the HB 2186 app run after σ was drawn around its fitted value (was 130d5b28db00)
  const raw = "app/public/bundles/pa/districts/draws.json, districts.house.<district>.hb2186 (run 71dffcf468e1)";
  const v = provenanceView({ ...BASE, title: "t", figure: "f", what: "w", topic: "bills", lines: [], rawSources: [raw] });
  assert.deepEqual(v.rawSources, [raw]);
  assert.ok(v.refs.some((r) => r.file === "bundles/pa/districts/draws.json"), "the path becomes a record for the raw view");
  assert.ok(v.runs.some((r) => r.runId === "71dffcf468e1"), "and its run resolves");
  for (const s of visible(v)) assert.ok(!s.includes("draws.json"), `no path in the visible text: ${s}`);
});

test("Reproduce this: every run names its committed quantiles and check; offline states give the offline command and its result (replication review)", () => {
  const route = P.reproduce_route;
  assert.ok(route && route.reason.includes("reference") && route.live_refresh.includes("refreshes the data"));
  let offline = 0;
  for (const [id, r] of Object.entries(P.runs)) {
    assert.ok(r.repro, `${id}: no repro block`);
    assert.match(r.repro.quantiles ?? "", /^validation\/repro\/quantiles\/.+\.json$/, id);
    assert.ok(existsSync(join(ROOT, r.repro.quantiles!)), `${id}: ${r.repro.quantiles} missing`);
    assert.match(r.repro.check, /^uv run --frozen python -m tools\.repro_quantiles check /, id);
    if (r.repro.offline_command) {
      offline++;
      assert.ok(r.repro.offline_command.startsWith("make setup && make data && ") && !r.repro.offline_command.includes("data-live"), id);
      assert.ok(r.repro.offline_result && r.repro.check.endsWith("--offline"), id);
    }
  }
  // every published run the offline record measured (its run IDs) shows the offline route
  const measured = new Set((JSON.parse(readFileSync(join(ROOT, "validation/repro/offline_record.json"), "utf8")) as { runs: { published_run_id: string }[] }).runs.map((x) => x.published_run_id));
  // lane oneid: a measured committed copy (validation/run_ids.json) is one run with the run it copies, so the ten measured
  // IDs are six runs; every measured ID, copy or not, must lead to a run that shows the offline route
  const canon = (id: string) => P.committed_copies?.[id]?.run_id ?? id;
  for (const id of measured) if (P.runs[canon(id)]) assert.ok(P.runs[canon(id)]!.repro?.offline_command, `measured run ${id}: no offline route on run ${canon(id)}`);
  const listed = new Set([...measured].map(canon).filter((id) => P.runs[id])).size;
  assert.ok(measured.size >= 9 && offline >= 6 && offline === listed, `${offline} runs with an offline route, ${listed} measured runs listed`);
});
