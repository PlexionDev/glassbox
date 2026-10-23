/**
 * Reach and conflict check (LAW-MOTOR-BUILD.md §6, §10): SB 1346's MPC reach flags Philadelphia and Pittsburgh with
 * the home-rule caveat; HB 2186 reaches both under the Title 53 reading with the caveat; the conflict scan runs on the
 * snapshot only, with confidence labels; preemption language reported; golden outputs for both bills.
 */

import { strict as assert } from "node:assert";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots, reachResults } from "../src/cli.ts";
import { checkTarget, NOTICE, reachHtml } from "../src/reach.ts";
import { textFailures } from "../tools/rules.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SNAPS = loadSnapshots(true);
const RES = reachResults(SNAPS);
const by = (t: string) => RES.find((r) => r.target.startsWith(t))!;

test("SB 1346: MPC reach flags Philadelphia and Pittsburgh, with the home-rule caveat for counsel", () => {
  const r = by("SB 1346");
  assert.equal(r.reach.status, "flag");
  assert.deepEqual(r.reach.uncertain, ["city of the first class (Philadelphia): uncertain; modeled as not reached (project reading (D-093), not a court decision)",
    "city of the second class (Pittsburgh): uncertain; modeled as not reached (project reading (D-093), not a court decision)"]);
  assert.ok(r.reach.excluded.includes("county of the first class (Philadelphia County (coterminous with the city))"));
  assert.ok(r.reach.rows.some((x) => x.local_government_class === "borough; incorporated town" && x.covered === "y"), "the MPC's covered classes are shown too");
  assert.ok(r.reach.counsel.every((c) => !/--exclude-places/.test(c)), "no model instruction in a question for counsel");
  assert.ok(r.reach.counsel.length === 2 && r.reach.counsel.every((c) => /counsel/.test(c) && /home rule/.test(c)));
  assert.match(r.reading, /MPC definition, project reading \(D-093\), not a court decision/);
  assert.ok(!/ruling/i.test(JSON.stringify(r)), "a project decision is never printed as a ruling");
});

test("HB 2186: Title 53 reading reaches both cities (D-175), caveat kept for counsel", () => {
  const r = by("HB 2186");
  for (const c of ["city of the first class", "city of the second class"]) {
    const row = r.reach.rows.find((x) => x.local_government_class === c)!;
    assert.deepEqual([row.covered, row.modeled_reading, row.decision], ["uncertain", "y", "D-175"]);
  }
  assert.ok(r.reach.counsel.some((c) => /First Class City Home Rule Act/.test(c)) && r.reach.counsel.some((c) => /2962/.test(c)));
  assert.match(r.reading, /Title 53 definition, project reading \(D-175\), not a court decision/);
  assert.match(reachHtml([r], SNAPS[0].snapshot_date), /\[project reading \(D-175\), not a court decision\]/);
});

test("conflict scan: runs on the snapshot, each flag with a confidence; addressed when the bill says so", () => {
  const sb = by("SB 1346");
  assert.deepEqual(sb.conflicts.map((c) => [c.id, c.confidence, c.status]),
    [["mpc_land_development", "low", "flagged"], ["mpc_plat_timeline", "low", "flagged"], ["mpc_zoning_purposes_parking", "low", "context"]]);
  assert.match(sb.conflicts[0]!.qualifier!, /MPC 503/);
  assert.ok(sb.topics_without_rule.some((t) => t.topic === "Owner occupancy" && /searched|Mentioned/.test(t.finding)));
  assert.match(by("HB 2186").conflicts[0]!.explanation, /apply only in municipalities the MPC governs/);
  const starter = RES.find((r) => r.target === "Starter bill: Accessory dwelling units")!;
  assert.ok(starter.conflicts.some((c) => c.id === "mpc_land_development"));
  // A bill that exempts the unit from land development is shown as addressed, not flagged.
  const snaps = structuredClone(SNAPS);
  const v = snaps[0].records.bill.find((b: any) => b.number === "SB 1346").versions[0];
  v.text += "\np9 l1: An accessory dwelling unit shall not be considered a land development.";
  assert.equal(checkTarget({ kind: "bill", number: "SB 1346" }, snaps).conflicts.find((c) => c.id === "mpc_land_development")!.status, "addressed in the bill");
  // The scan reads the snapshot: a rule whose quote is missing from it fails rather than flagging from memory.
  const gone = structuredClone(SNAPS); const s = gone[0].records.statute_section.find((x: any) => x.code === "MPC" && x.section === "508"); s.text = "replaced";
  assert.throws(() => checkTarget({ kind: "bill", number: "SB 1346" }, gone), /quote not found/);
});

test("preemption language: absent in HB 2186 where Title 53 practice states it; not expected of MPC amendments", () => {
  assert.equal(by("HB 2186").preemption.status, "absent");
  assert.match(by("HB 2186").preemption.detail, /sections 301, 304 and 305/);
  assert.match(by("HB 2186").preemption.detail, /question for counsel/);
  assert.equal(by("SB 1346").preemption.status, "absent, not expected");
});

test("wording: not legal advice, neutral, no banned words", () => {
  const html = reachHtml(RES, SNAPS[0].snapshot_date);
  assert.ok(html.includes(NOTICE) && /Not legal advice/.test(NOTICE));
  assert.deepEqual(textFailures(html.replace(/"[^"]*"/g, " ").replace(/<[^>]+>/g, " "), "reach", true), []);
});

test("HB 2185 (D-274): Title 53 reading, § 602 and § 603 scopes kept apart in the cities' caveats; no-zoning and county-zoned places uncertain", () => {
  const r = by("HB 2185");
  assert.match(r.reading, /Title 53 definition, project reading \(D-228\), not a court decision/);
  for (const c of ["city of the first class", "city of the second class"]) {
    const row = r.reach.rows.find((x) => x.local_government_class === c)!;
    assert.deepEqual([row.covered, row.modeled_reading, row.decision], ["uncertain", "y", "D-228"]);
  }
  assert.equal(r.reach.counsel.length, 2);
  for (const c of r.reach.counsel) {
    // A caveat must not describe the bill as applying in every municipality: § 602 applies above § 602(d)'s thresholds only.
    assert.ok(!/applying to every|applies? (?:in|to) every (?:city|municipality)/i.test(c), c);
    assert.match(c, /§ 602\(d\)/); assert.match(c, /§ 603/); assert.match(c, /separate question for counsel/);
  }
  for (const c of ["municipality without a zoning ordinance", "municipality zoned only by a county ordinance"]) {
    const row = r.reach.rows.find((x) => x.local_government_class === c)!;
    assert.deepEqual([row.covered, row.modeled_reading, row.decision], ["uncertain", "y", "D-274"], c);
  }
  assert.deepEqual(r.reach.excluded, ["county"]);
  const home = r.reach.rows.find((x) => x.local_government_class === "home rule municipality")!;
  assert.ok(!/not a city or borough/.test(home.basis), "the same logic for every former class");
  assert.ok(r.conflicts.some((c) => c.id === "mpc_land_development_leasehold" && c.status === "flagged"), "the plex land-development path is flagged");
  assert.equal(r.preemption.status, "absent");
  assert.match(r.preemption.detail, /HB 2185 neither amends Chapter 3/);
  assert.ok(!/may not supersede/.test(r.preemption.detail), "no HB 2186 wording in HB 2185's result");
});

for (const [t, f] of [["HB 2186", "pa_hb2186_reach_golden.json"], ["SB 1346", "pa_sb1346_reach_golden.json"], ["HB 2185", "pa_hb2185_reach_golden.json"]] as const) {
  test(`golden reach and conflict output: ${t}`, () => {
    const now = JSON.stringify(by(t), null, 1) + "\n";
    const golden = join(PKG, "fixtures/reach", f);
    if (process.env.GLASSBOX_LAW_ACCEPT_GOLDEN === "1") writeFileSync(golden, now);
    assert.equal(now, readFileSync(golden, "utf8"));
  });
}

test("reach coverage (D-201): every class not reached, conditional and optional rows; the cities' conflicts not checked", async () => {
  const { library, scan } = await import("../src/loopholes.ts");
  const r = by("HB 2186");
  assert.ok(r.reach.excluded.includes("county") && r.reach.excluded.includes("municipality without a zoning ordinance"));
  assert.deepEqual(r.reach.conditional, ["municipality with zoning: only on a lot or parcel where a residential building is a permitted use (section 6302)"]);
  assert.ok(r.reach.rows.some((x) => x.local_government_class === "optional plan municipality; optional charter municipality" && x.optional && x.covered === "y"));
  assert.equal(r.not_checked.length, 2);
  assert.ok(r.not_checked.every((x) => /not checked: these cities zone under statutes not in the snapshot/.test(x)));
  assert.ok(r.topics_without_rule.every((t) => !/\(searched\)/.test(t.finding) && /Philadelphia and Pittsburgh not checked: these cities zone under statutes not in the snapshot/.test(t.finding)), "never just 'searched' where the cities are reached");
  assert.match(reachHtml([r], SNAPS[0].snapshot_date), /Conflict check, city of the first class \(Philadelphia\): not checked/);
  assert.deepEqual(by("SB 1346").not_checked, [], "SB 1346 is modeled as not reaching the cities");
  const lib = library(SNAPS);
  const cov = scan("HB 2186", SNAPS, lib).find((f) => f.category === "coverage")!;
  assert.match(cov.detail, /Not reached: county; municipality without a zoning ordinance\./);
  assert.match(cov.detail, /Reached only on a condition: municipality with zoning, only on a lot or parcel where a residential building is a permitted use/);
});


test("floor clause (D-276): the starters' reach checks state it, with the counsel caveat; the bills' do not", () => {
  for (const r of RES) {
    const starter = r.target.startsWith("Starter bill");
    assert.equal(/express floor clause/.test(r.preemption.detail), starter, r.target);
    if (starter) assert.match(r.preemption.detail, /void to the extent of the conflict; template wording, D-276\): whether it displaces conflicting local rules, including under home rule charters, is a question for counsel\./);
  }
});
