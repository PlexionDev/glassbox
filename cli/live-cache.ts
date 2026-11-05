/**
 * Live-path block cache (D-317).
 *
 * What:   Saves the result of a costly report block of a `--live` run (county demographic projections, the long-range
 *         context, the district increments) under a key that hashes every input the block reads, and loads it on the
 *         next live run with the same inputs. Production, golden, freeze and published runs never use it (cli/run.ts
 *         turns it on only with --live).
 * Key:    SHA-256 over the cache format, the source of cli/run.ts and every local module it imports (followed
 *         transitively), package-lock.json, the Node version and platform, and the block's own inputs: run flags, the
 *         GLASSBOX_* environment, the assumption and allocation files, the data files the block reads and the
 *         in-memory draws it is given. Any change to any of them is a different key, so a stale result is never loaded.
 * Format: one file per block and key in outputs/cache/: a JSON skeleton plus the raw bytes of every typed array, so
 *         numbers come back bit for bit (-0, NaN and Infinity included) and shared references stay shared.
 * Off:    GLASSBOX_LIVE_CACHE=off computes every block (the cold-run timing and the cache test use it).
 */

import { createHash, type Hash } from "node:crypto";
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

export const LIVE_CACHE_FORMAT = 1;
export const LIVE_CACHE_DIR = "outputs/cache";
const KEEP_PER_BLOCK = 8; // newest files kept per block and state (other flag sets); older ones are removed

/** An incremental hash of labelled inputs. Throws on a value it cannot hash exactly (a function, a class instance). */
export class InputHash {
  private readonly h: Hash = createHash("sha256");
  add(label: string, v: unknown): this {
    this.h.update(`\u0000${label}\u0000`);
    feed(this.h, v);
    return this;
  }
  /** A file's bytes, or "absent". */
  file(path: string): this {
    return this.add(`file:${path}`, existsSync(path) ? readFileSync(path) : "absent");
  }
  /** Every file under a directory (sorted, recursive), or "absent". */
  dir(path: string, filter: (name: string) => boolean = () => true): this {
    if (!existsSync(path)) return this.add(`dir:${path}`, "absent");
    for (const f of listFiles(path).filter(filter)) this.file(f);
    return this;
  }
  digest(): string {
    return this.h.digest("hex");
  }
}

function listFiles(dir: string): string[] {
  const out: string[] = [];
  for (const n of readdirSync(dir).sort()) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) out.push(...listFiles(p));
    else out.push(p);
  }
  return out;
}

function feed(h: Hash, v: unknown): void {
  if (v === undefined) h.update("u");
  else if (v === null) h.update("n");
  else if (typeof v === "number") { const b = Buffer.alloc(8); b.writeDoubleLE(v); h.update("d").update(b); }
  else if (typeof v === "string") h.update(`s${v.length}:`).update(v);
  else if (typeof v === "boolean") h.update(v ? "T" : "F");
  else if (typeof v === "bigint") h.update(`b${v.toString()};`);
  else if (ArrayBuffer.isView(v)) h.update(`t${v.constructor.name}:${v.byteLength}:`).update(new Uint8Array(v.buffer, v.byteOffset, v.byteLength));
  else if (Array.isArray(v)) { h.update(`a${v.length}[`); for (const x of v) feed(h, x); h.update("]"); }
  else if (v instanceof Map) { h.update(`m${v.size}{`); for (const [k, x] of v) { feed(h, k); feed(h, x); } h.update("}"); }
  else if (v instanceof Set) { h.update(`S${v.size}{`); for (const x of v) feed(h, x); h.update("}"); }
  else if (isPlain(v)) {
    const ks = Object.keys(v).sort();
    h.update(`o${ks.length}{`);
    for (const k of ks) { h.update(`${k.length}:${k}`); feed(h, (v as Record<string, unknown>)[k]); }
    h.update("}");
  } else throw new Error(`live cache: cannot hash a ${typeof v} (${(v as object)?.constructor?.name ?? "?"})`);
}

const isPlain = (v: unknown): v is Record<string, unknown> => {
  if (typeof v !== "object" || v === null) return false;
  const p = Object.getPrototypeOf(v);
  return p === Object.prototype || p === null;
};

/** cli/run.ts and every local module it imports, transitively (relative `from "./..."` and `import("./...")`). */
export function sourceClosure(entry: string): string[] {
  const seen = new Set<string>();
  const visit = (f: string) => {
    const p = resolve(f);
    if (seen.has(p)) return;
    seen.add(p);
    const src = readFileSync(p, "utf8");
    for (const m of src.matchAll(/(?:from\s+|import\s*\(\s*)["'](\.{1,2}\/[^"']+)["']/g)) {
      const dep = resolve(dirname(p), m[1]!);
      if (existsSync(dep) && statSync(dep).isFile()) visit(dep);
    }
  };
  visit(entry);
  return [...seen].sort();
}

let codeKey: string | undefined;
/** Hash of the code that computes every block: the run's source closure, the lockfile, the Node version and platform. */
export function liveCodeKey(entry = "cli/run.ts"): string {
  if (codeKey) return codeKey;
  const h = new InputHash().add("format", LIVE_CACHE_FORMAT).add("node", process.version).add("platform", `${process.platform}-${process.arch}`);
  for (const f of sourceClosure(entry)) h.add(`src:${f}`, readFileSync(f));
  h.file("package-lock.json");
  return (codeKey = h.digest());
}

// --- Exact encoding -------------------------------------------------------------------------------------------------

type TypedArray = Float64Array | Float32Array | Int32Array | Uint32Array | Int16Array | Uint16Array | Int8Array | Uint8Array | Uint8ClampedArray;
const TYPED: Record<string, new (n: number) => TypedArray> = { Float64Array, Float32Array, Int32Array, Uint32Array, Int16Array, Uint16Array, Int8Array, Uint8Array, Uint8ClampedArray };
const TAGS = new Set(["$r", "$t", "$m", "$s", "$n", "$u", "$o", "$a"]);

/** Encodes a value exactly: header JSON + typed-array bytes. Containers keep their identity (a shared reference is
 *  written once and referred to by its preorder index). */
export function encode(v: unknown): Buffer {
  const ids = new Map<object, number>();
  const chunks: Buffer[] = [];
  let offset = 0;
  const enc = (x: unknown): unknown => {
    if (x === undefined) return { $u: 1 };
    if (x === null || typeof x === "string" || typeof x === "boolean") return x;
    if (typeof x === "number") return Number.isFinite(x) && !Object.is(x, -0) ? x : { $n: Object.is(x, -0) ? "-0" : String(x) };
    if (typeof x !== "object") throw new Error(`live cache: cannot store a ${typeof x}`);
    const seen = ids.get(x);
    if (seen !== undefined) return { $r: seen };
    ids.set(x, ids.size);
    if (ArrayBuffer.isView(x)) {
      const name = x.constructor.name;
      if (!TYPED[name]) throw new Error(`live cache: cannot store a ${name}`);
      const bytes = Buffer.from(x.buffer, x.byteOffset, x.byteLength);
      const pad = (8 - (offset % 8)) % 8;
      if (pad) { chunks.push(Buffer.alloc(pad)); offset += pad; }
      const t = { $t: name, o: offset, n: (x as TypedArray).length };
      chunks.push(Buffer.from(bytes)); offset += bytes.length;
      return t;
    }
    if (Array.isArray(x)) return { $a: x.map(enc) };
    if (x instanceof Map) return { $m: [...x].map(([k, y]) => [enc(k), enc(y)]) };
    if (x instanceof Set) return { $s: [...x].map(enc) };
    if (isPlain(x)) {
      const o: Record<string, unknown> = {};
      for (const k of Object.keys(x)) { if (TAGS.has(k)) throw new Error(`live cache: key ${k} is reserved`); o[k] = enc(x[k]); }
      return { $o: o };
    }
    throw new Error(`live cache: cannot store a ${x.constructor?.name ?? "object"}`);
  };
  const header = Buffer.from(JSON.stringify(enc(v)), "utf8");
  const len = Buffer.alloc(8);
  len.writeBigUInt64LE(BigInt(header.length));
  return Buffer.concat([len, header, ...chunks]);
}

export function decode(buf: Buffer): unknown {
  const hl = Number(buf.readBigUInt64LE(0));
  const header = JSON.parse(buf.subarray(8, 8 + hl).toString("utf8")) as unknown;
  const data = buf.subarray(8 + hl);
  const table: unknown[] = [];
  const dec = (x: unknown): unknown => {
    if (x === null || typeof x !== "object") return x;
    const t = x as Record<string, unknown>;
    if ("$u" in t) return undefined;
    if ("$n" in t) return t.$n === "-0" ? -0 : Number(t.$n);
    if ("$r" in t) { if (!(Number(t.$r) < table.length)) throw new Error("live cache: bad reference"); return table[Number(t.$r)]; }
    if ("$t" in t) {
      const C = TYPED[String(t.$t)];
      if (!C) throw new Error(`live cache: unknown array type ${String(t.$t)}`);
      const a = new C(Number(t.n));
      const o = Number(t.o);
      if (o + a.byteLength > data.length) throw new Error("live cache: truncated file");
      new Uint8Array(a.buffer).set(data.subarray(o, o + a.byteLength));
      table.push(a);
      return a;
    }
    if ("$a" in t) { const a: unknown[] = []; table.push(a); for (const y of t.$a as unknown[]) a.push(dec(y)); return a; }
    if ("$m" in t) { const m = new Map(); table.push(m); for (const [k, y] of t.$m as [unknown, unknown][]) m.set(dec(k), dec(y)); return m; }
    if ("$s" in t) { const s = new Set(); table.push(s); for (const y of t.$s as unknown[]) s.add(dec(y)); return s; }
    if ("$o" in t) { const o: Record<string, unknown> = {}; table.push(o); for (const [k, y] of Object.entries(t.$o as Record<string, unknown>)) o[k] = dec(y); return o; }
    throw new Error("live cache: unknown tag");
  };
  return dec(header);
}

// --- Cache ----------------------------------------------------------------------------------------------------------

export type CacheStatus = "hit" | "miss" | "off";

export function liveCachePath(block: string, stateFips: string, key: string, dir = LIVE_CACHE_DIR): string {
  return `${dir}/live_${block}_${stateFips}_${key.slice(0, 20)}.bin`;
}

/** The block's result: loaded when a file for this key exists and reads cleanly, otherwise computed and saved. */
export async function liveCached<T>(o: { on: boolean; block: string; stateFips: string; key: () => string; dir?: string }, compute: () => Promise<T> | T): Promise<{ value: T; status: CacheStatus; key?: string }> {
  if (!o.on) return { value: await compute(), status: "off" };
  const key = o.key();
  const dir = o.dir ?? LIVE_CACHE_DIR;
  const path = liveCachePath(o.block, o.stateFips, key, dir);
  if (existsSync(path)) {
    try {
      const buf = readFileSync(path);
      const stored = decode(buf) as { key: string; value: T };
      if (stored.key === key) return { value: stored.value, status: "hit", key };
    } catch { /* unreadable or truncated: recompute and overwrite */ }
  }
  const value = await compute();
  mkdirSync(dir, { recursive: true });
  const tmp = `${path}.${process.pid}.tmp`;
  writeFileSync(tmp, encode({ key, value }));
  renameSync(tmp, path);
  const prefix = `live_${o.block}_${o.stateFips}_`;
  const old = readdirSync(dir).filter((n) => n.startsWith(prefix) && n.endsWith(".bin")).map((n) => ({ n, t: statSync(`${dir}/${n}`).mtimeMs }))
    .sort((a, b) => b.t - a.t).slice(KEEP_PER_BLOCK);
  for (const f of old) { try { unlinkSync(`${dir}/${f.n}`); } catch { /* removed by another run */ } }
  return { value, status: "miss", key };
}
