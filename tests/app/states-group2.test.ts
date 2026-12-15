/**
 * D-544 (states lane, group 2; Paul: "Make sure all states are equally complete with data"): every group 2 state whose
 * answer bundle is committed carries what the earlier states carry: all five benchmarks with ordered ranges, the Five
 * Lenses line on each from published lens results of the same run, the state data panel, the map file, and districts for
 * every chamber the state has (Nebraska one, the District of Columbia none, said in plain words). Montana is never here.
 * Public budgets (fiscal.json) are the fiscal lane's and are not required by this file.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { CHAMBER_NOTES } from "../../app/lib/coverage.ts";
import { rulingsProblems } from "../../app/lib/rulings.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const read = (p: string): J => JSON.parse(readFileSync(p, "utf8")) as J;

export const GROUP2 = ["ME", "MI", "MN", "MO", "MS", "NC", "ND", "NE", "NJ", "NM", "NV", "NY", "OH", "OR", "RI", "SC", "SD", "TN", "TX", "UT", "VA", "VT", "WA", "WI", "WV", "WY", "DC"];

test("Montana is not in group 2 and has no bundle", () => {
  assert.ok(!GROUP2.includes("MT"));
  assert.ok(!existsSync(join(B, "mt")));
});

for (const abbr of GROUP2) {
  const dir = join(B, abbr.toLowerCase());
  test(`${abbr}: five benchmarks, lenses from the same run, state panel, map, districts`, { skip: !existsSync(join(dir, "answers.json")) && "no bundle committed yet" }, () => {
    const a = read(join(dir, "answers.json"));
    assert.equal(a.state_abbr, abbr);
    // every benchmark has a figure, except transit where the rail stop inventory lists the state's stations by street
    // address only (Paul's ruling, D-448: no figure rather than an understated bus-only one), which says so plainly
    const ids = (a.choices as J[]).map((c) => c.id).sort();
    assert.deepEqual(ids, ["adu", "fees", "middle", "parking", "tod"], `${abbr}: all five benchmarks`);
    for (const c of (a.choices as J[]).filter((x) => x.not_available)) {
      assert.equal(c.id, "tod", `${abbr} ${c.id}: only transit may lack a figure`);
      assert.match(String(c.not_available), /rail stop data missing/, `${abbr}: the reason is said plainly`);
    }
    for (const c of (a.choices as J[]).filter((x) => !x.not_available)) {
      const t = c.conditions.typical.five_year;
      assert.ok(t.p10 <= t.p50 && t.p50 <= t.p90, `${abbr} ${c.id}: ordered range`);
      assert.ok(typeof c.lenses?.strip === "string" && c.lenses.strip.length > 0, `${abbr} ${c.id}: Five Lenses line`);
    }
    const b = a.context.baseline_five_year;
    assert.ok(b.p10 <= b.p50 && b.p50 <= b.p90, `${abbr}: ordered baseline range`);
    assert.deepEqual(rulingsProblems(a as never, { requireLabels: true }), [], `${abbr}: Paul's rulings (labels, no ranking)`);
    const lens = read(join(ROOT, "docs/generated/runs", `${abbr.toLowerCase()}_lenses.json`));
    assert.equal(lens.runs[0].run_id, a.runs.current.run_id, `${abbr}: lens results come from the bundle's run`);
    assert.ok(existsSync(join(dir, "state_panel.json")), `${abbr}: state data panel`);
    const map = read(join(dir, "map.json"));
    const need = CHAMBER_NOTES[abbr]?.chambers ?? ["house", "senate"];
    if (!need.length) {
      assert.ok(!existsSync(join(dir, "districts")), `${abbr}: no district bundle where there are no districts`);
      assert.match(map.missing.house, /no state legislature/);
      return;
    }
    const d = read(join(dir, "districts", "draws.json"));
    assert.equal(d.per_draw_check.passed, true, `${abbr}: districts add to the state in every draw`);
    assert.deepEqual(Object.keys(d.districts).sort(), [...need].sort(), `${abbr}: chambers`);
    for (const ch of need) {
      assert.ok(Object.keys(d.districts[ch]).length > 0, `${abbr} ${ch}: districts`);
      assert.ok(map.layers[ch], `${abbr} ${ch}: map layer`);
    }
    assert.ok(existsSync(join(dir, "districts", "shapes.json")), `${abbr}: district shapes`);
  });
}
