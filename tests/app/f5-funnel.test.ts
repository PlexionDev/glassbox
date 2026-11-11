// D-392 (freeze-5 funnel, lane A): the per-area funnel, Pencils and lens bundles against their schemas (app/schemas),
// the display view (lib/funnel.ts funnelView, lensView) for every area kind, coordinator ruling 4 (the modelled Pencils
// stage never shows unless its test passed), the generated documents' funnel lines, and the rule that no shipped
// funnel or lens bundle and no rendered funnel or lens text says "not available", "interim, uncolored" or the like
// (the observed stand-in's label is the only allow-listed disclaimer). Fixtures: tests/app/fixtures/f5 (synthetic,
// fixture: true); the same checks run on the shipped bundles under app/public/bundles/pa once the lanes write them.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import {
  OBSERVED_LABEL, STAGE_TEXT, STEP_IDS, areaPath, funnelView, lensView, municipalitiesFor, pencilsPassed, settingFor,
  type AreaKind, type FunnelArea, type FunnelIndex, type LensArea, type LensIndex, type PencilsArea, type PencilsIndex,
} from "../../app/lib/funnel.ts";
import type { PolicyId } from "../../app/lib/workspace.ts";
import { BANNED as DOC_BANNED, checkDoc, segsText, type Block } from "../../app/lib/outputs/doc.ts";
import { generate, makeCtx, type Bundles } from "../../app/lib/outputs/generate.ts";
import { bundles as realBundles } from "../../app/scripts/build-outputs.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const FIX = join(ROOT, "tests/app/fixtures/f5/bundles/pa");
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
  const a = J(fileOf(FIX, "funnel_geo", { kind: "county", id: "42003" })) as Record<string, unknown>;
  assert.deepEqual(validate(a, loadSchema("funnel-geo-area.schema.json"), "funnel-geo-area.schema.json"), []);
  const bad = structuredClone(a) as { bills: { hb2186: { settings: { official: { reach: string; fits: { steps: { q2: { basis: string } } } } } } } };
  bad.bills.hb2186.settings.official.reach = "interim";
  bad.bills.hb2186.settings.official.fits.steps.q2.basis = "guess";
  assert.equal(validate(bad, loadSchema("funnel-geo-area.schema.json"), "funnel-geo-area.schema.json").length, 2);
  const lens = J(fileOf(FIX, "lenses", { kind: "state", id: "42" })) as { results: { hb2186: { settings: { official: { strip: { outcome: string }[] } } } } };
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
    if (s.li) v(s.li, "lenses-index.schema.json", "lenses/index.json");
    assert.equal(s.fi.fixture, !s.shipped, `${s.name}: fixture flag`);
    assert.equal(s.pi.fixture, !s.shipped, `${s.name}: pencils fixture flag`);
    for (const a of areasOf(s.fi)) {
      const fa = J(fileOf(s.dir, "funnel_geo", a)) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      v(fa, "funnel-geo-area.schema.json", areaPath(a));
      v(pa, "pencils-area.schema.json", `pencils ${areaPath(a)}`);
      assert.equal(fa.kind, a.kind); assert.equal(fa.id, a.id);
      if (s.li) { const la = J(fileOf(s.dir, "lenses", a)); v(la, "lenses-area.schema.json", `lenses ${areaPath(a)}`); }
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
          if (a.kind === "municipality") assert.equal(b.likely_built.basis, "shared_from_county");
        }
      }
    }
  }
});

test("no funnel, Pencils or lens bundle file holds a banned phrase, dash or banned word", () => {
  const files = [...walk(join(FIX)), ...["funnel_geo", "pencils", "lenses"].flatMap((d) => walk(join(SHIP, d)))];
  assert.ok(files.length >= 30);
  const probs = files.flatMap((f) => screenProblems(readFileSync(f, "utf8"), relative(ROOT, f)));
  assert.deepEqual(probs, []);
});

const POLICIES: PolicyId[] = ["current", "hb2186", "sb1346", "hb2185", "hb2155", "middle", "tod"];
const passed = (pi: PencilsIndex): PencilsIndex => ({ ...pi, status: "passed", tranche: "A", pass_record: "validation/builder_econ/e193/result_A.json" });

test("every area kind shows the four stages with plain labels, ranges, step rows with basis labels and a source on each", () => {
  for (const s of sets()) {
    const kinds = new Set<AreaKind>();
    for (const a of areasOf(s.fi)) {
      const fa = J(fileOf(s.dir, "funnel_geo", a)) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      for (const bill of Object.keys(s.fi.bills)) {
        for (const key of Object.keys(fa.bills[bill as "hb2186"]!.settings)) {
          const pick = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: bill as PolicyId, settingKey: key, paths: { funnel: "f", pencils: "p" } });
          assert.ok(pick.ok, `${areaPath(a)} ${bill}`);
          const st = pick.view.stages;
          assert.deepEqual(st.map((x) => x.id), ["unlocked", "fits", "pencils", "built"]);
          assert.equal(st[0]!.label, "Homes the bill allows");
          assert.equal(st[1]!.label, "Homes that fit on the land");
          assert.equal(st[3]!.label, "Homes likely to be built in five years");
          assert.equal(st[1]!.rows.length, 6);
          assert.deepEqual(st[1]!.rows.map((r) => r.name), ["deed rules", "room on the lot", "flood zone", "historic district review", "sewer", "protected land"]);
          for (const r of st[1]!.rows.filter((x) => x.applies)) assert.ok(r.basis.length > 0 && /80% range/.test(r.text), `${areaPath(a)} ${r.id}`);
          for (const x of st) assert.ok(x.src.length > 3, `${areaPath(a)} ${x.id}: no source`);
          const reached = fa.bills[bill as "hb2186"]!.settings[key]!.reach !== "not_reached";
          if (reached) for (const x of [st[0]!, st[1]!, st[3]!]) assert.match(x.headline, /homes \(80% range [\d,]+ to [\d,]+\)/);
          else assert.equal(st[0]!.headline, "0 homes");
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
      const fa = J(fileOf(s.dir, "funnel_geo", a)) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      const view = (pi: PencilsIndex) => { const p = funnelView({ index: s.fi, area: fa, pIndex: pi, pArea: pa, policy: "hb2186", settingKey: "official", paths: { funnel: "f", pencils: "p" } }); assert.ok(p.ok); return p.view.stages[2]!; };
      for (const pi of [{ ...s.pi, status: "not_passed" as const, tranche: null, pass_record: null }, { ...passed(s.pi), pass_record: null }, { ...passed(s.pi), tranche: null }]) {
        const st = view(pi);
        assert.equal(st.label, OBSERVED_LABEL);
        assert.equal(st.observed, true);
        assert.equal(st.homes, null);
        assert.ok(!JSON.stringify(st).includes(STAGE_TEXT.pencils.label), "the modelled label shows");
        assert.ok(!/80% range/.test(st.headline), "a modelled range shows");
        assert.match(st.headline, new RegExp(`${s.pi.observed.first_year} to ${s.pi.observed.last_year}`));
      }
      if (pa.modelled?.bills.hb2186) {
        const st = view(passed(s.pi));
        assert.equal(st.label, STAGE_TEXT.pencils.label);
        assert.equal(st.observed, false);
        assert.match(st.headline, /80% range/);
      }
    }
  }
  assert.equal(OBSERVED_LABEL, "Where small buildings were permitted in the last five years (observed, not a model estimate)");
});

test("rendered funnel and lens text: no banned phrase (only the observed label allowed), no dash, no banned word, for every area, policy, setting and Pencils status", () => {
  const probs: string[] = [];
  let n = 0;
  for (const s of sets()) {
    for (const a of areasOf(s.fi)) {
      const fa = J(fileOf(s.dir, "funnel_geo", a)) as FunnelArea;
      const pa = J(fileOf(s.dir, "pencils", a)) as PencilsArea;
      const la = s.li ? J(fileOf(s.dir, "lenses", a)) as LensArea : null;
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
      const la = J(fileOf(s.dir, "lenses", a)) as LensArea;
      for (const [policy, r] of Object.entries(la.results)) for (const key of Object.keys(r!.settings)) {
        const v = lensView({ area: la, index: s.li, policy: policy as PolicyId, settingKey: key, path: "x" });
        assert.ok(v.ok);
        assert.deepEqual(v.lenses.map((l) => l.name), ["Rules", "Site", "Market", "Money", "Builder"]);
        for (const l of v.lenses) {
          assert.ok(["clear", "a partial barrier", "a barrier", "limited"].includes(l.word), `${l.name}: ${l.word}`);
          if (l.outcome === "limited") assert.ok(l.basis);
          for (const c of l.checks) if (!c.used) assert.ok(c.reason && c.reason.length > 10, `${c.id}: no reason`);
        }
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
  const fa = J(fileOf(FIX, "funnel_geo", a)) as FunnelArea;
  const pa = J(fileOf(FIX, "pencils", a)) as PencilsArea;
  const v = (key: string, changed: boolean) => { const p = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: "hb2186", settingKey: key, changed, paths: { funnel: "f", pencils: "p" } }); assert.ok(p.ok); return p.view; };
  assert.equal(v("adu_min_800", true).setting, "adu_min_800");
  assert.ok(v("adu_min_800", true).notes.some((n) => /full model run at your settings/.test(n)));
  assert.ok(v("official", true).notes.some((n) => /official settings/.test(n)));
  assert.ok(!v("official", false).notes.some((n) => /official settings/.test(n)));
  const cur = funnelView({ index: s.fi, area: fa, pIndex: s.pi, pArea: pa, policy: "current", settingKey: "official", paths: { funnel: "f", pencils: "p" } });
  assert.ok(!cur.ok && /Choose a bill/.test(cur.message));
});

test("municipality pick: by county, by district membership, all at state level", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  assert.deepEqual(municipalitiesFor(s.fi, { kind: "county", id: "42001" }).map((m) => m.id), ["4200100116", "4200102928"]);
  assert.deepEqual(municipalitiesFor(s.fi, { kind: "senate", id: "037" }).map((m) => m.id), ["4200300724"]);
  assert.equal(municipalitiesFor(s.fi, { kind: "state", id: null }).length, s.fi.areas.municipality.length);
});

test("generated documents: the funnel lines read the per-area files, pass the number check, and hold no banned phrase", () => {
  const s = sets().find((x) => x.name === "fixtures")!;
  for (const geo of [{ kind: "county" as const, id: "42003" }, { kind: "house" as const, id: "012" }, { kind: "state" as const, id: null }]) {
    const a = { kind: geo.kind, id: geo.id ?? "42" };
    const rel = (what: string) => relative(ROOT, fileOf(FIX, what, a));
    const f5: NonNullable<Bundles["f5"]> = {
      fi: s.fi, fa: J(fileOf(FIX, "funnel_geo", a)) as FunnelArea, pi: s.pi, pa: J(fileOf(FIX, "pencils", a)) as PencilsArea, la: J(fileOf(FIX, "lenses", a)) as LensArea,
      paths: { fi: relative(ROOT, join(FIX, "funnel_geo/index.json")), fa: rel("funnel_geo"), pi: relative(ROOT, join(FIX, "pencils/index.json")), pa: rel("pencils"), la: rel("lenses") },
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
      const funnelPart = text.slice(text.indexOf("From homes allowed"), text.indexOf("protected land") + 200);
      assert.deepEqual(screenProblems(funnelPart, `${geo.kind} ${policy} funnel lines`), []);
      assert.ok(!/interim, uncolored/.test(blocks), `${geo.kind} ${policy}: the lens line quotes the interim strip`);
      for (const w of DOC_BANNED) assert.doesNotMatch(text, w);
    }
  }
});

test("the phrase check catches the legacy wording it exists to remove, and allows only the observed label", () => {
  assert.ok(screenProblems("Fits: not available: the published model does not report this stage", "x").length > 0);
  assert.ok(screenProblems("Money interim, uncolored", "x").length > 0);
  assert.ok(screenProblems("Pencils: not a model estimate", "x").length > 0);
  assert.deepEqual(screenProblems(`${OBSERVED_LABEL}: 12 buildings`, "x"), []);
});
