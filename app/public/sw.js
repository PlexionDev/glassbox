/*
 * Glassbox offline copy (service worker). Saves this site's own files on install so the app opens and shows the same
 * figures and run IDs with no network (app/scripts/offline-plugin.ts writes the file list and version below at build
 * time). It reads and stores only this site's own files and sends nothing anywhere.
 *   Pages: from the network when online (and saved again), from the saved copy when not.
 *   Everything else: the saved copy first; a file not saved yet is fetched and saved when online.
 * A new build has a new version: the browser installs it when next online and the old copy is removed.
 */
const VERSION = "__GLASSBOX_OFFLINE_VERSION__";
const BASE = "__GLASSBOX_OFFLINE_BASE__";
const FILES = __GLASSBOX_OFFLINE_FILES__;
const CACHE = "glassbox-pages-" + VERSION;

// Pages redirects /methods/index.html to /methods/. A browser cannot reuse a
// redirected response for an offline navigation, so fetch the final URL directly.
function pagePath(path) {
  return path.replace(/\/index\.html$/, "/");
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (let i = 0; i < FILES.length; i += 25) await cache.addAll(FILES.slice(i, i + 25).map((f) => pagePath(BASE + f)));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith("glassbox-") && k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

/** Share one page across deep links, directory URLs and explicit index files. */
function pageKey(url) {
  let path = pagePath(url.pathname);
  if (!path.endsWith("/") && FILES.includes(path.slice(BASE.length) + "/index.html")) path += "/";
  return url.origin + path;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    if (req.mode === "navigate") {
      try {
        const res = await fetch(req);
        if (res.ok) await cache.put(pageKey(url), res.clone());
        return res;
      } catch (e) {
        return (await cache.match(pageKey(url))) || (await cache.match(url.origin + BASE)) || Response.error();
      }
    }
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    try {
      const res = await fetch(req);
      if (res.ok) await cache.put(req, res.clone());
      return res;
    } catch (e) {
      return Response.error();
    }
  })());
});
