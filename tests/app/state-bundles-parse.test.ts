// D-550 follow-up: every shipped fiscal bundle and "already in the baseline" bundle goes through the same parser and view
// functions the state page's panels use (app/lib/fiscal.ts, app/lib/baselineLaws.ts) without throwing. The live check
// found /states/?state=CO blank: a flat income tax is stored as one open bracket [[null, rate]], and the words for the
// formulas list read the bracket below it, which does not exist (eight states).
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { closureRows, fiscalView, isMiddle, marketValueSchool, paramValue, parseFiscal, scenarioFor, signRows, signSentence } from "../../app/lib/fiscal.ts";
import { parseBaselineLaws } from "../../app/lib/baselineLaws.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as { states: { abbr: string; name: string }[] };
const POLICIES = ["current", "adu", "middle", "parking", "tod", "fees"];

test("every shipped fiscal bundle renders through the panel's functions: each policy, the sign table and every parameter", () => {
  let n = 0;
  for (const s of cfg.states) {
    const f = join(PUB, s.abbr.toLowerCase(), "fiscal.json");
    if (!existsSync(f)) continue;
    const b = parseFiscal(JSON.parse(readFileSync(f, "utf8")));
    for (const id of POLICIES) {
      if (!scenarioFor(b, id)) continue;
      const v = fiscalView(b, id, { kind: "state", id: null }, s.name);
      if (v.ok) { signSentence(signRows(v)); marketValueSchool(b, v); isMiddle(b, v.scenario); }
    }
    closureRows(b);
    for (const p of b.parameters ?? []) assert.doesNotMatch(paramValue(p), /undefined|NaN/, `${s.abbr} ${p.id}`);
    n++;
  }
  assert.ok(n >= 50, `fiscal bundles checked: ${n}`);
});

test("a flat income tax reads as one rate on all taxable income", () => {
  const b = parseFiscal(JSON.parse(readFileSync(join(PUB, "co", "fiscal.json"), "utf8")));
  const tax = (b.parameters ?? []).find((p) => (p.value as { brackets?: unknown } | undefined)?.brackets);
  assert.ok(tax, "Colorado has an income tax parameter with brackets");
  assert.match(paramValue(tax!), /^single filers: 4\.4% on all taxable income;/);
});

test("every shipped baseline laws bundle parses, and each benchmark's differences are a list", () => {
  let n = 0;
  for (const s of cfg.states) {
    const f = join(PUB, s.abbr.toLowerCase(), "baseline_laws.json");
    if (!existsSync(f)) continue;
    const b = parseBaselineLaws(JSON.parse(readFileSync(f, "utf8")));
    for (const [k, r] of Object.entries(b.benchmarks)) assert.ok(Array.isArray(r.differs), `${s.abbr} ${k}`);
    n++;
  }
  assert.ok(n > 20, `baseline laws bundles checked: ${n}`);
});
