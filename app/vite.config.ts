// Static multi-page build: / (the 3D map, home again by the front lane's D-4xx), /guided/ (the guided answer), /3d-map/ (sends its address to /), /compare/, /chamber/, /map/, /national/, /workspace/, /outputs/, /states/ and /scorecard/ (the test record, D-427), /record/ (promise and delivery) and /new-bills/ (first reading of new housing bills, f7/record). No server, no database.
// Static multi-page build: / (the 3D map, home again by the front lane's D-4xx), /guided/ (the guided answer), /3d-map/ (sends its address to /), /compare/, /chamber/, /map/, /national/, /workspace/, /outputs/, /states/, /scorecard/ (the test record, D-427) and /town/ (what a bill means for a town, D-540). No server, no database.
// D-433: /national/ is the national map rebuilt as a finished page (plain SVG, no WebGL; a table of every figure with its source).
// D-437: the 3D map study (docs/HERO-PROTOTYPE.md) finished as the front door at /; D-453 moved it to /3d-map/ and put the guided answer back at /;
// the front lane's D-4xx (Paul, 2026-12-10) made the map the home page again and /3d-map/ a redirect to it.
import { copyFileSync, createReadStream, existsSync, mkdirSync, readFileSync, realpathSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, searchForWorkspaceRoot, type Plugin } from "vite";
import { assertNoMaskedBundles } from "./scripts/no-inspection-check.ts";
import { bannedPatterns, insideWords } from "./lib/outputs/banned.ts";
import { freezeFrom } from "./lib/freeze.ts";
import { stateOption, type MenuState } from "./lib/stateMenu.ts";
import { districtBaselines } from "./scripts/district-baselines.ts";
import { dataDate, offline } from "./scripts/offline-plugin.ts";

const root = dirname(fileURLToPath(import.meta.url));

/** Copies MapLibre's worker files into dist/vendor so the worker loads from our own origin. */
function maplibreWorker(): Plugin {
  return {
    name: "maplibre-worker",
    apply: "build",
    closeBundle() {
      const dist = join(root, "node_modules", "maplibre-gl", "dist");
      const out = join(root, "dist", "vendor");
      mkdirSync(out, { recursive: true });
      for (const f of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"]) copyFileSync(join(dist, f), join(out, f));
    },
  };
}

/** Dev server: serves the same two worker files at /vendor/ (the build copies them to dist/vendor). */
function maplibreWorkerDev(): Plugin {
  return {
    name: "maplibre-worker-dev",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const m = /\/vendor\/(maplibre-gl-(?:worker|shared)\.mjs)$/.exec((req.url ?? "").split("?")[0]!);
        const f = m ? join(root, "node_modules", "maplibre-gl", "dist", m[1]!) : "";
        if (!m || !existsSync(f)) return next();
        res.setHeader("Content-Type", "text/javascript");
        createReadStream(f).pipe(res);
      });
    },
  };
}

/** D-157: the build fails if a fixture or demo bundle holds a no-inspection state (validation/no_inspection.json). */
function noInspection(): Plugin {
  return {
    name: "no-inspection-states",
    buildStart() { // build and dev server alike
      assertNoMaskedBundles(join(root, "public"), join(root, "..", "validation", "no_inspection.json"));
    },
  };
}

// Keep deep links and in-app navigation on the same document titles and descriptions.
const input = {
  index: resolve(root, "index.html"),
  guided: resolve(root, "guided/index.html"),
  map3d: resolve(root, "3d-map/index.html"),
  compare: resolve(root, "compare/index.html"),
  chamber: resolve(root, "chamber/index.html"),
  map: resolve(root, "map/index.html"),
  national: resolve(root, "national/index.html"),
  workspace: resolve(root, "workspace/index.html"),
  outputs: resolve(root, "outputs/index.html"),
  states: resolve(root, "states/index.html"),
  scorecard: resolve(root, "scorecard/index.html"),
  record: resolve(root, "record/index.html"),
  newbills: resolve(root, "new-bills/index.html"),
  bill: resolve(root, "bill/index.html"),
  // D-537: check a number against a published result; presenter mode for a committee room
  check: resolve(root, "check/index.html"),
  present: resolve(root, "present/index.html"),
  methods: resolve(root, "methods/index.html"),
  billcheck: resolve(root, "bill-check/index.html"),
  forecasts: resolve(root, "forecasts/index.html"),
  dataValue: resolve(root, "data-value/index.html"),
  town: resolve(root, "town/index.html"),
};
const pages = Object.fromEntries(Object.values(input).flatMap(file => {
  const html = readFileSync(file, "utf8");
  const module = html.match(/src="\/src\/entries\/(\w+)\.tsx"/)?.[1];
  if (!module || module === "map3d" || module === "outputs") return [];
  const path = file.slice(root.length + 1).replace(/\\/g, "/").replace(/index\.html$/, "");
  const title = html.match(/<title>(.*?)<\/title>/)?.[1];
  const description = html.match(/<meta name="description" content="([^"]*)"/)?.[1];
  return [[path, { module, title, description, noindex: html.includes('name="robots" content="noindex"') }]];
}));

// Pages with a smaller state index can show the same coverage without an extra request.
// Some states ship their district boundaries separately and have no supplemental map file.
const indexPath = join(root, "public", "bundles", "index.json");
const menuRows: MenuState[] = existsSync(indexPath) ? JSON.parse(readFileSync(indexPath, "utf8")).states : [];
const mapFiles = menuRows.filter(s => existsSync(join(root, "public", "bundles", s.abbr.toLowerCase(), "map.json")));

export default defineConfig({
  root,
  base: process.env.VITE_BASE ?? "/",
  esbuild: { jsx: "automatic" },
  // D-429: the banned copy words, from the Rules Gate's one list (tools/rules/config.yaml), for lib/outputs/banned.ts
  // and the current model version from the regeneration record (validation/regeneration_record.json), for lib/freeze.ts
  define: {
    __GLASSBOX_MAP_FILES__: JSON.stringify(mapFiles.map(s => s.abbr)),
    __GLASSBOX_STATE_MENU__: JSON.stringify(Object.fromEntries(menuRows.map(s => [s.abbr, stateOption(s)]))),
    __GLASSBOX_PAGES__: JSON.stringify(pages),
    __GLASSBOX_DISTRICT_BASELINES__: JSON.stringify(districtBaselines(join(root, "public", "bundles"))),
    __GLASSBOX_BANNED__: JSON.stringify(insideWords(bannedPatterns(readFileSync(join(root, "..", "tools", "rules", "config.yaml"), "utf8")))),
    __GLASSBOX_FREEZE__: JSON.stringify(freezeFrom(JSON.parse(readFileSync(join(root, "..", "validation", "regeneration_record.json"), "utf8")))),
    // the offline copy's data date on screen: the newest data read date of Pennsylvania's published runs
    __GLASSBOX_DATA_DATE__: JSON.stringify(dataDate(join(root, "public"))),
  },
  // the offline copy: manifest link and service worker on every page, the worker's file list written after the build
  plugins: [noInspection(), maplibreWorker(), maplibreWorkerDev(), offline(root)],
  // Dev server: the app's own dependencies may be a symlinked folder (git worktrees); allow their real path.
  server: { fs: { allow: [searchForWorkspaceRoot(root), realpathSync(join(root, "node_modules"))] } },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1300,
    rollupOptions: {
      input,
    },
  },
});
