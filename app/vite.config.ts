// Static multi-page build: /, /chamber/ and /map/. No server, no database.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";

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

export default defineConfig({
  root,
  base: process.env.VITE_BASE ?? "/",
  esbuild: { jsx: "automatic" },
  plugins: [maplibreWorker()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1300,
    rollupOptions: {
      input: {
        index: resolve(root, "index.html"),
        chamber: resolve(root, "chamber/index.html"),
        map: resolve(root, "map/index.html"),
      },
    },
  },
});
