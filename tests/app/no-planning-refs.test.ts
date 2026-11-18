// D-432: no internal planning reference on screen. The win plan's item numbers (N4, W8a, K12), its work phases
// ("Phase B"), lane or branch names and decision or experiment codes mean nothing to a staffer. Checked on every string
// of every bundle in app/public/bundles (planning references must be gone at the builder; decision and experiment codes
// may stay in the bundles for the sources view, but none survives the screen's plain-words pass), on the state panels'
// own sentences (no code at all, at the builder); the built app (app/dist) in tests/app/build.test.ts.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { PLANNING, hasCode, plainCodes, stripPlanning } from "../../app/lib/plain.ts";
import { RULE } from "../../app/scripts/build-state-panels.ts";
import { PANEL_STATES, parseStatePanel } from "../../app/lib/statePanel.ts";
import { distPlanningHits } from "./planning-scan.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const CODE = /\b[DE]-\d{2,4}[a-z]?\b/;

function files(dir: string, ext: RegExp): string[] {
  const out: string[] = [];
  const walk = (d: string) => { for (const f of readdirSync(d)) { const p = join(d, f); if (statSync(p).isDirectory()) walk(p); else if (ext.test(p)) out.push(p); } };
  walk(dir);
  return out;
}
function strings(x: unknown, out: string[] = []): string[] {
  if (typeof x === "string") out.push(x);
  else if (Array.isArray(x)) for (const v of x) strings(v, out);
  else if (x && typeof x === "object") for (const v of Object.values(x)) strings(v, out);
  return out;
}

test("the plain-words pass removes planning references and leaves other text alone", () => {
  const cases: [string, string][] = [
    ["thin when fewer (win plan N4). Zoning is a separate input.", "thin when fewer. Zoning is a separate input."],
    ["Local ADU rules (W4): share of the benchmark's ADUs", "Local ADU rules: share of the benchmark's ADUs"],
    ["Evidence too thin: no study in K12, or found in the W1 search, estimates how ADUs change rents", "Evidence too thin: no study we reviewed estimates how ADUs change rents"],
    ["which offsets part of the effect (K7).", "which offsets part of the effect."],
    ["Live levers (Phase F): stored runs on the Phase G live path", "Live levers: stored runs on the live path"],
    ["Combined bills (D-367; win plan W7, N2): the reader", "Combined bills (D-367): the reader"],
  ];
  for (const [a, b] of cases) { assert.equal(stripPlanning(a), b); assert.equal(hasCode(plainCodes(a)), false, a); }
  for (const s of ["Lane County", "Green Lane borough", "K-12 schools", "run f56090eff06b", " ()"]) assert.equal(stripPlanning(s), s);
  for (const s of ["(win plan N4)", "Phase B", "f5/polish", "in K12", "W8a"]) assert.ok(hasCode(s), s);
});

test("no bundle string carries a planning reference (removed at the builder)", () => {
  let n = 0;
  for (const f of files(PUB, /\.json$/)) {
    const text = readFileSync(f, "utf8");
    n++;
    if (!PLANNING.test(text)) continue;
    for (const s of strings(JSON.parse(text))) assert.doesNotMatch(s, PLANNING, `${f.slice(ROOT.length + 1)}: ${s.slice(0, 200)}`);
  }
  assert.ok(n > 1000, `bundle files read: ${n}`);
});

test("every bundle string, after the screen's plain-words pass, carries no code or planning reference", () => {
  let checked = 0;
  for (const f of files(PUB, /\.json$/)) {
    const text = readFileSync(f, "utf8");
    if (!CODE.test(text)) continue;
    for (const s of strings(JSON.parse(text))) {
      if (!CODE.test(s) || /^\s*[DE]-\d{2,4}[a-z]?\s*$/.test(s)) continue; // an identifier field (decision: "D-353"), read by the sources view only
      const p = plainCodes(s);
      assert.equal(hasCode(p), false, `${f.slice(ROOT.length + 1)}: ${s.slice(0, 160)} -> ${p.slice(0, 160)}`);
      checked++;
    }
  }
  assert.ok(checked > 100, `strings checked: ${checked}`);
});

test("the state panels' own sentences carry no code at all (written plain by the builder)", () => {
  assert.doesNotMatch(RULE, PLANNING);
  assert.doesNotMatch(RULE, CODE);
  for (const s of PANEL_STATES) {
    const p = parseStatePanel(JSON.parse(readFileSync(join(PUB, s.toLowerCase(), "state_panel.json"), "utf8")));
    const shown = [p.data_mode.label, p.data_mode.rule, p.data_mode.counted, p.data_mode.confidence, p.ranges_note, p.zoning_note, p.laws_note, p.baseline.note,
      ...p.data_panel.flatMap((r) => [r.input, r.available, r.used, r.missing, r.filled, r.how]), ...p.laws.flatMap((l) => [l.law, l.status, l.effect_label, l.in_trend, l.reach])];
    for (const t of shown) if (t) { assert.doesNotMatch(t, CODE, `${s}: ${t}`); assert.doesNotMatch(t, PLANNING, `${s}: ${t}`); }
  }
});
// The built app (app/dist) is scanned by tests/app/build.test.ts right after it builds, with distPlanningHits below.

test("the built-app scan finds a planning reference in shown page text or data and ignores scripts", () => {
  assert.deepEqual(distPlanningHits([["a.html", '<p>Thin data (win plan N4) here</p><script>const N4=1</script>']]), ["a.html: Thin data (win plan N4) here"]);
  assert.deepEqual(distPlanningHits([["a.html", '<p>plain words only</p><script>const N4=1,W8=2</script>']]), []);
  assert.deepEqual(distPlanningHits([["b.json", '{"note":"Phase B lot ledger"}']]), ["b.json: Phase B lot ledger"]);
});
