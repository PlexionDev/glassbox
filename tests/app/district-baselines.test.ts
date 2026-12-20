import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { districtBaselines } from "../../app/scripts/district-baselines.ts";
import { districtBaseline } from "../../app/lib/districtBaselines.ts";

const bundles = fileURLToPath(new URL("../../app/public/bundles/", import.meta.url));
const index = join(bundles, "index.json");

test("Every packed district matches the original current-law row and its exact source", { skip: !existsSync(index) }, () => {
  const table = districtBaselines(bundles);
  const { states } = JSON.parse(readFileSync(index, "utf8"));
  let matched = 0;
  for (const { abbr, folder, districts } of states) {
    if (!districts || ["DC", "PA", "MT"].includes(abbr)) {
      assert.equal(table[abbr], undefined);
      continue;
    }
    const file = join(bundles, folder, "state_panel.json");
    if (!existsSync(file)) {
      assert.equal(table[abbr], undefined);
      continue;
    }
    const { baseline } = JSON.parse(readFileSync(file, "utf8"));
    for (const chamber of ["house", "senate"] as const) {
      const rows = baseline.districts[chamber];
      assert.equal(Object.keys(table[abbr]![chamber]).length, rows.length);
      for (const [i, row] of rows.entries()) {
        assert.deepEqual(districtBaseline(abbr, chamber, row.district, "typical", table), {
          q: row.five_year.q, src: `bundles/${folder}/state_panel.json#/baseline/districts/${chamber}/${i}/five_year`,
        });
        matched++;
      }
    }
  }
  if (Object.keys(table).length === 48) assert.equal(matched, 6372);
});

test("District IDs are exact and no other economy, area or chamber borrows a value", () => {
  const rows = { AK: { house: { "001": [0, 0, 1, 2] as [number, number, number, number] }, senate: {} } };
  assert.deepEqual(districtBaseline("AK", "house", "001", "typical", rows)?.q, [0, 1, 2]);
  for (const id of [null, "1", "002", "constructor", "__proto__"]) {
    assert.equal(districtBaseline("AK", "house", id, "typical", rows), null);
  }
  for (const economy of ["downturn", "expansion", ""]) assert.equal(districtBaseline("AK", "house", "001", economy, rows), null);
  for (const kind of ["county", "state", "senate"]) assert.equal(districtBaseline("AK", kind, "001", "typical", rows), null);
  for (const state of ["MT", "DC", "PA", "XY"]) assert.equal(districtBaseline(state, "house", "001", "typical", rows), null);
});

test("Missing panels give no estimate and malformed panels fail the build", (t) => {
  const dir = mkdtempSync(join(tmpdir(), "district-panels-"));
  t.after(() => rmSync(dir, { force: true, recursive: true }));
  assert.deepEqual(districtBaselines(dir), {});
  writeFileSync(join(dir, "index.json"), JSON.stringify({ states: [{ abbr: "CA", folder: "ca", districts: true }] }));
  assert.deepEqual(districtBaselines(dir), {});
  mkdirSync(join(dir, "ca"));
  const row = { district: "001", five_year: { run: "current", q: [1, 2, 3] } };
  function pack(house: unknown[], years = [2027, 2028, 2029, 2030, 2031], abbr = "CA") {
    writeFileSync(join(dir, "ca", "state_panel.json"), JSON.stringify({ abbr, baseline: { years, districts: { house, senate: [] } } }));
    return districtBaselines(dir);
  }
  assert.deepEqual(pack([row]).CA?.house["001"], [0, 1, 2, 3]);
  assert.throws(() => pack([row], [2027]), /years/);
  assert.throws(() => pack([row], undefined, "TX"), /state/);
  assert.throws(() => pack([row, row]), /invalid/);
  assert.throws(() => pack([{ ...row, district: "1" }]), /invalid/);
  for (const q of [[1, 2], [3, 2, 1], [-1, 1, 2], [0, null, 3], [1, "2", 3]]) {
    assert.throws(() => pack([{ ...row, five_year: { run: "current", q } }]), /invalid/);
  }
});

test("The two state examples match the source counts, ADU definition and Kansas sensitivity check", { skip: !existsSync(index) }, () => {
  const read = (file: string) => JSON.parse(readFileSync(join(bundles, file), "utf8"));
  const { states } = read("index.json");
  const kansas = read("ks/answers.json").choices.find((x: any) => x.id === "adu");
  const washington = read("wa/answers.json").choices.find((x: any) => x.id === "adu");
  assert.equal(kansas.description, washington.description);
  assert.match(washington.already_law, /already requires/);
  const layer = (abbr: string, id: string) => states.find((s: any) => s.abbr === abbr).grade.layers.find((x: any) => x.id === id).detail;
  assert.match(layer("KS", "county_permits"), /102 of 105/);
  assert.match(layer("KS", "parcel_lots"), /no county counted/);
  assert.match(layer("WA", "parcel_lots"), /^25 counties/);
  assert.match(layer("WA", "county_permits"), /39 of 39/);
  const k = read("current_checks.json").national.states.find((x: any) => x.abbr === "KS");
  const { before, measured_reduction } = read("economic_evidence.json").borrowed;
  const published = kansas.conditions.typical.five_year;
  assert.deepEqual(k.q.adu, [published.p10, published.p50, published.p90]);
  assert.deepEqual(k.q.adu, [before.p10, before.p50, before.p90]);
  assert.equal(Math.round(measured_reduction * 100), 47);
});

test("Early notices stay separate from legislative estimates", () => {
  const panel = readFileSync(new URL("../../app/src/components/PennsylvaniaNotices.tsx", import.meta.url), "utf8");
  for (const page of ["FirstReading", "workspace/Workspace"]) assert.match(readFileSync(new URL("../../app/src/components/" + page + ".tsx", import.meta.url), "utf8"), /<PennsylvaniaNotices/);
  for (const memo of [49710, 49748, 50530, 50571, 50961, 51075]) assert.ok(panel.includes('"' + memo + '"'));
  assert.match(panel, /www\.palegis\.us/);
  assert.doesNotMatch(panel, /MappedBillView|setPolicy|\.conditions|\.json\(|fetch\(/);
});
