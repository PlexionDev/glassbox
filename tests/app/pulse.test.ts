// Market pulse panel data (track B, D-193): context-only label, no masked state, every reading dated and attributed.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const ROOT = join(import.meta.dirname, "..", "..");
const doc = JSON.parse(readFileSync(join(ROOT, "app", "public", "pulse", "pulse.json"), "utf8"));
// pulse.json was built while the rule held (D-157): it excludes the four states, lifted since (D-284)
const noi = JSON.parse(readFileSync(join(ROOT, "validation", "no_inspection.json"), "utf8"));
const masked = (noi.states.length ? noi.states : noi.lifted.states_lifted) as { fips: string; abbr: string }[];

test("the panel is labelled context only and no source is used in the forecast", () => {
  assert.equal(doc.label, "Context only — not used in the forecast");
  for (const s of Object.values(doc.sources) as { used_in_forecast: boolean; attribution: string; vintage: string; manifest_sha256: string }[]) {
    assert.equal(s.used_in_forecast, false);
    assert.ok(s.attribution && s.vintage && /^[0-9a-f]{64}$/.test(s.manifest_sha256));
  }
});

test("masked states (D-157) never appear, as states or in metro names", () => {
  const fips = new Set(masked.map((s) => s.fips)), abbr = masked.map((s) => s.abbr);
  for (const s of doc.states) assert.ok(!fips.has(s.fips) && !abbr.includes(s.abbr), s.name);
  for (const m of doc.metros) assert.ok(!abbr.some((a) => new RegExp(`\\b${a}\\b`).test(m.name.split(",").at(-1) ?? "")), m.name);
  assert.deepEqual([...doc.masked_states_excluded].sort(), abbr.sort());
});

test("every reading has a data date and a known source", () => {
  const all = [doc.national, ...doc.states.map((s: { readings: object }) => s.readings), ...doc.metros.map((m: { readings: object }) => m.readings)];
  for (const rs of all) for (const r of Object.values(rs) as { date: string; source: string }[]) {
    assert.ok(r.date, "date");
    assert.ok(r.source in doc.sources, r.source);
  }
});

test("district-to-metro map (market context tab): app states only, never masked, every metro has readings", () => {
  const fips = new Set(masked.map((s) => s.fips));
  const codes = new Set(doc.metros.map((m: { cbsa: string }) => m.cbsa));
  const states = Object.keys(doc.district_metros.by_state);
  assert.ok(states.length > 0 && states.every((s) => !fips.has(s) && doc.states.some((x: { fips: string }) => x.fips === s)));
  for (const s of states) for (const ch of Object.values(doc.district_metros.by_state[s]) as Record<string, string>[]) {
    for (const c of Object.values(ch)) assert.ok(codes.has(c), c);
  }
});

test("no standalone market pulse page: the readings live in the state and district views only", () => {
  const shell = readFileSync(join(ROOT, "app", "src", "components", "Shell.tsx"), "utf8");
  const vite = readFileSync(join(ROOT, "app", "vite.config.ts"), "utf8");
  assert.ok(!/pulse/.test(shell) && !/pulse\/index\.html/.test(vite));
  for (const f of ["GuidedAnswer.tsx", "DistrictMap.tsx"]) assert.match(readFileSync(join(ROOT, "app", "src", "components", f), "utf8"), /label: "Market context"/);
});
