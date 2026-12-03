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
  for (const f of ["index.html", "compare/index.html", "chamber/index.html", "map/index.html", "national/index.html", "workspace/index.html", "states/index.html", "scorecard/index.html", "bundles/scorecard.json", "bundles/ks/state_panel.json", "bundles/in/districts/manifest.json", "bundles/pa/history.json", "bundles/pa/workspace.json", "hero/geo.json", "pulse/pulse.json", "bundles/index.json", "bundles/pa/answers.json", "bundles/pa/districts/manifest.json", "bundles/nh/answers.json", "fixtures/frozen-run-fixture/manifest.json", "vendor/maplibre-gl-worker.mjs"]) {
    assert.ok(existsSync(join(APP, "dist", f)), `dist/${f} missing`);
  }
  // D-432: the national map prototype is not a finished page, so the build does not ship it
  assert.ok(!existsSync(join(APP, "dist", "hero-prototype", "index.html")), "dist/hero-prototype must not be built");
  // D-437: the 3D map and the guided answer are built; no picture of old figures ships with them. D-453: the guided
  // answer is the home page again (also at /guided/) and the 3D map has its own page, /3d-map/
  assert.ok(existsSync(join(APP, "dist", "guided", "index.html")), "dist/guided must be built");
  assert.ok(existsSync(join(APP, "dist", "3d-map", "index.html")), "dist/3d-map must be built");
  assert.match(readFileSync(join(APP, "dist", "3d-map", "index.html"), "utf8"), /<title>3D map \| Glassbox Housing<\/title>/);
  assert.ok(!existsSync(join(APP, "dist", "hero", "hero-final.png")), "the static frame (figures baked into an image) must not ship");
  // D-432: no internal planning reference in the built pages' text or the data they show
  const files: [string, string][] = [];
  const walk = (d: string) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) { if (f !== "vendor") walk(p); } else if (/\.(html|json)$/.test(f)) files.push([p.slice(APP.length + 1), readFileSync(p, "utf8")]); } };
  walk(join(APP, "dist"));
  assert.ok(files.length > 1000, `built files read: ${files.length}`);
  assert.deepEqual(distPlanningHits(files), []);
});
