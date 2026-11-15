// D-414: for every stored lever setting the workspace can show (app/scripts/funnel-lever-plan.ts asks the app's own
// resolver), the figures, the funnel and the lenses read the same stored run, at the state, every county and every
// House and Senate district: the resolver returns the run; the setting key the workspace passes (f5SettingKey) is in
// the funnel index with that run and run id; the area's funnel block cites that run for its lots and Likely built; the
// area's lens result anchors every run figure in that run; and f5Setting, with the area's files, picks that key.
// A picked municipality reads official settings (coordinator ruling 4). Since phase 2 (D-413) every resolvable setting
// is stored.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { leverPlan } from "../../app/scripts/funnel-lever-plan.ts";
import { readLeversSync } from "../../app/scripts/levers-read.ts";
import { commonSetting, MUNI_OFFICIAL_NOTE, settingFor, type FunnelArea, type FunnelIndex, type LensArea, type PencilsArea, type PencilsIndex } from "../../app/lib/funnel.ts";
import { f5SettingKey, resolveLevers, type Settings } from "../../app/lib/levers.ts";
import { decodeFunnelArea } from "../../app/lib/funnelPacked.ts";
import { decodeLensArea } from "../../app/lib/lensFormat.ts";
import type { PolicyId } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app/public/bundles/pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const fi = J(join(PA, "funnel_geo/index.json")) as FunnelIndex;
const pi = J(join(PA, "pencils/index.json")) as PencilsIndex;
const lv = readLeversSync(join(PA, "levers.json"));
const plan = leverPlan(join(PA, "levers.json"));
const AREAS: { kind: string; id: string }[] = [{ kind: "state", id: "42" }, ...fi.areas.county.map((id) => ({ kind: "county", id })), ...fi.areas.house.map((id) => ({ kind: "house", id })), ...fi.areas.senate.map((id) => ({ kind: "senate", id }))];

test("every resolvable lever setting: figures, funnel and lenses read one stored run, at every area above the municipality", () => {
  let checked = 0, stored = 0, fallback = 0;
  const files = AREAS.map((a) => ({ a, fa: decodeFunnelArea<FunnelArea>(J(join(PA, "funnel_geo", a.kind, `${a.id}.json`))), la: decodeLensArea<LensArea>(J(join(PA, "lenses", a.kind, `${a.id}.json`))),
    pa: J(join(PA, "pencils", a.kind, `${a.id}.json`)) as PencilsArea }));
  for (const [policy, rows] of Object.entries(plan)) for (const row of rows) {
    // figures: the app resolves the run's own settings to the run, and passes this key to the funnel
    const user = { ...(row.settings as Settings), ...(policy === "hb2186" || policy === "sb1346" ? { adu_types: row.scenario === "adu_benchmark" ? "detached" : "all" } : {}) } as Settings;
    const res = resolveLevers(lv, policy as PolicyId, user);
    assert.ok(res.kind === "exact" && res.run === row.run, `${policy} ${row.key}: the figures do not read ${row.run}`);
    assert.equal(f5SettingKey(lv, res.run, res.scenario), row.key, `${policy} ${row.key}: setting key`);
    const want = settingFor(fi, row.key);
    if (want === "official") { fallback++; continue; }
    assert.equal(want, row.key);
    assert.equal(fi.settings[row.key]!.lever_run, row.run, `${row.key}: funnel index run`);
    assert.equal(fi.settings[row.key]!.run_id, lv.runs[row.run]!.run_id, `${row.key}: funnel index run id`);
    stored++;
    for (const { a, fa, la, pa } of files) {
      const at = `${a.kind} ${a.id} ${policy} ${row.key}`;
      const blk = fa.bills[policy as "hb2186"]?.settings[row.key];
      assert.ok(blk, `${at}: no funnel block`);
      assert.ok(blk.unlocked.source.includes(`outputs/levers/${row.run}/run_42.json`), `${at}: lots not from ${row.run}`);
      assert.ok(blk.likely_built.source.startsWith(`app/public/bundles/pa/levers.json#/blocks/${row.run}/${row.scenario}/`), `${at}: Likely built not from ${row.run} (${row.scenario})`);
      const lens = la.results[policy as PolicyId]?.settings[row.key];
      assert.ok(lens, `${at}: no lens result`);
      for (const c of lens.checks) for (const m of c.source.matchAll(/outputs\/levers\/([^/]+)\/run_42\.json/g)) assert.equal(m[1], row.run, `${at} ${c.id}: lens reads ${m[1]}`);
      assert.equal(commonSetting(want, policy as PolicyId, [{ fa, pi, pa, la }]), row.key, `${at}: the workspace would not show this setting`);
      checked++;
    }
  }
  assert.ok(stored > 50, `only ${stored} settings stored`);
  // D-413 (phase 2): every setting the workspace can show is stored; none falls back to official
  assert.equal(fallback, 0, `${fallback} resolvable settings are not stored in the funnel`);
  assert.ok(checked > stored * 300, `only ${checked} area checks`);
  console.log(`lever settings: ${stored} stored and checked at ${AREAS.length} areas (${checked} checks); ${fallback} shown official (not stored yet)`);
});

test("a municipality reads official settings, and the note says so in one line without unavailable wording", () => {
  const m = fi.areas.municipality[0]!;
  const fa = decodeFunnelArea<FunnelArea>(J(join(PA, "funnel_geo/municipality", `${m.id}.json`)));
  for (const b of Object.values(fa.bills)) assert.deepEqual(Object.keys(b!.settings), ["official"]);
  assert.doesNotMatch(MUNI_OFFICIAL_NOTE, /not (yet )?available|[–—]|\n/);
  assert.match(MUNI_OFFICIAL_NOTE, /official settings/);
});
