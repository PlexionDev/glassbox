// "Test your bill text" after the second judging panel (lead's brief): the simulated funder's, House member's and
// senator's drafts. ADU fee prohibitions are fee changes, never bans; "shall not prohibit duplexes" and a population
// floor map to the levers the model has; a text whose settings equal HB 2186's computes its own figure; clauses not
// modelled give a partial figure labelled "Covers only the parts listed below" with every clause not counted under the
// number; the flow from the front page carries the bill, leads with the paste box and says nothing about pending bills.
// No network: the shipped lever file and fixture texts (tests/fixtures/bill_mapper/judge_*.txt, from the reports).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { ownResult } from "../../app/lib/ownScenario.ts";
import { ADU_FEE_WHY, PARTIAL_LABEL, REACH_BASE, figureGate, isRestriction, mapBill, partsOf } from "../../app/lib/billMapper.ts";
import { RESULT_LABELS } from "../../app/lib/resultLabels.ts";
import { watchHeading, type StateWatch } from "../../app/lib/billWatch.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const head = J(join(PUB, "pa", "levers.json")) as LeversFile & { block_files: string[] };
const F: LeversFile = joinLevers(head, head.block_files.map((p) => J(join(PUB, "pa", p)) as { blocks: LeversFile["blocks"] }));
const FIX = (n: string) => readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", n), "utf8");
const SRC = (p: string) => readFileSync(join(ROOT, p), "utf8");
const STATE = { kind: "state" as const, id: null };
const by = (m: ReturnType<typeof mapBill>) => Object.fromEntries(m.proposals.filter((p) => p.lever).map((p) => [p.lever, p.value]));

test("funder's four sections: the ADU fee clause is a fee change, not a ban; no contradiction; a partial figure", () => {
  const m = mapBill(FIX("judge_four_sections.txt"));
  // before: "a ban or a limit on ADUs", a contradiction, no figure
  assert.equal(m.notModelled.some((n) => /a ban or a limit/.test(n.why)), false);
  const fee = m.notModelled.find((n) => /Impact fees for accessory dwelling units are prohibited/.test(n.quote))!;
  assert.equal(fee.why, ADU_FEE_WHY);
  assert.match(fee.why, /fee change that makes ADUs easier to build, not a ban/);
  assert.equal(fee.conflicts, undefined);
  // the duplex clause maps to the missing-middle lever, limited to towns above 10,000 (that clause's part only)
  assert.deepEqual(by(m), { adu_per_lot: "1", by_right: "by_right", homes_per_lot: 2, reach_population: "10000" });
  const parts = partsOf(m, {});
  assert.deepEqual(parts, [{ base: "adu", user: { adu_per_lot: "1", by_right: "by_right" } }, { base: "middle", user: { homes_per_lot: 2, reach_population: "10000" } }]);
  const g = figureGate(m, {}, F);
  assert.deepEqual(g.contradictions, []);
  assert.ok(g.show, "a figure shows");
  assert.ok(g.partial, "labelled partial: the fee clause is not counted");
  // the ADU part has its own figure; the duplex part's combination has no stored run, so it is listed as not counted
  assert.ok(ownResult(F, parts[0]!, STATE, "Pennsylvania").figure);
  assert.equal(ownResult(F, parts[1]!, STATE, "Pennsylvania").kind, "none");
  assert.equal(isRestriction("Impact fees for accessory dwelling units are prohibited."), true, "the words alone read as a ban; the fee check runs first");
});

test("House member's ADU draft: the towns of 10,000 or more clause maps to the reach lever for every part; partial figure", () => {
  const m = mapBill(FIX("judge_adu_towns.txt"));
  const reach = m.proposals.find((p) => p.lever === "reach_population")!;
  assert.equal(reach.base, REACH_BASE, "an applicability section of its own limits every part");
  assert.equal(reach.value, "10000");
  assert.match(reach.quote, /population of 10,000 or more/);
  assert.deepEqual(partsOf(m, {}), [{ base: "adu", user: { adu_per_lot: "1", by_right: "by_right", owner_occupancy: "barred", reach_population: "10000" } }]);
  const g = figureGate(m, {}, F);
  assert.ok(g.show && g.partial);
  // the 800 square foot cap and the 60-day decision clock (no deemed approval) are listed as not counted
  assert.equal(m.notModelled.length, 2);
  assert.ok(m.notModelled.some((n) => /800 square feet/.test(n.quote)));
  assert.ok(m.notModelled.some((n) => /within 60 days/.test(n.quote)));
  const r = ownResult(F, partsOf(m, {})[0]!, STATE, "Pennsylvania");
  assert.equal(r.kind, "exact");
  assert.ok(r.figure);
  // only a floor reads: a ceiling, or a size the lever does not hold, is never set to a nearby setting
  assert.deepEqual(by(mapBill("Section 1. This act shall apply to municipalities with a population under 10,000.")), {});
  assert.equal(by(mapBill("Section 1. This act shall apply to municipalities with a population of 20,000 or more.")).reach_population, "20000");
  const odd = mapBill("Section 1. A municipality shall allow one accessory dwelling unit per lot on every lot with a single-family dwelling. Section 2. This act shall apply to municipalities with a population of at least 15,000.");
  assert.equal(by(odd).reach_population, "15000");
  assert.equal(figureGate(odd, {}, F).outOfRange[0]?.lever, "reach_population");
  assert.equal(figureGate(odd, {}, F).show, false);
  // a population clause alone changes nothing: no figure
  assert.equal(figureGate(mapBill("Section 1. This act shall apply to municipalities with a population of 10,000 or more."), {}, F).show, false);
});

test("a draft whose settings equal HB 2186's computes its own figure from its own parse (no refusal)", () => {
  const m = mapBill(FIX("judge_adu_hb2186_levers.txt"));
  const g = figureGate(m, {}, F);
  assert.ok(g.show, "before: refused with 'No figure is shown here'");
  assert.equal(g.partial, false);
  const parts = partsOf(m, {});
  assert.deepEqual(parts, [{ base: "adu", user: { adu_per_lot: "1", by_right: "by_right", owner_occupancy: "barred" } }]);
  const r = ownResult(F, parts[0]!, STATE, "Pennsylvania");
  assert.ok(r.figure, "the figure is read from the lever grid at the text's own settings");
  const up = SRC("app/src/components/BillUpload.tsx");
  assert.doesNotMatch(up, /No figure is shown here: a stored bill's figure never stands in for pasted text/);
  assert.match(up, /howOverride=\{pub \? undefined : r\.kind === "official" \? "A stored full model run at the settings read from this text\." : r\.kind === "exact" \? "A stored full model run at exactly the settings read from this text/);
});

test("duplex, triplex or fourplex by right: the missing-middle levers; 'shall not prohibit duplexes' allows", () => {
  assert.deepEqual(by(mapBill(FIX("judge_plexes.txt"))), { homes_per_lot: 4, max_stories: "3", parking_per_home: "1" });
  assert.deepEqual(by(mapBill("Section 1. A municipality shall not prohibit duplexes on any lot zoned for single-family residential use.")), { homes_per_lot: 2 });
  assert.deepEqual(by(mapBill("Section 1. A municipality must not exclude a triplex from any lot zoned for a single-family dwelling.")), { homes_per_lot: 3 });
  // a real ban still never widens
  assert.deepEqual(by(mapBill("Section 1. A municipality shall prohibit duplexes on any lot zoned for single-family residential use.")), {});
});

test("the result view: a partial figure carries the label and the clauses not counted directly under the number; only ADUs lead", () => {
  const up = SRC("app/src/components/BillUpload.tsx");
  const view = up.slice(up.indexOf("{results.length > 0 && ("), up.indexOf("/** The paste box and file loader"));
  // order inside each part: the plain label, then the partial label, then the number, then the not-counted list
  const iLabel = view.indexOf("data-result-label"), iPartial = view.indexOf("data-partial-label"), iBox = view.indexOf("<ResultBox"), iCov = view.indexOf("data-coverage");
  assert.ok(iLabel > 0 && iLabel < iPartial && iPartial < iBox && iBox < iCov, "label, partial label, number, then what is not counted");
  assert.match(view, /data-not-counted-clause=/);
  assert.match(view, /data-not-counted-part=/);
  assert.match(view, /\{PARTIAL_LABEL\}|PARTIAL_LABEL :/);
  assert.equal(PARTIAL_LABEL, "Covers only the parts listed below");
  // only an ADU part takes the lead role; the scenario parts say so and carry Paul's labels word for word
  assert.match(view, /data-part-role=\{lead \? "lead" : p\.base === "lots" \? "lines" : "scenario"\}/);
  assert.match(up, /DEMOTED_BASE: Record<string, Demoted> = \{ middle: "missing_middle", fees: "fees", parking: "parking", tod: "tod" \}/);
  assert.match(up, /if \(base === "adu"\) return aduLikelyHigh\(adu\);/);
  assert.ok(RESULT_LABELS.missing_middle.startsWith("Tests show the model runs high"));
  // the strict no-figure line is gone; out of range and contradiction lines stay
  assert.doesNotMatch(up, /NOT_MODELLED_LINE|data-no-figure-why="not-modelled"/);
  assert.match(up, /data-no-figure-why="out-of-range"/);
  assert.match(up, /data-no-figure-why="conflict"/);
});

test("the flow: the chosen bill is carried, the paste box leads the page, no 'pending' line, phone-safe copy", () => {
  const fd = SRC("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /paUploadHref\(BASE, sel === "PA" \? choice\?\.id : null\)/);
  assert.doesNotMatch(fd, /card on the right/i);
  const up = SRC("app/src/components/BillUpload.tsx");
  assert.match(up, /&policy=\$\{encodeURIComponent\(bill\)\}/);
  const ws = SRC("app/src/components/workspace/Workspace.tsx");
  // the paste box leads: in upload mode the section renders above the answer card, the bill-text part first
  assert.match(ws, /const uploadMode = \(uploadOpen \|\| testBill\) && st === "PA";/);
  assert.match(ws, /\{uploadMode && ownSection\}\s*<section className=\{`ws-card ws-answer /);
  assert.match(ws, /\{!uploadMode && ownSection\}/);
  assert.match(ws, /\{!uploadMode && buildOwn\}\s*<details className="ws-own-part" id="ws-upload"/);
  // the bill watch's line never reads as a verdict on the user's bill
  const w = { name: "Pennsylvania", session: "2025 to 2026 session", checked: "2026-12-01", verdict: "read", new_bills: [] } as unknown as StateWatch;
  const line = watchHeading(w);
  assert.doesNotMatch(line, /pending|waiting/i);
  assert.match(line, /the bill watch found no new housing bill for Glassbox to read/);
});
