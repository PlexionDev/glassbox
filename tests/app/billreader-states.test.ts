// Bill reader lane (Paul's ruling, 2026-12-12): uploads give figures only in Pennsylvania. In every other state the
// reader shows which clauses were found and which levers they would set, with no figure and no nearest stored run, and
// every clause not modelled, every value outside what the model holds and every contradiction is flagged. Tested on
// real bills from three states other than Pennsylvania (tests/fixtures/bill_mapper/real/manifest.json: Kansas SB 418,
// New Hampshire HB 1006 and HB 1009, Oklahoma HB 1050 and HB 1051), each read well within a minute, and on a list of
// bad inputs. No network.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import { test } from "node:test";
import { LEVER_GROUPS, joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { ADU_FEE_WHY, cleanPaste, figureAllowed, figureGate, isHeading, mapBill, type Mapping } from "../../app/lib/billMapper.ts";
import { matchStoredBill, normalizeBillText, type BillTextsFile } from "../../app/lib/billText.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const head = J(join(PUB, "pa", "levers.json")) as LeversFile & { block_files: string[] };
const F: LeversFile = joinLevers(head, head.block_files.map((p) => J(join(PUB, "pa", p)) as { blocks: LeversFile["blocks"] }));
const REAL = join(ROOT, "tests", "fixtures", "bill_mapper", "real");
const MANIFEST = J(join(REAL, "manifest.json")) as { bills: { file: string; state: string; number: string; text_sha256: string }[] };
const read = (file: string) => readFileSync(join(REAL, file), "utf8");
const SRC = (...p: string[]) => readFileSync(join(ROOT, "app", ...p), "utf8");
const lever = (m: Mapping, k: string) => m.proposals.filter((p) => p.lever === k);
/** The reading a state other than Pennsylvania gets: never a figure, whatever the gate says. */
const noFigureElsewhere = (m: Mapping) => {
  const g = figureGate(m, {}, F);
  assert.equal(figureAllowed(F, g, true), false, "clause-only: no figure even with Pennsylvania's lever file");
  assert.equal(figureAllowed(null, g, true), false);
  return g;
};
/** Reads a text and checks it takes well under a minute (the judges' bar). */
function timed(text: string): Mapping {
  const t0 = performance.now();
  const m = mapBill(text);
  figureGate(m, {}, F);
  const ms = performance.now() - t0;
  assert.ok(ms < 60_000, `read in ${ms} ms`);
  assert.ok(ms < 2_000, `read in ${ms} ms (well inside the minute)`);
  return m;
}

test("real bills: the fixtures are the recorded texts, three states, none Pennsylvania", () => {
  for (const b of MANIFEST.bills) assert.equal(createHash("sha256").update(readFileSync(join(REAL, b.file))).digest("hex"), b.text_sha256, b.number);
  const states = new Set(MANIFEST.bills.map((b) => b.state));
  assert.deepEqual([...states].sort(), ["KS", "NH", "OK"]);
});

test("Kansas SB 418 (enrolled): the lot-size floor and the 30-day deemed approval read, the narrow fee ban not read as a fee cut, no figure", () => {
  const m = timed(readFileSync(join(ROOT, "bills", "sources", "KS_SB418_enrolled.txt"), "utf8"));
  // "(4) a minimum residential lot size of 3,000 square feet": the lot-size lever (a size limit)
  assert.deepEqual(lever(m, "min_lot_size").map((p) => p.value), ["3000"]);
  assert.match(lever(m, "min_lot_size")[0]!.quote, /3,000 square feet/);
  // 30 days to a deemed approval: read, and flagged because the lever holds only the 14-day clock
  const g = noFigureElsewhere(m);
  assert.deepEqual(g.outOfRange.map((o) => [o.lever, o.said]), [["adu_clock", "a 30 day deadline"]]);
  // "may not impose an additional fee related to the review" is one narrow charge: read, not modelled, never a 100 percent fee cut
  assert.deepEqual(lever(m, "fee_cut"), []);
  assert.ok(m.notModelled.some((n) => /additional fee/.test(n.quote) && /narrower charge/.test(n.why)));
  // the page tags of the source file are formatting: no quote carries one
  for (const p of m.proposals) assert.doesNotMatch(p.quote, /\bp\d+ l\d+:/);
  assert.ok(m.notModelledTotal > 10, "the many procedural clauses are listed as not modelled");
});

test("New Hampshire HB 1009 and HB 1006: a 1.5-space parking cap is flagged out of range; an ADU parking requirement is never read as no parking", () => {
  const cap = timed(read("NH_HB1009.txt"));
  assert.deepEqual(lever(cap, "parking_per_home").map((p) => p.value), ["1.5"]);
  const g = noFigureElsewhere(cap);
  assert.deepEqual(g.outOfRange.map((o) => o.lever), ["parking_per_home"]);
  assert.match(g.outOfRange[0]!.range, /one of:/);
  // the effective date is a note, the section heading is not a clause
  assert.ok(cap.proposals.some((p) => p.rule === "effective_date"));
  assert.equal(cap.notModelled.some((n) => /Accessory Parking for Vehicles\.$/.test(n.quote)), false);
  const adu = timed(read("NH_HB1006.txt"));
  assert.deepEqual(adu.proposals.filter((p) => p.lever), [], "no lever: the bill adds a parking requirement");
  assert.ok(adu.notModelled.some((n) => /If a municipality has established regulations requiring parking/.test(n.quote) && /parking requirement for ADUs/.test(n.why)));
  assert.equal(adu.proposals.some((p) => p.rule === "adu_parking"), false, "never read as 'no parking required'");
  const ga = noFigureElsewhere(adu);
  assert.equal(ga.noLever, true);
});

test("Oklahoma HB 1050 and HB 1051: a statewide parking repeal reads; a town-size threshold in words and digits reads (Pennsylvania-only lever)", () => {
  const park = timed(read("OK_HB1050.txt"));
  assert.deepEqual(lever(park, "parking_per_home").map((p) => p.value), ["0"]);
  assert.match(lever(park, "parking_per_home")[0]!.quote, /shall not impose minimum parking mandates/);
  noFigureElsewhere(park);
  // the PDF's margin numbers and page headers are formatting: never a clause
  for (const n of park.notModelled) assert.doesNotMatch(n.quote, /Req\. No\.|^\d+ \d+ \d+/);
  // titles, short titles and definitions are not operative clauses
  assert.equal(park.notModelled.some((n) => /^An Act relating|known and may be cited|"Minimum Parking Mandate" means/.test(n.quote)), false);
  const zone = timed(read("OK_HB1051.txt"));
  const reach = lever(zone, "reach_population");
  assert.deepEqual(reach.map((p) => p.value), ["20000"]);
  assert.match(reach[0]!.quote, /twenty thousand \(20,000\)/);
  noFigureElsewhere(zone);
  // the act's housing-type, height and design clauses have no rule that reads them: each is flagged, none is guessed
  assert.ok(zone.notModelled.some((n) => /height restrictions/.test(n.quote)));
  assert.ok(zone.notModelled.some((n) => /undue restrictions/.test(n.quote)));
  assert.deepEqual(lever(zone, "homes_per_lot"), []);
});

test("bad inputs: a ban is never an allowance, fee clauses, a contradiction, an out-of-range size, empty and junk text, a stored bill with one clause changed", async () => {
  // a ban read as an allowance: never; flagged as a ban, no ADU lever set
  for (const t of ["No municipality shall permit accessory dwelling units on any lot.", "Accessory dwelling units are prohibited in every single-family district.",
    "A municipality may prohibit duplexes and triplexes in any zoning district."]) {
    const m = mapBill(t);
    assert.deepEqual(m.proposals.filter((p) => p.lever), [], t);
    assert.ok(m.notModelled.some((n) => /a ban or a limit/.test(n.why)), t);
    noFigureElsewhere(m);
  }
  // fee clauses: an ADU fee waiver is a fee change (not a ban, not counted); a dollar cap is not modelled; a plain cut reads
  assert.equal(mapBill("Impact fees for accessory dwelling units are prohibited.").notModelled[0]!.why, ADU_FEE_WHY);
  assert.match(mapBill("Impact fees on a new dwelling unit shall not exceed $5,000 per unit.").notModelled[0]!.why, /dollar cap/);
  assert.deepEqual(lever(mapBill("A municipality shall reduce its impact fees on new homes by 40 percent."), "fee_cut").map((p) => p.value), [0.4]);
  // a contradictory pair: flagged with both quotes
  const con = mapBill("Section 1. A municipality shall permit one accessory dwelling unit per lot. Section 2. A municipality shall permit two accessory dwelling units per lot.");
  const cg = noFigureElsewhere(con);
  assert.equal(cg.contradictions.length, 1);
  assert.equal(cg.contradictions[0]!.sides.length, 2);
  const ban = mapBill("Section 1. A municipality shall permit one accessory dwelling unit per lot. Section 2. Accessory dwelling units are prohibited.");
  assert.ok(noFigureElsewhere(ban).contradictions.some((c) => !c.pickable));
  // an out-of-range size: kept as read, flagged with the range, never snapped
  const small = mapBill("A municipality shall permit one accessory dwelling unit per lot. An accessory dwelling unit of at least 300 square feet shall be allowed.");
  const sg = noFigureElsewhere(small);
  assert.deepEqual(sg.outOfRange.map((o) => [o.lever, o.said]), [["adu_min_size", "300 square feet"]]);
  assert.equal(figureGate(small, {}, F).show, false, "Pennsylvania too: no figure while a value is out of range");
  // empty and junk text: nothing read, nothing shown
  for (const t of ["", "   \n\n ", "lorem ipsum dolor sit amet ### 12345 !!!", "asdf qwer zxcv uiop hjkl"]) {
    const m = mapBill(t);
    assert.deepEqual(m.proposals, [], JSON.stringify(t));
    assert.equal(figureGate(m, {}, F).show, false);
  }
  // a stored bill's text with one clause changed: not that bill, so no reviewed answer stands in
  const TEXTS = J(join(PUB, "pa", "bill_texts.json")) as BillTextsFile;
  const body = readFileSync(join(ROOT, "bills", "sources", "HB2186_PN3373.txt"), "utf8").replace(/\bp\d+ l\d+: ?/g, "");
  const changed = body.replace(/\bshall be deemed\b/, "shall not be deemed");
  assert.notEqual(normalizeBillText(changed), normalizeBillText(body));
  assert.equal(await matchStoredBill(`House Bill 2186\n${changed}`, TEXTS), null);
});

test("every lever a bill can set is read: kinds of ADU, hearing, design review, opt-out, transit frequency, Philadelphia and Pittsburgh reach", () => {
  const v = (t: string, k: string) => lever(mapBill(t), k).map((p) => p.value);
  assert.deepEqual(v("An accessory dwelling unit may be attached to or located within the principal dwelling, including a converted garage.", "adu_types"), ["all"]);
  assert.deepEqual(v("A municipality shall permit detached accessory dwelling units only.", "adu_types"), ["detached"]);
  assert.deepEqual(v("Accessory dwelling units shall be allowed by special exception in every residential district.", "by_right"), ["hearing"]);
  assert.deepEqual(v("A municipality may not require a special exception for an accessory dwelling unit.", "by_right"), [], "a ban on hearings is not a hearing");
  assert.deepEqual(v("A municipality may apply only clear and objective design standards to duplexes.", "design_standards"), ["objective"]);
  assert.deepEqual(v("A municipality may require design review for an accessory dwelling unit.", "design_standards"), ["local_review"]);
  assert.deepEqual(v("A municipality may opt out of this section by ordinance.", "opt_out"), ["no_floor"]);
  assert.deepEqual(v("Higher density shall be permitted near a bus stop served every 15 minutes.", "tod_frequency"), ["15"]);
  assert.deepEqual(v("Higher density shall be permitted near a bus stop served every 12 minutes.", "tod_frequency"), ["12"], "kept as read");
  assert.equal(figureGate(mapBill("Higher density shall be permitted near a bus stop served every 12 minutes."), {}, F).outOfRange[0]?.lever, "tod_frequency");
  assert.deepEqual(v("This section shall not apply to a city of the first class.", "adu_reach"), ["excluded"]);
  assert.deepEqual(v("This act shall take effect in 60 days, except that section 2 shall apply only to cities of the first class.", "adu_reach"), []);
  // population thresholds, plural and in words with the digits after them
  assert.deepEqual(v("Cities with populations exceeding twenty thousand (20,000) residents shall permit duplexes.", "reach_population"), ["20000"]);
  // headings and page formatting are not clauses
  assert.equal(isHeading("1 On-site Parking Requirement for Accessory Dwelling Units."), true);
  assert.equal(isHeading("A municipality shall permit duplexes."), false);
  assert.equal(cleanPaste("Req. No. 10331 Page 2\n 1 \n2\np4 l29: New Sec. 3."), "New Sec. 3.");
});

test("the screens: other states get the clause reading and never a figure; Pennsylvania keeps its upload", () => {
  const up = SRC("src", "components", "BillUpload.tsx");
  const page = SRC("src", "components", "BillReaderPage.tsx");
  // the any-state page mounts the clause reading only; it never imports a figure source
  assert.match(page, /<ClauseReading key=\{st\.abbr\} stateName=\{st\.name\} \/>/);
  assert.doesNotMatch(page, /ownResult|levers\.ts|answers\.json|ResultBox|conditions|five_year/);
  assert.match(page, /paUploadHref\(BASE\)/);
  // the clause reading passes clausesOnly (no figure) and the state, for the Pennsylvania-only lever notes
  assert.match(up, /stateName=\{stateName\} clausesOnly \/>/);
  assert.match(up, /export const PA_ONLY_LEVERS = new Set\(\["reach_population", "min_lot_size", "single_stair", "adu_reach", "adu_clock"\]\)/);
  assert.match(up, /data-reading-summary="1"/);
  // the page is built, and the front door links every other state to it
  assert.match(SRC("vite.config.ts"), /bill: resolve\(root, "bill\/index\.html"\)/);
  assert.match(SRC("src", "components", "hero", "FrontDoor.tsx"), /href=\{`\$\{BASE\}bill\/\?state=\$\{sel\}`\}/);
  for (const s of [page, SRC("bill", "index.html")]) assert.doesNotMatch(s, /[\u2013\u2014]/);
});

test("the population lever's label names HB 2185's tiers only in Pennsylvania; every other state reads a state-neutral label", () => {
  const up = SRC("src", "components", "BillUpload.tsx");
  const pa = (LEVER_GROUPS.find((g) => g.control?.lever === "reach_population")?.label) ?? "";
  assert.match(pa, /HB 2185's tiers/, "Pennsylvania keeps the label that names its bill");
  const lit = up.match(/export const NEUTRAL_LABELS: Record<string, string> = (\{[^}]*\});/);
  assert.ok(lit, "a state-neutral label table");
  const table = Function(`return ${lit![1]}`)() as Record<string, string>;
  assert.equal(table.reach_population, "Only towns above a population");
  for (const v of Object.values(table)) assert.doesNotMatch(v, /\bHB\b|\bSB\b|2185|Pennsylvania/);
  assert.match(up, /stateName && stateName !== "Pennsylvania" \? NEUTRAL_LABELS\[lever\] \?\? label : label/);
  // every place the reading prints a lever's name goes through the state-aware label
  assert.equal((up.match(/<span id=\{id\}>\{leverLabel\(p\.lever!, d\.label, stateName\)\}<\/span>/g) ?? []).length, 2);
  assert.doesNotMatch(up, /<span id=\{id\}>\{d\.label\}<\/span>/);
  // the non-PA page passes the state's name into the reading
  assert.match(up, /idPrefix="cr" stateName=\{stateName\} clausesOnly \/>/);
});
