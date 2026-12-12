/**
 * D-519 (senator judge, round 2): the 3D map's heat shows the bill's added homes, never base density, and every surface
 * says the one true thing about how district figures are made.
 *
 * 1. heatField, honest (the bill views): an area with 0 added homes stays at 0 everywhere, even beside a hot
 *    neighbour; every cell stays between AREA_KEEP of its own area's figure and all of it; nearZeroOff sets an area under
 *    HEAT_FLOOR of the choice's largest area to 0.
 * 2. Pennsylvania's committed figures: under SB 1346 Senate District 1 (Philadelphia, not reached) and under HB 2186
 *    Philadelphia's Senate districts (median 5) are drawn flat, as the bill views now compute them.
 * 3. The district method: the hero card, "How was this made?", the workspace and the written outputs read the shared
 *    string (app/lib/select.ts DISTRICT_SPLIT_LINE); the bundles' notes carry the same words; nothing on those
 *    surfaces says "by population" or "exact for medians" any more.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { AREA_KEEP, HEAT_FLOOR, heatField, heatGrid, nearZeroOff } from "../../app/src/components/hero/heatSurface.ts";
import { DISTRICT_SPLIT, DISTRICT_SPLIT_LIMIT, DISTRICT_SPLIT_LINE } from "../../app/lib/select.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");

const square = (x0: number, y0: number, s: number) => ({ type: "Polygon", coordinates: [[[x0, y0], [x0 + s, y0], [x0 + s, y0 + s], [x0, y0 + s], [x0, y0]]] });

test("capped heat: an area with no added homes stays flat beside a hot neighbour; no cell is above its own area", () => {
  // a small hot area between two large zero areas, and one large modest area
  const shapes = [square(-80, 40, 1), square(-79, 40, 0.2), square(-78.8, 40, 1), square(-80, 37.8, 2.2)];
  const g = heatGrid(shapes, 240, 0.5);
  const vals = [0, 400, 0, 50];
  const loose = heatField(g, vals);
  const capped = heatField(g, vals, true);
  let leaked = 0;
  for (let i = 0; i < capped.length; i++) {
    const id = g.ids[i]!;
    if (id < 0) continue;
    assert.ok(capped[i]! <= vals[id]! + 1e-6, `cell above its area's figure (area ${id})`);
    // inside (away from the state's own outline) a cell keeps at least AREA_KEEP of its area's figure
    if (g.edge[i] === 1) assert.ok(capped[i]! >= AREA_KEEP * vals[id]! - 1e-3, `area ${id} washed out`);
    if (vals[id] === 0) { assert.equal(capped[i], 0, `zero area ${id} glows`); if (loose[i]! > 0) leaked++; }
  }
  assert.ok(leaked > 0, "the uncapped field did lend the neighbour's homes to the zero areas (what the judge saw)");
  // near-zero areas (under HEAT_FLOOR of this choice's largest area) are set flat before the field is made
  assert.deepEqual(nearZeroOff([0, 400, 5, 50]), [0, 400, 0, 50]);
  assert.ok(5 / 400 < HEAT_FLOOR && 50 / 400 >= HEAT_FLOOR);
  const tiny = heatField(g, nearZeroOff([0, 400, 0, 5]), true);
  for (let i = 0; i < tiny.length; i++) if (g.ids[i] === 3) assert.equal(tiny[i], 0, "5 against 400 is under the floor");
});

test("Pennsylvania: Philadelphia's Senate districts are drawn flat under SB 1346 (not reached) and HB 2186 (median 5)", () => {
  const d = JSON.parse(read("app/public/bundles/pa/districts/draws.json")) as { districts: Record<string, Record<string, Record<string, { p50: number }>>>; detail: Record<string, Record<string, Record<string, { reached?: boolean }>>> };
  const senate = d.districts.senate!;
  for (const bill of ["hb2186", "sb1346"]) {
    const ids = Object.keys(senate);
    const p50s = ids.map((id) => (d.detail?.senate?.[id]?.[bill]?.reached === false ? 0 : senate[id]?.[bill]?.p50 ?? 0));
    const drawn = nearZeroOff(p50s);
    for (const id of ["001", "003", "005"]) assert.equal(drawn[ids.indexOf(id)], 0, `${bill} Senate ${id} (${p50s[ids.indexOf(id)]}) would glow`);
    assert.ok(drawn.filter((v) => v > 0).length > 30, `${bill}: most districts still drawn`);
  }
});

test("one true district method, from one shared string, on every surface", () => {
  assert.match(DISTRICT_SPLIT, /by where homes were built in the county in recent years \(Census building permits by place\)/);
  assert.match(DISTRICT_SPLIT, /district medians do not add to the state median/);
  assert.equal(DISTRICT_SPLIT_LINE, `District figures: ${DISTRICT_SPLIT} ${DISTRICT_SPLIT_LIMIT}`);
  for (const f of ["app/src/components/hero/FrontDoor.tsx", "app/src/components/hero/HeroDialogs.tsx", "app/src/components/workspace/Workspace.tsx", "app/lib/outputs/generate.ts"]) {
    const src = read(f);
    assert.match(src, /DISTRICT_SPLIT_LINE/, f);
    assert.doesNotMatch(src, /out to its districts by population|exact for medians|as in the published district results; district ranges are a share/, f);
  }
  assert.match(read("app/scripts/build-bundles.ts"), /\$\{DISTRICT_SPLIT\} \$\{DISTRICT_SPLIT_LIMIT\}/);
  for (const st of ["pa", "nh", "in", "ks", "ok"]) {
    const note = (JSON.parse(read(`app/public/bundles/${st}/districts/manifest.json`)) as { note: string }).note;
    assert.ok(note.includes(DISTRICT_SPLIT) && note.includes(DISTRICT_SPLIT_LIMIT), `${st}: the bundle's note says the shared words`);
    assert.doesNotMatch(note, /\(ACS, by legislative district\)/, `${st}: the shares are named as the run made them`);
  }
});

test("Kansas has House and Senate district shapes in its bundle, like the other states", () => {
  const m = JSON.parse(read("app/public/bundles/ks/districts/manifest.json")) as { files: Record<string, string> };
  assert.deepEqual(m.files, { draws: "draws.json", geometry: "shapes.json", districts: "districts.json" });
  const shapes = JSON.parse(read("app/public/bundles/ks/districts/shapes.json")) as { features: { properties: { chamber: string } }[] };
  assert.equal(shapes.features.filter((f) => f.properties.chamber === "house").length, 125);
  assert.equal(shapes.features.filter((f) => f.properties.chamber === "senate").length, 40);
  const idx = JSON.parse(read("app/public/bundles/index.json")) as { states: { abbr: string; coverage: { level: string } }[] };
  assert.equal(idx.states.find((s) => s.abbr === "KS")?.coverage.level, "complete");
});
