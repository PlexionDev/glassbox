/**
 * Builds the workspace's accuracy extract (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.7; Phase F): app/public/bundles/accuracy.json.
 *
 * What: copies, from the approved calibration card (validation/calibration_card.json, D-285), the rows the Accuracy panel
 *       shows: the six retrocasts (past reforms re-run with data from before them), the two blind tests (both failed),
 *       the six held-out register-v2 episodes, the locked ADU set's result, the baseline's cycle statement and, appended
 *       last (D-362), the card's accuracy record: every check with its role (tuning or confirmatory), scored years, result
 *       and stored simple benchmark, including the post-freeze tests E-188, E-189 and E-191. Each item
 *       keeps the JSON Pointer it was read from and only fields copied as stored; the source's SHA-256 is recorded.
 *       The Rules Gate's number check (tools/brief_check.py accuracy_problems) compares every item with the card.
 *       Nothing is computed. The card is a committed output; no sealed or locked file is read.
 * Run:  node app/scripts/build-accuracy.ts
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { plainRange } from "../lib/knownFacts.ts";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { ROOT } from "./lever-grid.ts";
import type { AccuracyFile, AccuracyItem } from "../lib/accuracy.ts";

const SRC = "validation/calibration_card.json";
const OUT = join(ROOT, "app", "public", "bundles", "accuracy.json");
type Json = Record<string, unknown>;
// Range words (Paul's ruling, 2026-12-11): stored text is copied in the range words ("80% range" becomes "range"); every
// number and flag is copied as stored. tools/brief_check.py applies the same rule before comparing with the card.
const plainDeep = (x: unknown): unknown => typeof x === "string" ? plainRange(x) : Array.isArray(x) ? x.map(plainDeep)
  : x && typeof x === "object" ? Object.fromEntries(Object.entries(x as Json).map(([k, v]) => [k, plainDeep(v)])) : x;
const pick = (o: Json, keys: string[]) => Object.fromEntries(keys.filter((k) => o[k] !== undefined).map((k) => [k, plainDeep(o[k])]));

export function buildAccuracy(): AccuracyFile {
  const buf = readFileSync(join(ROOT, SRC));
  const card = JSON.parse(buf.toString("utf8")) as Json;
  const items: AccuracyItem[] = [];
  (card.retrocasts as Json[]).forEach((r, i) => items.push({ kind: "retrocast", id: String(r.case), ptr: `/retrocasts/${i}`, value: pick(r, ["case", "reform", "label", "quantity", "forecast_80pct", "actual", "inside_80pct", "strength"]) }));
  ((card.fresh_cases as Json).cases as Json[]).forEach((r, i) => items.push({ kind: "blind", id: String(r.case), ptr: `/fresh_cases/cases/${i}`, value: pick(r, ["case", "experiment", "reform", "quantity", "forecast_80pct", "actual", "inside_80pct", "inside_50pct", "verdict", "summary"]) }));
  items.push({ kind: "note", id: "blind_description", ptr: "/fresh_cases", value: pick(card.fresh_cases as Json, ["description"]) });
  const v2 = card.register_v2_episodes as Json;
  items.push({ kind: "note", id: "register_v2", ptr: "/register_v2_episodes", value: pick(v2, ["label", "scored", "families", "inside_80pct", "outside", "minimum_for_a_v2_verdict"]) });
  for (const [id, e] of Object.entries(v2.episodes as Record<string, Json>)) items.push({ kind: "episode", id, ptr: `/register_v2_episodes/episodes/${id}`, value: pick(e, ["family", "actual", "forecast_80pct", "inside_80pct", "settings"]) });
  items.push({ kind: "note", id: "locked_adu", ptr: "/locked_test_set/adu_uptake", value: pick((card.locked_test_set as Json).adu_uptake as Json, ["result", "rule"]) });
  items.push({ kind: "note", id: "cycle", ptr: "/baseline_cycle_statement", value: pick(card.baseline_cycle_statement as Json, ["text", "plain"]) });
  // D-362: the card's accuracy record, appended so earlier items keep their positions: each check's role (tuning cases
  // apart from confirmatory ones), the years it scored, inside or outside its 80% range, and its stored simple benchmark.
  const rec = card.accuracy_record as Json;
  items.push({ kind: "note", id: "roles", ptr: "/accuracy_record", value: pick(rec, ["decision", "roles", "description"]) });
  (rec.rows as Json[]).forEach((r, i) => items.push({ kind: "record", id: String(r.id), ptr: `/accuracy_record/rows/${i}`,
    value: pick(r, ["id", "role", "kind", "scored_first", "scored_last", "scored_window", "inside_80pct", "interval_score_80", "verdict", "freeze3_coverage", "freeze3", "county_rows", "states", "naive_benchmark", "source"]) }));
  return {
    about: "Accuracy rows for the workspace, copied as stored from the approved calibration card by app/scripts/build-accuracy.ts (text in the range words: a range is called a range); each item names the JSON Pointer it was read from.",
    decision: "D-350",
    source: { path: SRC, sha256: createHash("sha256").update(buf).digest("hex"), approved: "D-285" },
    items,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildAccuracy();
  writeFileSync(OUT, JSON.stringify(doc) + "\n");
  console.log(`wrote app/public/bundles/accuracy.json: ${doc.items.length} items from ${SRC}`);
}
