// D-317: the live-path block cache (cli/live-cache.ts). A cached block must come back bit for bit, and any changed input
// (a number's last bit, an array element, a file byte, a flag, the code) must miss the cache and recompute.
import assert from "node:assert/strict";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { decode, encode, InputHash, liveCached, liveCachePath, sourceClosure } from "../../cli/live-cache.ts";

test("encode/decode is exact: -0, NaN, Infinity, undefined, typed arrays, maps, sets and shared references", () => {
  const shared = Float64Array.from([1.1, -0, Number.NaN, Number.POSITIVE_INFINITY, 2 ** -1074]);
  const v = { a: shared, b: [shared, { c: undefined, d: -0, e: Number.NEGATIVE_INFINITY }], m: new Map<string, unknown>([["x", shared], ["y", [1, 2]]]),
    s: new Set(["p", "q"]), f: Float32Array.from([0.1]), i: Int32Array.from([-7]), u8: Uint8Array.from([255]), n: null, t: true, str: "é" };
  const back = decode(encode(v)) as typeof v;
  assert.ok(back.a instanceof Float64Array && back.f instanceof Float32Array && back.i instanceof Int32Array);
  assert.deepEqual([...new Uint8Array(back.a.buffer)], [...new Uint8Array(shared.buffer)], "bytes, -0 and NaN included");
  assert.equal(back.b[0], back.a, "a shared array stays shared");
  assert.equal((back.m as Map<string, unknown>).get("x"), back.a);
  assert.ok("c" in (back.b[1] as object) && (back.b[1] as { c: unknown }).c === undefined);
  assert.ok(Object.is((back.b[1] as { d: number }).d, -0));
  assert.equal((back.b[1] as { e: number }).e, Number.NEGATIVE_INFINITY);
  assert.deepEqual([...back.s], ["p", "q"]);
  assert.deepEqual(Object.keys(back), Object.keys(v), "key order kept");
  assert.equal(JSON.stringify(back), JSON.stringify(v));
});

test("encode refuses what it cannot store exactly", () => {
  assert.throws(() => encode({ f: () => 1 }));
  assert.throws(() => encode(new Date(0)));
  assert.throws(() => encode({ $t: 1 }));
});

test("the input hash changes with any input", () => {
  const k = (x: unknown) => new InputHash().add("x", x).digest();
  const a = Float64Array.from([1, 2, 3]);
  const b = Float64Array.from([1, 2, 3]); b[2] = 3 + 2 ** -51;
  assert.equal(k(a), k(Float64Array.from([1, 2, 3])));
  assert.notEqual(k(a), k(b), "last bit of one draw");
  assert.notEqual(k(0), k(-0));
  assert.notEqual(k([a]), k([a, a]));
  assert.notEqual(k(new Map([["p", 1], ["q", 2]])), k(new Map([["q", 2], ["p", 1]])), "map order");
  assert.equal(k({ p: 1, q: 2 }), k({ q: 2, p: 1 }), "object key order does not matter");
  assert.notEqual(k({ p: 1 }), k({ p: "1" }));
  assert.notEqual(k(undefined), k(null));
  assert.notEqual(new InputHash().add("x", 1).digest(), new InputHash().add("y", 1).digest(), "labels");
  assert.throws(() => k(() => 1));
  const dir = mkdtempSync(join(tmpdir(), "glassbox-live-hash-"));
  try {
    const f = join(dir, "t.parquet");
    writeFileSync(f, "abc");
    const h1 = new InputHash().file(f).digest();
    writeFileSync(f, "abd");
    assert.notEqual(new InputHash().file(f).digest(), h1, "file byte");
    rmSync(f);
    assert.notEqual(new InputHash().file(f).digest(), h1, "absent file");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("liveCached: a miss computes and saves, the same key hits, a changed input misses, a damaged file recomputes, off computes", async () => {
  const dir = mkdtempSync(join(tmpdir(), "glassbox-live-cache-"));
  try {
    let calls = 0;
    const compute = (x: number) => () => { calls++; return { draws: Float64Array.from([x, -0]), note: "n" }; };
    const key = (x: number) => () => new InputHash().add("input", Float64Array.from([x])).digest();
    const o = (x: number) => ({ on: true, block: "b", stateFips: "42", key: key(x), dir });
    const r1 = await liveCached(o(1), compute(1));
    assert.equal(r1.status, "miss");
    const r2 = await liveCached(o(1), compute(1));
    assert.equal(r2.status, "hit");
    assert.equal(calls, 1);
    assert.deepEqual([...new Uint8Array(r2.value.draws.buffer)], [...new Uint8Array(r1.value.draws.buffer)]);
    const r3 = await liveCached(o(1 + 2 ** -52), compute(2));
    assert.equal(r3.status, "miss", "a changed input misses the cache");
    assert.equal(r3.value.draws[0], 2);
    assert.equal(calls, 2);
    const path = liveCachePath("b", "42", r1.key!, dir);
    writeFileSync(path, readFileSync(path).subarray(0, 20));
    const r4 = await liveCached(o(1), compute(1));
    assert.equal(r4.status, "miss", "a truncated file is recomputed");
    assert.equal((await liveCached(o(1), compute(1))).status, "hit", "and rewritten");
    const r5 = await liveCached({ ...o(1), on: false }, compute(1));
    assert.equal(r5.status, "off");
    assert.equal(calls, 4);
    assert.ok(readdirSync(dir).every((n) => n.endsWith(".bin")), "no temporary files left");
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

test("the code key covers cli/run.ts and the modules it imports", () => {
  const files = sourceClosure("cli/run.ts").map((f) => f.replace(/\\/g, "/"));
  for (const f of ["cli/run.ts", "cli/live-cache.ts", "cli/demographics-county.ts", "cli/district-increments.ts", "cli/district-split-e181.ts", "model/index.ts", "model/src/longRange.ts", "model/src/stats.ts", "model/src/demographics.ts"])
    assert.ok(files.some((x) => x.endsWith(`/${f}`)), `${f} is hashed`);
});

test("run.ts uses the cache on the live path only, and keys every block on the code, flags, environment and settings files", () => {
  const src = readFileSync("cli/run.ts", "utf8");
  const on = /const LIVE_CACHE = (.*);/.exec(src)![1]!;
  for (const part of ["values.live", 'process.env.GLASSBOX_LIVE_CACHE !== "off"', "!asOf", "!REFIT", "!process.env.GLASSBOX_DISTRICT_DRAWS"]) assert.ok(on.includes(part), part);
  const base = src.slice(src.indexOf("const liveBase = "), src.indexOf("const demoCached = "));
  for (const part of ["liveCodeKey()", "stateFips", "seed", "draws", 'Object.entries(values).filter(([k]) => k !== "out-dir")', 'startsWith("GLASSBOX_")', '.dir("assumptions")', '.dir("bills/definitions")', "E181_STATE_FILE"])
    assert.ok(base.includes(part), `base key: ${part}`);
  assert.equal([...src.matchAll(/liveCached\(\{ on: LIVE_CACHE/g)].length, 3, "three blocks, each behind LIVE_CACHE");
  assert.match(src, /block: "long_range", stateFips, key: \(\) => liveBase\(\)\.add\("demographics", demoCached!\.key\)/);
  assert.match(src, /block: "district_increments", stateFips, key: \(\) => liveBase\(\)\.add\("long_range", lrKey!\)/);
});
