// The amendment bench (lib/amend.ts, app/public/bundles/pa/amend.json): every one-term change resolves to a stored full
// run whose draws are paired with the bill as printed; the difference's range is taken draw by draw (never two ranges
// subtracted); the same settings give exactly zero; terms the model does not model give no figure; pasted text is read
// by the bill upload's written rules; words on screen are plain.
import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import {
  AMEND_BILLS, AMEND_TERMS, NOT_MODELLED_TERMS, amendedParts, benchDiff, changeHead, changeRange, joinAmend, newUnmodelled, pairOf, pairParts, roundHomes, splitLine,
  versionRun, type AmendFile, type PairBlock,
} from "../../app/lib/amend.ts";
import { mapBill, partsOf } from "../../app/lib/billMapper.ts";
import { joinLevers, type LeversFile, type Q } from "../../app/lib/levers.ts";
import { pairedQ, q3 } from "../../app/scripts/build-amend.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(join(B, p), "utf8"));
const lvHead = J("levers.json");
const lv: LeversFile = joinLevers(lvHead, (lvHead.block_files ?? []).map(J));
const head = J("amend.json") as AmendFile;
const a: AmendFile = joinAmend(head, (head.pair_files ?? []).map(J) as { pairs: Record<string, PairBlock> }[]);
const STATE = { kind: "state" as const, id: null };
const BANNED = new RegExp(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"), "i");
const plain = (where: string, s: string) => {
  assert.doesNotMatch(s, /[–—]/, `${where}: a dash`);
  assert.doesNotMatch(s, /\b[DER]-\d{2,4}\b/, `${where}: a record code`);
  assert.doesNotMatch(s, BANNED, `${where}: a banned word`);
};

test("every bench run is the lever file's run (same run ID), and every shard is under 5 MB", () => {
  for (const [id, r] of Object.entries(a.runs)) assert.equal(r.run_id, lv.runs[id]?.run_id, id);
  for (const p of head.pair_files ?? []) assert.ok(statSync(join(B, p)).size < 5_000_000, p);
  assert.equal(a.draws, lv.draws);
  assert.equal(a.model_code_sha256, lv.model_code_sha256);
  assert.match(a.data_date, /^\d{4}-\d{2}-\d{2}$/);
});

test("each one-term change resolves to a stored run paired with the bill as printed, statewide and in every district", () => {
  for (const b of AMEND_BILLS) {
    const off = versionRun(lv, a, b.policy, {});
    assert.equal(off.run, `official_${b.policy}`);
    for (const t of AMEND_TERMS[b.policy]) {
      const d = benchDiff(lv, a, b.policy, {}, t.user, { kind: "house", id: "037" });
      assert.equal(d.kind, "figure", `${b.number} ${t.id}: ${d.reason}`);
      assert.ok(d.state![0] <= d.state![1] && d.state![1] <= d.state![2], `${b.number} ${t.id}: range in order`);
      assert.ok(d.area?.q, `${b.number} ${t.id}: House District 37`);
      assert.equal(d.changed.length, 1, `${b.number} ${t.id}: one term changed`);
      assert.ok(d.from.runId && d.to.runId && d.from.runId !== d.to.runId, `${b.number} ${t.id}: both run IDs`);
      const p = a.pairs[[d.from.run, d.to.run].sort().join("|")]!;
      assert.equal(Object.keys(p.house).length, 203, "every House district");
      assert.equal(Object.keys(p.senate).length, 50, "every Senate district");
      assert.equal(Object.keys(p.counties).length, 67, "every county");
    }
  }
});

test("the difference reverses exactly when the versions swap", () => {
  const k = Object.keys(a.pairs)[0]!;
  const [x, y] = k.split("|") as [string, string];
  const f = pairOf(a, x, y)!, r = pairOf(a, y, x)!;
  assert.deepEqual(r.state, [-f.state[2] || 0, -f.state[1] || 0, -f.state[0] || 0]);
  assert.deepEqual(r.split, [f.split[2], f.split[1], f.split[0]]);
});

test("the same settings give exactly zero, in every future", () => {
  for (const b of AMEND_BILLS) {
    const d = benchDiff(lv, a, b.policy, {}, {}, { kind: "senate", id: "09" });
    assert.equal(d.kind, "zero");
    assert.deepEqual(d.state, [0, 0, 0]);
  }
  const t = AMEND_TERMS.hb2186[0]!;
  assert.equal(benchDiff(lv, a, "hb2186", t.user, t.user, STATE).kind, "zero");
});

test("judges' checks: an owner occupancy rule lowers HB 2186; Philadelphia and Pittsburgh out moves HB 2186 toward SB 1346", () => {
  const owner = benchDiff(lv, a, "hb2186", {}, { owner_occupancy: "may_require" }, STATE);
  assert.ok(owner.state![1] < 0 && owner.state![2] <= 0, `owner occupancy: ${owner.state}`);
  const carve = benchDiff(lv, a, "hb2186", {}, { adu_reach: "excluded" }, STATE);
  assert.ok(carve.state![1] < 0, `carve out: ${carve.state}`);
  // the carve-out run reaches the same lots as SB 1346 (its deadline is a line of its own): their headline figures agree
  const sb = lv.blocks.official_sb1346!.adu_all_types!.state.added_five_year.typical!.q as Q;
  const out = lv.blocks.adu_reach_out_noclock!.adu_all_types!.state.added_five_year.typical!.q as Q;
  assert.deepEqual(out, sb);
  // a smaller population threshold keeps more towns in, so it loses fewer homes than a larger one
  const d5 = benchDiff(lv, a, "hb2186", {}, { reach_population: "5000" }, STATE).state!;
  const d20 = benchDiff(lv, a, "hb2186", {}, { reach_population: "20000" }, STATE).state!;
  assert.ok(d5[1] > d20[1], `5,000 ${d5} against 20,000 ${d20}`);
});

test("the range is of the paired difference, not one range subtracted from another", () => {
  const p = pairOf(a, "official_hb2186", "f5_owner_may_require_hb2186")!;
  const A = lv.blocks.official_hb2186!.adu_all_types!.state.added_five_year.typical!.q as Q;
  const Bq = lv.blocks.f5_owner_may_require_hb2186!.adu_all_types!.state.added_five_year.typical!.q as Q;
  const naive: Q = [Bq[0] - A[2], Bq[1] - A[1], Bq[2] - A[0]];
  assert.ok(p.state[2] - p.state[0] < naive[2] - naive[0], `paired ${p.state} narrower than ${naive}`);
  // the helper itself: a difference with no spread has a range of zero width, whatever each side's spread
  const x = Float64Array.from({ length: 1000 }, (_, i) => i * 3), y = x.map((v) => v - 7);
  assert.deepEqual(pairedQ(x, y), [-7, -7, -7]);
  assert.deepEqual(q3(Float64Array.from([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])), [2, 6, 10]);
});

test("a combination with no stored run gives no difference, with the reason", () => {
  const d = benchDiff(lv, a, "hb2186", {}, { owner_occupancy: "may_require", reach_population: "5000" }, STATE);
  assert.equal(d.kind, "none");
  assert.ok(d.reason && d.reason.length > 20);
  const clock = benchDiff(lv, a, "hb2186", {}, { adu_clock: "on" }, STATE);
  assert.equal(clock.kind, "none");
});

test("terms the model does not model are listed with why, and every term reads plainly", () => {
  for (const f of ["adu", "mm"] as const) {
    assert.ok(NOT_MODELLED_TERMS[f].some((t) => t.id === "sunset"));
    for (const t of NOT_MODELLED_TERMS[f]) { assert.ok(t.why.length > 20); plain(t.id, `${t.text} ${t.why}`); }
  }
  for (const b of AMEND_BILLS) for (const t of AMEND_TERMS[b.policy]) plain(t.id, t.text);
});

test("words on screen: rounded, signed in words, the range sentence, no dashes", () => {
  assert.equal(roundHomes(8232), 8200);
  assert.equal(roundHomes(-346), -350);
  assert.equal(roundHomes(-3), -3);
  assert.equal(changeHead([-923, -346, -140]), "about 350 fewer homes");
  assert.equal(changeRange([-923, -346, -140]), "between 920 fewer and 140 fewer in four of every five of the model's simulated futures");
  assert.equal(changeHead([0, 0, 0]), "no change in homes at the middle");
  assert.match(changeRange([-12, 3, 40]), /^between 12 fewer and 40 more /);
  plain("split", splitLine([0.9, 0.05, 0.05], 5000));
});

test("paste: the same text twice is zero; an owner occupancy amendment lowers the ADU figure; unread clauses are listed", () => {
  const bill = mapBill("Section 1. Each municipality shall allow one accessory dwelling unit per lot. A municipality may not require that the owner occupy the property.");
  const same = pairParts(partsOf(bill, {}), amendedParts(bill, bill, "full"));
  assert.equal(same.length, 1);
  assert.equal(benchDiff(lv, a, same[0]!.policy!, same[0]!.from!, same[0]!.to!, STATE).kind, "zero");
  const amend = mapBill("A municipality may require owner occupancy of the property. The act shall expire on December 31, 2030, and no permit shall issue after that date.");
  const rows = pairParts(partsOf(bill, {}), amendedParts(bill, amend, "replace"));
  const d = benchDiff(lv, a, rows[0]!.policy!, rows[0]!.from!, rows[0]!.to!, STATE);
  assert.equal(d.kind, "figure");
  assert.ok(d.state![1] < 0);
  assert.deepEqual(d.changed.map((c) => c.lever), ["owner_occupancy"]);
  assert.ok(newUnmodelled(bill, amend).length >= 1, "the sunset clause is listed as not modelled");
});
