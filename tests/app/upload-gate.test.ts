// Upload lane (Paul's ruling): in Pennsylvania a pasted bill shows no figure while any setting lies outside what the
// lever or the stored grid holds, or two clauses set one lever differently; a clean bill's figure is unchanged. Lead's
// design (judging panel, round 2): clauses not modelled no longer block the figure; it shows for the clauses read,
// labelled "Covers only the parts listed below", with each clause not counted listed under it. Other states show the Pennsylvania-only line with a link, and never a figure. No network: the
// shipped lever file (app/public/bundles/pa) and fixture texts written for these tests (tests/fixtures/bill_mapper).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { ownResult } from "../../app/lib/ownScenario.ts";
import {
  ADJUSTED_LABEL, ADU_FEE_WHY, AUTO_LABEL, CONTRADICTION_LINE, NOT_COUNTED_HEAD, OUT_OF_RANGE_LINE, PARTIAL_LABEL, REACH_BASE, figureAllowed, figureGate, leverHolds, mapBill, mappedLabel, partsOf, rangeText, sameLabel, sameNote, sameStored,
} from "../../app/lib/billMapper.ts";
import { parse } from "yaml";
import { billNumbersIn, matchStoredBill, normalizeBillText, outcomeLine, sameBillLine, sha256Hex, type BillTextsFile } from "../../app/lib/billText.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const head = J(join(PUB, "pa", "levers.json")) as LeversFile & { block_files: string[] };
const F: LeversFile = joinLevers(head, head.block_files.map((p) => J(join(PUB, "pa", p)) as { blocks: LeversFile["blocks"] }));
const FIX = (n: string) => readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", n), "utf8");
const CLEAN = FIX("clean_test_bill.txt");
const STATE = { kind: "state" as const, id: null };
const SRC = (...p: string[]) => readFileSync(join(ROOT, "app", "src", "components", ...p), "utf8");
const cfg = parse(readFileSync(join(ROOT, "tools", "rules", "config.yaml"), "utf8")) as { banned_copy_patterns: string[]; banned_copy_case_sensitive: string[] };
const BANNED = [...cfg.banned_copy_patterns.map((p) => new RegExp(p, "i")), ...cfg.banned_copy_case_sensitive.map((p) => new RegExp(p))];
function clean(s: string) {
  assert.doesNotMatch(s, /\b[DER]-\d{2,4}[a-z]?\b/, s);
  assert.doesNotMatch(s, /[–—]/, s);
  for (const b of BANNED) assert.doesNotMatch(s, b, s);
}

test("upload gate: a clean bill still shows its figure, the same parts and results as before the gate", () => {
  const m = mapBill(CLEAN);
  assert.equal(m.notModelledTotal, 0);
  const g = figureGate(m, {}, F);
  assert.ok(g.show, "a clean bill shows its figure");
  assert.deepEqual(g.outOfRange, []);
  assert.deepEqual(g.contradictions, []);
  assert.ok(figureAllowed(F, g, false));
  // the parts are what the written rules always gave for this text, and each reads a stored figure
  assert.deepEqual(partsOf(m, {}), [
    { base: "middle", user: { homes_per_lot: 4, max_stories: "3" } },
    { base: "parking", user: { parking_per_home: "1" } },
    { base: "fees", user: { fee_cut: 0.4 } },
  ]);
  const fee = ownResult(F, partsOf(m, {}).find((p) => p.base === "fees")!, STATE, "Pennsylvania");
  assert.equal(fee.kind, "exact");
  assert.ok(fee.figure);
});

test("upload gate: a clause not modelled gives a partial figure for the clauses read, labelled, the same parts as the clean bill", () => {
  const m = mapBill(`${CLEAN}\nSection 5. The municipality shall report the number of permits issued each year to the department.`);
  assert.equal(m.notModelledTotal, 1);
  const g = figureGate(m, {}, F);
  assert.equal(g.show, true);
  assert.equal(g.partial, true);
  assert.equal(g.notModelled, 1);
  assert.ok(figureAllowed(F, g, false));
  // the figure is the clean bill's parts: the clause not modelled adds nothing and takes nothing away
  assert.deepEqual(partsOf(m, {}), partsOf(mapBill(CLEAN), {}));
  assert.equal(figureGate(mapBill(CLEAN), {}, F).partial, false);
  // with every setting dropped there is nothing to show
  const all = Object.fromEntries(m.proposals.map((p) => [p.id, false as const]));
  assert.equal(figureGate(m, all, F).show, false);
  assert.equal(PARTIAL_LABEL, "Covers only the parts listed below");
  clean(PARTIAL_LABEL); clean(NOT_COUNTED_HEAD);
  // the earlier fixtures with unmatched clauses now give partial figures
  for (const n of ["adu_test_bill.txt", "middle_test_bill.txt"]) { const x = figureGate(mapBill(FIX(n)), {}, F); assert.ok(x.show && x.partial, n); }
});

test("upload gate: an out-of-range value is flagged beside its lever with the quote and the range, never clamped, and no figure shows", () => {
  const m = mapBill("Section 1. Accessory dwelling units. A municipality shall allow one accessory dwelling unit per lot on every lot with a single-family dwelling. Section 2. A municipality may not require accessory dwelling units of at least 1,500 square feet.");
  const p = m.proposals.find((x) => x.lever === "adu_min_size")!;
  assert.equal(p.value, 1500, "kept as read");
  assert.equal(p.said, "1,500 square feet");
  const g = figureGate(m, {}, F);
  assert.equal(g.show, false);
  assert.equal(g.outOfRange.length, 1);
  const flag = g.outOfRange[0]!;
  assert.equal(flag.lever, "adu_min_size");
  assert.equal(flag.quote, p.quote);
  assert.match(flag.range, /^400 sq ft to 1000 sq ft$/);
  assert.equal(flag.said, "1,500 square feet");
  // never clamped into a setting
  assert.equal(partsOf(m, {})[0]!.user.adu_min_size, undefined);
  // a setting the user types outside the range is flagged as theirs; back inside the range, the figure may show
  const one = m.proposals.find((x) => x.lever === "adu_per_lot")!;
  const byYou = figureGate(m, { [p.id]: 50, [one.id]: "1" }, F);
  assert.equal(byYou.outOfRange[0]!.byYou, true);
  assert.equal(byYou.show, false);
  assert.equal(figureGate(m, { [p.id]: 800 }, F).show, true);
  assert.equal(mappedLabel({ [p.id]: 800 }), ADJUSTED_LABEL);
  // a choice lever: a lot size the lever has no setting for
  const lot = mapBill("Section 1. A municipality may not require a minimum lot size of more than 7,500 square feet.");
  const lg = figureGate(lot, {}, F);
  assert.equal(lg.outOfRange[0]?.lever, "min_lot_size");
  assert.match(lg.outOfRange[0]!.range, /^one of: No cap \(current law\), 3,000 sq ft, 5,000 sq ft or 10,000 sq ft$/);
  assert.equal(lg.show, false);
  // a slider's stored grid narrows the range: a value inside the control but past the last stored run is out of range
  assert.ok(leverHolds("fee_cut", 0.4, F));
  assert.equal(leverHolds("fee_cut", 1.2, F), false);
  for (const s of [OUT_OF_RANGE_LINE, rangeText("adu_min_size", F), rangeText("min_lot_size", F), rangeText("setbacks", F)]) clean(s);
});

test("upload gate: two clauses with different lot sizes are a contradiction; no figure until the user picks one", () => {
  const m = mapBill("Section 1. A municipality may not require a minimum lot size of more than 5,000 square feet. Section 2. A municipality may not require a minimum lot size of more than 10,000 square feet.");
  assert.equal(m.notModelledTotal, 0);
  const g = figureGate(m, {}, F);
  assert.equal(g.show, false);
  assert.equal(g.contradictions.length, 1);
  const c = g.contradictions[0]!;
  assert.equal(c.lever, "min_lot_size");
  assert.equal(c.sides.length, 2);
  assert.deepEqual(c.sides.map((s) => s.setting), ["5,000 sq ft", "10,000 sq ft"]);
  for (const s of c.sides) assert.ok(m.proposals.some((p) => p.quote === s.quote));
  // picking one drops the other: the figure shows and the label says the user adjusted it
  const pick = { [c.sides[1]!.id]: false as const };
  const after = figureGate(m, pick, F);
  assert.equal(after.show, true);
  assert.equal(mappedLabel({}), AUTO_LABEL);
  assert.equal(mappedLabel(pick), ADJUSTED_LABEL);
  assert.deepEqual(partsOf(m, pick), [{ base: "lots", user: { min_lot_size: "5000" } }]);
  // parking required for each home and no parking minimum, for the same use
  const park = mapBill("Section 1. A municipality may not require more than one parking space per dwelling unit. Section 2. A municipality may not require minimum off-street parking for any dwelling.");
  const pg = figureGate(park, {}, F);
  assert.equal(pg.contradictions[0]?.lever, "parking_per_home");
  assert.equal(pg.show, false);
  clean(CONTRADICTION_LINE);
  // homes per lot is not a contradiction: duplexes and fourplexes together allow four homes
  const homes = mapBill("Section 1. A duplex shall be a permitted use on any lot zoned for a single-family dwelling. Section 2. A quadplex shall be a permitted use on any lot zoned for a single-family dwelling.");
  assert.deepEqual(figureGate(homes, {}, F).contradictions, []);
});

test("other states: the Pennsylvania-only line with a link, the clause-only reading, and never a figure", () => {
  const up = SRC("BillUpload.tsx");
  assert.ok(up.includes('export const PA_ONLY_LINE = "Testing your own bill is available for Pennsylvania, our full-depth state.";'));
  assert.ok(up.includes('export const CLAUSES_ONLY_NOTE = "Results need Pennsylvania\'s full lever set, which this state does not have yet.";'));
  assert.match(up, /paUploadHref = [^\n]*`\$\{base\}workspace\/\?state=PA\$\{bill \? `&policy=\$\{encodeURIComponent\(bill\)\}` : ""\}&upload=1`/);
  // the clause-only reading passes no lever file and the clause-only flag, so no result box can render
  const reading = up.slice(up.indexOf("export function ClauseReading"));
  assert.match(reading, /<MappedBillView f=\{null\}.*clausesOnly \/>/);
  assert.doesNotMatch(reading, /ResultBox|ownResult|FigureLine/);
  const avail = up.slice(up.indexOf("export function UploadAvailability"), up.indexOf("export function ClauseReading"));
  assert.doesNotMatch(avail, /ResultBox|ownResult|FigureLine|figure=/);
  // the gate: even a clean bill renders no figure without Pennsylvania's lever file or in a clause-only reading
  const g = figureGate(mapBill(CLEAN), {}, null);
  assert.equal(figureAllowed(null, g, true), false);
  assert.equal(figureAllowed(F, figureGate(mapBill(CLEAN), {}, F), true), false);
  // the workspace: the upload with figures only in Pennsylvania; elsewhere the line and the clause-only reading
  const ws = SRC("workspace", "Workspace.tsx");
  const other = ws.slice(ws.indexOf('{st !== "PA" && ('), ws.indexOf('<section className="ws-card ws-res"'));
  assert.match(other, /<UploadAvailability /);
  assert.match(other, /<ClauseReading /);
  assert.doesNotMatch(other, /BillUpload|ResultBox|OwnScenario|ScenarioStack/);
  assert.match(ws, /const ownSection = st === "PA" \? \(\s*<section className=\{`ws-card ws-own[^`]*`\} id="ws-own"/);
  // Combine bills takes a pasted bill's parts only when its figure may show
  assert.match(ws, /mapped=\{partsForFigure\(mapped, lv\)\}/);
});

// ---------------------------------------------------------------- follow-up: a simulated House member's four texts
const by = (m: ReturnType<typeof mapBill>) => Object.fromEntries(m.proposals.filter((p) => p.lever).map((p) => [p.lever, p.value]));
const whyOf = (m: ReturnType<typeof mapBill>, re: RegExp) => m.notModelled.find((n) => re.test(n.quote));

test("judge texts (round 1): each misreading is fixed; out of range, contradiction and no lever still show no figure", () => {
  // the realistic ADU draft: four clauses the model cannot run; no figure (before: HB 2186's stored run, unlabelled)
  const adu = mapBill(FIX("judge_adu.txt"));
  // bill reader lane: "(b) may be attached to, detached from, or located within the principal dwelling" now reads the kinds of ADU lever
  // reader lane 2: the by-right grant is counted under the by-right setting (what every ADU run models)
  assert.deepEqual(by(adu), { adu_per_lot: "1", by_right: "by_right", adu_types: "all", owner_occupancy: "barred", adu_clock: "30_days" });
  const ag = figureGate(adu, {}, F);
  assert.equal(ag.show, false);
  assert.deepEqual(ag.outOfRange.map((o) => o.lever), ["adu_clock"]);
  assert.ok(whyOf(adu, /gross floor area/), "the size floor is not modelled");
  // the contradictory bill: the two-space requirement is a requirement, the ban is a ban; both contradict what is allowed
  const con = mapBill(FIX("judge_contradict.txt"));
  assert.deepEqual(by(con), { adu_per_lot: "1", by_right: "by_right" });
  assert.match(whyOf(con, /may require two off-street parking/)!.why, /parking requirement/);
  assert.match(whyOf(con, /shall be prohibited/)!.why, /a ban or a limit on ADUs/);
  const cg = figureGate(con, {}, F);
  assert.equal(cg.show, false);
  assert.deepEqual(cg.contradictions.map((c) => [c.lever, c.pickable]), [["adu_parking", false], ["adu", false]]);
  assert.ok(cg.contradictions[1]!.sides.some((s) => /shall permit one accessory/.test(s.quote)));
  // dropping every setting never lifts a ban against nothing: still no figure (the ban is not modelled)
  assert.equal(figureGate(con, Object.fromEntries(con.proposals.map((p) => [p.id, false as const])), F).show, false);
  // the mixed bill: the fee cut is read, the transit-area parking clause and the rent cap are not modelled
  const mix = mapBill(FIX("judge_mixed.txt"));
  assert.deepEqual(by(mix), { homes_per_lot: 4, max_stories: "3", fee_cut: 0.5 });
  assert.match(whyOf(mix, /minimum off-street parking/)!.why, /one area/);
  assert.ok(whyOf(mix, /rent increases/));
  // partial now: the clauses read give a figure, the two clauses not modelled are listed under it
  const mg = figureGate(mix, {}, F);
  assert.ok(mg.show && mg.partial);
  // the off-topic bill: no lever, no figure
  const off = mapBill(FIX("judge_offtopic.txt"));
  assert.deepEqual(off.proposals.filter((p) => p.lever), []);
  assert.equal(figureGate(off, {}, F).show, false);
  for (const m of [adu, con, mix, off]) for (const n of m.notModelled) clean(n.why);
});

test("parking: requirement against repeal, never guessed", () => {
  const one = (t: string) => mapBill(`Section 1. ${t}`);
  assert.deepEqual(by(one("A municipality may not require minimum off-street parking for any dwelling.")), { parking_per_home: "0" });
  assert.deepEqual(by(one("A municipality may not require more than one parking space per dwelling unit.")), { parking_per_home: "1" });
  for (const t of ["A municipality shall require at least two off-street parking spaces for each dwelling unit.",
    "Each dwelling unit shall have no fewer than two parking spaces.",
    "A municipality may not require fewer than two parking spaces per dwelling unit.",
    "Off-street parking is required for every new dwelling unit."]) {
    const m = one(t);
    assert.deepEqual(by(m), {}, t);
    assert.match(m.notModelled[0]!.why, /parking requirement/, t);
  }
  // an ADU parking requirement is never "no change needed"
  const adu = one("A municipality may require two off-street parking spaces for each accessory dwelling unit.");
  assert.equal(adu.proposals.some((p) => p.rule === "adu_parking"), false);
  assert.equal(adu.notModelled.length, 1);
  // a parking clause the rules cannot classify is not modelled, even without an operative word
  const vague = one("Parking for accessory dwelling units is addressed in the regulations of the department.");
  assert.equal(vague.notModelled.length, 1);
});

test("bans and limits never map to a lever that widens what is allowed", () => {
  for (const t of ["A municipality shall not permit accessory dwelling units on any lot.", "Accessory dwelling units are prohibited.",
    "A municipality may not allow a duplex on a lot zoned for a single-family dwelling.", "A triplex is not a permitted use in a single-family district."]) {
    const m = mapBill(`Section 1. ${t}`);
    assert.deepEqual(by(m), {}, t);
    assert.match(m.notModelled[0]!.why, /a ban or a limit/, t);
  }
  // "may not prohibit" allows: it still maps
  assert.deepEqual(by(mapBill("Section 1. A municipality may not prohibit a duplex on a lot zoned for a single-family dwelling.")), { homes_per_lot: 2 });
});

test("fees: plain cut phrasings read into the fee lever; waivers and caps handled; out of range flagged", () => {
  const f = (t: string) => by(mapBill(`Section 1. ${t}`)).fee_cut;
  assert.equal(f("Cut fees by 50 percent for new dwelling units."), 0.5);
  assert.equal(f("A municipality shall reduce impact fees on new homes by 25%."), 0.25);
  assert.equal(f("Impact fees for such buildings shall be reduced by 40 percent."), 0.4);
  assert.equal(f("A municipality shall reduce its permit fees by half."), 0.5);
  assert.equal(f("A municipality shall reduce its impact fees by fifty percent."), 0.5);
  assert.equal(f("A municipality shall waive all impact fees on new dwelling units."), 1);
  assert.equal(f("Impact fees on new dwelling units are prohibited."), 1);
  // a waiver for ADUs alone is a fee change for ADUs: read, never a ban, and not counted (the fee lever is for every new home)
  for (const t of ["A municipality shall waive all impact fees for accessory dwelling units.", "Impact fees for accessory dwelling units are prohibited.",
    "A municipality may not charge an impact fee for an accessory dwelling unit."]) {
    const m = mapBill(`Section 1. ${t}`);
    assert.deepEqual(by(m), {}, t);
    assert.equal(m.notModelled[0]!.why, ADU_FEE_WHY, t);
    assert.equal(m.notModelled[0]!.conflicts, undefined, t);
  }
  clean(ADU_FEE_WHY);
  // a 5 percent cut lies under the lowest stored run: flagged, never clamped
  const small = mapBill("Section 1. A municipality shall reduce its impact fees by 5 percent.");
  assert.equal(by(small).fee_cut, 0.05);
  assert.equal(figureGate(small, {}, F).outOfRange[0]?.lever, "fee_cut");
  const cap = mapBill("Section 1. Impact fees on a new dwelling unit may not exceed $2,000.");
  assert.deepEqual(by(cap), {});
  assert.match(cap.notModelled[0]!.why, /dollar cap/);
});

test("a mapping equal to a stored bill's settings says so", () => {
  assert.equal(sameStored({ base: "adu", user: { adu_per_lot: "1" } }), "HB 2186");
  assert.equal(sameLabel("HB 2186"), "same settings as HB 2186");
  assert.equal(sameStored({ base: "fees", user: { fee_cut: 0.5 } }), "the contest's fee benchmark");
  assert.equal(sameStored({ base: "fees", user: { fee_cut: 0.4 } }), null);
  // the previous fixtures keep their mappings
  // (reader lane 2: the 4-foot setback cap is read as the reviewed encodings read it, not counted)
  assert.deepEqual(by(mapBill(FIX("adu_test_bill.txt"))), { adu_per_lot: "1", owner_occupancy: "barred", adu_clock: "on" });
  assert.deepEqual(by(mapBill(FIX("middle_test_bill.txt"))), { homes_per_lot: 4, parking_per_home: "1", max_stories: "3", fee_cut: 0.4 });
  assert.ok(figureGate(mapBill(CLEAN), {}, F).show);
  // the workspace keeps the upload open when the text is cleared; a refused PDF says what to do instead
  assert.match(SRC("workspace", "Workspace.tsx"), /id="ws-upload" open=\{uploadShown \|\| !!mapped\} onToggle=/);
  assert.match(SRC("BillUpload.tsx"), /PDF files cannot be read here, so this file was not loaded\. Open the bill's PDF, select all of its text, copy it, and paste it into the Bill text box above\./);
});

test("Paul's ruling: pasted text computes its own figure from its own reading, even when its settings equal a stored bill's", () => {
  // settings that coincide with HB 2186's: the figure is computed from this text's parts, and the note says they are the same
  const one = mapBill("Section 1. A municipality shall allow one accessory dwelling unit per lot on every lot with a single-family dwelling.");
  const g = figureGate(one, {}, F);
  assert.deepEqual(g.sameAs, ["HB 2186"]);
  assert.equal(g.show, true);
  assert.ok(figureAllowed(F, g, false));
  assert.deepEqual(partsOf(one, {}), [{ base: "adu", user: { adu_per_lot: "1" } }]);
  assert.ok(ownResult(F, partsOf(one, {})[0]!, STATE, "Pennsylvania").figure, "a figure from the text's own settings");
  // D-550 follow-up (coordinator): the figure shown for those settings is the bill's own published figure, the same as its answer card
  assert.match(sameNote("HB 2186"), /^The settings read from this text are the same as HB 2186's as encoded, so the figure shown is HB 2186's own published figure, the same as its answer card\.$/);
  clean(sameNote("HB 2186")); clean(sameNote("the contest's fee benchmark"));
  // a fee cut equal to the contest's benchmark: its own figure too
  const fee = figureGate(mapBill("Section 1. A municipality shall reduce its impact fees by 50 percent."), {}, F);
  assert.deepEqual(fee.sameAs, ["the contest's fee benchmark"]);
  assert.ok(fee.show);
  // the four round-1 judge texts: out of range, contradiction and no lever still show no figure; the mixed bill is partial
  const expect: Record<string, { sameAs: string[]; ban: boolean; show: boolean }> = {
    judge_adu: { sameAs: ["HB 2186"], ban: false, show: false }, judge_contradict: { sameAs: ["HB 2186"], ban: true, show: false },
    judge_mixed: { sameAs: ["the contest's fee benchmark"], ban: false, show: true }, judge_offtopic: { sameAs: [], ban: false, show: false },
  };
  for (const [n, e] of Object.entries(expect)) {
    const m = mapBill(FIX(`${n}.txt`));
    const jg = figureGate(m, {}, F);
    assert.equal(jg.show, e.show, n);
    assert.deepEqual(jg.sameAs, e.sameAs, n);
    assert.equal(m.notModelled.some((x) => /a ban or a limit/.test(x.why)), e.ban, n);
    // even with every setting the user can change dropped or changed, nothing lifts a ban
    if (e.ban) for (const edits of [{}, Object.fromEntries(m.proposals.map((p) => [p.id, false as const]))]) assert.equal(figureGate(m, edits, F).show, false, n);
  }
  // a ban against nothing the bill allows (an ADU ban beside a missing-middle bill) is listed as not counted; the figure is partial
  const ban = mapBill(`${CLEAN}\nSection 5. Accessory dwelling units are prohibited.`);
  const bg = figureGate(ban, {}, F);
  assert.ok(bg.show && bg.partial);
  assert.deepEqual(bg.contradictions, []);
  assert.match(ban.notModelled[0]!.why, /a ban or a limit on ADUs/);
  assert.deepEqual(partsForFigureOf(ban), partsOf(mapBill(CLEAN), {}));
  // a ban against what the bill allows is a true contradiction: no figure
  const both = mapBill("Section 1. A municipality shall allow one accessory dwelling unit per lot on every lot with a single-family dwelling. Section 2. Accessory dwelling units are prohibited.");
  assert.equal(figureGate(both, {}, F).show, false);
});
const partsForFigureOf = (m: ReturnType<typeof mapBill>) => (figureGate(m, {}, F).show ? partsOf(m, {}) : []);

// ---------------------------------------------------------------- lead decisions: same-bill exception, effective dates
const TEXTS = J(join(PUB, "pa", "bill_texts.json")) as BillTextsFile;
const SOURCE = (n: string) => readFileSync(join(ROOT, "bills", "sources", n), "utf8");

test("same bill: the reviewed answer only for the bill's own text and number; one word changed or the wrong number, no figure", async () => {
  // the shipped hashes are the stored texts' (no stale file)
  for (const b of TEXTS.bills) assert.equal(await sha256Hex(normalizeBillText(readFileSync(join(ROOT, b.source), "utf8"))), b.sha256, b.number);
  assert.deepEqual(TEXTS.bills.map((b) => b.number), ["HB 2186", "SB 1346", "HB 2185", "HB 2155"]);
  const body = SOURCE("HB2186_PN3373.txt").replace(/\bp\d+ l\d+: ?/g, "");
  // exact: the bill's text as pasted (page and line tags gone), headed by its number
  const exact = await matchStoredBill(`HOUSE BILL No. 2186 Printer's No. 3373\n${body}`, TEXTS);
  assert.equal(exact?.policy, "hb2186");
  assert.equal(sameBillLine(exact!), "This text matches HB 2186 as reviewed by Glassbox (Printer's No. 3373, 2025 to 2026 session), word for word. The figure is HB 2186's own published figure, the same as its answer card.");
  assert.equal((await matchStoredBill(`HB 2186\n${SOURCE("HB2186_PN3373.txt")}`, TEXTS))?.number, "HB 2186", "the source file itself, tags and all");
  // one word changed: no match, so the no-figure rule holds
  const changed = body.replace(/\bresidential living unit\b/, "residential sleeping unit");
  assert.notEqual(changed, body);
  assert.equal(await matchStoredBill(`House Bill 2186\n${changed}`, TEXTS), null);
  // the right number with the wrong text; the right text with only another bill's number
  assert.equal(await matchStoredBill(`House Bill 2186\n${SOURCE("HB2155_PN2789.txt")}`, TEXTS), null);
  assert.equal(await matchStoredBill(`House Bill 2155\n${body}`, TEXTS), null);
  // reader lane 2 (judging panel, round 5): the printed text alone, with no number in it, is the bill's own text
  assert.equal((await matchStoredBill(body, TEXTS))?.policy, "hb2186");
  assert.deepEqual(billNumbersIn("HOUSE BILL No. 2186; see also S.B. 1346 and HB2155"), ["HB 2186", "SB 1346", "HB 2155"]);
  // for the bill's own text the reviewed answer is the only figure: the written rules' reading beside it renders none
  assert.match(SRC("BillUpload.tsx"), /figureAllowed\(f, gate, clausesOnly \|\| sameBill !== null\)/);
  // the four reviewer texts match no stored bill
  for (const n of ["judge_adu", "judge_contradict", "judge_mixed", "judge_offtopic"]) assert.equal(await matchStoredBill(FIX(`${n}.txt`), TEXTS), null, n);
  // the workspace shows the bill's own answer and status line for a match, never the mapped settings' run
  const ws = SRC("workspace", "Workspace.tsx");
  assert.match(ws, /reviewed=\{\(p\) => <>[\s\S]*?forecastFor\(ws, view\.geo, p as PolicyId, view\.economy\)\?\.addedFive/);
});

test("effective dates: a pure timing clause is a note and does not block; anything more in it stays strict", () => {
  for (const t of ["This act shall take effect in 60 days.", "This act shall take effect immediately.", "This act shall take effect in one year.",
    "This act shall take effect 180 days after final enactment.", "This act shall take effect January 1, 2027.", "This act shall take effect in sixty (60) days."]) {
    const m = mapBill(`${CLEAN}\nSection 5. ${t}`);
    assert.equal(m.notModelledTotal, 0, t);
    assert.ok(m.proposals.some((p) => p.rule === "effective_date"), t);
    assert.ok(figureGate(m, {}, F).show, t);
    assert.deepEqual(partsOf(m, {}), partsOf(mapBill(CLEAN), {}), t);
  }
  for (const t of ["This act shall take effect in 60 days, except that section 2 shall apply only to cities of the first class.",
    "This act shall take effect in 60 days and shall expire in 2030.", "Sections 1 and 2 shall take effect in 60 days."]) {
    const m = mapBill(`${CLEAN}\nSection 5. ${t}`);
    assert.equal(m.notModelledTotal, 1, t);
    // not modelled: listed under a partial figure
    assert.equal(figureGate(m, {}, F).partial, true, t);
  }
  const p = mapBill("Section 2. This act shall take effect in 60 days.").proposals[0]!;
  assert.match(p.note!, /^Set by the bill, not modelled: when the act takes effect\./);
  clean(p.note!);
  // the judge's ADU draft: its effective date is now a note, and the draft still shows no figure
  const adu = mapBill(FIX("judge_adu.txt"));
  assert.ok(adu.proposals.some((x) => x.rule === "effective_date"));
  assert.equal(figureGate(adu, {}, F).show, false);
});

// ---------------------------------------------------------------- dead bills and PDF pastes
const DIED = "died at the end of the 2025 to 2026 session; analyzed as a proposal";

test("a matched bill shows Paul's died line, from the bill files, and is never called referred or pending", async () => {
  const PA_BILLS = J(join(PUB, "pa", "bills.json")) as { bill_status: Record<string, { outcome: string }> };
  for (const b of TEXTS.bills) {
    assert.equal(b.outcome, DIED, b.number);
    const rules = parse(readFileSync(join(ROOT, "bills", "rules", `${b.policy}.yaml`), "utf8")) as { status: { outcome: string } };
    assert.equal(b.outcome, rules.status.outcome, `${b.number}: bills/rules`);
    if (PA_BILLS.bill_status[b.number]) assert.equal(b.outcome, PA_BILLS.bill_status[b.number]!.outcome, `${b.number}: bills.json`);
  }
  const body = SOURCE("HB2186_PN3373.txt").replace(/\bp\d+ l\d+: ?/g, "");
  const hit = (await matchStoredBill(`HOUSE BILL No. 2186\n${body}`, TEXTS))!;
  const line = outcomeLine(hit)!;
  assert.equal(line, "HB 2186 died at the end of the 2025 to 2026 session; analyzed as a proposal.");
  assert.doesNotMatch(line, /referred|pending/i);
  // the upload renders that line on a match, and the reviewed answer no longer carries the last-action line
  const up = SRC("BillUpload.tsx");
  assert.match(up, /data-bill-outcome=\{same\.policy\}[^\n]*\{outcomeLine\(same\)\}/);
  const reviewed = SRC("workspace", "Workspace.tsx").match(/reviewed=\{\(p\) => <>[\s\S]*?<\/>\} /)![0];
  assert.doesNotMatch(reviewed, /EncodedBillStatus|last_action|Last action|pending|Referred/);
});

/** HB 2186 as copied from the official PDF: the margin's line numbers (1 to 25 a page, from the source's page and line
 * tags), a page footer, and words broken across lines with a hyphen. */
function asPdf(src: string, footer = true): string {
  const rows = src.split("\n").filter((l) => /^p\d+ l\d+:/.test(l)).map((l) => { const m = /^p(\d+) l(\d+): ?(.*)$/.exec(l)!; return { p: Number(m[1]), l: Number(m[2]), t: m[3]! }; });
  // break the last long word of every seventh line across the wrap with a hyphen
  rows.forEach((r, i) => {
    const next = rows[i + 1];
    if (i % 7 !== 3 || !next) return;
    const m = /(\p{L}{8,})$/u.exec(r.t);
    if (!m) return;
    const w = m[1]!; const cut = Math.floor(w.length / 2);
    r.t = `${r.t.slice(0, -w.length)}${w.slice(0, cut)}-`;
    next.t = `${w.slice(cut)} ${next.t}`;
  });
  const out: string[] = ["HOUSE BILL", "No. 2186"];
  let page = rows[0]!.p;
  for (const r of rows) {
    if (r.p !== page) { if (footer) out.push(`20250HB2186PN3373 - ${page} -`); page = r.p; }
    out.push(`${r.l} ${r.t}`);
  }
  return out.join("\n");
}

test("PDF pastes: margin line numbers, page footers and wrap hyphens are formatting; the words must still match", async () => {
  const pdf = asPdf(SOURCE("HB2186_PN3373.txt"));
  assert.match(pdf, /\n1 Amending Title 53/);
  assert.match(pdf, /-\n\d+ \p{L}/u, "the fixture breaks words at the wrap");
  assert.equal((await matchStoredBill(pdf, TEXTS))?.number, "HB 2186");
  // a changed word still fails, with the line numbers on
  assert.equal(await matchStoredBill(pdf.replace("residential living unit", "residential sleeping unit"), TEXTS), null);
  // a number pasted in the middle of a sentence is wording, not a margin number: it is never stripped, so it shows
  const mid = pdf.replace(/(\n\d+ [^\n]*?\bmunicipality) (may not require owner-occupancy)/, "$1 12 $2");
  assert.notEqual(mid, pdf);
  assert.equal(await matchStoredBill(mid, TEXTS), null);
  // a changed section number at the start of a line, after the margin's own number, is wording too
  const sec = pdf.replace(/\n(\d+) 6301\. Definitions\./, "\n$1 6309. Definitions.");
  assert.notEqual(sec, pdf);
  assert.equal(await matchStoredBill(sec, TEXTS), null);
  // a word swapped for a number at the start of a line breaks the margin's run there, so it is kept and fails
  const lead = pdf.replace(/\n(\d+) Consolidated Statutes, providing/, "\n$1 7 Statutes, providing");
  assert.notEqual(lead, pdf);
  assert.equal(await matchStoredBill(lead, TEXTS), null);
  // the plain text with no margin numbers is unaffected by the rule (fewer than five numbered lines: nothing stripped)
  assert.equal(normalizeBillText("12 apples and\n3 pears"), "12 apples and 3 pears");
});

// demofix (rehearsal): two misreadings of the ADU bills' printed texts, fixed in the written rules (no bill is special-cased).
// 1. A rental clause ("shall allow an ADU to be rented separate ..., but may prohibit the sale or other conveyance") is a
//    rule on who may rent or buy the ADU, not a ban on ADUs, so it raises no contradiction.
// 2. A garage-conversion clause ("may not require those off-street parking spaces to be replaced") is the no-parking ADU
//    every ADU run prices, never a statewide repeal of parking minimums for new homes.
test("bill reader: a rental or sale clause is not a ban, and a garage-conversion parking clause is not a parking repeal", () => {
  const hb = mapBill(SOURCE("HB2186_PN3373.txt"));
  const gh = figureGate(hb, {}, F);
  assert.deepEqual(gh.contradictions, [], "HB 2186: the rental clause raises no contradiction");
  assert.ok(gh.show, "HB 2186: the bill's own text gives a figure");
  assert.ok(!hb.notModelled.some((n) => /rented separate/.test(n.quote)), "the rental clause is read");
  assert.ok(hb.proposals.some((p) => p.rule === "adu_tenure" && /rented separate/.test(p.quote)));
  for (const [name, m] of [["HB 2186", hb], ["SB 1346", mapBill(SOURCE("SB1346_PN1747.txt"))]] as const) {
    assert.ok(!m.proposals.some((p) => p.lever === "parking_per_home"), `${name}: no parking-minimum setting read`);
    assert.ok(m.proposals.some((p) => p.rule === "adu_parking_replace" && /replaced/.test(p.quote)), `${name}: the garage clause is the ADU's own parking rule`);
    const parts = partsOf(m, {});
    assert.deepEqual(parts.map((p) => p.base), ["adu"], `${name}: one ADU part, no parking part`);
  }
  // SB 1346: its ADU part (the 14-day clause with Philadelphia and Pittsburgh covered) stays outside the stored grid: no figure
  const sb = mapBill(SOURCE("SB1346_PN1747.txt"));
  const r = ownResult(F, partsOf(sb, {})[0]!, STATE, "Pennsylvania");
  assert.equal(r.kind, "none");
  assert.equal(r.figure, null, "SB 1346: no figure for a part outside the stored grid");
  // the rules, not the bills: a real ban, a sale ban without ADUs, a non-ADU replacement rule and a real repeal
  const one = (t: string) => mapBill(t);
  assert.ok(one("A municipality may prohibit accessory dwelling units in any residential zone.").notModelled.some((n) => n.conflicts === "adu"), "a ban on ADUs is still a ban");
  assert.ok(!one("A municipality shall allow accessory dwelling units by right, but may prohibit the separate sale of an accessory dwelling unit.").notModelled.some((n) => n.conflicts), "a sale rule is not a ban");
  assert.ok(!one("A municipality may prohibit an accessory dwelling unit from being rented for a period of less than 30 consecutive days.").notModelled.some((n) => n.conflicts), "a short-term rental rule is not a ban");
  const garage = one("If a garage is converted to a dwelling, a municipality may not require those off-street parking spaces to be replaced.");
  assert.ok(!garage.proposals.some((p) => p.lever === "parking_per_home" && p.value !== null), "replacement parking without ADUs is not a repeal");
  assert.ok(garage.notModelled.some((n) => /replacing parking spaces/.test(n.why)), "and is listed as not modelled, with why");
  const repeal = one("A municipality may not require minimum off-street parking for any dwelling unit.");
  assert.ok(repeal.proposals.some((p) => p.lever === "parking_per_home" && p.value === "0"), "a real repeal still reads as no minimum");
  for (const p of [...hb.proposals, ...sb.proposals]) if (p.note) clean(p.note);
  for (const n of garage.notModelled) clean(n.why);
});
