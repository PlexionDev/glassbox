/**
 * The stored lever runs the workspace funnel resolves to, policy by policy (D-414), for pipeline/funnel_geo.py --levers.
 *
 * What:   For each funnel policy (HB 2186, SB 1346, HB 2185, the missing-middle and transit-area benchmarks) and each
 *         stored run of app/public/bundles/pa/levers.json, sets the user's levers to the run's recorded settings (and the
 *         ADU types its blocks hold) and asks the app's own resolver (app/lib/levers.ts resolveLevers) which run it
 *         shows. A run the resolver returns exactly is a setting the workspace can show for that policy; its changed
 *         levers are the app's own ledger rows (ledger); its setting key is app/lib/levers.ts f5SettingKey (the run id,
 *         or the run id with "__detached" when an all-types ADU run is shown on its detached benchmark). The funnel is built for exactly these settings, so the funnel,
 *         the lenses and the figures read the same stored run (settings never mix).
 * Output: outputs/funnel_geo/lever_plan.json { policies: { <policy>: [ { key, run, scenario, levers, settings } ] } }.
 * Run:    node app/scripts/funnel-lever-plan.ts
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { f5SettingKey, ledger, POLICY_LEVERS, resolveLevers, type Settings } from "../lib/levers.ts";
import type { PolicyId } from "../lib/workspace.ts";
import { readLeversSync } from "./levers-read.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
export const FUNNEL_POLICIES = ["hb2186", "sb1346", "hb2185", "middle", "tod"] as const;

export interface PlanRow { key: string; run: string; scenario: string; levers: string[]; settings: Record<string, unknown> }

export function leverPlan(file = join(ROOT, "app/public/bundles/pa/levers.json")): Record<string, PlanRow[]> {
  const f = readLeversSync(file);
  const out: Record<string, PlanRow[]> = {};
  for (const policy of FUNNEL_POLICIES) {
    const adu = POLICY_LEVERS[policy]!.family === "adu";
    const rows: PlanRow[] = [];
    for (const [id, r] of Object.entries(f.runs)) {
      // an ADU run holds the all-types block, the detached benchmark, or both: try each kind the run can show
      for (const types of adu ? ["all", "detached"] : [null]) {
        const user = { ...(r.settings as Settings), ...(types ? { adu_types: types } : {}) } as Settings;
        const res = resolveLevers(f, policy as PolicyId, user);
        if (res.kind !== "exact" || res.run !== id) continue;
        const key = f5SettingKey(f, id, res.scenario);
        if (rows.some((x) => x.key === key)) continue;
        rows.push({ key, run: id, scenario: res.scenario, levers: ledger(policy as PolicyId, user).map((x) => x.lever as string).sort(), settings: r.settings as Record<string, unknown> });
      }
    }
    out[policy] = rows;
  }
  return out;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const plan = leverPlan();
  const out = join(ROOT, "outputs/funnel_geo/lever_plan.json");
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, JSON.stringify({ policies: plan }, null, 1) + "\n");
  console.log(Object.entries(plan).map(([p, r]) => `${p} ${r.length}`).join(", "), "->", out);
}
