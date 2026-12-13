/**
 * Builds app/public/bundles/spread.json and app/public/spread/spread.svg (D-542) for the Methods and evidence page's
 * "How much do the choices matter?" section.
 *
 * What: copies, never computes, from the committed side analysis: validation/spread/result.json (made by
 *       `python -m tools.spread collect`), its chart docs/spread/spread.svg and the registered labels in
 *       validation/spread/choices.json. This is the one reader of validation/spread/ in the app (tests/python/test_spread.py).
 * Run:  node app/scripts/build-spread.ts   (also run by `make spread-page`)
 */
import { createHash } from "node:crypto";
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import type { SpreadFile, SpreadHeadline, SpreadState } from "../lib/spread.ts";

const ROOT = join(fileURLToPath(new URL(".", import.meta.url)), "..", "..");
const RESULT = "validation/spread/result.json";
const CHOICES = "validation/spread/choices.json";
const SVG = "docs/spread/spread.svg";
const ORDER: [string, string][] = [["hb2186", "HB 2186"], ["sb1346", "SB 1346"], ["hb2185", "HB 2185"], ["hb2155", "HB 2155"], ["pa_baseline", "Pennsylvania, current law"]];
// Paul's labels, short form beside each line (the full wording is in docs/SPREAD.md and on each result card).
const LABEL: Record<string, string | null> = {
  hb2186: "likely high", sb1346: "likely high",
  hb2185: "tests show the model runs high for this kind of reform; treat the figure as an upper end",
  hb2155: "a scenario: no past reform to test against", pa_baseline: null,
};

export function buildSpread(root = ROOT): SpreadFile {
  const raw = readFileSync(join(root, RESULT));
  const res = JSON.parse(raw.toString()) as any;
  const reg = JSON.parse(readFileSync(join(root, CHOICES), "utf8")) as any;
  if (res.choices_sha256 !== createHash("sha256").update(readFileSync(join(root, CHOICES))).digest("hex")) throw new Error("spread: result.json was not built from the registered choices file");
  const headlines: SpreadHeadline[] = ORDER.filter(([id]) => res.headlines[id]).map(([id, name]) => {
    const v = res.headlines[id];
    return {
      id, name, label: LABEL[id] ?? null, published_p50: v.published.p50,
      min: v.spread_of_medians?.min ?? null, max: v.spread_of_medians?.max ?? null,
      percentile: v.position?.percentile ?? null, edge: v.position?.edge ?? null,
      representative: v.runs.representative, done: v.runs.done, planned: v.runs.planned, failed: v.runs.failed,
    };
  });
  const so = res.states_overview;
  const disclosures: string[] = [];
  const oat = (hid: string, c: string, o: string) => res.headlines[hid]?.rows?.find((r: any) => r.kind === "one_at_a_time" && r.figures && r.choices[c] === o)?.figures[hid].p50 as number | undefined;
  const a = oat("hb2186", "adu_noise_centre", "median_1"), b = oat("sb1346", "adu_noise_centre", "median_1"), c = oat("hb2186", "adu_attached_lots_hb2186", "on");
  const pct = (x: number, hid: string) => Math.round((100 * (x - res.headlines[hid].published.p50)) / res.headlines[hid].published.p50);
  if (a !== undefined && b !== undefined) disclosures.push(`County-to-county ADU variation: the form written down before results were seen (median 1) gives about ${pct(a, "hb2186")}% more for HB 2186 and ${pct(b, "sb1346")}% more for SB 1346 than the form adopted after (mean 1), which the published figures keep.`);
  if (c !== undefined) disclosures.push(`Rowhouse and twin lots: HB 2186 reaches them, but the published run counts single-family detached lots only; counting them gives about ${pct(c, "hb2186")}% more. Not adopted; shown here only.`);
  // The one-sided direction of the state spreads, counted from the committed runs (no model figure is computed).
  const others = Object.values(res.states ?? {}).flatMap((v: any) => v.rows.filter((r: any) => r.kind !== "production" && r.figures)
    .map((r: any) => (Object.values(r.figures)[0] as any).p50 / v.published.p50));
  if (others.length >= 10) {
    const lower = Math.round((100 * others.filter((x: number) => x < 1).length) / others.length);
    disclosures.push(`Every other state's current-law baseline: ${lower}% of the ${others.length} other ways of running it give a lower median than the published one, so the published state baselines sit at the high end of what reasonable choices give. The largest pulls are a five-year starting level and moving the ranges together.`);
  }
  // Per state (not PA, which has its own lines; MT is held back and never in the record): the other seven ways of
  // running it, copied from the committed runs, for the one sentence on each state page.
  const states: Record<string, SpreadState> = {};
  for (const [abbr, v] of Object.entries(res.states ?? {}) as [string, any][]) {
    if (abbr === "PA" || abbr === "MT") continue;
    const o = v.rows.filter((r: any) => r.kind !== "production" && r.figures).map((r: any) => (Object.values(r.figures)[0] as any).p50 as number);
    if (o.length < 2) continue;
    states[abbr] = { published_p50: v.published.p50, min: Math.min(...o), max: Math.max(...o), runs: o.length, below_published: o.filter((x: number) => x < v.published.p50).length };
  }
  if (!reg.choices) throw new Error("spread: choices file has no choices");
  return {
    schema_version: "1.0", source: RESULT, source_sha256: createHash("sha256").update(raw).digest("hex"),
    chart: "spread/spread.svg", page: "docs/SPREAD.md", headlines,
    states: so ? { count: so.count, with_runs: so.states_with_runs ?? 0, edges: so.edges, runs_done: so.runs_done ?? 0, runs_planned: so.runs_planned ?? 0 } : null,
    disclosures, state_lines: states,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const f = buildSpread();
  mkdirSync(join(ROOT, "app/public/spread"), { recursive: true });
  copyFileSync(join(ROOT, SVG), join(ROOT, "app/public/spread/spread.svg"));
  writeFileSync(join(ROOT, "app/public/bundles/spread.json"), JSON.stringify(f, null, 1) + "\n");
  console.log(`wrote app/public/bundles/spread.json (${f.headlines.length} headlines) and app/public/spread/spread.svg`);
}
