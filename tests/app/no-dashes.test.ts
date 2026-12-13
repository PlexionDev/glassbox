// D-366: no en or em dash on screen. App source holds none; every JSON file the app serves reads dash-free through
// the display sanitizer (plainDeep, applied in fetchReader and the pulse fetch); the sanitizer changes no number.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { plainDeep, plainText } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const DASH = /[–—]/;

function walk(dir: string, ext: RegExp, out: string[] = []): string[] {
  for (const n of readdirSync(dir)) {
    if (n === "node_modules" || n === "dist") continue;
    const p = join(dir, n);
    if (statSync(p).isDirectory()) walk(p, ext, out);
    else if (ext.test(n)) out.push(p);
  }
  return out;
}

function numbers(x: unknown, out: number[] = []): number[] {
  if (typeof x === "number") out.push(x);
  else if (Array.isArray(x)) x.forEach((v) => numbers(v, out));
  else if (x && typeof x === "object") Object.values(x).forEach((v) => numbers(v, out));
  return out;
}

test("the sanitizer rules: figures take 'to', other dashes a comma, joined words a hyphen", () => {
  assert.equal(plainText("2005–2009 bust"), "2005 to 2009 bust");
  assert.equal(plainText("a — b"), "a, b");
  assert.equal(plainDeep("Dallas–Fort Worth"), "Dallas-Fort Worth");
  assert.deepEqual(plainDeep({ k: ["RSA 674:71–73", 5, null] }), { k: ["RSA 674:71 to 73", 5, null] });
});

test("app source text, the bundle and page scripts included, holds no en or em dash (the sanitizer rules themselves are the only mentions)", () => {
  const files = [...walk(join(ROOT, "app", "src"), /\.tsx?$/), ...walk(join(ROOT, "app", "lib"), /\.ts$/), ...walk(join(ROOT, "app", "scripts"), /\.ts$/)];
  const bad: string[] = [];
  for (const f of files) {
    readFileSync(f, "utf8").split("\n").forEach((line, i) => {
      if (DASH.test(line) && !/\[\\?u?2?0?1?[^\]]*[–—]/.test(line) && !/replace\(|\.test\(/.test(line)) bad.push(`${f}:${i + 1}`);
    });
  }
  assert.deepEqual(bad, []);
});

test("every JSON file the app serves reads dash-free after the display sanitizer, with every number unchanged", () => {
  const files = walk(join(ROOT, "app", "public"), /\.json$/);
  assert.ok(files.length > 20);
  for (const f of files) {
    const raw = JSON.parse(readFileSync(f, "utf8")) as unknown;
    const clean = plainDeep(raw);
    assert.ok(!DASH.test(JSON.stringify(clean)), `${f} still holds a dash after plainDeep`);
    assert.deepEqual(numbers(clean), numbers(raw), `${f}: a number changed`);
  }
});
