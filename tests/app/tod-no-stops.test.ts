// D-543 (statesa lane): a state whose run finds no homes near a major transit stop shows a transit figure of zero with
// the reason beside it, and every committed bundle with a zero transit figure carries that reason.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { todNoStops } from "../../app/scripts/build-bundles.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const B = join(ROOT, "app", "public", "bundles");
const NAMES = Object.fromEntries((JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")).states as { abbr: string; name: string }[]).map((s) => [s.abbr, s.name]));
const BANNED = /engine|predict|algorithm|smart|proprietary|guarantee|magic|black box|ai-powered/i;

test("the zero-transit reason names the state, says the figure is zero and reads plain", () => {
  const t = todNoStops("Alabama");
  assert.match(t, /^Alabama has no major transit stop/);
  assert.match(t, /figure is zero\.$/);
  assert.ok(!/[–—]/.test(t) && !BANNED.test(t) && !/\b[DER]-\d/.test(t));
});

test("every committed bundle with a zero transit figure says why", () => {
  for (const s of readdirSync(B)) {
    const f = join(B, s, "answers.json");
    if (!existsSync(f)) continue;
    const a = JSON.parse(readFileSync(f, "utf8"));
    const c = a.choices.find((x: { scenario: string }) => x.scenario === "tod_benchmark");
    if (!c || c.not_available) continue;
    const t = c.conditions.typical.five_year;
    if (t.p90 === 0) assert.equal(c.reach_note, todNoStops(NAMES[a.state_abbr]!), `${s}: zero transit figure without its reason`);
    else assert.ok(!c.reach_note || !c.reach_note.includes("has no major transit stop"), `${s}: reason shown beside a non-zero figure`);
  }
});
