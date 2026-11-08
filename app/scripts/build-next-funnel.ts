/**
 * Builds the workspace's next-version funnel extract: app/public/bundles/pa/next_funnel.json.
 *
 * What: the Part A eligible-lot stack (D-319), L0 to L8 for HB 2186, SB 1346 and HB 2185, for Pennsylvania and its 67
 *       counties, copied from validation/parta/next_version/funnel_pa.json: each level's P10, P50 and P90, each step's
 *       name, label, source, status and note, its removed and stand-alone counts (null where the step has no data:
 *       "not available", never 0), counted lots where the step counts and keeps them, and the judgment values with
 *       their registered low, central and high sensitivity results (read-only; adjustable settings are Phase H). The
 *       stack is a next version beside the published model: E-185 is deferred and unscored (D-334), so every figure is
 *       labelled "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)";
 *       the published figures stay the official ones.
 *       Left out: each county's inputs and the A4 proxy-mode check value (scoring material, not display).
 * Guards: every block records the JSON Pointer it was copied from and the source file's SHA-256; the Rules Gate's
 *       number check (R14, tools/brief_check.py next_funnel_problems) compares every copied value with the source; the
 *       no-inspection check runs on the result. Nothing is computed.
 * Run:  node app/scripts/build-next-funnel.ts
 */
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseAnswers } from "../lib/answers.ts";
import { assertNoMaskedBundles } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
export const NEXT_FUNNEL_SOURCE = "validation/parta/next_version/funnel_pa.json";
const OUT = join(ROOT, "app", "public", "bundles", "pa", "next_funnel.json");
export const NEXT_FUNNEL_LABEL = "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)";
/** Step fields copied as they are; the rest of a step (none at present) is left out. */
export const STEP_FIELDS = ["name", "label", "source", "status", "note", "removed", "standalone", "counted", "standalone_counted", "wording", "passed_through"] as const;
const BILLS = ["hb2186", "sb1346", "hb2185"] as const;

type Json = Record<string, unknown>;
const esc = (k: string) => k.replace(/~/g, "~0").replace(/\//g, "~1");

export function buildNextFunnel() {
  const buf = readFileSync(join(ROOT, NEXT_FUNNEL_SOURCE));
  const src = JSON.parse(buf.toString("utf8")) as Json;
  const a = parseAnswers(JSON.parse(readFileSync(join(ROOT, "app/public/bundles/pa/answers.json"), "utf8")));
  const results = src.results as Record<string, { state: Json; counties: Record<string, Json> }>;
  const bills: Record<string, { name: string; housing_type: unknown }> = {};
  const block = (b: Json, ptr: string) => ({
    ptr,
    levels: b.levels,
    steps: Object.fromEntries(Object.entries(b.steps as Record<string, Json>).map(([k, s]) => [k, Object.fromEntries(STEP_FIELDS.filter((f) => f in s).map((f) => [f, s[f]]))])),
  });
  const out: Record<string, { state: unknown; counties: Record<string, unknown> }> = {};
  for (const id of BILLS) {
    const name = a.choices.find((c) => c.id === id)!.label.replace(/\s*\(.*\)\s*$/, "");
    const r = results[name];
    if (!r) throw new Error(`${NEXT_FUNNEL_SOURCE}: no results for ${name}`);
    bills[id] = { name, housing_type: (src.bills as Record<string, Json>)[name]!.housing_type };
    const base = `/results/${esc(name)}`;
    out[id] = {
      state: block(r.state, `${base}/state`),
      counties: Object.fromEntries(Object.entries(r.counties).map(([g, c]) => [g, block(c, `${base}/counties/${g}`)])),
    };
    if (Object.keys(out[id]!.counties).length !== 67) throw new Error(`${name}: ${Object.keys(out[id]!.counties).length} counties, expected 67`);
  }
  const judgment = Object.entries(src.s1 as Record<string, Json>).map(([key, v]) => {
    const settings = v.settings as Record<string, Record<string, Json>> | undefined;
    return {
      key, ptr: `/s1/${esc(key)}`, step: v.step, low: v.low, central: v.central, high: v.high,
      ...(v.effect !== undefined ? { effect: v.effect, why: v.why } : {}),
      ...(settings ? { settings: Object.fromEntries(["low", "central", "high"].filter((s) => settings[s]).map((s) => [s, Object.fromEntries(BILLS.map((id) => [id, settings[s]![bills[id]!.name] ?? null]))])) } : {}),
    };
  });
  return {
    schema_version: "0.1",
    about: "Next-version funnel extract (app/scripts/build-next-funnel.ts): the Part A eligible-lot stack L0 to L8 (D-319) copied from its committed output; each block names the pointer it was read at. Nothing is computed. Not the official figures: those are the published runs.",
    label: NEXT_FUNNEL_LABEL,
    decision: "D-319",
    source: { path: NEXT_FUNNEL_SOURCE, sha256: createHash("sha256").update(buf).digest("hex") },
    what: src.what, status: src.status, counting_rule: src.counting_rule, draws: src.draws, seed: src.seed, l0_seed: src.l0_seed,
    bills, results: out, judgment,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const doc = buildNextFunnel();
  writeFileSync(OUT, JSON.stringify(doc) + "\n");
  assertNoMaskedBundles(join(ROOT, "app", "public"), join(ROOT, "validation", "no_inspection.json"));
  console.log(`wrote app/public/bundles/pa/next_funnel.json from ${doc.source.path} (${doc.source.sha256.slice(0, 12)}): ${Object.keys(doc.results).join(", ")}; ${doc.judgment.length} judgment values`);
}
