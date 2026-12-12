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
const CACHE = "glassbox-" + VERSION;

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (let i = 0; i < FILES.length; i += 25) await cache.addAll(FILES.slice(i, i + 25).map((f) => BASE + f));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith("glassbox-") && k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

/** The saved copy of a page: "/workspace/" and "/workspace/?state=PA" are both "/workspace/index.html". */
function pageKey(url) {
  return url.origin + (url.pathname.endsWith("/") ? url.pathname + "index.html" : url.pathname);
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
        return (await cache.match(pageKey(url))) || (await cache.match(url.origin + BASE + "index.html")) || Response.error();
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
