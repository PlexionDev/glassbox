// Front lane (Paul, 2026-12-10: "if i click new jersey everything is blank or straight broken"). A state a page does
// not cover gets a calm availability panel, never the red "could not be used" box; that box stays for a covered
// state whose files fail their checks. fetch is replaced by an in-memory stub inside each test: no network.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { BundleError, MissingFileError, fetchReader, loadBundle } from "../../app/lib/loader.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const FIX = join(ROOT, "app", "public", "fixtures", "frozen-run-fixture");
const fixture = (f: string) => readFileSync(join(FIX, f), "utf8");

/** A static host: known paths answer JSON; any other path answers the site's index page (HTML, 200) or 404. */
async function withHost<T>(files: Record<string, string>, missing: "html" | "404", body: () => Promise<T>): Promise<T> {
  const saved = globalThis.fetch;
  globalThis.fetch = (async (u: string | URL) => {
    const path = String(u).replace(/^.*?\/bundles\//, "");
    if (path in files) return new Response(files[path], { status: 200, headers: { "content-type": "application/json" } });
    return missing === "html"
      ? new Response("<!doctype html><html><body>home</body></html>", { status: 200, headers: { "content-type": "text/html" } })
      : new Response("Not found", { status: 404, statusText: "Not Found", headers: { "content-type": "text/plain" } });
  }) as typeof fetch;
  try { return await body(); } finally { globalThis.fetch = saved; }
}

const index = JSON.parse(read("app/public/bundles/index.json")) as { states: { abbr: string; districts: boolean }[] };

test("New Jersey, once blank, is now listed in the index with its district files on the site", () => {
  const nj = index.states.find((s) => s.abbr === "NJ");
  assert.ok(nj, "the index lists New Jersey");
  if (nj.districts) assert.ok(existsSync(join(ROOT, "app", "public", "bundles", "nj", "districts", "manifest.json")));
  assert.ok(index.states.length >= 5 && index.states.every((s) => /^[A-Z]{2}$/.test(s.abbr)));
});

for (const missing of ["html", "404"] as const) {
  test(`a state without files (the host answers ${missing === "html" ? "its index page" : "404"}) reads as not built, never as a broken bundle`, async () => {
    await withHost({}, missing, async () => {
      await assert.rejects(fetchReader("/bundles/nj/districts").json("manifest.json"), (e: unknown) => e instanceof MissingFileError);
      await assert.rejects(loadBundle(fetchReader("/bundles/nj/districts")), (e: unknown) => e instanceof BundleError && e.code === "not_found");
    });
  });
}

test("the integrity failure path still fails as before: a covered state whose files are corrupt or incomplete", async () => {
  // a manifest that is JSON but not a manifest
  await withHost({ "pa/districts/manifest.json": JSON.stringify({ schema_version: "nonsense" }) }, "404", async () => {
    await assert.rejects(loadBundle(fetchReader("/bundles/pa/districts")), (e: unknown) => e instanceof BundleError && e.code !== "not_found");
  });
  // a good manifest whose draws file is missing: the bundle is broken, not absent
  await withHost({ "pa/districts/manifest.json": fixture("manifest.json") }, "html", async () => {
    await assert.rejects(loadBundle(fetchReader("/bundles/pa/districts")), (e: unknown) => e instanceof BundleError && e.code === "read_failed");
  });
  // the red box is shown for every failure except "not on the site"
  const gate = read("app/src/components/BundleGate.tsx");
  assert.match(gate, /if \(e instanceof BundleError && e\.code === "not_found"\) setMissing\(true\);\s*else setError/);
  assert.match(gate, /<h2>This run bundle could not be used<\/h2>/);
});

test("every page, for an uncovered state: the availability panel, not an error box", () => {
  const gate = read("app/src/components/BundleGate.tsx");
  // district map and chamber view (BundleGate): the state is looked up in the index before anything is fetched
  assert.match(gate, /const known = index \? covered\.some\(\(c\) => c\.abbr === abbr\)/);
  assert.match(gate, /if \(known === false \|\| missing\) \{[\s\S]*?<NotCovered /);
  assert.match(read("app/src/entries/map.tsx"), /<BundleGate>/);
  assert.match(read("app/src/entries/chamber.tsx"), /<BundleGate page="The chamber view">/);
  // workspace: the State menu and the panel, instead of silently opening Pennsylvania
  const ws = read("app/src/components/workspace/Workspace.tsx");
  // D-535: the workspace's states are the site index's (workspaceStates), so "covered" is read from that list
  assert.match(ws, /const list = index \? workspaceStates\(index\) : workspaceStates\(null\)\.slice\(\)\.sort/);
  assert.match(ws, /if \(away && !index\) return <main .*Loading the workspace\./);
  assert.match(ws, /const away = asked && !list\.some\(\(s\) => s\.abbr === asked\) \? asked : null;/);
  assert.match(ws, /<NotCovered abbr=\{away\} page="The workspace"/);
  assert.match(ws, /<option value=\{away\} disabled>Choose a state<\/option>\s*<StateOptions rows=\{index\?\.states \?\? list\} \/>/);
  // compare and guided answer: the panel replaces the red "No results" box; their State menus stay
  for (const f of ["Compare.tsx", "GuidedAnswer.tsx"]) {
    const s = read(`app/src/components/${f}`);
    assert.doesNotMatch(s, /No results for state/, f);
    assert.match(s, /\{unknownState && index && <NotCovered /, f);
  }
  // state data: the panel until a state is chosen, not a silent Kansas
  const sp = read("app/src/components/StatePanels.tsx");
  assert.match(sp, /\{away && <NotCovered abbr=\{away\} page="The state data page"/);
  assert.match(sp, /const away = index && !entry \? abbr : null;/);
  // the 3D map and the national map draw every state (current-law path), so they need no panel
  assert.match(read("app/src/components/hero/FrontDoor.tsx"), /No bill or reform results for /);
});

test("the panel's words: the state's name, where its figures are, links home, national map and state data; no file words or codes", () => {
  const s = read("app/src/components/NotCovered.tsx");
  assert.match(s, /NJ: "New Jersey"/);
  assert.equal(Object.keys(s.match(/STATE_NAMES[^=]*= \{([\s\S]*?)\};/)![1]!.match(/\b[A-Z]{2}:/g)!).length, 51);
  assert.match(s, /\{page\} is available for \{andList\(covered\.map\(\(c\) => c\.name\)\)\}\./);
  assert.match(s, /see its statewide answer on the <a href=\{`\$\{BASE\}\?state=\$\{abbr\}`\}>3D map<\/a> and its row on the <a href=\{`\$\{BASE\}national\/\?show=\$\{abbr\}`\}>national map<\/a>/);
  assert.match(s, /<a href=\{`\$\{BASE\}states\/`\}>state data<\/a>/);
  assert.doesNotMatch(s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, ""), /bundle|manifest|read_failed|not_found/i, "no file words on screen");
  assert.doesNotMatch(s, /role="alert"|panel-error/);
  // the covered lists come from the site's own index (or the workspace's list), so the wording follows the rollout
  assert.match(read("app/src/components/BundleGate.tsx"), /\(index\?\.states \?\? \[\]\)\.filter\(\(s\) => s\.districts\)/);
});

// Paul, 2026-12-10: "all states need counties/house/senate districts". Each state's layers come from its own map file,
// read on demand; until it exists the missing tabs are hidden and the legend says "not yet for this state".
import { NO_DISTRICTS, STATE_MAP_FILE, UNICAMERAL, levelTabLabel, parseStateMap } from "../../app/src/components/hero/stateMap.ts";

const sq = (x: number) => ({ type: "Polygon", coordinates: [[[x, 0], [x + 1, 0], [x + 1, 1], [x, 1], [x, 0]]] });
const fc = (props: Record<string, unknown>[]) => ({ type: "FeatureCollection", features: props.map((p, i) => ({ type: "Feature", geometry: sq(i), properties: p })) });

test("state map file: counties, House and Senate read with their ids and names; Nebraska's one chamber; DC without districts", () => {
  assert.equal(STATE_MAP_FILE, "map.json");
  const nj = parseStateMap("NJ", { levels: { counties: fc([{ geoid: "34003", name: "Bergen County" }]), house: fc([{ district: "38" }]), senate: fc([{ id: "38", name: "Senate District 38" }]) } });
  assert.deepEqual(nj.counties!.features[0]!.properties, { id: "34003", name: "Bergen County" });
  assert.deepEqual(nj.house!.features[0]!.properties, { id: "38", name: "38" });
  assert.equal(nj.senate!.features.length, 1);
  assert.equal(parseStateMap("NJ", { levels: { counties: fc([{ name: "no id" }]) } }).counties, null, "a feature without an id is left out");
  const ne = parseStateMap("NE", { levels: { legislative: fc([{ district: "12" }]) } });
  assert.ok(UNICAMERAL.has("NE"));
  assert.equal(ne.house, null);
  assert.equal(ne.senate!.features.length, 1);
  assert.equal(levelTabLabel("NE", "senate", "Senate districts"), "Legislative districts");
  assert.equal(levelTabLabel("NJ", "senate", "Senate districts"), "Senate districts");
  const dc = parseStateMap("DC", { levels: { counties: fc([{ geoid: "11001", name: "District of Columbia" }]), house: fc([{ district: "1" }]) } });
  assert.ok(NO_DISTRICTS.has("DC"));
  assert.equal(dc.house, null);
  assert.equal(dc.senate, null);
});

test("the map loads only the chosen state's file, hides tabs it has no shapes for and says which are not yet built", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  const build = read("app/vite.config.ts");
  assert.match(build, /mapFiles = menuRows\.filter\(s => existsSync\(join\(root, "public", "bundles", s\.abbr\.toLowerCase\(\), "map\.json"\)\)\)/);
  assert.match(build, /__GLASSBOX_MAP_FILES__: JSON\.stringify\(mapFiles\.map\(s => s\.abbr\)\)/);
  for (const code of ["us", "pa", "mt"]) assert.equal(existsSync(join(ROOT, "app", "public", "bundles", code, "map.json")), false);
  assert.ok(existsSync(join(ROOT, "app", "public", "hero", "geo.json")));
  assert.match(src, /if \(!__GLASSBOX_MAP_FILES__\.includes\(sel\) \|\| NO_DISTRICTS\.has\(sel\) \|\| !geo\) return;\s*let live = true;[\s\S]{0,200}?void loadStateMap\(sel, BASE, geo\.insets\)/);
  assert.match(src, /\(\["counties", "house", "senate"\] as const\)\.filter\(\(l\) => areaGeo\[l\]\.features\.length > 0\)/);
  assert.match(src, /: not yet for this state\./);
  assert.match(src, /title = areaLabel\(level, raw, id, sel\)/, "hover names on the loaded layers");
  assert.match(read("app/src/components/hero/stateMap.ts"), /if \(!\(e instanceof MissingFileError\)\)/);
});
