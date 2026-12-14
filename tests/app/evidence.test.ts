// D-532: the evidence tables on the Methods and evidence page, the test record page and each bill's checkable page.
// The bundle is pipeline/evidence_tables.py's output (its Python test checks it is current and copied from the records);
// here: the one-page bill checks cover exactly the stored bills, lead with Paul's labels, use the site's range words,
// and nothing written into these pages carries a figure-free rule break (a code, a dash or a banned word).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parse } from "yaml";
import { BILLS, FAMILY_OF, NEXT_STEPS, figureSentence, parseEvidence, trackRecord, trackSentence } from "../../app/lib/evidence.ts";
import { parseAnswers } from "../../app/lib/answers.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { plainCodes } from "../../app/lib/plain.ts";


const ROOT = join(import.meta.dirname, "..", "..");
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as unknown;
const ev = parseEvidence(J("app/public/bundles/evidence.json"));
const pa = parseAnswers(J("app/public/bundles/pa/answers.json"));
const RULES = parse(readFileSync(join(ROOT, "tools/rules/config.yaml"), "utf8")) as { banned_copy_patterns: string[] };
const BANNED = RULES.banned_copy_patterns.map((p) => new RegExp(p, "i"));
const CODE = /\b[DE]-\d{2,4}[a-z]?\b/;
const plain = (where: string, s: string) => {
  assert.doesNotMatch(s, /[–—]/, `${where}: dash in ${s}`);
  assert.doesNotMatch(s, CODE, `${where}: code in ${s}`);
  for (const rx of BANNED) assert.doesNotMatch(s, rx, `${where}: banned word in ${s}`);
};

test("one checkable page per stored bill, no more and no fewer", () => {
  assert.deepEqual(BILLS.map((b) => b.id), pa.choices.filter((c) => c.kind === "bill").map((c) => c.id));
  for (const b of BILLS) assert.equal(b.label, pa.choices.find((c) => c.id === b.id)!.label);
});

test("each bill page leads with its label and uses the range words, never an 80% range", () => {
  for (const b of BILLS) {
    const c = pa.choices.find((x) => x.id === b.id)!;
    const label = plainCodes((c.headline_caution ?? c.read_first) ?? "");
    if (c.mechanism === "adu") assert.match(label, /^Likely high/, b.id);
    if (c.mechanism === "missing_middle") assert.match(label, /Treat the figure as an upper end; the real effect is likely lower\./, b.id);
    if (c.mechanism === "parking") assert.match(label, /no past reform to test against/i, b.id);
    assert.match(c.description, /died at the end of the 2025 to 2026 session; analyzed as a proposal|Senate ADU bill|Rothman/, b.id);
    const s = figureSentence(c)!;
    assert.ok(s.includes(RANGE_CHANCE), s);
    assert.doesNotMatch(s, /80%/);
    plain(b.id, s);
    plain(b.id, trackSentence(ev, c.mechanism));
  }
});

test("the track record of a kind of reform is every scored case of that kind", () => {
  for (const [mech, fam] of Object.entries(FAMILY_OF)) {
    const t = trackRecord(ev, mech);
    assert.deepEqual(t.rows.map((r) => r.case), ev.calibration.rows.filter((r) => r.family === fam).map((r) => r.case));
    if (t.rows.length) assert.equal(t.group!.cases, t.rows.length);
  }
  assert.ok(trackRecord(ev, "adu").rows.length >= 5);
});

test("the evidence pages carry no code, dash or banned word in their own copy or the bundle's text", () => {
  for (const f of ["app/src/components/Methods.tsx", "app/src/components/BillCheck.tsx", "app/src/components/EvidenceTables.tsx", "app/lib/evidence.ts"]) {
    const src = readFileSync(join(ROOT, f), "utf8").replace(/\/\*\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    plain(f, src.replace(/D-532/g, ""));
  }
  for (const s of NEXT_STEPS) { plain("next steps", s); assert.doesNotMatch(s, /\d/, "next steps carry no figures"); }
  const walk = (x: unknown, w: string): void => {
    if (typeof x === "string") { if (!/^(validation|assumptions|app|docs|https?:)/.test(x) && !/^D-\d+$/.test(x)) plain(w, plainCodes(x)); }
    else if (Array.isArray(x)) x.forEach((v, i) => walk(v, `${w}/${i}`));
    else if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) if (!["source", "source_file", "sources", "link", "published_link", "title", "decision", "file", "study_id"].includes(k)) walk(v, `${w}/${k}`);
  };
  walk(ev, "evidence");
});

test("the measured-effects table shows the shipped central values, unchanged, and says when one is a raw rate", () => {
  const mm = ev.effects.levers.find((l) => l.id === "missing_middle")!;
  assert.equal(mm.central_is_raw_post_reform_rate, true);
  assert.match(mm.central_plain, /not a measured effect/);
  const tr = ev.effects.levers.find((l) => l.id === "transit")!;
  assert.match(tr.central_plain, /The one direct US study of a transit-area upzoning, in Chicago, found no effect/);
});
