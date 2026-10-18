// Static multi-page build: /, /compare/, /chamber/, /map/ and /pulse/. No server, no database.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
import { assertNoMaskedBundles } from "./scripts/no-inspection-check.ts";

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

/** D-157: the build fails if a fixture or demo bundle holds a no-inspection state (validation/no_inspection.json). */
function noInspection(): Plugin {
  return {
    name: "no-inspection-states",
    buildStart() { // build and dev server alike
      assertNoMaskedBundles(join(root, "public"), join(root, "..", "validation", "no_inspection.json"));
    },
  };
}

export default defineConfig({
  root,
  base: process.env.VITE_BASE ?? "/",
  esbuild: { jsx: "automatic" },
  plugins: [noInspection(), maplibreWorker()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1300,
    rollupOptions: {
      input: {
        index: resolve(root, "index.html"),
        compare: resolve(root, "compare/index.html"),
        chamber: resolve(root, "chamber/index.html"),
        map: resolve(root, "map/index.html"),
        pulse: resolve(root, "pulse/index.html"),
      },
    },
  },
});
