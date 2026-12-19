// D-392 (freeze-5 funnel, lane A): the per-area funnel, Pencils and lens bundles against their schemas (app/schemas),
// the display view (lib/funnel.ts funnelView, lensView) for every area kind, coordinator ruling 4 (the modelled Pencils
// stage never shows unless its test passed), the generated documents' funnel lines, and the rule that no shipped
// funnel or lens bundle and no rendered funnel or lens text says "not available", "interim, uncolored" or the like
// (the observed stand-in's label is the only allow-listed disclaimer). Fixtures: tests/app/fixtures/f5 (synthetic,
// fixture: true); the same checks run on the shipped bundles under app/public/bundles/pa once the lanes write them.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { test } from "node:test";
import {
  BUILT_SHARED, OBSERVED_LABEL, STAGE_TEXT, STEP_IDS, areaPath, commonSetting, funnelView, lensView, municipalitiesFor, pencilsPassed, settingFor,
  type AreaKind, type FunnelArea, type FunnelIndex, type LensArea, type LensIndex, type PencilsArea, type PencilsIndex,
} from "../../app/lib/funnel.ts";
import type { PolicyId } from "../../app/lib/workspace.ts";
import { BANNED as DOC_BANNED, checkDoc, docHtml, segsText, type Block } from "../../app/lib/outputs/doc.ts";
import { f5Paths, generate, makeCtx, type Bundles } from "../../app/lib/outputs/generate.ts";
import { bundles as realBundles } from "../../app/scripts/build-outputs.ts";
import { decodeLensArea } from "../../app/lib/lensFormat.ts";
import { decodeFunnelArea } from "../../app/lib/funnelPacked.ts";
import { formatCount } from "../../app/lib/stats.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const FIX_ROOT = join(ROOT, "tests/app/fixtures/f5");
const FIX = join(FIX_ROOT, "bundles/pa");
const SHIP = join(ROOT, "app/public/bundles/pa");
const SCHEMAS = join(ROOT, "app/schemas");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;

/** Phrases no shipped funnel or lens bundle and no rendered funnel or lens text may hold (D-370 rule; plan step 5). */
export const SCREEN_BANNED: RegExp[] = [/not available/i, /not yet available/i, /interim/i, /uncolou?red/i, /not assessed/i, /coming later/i, /not graded/i, /not a model estimate/i];
/** The one allow-listed text: the observed stand-in's label (coordinator ruling 4). */
export const SCREEN_ALLOW = [OBSERVED_LABEL];
// the copy guide's words (written with a character class so the strategy-content scan does not read them as notes)
const WORDS = /eng[i]ne|pre[d]ict|algo[r]ithm|sm[a]rt|propr[i]etary|guar[a]ntee|ma[g]ic|bla[c]k box|ai-po[w]ered|compet[i]tor|outr[e]ach|eng[i]neer/i;
const DASH = /[–—]/;
export function screenProblems(text: string, where: string): string[] {
  let t = text;
  for (const a of SCREEN_ALLOW) t = t.split(a).join(" ");
  const out = SCREEN_BANNED.filter((re) => re.test(t)).map((re) => `${where}: ${re}`);
  if (WORDS.test(text)) out.push(`${where}: banned word ${WORDS.exec(text)![0]}`);
  if (DASH.test(text)) out.push(`${where}: en or em dash`);
  return out;
}

// ---------------------------------------------------------------- a small JSON Schema reader (the subset app/schemas uses)

type Schema = boolean | Record<string, unknown>;
const schemaFiles = new Map<string, Record<string, unknown>>();
const loadSchema = (name: string) => { if (!schemaFiles.has(name)) schemaFiles.set(name, J(join(SCHEMAS, name)) as Record<string, unknown>); return schemaFiles.get(name)!; };
function resolveRef(ref: string, root: string): { s: Schema; root: string } {
  const [file, frag] = ref.split("#");
  const r = file ? file : root;
  let s: unknown = loadSchema(r);
  for (const k of (frag ?? "").split("/").filter(Boolean)) s = (s as Record<string, unknown>)[k];
  if (s === undefined) throw new Error(`unresolved $ref ${ref}`);
  return { s: s as Schema, root: r };
}
const typeOf = (v: unknown) => (v === null ? "null" : Array.isArray(v) ? "array" : Number.isInteger(v) ? "integer" : typeof v);
export function validate(v: unknown, s: Schema, root: string, at = ""): string[] {
  if (s === true) return [];
  if (s === false) return [`${at}: not allowed`];
  const e: string[] = [];
  if (typeof s.$ref === "string") { const r = resolveRef(s.$ref, root); e.push(...validate(v, r.s, r.root, at)); }
  for (const sub of (s.allOf as Schema[] | undefined) ?? []) e.push(...validate(v, sub, root, at));
  if (s.if !== undefined && validate(v, s.if as Schema, root, at).length === 0 && s.then !== undefined) e.push(...validate(v, s.then as Schema, root, at));
  if (s.oneOf) { const n = (s.oneOf as Schema[]).filter((x) => validate(v, x, root, at).length === 0).length; if (n !== 1) e.push(`${at}: matches ${n} of oneOf`); }
  if (s.type) {
    const ts = ([] as string[]).concat(s.type as string | string[]);
    const t = typeOf(v);
    if (!ts.some((x) => x === t || (x === "number" && t === "integer"))) { e.push(`${at}: type ${t}, want ${ts.join("|")}`); return e; }
  }
  if ("const" in s && JSON.stringify(s.const) !== JSON.stringify(v)) e.push(`${at}: not the constant ${JSON.stringify(s.const)}`);
  if (s.enum && !(s.enum as unknown[]).some((x) => x === v)) e.push(`${at}: ${JSON.stringify(v)} not in ${JSON.stringify(s.enum)}`);
  if (typeof v === "number") {
    if (typeof s.minimum === "number" && v < s.minimum) e.push(`${at}: below ${s.minimum}`);
    if (typeof s.maximum === "number" && v > s.maximum) e.push(`${at}: above ${s.maximum}`);
  }
  if (typeof v === "string") {
    if (typeof s.pattern === "string" && !new RegExp(s.pattern).test(v)) e.push(`${at}: ${v} does not match ${s.pattern}`);
    if (typeof s.minLength === "number" && v.length < s.minLength) e.push(`${at}: too short`);
  }
  if (Array.isArray(v)) {
    if (typeof s.minItems === "number" && v.length < s.minItems) e.push(`${at}: fewer than ${s.minItems} items`);
    if (typeof s.maxItems === "number" && v.length > s.maxItems) e.push(`${at}: more than ${s.maxItems} items`);
    if (s.items) v.forEach((x, i) => e.push(...validate(x, s.items as Schema, root, `${at}/${i}`)));
  }
  if (v && typeof v === "object" && !Array.isArray(v)) {
    const o = v as Record<string, unknown>;
    const props = (s.properties as Record<string, Schema> | undefined) ?? {};
    for (const k of (s.required as string[] | undefined) ?? []) if (!(k in o)) e.push(`${at}: missing ${k}`);
    if (typeof s.minProperties === "number" && Object.keys(o).length < s.minProperties) e.push(`${at}: fewer than ${s.minProperties} properties`);
    for (const [k, x] of Object.entries(o)) {
      if (s.propertyNames) e.push(...validate(k, s.propertyNames as Schema, root, `${at}/${k} (name)`));
      if (k in props) e.push(...validate(x, props[k]!, root, `${at}/${k}`));
      else if (s.additionalProperties !== undefined) e.push(...validate(x, s.additionalProperties as Schema, root, `${at}/${k}`));
    }
  }
  return e;
}

// ---------------------------------------------------------------- the bundle sets: fixtures always, shipped when present

interface BundleSet { name: string; dir: string; fi: FunnelIndex; pi: PencilsIndex; li: LensIndex | null; shipped: boolean }
function sets(): BundleSet[] {
  const out: BundleSet[] = [];
  for (const [name, dir, shipped] of [["fixtures", FIX, false], ["shipped", SHIP, true]] as const) {
    if (!existsSync(join(dir, "funnel_geo/index.json"))) continue;
    const li = existsSync(join(dir, "lenses/index.json")) ? J(join(dir, "lenses/index.json")) as LensIndex : null;
    out.push({ name, dir, shipped, fi: J(join(dir, "funnel_geo/index.json")) as FunnelIndex, pi: J(join(dir, "pencils/index.json")) as PencilsIndex, li });
  }
  return out;
}
function walk(dir: string, out: string[] = []): string[] {
  if (!existsSync(dir)) return out;
  for (const n of readdirSync(dir)) { const p = join(dir, n); if (statSync(p).isDirectory()) walk(p, out); else if (n.endsWith(".json")) out.push(p); }
  return out;
}
const areasOf = (fi: FunnelIndex): { kind: AreaKind; id: string }[] => [
  ...fi.areas.state.map((id) => ({ kind: "state" as const, id })), ...fi.areas.county.map((id) => ({ kind: "county" as const, id })),
  ...fi.areas.house.map((id) => ({ kind: "house" as const, id })), ...fi.areas.senate.map((id) => ({ kind: "senate" as const, id })),
  ...fi.areas.municipality.map((m) => ({ kind: "municipality" as const, id: m.id })),
];
const fileOf = (dir: string, what: string, a: { kind: AreaKind; id: string }) => join(dir, what, `${areaPath(a)}.json`);

test("the schemas are well formed and every $ref resolves", () => {
  const names = readdirSync(SCHEMAS).filter((n) => n.endsWith(".schema.json"));
  assert.deepEqual(names.sort(), ["common.schema.json", "funnel-geo-area.schema.json", "funnel-geo-index.schema.json", "lenses-area.schema.json", "lenses-index.schema.json", "pencils-area.schema.json", "pencils-index.schema.json"]);
  const refs = (x: unknown, root: string): void => {
    if (Array.isArray(x)) x.forEach((y) => refs(y, root));
    else if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) { if (k === "$ref") resolveRef(v as string, root); else refs(v, root); }
  };
  for (const n of names) refs(loadSchema(n), n);
});

test("the validator rejects what the schemas forbid", () => {
  const a = decodeFunnelArea(J(fileOf(FIX, "funnel_geo", { kind: "county", id: "42003" }))) as Record<string, unknown>;
  assert.deepEqual(validate(a, loadSchema("funnel-geo-area.schema.json"), "funnel-geo-area.schema.json"), []);
  const bad = structuredClone(a) as { bills: { hb2186: { settings: { official: { reach: string; fits: { steps: { q2: { basis: string } } } } } } } };
  bad.bills.hb2186.settings.official.reach = "interim";
  bad.bills.hb2186.settings.official.fits.steps.q2.basis = "guess";
  assert.equal(validate(bad, loadSchema("funnel-geo-area.schema.json"), "funnel-geo-area.schema.json").length, 2);
  const lens = decodeLensArea(J(fileOf(FIX, "lenses", { kind: "state", id: "42" }))) as { results: { hb2186: { settings: { official: { strip: { outcome: string }[] } } } } };
  lens.results.hb2186.settings.official.strip[3]!.outcome = "interim, uncolored";
  assert.equal(validate(lens, loadSchema("lenses-area.schema.json"), "lenses-area.schema.json").length, 1);
});

test("every bundle file validates against its schema, every listed area has its three files, and the figures hold their order", () => {
  const all = sets();
  assert.ok(all.some((s) => s.name === "fixtures"));
  for (const s of all) {
    const v = (x: unknown, schema: string, where: string) => assert.deepEqual(validate(x, loadSchema(schema), schema), [], `${s.name} ${where}`);
    v(s.fi, "funnel-geo-index.schema.json", "funnel_geo/index.json");
    v(s.pi, "pencils-index.schema.json", "pencils/index.json");
    if (s.li) { v(s.li, "lenses-index.schema.json", "lenses/index.json"); assert.equal(s.li.fixture, !s.shipped, `${s.name}: lens fixture flag`); }
    assert.equal(s.fi.fixture, !s.shipped, `${s.name}: fixture flag`);
    assert.equal(s.pi.fixture, !s.shipped, `${s.name}: pencils fixture flag`);
    for (const a of areasOf(s.fi)) {
      const fa = decodeFunnelArea(J(fileOf(s.dir, "funnel_geo", a))) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      v(fa, "funnel-geo-area.schema.json", areaPath(a));
      v(pa, "pencils-area.schema.json", `pencils ${areaPath(a)}`);
      assert.equal(fa.kind, a.kind); assert.equal(fa.id, a.id);
      if (s.li) { const la = decodeLensArea(J(fileOf(s.dir, "lenses", a))); v(la, "lenses-area.schema.json", `lenses ${areaPath(a)}`); }
      // ruling 4 on shipped bundles: no modelled Pencils figure is shipped before a recorded pass
      if (s.shipped && !pencilsPassed(s.pi)) assert.equal(pa.modelled, undefined, `${areaPath(a)}: modelled Pencils figures shipped before a pass`);
      for (const [bill, bb] of Object.entries(fa.bills)) {
        for (const [key, b] of Object.entries(bb!.settings)) {
          const w = `${s.name} ${areaPath(a)} ${bill} ${key}`;
          for (const t of [b.unlocked.lots, b.unlocked.homes, b.fits.lots, b.fits.homes, b.likely_built.homes]) assert.ok(t.p10 <= t.p50 && t.p50 <= t.p90, `${w}: quantiles out of order`);
          for (const q of ["p10", "p50", "p90"] as const) assert.ok(b.fits.lots[q] <= b.unlocked.lots[q], `${w}: fits above unlocked at ${q}`);
          if (b.reach === "not_reached") assert.equal(b.unlocked.lots.p90, 0, `${w}: not reached but lots unlocked`);
          if (b.reach === "uncertain") assert.ok(b.other_reading, `${w}: uncertain reach without the other reading`);
          for (const id of STEP_IDS) {
            const st = b.fits.steps[id];
            if (!st.applies) { assert.ok(st.why_not_applied, `${w} ${id}: no reason`); assert.equal(st.share.p90, 0, `${w} ${id}: share without the step`); }
            assert.ok(st.share.p10 <= st.share.p50 && st.share.p50 <= st.share.p90, `${w} ${id}: share order`);
          }
          if (a.kind === "municipality") assert.equal(b.likely_built.basis, "shared_from_county_by_fits");
        }
      }
    }
  }
});

test("no funnel, Pencils or lens bundle file holds a banned phrase, dash or banned word", () => {
  const files = [...walk(join(FIX)), ...["funnel_geo", "pencils", "lenses"].flatMap((d) => walk(join(SHIP, d)))];
  assert.ok(files.length >= 30);
  // no allow-list here: only the pencils index's own observed.label field may carry the observed label, and it is
  // removed before the scan (its value is checked to equal the constant in the pass-gate test)
  const probs = files.flatMap((f) => {
    const d = J(f) as { observed?: { label?: string } };
    if (/pencils\/index\.json$/.test(f) && d.observed?.label === OBSERVED_LABEL) delete d.observed.label;
    const text = JSON.stringify(d);
    return [...SCREEN_BANNED.filter((re) => re.test(text)).map((re) => `${relative(ROOT, f)}: ${re}`), ...screenProblems(text, relative(ROOT, f))];
  });
  assert.deepEqual(probs, []);
});

const POLICIES: PolicyId[] = ["current", "hb2186", "sb1346", "hb2185", "hb2155", "middle", "tod"];
const sha = (p: string) => createHash("sha256").update(readFileSync(p)).digest("hex");
const FIX_PASS = "validation/builder_econ/fixture/pass_A.json";
/** A passed index built from a set's own index (its registration id is read, never written here), pointing at the fixture pass record. */
const passed = (pi: PencilsIndex): PencilsIndex => ({ ...pi, status: "passed", tranche: "A", pass_record: { path: FIX_PASS, registration: pi.registration, tranche: "A", sha256: sha(join(FIX_ROOT, FIX_PASS)) } });

/**
 * Review ruling 1: a passed index's pass record resolves (against the repository root, or the fixture root), its
 * SHA-256 matches, and the file records pass true for the index's registration and tranche.
 */
export function passGateProblems(pi: PencilsIndex, root: string): string[] {
  if (pi.status !== "passed") return [];
  const r = pi.pass_record;
  if (!pencilsPassed(pi) || !r) return ["status passed without a complete pass record (path under validation/builder_econ/, the same registration and tranche, SHA-256)"];
  const f = join(root, r.path);
  if (!existsSync(f)) return [`pass record ${r.path} not found`];
  if (sha(f) !== r.sha256) return [`pass record ${r.path}: SHA-256 differs`];
  const d = J(f) as { registration?: string; tranche?: string; pass?: boolean };
  const out: string[] = [];
  if (d.registration !== pi.registration) out.push(`pass record ${r.path}: registration ${String(d.registration)}, the index says ${pi.registration}`);
  if (d.tranche !== pi.tranche) out.push(`pass record ${r.path}: tranche ${String(d.tranche)}, the index says ${String(pi.tranche)}`);
  if (d.pass !== true) out.push(`pass record ${r.path}: does not record pass true`);
  return out;
}

test("the pass gate: only a complete, verified pass record lets the modelled stage show; the lens basis stays fallback otherwise", () => {
  for (const s of sets()) {
    const root = s.shipped ? ROOT : FIX_ROOT;
    assert.deepEqual(passGateProblems(s.pi, root), [], `${s.name}: pass gate`);
    const gate = pencilsPassed(s.pi) && passGateProblems(s.pi, root).length === 0;
    if (s.li) assert.ok(gate || s.li.money_builder_basis === "fallback", `${s.name}: Money and Builder on the layer basis without a passed gate`);
    assert.equal(s.pi.observed.label, OBSERVED_LABEL, `${s.name}: observed label`);
  }
  const s = sets().find((x) => x.name === "fixtures")!;
  const ok = passed(s.pi);
  assert.ok(pencilsPassed(ok));
  assert.deepEqual(passGateProblems(ok, FIX_ROOT), []);
  const r = ok.pass_record!;
  for (const bad of [
    { ...ok, pass_record: null }, { ...ok, tranche: null }, { ...ok, pass_record: { ...r, sha256: "" } },
    { ...ok, pass_record: { ...r, path: "outputs/pass_A.json" } }, { ...ok, pass_record: { ...r, registration: "E-1" } }, { ...ok, pass_record: { ...r, tranche: "B" as const } },
  ]) { assert.equal(pencilsPassed(bad), false); assert.ok(passGateProblems(bad, FIX_ROOT).length > 0); }
  assert.match(passGateProblems({ ...ok, pass_record: { ...r, sha256: "0".repeat(64) } }, FIX_ROOT)[0]!, /SHA-256 differs/);
  assert.match(passGateProblems({ ...ok, tranche: "B", pass_record: { ...r, tranche: "B", sha256: r.sha256 } }, FIX_ROOT)[0]!, /tranche A, the index says B/);
});

test("every area kind shows the four stages with plain labels, ranges, step rows with basis labels and a source on each", () => {
  for (const s of sets()) {
    const kinds = new Set<AreaKind>();
    for (const a of areasOf(s.fi)) {
      const fa = decodeFunnelArea(J(fileOf(s.dir, "funnel_geo", a))) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      for (const bill of Object.keys(s.fi.bills)) {
        for (const key of Object.keys(fa.bills[bill as "hb2186"]!.settings)) {
          const pick = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: bill as PolicyId, settingKey: key, paths: { funnel: "f", pencils: "p" } });
          assert.ok(pick.ok, `${areaPath(a)} ${bill}`);
          const st = pick.view.stages;
          assert.deepEqual(st.map((x) => x.id), ["unlocked", "fits", "pencils", "built"]);
          assert.equal(st[0]!.label, "Homes the bill allows");
          assert.equal(st[1]!.label, "Homes that fit on the land");
          assert.equal(st[3]!.label, "Additional homes likely permitted in five years");
          assert.equal(st[1]!.rows.length, 6);
          assert.deepEqual(st[1]!.rows.map((r) => r.name), ["deed rules", "room on the lot", "flood zone", "historic district review", "sewer", "protected land"]);
          for (const r of st[1]!.rows.filter((x) => x.applies)) assert.ok(r.basis.length > 0 && /\brange [\d,]+ to [\d,]+/.test(r.text), `${areaPath(a)} ${r.id}`);
          for (const x of st) assert.ok(x.src.length > 3, `${areaPath(a)} ${x.id}: no source`);
          const reached = fa.bills[bill as "hb2186"]!.settings[key]!.reach !== "not_reached";
          if (reached) for (const x of [st[0]!, st[1]!, st[3]!]) assert.match(x.headline, /homes \(range [\d,]+ to [\d,]+\)/);
          else assert.match(st[0]!.headline, /^0 homes: .+ does not reach /);
          if (a.kind === "municipality" || a.kind === "house" || a.kind === "senate") assert.ok(st[1]!.rows.filter((r) => r.applies).every((r) => /county rate/.test(r.basis)));
        }
      }
      kinds.add(a.kind);
    }
    assert.deepEqual([...kinds].sort(), ["county", "house", "municipality", "senate", "state"], `${s.name}: every area kind`);
  }
});

test("ruling 4: unless the Pencils test passed with its record, the observed measure stands in under its label and no modelled figure shows", () => {
  for (const s of sets()) {
    for (const a of areasOf(s.fi)) {
      const fa = decodeFunnelArea(J(fileOf(s.dir, "funnel_geo", a))) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      const view = (pi: PencilsIndex) => { const p = funnelView({ index: s.fi, area: fa, pIndex: pi, pArea: pa, policy: "hb2186", settingKey: "official", paths: { funnel: "f", pencils: "p" } }); assert.ok(p.ok); return p.view.stages[2]!; };
      for (const pi of [{ ...s.pi, status: "not_passed" as const, tranche: null, pass_record: null }, { ...passed(s.pi), pass_record: null }, { ...passed(s.pi), tranche: null }]) {
        const st = view(pi);
        assert.equal(st.label, OBSERVED_LABEL);
        assert.equal(st.observed, true);
        assert.equal(st.homes, null);
        assert.ok(!JSON.stringify(st).includes(STAGE_TEXT.pencils.label), "the modelled label shows");
        assert.ok(!/\(range [\d,]+ to/.test(st.headline), "a modelled range shows");
        assert.match(st.headline, new RegExp(`${s.pi.observed.first_year} to ${s.pi.observed.last_year}`));
        // coordinator ruling after D-396: the test is named in plain words on screen ("the builder test"); its code stays in the sources view
        assert.ok(st.notes.some((n) => n.text.includes("(the builder test)") && !/\bE-\d/.test(n.text) && /#\/registration$/.test(n.src ?? "")), "the registration is named in plain words, its pointer kept");
      }
      if (pa.modelled?.bills.hb2186) {
        const st = view(passed(s.pi));
        assert.equal(st.label, STAGE_TEXT.pencils.label);
        assert.equal(st.observed, false);
        const reached = fa.bills.hb2186!.settings.official!.reach !== "not_reached";
        if (reached) assert.match(st.headline, /\(range [\d,]+ to/);
        else { assert.match(st.headline, /^0 homes: .+ does not reach /); assert.equal(st.detail, null); }
      }
      // after a pass, an area with no modelled block says so, not "has not passed"
      const st = view(passed(s.pi));
      if (!pa.modelled?.bills.hb2186) assert.ok(st.notes.some((n) => /passed, but this area and setting have no modelled figure/.test(n.text)));
      const bare = funnelView({ index: s.fi, area: fa, pIndex: passed(s.pi), pArea: { ...pa, modelled: undefined }, policy: "hb2186", settingKey: "official", paths: { funnel: "f", pencils: "p" } });
      assert.ok(bare.ok);
      assert.equal(bare.view.stages[2]!.label, OBSERVED_LABEL);
      assert.ok(bare.view.stages[2]!.notes.every((n) => !/has not passed/.test(n.text)));
      assert.ok(bare.view.stages[2]!.notes.some((n) => /passed, but/.test(n.text)));
    }
  }
  assert.equal(OBSERVED_LABEL, "Where small buildings were permitted in the last five years (observed, not a model estimate)");
});

test("rendered funnel and lens text: no banned phrase (only the observed label allowed), no dash, no banned word, for every area, policy, setting and Pencils status", () => {
  const probs: string[] = [];
  let n = 0;
  for (const s of sets()) {
    for (const a of areasOf(s.fi)) {
      const fa = decodeFunnelArea(J(fileOf(s.dir, "funnel_geo", a))) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      const la = s.li ? decodeLensArea(J(fileOf(s.dir, "lenses", a))) as LensArea : null;
      for (const pi of [s.pi, passed(s.pi)]) for (const policy of POLICIES) for (const key of ["official", ...Object.keys(s.fi.settings)]) for (const changed of [false, true]) {
        const f = funnelView({ index: s.fi, area: fa, pIndex: pi, pArea: pa, policy, settingKey: key, changed, paths: { funnel: "bundles/pa/funnel_geo/x.json", pencils: "bundles/pa/pencils/x.json" } });
        probs.push(...screenProblems(JSON.stringify(f), `${s.name} ${areaPath(a)} ${policy} ${key}`));
        if (la && s.li) probs.push(...screenProblems(JSON.stringify(lensView({ area: la, index: s.li, policy, settingKey: key, path: "bundles/pa/lenses/x.json" })), `${s.name} lenses ${areaPath(a)} ${policy}`));
        n++;
      }
    }
  }
  assert.ok(n > 100);
  assert.deepEqual(probs, []);
});

test("the funnel card's own text (Funnel.tsx) holds no banned phrase; the legacy card is reached only without the freeze-5 bundles", () => {
  const src = readFileSync(join(ROOT, "app/src/components/workspace/Funnel.tsx"), "utf8");
  const text = src.replace(/\/\*\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
  assert.deepEqual(screenProblems(text, "Funnel.tsx"), []);
  assert.match(src, /if \(f5\.state === "absent"\)/);
  const lib = readFileSync(join(ROOT, "app/lib/funnel.ts"), "utf8");
  const f5part = lib.slice(lib.indexOf("// ================================================================ freeze-5"));
  assert.deepEqual(screenProblems(f5part.replace(/\/\*\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, ""), "funnel.ts freeze-5 part"), []);
});

test("the lenses: five per result, each coloured or limited with its named basis, unused checks give their reason", () => {
  for (const s of sets()) {
    if (!s.li) continue;
    for (const a of areasOf(s.fi)) {
      const la = decodeLensArea(J(fileOf(s.dir, "lenses", a))) as LensArea;
      for (const [policy, r] of Object.entries(la.results)) for (const key of Object.keys(r!.settings)) {
        const v = lensView({ area: la, index: s.li, policy: policy as PolicyId, settingKey: key, path: "x" });
        assert.ok(v.ok);
        assert.deepEqual(v.lenses.map((l) => l.name), ["Rules", "Site", "Market", "Money", "Builder"]);
        for (const l of v.lenses) {
          assert.ok(["clear", "a partial barrier", "a barrier", "limited"].includes(l.word), `${l.name}: ${l.word}`);
          if (l.outcome === "limited") assert.ok(l.basis);
          for (const c of l.checks) if (!c.used) assert.ok(c.reason && c.reason.length > 10, `${c.id}: no reason`);
        }
        // lane L item 1: the label renders once, never "limited (limited: ...)"
        for (const l of v.lenses) assert.doesNotMatch(l.text, /limited \(limited/, l.name);
        if (s.li.money_builder_basis === "fallback") for (const l of v.lenses.filter((x) => x.id === "money" || x.id === "builder")) if (l.outcome === "limited") assert.equal(l.text, "limited: does not test whether the building pays");
        if (s.li.money_builder_basis === "fallback") for (const l of v.lenses.filter((x) => x.id === "money" || x.id === "builder")) assert.equal(l.basis, "limited: does not test whether the building pays");
      }
    }
  }
});

test("lever settings: a stored run in the bundle shows its own block; anything else shows official with the note", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  assert.equal(settingFor(s.fi, null), "official");
  assert.equal(settingFor(s.fi, "adu_min_800"), "adu_min_800");
  assert.equal(settingFor(s.fi, "fee_cut_50"), "official");
  const a = { kind: "county" as const, id: "42003" };
  const fa = decodeFunnelArea(J(fileOf(FIX, "funnel_geo", a))) as FunnelArea;
  const pa = J(fileOf(FIX, "pencils", a)) as PencilsArea;
  const v = (key: string, changed: boolean) => { const p = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: "hb2186", settingKey: key, changed, paths: { funnel: "f", pencils: "p" } }); assert.ok(p.ok); return p.view; };
  assert.equal(v("adu_min_800", true).setting, "adu_min_800");
  assert.ok(v("adu_min_800", true).notes.some((n) => /full model run at your settings/.test(n.text)));
  assert.ok(v("official", true).notes.some((n) => /official settings/.test(n.text)));
  assert.ok(!v("official", false).notes.some((n) => /official settings/.test(n.text)));
  const cur = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: "current", settingKey: "official", paths: { funnel: "f", pencils: "p" } });
  assert.ok(!cur.ok && /Choose a bill/.test(cur.message));
});

test("settings never mix: a setting missing from any file in view sends the whole funnel to official", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  const a = { kind: "county" as const, id: "42003" };
  const fa = decodeFunnelArea(J(fileOf(FIX, "funnel_geo", a))) as FunnelArea;
  const pa = J(fileOf(FIX, "pencils", a)) as PencilsArea;
  const la = decodeLensArea(J(fileOf(FIX, "lenses", a))) as LensArea;
  const one = { fa, pi: s.pi, pa, la };
  assert.equal(commonSetting("adu_min_800", "hb2186", [one]), "adu_min_800");
  const noLens = { ...one, la: { ...la, results: { ...la.results, hb2186: { settings: { official: la.results.hb2186!.settings.official! } } } } };
  assert.equal(commonSetting("adu_min_800", "hb2186", [noLens]), "official");
  const noModelled = { ...one, pi: passed(s.pi), pa: { ...pa, modelled: { bills: { hb2186: { settings: { official: pa.modelled!.bills.hb2186!.settings.official! } } } } } };
  assert.equal(commonSetting("adu_min_800", "hb2186", [noModelled]), "official");
  assert.equal(commonSetting("adu_min_800", "hb2186", [{ ...one, pi: s.pi, pa: noModelled.pa }]), "adu_min_800", "unpassed modelled blocks are never read, so they cannot force official");
  const muni = { kind: "municipality" as const, id: "4200300724" };
  const mfa = decodeFunnelArea(J(fileOf(FIX, "funnel_geo", muni))) as FunnelArea;
  const mOnlyOfficial = { ...mfa, bills: { ...mfa.bills, hb2186: { settings: { official: mfa.bills.hb2186!.settings.official! } } } };
  assert.equal(commonSetting("adu_min_800", "hb2186", [one, { fa: mOnlyOfficial, pi: s.pi, pa: J(fileOf(FIX, "pencils", muni)) as PencilsArea }]), "official");
});

test("notes carry their figures' sources; municipal likely built is labelled shared from the county by homes that fit", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  const view = (a: { kind: AreaKind; id: string }, policy: PolicyId) => {
    const p = funnelView({ index: s.fi, area: decodeFunnelArea(J(fileOf(FIX, "funnel_geo", a))) as FunnelArea, pIndex: s.pi, pArea: J(fileOf(FIX, "pencils", a)) as PencilsArea, policy, settingKey: "official", paths: { funnel: "F", pencils: "P" } });
    assert.ok(p.ok); return p.view;
  };
  const pit = view({ kind: "municipality", id: "4200361000" }, "hb2185");
  const other = pit.notes.find((n) => /\/other_reading/.test(n.src ?? "") && /\d/.test(n.text));
  assert.doesNotMatch(other?.text ?? "", /\.:|\b[DE]-\d/, "D-396: no stray punctuation or decision codes in the reach line");
  assert.ok(other?.src && /#\/bills\/hb2185\/settings\/official\/other_reading/.test(other.src), "other reading has its source");
  assert.equal(pit.stages[3]!.notes[0]!.text, BUILT_SHARED);
  assert.equal(BUILT_SHARED, "Shared from the county by homes that fit.");
  const hd = view({ kind: "house", id: "012" }, "hb2186");
  const split = hd.notes.find((n) => /lie partly in this district/.test(n.text));
  assert.equal(split?.src, "F#/split_municipalities");
  for (const v of [pit, hd]) for (const n of [...v.notes, ...v.stages.flatMap((x) => x.notes)]) if (/\d/.test(n.text.replace(/2020/g, ""))) assert.ok(n.src, `a figure without a source: ${n.text}`);
  const nr = view({ kind: "municipality", id: "4200361000" }, "sb1346");
  assert.equal(nr.stages[0]!.headline, "0 homes: SB 1346 does not reach Pittsburgh city");
  assert.equal(nr.stages[0]!.detail, null);
});

test("municipality pick: by county, by district membership, all at state level", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  assert.deepEqual(municipalitiesFor(s.fi, { kind: "county", id: "42001" }).map((m) => m.id), ["4200100116", "4200102928"]);
  assert.deepEqual(municipalitiesFor(s.fi, { kind: "senate", id: "037" }).map((m) => m.id), ["4200300724"]);
  assert.equal(municipalitiesFor(s.fi, { kind: "state", id: null }).length, s.fi.areas.municipality.length);
});

test("generated documents: the funnel lines read the per-area files, pass the number check and R14 (tools/brief_check.py), and hold no banned phrase", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  // R14 accepts only committed bundle paths (app/public/bundles/...), so the check runs on a scratch root that links the
  // repository's bundles and knowledge files and holds the fixtures where the lanes will write the real bundles
  const tmp = mkdtempSync(join(tmpdir(), "f5-r14-"));
  const pub = join(tmp, "app/public/bundles");
  mkdirSync(join(pub, "pa"), { recursive: true });
  for (const n of readdirSync(join(ROOT, "app/public/bundles"))) if (n !== "pa") symlinkSync(join(ROOT, "app/public/bundles", n), join(pub, n));
  for (const n of readdirSync(SHIP)) if (!["funnel_geo", "pencils", "lenses"].includes(n)) symlinkSync(join(SHIP, n), join(pub, "pa", n));
  for (const d of ["funnel_geo", "pencils", "lenses"]) cpSync(join(FIX, d), join(pub, "pa", d), { recursive: true });
  symlinkSync(join(ROOT, "knowledge"), join(tmp, "knowledge"));
  const out = join(tmp, "outputs");
  mkdirSync(out, { recursive: true });
  const written: string[] = [];
  for (const geo of [{ kind: "county" as const, id: "42003" }, { kind: "house" as const, id: "012" }, { kind: "state" as const, id: null }]) {
    const a = { kind: geo.kind, id: geo.id ?? "42" };
    const f5: NonNullable<Bundles["f5"]> = {
      fi: s.fi, fa: decodeFunnelArea(J(fileOf(FIX, "funnel_geo", a))) as FunnelArea, pi: s.pi, pa: J(fileOf(FIX, "pencils", a)) as PencilsArea, la: decodeLensArea(J(fileOf(FIX, "lenses", a))) as LensArea, li: s.li,
      paths: (({ fi, fa, pi, pa, la }) => ({ fi, fa, pi, pa, la }))(f5Paths(geo)),
    };
    for (const policy of ["hb2186", "sb1346", "hb2185"] as PolicyId[]) {
      const c = makeCtx({ ...realBundles(geo), f5 }, { geo, policy, economy: "typical", user: {} });
      const d = generate(c, "report");
      assert.deepEqual(checkDoc(d, c.r, { yours: false }), [], `${geo.kind} ${policy}`);
      const blocks = JSON.stringify(d.blocks);
      const text = d.blocks.map((b: Block) => ("segs" in b ? segsText(b.segs) : "items" in b ? b.items.map(segsText).join(" ") : "")).join(" ");
      assert.match(text, /Homes the bill allows/);
      assert.match(text, /Where small buildings were permitted in the last five years \(observed, not a model estimate\)/);
      assert.ok(!/Homes that pay to build/.test(text));
      const i0 = text.indexOf("From homes allowed"), i1 = text.indexOf("protected land"), i2 = text.indexOf("Where the policy is held back (the Five Lenses, this area)");
      assert.ok(i0 >= 0 && i1 > i0 && i2 >= 0, `${geo.kind} ${policy}: the funnel or lens lines are missing`);
      const funnelPart = text.slice(i0, i1 + 200), lensPart = text.slice(i2, i2 + 400);
      assert.ok(funnelPart.length > 200 && lensPart.length > 50, `${geo.kind} ${policy}: empty slice`);
      assert.deepEqual(screenProblems(funnelPart, `${geo.kind} ${policy} funnel lines`), []);
      assert.deepEqual(screenProblems(lensPart, `${geo.kind} ${policy} lens line`), []);
      assert.match(text, /Test fixture: these funnel and lens figures are synthetic/);
      const f = join(out, `${geo.kind}-${geo.id ?? "42"}-${policy}.html`);
      writeFileSync(f, docHtml(d, ""));
      written.push(relative(tmp, f));
      assert.ok(!/interim, uncolored/.test(blocks), `${geo.kind} ${policy}: the lens line quotes the interim strip`);
      for (const w of DOC_BANNED) assert.doesNotMatch(text, w);
    }
  }
  // R14 on the fixture documents, as the Rules Gate runs it on the committed samples
  const py = `import importlib.util, json, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("bc", "tools/brief_check.py"); bc = importlib.util.module_from_spec(spec); spec.loader.exec_module(bc)
root = Path(sys.argv[1]); out = {}
for rel in sys.argv[2:]:
    p, n, _ = bc.check_text_file(root, root / rel, {})
    out[rel] = {"problems": p, "numbers": n}
print(json.dumps(out))`;
  const r = spawnSync("uv", ["run", "--frozen", "python", "-c", py, tmp, ...written], { cwd: ROOT, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  const res = JSON.parse(r.stdout.trim().split("\n").pop()!) as Record<string, { problems: string[]; numbers: number }>;
  assert.equal(Object.keys(res).length, 9);
  for (const [f, x] of Object.entries(res)) { assert.deepEqual(x.problems, [], f); assert.ok(x.numbers > 20, `${f}: ${x.numbers} anchored numbers`); }
  rmSync(tmp, { recursive: true, force: true });
});

test("the phrase check catches the legacy wording it exists to remove, and allows only the observed label", () => {
  assert.ok(screenProblems("Fits: not available: the published model does not report this stage", "x").length > 0);
  assert.ok(screenProblems("Money interim, uncolored", "x").length > 0);
  assert.ok(screenProblems("Pencils: not a model estimate", "x").length > 0);
  assert.deepEqual(screenProblems(`${OBSERVED_LABEL}: 12 buildings`, "x"), []);
});

test("a fixture lens index puts the fixture marker on the lens strip (data-f5=fixture); a shipped one does not", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  assert.ok(s.li?.fixture);
  const la = decodeLensArea(J(fileOf(FIX, "lenses", { kind: "county", id: "42003" }))) as LensArea;
  const v = (fixture: boolean) => lensView({ area: la, index: { ...s.li!, fixture }, policy: "hb2186", settingKey: "official", path: "x" });
  const on = v(true), off = v(false);
  assert.ok(on.ok && on.fixture === true && off.ok && off.fixture === false);
  // the lens strip renders the marker exactly when the view says fixture
  const src = readFileSync(join(ROOT, "app/src/components/workspace/Funnel.tsx"), "utf8");
  const strip = src.slice(src.indexOf("export function LensStrip"), src.indexOf("export function Funnel("));
  assert.ok(strip.length > 100, "LensStrip not found");
  assert.match(strip, /\{pick\.fixture && <p className="ws-caveat" data-f5="fixture">Test fixture: these lens results are synthetic/);
});

test("D-396 M6: homes added are the headline, the gross count the detail, and the note sits under Unlocked (fixture)", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  const a = { kind: "county" as AreaKind, id: "42003" };
  const fa = decodeFunnelArea(J(fileOf(FIX, "funnel_geo", a))) as FunnelArea;
  const b = fa.bills.hb2186!.settings.official!;
  const gross = { p10: b.unlocked.homes.p10 + 10, p50: b.unlocked.homes.p50 + 20, p90: b.unlocked.homes.p90 + 30 };
  const area = { ...fa, bills: { ...fa.bills, hb2186: { settings: { ...fa.bills.hb2186!.settings, official: { ...b, unlocked: { ...b.unlocked, homes_gross: gross, note: "Lots estimated from a fixture note." }, fits: { ...b.fits, homes_gross: b.fits.homes } } } } } } as FunnelArea;
  const p = funnelView({ index: s.fi, area, pIndex: s.pi, pArea: J(fileOf(FIX, "pencils", a)) as PencilsArea, policy: "hb2186", settingKey: "official", paths: { funnel: "F", pencils: "P" } });
  assert.ok(p.ok);
  const [u, f] = p.view.stages;
  const fc = formatCount; // D-537: home counts shown to people are rounded
  assert.equal(u!.headline, `${fc(b.unlocked.homes.p50)} homes (range ${fc(b.unlocked.homes.p10)} to ${fc(b.unlocked.homes.p90)}) added`);
  assert.match(u!.detail ?? "", new RegExp(`; ${fc(gross.p50)} homes \\(range ${fc(gross.p10)} to ${fc(gross.p90)}\\) in all, including the existing house$`));
  assert.deepEqual(u!.notes.map((n) => n.text), ["Lots estimated from a fixture note."]);
  assert.match(f!.headline, / added$/);
  assert.doesNotMatch(f!.detail ?? "", /in all/, "a gross count equal to the added count is not repeated");
});

test("D-396 M6: the generated report uses the screen's headline, gross detail and note, and says when an area is not in the permits survey", async () => {
  const { render } = await import("../../app/scripts/build-outputs.ts");
  const text = (geo: { kind: "county" | "house"; id: string }) => render({ geo, policy: "hb2185", economy: "typical", user: {} } as never, "report").html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
  const t = text({ kind: "county", id: "42003" });
  assert.match(t, /Homes the bill allows(?: \(basis: [^)]*\))?: [\d,]+ homes \( ?range [\d,]+ to [\d,]+ ?\) added, on /);
  assert.match(t, /homes \( ?range [\d,]+ to [\d,]+ ?\) in all, including the existing house/);
  assert.match(t, /Lots estimated from /);
  // D-401: Adams, Jefferson and House 91 are observed zeros reported by the county permit office, with its note
  for (const geo of [{ kind: "county" as const, id: "42001" }, { kind: "county" as const, id: "42065" }, { kind: "house" as const, id: "091" }]) {
    const t2 = text(geo);
    assert.match(t2, /0 buildings with two to four homes \( ?0 homes\) permitted from 2021 to 2025/, geo.id);
    assert.match(t2, /reported by (?:the|a) county permit office/, geo.id);
    assert.doesNotMatch(t2, /not in the Building Permits Survey/, geo.id);
  }
});

test("D-398: the room step's check is worded exactly under Fits, for every area (fixtures and the shipped bundle) and in the report", async () => {
  const { ROOM_CHECK } = await import("../../app/lib/funnel.ts");
  assert.equal(ROOM_CHECK, "Room on the lot: checked on fresh Minnesota counties (10 rural and suburban counties; passed); not checked in dense urban counties");
  for (const s of sets()) {
    let n = 0;
    for (const a of areasOf(s.fi)) {
      const fa = decodeFunnelArea(J(fileOf(s.dir, "funnel_geo", a))) as FunnelArea;
      for (const policy of Object.keys(fa.bills) as PolicyId[]) {
        const p = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: J(fileOf(s.dir, "pencils", a)) as PencilsArea, policy, settingKey: "official", paths: { funnel: "F", pencils: "P" } });
        if (!p.ok) continue;
        assert.ok(p.view.stages[1]!.notes.some((x) => x.text === `${ROOM_CHECK}.` && /fits\/steps\/room/.test(x.src ?? "")), `${s.name} ${areaPath(a)} ${policy}`);
        n++;
      }
    }
    assert.ok(n > 0, s.name);
  }
  const { render } = await import("../../app/scripts/build-outputs.ts");
  const t = render({ geo: { kind: "county", id: "42003" }, policy: "hb2186", economy: "typical", user: {} } as never, "report").html.replace(/<[^>]+>/g, "");
  assert.ok(t.includes(ROOM_CHECK), "report carries the room check");
});

test("D-401: county permit office rows: 19 municipalities not in the survey, 65 counted only in an office total (office note, never a zero), office-zero areas observed zeros with the note", () => {
  const s = sets().find((x) => x.name === "shipped");
  if (!s) return;
  const fi = s.fi;
  let notIn = 0, inOffice = 0;
  // counted over every municipality file of the observed measure (one has no funnel file); the headline where it has one
  for (const f of readdirSync(join(SHIP, "pencils", "municipality"))) {
    const id = f.replace(/\.json$/, "");
    const pa = J(join(SHIP, "pencils", "municipality", f)) as PencilsArea;
    if (pa.observed.covered !== false) continue;
    if (pa.observed.office_note) inOffice++; else notIn++;
    if (!existsSync(fileOf(SHIP, "funnel_geo", { kind: "municipality", id }))) continue;
    const p = funnelView({ index: fi, area: decodeFunnelArea(J(fileOf(SHIP, "funnel_geo", { kind: "municipality", id }))) as FunnelArea, pIndex: s.pi, pArea: pa, policy: "hb2185", settingKey: "official", paths: { funnel: "F", pencils: "P" } });
    if (!p.ok) continue;
    const h = p.view.stages[2]!.headline;
    if (pa.observed.office_note) { assert.equal(h, pa.observed.office_note); assert.doesNotMatch(h, /^No building|^0 /); }
    else assert.equal(h, "Not in the Building Permits Survey 2021 to 2025");
  }
  assert.equal(notIn, 19);
  assert.equal(inOffice, 65);
  for (const a of [{ kind: "county" as AreaKind, id: "42001" }, { kind: "county" as AreaKind, id: "42065" }, { kind: "house" as AreaKind, id: "091" }]) {
    const pa = J(fileOf(SHIP, "pencils", a)) as PencilsArea;
    const p = funnelView({ index: fi, area: decodeFunnelArea(J(fileOf(SHIP, "funnel_geo", a))) as FunnelArea, pIndex: s.pi, pArea: pa, policy: "hb2185", settingKey: "official", paths: { funnel: "F", pencils: "P" } });
    assert.ok(p.ok);
    assert.equal(p.view.stages[2]!.headline, "No building with two to four homes, 2021 to 2025", a.id);
    assert.ok(p.view.stages[2]!.notes.some((n) => n.text === `${pa.observed.office_note}.`), a.id);
  }
});

test("fee and parking policies: no funnel, said plainly (they unlock no lots); the benchmarks have their own funnel blocks", () => {
  const s = sets().find((x) => x.name === "shipped");
  if (!s) return;
  const a = { kind: "county" as AreaKind, id: "42003" };
  const fa = decodeFunnelArea(J(fileOf(SHIP, "funnel_geo", a))) as FunnelArea;
  const pa = J(fileOf(SHIP, "pencils", a)) as PencilsArea;
  for (const policy of ["fees", "fees_documented", "hb2155"] as PolicyId[]) {
    const p = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy, settingKey: "official", paths: { funnel: "F", pencils: "P" } });
    assert.ok(!p.ok && /unlocks no lots, so it gets no funnel/.test(p.message), policy);
  }
  for (const policy of ["middle", "tod"] as PolicyId[]) {
    const p = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy, settingKey: "official", paths: { funnel: "F", pencils: "P" } });
    assert.ok(p.ok, policy);
  }
});

test("New Hampshire's observed Pencils files (after D-402) validate against the app schemas; floterial districts carry their plain line", () => {
  const dir = join(ROOT, "app/public/bundles/nh/pencils");
  if (!existsSync(join(dir, "index.json"))) return;
  assert.deepEqual(validate(J(join(dir, "index.json")), loadSchema("pencils-index.schema.json"), "pencils-index.schema.json"), []);
  let n = 0, fl = 0;
  for (const k of ["state", "county", "house", "senate", "municipality"]) for (const f of readdirSync(join(dir, k))) {
    const x = J(join(dir, k, f)) as { floterial?: boolean; observed: { office_note?: string } };
    assert.deepEqual(validate(x, loadSchema("pencils-area.schema.json"), "pencils-area.schema.json"), [], `${k}/${f}`);
    if (x.floterial) { fl++; assert.match(x.observed.office_note ?? "", /not added into any total across districts/); }
    n++;
  }
  assert.equal(fl, 39);
  assert.ok(n > 400);
});
