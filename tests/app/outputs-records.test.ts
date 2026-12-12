// D-428: the generated documents carry no decision or experiment codes (the reader drops them from every quoted string,
// as the R14 checker's no_codes does), every answer range says "80% range" with what that means, and each starter draft
// is shown with a stored run whose reach matches its text (the law package's bills.json names that run).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { billFor, DOC_KINDS, generate, makeCtx, noCodes, type BillsFile } from "../../app/lib/outputs/generate.ts";
import { segsText } from "../../app/lib/outputs/doc.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import type { Geo, PolicyId } from "../../app/lib/workspace.ts";
import { bundles } from "../../app/scripts/build-outputs.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const CODE = /\b[DE]-\d{2,3}[a-z]?\b/;

test("noCodes matches the R14 checker's rule on the same cases (tests/python/test_no_codes_in_outputs.py)", () => {
  const cases: [string, string][] = [
    ["Sensitivity (D-287): blind tests", "Sensitivity: blind tests"],
    ["part of the gap is measurement (E-074, D-099).", "part of the gap is measurement."],
    ["Alternative estimate (E-074, held, not adopted): with", "Alternative estimate (held, not adopted): with"],
    ["Refit (E-191, D-347; stopped): the rate stays", "Refit (stopped): the rate stays"],
    ["its capacity (E-097: homes per year)", "its capacity (homes per year)"],
    ["80% range 4,619 to 14,241", "80% range 4,619 to 14,241"],
  ];
  for (const [s, want] of cases) assert.equal(noCodes(s), want, s);
});

// D-480 (judging panel, 2026-12-10): the range is described as four in five of the simulated futures, not as a promised
// hit rate; how often such ranges held the real count is the Track record line.
test("no output shows a code, and the answer range is given between its ends with its four-in-five meaning", () => {
  const geo: Geo = { kind: "state", id: null };
  for (const policy of ["hb2186", "hb2185"] as PolicyId[]) for (const kind of DOC_KINDS.map((d) => d.id)) {
    const c = makeCtx(bundles(geo), { geo, policy, economy: "typical", user: {} });
    const d = generate(c, kind);
    const text = d.blocks.map((b) => ("segs" in b ? segsText(b.segs) : JSON.stringify(b))).join(" ");
    assert.doesNotMatch(text, CODE, `${policy} ${kind}`);
    if (kind === "memo" || kind === "summary") {
      assert.match(text, new RegExp(`between [\\d,]+ and [\\d,]+ ${RANGE_CHANCE}`), `${policy} ${kind}`);
      assert.doesNotMatch(text, /80 ?%/, `${policy} ${kind}: a range is never called 80%`);
      assert.doesNotMatch(text, /one chance in five it falls outside/, `${policy} ${kind}: no hit-rate promise`);
    }
  }
});

test("each missing-middle draft is shown with the stored run its bills.json entry names, and the reach agrees", () => {
  const bills = JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/bills.json"), "utf8")) as BillsFile;
  const cases = [
    { policy: "hb2185" as PolicyId, user: {}, id: "mm_u4_no_parking_minimums_tiers", run: "official_hb2185" },
    { policy: "hb2185" as PolicyId, user: { reach_population: "statewide" }, id: "mm_u4_no_parking_minimums", run: "f5_reach_statewide_hb2185" },
    { policy: "middle" as PolicyId, user: { homes_per_lot: 3 }, id: "mm_u3_parking_minimums_kept", run: "mm_u3_required" },
  ];
  for (const k of cases) {
    const pick = billFor(k.policy, k.user as never);
    assert.ok(pick.ok, JSON.stringify(k));
    if (!pick.ok) continue;
    assert.equal(pick.id, k.id);
    assert.equal(pick.leverRun, k.run);
    assert.equal(bills.variants[pick.id]!.paired_run?.id, pick.leverRun, `${pick.id}: bills.json names another run`);
  }
  assert.equal(bills.variants["mm_u4_no_parking_minimums"]!.paired_run?.what_if, true, "the statewide four-home run is a what-if");
  assert.equal((billFor("hb2185", { reach_population: "statewide" } as never) as { whatIf?: boolean }).whatIf, true);
  assert.equal(billFor("hb2185", { reach_population: "5000" } as never).ok, false, "a town-size cut has no bill text");
});
