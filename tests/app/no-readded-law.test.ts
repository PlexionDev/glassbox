/**
 * D-439: no scenario re-adds a law the state's ledger already applies inside the current-law path. No bundle run's flags
 * name an applied law's lever setting (with or without the trend-only switch), no answer choice reads such a run, and
 * the register and the baseline-laws bundle show each applied law as already state law (New Hampshire's single-stair
 * law, retired as an answer choice under model version 6, among them).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { buildBaselineLaws } from "../../app/scripts/build-baseline-laws.ts";

const cfg = JSON.parse(readFileSync("app/bundles.config.json", "utf8"));
const reg = JSON.parse(readFileSync("bills/ledger/benchmark_register.json", "utf8"));

test("no bundle run or choice re-adds an applied ledger law", () => {
  let checked = 0;
  for (const s of cfg.states) {
    const applied = (reg.states[s.abbr]?.applied_laws ?? []) as { lever_flag: { flag: string; value: string } }[];
    for (const [key, flags] of Object.entries((s.runs ?? {}) as Record<string, string[]>)) {
      const all = [...(cfg.run_flags ?? []), ...flags];
      for (const a of applied) {
        checked++;
        const i = all.indexOf(`--${a.lever_flag.flag}`);
        assert.ok(i < 0 || all[i + 1] !== a.lever_flag.value, `${s.abbr} run ${key} re-adds --${a.lever_flag.flag} ${a.lever_flag.value}, already current law`);
      }
    }
    for (const c of [...(s.choices ?? []), ...(s.extra_choices ?? [])]) assert.ok(c.run in (s.runs ?? { current: [] }), `${s.abbr} choice ${c.id} reads a run that is not configured`);
  }
  assert.ok(checked > 0);
  const nh = cfg.states.find((s: { abbr: string }) => s.abbr === "NH");
  assert.ok(!(nh.extra_choices ?? []).some((c: { id: string }) => c.id === "single_stair"), "New Hampshire's single-stair law is current law, not an answer choice");
});

test("New Hampshire's single-stair law shows as already state law", () => {
  const a = reg.states.NH.applied_laws.find((x: { id: string }) => x.id === "NH-SB282-2025");
  assert.equal(a.status, "state_law");
  assert.equal(a.citation, "RSA 155-A:2, XII");
  const t = readFileSync("bills/ledger/nh.json", "utf8"), l = JSON.parse(t);
  const doc = { run_id: "r", baseline: { five_year_total: { p10: 1, p50: 2, p90: 3 } }, baseline_laws: { ledger_sha256: createHash("sha256").update(t).digest("hex"),
    trend: { five_year_total: { p10: 1, p50: 2, p90: 3 } }, laws: l.applied.map((id: string) => ({ id, five_year_total: { p10: 0, p50: 1, p90: 2 } })) } };
  const b = buildBaselineLaws("NH", "33", { doc, path: "x", sha256: "y" }, l, t, reg);
  assert.ok(b.already_state_law.some((x: { id: string; label: string }) => x.id === "NH-SB282-2025" && x.label === "Already state law: RSA 155-A:2, XII"));
});
