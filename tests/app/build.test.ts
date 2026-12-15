// The static Vite build produces the home, /compare, /chamber, /map and /national (D-433) pages and copies the state bundles. Needs the app's own dependencies (npm --prefix app ci);
// skipped, with a message, when they are not installed.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { distPlanningHits } from "./planning-scan.ts";
import { test } from "node:test";

const APP = join(import.meta.dirname, "..", "..", "app");
const have = existsSync(join(APP, "node_modules", "vite"));

test("static build writes the home, compare, chamber and map pages and the market context data", { skip: have ? false : "app dependencies not installed: run `npm --prefix app ci`", timeout: 300_000 }, () => {
  const r = spawnSync("npm", ["run", "build"], { cwd: APP, encoding: "utf8" });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  for (const f of ["index.html", "compare/index.html", "chamber/index.html", "map/index.html", "national/index.html", "workspace/index.html", "states/index.html", "scorecard/index.html", "town/index.html", "bundles/pa/town.json", "bundles/scorecard.json", "feeds/first-reading.xml", "bundles/first_reading.json", "bundles/promise.json", "bundles/precedents.json", "new-bills/index.html", "record/index.html", "bundles/ks/state_panel.json", "bundles/in/districts/manifest.json", "bundles/pa/history.json", "bundles/pa/workspace.json", "hero/geo.json", "pulse/pulse.json", "bundles/index.json", "bundles/pa/answers.json", "bundles/pa/districts/manifest.json", "bundles/nh/answers.json", "fixtures/frozen-run-fixture/manifest.json", "vendor/maplibre-gl-worker.mjs"]) {
    assert.ok(existsSync(join(APP, "dist", f)), `dist/${f} missing`);
  }
  // D-432: the national map prototype is not a finished page, so the build does not ship it
  assert.ok(!existsSync(join(APP, "dist", "hero-prototype", "index.html")), "dist/hero-prototype must not be built");
  // D-437: the 3D map and the guided answer are built; no picture of old figures ships with them. Front lane (Paul,
  // 2026-12-10): the 3D map is the home page again, the guided answer is at /guided/, and /3d-map/ sends its address home
  assert.ok(existsSync(join(APP, "dist", "guided", "index.html")), "dist/guided must be built");
  assert.ok(existsSync(join(APP, "dist", "3d-map", "index.html")), "dist/3d-map must be built");
  assert.match(readFileSync(join(APP, "dist", "3d-map", "index.html"), "utf8"), /<title>3D map \| Glassbox Housing<\/title>/);
  assert.match(readFileSync(join(APP, "dist", "3d-map", "index.html"), "utf8"), /The 3D map is now the <a href="\.\.\/">home page<\/a>/);
  // D-454 (Paul, 2026-12-04): the light site is always light. No stylesheet or script a page loads carries a
  // prefers-color-scheme: dark block (none may change its colours), and its tokens say color-scheme: light. Front lane
  // (Paul, 2026-12-10): the map page, now the home page, is light too; no page has a dark version.
  const assets = (page: string) => [...readFileSync(join(APP, "dist", page), "utf8").matchAll(/(?:href|src)="[^"]*?(assets\/[^"]+\.(?:css|js))"/g)].map((m) => m[1]!);
  const darkIn = (page: string) => assets(page).filter((a) => /prefers-color-scheme:\s*dark/.test(readFileSync(join(APP, "dist", a), "utf8")));
  for (const page of ["index.html", "guided/index.html", "compare/index.html", "chamber/index.html", "map/index.html", "national/index.html", "states/index.html", "scorecard/index.html", "outputs/index.html", "workspace/index.html"]) {
    const css = assets(page).filter((a) => a.endsWith(".css"));
    assert.ok(css.length > 0, `${page}: no stylesheet found`);
    assert.deepEqual(darkIn(page), [], `${page}: a dark colour-scheme block ships with a light page`);
    assert.ok(css.some((a) => /color-scheme:\s*light/.test(readFileSync(join(APP, "dist", a), "utf8"))), `${page}: color-scheme: light`);
  }
  assert.deepEqual(darkIn("3d-map/index.html"), [], "the /3d-map/ address page has no dark version");
  assert.ok(!existsSync(join(APP, "dist", "hero", "hero-final.png")), "the static frame (figures baked into an image) must not ship");
  // D-432: no internal planning reference in the built pages' text or the data they show
  const files: [string, string][] = [];
  const walk = (d: string) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) { if (f !== "vendor") walk(p); } else if (/\.(html|json)$/.test(f)) files.push([p.slice(APP.length + 1), readFileSync(p, "utf8")]); } };
  walk(join(APP, "dist"));
  assert.ok(files.length > 1000, `built files read: ${files.length}`);
  assert.deepEqual(distPlanningHits(files), []);
  // the offline copy: every page links the manifest and registers the worker; the built worker names its version and
  // the files it saves (pages, the Pennsylvania answers, levers and amendment bench), never a per-area detail file
  for (const page of ["index.html", "workspace/index.html", "compare/index.html", "guided/index.html"]) {
    const html = readFileSync(join(APP, "dist", page), "utf8");
    assert.match(html, /rel="manifest" href="\/manifest\.webmanifest"/, `${page}: manifest link`);
    assert.match(html, /serviceWorker\.register\("\/sw\.js"/, `${page}: worker`);
  }
  const sw = readFileSync(join(APP, "dist", "sw.js"), "utf8");
  assert.doesNotMatch(sw, /__GLASSBOX_OFFLINE_/, "placeholders filled");
  const saved = JSON.parse(/const FILES = (\[.*?\]);/.exec(sw)![1]!) as string[];
  for (const f of ["workspace/index.html", "bundles/pa/answers.json", "bundles/pa/workspace.json", "bundles/pa/levers.json", "bundles/pa/amend.json", "bundles/pa/fiscal_notes.json", "manifest.webmanifest", "icons/glassbox-192.png"]) assert.ok(saved.includes(f), `the worker saves ${f}`);
  assert.ok(!saved.some((f) => /^bundles\/pa\/lenses\/house\//.test(f)), "per-area detail is saved as opened, not on install");
});
