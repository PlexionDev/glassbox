// Tests for the frozen-run bundle loader (app/lib/loader.ts).
// Uses only the synthetic fixture bundle; no model run is read.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { BundleError, loadBundle, normaliseCrosswalkRows, parseManifest, validateDraws, type BundleReader } from "../../app/lib/loader.ts";
import { chamberStats, districtIds, longRangeFor } from "../../app/lib/select.ts";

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
const allFiles = (): Record<string, unknown> => Object.fromEntries(["manifest.json", "draws.json", "districts.json", "crosswalk.json", "districts-shapes.json", "long-range.json"].map((f) => [f, read(f)]));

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

function summariesFiles(): Record<string, unknown> {
  const f = allFiles();
  (f["manifest.json"] as any).draws = null;
  const sm = { hb2186: { p10: 1, p50: 2, p90: 3 }, sb1346: { p10: 1, p50: 2, p90: 3 } };
  f["draws.json"] = { mode: "summaries", state_total: sm, districts: { house: { "01": sm }, senate: { "01": sm } } };
  f["districts.json"] = [];
  f["crosswalk.json"] = [];
  f["districts-shapes.json"] = { type: "FeatureCollection", features: [] };
  delete (f["manifest.json"] as any).files.long_range;
  return f;
}

test("summaries mode: accepted with a warning when manifest.draws is null; ordering enforced", async () => {
  const f = summariesFiles();
  const b = await loadBundle(memReader(f));
  assert.ok(b.warnings.some((w) => w.includes("summaries only")));
  (f["draws.json"] as any).districts.house["01"].hb2186 = { p10: 5, p50: 2, p90: 3 };
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("summaries bypass: summaries mode is rejected when the manifest declares draws", async () => {
  const f = allFiles();
  f["draws.json"] = summariesFiles()["draws.json"];
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("summaries need a state_total and districts; empty districts rejected", async () => {
  const a = summariesFiles();
  delete (a["draws.json"] as any).state_total;
  await rejects(loadBundle(memReader(a)), "draws_invalid");
  const b = summariesFiles();
  (b["draws.json"] as any).districts = {};
  await rejects(loadBundle(memReader(b)), "draws_invalid");
  const c = allFiles();
  (c["draws.json"] as any).districts = {};
  await rejects(loadBundle(memReader(c)), "draws_invalid");
});

test("a dropped district is rejected, with the state total lowered to match", async () => {
  // Drop House district 07 and lower the state total by exactly its draws; the Senate then no longer sums
  // (total_mismatch). Make the bundle unicameral to isolate the id rule: the table still lists "07".
  const g = allFiles();
  const dd = g["draws.json"] as any;
  delete dd.districts.house["07"];
  delete dd.districts.senate;
  (g["manifest.json"] as any).unicameral = true;
  for (const sid of ["hb2186", "sb1346"]) dd.state_total[sid] = dd.state_total[sid].map((_: number, i: number) => Object.values<any>(dd.districts.house).reduce((t, per) => t + per[sid][i], 0));
  await rejects(loadBundle(memReader(g)), "district_mismatch");
  // Same bundle with no district table: the geometry alone still catches it.
  g["districts.json"] = [];
  await rejects(loadBundle(memReader(g)), "district_mismatch");
  // Both chambers kept: the dropped district makes the sums disagree.
  const h = allFiles();
  delete (h["draws.json"] as any).districts.house["07"];
  await rejects(loadBundle(memReader(h)), "total_mismatch");
});

test("extra district in the table, a chamber only in the tables, null geometry properties, unknown chamber key", async () => {
  const a = allFiles();
  (a["districts.json"] as any[]).push({ district: "99", chamber: "house", name: "x" });
  await rejects(loadBundle(memReader(a)), "district_mismatch");
  const b = allFiles();
  const bd = b["draws.json"] as any;
  delete bd.districts.senate;
  (b["manifest.json"] as any).unicameral = true;
  for (const sid of ["hb2186", "sb1346"]) bd.state_total[sid] = bd.state_total[sid].map((_: number, i: number) => Object.values<any>(bd.districts.house).reduce((t, per) => t + per[sid][i], 0));
  await rejects(loadBundle(memReader(b)), "district_mismatch"); // tables still list Senate rows
  const c = allFiles();
  (c["districts-shapes.json"] as any).features[0].properties = null;
  await rejects(loadBundle(memReader(c)), "table_invalid");
  const d = allFiles();
  (d["draws.json"] as any).districts.assembly = {};
  await rejects(loadBundle(memReader(d)), "draws_invalid");
  const e = allFiles();
  (e["districts-shapes.json"] as any).features[1].properties.chamber = "House";
  const be = await loadBundle(memReader(e)); // geometry chamber labels are normalised like the tables
  assert.equal(be.geometry?.features[1]?.properties.chamber, "house");
});

test("a negative summary p10 is rejected", async () => {
  const f = summariesFiles();
  (f["draws.json"] as any).districts.house["01"].hb2186.p10 = -1;
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("negative draws are rejected", async () => {
  const f = allFiles();
  (f["draws.json"] as any).districts.house["02"].hb2186[4] = -1;
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("a missing chamber is rejected unless the manifest declares a unicameral state", async () => {
  const f = allFiles();
  delete (f["draws.json"] as any).districts.senate;
  await rejects(loadBundle(memReader(f)), "missing_series");
  (f["manifest.json"] as any).unicameral = true;
  f["districts.json"] = (f["districts.json"] as any[]).filter((d) => d.chamber === "house");
  f["crosswalk.json"] = (f["crosswalk.json"] as any[]).filter((d) => d.chamber === "house");
  (f["districts-shapes.json"] as any).features = (f["districts-shapes.json"] as any).features.filter((x: any) => x.properties.chamber === "house");
  delete (f["long-range.json"] as any).districts.senate;
  const b = await loadBundle(memReader(f));
  assert.equal(districtIds(b, "house").length, 12);
});

test("tolerates the district/crosswalk schema arriving later: aliases, extra columns, missing optionals", async () => {
  const f = allFiles();
  f["districts.json"] = { rows: [
    ...Array.from({ length: 12 }, (_, i) => ({ district_id: String(i + 1).padStart(2, "0"), SLDTYPE: "lower", extra_col: "x" })),
    ...Array.from({ length: 6 }, (_, i) => ({ district_id: String(i + 1).padStart(2, "0"), SLDTYPE: "upper" })),
  ] };
  f["crosswalk.json"] = [
    { District: "01", Chamber: "House", Geography: "county:001", population_share: 0.4, method: "area x population", vintage: 2020 },
    { District: "01", Chamber: "House", Geography: "county:002", population_share: 0.6 },
    { District: "zz" }, // unusable row: skipped with a warning
  ];
  const b = await loadBundle(memReader(f));
  assert.equal(b.districts[0]?.district, "01");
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

test("geometry returned by the loader carries the normalised chamber and string ids the map uses", async () => {
  const f = allFiles();
  const feats = (f["districts-shapes.json"] as any).features;
  feats[0].properties = { chamber: "lower", district: "01" };
  const b = await loadBundle(memReader(f));
  assert.ok(b.geometry!.features.every((x) => x.properties.chamber === "house" || x.properties.chamber === "senate"));
  assert.equal(typeof b.geometry!.features[0]!.properties.district, "string");
});

test("a supplied district table or crosswalk with no usable rows is rejected; crosswalk ids need draws", async () => {
  const a = allFiles();
  a["districts.json"] = [{ foo: 1 }];
  await rejects(loadBundle(memReader(a)), "table_invalid");
  const b = allFiles();
  b["crosswalk.json"] = [{ foo: 1 }];
  await rejects(loadBundle(memReader(b)), "table_invalid");
  const c = allFiles();
  (c["crosswalk.json"] as any[]).push({ district: "99", chamber: "house", target_geography: "g", pop_share: 0, weight_method: "m" });
  await rejects(loadBundle(memReader(c)), "district_mismatch");
});

test("long-range file (E-094): notes load for the districts where the rule fires; label and ids are checked", async () => {
  const b = await loadBundle(memReader(allFiles()));
  assert.ok(longRangeFor(b, "house", "03")?.note?.includes("long-range context, outside the 5-year horizon"));
  assert.equal(longRangeFor(b, "house", "01")?.note, null);
  assert.equal(longRangeFor(b, "senate", "02")?.first_likely_surplus_year, 2034);
  const wrongLabel = allFiles();
  (wrongLabel["long-range.json"] as any).label = "long-range context";
  await rejects(loadBundle(memReader(wrongLabel)), "table_invalid");
  const unknownDistrict = allFiles();
  (unknownDistrict["long-range.json"] as any).districts.house["99"] = { status: "x", first_likely_surplus_year: null, note: null };
  await rejects(loadBundle(memReader(unknownDistrict)), "district_mismatch");
  const badYear = allFiles();
  (badYear["long-range.json"] as any).districts.house["01"].first_likely_surplus_year = 2050;
  await rejects(loadBundle(memReader(badYear)), "table_invalid");
  const otherRun = allFiles();
  (otherRun["long-range.json"] as any).run_id = "OTHER-RUN";
  await rejects(loadBundle(memReader(otherRun)), "table_invalid");
  const badNotes = allFiles();
  (badNotes["long-range.json"] as any).districts.house["01"].notes_with_reform = "text";
  await rejects(loadBundle(memReader(badNotes)), "table_invalid");
  // Optional: a bundle without the file loads with longRange null.
  const none = allFiles();
  delete (none["manifest.json"] as any).files.long_range;
  assert.equal((await loadBundle(memReader(none))).longRange, null);
});

test("D-205 summaries: the run's per-draw check and district detail are read; a failed check is refused", async () => {
  const f = summariesFiles();
  const dr = f["draws.json"] as any;
  dr.per_draw_check = { run_id: "abc", passed: true, source: "/district_increments/checks/districts_sum_to_state_per_draw" };
  dr.detail = { house: { "01": { hb2186: { reached: true, source: "/district_increments/lower/0/homes_added_five_year/adu_all_types", detached: { p10: 1, p50: 2, p90: 3 } } } } };
  const b = await loadBundle(memReader(f));
  assert.ok(b.warnings.some((w) => w.includes("checked that districts add to the state total")));
  dr.detail.house["01"].hb2186.detached = { p10: 3, p50: 2, p90: 1 };
  await rejects(loadBundle(memReader(f)), "draws_invalid");
  delete dr.detail;
  dr.per_draw_check.passed = false;
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("D-246, D-271: a bundle carrying the not-assessed district shortage balance as a figure is refused", async () => {
  const f = summariesFiles();
  const dr = f["draws.json"] as any;
  dr.detail = { house: { "01": { hb2186: { reached: true, source: "/district_increments/lower/0/homes_added_five_year/adu_all_types", balance_current_law: { p10: -9, p50: -5, p90: -1 } } } } };
  await rejects(loadBundle(memReader(f)), "draws_invalid");
});

test("D-271: paired differences must cover every district of every chamber and may be negative", async () => {
  const f = summariesFiles();
  const m = f["manifest.json"] as any;
  const dr = f["draws.json"] as any;
  m.differences = [{ id: "a_minus_b", a: m.scenarios[0].id, b: m.scenarios[1]?.id ?? m.scenarios[0].id, label: "A minus B", run_ids: ["r1", "r2"], method: "paired draws" }];
  await rejects(loadBundle(memReader(f)), "missing_series");
  const byCh: any = {};
  for (const [ch, byD] of Object.entries(dr.districts as Record<string, Record<string, unknown>>)) byCh[ch] = Object.fromEntries(Object.keys(byD).map((d) => [d, { p10: -5, p50: 0, p90: 4 }]));
  dr.differences = { a_minus_b: byCh };
  const b = await loadBundle(memReader(f));
  assert.equal(b.draws.mode, "summaries");
  const ch = Object.keys(byCh)[0]!;
  delete byCh[ch][Object.keys(byCh[ch])[0]!];
  await rejects(loadBundle(memReader(f)), "missing_series");
});
