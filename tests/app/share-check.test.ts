// D-461 (states lane; lead decision 2026-12-10): districts are split by the 2020 census block crosswalk (the model
// change is the version 6 lane's); the share gap between the ACS district estimates and the crosswalk is a disclosed
// cross-check, never a refusal, shown in the coverage note over five share points. Earlier releases identify
// their adopted allocation if recorded and disclose the ACS method otherwise.
import { ADOPTED_DISTRICT_SPLIT, DISTRICT_SPLIT_LINE } from "../../app/lib/select.ts";
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { SHARE_GAP_LIMIT, SPLIT_ACS, SPLIT_BLOCKS, acsAsRunDistricts, shareCheck } from "../../app/scripts/build-bundles.ts";
import { coverageOf, coverageText, districtMethodNote, type FolderFacts } from "../../app/lib/coverage.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const rd = (rows: [string, [string, number][]][]) => rows.map(([district, cs]) => ({ district, counties: cs.map(([geoid, share_of_county]) => ({ geoid, share_of_county })), variants: {}, panel_note: null, panel_note_with_reform: null }));
// crosswalk: county 001 split 60/40 between districts 001 and 002 in both chambers
const crosswalk = { house: { "001": { "99001": 0.6 }, "002": { "99001": 0.4 } }, senate: { "001": { "99001": 0.6 }, "002": { "99001": 0.4 } } };
const acsOff = { upper: rd([["001", [["99001", 0.69]]], ["002", [["99001", 0.31]]]]), lower: rd([["001", [["99001", 0.6]]], ["002", [["99001", 0.4]]]]) };
const exact = { upper: rd([["001", [["99001", 0.6]]], ["002", [["99001", 0.4]]]]), lower: rd([["001", [["99001", 0.6]]], ["002", [["99001", 0.4]]]]) };

test("the limit is unchanged at five share points", () => assert.equal(SHARE_GAP_LIMIT, 0.05));

test("a run split by ACS rows nine points off the crosswalk is recorded, not refused", () => {
  const sc = shareCheck({}, acsOff, crosswalk, null);
  assert.equal(sc.split, SPLIT_ACS);
  assert.equal(sc.cross_check!.max_points, 9);
  assert.equal(sc.cross_check!.over_limit, true);
  assert.match(sc.cross_check!.at, /senate 00[12], county 99001/);
  assert.equal(sc.figures_vs_shapes!.over_limit, true);
});

test("after version 6: a run split by the block crosswalk matches its shapes; the ACS rows are the cross-check", () => {
  const sc = shareCheck({ district_increments: { share_source: SPLIT_BLOCKS } }, exact, crosswalk, acsOff);
  assert.equal(sc.split, SPLIT_BLOCKS);
  assert.equal(sc.figures_vs_shapes!.max_points, 0);
  assert.equal(sc.figures_vs_shapes!.over_limit, false);
  assert.equal(sc.cross_check!.max_points, 9);
  const note = districtMethodNote(true, sc)!;
  assert.match(note, /^Cross-check: the ACS district estimates and the 2020 census blocks .* by up to 9 share points/);
  assert.match(note, /the figures use the 2020 census block crosswalk\.$/);
  // a block-split run without ACS rows at hand has no cross-check, and nothing to show
  assert.equal(shareCheck({ district_increments: { share_source: SPLIT_BLOCKS } }, exact, crosswalk, null).cross_check, null);
});

test("ACS rows convert to the run's district shape", () => {
  const r = acsAsRunDistricts({ upper: [{ district: "001", parts: [{ county: "99001", share: 0.6 }] }], lower: [] });
  assert.deepEqual(r.upper[0]!.counties, [{ geoid: "99001", share_of_county: 0.6 }]);
});

test("the coverage text shows a gap over the limit; under it, nothing; published states disclose the ACS split", () => {
  const facts = (shareCheck: FolderFacts["shareCheck"]): FolderFacts => ({ abbr: "XX", answers: { choices: [], context: { baseline_five_year: {} } }, districtChambers: ["house", "senate"], shapes: true, fiscal: true, statePanel: true, shareCheck });
  const over = coverageOf(facts(shareCheck({ district_increments: { share_source: SPLIT_BLOCKS } }, exact, crosswalk, acsOff)));
  assert.match(coverageText(over), /Cross-check: .* 9 share points/);
  assert.equal(over.level === "complete" || over.level === "partial", true); // never "not yet" because of a gap
  const under = coverageOf(facts(shareCheck({ district_increments: { share_source: SPLIT_BLOCKS } }, exact, crosswalk, exact)));
  assert.equal(under.share_note, undefined);
  assert.doesNotMatch(coverageText(under), /Cross-check/);
  const legacy = coverageOf(facts(null));
  assert.match(legacy.districts_note!, /split from counties by the ACS district population estimates/);
  assert.equal(districtMethodNote(false, null), null);
});

test("the published district notes match each release’s own split method", () => {
  const index = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/index.json"), "utf8")) as { states: { abbr: string; folder: string; districts: boolean; coverage: { districts_note: string | null } }[] };
  for (const s of index.states.filter((x) => ["PA", "NH", "IN", "KS", "OK"].includes(x.abbr) && x.districts)) {
    const m = JSON.parse(readFileSync(join(ROOT, "app/public/bundles", s.folder, "districts/manifest.json"), "utf8")) as Record<string, unknown>;
    if (m.share_check) continue; // rebuilt with the check: its own note applies
    if (m.allocation_experiment === ADOPTED_DISTRICT_SPLIT && ADOPTED_DISTRICT_SPLIT) {
      assert.equal(s.coverage.districts_note, DISTRICT_SPLIT_LINE);
      assert.doesNotMatch(s.coverage.districts_note, /by the ACS district/);
      assert.match(String(m.note), /where building happened before/);
    } else {
      assert.match(s.coverage.districts_note ?? "", /ACS district population estimates/, s.abbr);
    }
  }
});

test("build-bundles never refuses on the share gap, and the rollout has no shape-dropping flag", () => {
  const src = readFileSync(join(ROOT, "app/scripts/build-bundles.ts"), "utf8");
  assert.doesNotMatch(src, /SHARE_GAP_LIMIT\)\s*throw/);
  assert.doesNotMatch(src, /drop-mismatched-shapes/);
  assert.doesNotMatch(readFileSync(join(ROOT, "Makefile"), "utf8"), /drop-mismatched-shapes/);
  assert.ok(existsSync(join(ROOT, "app/scripts/build-bundles.ts")));
});
