// D-444: a district's added homes and its funnel tell one story. For every policy the funnel covers (the lot bills, the
// missing-middle and transit benchmarks), a House or Senate district the workspace shows as reached must have lots the
// policy unlocks there (funnel Unlocked P90 above 0; for lot bills also lots that fit), and its median must lie inside
// the funnel's Likely built range. Transit homes are shared out by station-area homes, the funnel's own basis, so for
// transit reached and unlocked agree both ways. Only the cost-only parking and fee policies, which unlock no lots and
// have no funnel, are split by where homes were built. Municipalities: Likely built above 0 only where lots are unlocked.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { decodeFunnelArea } from "../../app/lib/funnelPacked.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles", "pa");
type R = { p10: number; p50: number; p90: number };
type Setting = { unlocked: { homes: R; lots: R }; fits: { homes: R; lots: R }; likely_built?: { homes: R } };
type Area = { bills: Record<string, { settings: Record<string, Setting> }> };
type Cite = { q: [number, number, number] } | null;
type Ws = { districts: Record<"house" | "senate", Record<string, { policy: Record<string, { reached: boolean | null; added_five_year: { typical: Cite } }> }>> };

const ws = JSON.parse(readFileSync(join(B, "workspace.json"), "utf8")) as Ws;
const area = (kind: string, id: string) => decodeFunnelArea<Area>(JSON.parse(readFileSync(join(B, "funnel_geo", kind, `${id}.json`), "utf8")));
const LOT_BILLS = new Set(["hb2186", "sb1346", "hb2185", "middle"]);
/** policies split by where homes were built: cost-only parking and fee policies, which have no funnel */
const COST_ONLY = new Set(["hb2155", "fees", "fees_documented"]);

test("every district's added homes agree with its funnel (reached only where lots are unlocked; median inside Likely built)", () => {
  const problems: string[] = [];
  let checked = 0;
  for (const ch of ["house", "senate"] as const) {
    for (const [id, d] of Object.entries(ws.districts[ch])) {
      const f = area(ch, id);
      for (const [b, p] of Object.entries(d.policy)) {
        const fb = f.bills[b];
        if (!fb) { if (!COST_ONLY.has(b)) problems.push(`${ch} ${id} ${b}: no funnel, and not a cost-only policy`); continue; }
        if (COST_ONLY.has(b)) problems.push(`${ch} ${id} ${b}: a cost-only policy with a funnel`);
        const o = fb.settings.official!;
        const q = p.added_five_year.typical?.q;
        if (!q) continue;
        checked++;
        const unlocked = o.unlocked.homes.p90 > 0;
        if (p.reached && !unlocked) problems.push(`${ch} ${id} ${b}: reached (${q.join("/")}) but the funnel unlocks no lots`);
        if (p.reached && LOT_BILLS.has(b) && !(o.fits.lots.p90 > 0)) problems.push(`${ch} ${id} ${b}: reached but no lots fit`);
        if (b === "tod" && !p.reached && unlocked) problems.push(`${ch} ${id} tod: lots near stations unlocked but the district is not reached`);
        if (!p.reached && q[1] !== 0) problems.push(`${ch} ${id} ${b}: not reached but median ${q[1]}`);
        const lb = o.likely_built?.homes;
        if (!lb) problems.push(`${ch} ${id} ${b}: no Likely built range`);
        else if (!(lb.p10 <= q[1] && q[1] <= lb.p90)) problems.push(`${ch} ${id} ${b}: median ${q[1]} outside Likely built ${lb.p10} to ${lb.p90}`);
      }
    }
  }
  assert.ok(checked > 1000, `only ${checked} district figures checked`);
  assert.deepEqual(problems, []);
});

test("House District 147: the transit benchmark reaches no station area there, so it adds no homes", () => {
  const p = ws.districts.house["147"]!.policy.tod!;
  assert.equal(p.reached, false);
  assert.deepEqual(p.added_five_year.typical!.q, [0, 0, 0]);
  assert.equal(area("house", "147").bills.tod!.settings.official!.unlocked.homes.p90, 0);
});

test("every municipality shows likely homes only where its funnel unlocks lots", () => {
  const problems: string[] = [];
  const ids = readdirSync(join(B, "funnel_geo", "municipality")).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5));
  assert.ok(ids.length > 2000);
  for (const id of ids) {
    const f = area("municipality", id);
    for (const [b, fb] of Object.entries(f.bills)) {
      const o = fb.settings.official;
      if (!o?.likely_built) continue;
      if (o.likely_built.homes.p50 > 0 && !(o.unlocked.homes.p90 > 0)) problems.push(`${id} ${b}: likely ${o.likely_built.homes.p50} with no lots unlocked`);
    }
  }
  assert.deepEqual(problems, []);
});
