/**
 * Generated text (D-201): no personal name, and no project decision printed as a "ruling". Project decisions are kept
 * by their D-numbers and printed as "project reading (D-...), not a court decision".
 */

import { strict as assert } from "node:assert";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { loadSnapshots, reachResults, reachResultsNH, starterFor } from "../src/cli.ts";
import { library, scan, type BillNo } from "../src/loopholes.ts";
import { reportHtml } from "../src/loophole_report.ts";
import { reachHtml } from "../src/reach.ts";
import { billHtml } from "../src/render.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const NAMES = /\bPaul\b|\bruling\b/i;

test("committed generated files (snapshot fixtures, goldens) carry no personal name and no 'ruling'", () => {
  for (const dir of ["fixtures/pa", "fixtures/nh", "fixtures/reference", "fixtures/starter", "fixtures/reach", "fixtures/loopholes", "fixtures/lever-settings"]) {
    for (const f of readdirSync(join(PKG, dir)).filter((x) => x.endsWith(".json"))) assert.ok(!NAMES.test(readFileSync(join(PKG, dir, f), "utf8")), `${dir}/${f}`);
  }
});

test("generated reach checks, bills and durability reports carry no personal name and no 'ruling'", () => {
  const PA = loadSnapshots(true, "PA"), NH = loadSnapshots(true, "NH");
  const texts = [reachHtml(reachResults(PA), PA[0].snapshot_date), reachHtml(reachResultsNH(NH), NH[0].snapshot_date, "New Hampshire"), JSON.stringify(reachResults(PA))];
  for (const [home, snaps] of [["PA", PA], ["NH", NH]] as const) for (const kind of ["adu", "missing_middle"] as const) {
    const { bill, checks } = starterFor(home, kind, {}, snaps);
    texts.push(billHtml(bill, checks, "", null), JSON.stringify(bill) ?? "");
  }
  const lib = library(PA);
  const findings = { "HB 2186": scan("HB 2186", PA, lib), "SB 1346": scan("SB 1346", PA, lib) } as Record<BillNo, ReturnType<typeof scan>>;
  texts.push(reportHtml(lib, findings, null, [], PA[0].snapshot_date));
  for (const t of texts) assert.ok(!NAMES.test(t), t.match(/.{0,60}(Paul|ruling).{0,60}/i)?.[0] ?? "");
});

test("outputs built from the stored corpus carry no personal name and no 'ruling' (D-201 review)", { skip: !existsSync(join(PKG, "../../data/law/pa/latest.json")) && "corpus not acquired" }, () => {
  const PA = loadSnapshots(false, "PA"), NH = loadSnapshots(false, "NH");
  const texts = [reachHtml(reachResults(PA), PA[0].snapshot_date), reachHtml(reachResultsNH(NH), NH[0].snapshot_date, "New Hampshire"), JSON.stringify(reachResults(PA))];
  for (const [home, snaps] of [["PA", PA], ["NH", NH]] as const) for (const kind of ["adu", "missing_middle"] as const) {
    const { bill, checks } = starterFor(home, kind, {}, snaps);
    texts.push(billHtml(bill, checks, "", null), JSON.stringify(checks));
  }
  const lib = library(PA);
  texts.push(reportHtml(lib, { "HB 2186": scan("HB 2186", PA, lib), "SB 1346": scan("SB 1346", PA, lib) } as Record<BillNo, ReturnType<typeof scan>>, null, [], PA[0].snapshot_date));
  for (const t of texts) assert.ok(!NAMES.test(t), t.match(/.{0,60}(Paul|ruling).{0,60}/i)?.[0] ?? "");
});

test("a stored pre-D-201 snapshot is read with today's wording, its official text untouched", async () => {
  const { normalizeLegacy } = await import("../src/cli.ts");
  const old = { coverage: { tier: "full", ruling: "Paul, 2026-10-18 (D-186): counts as Full" }, records: { statute_section: [{ id: "x", text: "a court ruling under Paul's estate" }],
    reach: [{ decision: "D-175; Paul, 2026-10-18", provenance: { confidence: "ruling", confidence_note: "reach read from the cited definition; Paul's ruling recorded in decision" } }] } };
  const n = normalizeLegacy(old);
  assert.equal(n.coverage.reading, "D-186: counts as Full"); assert.equal(n.coverage.ruling, undefined);
  assert.equal(n.records.reach[0].decision, "D-175"); assert.equal(n.records.reach[0].provenance.confidence, "project_reading");
  assert.ok(!/Paul|ruling/.test(n.records.reach[0].provenance.confidence_note));
  assert.equal(n.records.statute_section[0].text, "a court ruling under Paul's estate", "official text is never changed");
});

test("generated text never calls a range \"80%\": a result range is a range (Paul, 2026-12-11)", () => {
  const rx = /\b80 ?(?:%|percent)(?:<\/span>)?\s+(?:likely\s+)?(?:ranges?|intervals?|bands?)\b/i;
  for (const name of readdirSync(join(PKG, "src")).filter((n) => n.endsWith(".ts"))) {
    const code = readFileSync(join(PKG, "src", name), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").split("\n").filter((l) => !/^\s*\/\//.test(l)).join("\n");
    assert.doesNotMatch(code, rx, name);
  }
});
