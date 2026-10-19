/**
 * Generated text (D-200): no personal name, and no project decision printed as a "ruling". Project decisions are kept
 * by their D-numbers and printed as "project reading (D-...), not a court decision".
 */

import { strict as assert } from "node:assert";
import { readdirSync, readFileSync } from "node:fs";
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
