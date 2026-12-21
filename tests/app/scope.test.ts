// Map and scoping (docs/GLASSBOX-DASHBOARD-SPEC.md Section 4, Phase D): selecting a county or district changes every
// panel's source; map, ranked and place rows are read as stored with their source; "not available" never becomes a number.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers } from "../../app/lib/answers.ts";
import { districtBaseline } from "../../app/lib/districtBaselines.ts";
import { districtBaselines } from "../../app/scripts/district-baselines.ts";
import { loadBundle, type BundleReader } from "../../app/lib/loader.ts";
import {
  areaCsv, classify, fixedBreaks, formatShare, nhAreaRows, paAreaRows, panelSources, rankRows, searchPlaces, stateRows, E191_NOTE,
  type HeroFile, type PanelSources, type Place,
} from "../../app/lib/scope.ts";
import { parseView, triple, type Geo, type WorkspaceFile } from "../../app/lib/workspace.ts";

/** RFC 6901 JSON Pointer lookup. */
function pointerGet(doc: unknown, ptr: string): never {
  let x: unknown = doc;
  for (const k of ptr.split("/").slice(1).map((t) => t.replace(/~1/g, "/").replace(/~0/g, "~"))) x = (x as Record<string, unknown>)[k];
  return x as never;
}

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public");
const read = (p: string) => JSON.parse(readFileSync(join(PUB, p), "utf8"));
const w = read("bundles/pa/workspace.json") as WorkspaceFile;
const hero = read("bundles/hero.json") as HeroFile;
const pa = parseAnswers(read("bundles/pa/answers.json"));
const nh = parseAnswers(read("bundles/nh/answers.json"));
const fileReader = (dir: string): BundleReader => ({
  json: async (p: string) => JSON.parse(readFileSync(join(dir, p), "utf8")),
  text: async (p: string) => readFileSync(join(dir, p), "utf8"),
} as unknown as BundleReader);

const PANELS: (keyof PanelSources)[] = ["timeline", "results", "funnel", "levers", "outputs", "map"];
const srcFor = (geo: Geo, policy: "hb2186" | "current" = "hb2186") => panelSources("PA", geo, policy, "typical");

test("selecting a county or district changes every panel's source path", () => {
  const state = srcFor({ kind: "state", id: null });
  const county = srcFor({ kind: "county", id: "42003" });
  const house = srcFor({ kind: "house", id: "101" });
  const senate = srcFor({ kind: "senate", id: "001" });
  const county2 = srcFor({ kind: "county", id: "42101" });
  for (const p of PANELS) {
    const all = [state[p], county[p], house[p], senate[p], county2[p]];
    assert.equal(new Set(all).size, all.length, `${p}: every scope reads its own source (${all.join(" | ")})`);
  }
  // every county panel names the county; every district panel names the district (D-395: the funnel reads the area's own files)
  for (const p of PANELS.filter((x) => x !== "map")) assert.match(county[p], /42003/, p);
  for (const p of PANELS.filter((x) => x !== "map")) assert.match(house[p], /house\/101|house 101/, p);
  assert.equal(house.funnel, "bundles/pa/funnel_geo/house/101.json and bundles/pa/pencils/house/101.json");
  assert.equal(county.funnel, "bundles/pa/funnel_geo/county/42003.json and bundles/pa/pencils/county/42003.json");
  assert.equal(state.funnel, "bundles/pa/funnel_geo/state/42.json and bundles/pa/pencils/state/42.json");
  for (const x of [state, county, house, senate, county2]) for (const f of x.funnel.split(" and ")) assert.ok(existsSync(join(ROOT, "app", "public", f)), f);
  // the result source points at a real cite holding the figure the panel shows
  const ptr = county.results.split("#")[1]!;
  assert.deepEqual(triple(pointerGet(w, ptr)), triple(w.counties["42003"]!.policy.hb2186!.added_five_year.typical!));
  // New Hampshire: a district changes every panel too
  const nhState = panelSources("NH", { kind: "state", id: null }, "middle", "typical", { nhChoiceIndex: 1 });
  const nhHouse = panelSources("NH", { kind: "house", id: "101" }, "middle", "typical", { nhChoiceIndex: 1 });
  for (const p of PANELS) assert.notEqual(nhState[p], nhHouse[p], p);
});

test("the workspace screen prints each panel's scoped source and wires the map, place list and ranked list to the scope", () => {
  const ui = readFileSync(join(ROOT, "app", "src", "components", "workspace", "Workspace.tsx"), "utf8");
  // Phase F (D-350): each panel's scoped source sits behind its "Show sources" toggle (hidden, not removed)
  for (const p of PANELS.filter((p) => p !== "map")) assert.match(ui, new RegExp(`read\\(src\\.${p}\\)`), p);
  // The map can use a different geography and measure from the answer card.
  // Its own source must follow the layer, with a precise citation on each row.
  const mapSource = ui.slice(ui.indexOf("const mappedSource ="), ui.indexOf("const context =", ui.indexOf("const mappedSource =")));
  assert.ok(mapSource.includes('level === "states" ? "bundles/hero.json'));
  assert.ok(mapSource.includes('st === "PA" ? `bundles/pa/workspace.json${yours ? " and bundles/pa/levers.json" : ""}, ${level}`'));
  assert.ok(mapSource.includes('measure === "current" ? `bundles/${folder}/state_panel.json#/baseline/districts/${level}`'));
  assert.ok(mapSource.includes(': `bundles/${folder}/districts/draws.json#/districts/${level}`'));
  assert.ok(ui.includes('source={`${mappedSource}. Boundaries from the Census Bureau.`}'));
  assert.match(ui, /onPickArea=\{onPickArea\}/);
  assert.match(ui, /if \(level !== "states"\) \{ scopeTo\(\{ kind: level, id \}\)/);
  assert.match(ui, /onPickPlace=\{[^\n]*scopeTo\(\{ kind: p.kind, id: p.id \}\)/);
  const sp = readFileSync(join(ROOT, "app", "src", "components", "workspace", "ScopePanel.tsx"), "utf8");
  assert.ok(sp.includes('<PanelSources panel="ranked" lines={[`Source: ${source}`]} />'));
  assert.match(sp, /<td title=\{namedCodes\(r\.src\)\}/);
  assert.match(sp, /<WorkspaceMap [^>]*onPick=\{pickArea\}/);
  assert.match(sp, /onClick=\{\(\) => pickArea\(r\.id\)\}/);
  assert.match(sp, /const pickArea = \(id: string\) => \{[^}]*onPickArea\(id\)/, "map and list share a single area selection");
  assert.match(sp, /onClick=\{\(\) => pickPlace\(p\)\}/);
  assert.match(sp, /const pickPlace = \(p: Place\) => \{[^}]*onPickPlace\(p\)/, "place list scopes the workspace");
  assert.match(sp, /ArrowDown/, "place list keyboard navigation");
  const css = readFileSync(join(ROOT, "app", "src", "theme", "workspace.css"), "utf8");
  assert.match(css, /:focus-visible \{ outline: 3px solid/, "visible focus state");
});

test("Pennsylvania rows: every figure equals its workspace cite; current paths are typical only; not available stays null", () => {
  const names: Record<string, string> = {};
  for (const m of ["added", "current"] as const) {
    const rows = paAreaRows(w, names, "county", "hb2186", "typical", m);
    assert.equal(rows.length, 67);
    for (const r of rows) {
      const c = m === "added" ? w.counties[r.id]!.policy.hb2186!.added_five_year.typical! : w.counties[r.id]!.current.five_year!;
      assert.deepEqual(r.q, triple(c));
      assert.equal(r.value, triple(c)![1]);
      assert.deepEqual(triple(pointerGet(w, r.src.split("#")[1]!)), triple(c), r.src);
    }
  }
  const down = paAreaRows(w, names, "house", "hb2186", "downturn", "current");
  assert.ok(down.every((r) => r.q === null && r.value === null && /typical economy only/.test(r.note ?? "")));
  const none = paAreaRows(w, names, "senate", "current", "typical", "added");
  assert.ok(none.every((r) => r.value === null && r.note));
  // a district the bill does not reach for a settled reason: 0 in every draw, marked
  const tod = paAreaRows(w, names, "house", "tod", "typical", "added");
  const nr = tod.filter((r) => r.reached === false);
  assert.ok(nr.length > 0 && nr.every((r) => r.q && r.q[0] === 0 && r.q[2] === 0 && !r.reach));
  // D-360: where the bill's reading leaves the place out (SB 1346 in Philadelphia and Pittsburgh), "uncertain reach", never a ranked 0
  const sb = paAreaRows(w, names, "house", "sb1346", "typical", "added");
  const un = sb.filter((r) => r.reach === "uncertain");
  assert.equal(un.length, Object.values(w.districts.house).filter((u) => u.policy.sb1346?.reached === false).length);
  assert.ok(un.length > 0 && un.every((r) => r.q === null && r.value === null && /^uncertain reach: .*question for counsel/.test(r.note ?? "")));
  const phl = paAreaRows(w, names, "county", "sb1346", "typical", "added").find((r) => r.id === "42101")!;
  assert.equal(phl.reach, "uncertain");
  assert.equal(paAreaRows(w, names, "county", "sb1346", "typical", "added").find((r) => r.id === "42003")!.reach, undefined);
  // share: a ratio of the two medians, no range
  const sh = paAreaRows(w, names, "county", "hb2185", "typical", "share");
  const r = sh.find((x) => x.id === "42003")!;
  assert.equal(r.q, null);
  assert.equal(r.value, w.counties["42003"]!.policy.hb2185!.added_five_year.typical!.q[1] as number / (w.counties["42003"]!.current.five_year!.q[1] as number));
  assert.match(r.note!, /no range/);
  assert.equal(formatShare(null), "no figure");
});

test("national view: current path from each published state run; added homes only in the state in scope", () => {
  const cur = stateRows(hero, w, nh, "PA", "hb2186", "typical", "current");
  assert.equal(cur.length, 50); // every state and DC except Montana, which is sealed
  assert.ok(!cur.some((r) => r.id === "MT"));
  const paRow = cur.find((r) => r.id === "PA")!;
  assert.deepEqual(paRow.q, [pa.context.baseline_five_year.p10, pa.context.baseline_five_year.p50, pa.context.baseline_five_year.p90]);
  const nhRow = cur.find((r) => r.id === "NH")!;
  assert.deepEqual(nhRow.q, [nh.context.baseline_five_year.p10, nh.context.baseline_five_year.p50, nh.context.baseline_five_year.p90]);
  const add = stateRows(hero, w, nh, "PA", "hb2186", "typical", "added");
  assert.deepEqual(add.filter((r) => r.value !== null).map((r) => r.id), ["PA"]);
  assert.ok(add.filter((r) => r.id !== "PA").every((r) => r.q === null && /no figure/.test(r.note!)));
  const nhAdd = stateRows(hero, w, nh, "NH", "adu", "typical", "added").find((r) => r.id === "NH")!;
  const c = nh.choices.find((x) => x.id === "adu")!.conditions.typical!.five_year;
  assert.deepEqual(nhAdd.q, [c.p10, c.p50, c.p90]);
  // other economies: the published state runs are typical only
  assert.ok(stateRows(hero, w, nh, "PA", "current", "downturn", "current").filter((r) => r.value !== null).every((r) => r.id === "PA" || r.id === "NH"));
});

test("New Hampshire districts: added homes use the district bundle, current law uses its own typical-economy panel", async () => {
  const b = await loadBundle(fileReader(join(PUB, "bundles", "nh", "districts")));
  const draws = read("bundles/nh/districts/draws.json") as { districts: Record<string, Record<string, Record<string, { p10: number; p50: number; p90: number }>>> };
  const rows = nhAreaRows(b, "house", "middle", "typical", "added");
  assert.equal(rows.length, Object.keys(draws.districts.house!).length);
  for (const r of rows) { const s = draws.districts.house![r.id]!.middle!; assert.deepEqual(r.q, [s.p10, s.p50, s.p90]); }
  const missing = nhAreaRows(b, "senate", "middle", "typical", "current");
  assert.ok(missing.length > 0);
  assert.ok(missing.every((r) => r.q === null && r.value === null && r.note === "No published district estimate"));
  const table = districtBaselines(join(PUB, "bundles"));
  const baseline = (id: string) => districtBaseline("NH", "senate", id, "typical", table);
  const current = nhAreaRows(b, "senate", "middle", "typical", "current", undefined, baseline);
  const panel = read("bundles/nh/state_panel.json");
  assert.equal(current.length, panel.baseline.districts.senate.length);
  for (const row of current) {
    const idx = panel.baseline.districts.senate.findIndex((r: { district: string }) => r.district === row.id);
    assert.ok(idx >= 0, row.id);
    const q = panel.baseline.districts.senate[idx].five_year.q;
    assert.deepEqual(row.q, q);
    assert.equal(row.value, q[1]);
    assert.equal(row.src, `bundles/nh/state_panel.json#/baseline/districts/senate/${idx}/five_year`);
  }
  for (const economy of ["downturn", "expansion"] as const) {
    const unavailable = nhAreaRows(b, "senate", "middle", economy, "current", undefined, baseline);
    assert.equal(unavailable.length, current.length);
    assert.ok(unavailable.every((r) => r.q === null && r.value === null && r.note === "District estimates use the typical economy only"));
  }
  // D-535: the district bundle carries all five benchmarks; a Pennsylvania bill has no New Hampshire district figure
  assert.ok(nhAreaRows(b, "senate", "parking", "typical", "added").every((r) => r.value !== null));
  assert.ok(nhAreaRows(b, "senate", "hb2186", "typical", "added").every((r) => r.value === null && /covers the ADU, Missing-middle, Parking, Transit-oriented and Fee benchmarks only/.test(r.note!)));
  assert.ok(nhAreaRows(b, "senate", "adu", "downturn", "added").every((r) => r.value === null));
  // county scope is not offered for New Hampshire
  assert.equal(parseView("?state=NH&geo=county:33011", 2031).geo.kind, "state");
  assert.equal(parseView("?state=NH&policy=hb2186", 2031).policy, "current");
});

test("ranking, legend classes and search", () => {
  const rows = paAreaRows(w, {}, "county", "hb2186", "typical", "added");
  const ranked = rankRows([...rows, { id: "x", name: "Zed", q: null, value: null, src: "", cite: "", note: "not available", reached: null }]);
  for (let i = 1; i < ranked.length - 1; i++) assert.ok(ranked[i - 1]!.value! >= ranked[i]!.value!);
  assert.equal(ranked.at(-1)!.id, "x");
  // D-429: fixed breaks, the same for every policy and economy at a level; each area sits inside its class's edges
  const br = fixedBreaks("PA", "county", "added");
  const cls = classify(ranked, br);
  assert.equal(cls.labels.length, 5);
  assert.equal(cls.classOf.x, -1);
  const edges = [-Infinity, ...br.cuts, Infinity];
  for (const r of rows) { const c = cls.classOf[r.id]!; assert.ok(r.value! >= edges[c]! && r.value! < edges[c + 1]!); }
  assert.equal(cls.counts.reduce((a, b) => a + b, 0), rows.filter((r) => r.value !== null).length);
  const places: Place[] = [{ kind: "county", id: "42003", name: "Allegheny County", kindLabel: "County" }, { kind: "house", id: "101", name: "State House District 101", kindLabel: "House district" }];
  assert.deepEqual(searchPlaces(places, "alle").map((p) => p.id), ["42003"]);
  assert.deepEqual(searchPlaces(places, "101").map((p) => p.id), ["101"]);
  assert.equal(searchPlaces(places, " ").length, 2);
});

test("CSV output: stored figures with their sources; a missing figure is blank and says not available", () => {
  const c = w.counties["42003"]!.current.five_year!;
  const csv = areaCsv("Allegheny County", [{ what: "Current path", q: triple(c), src: "s" }, { what: "Added", q: null, src: "", note: "not available" }]);
  const lines = csv.trim().split("\n");
  assert.equal(lines[1], `Allegheny County,Current path,${(c.q as number[]).join(",")},s,`);
  assert.equal(lines[2], "Allegheny County,Added,,,,,not available");
});

test("caveats and text rules: E-191 line has no figure; no dashes in the Phase D files (banned words: Rules Gate R13 and R19)", () => {
  assert.doesNotMatch(E191_NOTE.replace(/E-191|D-347|freeze-3/g, ""), /\d/);
  const files = ["app/lib/scope.ts", "app/src/components/workspace/ScopePanel.tsx", "app/src/components/workspace/WorkspaceMap.tsx", "app/src/components/workspace/Workspace.tsx"];
  for (const f of files) {
    const s = readFileSync(join(ROOT, f), "utf8");
    assert.doesNotMatch(s, /[–—]/, f);
  }
  const ui = readFileSync(join(ROOT, files[3]!), "utf8");
  assert.match(ui, /E191_NOTE/);
  assert.match(ui, /sensitivity_note/);
  assert.match(ui, /Official figures/);
});
