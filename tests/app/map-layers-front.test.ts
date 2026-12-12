// Front lane, states core lane's request: the map page reads each state's layers from bundles/<st>/map.json under the
// contract (docs/MAP-FILE.md, app/lib/mapfile.ts), moves Alaska and Hawaii into the national map's insets, shows the
// file's reason for a layer it does not have, and takes its state list and budget folders from the site index.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { MAP_SCHEMA, encodeRing, type MapFile } from "../../app/lib/mapfile.ts";
import { insetPoint, parseStateMap, type Inset } from "../../app/src/components/hero/stateMap.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const geo = JSON.parse(read("app/public/hero/geo.json")) as { insets: Record<string, Inset> };

const square = (x: number, y: number) => [encodeRing([[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]], 1000)];
function file(abbr: string, fips: string, layers: MapFile["layers"], missing: MapFile["missing"]): MapFile {
  return { schema: MAP_SCHEMA, state: abbr, abbr, fips, created: "2026-12-10", years: [2027, 2028, 2029, 2030, 2031], economy: "typical", unit: "homes",
    scale: 1000, choices: [{ id: "current", label: "Current law", kind: "current", scenario: null, measure: "homes" }], runs: {}, layers, missing, notes: [] };
}
const layer = (ids: string[], x: number, y: number) => ({ label: "L", shapes: "s", tolerance_degrees: 0.01, src: {},
  features: ids.map((id, i) => ({ id, name: `Area ${id}`, polygons: [square(x + i, y)], fig: { current: [1, 2, 3] as [number, number, number] } })) });

test("a contract file: layers to GeoJSON with ids and names; a missing layer carries the file's reason", () => {
  const m = file("OH", "39", { counties: layer(["39001", "39003"], -84, 39), house: layer(["001"], -83, 40) }, { senate: "Senate district shapes are not built yet." });
  const s = parseStateMap("OH", m);
  assert.deepEqual(s.counties!.features.map((f) => [f.properties.id, f.properties.name]), [["39001", "Area 39001"], ["39003", "Area 39003"]]);
  assert.equal(s.house!.features.length, 1);
  assert.equal(s.senate, null);
  assert.equal(s.missing!.senate, "Senate district shapes are not built yet.");
  const ring = (s.counties!.features[0]!.geometry.coordinates as number[][][][])[0]![0]!;
  assert.deepEqual(ring[0], [-84, 39]);
  assert.throws(() => parseStateMap("OH", { ...m, layers: {}, missing: {} }), /neither present nor explained/);
});

test("Nebraska's one chamber fills the Senate slot; the District of Columbia draws no districts", () => {
  const ne = parseStateMap("NE", file("NE", "31", { counties: layer(["31001"], -99, 41), senate: layer(["001"], -98, 41) }, { house: "Nebraska has one chamber." }));
  assert.equal(ne.house, null);
  assert.equal(ne.senate!.features.length, 1);
  assert.equal(ne.missing!.senate, undefined);
  const dc = parseStateMap("DC", file("DC", "11", { counties: layer(["11001"], -77, 38.8) }, { house: "No legislature.", senate: "No legislature." }));
  assert.equal(dc.house, null);
  assert.equal(dc.senate, null);
});

test("Alaska and Hawaii are moved into the national map's insets, as their outlines in hero/geo.json", () => {
  const ak = geo.insets["02"]!, hi = geo.insets["15"]!;
  assert.deepEqual(insetPoint([ak.source_anchor[0]!, ak.source_anchor[1]!] as [number, number], ak), ak.target);
  // the Aleutians across the antimeridian come west, not east
  assert.ok(insetPoint([179, 52], ak)[0] < ak.target[0]!);
  const s = parseStateMap("AK", file("AK", "02", { counties: layer(["02020"], -150, 61) }, { house: "x", senate: "x" }), geo.insets);
  const [x, y] = (s.counties!.features[0]!.geometry.coordinates as number[][][][])[0]![0]![0]!;
  assert.ok(Math.abs(x! - insetPoint([-150, 61], ak)[0]) < 1e-9 && Math.abs(y! - insetPoint([-150, 61], ak)[1]) < 1e-9);
  const h = parseStateMap("HI", file("HI", "15", { counties: layer(["15001"], -156, 19.5) }, { house: "x", senate: "x" }), geo.insets);
  assert.deepEqual((h.counties!.features[0]!.geometry.coordinates as number[][][][])[0]![0]![0], insetPoint([-156, 19.5], hi));
  // a state without an inset is left where it is
  assert.deepEqual((parseStateMap("OH", file("OH", "39", { counties: layer(["39001"], -84, 39) }, { house: "x", senate: "x" }), geo.insets).counties!.features[0]!.geometry.coordinates as number[][][][])[0]![0]![0], [-84, 39]);
});

test("the map page: state list from the index (statesWithPages), budgets folder from fiscalFolderOf, insets passed to the loader", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /stateIndex \? statesWithPages\(stateIndex\)\.includes\(sel\) : hasPages\(sel\)/);
  assert.match(fd, /nationalRows\(hero, stateIndex\)/);
  assert.match(fd, /fiscalFolder: stateIndex \? fiscalFolderOf\(sel, stateIndex, FISCAL_STATES\) : undefined/);
  assert.match(fd, /loadStateMap\(sel, BASE, geo\.insets\)/);
  assert.match(fd, /missingReasons\.length \? missingReasons\.join\(" "\)/);
  assert.match(read("app/src/components/hero/HeroMore.tsx"), /const folder = fiscalFolder !== undefined \? fiscalFolder : FISCAL_STATES\[state\];/);
});
