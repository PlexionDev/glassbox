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
 *     within the counties' values).
 * The fallback machinery (reviewLenses with moneyBuilder "fallback") is tested on the synthetic fixture run always.
 */

import { strict as assert } from "node:assert";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { FALLBACK_CHECKS, FALLBACK_LABEL, reviewLenses, type Block, type Product } from "../src/lenses.ts";
import { loadRegister } from "../src/thresholds.ts";
import { bottleneckOf, buildF5, f5Inputs, FIVE_YEAR_REASON, MARKET_LABEL, nodash, r4, serialize } from "../src/f5.ts";
import { leverSubsidies } from "../src/cli.ts";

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
function* shipped(): Generator<{ path: string; area: Area }> { for (const a of areas()) { const p = join(BUNDLE, a.kind, `${a.id}.json`); yield { path: p, area: J(p) as Area }; } }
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
        if (s.lens === "market") assert.ok(s.basis_label?.includes(MARKET_LABEL), at);
        if (area.kind === "municipality" && s.lens !== "rules" && s.lens !== "money" && s.lens !== "builder") assert.equal(s.basis, "county_value", at);
      }
      for (const c of r.checks) {
        assert.ok(LENSES.includes(c.lens) && c.id.startsWith(`${c.lens}.`), `${at} ${c.id}`);
        if (!c.used) assert.ok(c.not_used_reason && c.not_used_reason.length > 10, `${at} ${c.id}: no reason`);
        if (LAYER.includes(c.id)) { assert.equal(c.used, false, `${at} ${c.id}: a layer check is used on the fallback basis`); assert.equal(c.value, null); }
        if (c.id === "market.five_year_balance") { assert.equal(c.used, false); assert.equal(c.not_used_reason, FIVE_YEAR_REASON); }
        if (area.kind === "municipality" && c.lens !== "rules") assert.equal(c.county_value, true, `${at} ${c.id}`);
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
  let rolled = 0;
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
      assert.match(c.band, /Across the counties, homes-weighted: \d+% of homes (clear|a partial barrier|a barrier)/, `${at} ${c.id}: no shares`);
      assert.match(c.band, /the color is the one that holds the most homes/, `${at} ${c.id}: no color rule`);
    }
    const red = r.strip.filter((s) => s.outcome === "red").map((s) => s.lens);
    assert.ok(red.length ? red.includes(r.bottleneck.lens!) : r.bottleneck.lens === null, `${at}: bottleneck ${r.bottleneck.lens}`);
  }
  assert.ok(rolled > 1000, `only ${rolled} rolled-up checks`);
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
  for (const m of src.matchAll(/([A-Za-z0-9_.\/*-]+\.json)?#(\/[^\s;,]*)/g)) { if (m[1]) file = m[1]; out.push({ file, ptr: m[2]! }); }
  return out;
}

test("L4: every figure is anchored to the file and JSON Pointers it was read from, and the anchor gives the figure", { skip: !SHIPPED && "no shipped lens bundle yet" }, () => {
  // the distinct anchors with the figures they carry, grouped by their run file so each run is read once
  const groups = new Map<string, Map<string, { id: string; values: Set<number | string> }>>();
  let figures = 0;
  for (const { area } of shipped()) for (const { r } of results(area)) for (const c of r.checks) {
    if (c.value === null) continue;
    figures++;
    const src = c.source.replace(/^statewide reading: /, "");
    if (/^levers\/\*\.yaml/.test(src)) { assert.equal(c.id, "money.subsidy_layers"); continue; }
    const as = anchorsOf(src);
    assert.ok(as.length > 0 && as.every((x) => x.file), `${c.id}: no file and JSON Pointer in ${c.source}`);
    const run = as.find((x) => x.file.startsWith("outputs/levers/"))?.file ?? "";
    if (!groups.has(run)) groups.set(run, new Map());
    const m = groups.get(run)!;
    if (!m.has(src)) m.set(src, { id: c.id, values: new Set() });
    m.get(src)!.values.add(c.value);
  }
  assert.ok(figures > 10000, `only ${figures} figures`);
  const levers = J(join(ROOT, "app/public/bundles/pa/levers.json")).runs as Record<string, { sha256: string }>;
  const small = new Map<string, unknown>();
  const load = (f: string) => { if (!small.has(f)) small.set(f, existsSync(join(ROOT, f)) ? J(join(ROOT, f)) : null); return small.get(f); };
  let checked = 0, skipped = 0;
  for (const [runFile, m] of groups) {
    let runDoc: unknown = null;
    if (runFile) {
      if (!existsSync(onDisk(runFile))) { skipped += m.size; continue; }
      const bytes = readFileSync(onDisk(runFile));
      const id = /^outputs\/levers\/([^/]+)\/run_42\.json$/.exec(runFile)![1]!;
      assert.equal(createHash("sha256").update(bytes).digest("hex"), levers[id]!.sha256, `${runFile}: not the stored run levers.json names`);
      runDoc = JSON.parse(bytes.toString("utf8"));
    }
    for (const [src, { id, values }] of m) {
      const as = anchorsOf(src);
      const docs = as.map((x) => (x.file === runFile ? runDoc : load(x.file)));
      if (docs.some((d, k) => d === null && as[k]!.file.startsWith("outputs/"))) { skipped++; continue; }
      const got = as.map((x, k) => { assert.ok(docs[k] !== null, `${x.file}: a committed source is missing`); const v = resolveAll(docs[k], x.ptr); assert.ok(v.length > 0, `${x.file}#${x.ptr} does not resolve (${id})`); return v.map((y) => (typeof y === "boolean" ? String(y) : y)); });
      checked++;
      const head = src.split("; ")[0]!;
      for (const v of values) {
        if (as.length === 1 && !src.includes("*") && !src.includes(" less one")) {
          // a direct figure equals its anchor; a category read from a list (reach rows) only has to resolve
          const x = got[0]![0];
          const map = /, where (\S+) reads (.+)$/.exec(src);
          if (map) { assert.equal(x, map[1], `${id}: ${src}`); assert.equal(v, map[2], `${id}: ${src}`); continue; }
          if (typeof x === "number" || typeof x === "string") assert.ok(typeof x === "number" ? v === r4(x) : v === x, `${id}: ${v} is not ${String(x)} at ${src}`);
          else assert.equal(typeof v, "string", `${id}: a figure anchored to a list`);
        } else if (as.length === 2 && !src.includes("*") && / ÷ #/.test(src) && !src.includes(";") && !src.includes("five years")) {
          assert.equal(v, r4((got[0]![0] as number) / (got[1]![0] as number)), `${id}: ${v} at ${src}`);
        } else if (src.includes(" less one") && !src.includes("*")) {
          assert.equal(v, r4((got[0]![0] as number) - 1), `${id}: ${v} at ${src}`);
        } else if (src.includes("*") && typeof v === "number" && /homes-weighted by/.test(src)) {
          const a = got[0] as number[], b = / ÷ #/.test(head) ? got[1] as number[] : null;
          const vals = a.map((x, k) => (b ? x / (b.length === 1 ? b[0]! : b[k]!) : head.includes(" less one") ? x - 1 : x)).filter((x) => typeof x === "number" && Number.isFinite(x));
          assert.ok(vals.length && v >= r4(Math.min(...vals)) - 1e-4 && v <= r4(Math.max(...vals)) + 1e-4, `${id}: ${v} outside the counties' values at ${src}`);
        }
      }
    }
  }
  assert.ok(checked > 0, "no anchor was checked");
  if (skipped) console.log(`L4: ${skipped} anchors into git-ignored outputs not checked here (files absent)`);
});

test("L1: the bundle recomputes identically from the same stored runs", { skip: (!SHIPPED && "no shipped lens bundle yet") || (!existsSync(join(RUNS, "official_current/run_42.json")) && "stored lever runs absent (outputs/levers or outputs/lenses/levers)"), timeout: 1_800_000 }, () => {
  const files = serialize(buildF5(f5Inputs(ROOT, RUNS, reg, leverSubsidies(ROOT))));
  const disk = walk(BUNDLE).map((f) => f.slice(BUNDLE.length + 1)).sort();
  assert.deepEqual(disk, [...files.keys()].sort(), "the files on disk are not the files the build writes");
  const differ = [...files].filter(([k, v]) => readFileSync(join(BUNDLE, k), "utf8") !== v).map(([k]) => k);
  assert.deepEqual(differ.slice(0, 5), [], `${differ.length} files differ`);
});
