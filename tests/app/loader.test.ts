// Tests for the frozen-run bundle loader (app/lib/loader.ts).
// Uses only the synthetic fixture bundle; no model run is read.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { BundleError, loadBundle, normaliseCrosswalkRows, parseManifest, validateDraws, type BundleReader } from "../../app/lib/loader.ts";
import { chamberStats, districtIds } from "../../app/lib/select.ts";

const DIR = join(import.meta.dirname, "..", "..", "app", "public", "fixtures", "frozen-run-fixture");
const read = (f: string): any => JSON.parse(readFileSync(join(DIR, f), "utf8"));

function memReader(files: Record<string, unknown>): BundleReader {
  return {
    async json(p) {
      if (!(p in files)) throw new Error(`missing ${p}`);
      return structuredClone(files[p]);
    },
  };
}
const allFiles = (): Record<string, unknown> => Object.fromEntries(["manifest.json", "draws.json", "districts.json", "crosswalk.json", "districts-shapes.json"].map((f) => [f, read(f)]));

async function rejects(p: Promise<unknown>, code: string): Promise<void> {
  await assert.rejects(p, (e: unknown) => e instanceof BundleError && e.code === code, `expected BundleError ${code}`);
}

test("fixture bundle loads and is marked as a fixture", async () => {
  const b = await loadBundle(memReader(allFiles()));
  assert.equal(b.manifest.fixture, true);
  assert.equal(b.manifest.run_id, "FIXTURE-0000");
  assert.equal(districtIds(b, "house").length, 12);
  assert.equal(districtIds(b, "senate").length, 6);
  assert.equal(chamberStats(b, "house").length, 12 * 2);
  assert.equal(b.crosswalk.length, 18);
});

test("manifest validation: required fields, schema major, duplicate scenarios", () => {
  const m = read("manifest.json");
  assert.doesNotThrow(() => parseManifest(m));
  for (const k of ["run_id", "model_version", "freeze_tag", "scenarios", "files"]) {
    const bad = { ...m };
    delete bad[k];
    assert.throws(() => parseManifest(bad), (e: unknown) => e instanceof BundleError && e.code === "manifest_invalid", k);
  }
  assert.throws(() => parseManifest({ ...m, schema_version: "7.0" }), (e: unknown) => e instanceof BundleError && e.code === "schema_unsupported");
  assert.throws(() => parseManifest({ ...m, scenarios: [m.scenarios[0], m.scenarios[0]] }), /duplicate scenario/);
  assert.throws(() => parseManifest({ ...m, fixture: "yes" }), /fixture/);
  // Unknown extra fields are tolerated (the schema may grow).
  assert.doesNotThrow(() => parseManifest({ ...m, future_field: 1, files: { ...m.files, extra: undefined } }));
});

test("district totals equal the state total in every draw (fixture)", () => {
  const m = parseManifest(read("manifest.json"));
  const d = read("draws.json");
  for (const ch of ["house", "senate"]) {
    for (const s of m.scenarios) {
      for (let i = 0; i < (m.draws as number); i++) {
        let sum = 0;
        for (const per of Object.values<any>(d.districts[ch])) sum += per[s.id][i];
        assert.equal(sum, d.state_total[s.id][i]);
      }
    }
  }
});

test("loader rejects a bundle whose district totals do not sum to the state total", async () => {
  const f = allFiles();
  (f["draws.json"] as any).districts.senate["03"].sb1346[17] += 1;
  await rejects(loadBundle(memReader(f)), "total_mismatch");
  const g = allFiles();
  (g["draws.json"] as any).state_total.hb2186[0] += 5;
  await rejects(loadBundle(memReader(g)), "total_mismatch");
});

test("loader rejects missing series, wrong draw count and non-finite draws", async () => {
  const a = allFiles();
  delete (a["draws.json"] as any).districts.house["05"].hb2186;
  await rejects(loadBundle(memReader(a)), "missing_series");
  const b = allFiles();
  (b["draws.json"] as any).districts.house["05"].hb2186.pop();
  await rejects(loadBundle(memReader(b)), "draws_invalid");
  const c = allFiles();
  (c["draws.json"] as any).districts.house["05"].hb2186[3] = null;
  await rejects(loadBundle(memReader(c)), "draws_invalid");
});

test("loader reports unreadable manifest and invalid manifest", async () => {
  await rejects(loadBundle(memReader({})), "read_failed");
  const f = allFiles();
  delete (f["manifest.json"] as any).freeze_tag;
  await rejects(loadBundle(memReader(f)), "manifest_invalid");
});

test("summaries mode: accepted with a warning; ordering enforced", async () => {
  const f = allFiles();
  const m = f["manifest.json"] as any;
  m.draws = null;
  f["draws.json"] = { mode: "summaries", districts: { house: { "01": { hb2186: { p10: 1, p50: 2, p90: 3 }, sb1346: { p10: 1, p50: 2, p90: 3 } } } } };
  const b = await loadBundle(memReader(f));
  assert.ok(b.warnings.some((w) => w.includes("summaries only")));
  (f["draws.json"] as any).districts.house["01"].hb2186 = { p10: 5, p50: 2, p90: 3 };
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("tolerates the district/crosswalk schema arriving later: aliases, extra columns, missing optionals", async () => {
  const f = allFiles();
  f["districts.json"] = { rows: [{ district_id: 1, SLDTYPE: "lower", extra_col: "x" }] };
  f["crosswalk.json"] = [
    { District: "01", Chamber: "House", Geography: "county:001", population_share: 0.4, method: "area x population", vintage: 2020 },
    { District: "01", Chamber: "House", Geography: "county:002", population_share: 0.6 },
    { District: "zz" }, // unusable row: skipped with a warning
  ];
  const b = await loadBundle(memReader(f));
  assert.equal(b.districts[0]?.district, "1");
  assert.equal(b.districts[0]?.chamber, "house");
  assert.equal(b.crosswalk.length, 2);
  assert.equal(b.crosswalk[0]?.weight_method, "area x population");
  assert.equal(b.crosswalk[1]?.weight_method, "unspecified");
  assert.ok(b.warnings.some((w) => w.includes("skipped")));
  // Optional files may be absent from the manifest entirely.
  const g = allFiles();
  const m = g["manifest.json"] as any;
  m.files = { draws: "draws.json" };
  const b2 = await loadBundle(memReader(g));
  assert.equal(b2.geometry, null);
  assert.equal(b2.crosswalk.length, 0);
});

test("Parquet tables go through an injected reader; without one they are skipped with a warning", async () => {
  const f = allFiles();
  (f["manifest.json"] as any).files.crosswalk = "crosswalk.parquet";
  const without = await loadBundle(memReader(f));
  assert.equal(without.crosswalk.length, 0);
  assert.ok(without.warnings.some((w) => w.includes("Parquet")));
  const withReader = await loadBundle({ ...memReader(f), parquet: async () => [{ district: "01", chamber: "senate", target_geography: "tract:1", pop_share: 1, weight_method: "pop" }] });
  assert.equal(withReader.crosswalk.length, 1);
});

test("crosswalk shares outside [0, 1] are rejected; shares not adding to 1 warn", () => {
  const w: string[] = [];
  assert.throws(() => normaliseCrosswalkRows([{ district: "1", chamber: "house", target_geography: "g", pop_share: 1.5 }], w), /outside/);
  normaliseCrosswalkRows([{ district: "1", chamber: "house", target_geography: "g", pop_share: 0.5 }], w);
  assert.ok(w.some((x) => x.includes("do not add to 1")));
});

test("validateDraws is exported for direct use", () => {
  const m = parseManifest(read("manifest.json"));
  assert.doesNotThrow(() => validateDraws(m, read("draws.json")));
});
