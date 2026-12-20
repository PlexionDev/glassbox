// The offline copy (app/public/sw.js, app/scripts/offline-plugin.ts, app/public/manifest.webmanifest): the app installs
// from the browser, saves this site's own files, and works with no network showing the same figures and run IDs; the
// data date is on screen. The built worker's file list is checked in build.test.ts after the build.
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import { PER_AREA, dataDate, offlineFiles, offlineVersion } from "../../app/scripts/offline-plugin.ts";
import { OFFLINE_LINE, dataDateLine } from "../../app/lib/offline.ts";

const APP = join(import.meta.dirname, "..", "..", "app");

test("the worker saves pages and bundles, keeps per-area detail to the index and statewide files, and skips itself", () => {
  const d = mkdtempSync(join(tmpdir(), "gb-offline-"));
  const put = (f: string, s = "x") => { mkdirSync(dirname(join(d, f)), { recursive: true }); writeFileSync(join(d, f), s); };
  for (const f of ["index.html", "workspace/index.html", "assets/a.js", "sw.js", "assets/a.js.map", "bundles/pa/answers.json", "bundles/pa/amend.json", "bundles/pa/amend_pairs/x_00.json",
    "bundles/pa/lenses/index.json", "bundles/pa/lenses/state/42.json", "bundles/pa/lenses/house/001.json", "bundles/pa/funnel_geo/county/42003.json", "bundles/pa/places/index.json", "bundles/pa/pencils/house/9.json"]) put(f);
  const files = offlineFiles(d);
  for (const f of ["index.html", "workspace/index.html", "assets/a.js", "bundles/pa/answers.json", "bundles/pa/amend.json", "bundles/pa/amend_pairs/x_00.json", "bundles/pa/lenses/index.json", "bundles/pa/lenses/state/42.json", "bundles/pa/places/index.json"]) assert.ok(files.includes(f), f);
  for (const f of ["sw.js", "assets/a.js.map", "bundles/pa/lenses/house/001.json", "bundles/pa/funnel_geo/county/42003.json", "bundles/pa/pencils/house/9.json"]) assert.ok(!files.includes(f), f);
  assert.ok(PER_AREA.test("bundles/pa/lenses/house/001.json"));
  // a changed byte in any saved file is a new version, so the browser replaces the copy when next online
  const v1 = offlineVersion(d, files);
  put("bundles/pa/answers.json", "y");
  assert.notEqual(offlineVersion(d, files), v1);
});

test("the worker reads and stores only this site's own files and sends nothing", () => {
  const sw = readFileSync(join(APP, "public", "sw.js"), "utf8");
  for (const k of ["__GLASSBOX_OFFLINE_VERSION__", "__GLASSBOX_OFFLINE_BASE__", "__GLASSBOX_OFFLINE_FILES__"]) assert.ok(sw.includes(k), k);
  assert.match(sw, /url\.origin !== self\.location\.origin/);
  assert.match(sw, /req\.method !== "GET"/);
  assert.doesNotMatch(sw, /https?:\/\//, "no outside address");
  assert.doesNotMatch(sw, /sendBeacon|postMessage|method:\s*"POST"/);
});

test("offline navigation uses the directory pages saved on install, without a redirect", async () => {
  const origin = "https://example.invalid";
  const files = ["index.html", "methods/index.html", "assets/a.js", "bundles/index.json"];
  const src = readFileSync(join(APP, "public", "sw.js"), "utf8")
    .replace("__GLASSBOX_OFFLINE_BASE__", "/demo/")
    .replace("__GLASSBOX_OFFLINE_FILES__", JSON.stringify(files));
  const saved = new Map<string, string>();
  const cache = {
    addAll(paths: string[]) { for (const path of paths) saved.set(origin + path, path); },
    match(key: string) { return saved.get(key); },
  };
  type WorkerEvent = {
    waitUntil?: (result: Promise<void>) => void;
    request?: { method: string; mode: string; url: string };
    respondWith?: (result: Promise<string>) => void;
  };
  const listeners: Record<string, (event: WorkerEvent) => void> = {};
  runInNewContext(src, {
    URL, caches: { open: () => cache },
    self: {
      location: { origin }, skipWaiting() {},
      addEventListener(name: string, listener: (event: WorkerEvent) => void) { listeners[name] = listener; },
    },
    fetch() { throw new Error("Offline"); },
  });
  await new Promise<void>((waitUntil) => listeners.install!({ waitUntil }));
  assert.deepEqual([...saved.values()], ["/demo/", "/demo/methods/", "/demo/assets/a.js", "/demo/bundles/index.json"]);
  const navigate = (path: string) => new Promise<string>((respondWith) => listeners.fetch!({
    request: { method: "GET", mode: "navigate", url: origin + "/demo/" + path }, respondWith,
  }));
  assert.equal(await navigate("?state=PA&bill=hb2186"), "/demo/");
  for (const route of ["methods/", "methods", "methods/index.html"]) {
    assert.equal(await navigate(route + "?state=PA&policy=hb2186#lab"), "/demo/methods/");
  }
});

test("the app installs: a manifest with a start page, a light theme and icons that exist", () => {
  const m = JSON.parse(readFileSync(join(APP, "public", "manifest.webmanifest"), "utf8"));
  assert.equal(m.display, "standalone");
  assert.equal(m.start_url, "./", "the installed app opens on the home page, the site's front door");
  assert.equal(m.scope, "./");
  assert.equal(m.background_color, "#ffffff");
  for (const i of m.icons) {
    assert.ok(existsSync(join(APP, "public", i.src)), i.src);
    // each icon is the declared type at the declared size (PNG signature, then the IHDR width and height)
    const b = readFileSync(join(APP, "public", i.src));
    assert.equal(i.type, "image/png", i.src);
    assert.equal(b.subarray(0, 8).toString("hex"), "89504e470d0a1a0a", `${i.src} is a PNG`);
    assert.equal(`${b.readUInt32BE(16)}x${b.readUInt32BE(20)}`, i.sizes, `${i.src} is ${i.sizes}`);
  }
  assert.ok(m.icons.some((i: { sizes: string }) => i.sizes === "512x512") && m.icons.some((i: { sizes: string }) => i.sizes === "192x192"));
  const vite = readFileSync(join(APP, "vite.config.ts"), "utf8");
  assert.match(vite, /offline\(root\)/);
  assert.match(vite, /__GLASSBOX_DATA_DATE__/);
});

test("the data date on screen is the newest data read date of Pennsylvania's published runs", () => {
  const a = JSON.parse(readFileSync(join(APP, "public", "bundles", "pa", "answers.json"), "utf8"));
  const all = Object.values(a.runs as Record<string, { data_versions: { fetched_at?: string }[] }>).flatMap((r) => r.data_versions.map((x) => x.fetched_at ?? "")).filter(Boolean).sort();
  const d = dataDate(join(APP, "public"));
  assert.equal(d, all.at(-1)!.slice(0, 10));
  assert.match(dataDateLine(d), /^Data as of [A-Z][a-z]+ \d{1,2}, \d{4}\.$/);
  assert.match(OFFLINE_LINE, /same figures and run IDs/);
  assert.doesNotMatch(OFFLINE_LINE + dataDateLine(d), /[–—]/);
});

test("a page that only passes the visitor on drops the manifest link first, so no icon download is cut off", () => {
  // the live check found "Error while trying to use the following icon from the Manifest" on /3d-map/ and on /?choice=..:
  // the browser began reading the icons on the page that was about to leave, and the move cut the download off
  for (const f of ["src/entries/map3d.tsx", "src/entries/home.tsx"]) {
    const src = readFileSync(join(APP, f), "utf8");
    const drop = src.indexOf(`document.querySelector('link[rel="manifest"]')?.remove();`), move = src.indexOf("window.location.replace(");
    assert.ok(move > 0 && drop > 0 && drop < move, `${f}: the manifest link is removed before the page moves on`);
  }
});
