/**
 * Offline copy (installable app): the build's manifest link and service worker.
 *
 * What: every built page gets a link to manifest.webmanifest and a few lines that register sw.js (a light theme color;
 *       nothing is sent anywhere). After the build, offlineFiles lists what the service worker saves on install: every
 *       page, script, style, font and image the build wrote, and every bundle file except the per-area detail folders
 *       (lenses, funnel steps, places and pencils for each county, district and town), of which only the index and the
 *       statewide files are saved; the per-area files are saved as they are opened. The worker's file list and a
 *       version (SHA-256 of every listed file's bytes, so a new build replaces the copy) are written into dist/sw.js.
 *       dataDate is the newest data read date of Pennsylvania's published runs (answers.json), shown on screen as the
 *       offline copy's data date.
 * Run:  imported by app/vite.config.ts.
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import type { Plugin } from "vite";

/** Per-area detail folders: only their index and statewide files are saved on install. */
export const PER_AREA = /^bundles\/pa\/(?:lenses|funnel_geo|places|pencils)\//;
const KEEP_IN_PER_AREA = /(?:^|\/)index\.json$|\/state\/|\/42\.json$/;

export function walk(dir: string, root = dir): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? walk(p, root) : [relative(root, p).split(sep).join("/")];
  });
}
/** The files the service worker saves on install, relative to the site root. */
export function offlineFiles(dist: string): string[] {
  return walk(dist).filter((f) => f !== "sw.js" && !f.endsWith(".map") && (!PER_AREA.test(f) || KEEP_IN_PER_AREA.test(f))).sort();
}
export function offlineVersion(dist: string, files: string[]): string {
  const h = createHash("sha256");
  for (const f of files) h.update(f).update(readFileSync(join(dist, f)));
  return h.digest("hex").slice(0, 16);
}
/** The newest data read date of Pennsylvania's published runs, YYYY-MM-DD ("" when none is recorded). */
export function dataDate(publicDir: string): string {
  const a = JSON.parse(readFileSync(join(publicDir, "bundles", "pa", "answers.json"), "utf8")) as { runs: Record<string, { data_versions?: { fetched_at?: string }[] }> };
  const d = Object.values(a.runs).flatMap((r) => (r.data_versions ?? []).map((x) => x.fetched_at ?? "")).filter(Boolean).sort();
  return d.length ? d[d.length - 1]!.slice(0, 10) : "";
}

export function offline(root: string): Plugin {
  let base = "/";
  return {
    name: "offline-copy",
    apply: "build",
    configResolved(c) { base = c.base; },
    transformIndexHtml() {
      return [
        { tag: "link", attrs: { rel: "manifest", href: `${base}manifest.webmanifest` }, injectTo: "head" },
        { tag: "meta", attrs: { name: "theme-color", content: "#ffffff" }, injectTo: "head" },
        { tag: "script", children: `if ("serviceWorker" in navigator) addEventListener("load", function () { navigator.serviceWorker.register(${JSON.stringify(`${base}sw.js`)}, { scope: ${JSON.stringify(base)} }).catch(function () {}); });`, injectTo: "body" },
      ];
    },
    closeBundle() {
      const dist = join(root, "dist");
      const sw = join(dist, "sw.js");
      if (!existsSync(sw)) return; // dev server: no worker
      const files = offlineFiles(dist);
      const version = offlineVersion(dist, files);
      const src = readFileSync(sw, "utf8")
        .replace("__GLASSBOX_OFFLINE_VERSION__", version)
        .replace("__GLASSBOX_OFFLINE_BASE__", base)
        .replace("__GLASSBOX_OFFLINE_FILES__", JSON.stringify(files));
      writeFileSync(sw, src);
      const bytes = files.reduce((n, f) => n + statSync(join(dist, f)).size, 0);
      console.log(`offline copy: ${files.length} files, ${(bytes / 1e6).toFixed(1)} MB saved on install, version ${version}`);
    },
  };
}
