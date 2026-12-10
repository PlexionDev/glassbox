/**
 * Per-state map file (D-460 (states lane); docs/MAP-FILE.md): the schema check, the ring encoding, and every committed
 * bundles/<st>/map.json: valid, its runs the answer bundle's, and every figure equal to its run where the run file is here.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { decodeRing, encodeRing, layerGeoJSON, parseMapFile, MAP_SCHEMA, type MapFile } from "../../app/lib/mapfile.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app/public/bundles");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const sample = (): MapFile => ({
  schema: MAP_SCHEMA, state: "Testland", abbr: "TL", fips: "99", created: "2026-12-10", years: [2027, 2028, 2029, 2030, 2031], economy: "typical", unit: "homes", scale: 1000,
  choices: [{ id: "current", label: "Current law", kind: "current", scenario: null, measure: "m" }, { id: "adu", label: "ADU", kind: "reform", scenario: "adu_benchmark", measure: "m" }],
  runs: { current: { run_id: "x", run_json_sha256: "0".repeat(64), command: "c" } },
  layers: { counties: { label: "Counties", shapes: "s", tolerance_degrees: 0.004, src: { current: { run: "current", array: "/baseline/counties", key: "geoid", field: "five_year_total" } },
    features: [{ id: "99001", name: "A County", polygons: [[encodeRing([[-80, 40], [-79, 40], [-79, 41], [-80, 40]], 1000)]], fig: { current: [1, 2, 3], adu: null } }] } },
  missing: { house: "none", senate: "none" }, notes: [],
});

test("ring encoding round-trips at the file's scale", () => {
  const r = [[-80.1234, 40.5], [-79.9, 40.5], [-79.9, 41.25], [-80.1234, 40.5]];
  const e = encodeRing(r, 1000);
  assert.deepEqual(e, [-80123, 40500, 223, 0, 0, 750]);
  assert.deepEqual(decodeRing(e, 1000), [[-80.123, 40.5], [-79.9, 40.5], [-79.9, 41.25], [-80.123, 40.5]]);
});

test("schema check: a valid file passes; each kind of fault is refused", () => {
  assert.equal(parseMapFile(sample()).abbr, "TL");
  const g = layerGeoJSON(sample(), "counties", "current")!;
  assert.equal(g.features[0]!.properties.p50, 2);
  const bad = (f: (m: J) => void, re: RegExp) => { const m = sample() as J; f(m); assert.throws(() => parseMapFile(m), re); };
  bad((m) => { m.schema = "x"; }, /schema/);
  bad((m) => { delete m.missing.house; }, /neither present nor explained/);
  bad((m) => { m.layers.counties.features[0].fig.current = [3, 2, 1]; }, /ordered/);
  bad((m) => { m.layers.counties.features[0].fig.other = [1, 2, 3]; }, /unknown choice/);
  bad((m) => { m.layers.counties.features[0].polygons = [[[1, 2, 3]]]; }, /bad polygons/);
  bad((m) => { m.choices = m.choices.slice(1); }, /current/);
});

const files = existsSync(B) ? readdirSync(B).filter((d) => existsSync(join(B, d, "map.json"))) : [];
for (const d of files) {
  test(`${d}/map.json: valid, its runs the answer bundle's, figures equal to the runs`, () => {
    const m = parseMapFile(JSON.parse(readFileSync(join(B, d, "map.json"), "utf8")));
    const a = JSON.parse(readFileSync(join(B, d, "answers.json"), "utf8")) as J;
    for (const [k, r] of Object.entries(m.runs)) assert.equal(r.run_json_sha256, a.runs[k].run_json_sha256);
    for (const [lid, l] of Object.entries(m.layers)) for (const [cid, s] of Object.entries(l!.src)) {
      const f = join(ROOT, "outputs/app-runs", `${d}-${s.run}`, `run_${m.fips}.json`);
      if (!existsSync(f)) continue;
      const run = JSON.parse(readFileSync(f, "utf8")) as J;
      const rows = s.array.split("/").slice(1).reduce((x: J, t) => x[t], run) as unknown as J[];
      for (const feat of l!.features) {
        const row = rows.find((r) => String(r[s.key]) === feat.id);
        const v = s.field.split("/").reduce((x: J | undefined, t) => x?.[t], row);
        const want = !v ? null : cid === "current" || lid === "counties" ? [v.p10, v.p50, v.p90] : v.reached ? [v.homes_added_five_year.p10, v.homes_added_five_year.p50, v.homes_added_five_year.p90] : [0, 0, 0];
        assert.deepEqual(feat.fig[cid] ?? null, want, `${d} ${lid} ${feat.id} ${cid}`);
      }
    }
  });
}
