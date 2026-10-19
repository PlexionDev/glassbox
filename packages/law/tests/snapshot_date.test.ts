/**
 * Every generated document states its law snapshot date (LAW-MOTOR-BUILD.md §3e; L9, D-199): starter bills (Word,
 * PDF source, impact appendix), durability reports and their estimates pages, the durability comparison for the
 * briefs, and the reach and conflict check, for Pennsylvania and New Hampshire.
 */

import { strict as assert } from "node:assert";
import { test } from "node:test";
import { inflateRawSync } from "node:zlib";
import { loadSnapshots, nhTargets, reachResults, reachResultsNH, starterFor } from "../src/cli.ts";
import { docx } from "../src/docx.ts";
import { estimates, library, runSettings, scan, starterEstimates, starterRunSettings, type BillNo } from "../src/loopholes.ts";
import { durabilityDocument, estimatesExtract, estimatesHtml, reportHtml, starterEstimatesExtract, starterEstimatesHtml, starterReportHtml } from "../src/loophole_report.ts";
import { reachHtml } from "../src/reach.ts";
import { appendixHtml, billBlocks, billHtml } from "../src/render.ts";
import { toModelCommand } from "../src/contract.ts";

const r = { p10: 1, p50: 2, p90: 3 };
const counts = { central: Object.fromEntries(["lower_districts", "upper_districts", "counties"].map((k) => [k, { short_term_shortage: 1, areas: 2 }])) };
const run = (as_of: string, command = "node cli/run.ts", extra: Record<string, unknown> = {}) => ({ run_id: "abcdefabcdef", state_fips: "42", reproduce: { model_code_sha256: "0123456789abcdef", command }, law: { as_of },
  baseline: { five_year_total: r }, adu_all_types_scenario: { increment_vs_baseline: { five_year_total: r } }, approval_clock_scenario: { target: "detached ADUs", increment_vs_baseline: { five_year_total: r } },
  scenarios: [{ scenario: "adu_benchmark" }, { scenario: "missing_middle_benchmark", increment_vs_baseline: { five_year_total: r } }],
  long_range_context: { counts: { baseline: counts, adu_benchmark: counts, missing_middle_benchmark: counts } }, ...extra });

function docxText(buf: Buffer): string {
  let i = 0; let out = "";
  while (buf.readUInt32LE(i) === 0x04034b50) {
    const method = buf.readUInt16LE(i + 8), size = buf.readUInt32LE(i + 18), nlen = buf.readUInt16LE(i + 26), xlen = buf.readUInt16LE(i + 28);
    const data = buf.subarray(i + 30 + nlen + xlen, i + 30 + nlen + xlen + size);
    out += (method === 0 ? data : inflateRawSync(data)).toString(); i += 30 + nlen + xlen + size;
  }
  return out;
}

for (const home of ["PA", "NH"] as const) {
  const snaps = loadSnapshots(true, home);
  const date = snaps[0].snapshot_date;
  test(`${home}: every generated document states the law snapshot date (${date})`, () => {
    for (const kind of ["adu", "missing_middle"] as const) {
      const { bill, checks, reachLimit, notes } = starterFor(home, kind, {}, snaps);
      assert.ok(billHtml(bill, checks, "", null).includes(`Law snapshot ${date}`), `${kind} bill`);
      assert.ok(docxText(docx(billBlocks(bill, checks, ""), bill.header_footer)).includes(`Law snapshot ${date}`), `${kind} Word file`);
      const app = appendixHtml(bill, run(bill.snapshot_date), "docs/generated/runs/x.json", reachLimit, notes).html;
      assert.ok(app.includes(`data-path="/law/as_of"`) && app.includes(`>${date}<`), `${kind} appendix`);
    }
    const lib = library(snaps);
    if (home === "PA") {
      const findings = { "HB 2186": scan("HB 2186", snaps, lib), "SB 1346": scan("SB 1346", snaps, lib) } as Record<BillNo, ReturnType<typeof scan>>;
      const docs = runSettings(snaps[0]);
      const runs = { hb2186: run(date, toModelCommand(docs.hb2186)), sb1346: run(date, toModelCommand(docs.sb1346)) };
      const ests = estimates(findings, runs, lib);
      const ext = estimatesExtract(ests, runs, date);
      assert.ok(estimatesHtml(ext, lib, "x.json").html.includes(`data-path="/as_of" data-rule="str">${date}<`), "estimates page");
      assert.ok(reportHtml(lib, findings, null, ests, date).includes(`Law snapshot ${date}`), "durability report");
      assert.equal(durabilityDocument(lib, findings, ests, date, "0").as_of, date, "durability comparison");
      assert.ok(reachHtml(reachResults(snaps), date).includes(`Law snapshot ${date}`), "reach check");
    } else {
      const targets = nhTargets(snaps, lib);
      const rn = run(date, toModelCommand(starterRunSettings(targets[0]!.bill)), { state_fips: "33" });
      const ests = starterEstimates(targets, rn, lib);
      const ext = starterEstimatesExtract(ests, { nh_adu: rn }, date);
      assert.ok(starterEstimatesHtml(ext, lib, "x.json", "New Hampshire", "No digits.").html.includes(`data-path="/as_of" data-rule="str">${date}<`), "estimates page");
      assert.ok(starterReportHtml(lib, targets, null, ests, date, "New Hampshire", "x").includes(`Law snapshot ${date}`), "durability report");
      assert.ok(reachHtml(reachResultsNH(snaps), date, "New Hampshire").includes(`Law snapshot ${date}`), "reach check");
    }
  });
}

test("every output stamps its law inputs: each loaded snapshot's date and SHA-256 (D-201)", async () => {
  const { execFileSync } = await import("node:child_process");
  const { mkdtempSync, readFileSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { canonicalSha256, lawInputs } = await import("../src/contract.ts");
  const snaps = loadSnapshots(true, "PA");
  const want = lawInputs(snaps);
  assert.equal(want.length, snaps.length);
  assert.deepEqual(want[0], { jurisdiction: "PA", snapshot_date: snaps[0].snapshot_date, snapshot_sha256: canonicalSha256(snaps[0]) });
  const { bill } = starterFor("PA", "adu", {}, snaps);
  assert.deepEqual(bill.law_inputs, want); assert.deepEqual(bill.lever_settings.law_inputs, want);
  assert.match(billHtml(bill, [], "", null), /Law inputs: PA \d{4}-\d{2}-\d{2} \([0-9a-f]{12}\)/);
  assert.deepEqual(runSettings(snaps[0], snaps).hb2186.law_inputs, want);
  const dir = mkdtempSync(join(tmpdir(), "glassbox-law-inputs-"));
  try {
    const cli = new URL("../src/cli.ts", import.meta.url).pathname;
    for (const args of [["reach", "--fixture", "--out", join(dir, "reach")], ["loopholes", "--fixture", "--out", join(dir, "loop")]]) execFileSync(process.execPath, [cli, ...args], { stdio: "pipe" });
    for (const f of [join(dir, "reach", "reach.json"), join(dir, "loop", "loopholes.json")]) assert.deepEqual(JSON.parse(readFileSync(f, "utf8")).law_inputs, want, f);
    assert.match(readFileSync(join(dir, "reach", "reach.html"), "utf8"), /Law inputs: PA /);
    assert.match(readFileSync(join(dir, "loop", "report.html"), "utf8"), /Law inputs: PA /);
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
