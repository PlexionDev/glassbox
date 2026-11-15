// D-411: the packed funnel area files (format f5-funnel-geo-2, app/lib/funnelPacked.ts). Every shipped file decodes, with
// the app's own reader, to the plain document the builder wrote: its SHA-256 (of the JSON text) is the one
// app/scripts/pack-funnel.ts recorded when it packed the file after checking the decode itself. A synthetic area packs
// and decodes back to the same text always.
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { decodeFunnelArea, FUNNEL_PACKED, FUNNEL_PLAIN } from "../../app/lib/funnelPacked.ts";
import { KINDS, packFunnelArea, plainSha, RECORD } from "../../app/scripts/pack-funnel.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const SHIP = join(ROOT, "app/public/bundles/pa/funnel_geo");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));

test("pack then decode gives the plain area document byte for byte (synthetic area with lever settings)", () => {
  const trio = (a: number) => ({ p10: a, p50: a + 1, p90: a + 2 });
  const blk = (run: string, id: string, n: number) => ({ reach: "reached", unlocked: { lots: trio(n), homes: trio(n), homes_gross: trio(n), source: `outputs/levers/${run}/run_42.json#/eligible_lots/counties/1 (run ${id})` },
    likely_built: { homes: trio(n), source: `app/public/bundles/pa/levers.json#/blocks/${run}/adu_all_types/state/added_five_year/typical (run ${id}, /x)`, basis: "run" }, note: null, flag: true, list: [1, "a", null] });
  const doc = { schema_version: FUNNEL_PLAIN, kind: "county", id: "42999", name: "Synthetic", bills: { hb2186: { settings: { official: blk("official_hb2186", "aaaaaaaaaaaa", 1), fee_cut_25: blk("fee_cut_25", "bbbbbbbbbbbb", 2), adu_min_800__detached: blk("adu_min_800", "cccccccccccc", 2) } } } };
  const index = { settings: { official: { lever_run: null }, fee_cut_25: { lever_run: "fee_cut_25", run_id: "bbbbbbbbbbbb" }, adu_min_800__detached: { lever_run: "adu_min_800", run_id: "cccccccccccc" } } };
  const packed = JSON.parse(JSON.stringify(packFunnelArea(doc, index)));
  assert.equal(packed.schema_version, FUNNEL_PACKED);
  assert.equal(JSON.stringify(decodeFunnelArea(packed)), JSON.stringify(doc));
  // the two lever blocks differ only in their numbers and run: their strings are stored once
  assert.ok(packed.packed.strings.every((s: string) => !s.includes("fee_cut_25") && !s.includes("bbbbbbbbbbbb")));
});

test("every shipped funnel file decodes to the plain document recorded when it was packed; none over 5 MB", () => {
  const rec = J(RECORD) as { files: Record<string, string> };
  const seen: string[] = [];
  let packed = 0;
  for (const kind of KINDS) for (const name of readdirSync(join(SHIP, kind))) {
    const rel = `${kind}/${name}`;
    const p = join(SHIP, rel);
    assert.ok(statSync(p).size <= 5_000_000, `${rel}: over 5 MB`);
    const raw = J(p);
    if (raw.schema_version === FUNNEL_PACKED) packed++;
    assert.equal(plainSha(decodeFunnelArea(raw)), rec.files[rel], `${rel}: does not decode to the recorded plain document`);
    seen.push(rel);
  }
  assert.deepEqual(seen.sort(), Object.keys(rec.files).sort(), "the shipped files are not the recorded ones");
  assert.ok(packed > 300, `only ${packed} packed files`);
});
