// D-396 (coordinator): no decision or experiment code (a D- or E-number) is shown to staff anywhere on screen.
// D-433: the sources views included: the bundles keep their codes verbatim, and the sources view shows each code as the
// plain name of the record it points to, with that record's file (lib/plain.ts RECORD_NAMES, namedCodes, recordLabel).
// Checked here on every string the screens build from the shipped bundles and the libraries (the funnel for every
// county, district and the state, a sample of municipalities, every bill; the levers; the shared notes; the bundle
// sentences the chamber, map, states and compare pages show through plainCodes), and on the text written into the
// components themselves (JSX text and visible string props; comments, codes lists and source lines excluded).
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { CYCLE_BIAS, ECONOMY_FRAMING } from "../../app/lib/answers.ts";
import { caseName } from "../../app/lib/accuracy.ts";
import { areaPath, funnelView, type AreaKind, type FunnelArea, type FunnelIndex, type PencilsArea, type PencilsIndex } from "../../app/lib/funnel.ts";
import { LEVER_GROUPS, OPT_DISTRICT_NOTE, OPT_SHARE_DEFINITION } from "../../app/lib/levers.ts";
import { SAME_AS_TYPICAL_NOTE } from "../../app/lib/market.ts";
import { MECHANISMS, PLANNING, RECORD_NAMES, codesIn, namedCodes, plainCodes, recordLabel, withoutDistrictIds } from "../../app/lib/plain.ts";
import { derivedSteps, type AnswersFile, type MathStep } from "../../app/lib/answers.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";
import { E191_NOTE } from "../../app/lib/scope.ts";
import type { PolicyId } from "../../app/lib/workspace.ts";
import { decodeFunnelArea } from "../../app/lib/funnelPacked.ts";
import { fileShown, type ScorecardFile } from "../../app/lib/scorecard.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
// coordinator ruling after D-396: no D- or E- code on screen at all
const D = /\b[DE]-\d{2,4}[a-z]?\b/;
// D-446: nor an internal letter-and-number tag in parentheses, such as (T5), (W4), (N1), (K7), (L0) or (M2, M3): benchmark,
// plan, check, evidence, funnel-step and mechanism ids. The quantile labels P10 to P95 are words a reader is taught, not tags.
const TAG = /\((?!P\d\d\b)[A-Z]\d{1,2}[a-z]?(?:\s*(?:,|;|and|to)\s*(?!P\d\d\b)[A-Z]\d{1,2}[a-z]?)*\s*[),;:]/;
const clean = (where: string, s: string | null | undefined) => { if (s) { assert.doesNotMatch(s, D, `${where}: ${s}`); assert.doesNotMatch(s, TAG, `${where}: ${s}`); } };

test("the funnel for every county, district and the state (and a sample of municipalities) shows no decision code", () => {
  const fi = J(join(PUB, "pa/funnel_geo/index.json")) as FunnelIndex;
  const pi = J(join(PUB, "pa/pencils/index.json")) as PencilsIndex;
  const areas: { kind: AreaKind; id: string | null }[] = [{ kind: "state", id: null }];
  for (const k of ["county", "house", "senate"] as const) for (const id of fi.areas[k] as unknown as string[]) areas.push({ kind: k, id });
  fi.areas.municipality.filter((_, i) => i % 10 === 0).forEach((m) => areas.push({ kind: "municipality", id: m.id }));
  let n = 0;
  for (const a of areas) {
    const fa = decodeFunnelArea(J(join(PUB, "pa/funnel_geo", `${areaPath(a)}.json`))) as FunnelArea;
    const pa = J(join(PUB, "pa/pencils", `${areaPath(a)}.json`)) as PencilsArea;
    for (const policy of Object.keys(fa.bills) as PolicyId[]) {
      const p = funnelView({ index: fi, area: fa, pIndex: pi, pArea: pa, policy, settingKey: "official", paths: { funnel: "F", pencils: "P" } });
      if (!p.ok) { clean(`${areaPath(a)} ${policy}`, p.message); continue; }
      const w = `${areaPath(a)} ${policy}`;
      for (const nt of p.view.notes) clean(w, nt.text);
      for (const s of p.view.stages) {
        for (const x of [s.label, s.plain, s.headline, s.detail]) clean(w, x);
        for (const nt of s.notes) clean(w, nt.text);
        for (const r of s.rows) { clean(w, r.name); clean(w, r.text); clean(w, r.basis); }
      }
      n++;
    }
  }
  assert.ok(n > 1000, `funnel views checked: ${n}`);
});

test("levers, shared notes and the bundle sentences the pages show carry no decision code", () => {
  for (const d of LEVER_GROUPS) for (const x of [d.label, d.plain, d.caveat, d.source, d.evidence, (d as { why?: string }).why]) clean(`lever ${d.id}`, x);
  for (const id of ["E-188", "E-189", "E-191", "E-192", "E-193"]) clean("accuracy row", caseName(id));
  for (const x of [OPT_SHARE_DEFINITION, OPT_DISTRICT_NOTE, SAME_AS_TYPICAL_NOTE, CYCLE_BIAS, ECONOMY_FRAMING, plainCodes(E191_NOTE)]) clean("note", x);
  for (const st of ["pa", "nh", "ks", "ok", "in"]) {
    const m = J(join(PUB, st, "districts/manifest.json")) as { note?: string; ranges?: { label: string; sum_note?: string }; not_assessed?: { measure: string; reason: string }[]; differences?: { method: string }[] };
    clean(`${st} manifest note`, m.note && plainCodes(m.note));
    clean(`${st} ranges`, m.ranges && plainCodes(m.ranges.label));
    clean(`${st} ranges sum`, m.ranges?.sum_note && plainCodes(m.ranges.sum_note));
    for (const x of m.not_assessed ?? []) clean(`${st} not assessed`, plainCodes(x.reason));
    for (const x of m.differences ?? []) clean(`${st} difference`, plainCodes(x.method));
    const a = J(join(PUB, st, "answers.json")) as { economy_note?: string };
    clean(`${st} economy note`, a.economy_note && plainCodes(a.economy_note));
    if (st !== "pa") {
      const sp = J(join(PUB, st, "state_panel.json")) as { ranges_note?: string; data_panel?: { how?: string }[] };
      clean(`${st} ranges note`, sp.ranges_note && plainCodes(sp.ranges_note));
      for (const r of sp.data_panel ?? []) clean(`${st} data panel`, r.how && plainCodes(r.how));
    }
  }
});

test("component text: no decision code in JSX text or visible string props (sources lines and codes lists aside)", () => {
  const files: string[] = [];
  const walk = (d: string) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) walk(p); else if (p.endsWith(".tsx")) files.push(p); } };
  walk(join(ROOT, "app", "src"));
  for (const f of files) {
    const src = readFileSync(f, "utf8")
      .replace(/\/\*[\s\S]*?\*\//g, "").replace(/\{\/\*[\s\S]*?\*\/\}/g, "").replace(/^\s*\/\/.*$/gm, "")
      // the sources view: PanelSources lines and codes, and title or data-src attributes, keep the codes on purpose
      .replace(/<PanelSources[\s\S]*?\/>/g, "").replace(/codes=\{\[[^\]]*\]\}/g, "").replace(/\b(?:title|data-src)=\{[^}]*\}/g, "");
    for (const m of src.matchAll(/>([^<>{}]+)</g)) { clean(`${f} JSX text`, m[1]); assert.doesNotMatch(m[1]!, PLANNING, `${f} JSX text: ${m[1]}`); } // D-432
    for (const m of src.matchAll(/className="[^"]*(?:note|caveat|small|step-note)[^"]*"[^>]*>([^<]*)/g)) clean(`${f} note text`, m[1]);
    // D-432: no planning reference in a visible string literal either (sentences: a space and a letter in them)
    for (const m of src.matchAll(/"([^"\n]*\s[^"\n]*)"|`([^`]*\s[^`]*)`/g)) { const t = m[1] ?? m[2] ?? ""; assert.doesNotMatch(t, PLANNING, `${f} string: ${t.slice(0, 160)}`); }
  }
});

// D-446: Show the math (components/ShowMath.tsx) shows the run's chain, sources and method notes through namedCodes, the
// rules record through recordLabel; every state and every choice, every economy's derived steps, the separate lines' chains.
test("Show the math shows no decision code and no internal tag, for every state and choice", () => {
  let n = 0;
  for (const st of ["pa", "nh", "ks", "ok", "in"]) {
    const a = J(join(PUB, st, "answers.json")) as AnswersFile;
    const w = (x: string) => `${st} Show the math: ${x}`;
    clean(w("rules record"), recordLabel(a.display_rules.decision));
    const steps = (where: string, ss: MathStep[]) => { for (const s of ss) { clean(w(where), s.label); clean(w(where), namedCodes(s.value)); clean(w(where), namedCodes(s.source ?? "")); n++; } };
    for (const c of a.choices) {
      clean(w(c.id), c.label); clean(w(c.id), c.stand_in); clean(w(c.id), namedCodes(c.math.equation));
      steps(`${c.id} chain`, c.math.steps);
      for (const e of ["typical", "expansion", "downturn"] as const) steps(`${c.id} odds`, derivedSteps(a, c, e));
      for (const l of c.separate_lines) steps(`${c.id} ${l.id}`, (l as { steps?: MathStep[] }).steps ?? []);
      for (const x of c.math.notes) clean(w(`${c.id} note`), namedCodes(x));
    }
  }
  assert.ok(n > 500, `steps checked: ${n}`);
  assert.equal(namedCodes("Channel A (M2): cost cut"), `Channel A (the "${MECHANISMS.M2}" mechanism): cost cut`);
});

// ---------------------------------------------------------------------------------------------------- D-433: sources views
const walkFiles = (d: string, ext: RegExp, out: string[] = []) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) walkFiles(p, ext, out); else if (ext.test(f)) out.push(p); } return out; };
const CODE_G = /\b(?:[DE]-\d{2,3}[a-z]?|R1[0-9])\b/g;
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");

/** Every code the shipped bundles and the screens' own code carry (the sources views can show any of them). */
function shippedCodes(): Map<string, string> {
  const where = new Map<string, string>();
  const files = [...walkFiles(PUB, /\.json$/), ...walkFiles(join(ROOT, "app", "src"), /\.tsx?$/), ...walkFiles(join(ROOT, "app", "lib"), /\.ts$/)];
  // D-460: district ids such as Vermont's "R10" are ids, not codes (only in id fields and object keys of bundle JSON)
  for (const f of files) for (const m of (f.endsWith(".json") ? withoutDistrictIds(readFileSync(f, "utf8")) : readFileSync(f, "utf8")).matchAll(CODE_G)) if (!where.has(m[0])) where.set(m[0], f.slice(ROOT.length + 1));
  return where;
}

test("sources views: every code a bundle or screen carries has a plain record name, from a record that exists", () => {
  const decisions = readFileSync(join(ROOT, "docs", "DECISIONS.md"), "utf8"), rules = readFileSync(join(ROOT, "RULES-GATE.md"), "utf8");
  const experiments = new Set((J(join(ROOT, "validation", "experiments.json")) as { experiments: { id: string }[] }).experiments.map((x) => x.id));
  const codes = shippedCodes();
  assert.ok(codes.size > 100, `codes found: ${codes.size}`);
  for (const [c, f] of codes) {
    const r = RECORD_NAMES[c];
    assert.ok(r, `${c} (first seen in ${f}) has no plain record name in app/lib/plain.ts RECORD_NAMES`);
    if (c.startsWith("D-")) assert.match(decisions, new RegExp(`^\\| ${c}\\b`, "m"), `${c}: no row in docs/DECISIONS.md`);
    else if (c.startsWith("E-")) {
      if (r.file === "docs/EXPERIMENTS.md") assert.ok(experiments.has(c), `${c}: not in validation/experiments.json (docs/EXPERIMENTS.md)`);
      else assert.ok(decisions.includes(c), `${c}: not named in docs/DECISIONS.md`);
    } else assert.match(rules, new RegExp(`^\\| ${c} \\|`, "m"), `${c}: no row in RULES-GATE.md`);
  }
  for (const [c, r] of Object.entries(RECORD_NAMES)) {
    const label = recordLabel(c);
    assert.equal(codesIn(label).length, 0, `${c}: ${label}`);
    assert.doesNotMatch(label, D, `${c}: ${label}`);
    assert.doesNotMatch(label, /[\u2013\u2014]/, `${c}: dash in ${label}`);
    assert.doesNotMatch(label, PLANNING, `${c}: planning reference in ${label}`);
    assert.doesNotMatch(r.name, BANNED, `${c}: banned word in ${label}`);
    assert.ok(label.includes(r.file), `${c}: the record's file is shown`);
  }
  assert.equal(recordLabel("E-196"), "test record: Spokane, scored once (docs/EXPERIMENTS.md)");
});

test("sources views: every shipped string with a code reads without one once its codes are named; the file paths stay", () => {
  let n = 0;
  const visit = (x: unknown, where: string): void => {
    if (typeof x === "string") {
      if (!codesIn(x).length) return;
      const shown = namedCodes(x);
      assert.doesNotMatch(shown, D, `${where}: ${shown.slice(0, 200)}`);
      for (const p of x.match(/[\w./-]+\.(?:json|md|py|ts|yaml|csv)\b/g) ?? []) assert.ok(shown.includes(p), `${where}: path ${p} kept`);
      n++;
    } else if (Array.isArray(x)) x.forEach((v, i) => visit(v, `${where}[${i}]`));
    else if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) visit(v, `${where}.${k}`);
  };
  for (const f of walkFiles(PUB, /\.json$/)) {
    const text = readFileSync(f, "utf8");
    if (!CODE_G.test(text)) continue;
    CODE_G.lastIndex = 0;
    visit(JSON.parse(text), f.slice(ROOT.length + 1));
  }
  assert.ok(n > 100, `strings checked: ${n}`);
  // the panel's own lists of records (codes={[...]} in the components) go through the same names
  for (const f of walkFiles(join(ROOT, "app", "src"), /\.tsx$/)) for (const m of readFileSync(f, "utf8").matchAll(/codes=\{([^}]*)\}/g)) for (const c of codesIn(m[1]!)) assert.ok(RECORD_NAMES[c], `${f}: ${c}`);
});

test("sources views: the panel shows named records, never the bare code list", () => {
  // D-443: the panel opens the shared readable view; the records behind it are named there (lib/provenance.ts, recordLabel)
  const src = readFileSync(join(ROOT, "app", "src", "components", "workspace", "Sources.tsx"), "utf8");
  assert.match(src, /<ProvenanceFor meta=\{meta\}/);
  const lib = readFileSync(join(ROOT, "app", "lib", "provenance.ts"), "utf8");
  assert.match(lib, /plainRecord\(recordLabel\(c\)\)/);
  assert.doesNotMatch(src + lib, /Codes used/);
});

test("D-460: a district id that looks like a code is exempt only in id fields and object keys, never in free text", () => {
  assert.equal(codesIn(withoutDistrictIds('{"district":"R10","name":"Rutland-10"}')).length, 0);
  assert.equal(codesIn(withoutDistrictIds('{"R11":{"adu":1},"id":"R12"}')).length, 0);
  assert.deepEqual(codesIn(withoutDistrictIds('{"note":"checked by R10"}')), ["R10"]);
  assert.deepEqual(codesIn(withoutDistrictIds('{"district":"R10 and more"}')), ["R10"]);
});

// demofix (rehearsal): the Test record's "Check it yourself" lines showed file paths with internal test numbers (a folder
// or file named after the test, such as validation/accuracy/e196/). The screen shows plain words; the path is only the
// link's target and the copy button's text.
test("Test record: Check it yourself shows plain words, never a file path carrying a test number", () => {
  const f = J(join(PUB, "scorecard.json")) as ScorecardFile;
  const files = [...f.tests.flatMap((t) => t.files), ...(f.registered ?? []).flatMap((r) => r.files)];
  const NUM = /(?:^|[/_.-])[dDeErR]-?\d{2,4}(?=[/_.-]|$)/;
  assert.ok(files.some((x) => NUM.test(x.path)), "the case exists: some file paths carry a test number");
  for (const x of files) { const shown = fileShown(x); clean("Check it yourself", shown); assert.doesNotMatch(shown, NUM, shown); assert.ok(!shown.includes(x.path)); }
  const src = readFileSync(join(ROOT, "app", "src", "components", "Scorecard.tsx"), "utf8");
  assert.doesNotMatch(src, />\s*\{\s*\w+\.path\s*\}\s*</, "no file path rendered as text");
  assert.match(src, /href=\{repoLink\("main", x\.path\)\}/, "the path is the link's target");
  assert.match(src, /writeText\(x\.path\)/, "and what the copy button copies");
});
