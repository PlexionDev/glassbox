/**
 * The freeze-5 lens bundle (F5-FUNNEL-PLAN.md section 3.4, checks L1 to L4; app/public/bundles/pa/lenses), written
 * before any bundle result existed.
 *
 * L1: the bundle recomputes identically from the same stored runs (run when outputs/levers holds them).
 * L2: no lens green with a red check; Money never green with a debt coverage below 1 that it uses; Builder never green
 *     with a margin below 0 that it uses; under the fallback basis neither figure is used.
 * L3: complete: every area of the funnel index has a file; every state, county and district file holds every policy
 *     and setting of the index, every municipal file each bill at its official setting; five lenses per result, in
 *     order, each colored or "limited" with its named basis; Money and Builder on the fallback label; every check not
 *     used gives its reason; no shipped lens file holds "interim", "uncolored" or "not assessed".
 * L4: every figure is anchored: its source names the file and the JSON Pointers it was read from, every pointer
 *     resolves, and the figure is the value the anchor gives (direct, a ratio, or a homes-weighted mean that lies
 *     within the counties' values). Revised on review (2026-11-11): every used check has an anchor; every figure is
 *     recomputed exactly from its anchors (loopholes, capacity, substitution, the homes-weighted means), and every
 *     rolled-up check's shares of homes, its mixed marker and its majority color are recomputed from the counties.
 * Review ruling 1: a "no bottleneck" sentence names each limited Rules, Money or Builder lens and every one of their
 * checks that reads as a barrier.
 * The fallback machinery (reviewLenses with moneyBuilder "fallback") is tested on the synthetic fixture run always.
 */

import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { colorOf, FALLBACK_CHECKS, FALLBACK_LABEL, reviewLenses, type Block, type Product } from "../src/lenses.ts";
import { loadRegister } from "../src/thresholds.ts";
import { bottleneckOf, buildF5, COLOR_WORD, f5Inputs, FIVE_YEAR_REASON, MARKET_LABEL, NOT_REACHED_LABEL, nodash, percents, plainValue, r4, serialize } from "../src/f5.ts";
import type { Check, Color } from "../src/thresholds.ts";
import { leverSubsidies } from "../src/cli.ts";
import { decodeLensArea } from "../src/lensFormat.ts";
import { pack, PACKED_SCHEMA } from "../src/f5pack.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const ROOT = resolve(PKG, "../..");
const BUNDLE = join(ROOT, "app/public/bundles/pa/lenses");
const FUNNEL = join(ROOT, "app/public/bundles/pa/funnel_geo");
// the stored lever runs: where lever-grid.ts writes them, or a copy kept beside the lens outputs
const RUNS = [join(ROOT, "outputs/levers"), join(ROOT, "outputs/lenses/levers")].find((d) => existsSync(join(d, "official_current/run_42.json"))) ?? join(ROOT, "outputs/levers");
/** A file an anchor names, on disk: runs under outputs/levers/ are read from RUNS. */
const onDisk = (f: string) => (f.startsWith("outputs/levers/") ? join(RUNS, f.slice("outputs/levers/".length)) : join(ROOT, f));
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const reg = loadRegister();
const SHIPPED = existsSync(join(BUNDLE, "index.json"));
const LENSES = ["rules", "site", "market", "money", "builder"];
const LAYER = ["money.loan_type", "money.dscr", "money.ltv", "money.thin_comps", "builder.margin", "builder.vs_single_family", "builder.approval_time", "builder.code_cost_jump"];
// The copy guide's words, built from parts so the package's own rules check does not read them here.
const w = (...p: string[]) => p.join("");
const WORDS = new RegExp([w("eng", "ine"), w("pre", "dict"), w("algo", "rithm"), w("sma", "rt"), w("propri", "etary"), w("guaran", "tee"), w("mag", "ic"), w("black", " box"), w("ai-pow", "ered"), w("compet", "itor"), w("outr", "each"), w("eng", "ineer")].join("|"), "i");
const SCREEN = [/interim/i, /uncolou?red/i, /not assessed/i, /not available/i, /not yet available/i, /coming later/i, /not graded/i, /not a model estimate/i];

interface Strip { lens: string; outcome: string; basis: string; basis_label?: string; fragile: boolean }
interface Chk { lens: string; id: string; label: string; outcome: string; value: number | string | null; units: string; band: string; source: string; used: boolean; not_used_reason?: string; county_value?: boolean }
interface Res { strip: Strip[]; bottleneck: { lens: string | null; text: string }; checks: Chk[] }
interface Area { schema_version: string; kind: string; id: string; name: string; results: Record<string, { settings: Record<string, Res> }> }

function areas(): { kind: string; id: string }[] {
  const fi = J(join(FUNNEL, "index.json")).areas;
  return [{ kind: "state", id: "42" }, ...fi.county.map((id: string) => ({ kind: "county", id })), ...fi.house.map((id: string) => ({ kind: "house", id })),
    ...fi.senate.map((id: string) => ({ kind: "senate", id })), ...fi.municipality.map((m: { id: string }) => ({ kind: "municipality", id: m.id }))];
}
// the shipped files are packed (D-410); every check below reads them through the app's own reader
function* shipped(): Generator<{ path: string; area: Area }> { for (const a of areas()) { const p = join(BUNDLE, a.kind, `${a.id}.json`); yield { path: p, area: decodeLensArea<Area>(J(p)) }; } }
function* results(area: Area): Generator<{ policy: string; key: string; r: Res }> { for (const [policy, x] of Object.entries(area.results)) for (const [key, r] of Object.entries(x.settings)) yield { policy, key, r }; }
function walk(dir: string, out: string[] = []): string[] {
  for (const n of readdirSync(dir)) { const p = join(dir, n); if (statSync(p).isDirectory()) walk(p, out); else if (n.endsWith(".json")) out.push(p); }
  return out;
}

// ---------------------------------------------------------------- the fallback machinery (always)

test("fallback basis: Money and Builder colored only from the checks that do not need the layer, basis limited", () => {
  const products = J(join(PKG, "results.json")).products as Record<string, Product>;
  const run = J(join(PKG, "fixtures/run/synthetic_run_42.json"));
  const law = { reach: J(join(PKG, "fixtures/law/reach.json")), loopholes: J(join(PKG, "fixtures/law/loopholes.json")), durability: null };
  const b: Block = { id: "t.adu", run: "t", block: "adu_benchmark", kind: "scenario", label: "ADU benchmark", product: "adu" };
  const interim = reviewLenses(run, law, reg, b, products);
  const fb = reviewLenses(run, law, reg, b, products, [], null, { moneyBuilder: "fallback" });
  assert.equal(fb.length, interim.length);
  for (const r of fb) for (const l of r.lenses) {
    if (l.id !== "money" && l.id !== "builder") { assert.deepEqual(l, interim[fb.indexOf(r)]!.lenses.find((x) => x.id === l.id)); continue; }
    assert.equal(l.basis, "limited");
    for (const c of l.checks) {
      if (c.view === "not_applicable") continue;
      if (FALLBACK_CHECKS.has(c.id)) assert.notEqual(c.view, "interim_uncolored", c.id);
      else assert.equal(c.view, "not_used", `${r.id} ${c.id}`);
      if (c.view === "colored") assert.ok(FALLBACK_CHECKS.has(c.id), c.id);
    }
  }
  assert.equal(FALLBACK_LABEL, "limited: does not test whether the building pays");
});

test("bottleneck text: earliest red lens, most severe of several, none; no digit", () => {
  const L = (id: string, outcome: string, severity: number) => ({ id, name: id[0]!.toUpperCase() + id.slice(1), outcome: outcome as "red", severity,
    checks: [{ lens: id, id: `${id}.x`, label: "A check.", outcome, value: 1, units: "share", band: "", source: "x", used: true }] as Chk[] as never });
  assert.deepEqual(bottleneckOf([L("rules", "green", 0), L("site", "red", 1), L("market", "red", 1)]).lens, "site");
  assert.deepEqual(bottleneckOf([L("rules", "red", 0.2), L("site", "red", 0.5)]).lens, "site");
  assert.equal(bottleneckOf([L("rules", "green", 0)]).lens, null);
  for (const t of [bottleneckOf([L("rules", "red", 1)]).text, bottleneckOf([L("rules", "yellow", 0)]).text]) assert.doesNotMatch(t, /\d/);
  assert.equal(nodash("50–80%."), "50 to 80%.");
  assert.equal(nodash("Homes against households, 2027–2031"), "Homes against households, 2027 to 2031");
  assert.equal(r4(-0.00001), 0);
  const M = (id: string, outcome: string, used: string) => ({ id, name: id[0]!.toUpperCase() + id.slice(1), outcome: outcome as "red", basis: "limited", severity: 0,
    checks: [{ lens: id, id: `${id}.x`, label: "Can a local buyer finance it", outcome: used, value: 1, units: "share", band: "", source: "x", used: true }] as Chk[] as never });
  const t = bottleneckOf([L("rules", "green", 0), M("money", "limited", "red"), M("builder", "limited", "green")]).text;
  assert.match(t, /Money and Builder are limited \(they do not test whether the building pays\), so a bottleneck there cannot be named; one of their checks reads as a barrier: Can a local buyer finance it\./);
  assert.deepEqual(percents({ red: 0.333, yellow: 0.333, green: 0.334 }), { red: 33, yellow: 33, green: 34 });
  assert.equal(plainValue("builder.value_gap", -0.0998), "value exceeds cost by 10.0% of value");
  assert.equal(plainValue("market.long_range", "false"), "no likely surplus in the 2030s");
});

// ---------------------------------------------------------------- the shipped bundle (once written)

test("L3: every area has a file holding every policy and setting; five lenses each colored or limited with its basis", { skip: !SHIPPED && "no shipped lens bundle yet" }, () => {
  const idx = J(join(BUNDLE, "index.json"));
  assert.equal(idx.fixture, false);
  assert.equal(idx.register, reg.version);
  const pencils = J(join(ROOT, "app/public/bundles/pa/pencils/index.json"));
  if (pencils.status !== "passed") assert.equal(idx.money_builder_basis, "fallback");
  const want = Object.entries(idx.results as Record<string, { settings: string[] }>);
  let n = 0;
  for (const { path, area } of shipped()) {
    assert.ok(path.endsWith(`${area.kind}/${area.id}.json`), path);
    if (area.kind === "municipality") assert.deepEqual(Object.keys(area.results), ["hb2186", "sb1346", "hb2185"], area.id);
    else for (const [p, s] of want) assert.deepEqual(Object.keys(area.results[p]?.settings ?? {}), s.settings, `${area.kind} ${area.id} ${p}`);
    for (const { policy, key, r } of results(area)) {
      n++;
      const at = `${area.kind} ${area.id} ${policy} ${key}`;
      assert.deepEqual(r.strip.map((s) => s.lens), LENSES, at);
      for (const s of r.strip) {
        assert.ok(["green", "yellow", "red", "limited"].includes(s.outcome), at);
        if (s.basis !== "full" || s.outcome === "limited") assert.ok(s.basis_label && s.basis_label.length > 5, `${at} ${s.lens}: no named basis`);
        if (s.lens === "money" || s.lens === "builder") { assert.equal(s.basis, "limited", at); assert.equal(s.basis_label, FALLBACK_LABEL, at); }
        const outside = area.kind === "municipality" && r.checks.some((c) => c.id === "rules.reach" && /is outside the bill's reach$/.test(String(c.value)));
        if (s.lens === "market" && !outside) assert.ok(s.basis_label?.includes(MARKET_LABEL.replace(/^limited: /, "")), at);
        if (outside && (s.lens === "site" || s.lens === "market")) { assert.equal(s.outcome, "limited", at); assert.equal(s.basis_label, NOT_REACHED_LABEL, at); }
        if (area.kind === "municipality" && !outside && s.lens !== "rules" && s.lens !== "money" && s.lens !== "builder") assert.equal(s.basis, "county_value", at);
        assert.doesNotMatch(`${s.outcome} (${s.basis_label ?? ""})`.replace(FALLBACK_LABEL, ""), /^limited \(limited/, `${at} ${s.lens}: limited (limited`);
      }
      for (const c of r.checks) {
        assert.ok(LENSES.includes(c.lens) && c.id.startsWith(`${c.lens}.`), `${at} ${c.id}`);
        if (!c.used) assert.ok(c.not_used_reason && c.not_used_reason.length > 10, `${at} ${c.id}: no reason`);
        if (LAYER.includes(c.id)) { assert.equal(c.used, false, `${at} ${c.id}: a layer check is used on the fallback basis`); assert.equal(c.value, null); }
        if (c.id === "market.five_year_balance") { assert.equal(c.used, false); assert.ok([FIVE_YEAR_REASON, "Does not apply: the bill does not reach this municipality, so no county figure is shown."].includes(c.not_used_reason!), at); }
        const outsideM = area.kind === "municipality" && r.checks.some((x) => x.id === "rules.reach" && /is outside the bill's reach$/.test(String(x.value)));
        if (area.kind === "municipality" && c.lens !== "rules") { if (outsideM) { assert.equal(c.value, null); assert.match(c.not_used_reason!, /^Does not apply/); } else assert.equal(c.county_value, true, `${at} ${c.id}`); }
        if (c.id === "rules.reach" && area.kind !== "state" && c.used) { assert.match(c.label, /this area \(funnel reading\)/); assert.match(c.source, /^app\/public\/bundles\/pa\/funnel_geo\//); }
        assert.doesNotMatch(c.band + (c.not_used_reason ?? ""), /colour/, `${at} ${c.id}: one spelling (color)`);
      }
      assert.ok(r.bottleneck.text.length > 10 && (r.bottleneck.lens === null || LENSES.includes(r.bottleneck.lens)), at);
    }
  }
  assert.ok(n > 2880, `only ${n} results`);
});

test("no shipped lens file holds interim, uncolored, not assessed, another screen-banned phrase, a dash, a banned word or a decision code", { skip: !SHIPPED && "no shipped lens bundle yet" }, () => {
  const bad: string[] = [];
  for (const f of walk(BUNDLE)) {
    const t = readFileSync(f, "utf8");
    for (const re of SCREEN) if (re.test(t)) bad.push(`${f}: ${re}`);
    if (WORDS.test(t)) bad.push(`${f}: banned word ${WORDS.exec(t)![0]}`);
    if (/[–—]/.test(t)) bad.push(`${f}: dash`);
    if (/\b[DE]-\d{3}\b/.test(t)) bad.push(`${f}: decision code`);
  }
  assert.deepEqual(bad.slice(0, 10), []);
});

test("L2: no lens green with a red check; Money and Builder never green against a debt coverage below 1 or a margin below 0 they use", { skip: !SHIPPED && "no shipped lens bundle yet" }, () => {
  const RANK: Record<string, number> = { green: 0, yellow: 1, red: 2 };
  const fallback = J(join(BUNDLE, "index.json")).money_builder_basis === "fallback";
  let rolled = 0, qualified = 0;
  for (const { area } of shipped()) for (const { policy, key, r } of results(area)) {
    const at = `${area.kind} ${area.id} ${policy} ${key}`;
    for (const s of r.strip) {
      const used = r.checks.filter((c) => c.lens === s.lens && c.used);
      if (s.outcome === "green") assert.ok(!used.some((c) => c.outcome !== "green"), `${at} ${s.lens}: green with a yellow or red check`);
      // ruling 1: on the fallback basis Money and Builder are limited, never colored; the money and margin clauses
      // below are then moot (they could only bite on a colored lens)
      if (fallback && (s.lens === "money" || s.lens === "builder")) assert.equal(s.outcome, "limited", `${at} ${s.lens}: colored on the fallback basis`);
      else if (used.length) assert.equal(s.outcome, used.reduce((w, c) => (RANK[c.outcome]! > RANK[w]! ? c.outcome : w), "green"), `${at} ${s.lens}: not its worst check`);
      else assert.equal(s.outcome, "limited", `${at} ${s.lens}`);
    }
    const dscr = r.checks.find((c) => c.id === "money.dscr"), margin = r.checks.find((c) => c.id === "builder.margin");
    const money = r.strip.find((s) => s.lens === "money")!, builder = r.strip.find((s) => s.lens === "builder")!;
    if (dscr?.used && typeof dscr.value === "number" && dscr.value < 1) assert.notEqual(money.outcome, "green", `${at}: Money green with debt coverage below 1`);
    if (margin?.used && typeof margin.value === "number" && margin.value < 0) assert.notEqual(builder.outcome, "green", `${at}: Builder green with margin below 0`);
    // ruling 2: a rolled-up check states the homes behind each color and the color rule
    if (area.kind === "state" || area.kind === "house" || area.kind === "senate") for (const c of r.checks) if (c.used && /homes-weighted by/.test(c.source)) {
      rolled++;
      assert.match(c.band, /Across the counties, homes-weighted: \d+% of homes (clear|a partial barrier|a barrier)|This area lies in one county/, `${at} ${c.id}: no shares`);
      assert.match(c.band, /the color is the one that holds the most homes|lies in one county/i, `${at} ${c.id}: no color rule`);
    }
    const red = r.strip.filter((s) => s.outcome === "red").map((s) => s.lens);
    assert.ok(red.length ? red.includes(r.bottleneck.lens!) : r.bottleneck.lens === null, `${at}: bottleneck ${r.bottleneck.lens}`);
    // review ruling 1: no "no bottleneck" sentence hides a limited Rules, Money or Builder lens or a barrier inside it
    if (r.bottleneck.lens === null) for (const s of r.strip) if (["rules", "money", "builder"].includes(s.lens) && (s.outcome === "limited" || s.basis === "limited")) {
      const name = s.lens[0]!.toUpperCase() + s.lens.slice(1);
      assert.match(r.bottleneck.text, new RegExp(`\\b${name}\\b`), `${at}: ${name} limited, not named in the bottleneck sentence`);
      for (const c of r.checks.filter((x) => x.lens === s.lens && x.used && x.outcome === "red")) assert.ok(r.bottleneck.text.includes(c.label.replace(/\.$/, "")), `${at}: ${c.id} reads as a barrier, not named`);
      qualified++;
    }
  }
  assert.ok(rolled > 1000, `only ${rolled} rolled-up checks`);
  assert.ok(qualified > 1000, `only ${qualified} qualified no-bottleneck sentences`);
});

/** JSON Pointer with "*" for every array element (or object member); %20 in a token is a space. */
function resolveAll(doc: unknown, ptr: string): unknown[] {
  let cur: unknown[] = [doc];
  for (const raw of ptr.split("/").slice(1)) {
    const t = decodeURIComponent(raw).replace(/~1/g, "/").replace(/~0/g, "~");
    cur = cur.flatMap((x) => (t === "*" ? (Array.isArray(x) ? x : x && typeof x === "object" ? Object.values(x) : []) : x && typeof x === "object" && t in (x as object) ? [(x as Record<string, unknown>)[t]] : []));
  }
  return cur;
}

/** The (file, pointer) pairs of a source: a pointer with no file before it belongs to the last file named. */
function anchorsOf(src: string): { file: string; ptr: string }[] {
  const out: { file: string; ptr: string }[] = [];
  let file = "";
  for (const m of src.matchAll(/([A-Za-z0-9_.\/*-]+\.json)?#(\/[^\s;,()]*)/g)) { if (m[1]) file = m[1]; out.push({ file, ptr: m[2]! }); }
  return out;
}

const CHECKS = new Map<string, Check>(reg.lenses.flatMap((l) => l.checks.map((c) => [c.id, c] as const)));
const num = (x: unknown) => (typeof x === "number" && Number.isFinite(x) ? x : null);
/** The color of a county value under the register (numeric or categorical). */
function colorFor(c: Check, v: number | string): Color | null {
  if (c.rule.kind === "numeric") return typeof v === "number" ? colorOf(c, v) : null;
  for (const col of ["green", "yellow", "red"] as Color[]) if ((((c.rule as unknown as Record<string, unknown>)[col] as unknown[] | undefined) ?? []).map(String).includes(String(v))) return col;
  return null;
}
// geoid -> value for a pointer over an array of counties (or district parts), the array then a star then the field
function byGeoid(doc: unknown, ptr: string): Map<string, unknown> {
  const k = ptr.indexOf("/*/");
  const arr = resolveAll(doc, ptr.slice(0, k))[0] as Record<string, unknown>[];
  return new Map(arr.map((x) => [String(x["geoid"]), resolveAll(x, ptr.slice(k + 2))[0]]));
}

test("L4: every figure is anchored to the file and JSON Pointers it was read from, and the anchor gives the figure", { skip: !SHIPPED && "no shipped lens bundle yet", timeout: 1_800_000 }, () => {
  // the distinct (source, value, band, outcome) per run file, so each run is read once
  const groups = new Map<string, Map<string, { c: Chk; kind: string }>>();
  let figures = 0, used = 0;
  for (const { area } of shipped()) for (const { r } of results(area)) for (const c of r.checks) {
    if (c.used) { used++; assert.match(c.source, /\.json#\//, `${area.kind} ${area.id} ${c.id}: a used check without an anchor (${c.source})`); }
    if (c.value === null && !c.used) continue;
    if (/^levers\/\*\.yaml/.test(c.source)) { assert.equal(c.id, "money.subsidy_layers"); continue; }
    if (c.not_used_reason?.startsWith("Does not apply")) continue;
    figures++;
    const src = c.source.replace(/^statewide reading: /, "");
    const run = anchorsOf(src).find((x) => x.file.startsWith("outputs/levers/"))?.file ?? "";
    if (!groups.has(run)) groups.set(run, new Map());
    const k = JSON.stringify([src, c.value, c.band, c.outcome, c.id]);
    if (!groups.get(run)!.has(k)) groups.get(run)!.set(k, { c: { ...c, source: src }, kind: area.kind });
  }
  assert.ok(figures > 10000 && used > 10000, `only ${figures} figures, ${used} used checks`);
  const levers = J(join(ROOT, "app/public/bundles/pa/levers.json")).runs as Record<string, { sha256: string }>;
  const small = new Map<string, unknown>();
  const load = (f: string) => { if (!small.has(f)) small.set(f, existsSync(onDisk(f)) ? J(onDisk(f)) : null); return small.get(f); };
  let checked = 0, skipped = 0;
  const eq = (c: Chk, v: number | string | null, why: string) => assert.deepEqual(c.value, plainValue(c.id, typeof v === "number" ? r4(v) : v), `${c.id}: ${String(c.value)} is not ${String(v)} (${why}) at ${c.source}`);
  for (const [runFile, m] of groups) {
    let runDoc: unknown = null;
    if (runFile) {
      if (!existsSync(onDisk(runFile))) { skipped += m.size; continue; }
      const bytes = readFileSync(onDisk(runFile));
      const id = /^outputs\/levers\/([^/]+)\/run_42\.json$/.exec(runFile)![1]!;
      assert.equal(createHash("sha256").update(bytes).digest("hex"), levers[id]!.sha256, `${runFile}: not the stored run levers.json names`);
      runDoc = JSON.parse(bytes.toString("utf8"));
    }
    const docOf = (f: string) => { const d = f === runFile ? runDoc : load(f); assert.ok(d !== null, `${f}: missing`); return d; };
    const one = (f: string, ptr: string) => { const v = resolveAll(docOf(f), ptr); assert.ok(v.length > 0, `${f}#${ptr} does not resolve`); return v[0]; };
    for (const { c } of m.values()) {
      const src = c.source, as = anchorsOf(src);
      for (const a of as) assert.ok(resolveAll(docOf(a.file), a.ptr).length > 0, `${a.file}#${a.ptr} does not resolve (${c.id})`);
      checked++;
      const chk = CHECKS.get(c.id)!;
      const map = /, where (\S+) reads (.+)$/.exec(src);
      if (map) { assert.equal(one(as[0]!.file, as[0]!.ptr), map[1]); assert.equal(c.value, map[2]); continue; }
      if (/homes-weighted by/.test(src)) {
        // a roll-up: the exact homes-weighted mean, the shares of homes behind each color, the mixed marker, the majority
        const [head, wpart] = src.split("; homes-weighted by ");
        const ha = anchorsOf(head!), wa = anchorsOf(wpart!);
        const vals = byGeoid(docOf(ha[0]!.file), ha[0]!.ptr);
        const den = ha[1] ? (ha[1].ptr.includes("/*/") ? byGeoid(docOf(ha[1].file), ha[1].ptr) : one(ha[1].file, ha[1].ptr)) : null;
        const homes = byGeoid(docOf(wa[wa.length - 1]!.file), wa[wa.length - 1]!.ptr);
        const weight = new Map<string, number>();
        if (wa.length === 2) { for (const [g, sh] of byGeoid(docOf(wa[0]!.file), wa[0]!.ptr)) if (homes.has(g)) weight.set(g, (num(sh) ?? 0) * Math.max(0, num(homes.get(g)) ?? 0)); }
        else for (const [g, h] of homes) weight.set(g, Math.max(0, num(h) ?? 0));
        const rows: { w: number; v: number | string }[] = [];
        for (const [g, w] of weight) {
          if (!(w > 0)) continue;
          let v: unknown = vals.get(g);
          if (v === undefined || v === null) continue;
          if (typeof v === "boolean") v = String(v);
          if (typeof v === "number") { const d = den instanceof Map ? num(den.get(g)) : num(den); if (den !== null) { if (!d) continue; v = v / d; } else if (head!.includes(" less one")) v = v - 1; }
          rows.push({ w, v: v as number | string });
        }
        assert.ok(rows.length, `${c.id}: no county with homes and an input at ${src}`);
        const tot = rows.reduce((a, x) => a + x.w, 0);
        const mean = rows.every((x) => typeof x.v === "number") ? rows.reduce((a, x) => a + (x.v as number) * x.w, 0) / tot : null;
        if (!c.used) { eq(c, mean ?? (new Set(rows.map((x) => String(x.v))).size === 1 ? rows[0]!.v : null), "homes-weighted mean"); continue; }
        eq(c, mean, "homes-weighted mean");
        const sh: Record<Color, number> = { green: 0, yellow: 0, red: 0 };
        for (const x of rows) { const col = colorFor(chk, x.v); if (col) sh[col] += x.w / tot; }
        const maj = (["red", "yellow", "green"] as Color[]).reduce((b, k) => (sh[k] > sh[b] + 1e-12 ? k : b), "red" as Color);
        assert.equal(c.outcome, maj, `${c.id}: not the color holding the most homes at ${src}`);
        if (rows.length === 1) { assert.match(c.band, /lies in one county/); continue; }
        const r3 = (x: number) => +x.toFixed(3);
        const pc = percents({ red: r3(sh.red), yellow: r3(sh.yellow), green: r3(sh.green) });
        for (const k of ["red", "yellow", "green"] as Color[]) if (pc[k] > 0) assert.ok(c.band.includes(`${pc[k]}% of homes ${COLOR_WORD[k]}`), `${c.id}: share ${k} ${pc[k]}% not in "${c.band}"`);
        assert.equal(/Mixed:/.test(c.band), sh.red >= reg.rollup.mixed_marker.red_share_at_least, `${c.id}: mixed marker`);
        assert.equal(/homes-weighted mean/.test(c.band), c.value !== null, `${c.id}: mean sentence`);
        continue;
      }
      const v = as.map((a) => one(a.file, a.ptr));
      switch (c.id) {
        case "rules.reach": {
          const rows = resolveAll(docOf(as[0]!.file), as[0]!.ptr.replace(/\/\*\/covered$/, ""))[0] as { covered: string; examples?: string[] }[];
          const named = rows.filter((x) => x.examples?.length);
          eq(c, named.some((x) => x.covered === "n") ? "some not reached" : named.some((x) => x.covered === "uncertain") ? "some uncertain" : "all reached", "reach rows");
          break;
        }
        case "rules.open_loopholes": {
          const stake = src.includes("at stake: none") ? 0 : as.filter((a) => /\/estimates\/\d+\/p50$/.test(a.ptr)).reduce((t, a) => t + (one(a.file, a.ptr) as number), 0);
          const inc = v[v.length - 1] as number;
          const open = (resolveAll(docOf(as[0]!.file), as[0]!.ptr) as string[]).filter((x) => x !== "closed").length;
          eq(c, open ? (inc > 0 ? stake / inc : 0) : 0, "homes at stake over added homes");
          break;
        }
        case "market.substitution": eq(c, (v[0] as number) / ((v[0] as number) + (v[1] as number)), "built anyway over all"); break;
        case "builder.capacity": eq(c, (v[0] as number) / 5 / (v[1] as number), "added a year over the recent pace"); break;
        case "site.teardown": eq(c, v[0] ? "replaces a home" : "adds to a lot", "product"); break;
        case "site.hazard_cost": eq(c, (v[0] as number) - 1, "multiplier less one"); break;
        default:
          if (as.length === 2) eq(c, (v[0] as number) / (v[1] as number), "ratio");
          else eq(c, typeof v[0] === "boolean" ? String(v[0]) : (v[0] as number | string), "direct");
      }
    }
  }
  assert.ok(checked > 0, "no anchor was checked");
  if (skipped) console.log(`L4: ${skipped} anchors into git-ignored outputs not checked here (files absent)`);
});

// one build from the stored runs, shared by L1 and the packed-format decode check (D-410)
let BUILT: ReturnType<typeof buildF5> | null = null;
const built = () => (BUILT ??= buildF5(f5Inputs(ROOT, RUNS, reg, leverSubsidies(ROOT))));
const NO_RUNS = !existsSync(join(RUNS, "official_current/run_42.json")) && "stored lever runs absent (outputs/levers or outputs/lenses/levers)";

test("L1: the bundle recomputes identically from the same stored runs", { skip: (!SHIPPED && "no shipped lens bundle yet") || NO_RUNS, timeout: 1_800_000 }, () => {
  const files = serialize(built());
  const disk = walk(BUNDLE).map((f) => f.slice(BUNDLE.length + 1)).sort();
  assert.deepEqual(disk, [...files.keys()].sort(), "the files on disk are not the files the build writes");
  const differ = [...files].filter(([k, v]) => readFileSync(join(BUNDLE, k), "utf8") !== v).map(([k]) => k);
  assert.deepEqual(differ.slice(0, 5), [], `${differ.length} files differ`);
});

// ---------------------------------------------------------------- the packed format (D-410)

/** The plain (f5-lenses-1) serialization the builder wrote before packing: the reference every decode must give. */
const plainText = (doc: unknown) => JSON.stringify(doc) + "\n";

test("packed format: the app's lens reader is this package's decoder, byte for byte (the two share no code)", () => {
  assert.equal(readFileSync(join(ROOT, "app/lib/lensFormat.ts"), "utf8"), readFileSync(join(PKG, "src/lensFormat.ts"), "utf8"), "app/lib/lensFormat.ts and src/lensFormat.ts differ: copy one onto the other");
});

test("packed format: pack then decode gives the plain file byte for byte (a synthetic area with lever settings); fields out of the builder's order are refused", () => {
  const docs: Record<string, any>[] = [];
  // a synthetic area: every check field form (number, string and null values; reason and county marks present and
  // absent), a source naming its run, and a second setting that repeats the first's checks
  const chk = (v: number | string | null, extra: Record<string, unknown>) => ({ lens: "site", id: "site.lot_fit", label: "Room on the lot.", outcome: v === null ? "not_used" : "green", value: v, units: "share", band: "b",
    source: "outputs/levers/adu_min_800/run_42.json#/eligible_lots/counties/3/lot_room_share/p50", used: v !== null, ...extra });
  const res = (checks: unknown[]) => ({ strip: LENSES.map((lens) => ({ lens, outcome: "limited", basis: "limited", basis_label: "x", fragile: false })), bottleneck: { lens: null, text: "t" }, checks });
  docs.push({ schema_version: "f5-lenses-1", kind: "county", id: "42999", name: "Synthetic", results: { hb2186: { settings: {
    official: res([chk(0.1234, {})]), adu_min_800: res([chk(0.5, {}), chk("adds to a lot", { county_value: true }), chk(null, { not_used_reason: "No input here: none." }), chk(-0.0001, { county_value: false })]),
    adu_min_400: res([chk(0.5, {})]) } } } });
  for (const d of docs) {
    const packed = JSON.parse(JSON.stringify(pack(d)));
    assert.equal(plainText(decodeLensArea(packed)), plainText(d), `${d.kind} ${d.id}`);
  }
  assert.throws(() => decodeLensArea({ schema_version: "f5-lenses-9" }), /unknown schema/);
  // a field order the decoder could not give back is refused (the hand-written fixtures put fragile before basis_label)
  const odd = JSON.parse(JSON.stringify(docs[0]));
  odd.results.hb2186.settings.adu_min_800.strip[0] = { lens: "rules", outcome: "limited", basis: "limited", fragile: false, basis_label: "x" };
  assert.throws(() => pack(odd), /unexpected strip fields/);
});

test("packed format: every shipped area file decodes to exactly the builder's values, for every area and run", { skip: (!SHIPPED && "no shipped lens bundle yet") || NO_RUNS, timeout: 1_800_000 }, () => {
  const b = built();
  let areasN = 0, results = 0, checks = 0;
  const bad: string[] = [];
  for (const [k, doc] of b.files) {
    const disk = J(join(BUNDLE, k));
    assert.equal(disk.schema_version, PACKED_SCHEMA, k);
    // byte for byte: so every figure, band and rounding on screen is the builder's own
    if (plainText(decodeLensArea(disk)) !== plainText(doc)) bad.push(k);
    areasN++;
    for (const x of Object.values(doc["results"] as Record<string, { settings: Record<string, { checks: unknown[] }> }>)) for (const r of Object.values(x.settings)) { results++; checks += r.checks.length; }
  }
  assert.deepEqual(bad.slice(0, 5), [], `${bad.length} area files decode differently from the build`);
  assert.equal(areasN, areas().length);
  console.log(`packed format: ${areasN} areas, ${results} results, ${checks} checks decode exactly to the build`);
});
