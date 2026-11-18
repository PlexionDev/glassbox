// The static Vite build produces the home, /compare, /chamber and /map pages and copies the state bundles. Needs the app's own dependencies (npm --prefix app ci);
// skipped, with a message, when they are not installed.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const APP = join(import.meta.dirname, "..", "..", "app");
const have = existsSync(join(APP, "node_modules", "vite"));

test("static build writes the home, compare, chamber and map pages and the market context data", { skip: have ? false : "app dependencies not installed: run `npm --prefix app ci`", timeout: 300_000 }, () => {
  const r = spawnSync("npm", ["run", "build"], { cwd: APP, encoding: "utf8" });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  for (const f of ["index.html", "compare/index.html", "chamber/index.html", "map/index.html", "hero-prototype/index.html", "workspace/index.html", "states/index.html", "scorecard/index.html", "bundles/scorecard.json", "bundles/ks/state_panel.json", "bundles/in/districts/manifest.json", "bundles/pa/history.json", "bundles/pa/workspace.json", "hero/geo.json", "hero/hero-final.png", "pulse/pulse.json", "bundles/index.json", "bundles/pa/answers.json", "bundles/pa/districts/manifest.json", "bundles/nh/answers.json", "fixtures/frozen-run-fixture/manifest.json", "vendor/maplibre-gl-worker.mjs"]) {
    assert.ok(existsSync(join(APP, "dist", f)), `dist/${f} missing`);
  }
});
