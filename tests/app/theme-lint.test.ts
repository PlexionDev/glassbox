// Paul (2026-10-18): visual styling lives only in the theme layer (app/src/theme/). Components, entries and the
// app library carry structure and behaviour: no inline styles, no hard-coded colours or fonts.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";

const APP = join(import.meta.dirname, "..", "..", "app");
const SCAN = ["src/components", "src/entries", "lib"];
const RULES: [string, RegExp][] = [
  ["hex colour", /#[0-9a-fA-F]{3,8}\b(?![-\w])/],
  ["rgb/hsl colour", /\b(?:rgba?|hsla?|oklch|lab|lch)\s*\(/],
  ["inline style", /\bstyle\s*=\s*\{/],
  ["font declaration", /\bfont(?:-family|Family|-size|Size)?\s*[:=]\s*["'`]?[A-Za-z0-9]/],
  ["named colour", /["'`](?:white|black|red|green|blue|gray|grey|orange|yellow|purple)["'`]/],
  ["stylesheet outside the theme", /import\s+["'][^"']+\.css["']/],
];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? files(p) : /\.(tsx?|css)$/.test(n) ? [p] : [];
  });
}

export function themeViolations(): string[] {
  const out: string[] = [];
  for (const d of SCAN) {
    for (const f of files(join(APP, d))) {
      const rel = relative(APP, f);
      if (f.endsWith(".css")) { out.push(`${rel}: stylesheet outside app/src/theme`); continue; }
      readFileSync(f, "utf8").split("\n").forEach((line, i) => {
        for (const [what, re] of RULES) {
          if (what === "stylesheet outside the theme" && /["']\.\.\/theme\/[a-z-]+\.css["']/.test(line)) continue;
          if (re.test(line)) out.push(`${rel}:${i + 1}: ${what}`);
        }
      });
    }
  }
  return out;
}

test("no hard-coded colours, fonts or inline styles outside the theme layer", () => {
  assert.deepEqual(themeViolations(), []);
});

test("the theme layer defines the tokens the components and map read", () => {
  const tokens = readFileSync(join(APP, "src", "theme", "tokens.css"), "utf8");
  for (const t of ["--color-fg", "--color-bg", "--font-body", "--space-4", "--radius", "--map-ramp-0", "--map-ramp-4", "--color-map-line"]) assert.ok(tokens.includes(`${t}:`), t);
});

test("the lint rules catch the patterns they target", () => {
  const hits = (s: string) => RULES.filter(([, re]) => re.test(s)).map(([w]) => w);
  assert.deepEqual(hits(`paint: { "line-color": "#333" }`), ["hex colour"]);
  assert.deepEqual(hits(`fill: rgb(0, 0, 0)`), ["rgb/hsl colour"]);
  assert.deepEqual(hits(`<span style={{ color: x }} />`), ["inline style"]);
  assert.deepEqual(hits(`fontFamily: "Inter"`), ["font declaration"]);
  assert.deepEqual(hits(`import "./x.css";`), ["stylesheet outside the theme"]);
  assert.deepEqual(hits(`<a href="#main">`), []);
  assert.deepEqual(hits(`href="#assumptions-title"`), []);
});
