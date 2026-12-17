// D-442: the bill watch on the pickers, your own scenario, your mapped bill and combined stacks. Checked on the shipped
// files (app/public/bundles/bill_watch.json, pa/levers.json with its shards, pa/combos.json) and on fixture bill texts
// written for these tests (tests/fixtures/bill_mapper): labels, grid bounds, narrowing to the area in scope, no figures
// for bills not yet modelled, and no decision code, banned word or dash in any string these screens build.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { NEW_LABEL, encodedLine, longDate, mappingOf, parseBillWatch, watchHeading, billTitle, type StoredMapping } from "../../app/lib/billWatch.ts";
import { LEVER_GROUPS, joinLevers, type LeversFile } from "../../app/lib/levers.ts";
import { OFFICIAL_LABEL, OWN_BASES, OWN_LABEL, gridValues, ownQuery, ownResult, parseOwn } from "../../app/lib/ownScenario.ts";
import { ADJUSTED_LABEL, AUTO_LABEL, AUTO_NOTE, MAX_QUOTE_WORDS, REVIEWED_LABEL, SETBACK_WHY, mapBill, mappedLabel, partsOf } from "../../app/lib/billMapper.ts";
import { stackView } from "../../app/lib/stack.ts";
import type { CombosFile } from "../../app/lib/combos.ts";
import { plainDeep } from "../../app/lib/workspace.ts";
import { MEMBERS_SOURCE, initials, membersFor, type MembersFile } from "../../app/lib/members.ts";
import { parse } from "yaml";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8")) as unknown;
const head = J(join(PUB, "pa", "levers.json")) as LeversFile & { block_files: string[] };
const F: LeversFile = joinLevers(head, head.block_files.map((p) => J(join(PUB, "pa", p)) as { blocks: LeversFile["blocks"] }));
const COMBOS = J(join(PUB, "pa", "combos.json")) as CombosFile;
const WATCH = parseBillWatch(plainDeep(J(join(PUB, "bill_watch.json")))); // as the app reads it (fetchReader applies plainDeep)
const cfg = parse(readFileSync(join(ROOT, "tools", "rules", "config.yaml"), "utf8")) as { banned_copy_patterns: string[]; banned_copy_case_sensitive: string[] };
// the Rules Gate's R19 patterns, read as JavaScript expressions: the word list ignores case, the former name does not
const BANNED = [...cfg.banned_copy_patterns.map((p) => new RegExp(p, "i")), ...cfg.banned_copy_case_sensitive.map((p) => new RegExp(p))];
const CODE = /\b[DER]-\d{2,4}[a-z]?\b/;
function screenClean(where: string, s: string | null | undefined) {
  if (!s) return;
  assert.doesNotMatch(s, CODE, `${where}: code in ${s}`);
  assert.doesNotMatch(s, /[–—]/, `${where}: dash in ${s}`);
  for (const b of BANNED) assert.doesNotMatch(s, b, `${where}: banned word in ${s}`);
}
const STATE = { kind: "state" as const, id: null };

test("bill watch: every state has a check date; new bills carry record text and the written rules' mapping, never a figure", () => {
  assert.ok(BANNED.length >= 10, "banned word list read from the Rules Gate config");
  const watched = Object.keys(WATCH.states);
  for (const st of ["PA", "NH", "KS", "MI", "NC", "MA", "WI", "FL", "IN", "OK", "OH", "AZ"]) assert.ok(watched.includes(st), st);
  assert.ok(!watched.includes("MT"), "Montana waits for its blind score");
  for (const [st, w] of Object.entries(WATCH.states)) {
    assert.match(longDate(w.checked), /^[A-Z][a-z]+ \d{1,2}, \d{4}$/);
    screenClean(`${st} heading`, watchHeading(w));
    if (w.verdict === "checked by hand") assert.match(watchHeading(w), /checked by hand/);
    for (const b of w.new_bills) {
      for (const [k, v] of Object.entries(b)) if (k !== "mapping") assert.ok(v === null || typeof v === "string", `${st} ${b.number} ${k}: not a record string`);
      for (const p of b.mapping?.proposals ?? []) { screenClean(`${st} ${b.number} quote`, p.quote); assert.ok(!p.quote || p.quote.split(" ").length <= MAX_QUOTE_WORDS); }
      for (const k of ["number", "title", "plain_title", "sponsor", "status", "last_action"] as const) screenClean(`${st} ${b.number} ${k}`, b[k]);
      screenClean(`${st} ${b.number} title shown`, billTitle(b));
      assert.match(b.official_url, /^https:\/\//);
    }
  }
  for (const x of [NEW_LABEL, AUTO_LABEL, AUTO_NOTE, ADJUSTED_LABEL, REVIEWED_LABEL]) screenClean("label", x);
  assert.equal(AUTO_LABEL, "Mapped automatically from the bill text");
  assert.equal(ADJUSTED_LABEL, "Mapped automatically, then adjusted by you");
  assert.equal(REVIEWED_LABEL, "Reviewed by Glassbox");
  // The automatic mapping reaches the app file: a lever where a watched bill's text sets one (Pennsylvania's SB 1256
  // until its session ended on November 30, 2026; the mapper's own rules are tested on fixed texts), and every
  // mapped bill carries its proposals.
  const mapped = Object.values(WATCH.states).flatMap((w) => w.new_bills).filter((b) => b.mapping);
  assert.ok(mapped.length > 0, "watched bills carry the written rules' mapping");
  for (const b of mapped) assert.ok(Array.isArray(b.mapping!.proposals), `${b.number}: proposals listed`);
});

test("bill watch: every encoded Pennsylvania bill says it died, then its last action before the session ended and the date its status was checked", () => {
  for (const b of ["hb2186", "sb1346", "hb2185", "hb2155"]) {
    const e = encodedLine(WATCH, "PA", b);
    assert.ok(e, b);
    // Paul's ruling of 2026-12-10 (D-4xx follow-up 5 (upload lane)): the died line first; the last action only as a dated fact
    assert.match(e!.line, /^[HS]B \d+ died at the end of the 2025 to 2026 session; analyzed as a proposal\. Last action before the session ended: .+\. Status checked [A-Z][a-z]+ \d{1,2}, \d{4}\.$/);
    screenClean(b, e!.line);
    screenClean(b, e!.pn);
  }
  // a printer's number change is flagged, never silently re-encoded
  const w = structuredClone(WATCH);
  const e = w.states.PA!.encoded.find((x) => x.bill === "hb2186")!;
  Object.assign(e, { new_printers_number: true, current_printers_number: "9999", encoded_printers_number: "3373" });
  assert.match(encodedLine(w, "PA", "hb2186")!.pn!, /printer's number 9999.*still reads printer's number 3373/);
});

test("own scenario: labelled your assumptions; exact, approximate and outside the grid; the address keeps the settings", () => {
  const exact = ownResult(F, { base: "adu", user: { adu_min_size: 800 } }, STATE, "Pennsylvania");
  assert.equal(exact.kind, "exact");
  assert.equal(exact.label, OWN_LABEL);
  assert.equal(exact.label, "Your assumptions, not the bill as encoded");
  assert.deepEqual(exact.figure!.q, F.blocks[exact.run!]!.adu_all_types!.state.added_five_year.typical!.q);
  const approx = ownResult(F, { base: "adu", user: { adu_min_size: 750 } }, STATE, "Pennsylvania");
  assert.equal(approx.kind, "approximate");
  assert.match(approx.label, /^Your assumptions, not the bill as encoded \(approximate\)$/);
  const out = ownResult(F, { base: "middle", user: { homes_per_lot: 3, max_stories: "4" } }, STATE, "Pennsylvania");
  assert.equal(out.kind, "none");
  assert.equal(out.figure, null);
  assert.ok(out.reason);
  const off = ownResult(F, { base: "fees", user: {} }, STATE, "Pennsylvania");
  assert.equal(off.label, OFFICIAL_LABEL);
  const lines = ownResult(F, { base: "lots", user: { min_lot_size: "5000" } }, STATE, "Pennsylvania");
  assert.equal(lines.kind, "lines");
  assert.equal(lines.lines.length, 1);
  const s = { base: "fees", user: { fee_cut: 0.4 } };
  const q = ownQuery(s);
  assert.equal(q, "own=fees&olv=fee_cut:0.4");
  assert.deepEqual(parseOwn(`?${q}`), s);
  assert.equal(parseOwn("?own=nothing"), null);
  assert.deepEqual(parseOwn("?own=fees&olv=fee_cut:7,adu_min_size:800"), { base: "fees", user: {} }); // out of bounds and another base's lever: dropped
  for (const b of OWN_BASES) for (const t of [b.label, b.starts]) screenClean(b.id, t);
  for (const r of [exact, approx, out, off, lines]) { screenClean("result", r.label); screenClean("result", r.how); screenClean("result", r.reason); }
});

test("own scenario: grid limits lie inside each slider's bounds; every stored setting is listed", () => {
  for (const d of LEVER_GROUPS) {
    const c = d.control;
    if (!c || c.kind !== "slider") continue;
    const stored = new Set<number>();
    for (const r of Object.values(F.runs)) { const v = (r.settings as Record<string, unknown>)[c.lever]; if (typeof v === "number" && v >= c.min && v <= c.max) stored.add(v); }
    const vals = gridValues(F, c.lever);
    for (const v of stored) assert.ok(vals.includes(c.format(v)), `${c.lever}: stored ${v} listed`);
    assert.ok(vals.length >= stored.size);
  }
  const adu = gridValues(F, "adu_min_size");
  for (const x of ["400 sq ft", "600 sq ft", "1000 sq ft"]) assert.ok(adu.includes(x), x);
});

test("own scenario: narrows to the county or district in scope, else the next level up, labelled", () => {
  const s = { base: "adu", user: { adu_min_size: 800 } };
  const r = ownResult(F, s, STATE, "Pennsylvania");
  const block = F.blocks[r.run!]!.adu_all_types!;
  const county = ownResult(F, s, { kind: "county", id: "42003" }, "Allegheny County").figure!;
  assert.equal(county.level, "county");
  assert.deepEqual(county.q, block.counties["42003"]!.q);
  const d = Object.keys(block.districts.house)[0]!;
  const house = ownResult(F, s, { kind: "house", id: d }, "a district").figure!;
  assert.equal(house.level, "house");
  const missing = ownResult(F, s, { kind: "county", id: "99999" }, "Nowhere County").figure!;
  assert.equal(missing.level, "state");
  assert.ok(missing.fallback);
  assert.match(missing.note!, /No figure is stored for Nowhere County under these settings; shown: the whole state\./);
});

test("one path: uploaded and watched bills map by the same rules, show at once, and turn to adjusted after any change", () => {
  const text = readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "middle_test_bill.txt"), "utf8");
  const direct = mapBill(text);
  // the watch's stored form (app/scripts/map-watched-bills.ts), read back through mappingOf, gives the same parts
  const stored: StoredMapping = { printers_number: null, clause_count: direct.clauseCount, not_modelled_total: direct.notModelledTotal,
    proposals: direct.proposals, not_modelled: direct.notModelled };
  const back = mappingOf(JSON.parse(JSON.stringify(stored)) as StoredMapping);
  assert.deepEqual(partsOf(back, {}), partsOf(direct, {}));
  assert.equal(mappedLabel({}), AUTO_LABEL);
  const first = direct.proposals.find((p) => p.lever === "homes_per_lot")!;
  assert.equal(mappedLabel({ [first.id]: 3 }), ADJUSTED_LABEL);
  assert.equal(partsOf(direct, { [first.id]: 3 }).find((p) => p.base === "middle")!.user.homes_per_lot, 3);
  // with no edit the parts are ready for a result at once (no confirming step)
  const r = ownResult(F, partsOf(direct, {}).find((p) => p.base === "fees")!, STATE, "Pennsylvania");
  assert.ok(r.figure);
});

test("map a bill's text: proposals from written rules with quotes under fifteen words; unmatched clauses not modelled", () => {
  const adu = readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "adu_test_bill.txt"), "utf8");
  const m = mapBill(adu);
  const by = Object.fromEntries(m.proposals.filter((p) => p.lever).map((p) => [p.lever, p.value]));
  // reader lane 2: the 4-foot setback cap is read the way the reviewed encodings read it (not counted, local rules kept)
  assert.deepEqual(by, { adu_per_lot: "1", owner_occupancy: "barred", adu_clock: "on" });
  const flat = adu.replace(/\s+/g, " ");
  for (const p of m.proposals) {
    assert.ok(p.quote.split(" ").length <= MAX_QUOTE_WORDS, p.quote);
    assert.ok(flat.includes(p.quote), `quote found in the text: ${p.quote}`);
  }
  assert.ok(m.proposals.some((p) => p.rule === "adu_parking" && p.note), "ADU parking: already the model's setting");
  // upload lane follow-up: a pure effective-date clause is a note ("set by the bill, not modelled"), as in the encoded bills
  // reader lane 2: the setback cap is listed as in the bill but not counted, with the reviewed encodings' reason
  assert.deepEqual(m.notModelled.map((n) => n.quote).sort(), ["(f) Each accessory dwelling unit shall have a separate entrance.", "impose rear or side setbacks greater than four (4) feet on an accessory dwelling"]);
  assert.equal(m.notModelled.find((n) => /setbacks/.test(n.quote))!.why, SETBACK_WHY);
  assert.ok(m.proposals.some((p) => p.rule === "effective_date" && p.note && p.quote === "This act shall take effect in 60 days."));
  assert.deepEqual(partsOf(m, {}), [{ base: "adu", user: { adu_per_lot: "1", owner_occupancy: "barred", adu_clock: "on" } }]);
  // the user drops the deadline and keeps one ADU per lot: an official setting, so the stored run at the starting point
  const ids = Object.fromEntries(m.proposals.map((p) => [p.rule, p.id]));
  const parts = partsOf(m, { [ids.adu_clock!]: false, [ids.adu_owner!]: false });
  assert.deepEqual(parts, [{ base: "adu", user: { adu_per_lot: "1" } }]);
  const mid = mapBill(readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "middle_test_bill.txt"), "utf8"));
  const mby = Object.fromEntries(mid.proposals.filter((p) => p.lever).map((p) => [p.lever, p.value]));
  assert.deepEqual(mby, { homes_per_lot: 4, parking_per_home: "1", max_stories: "3", fee_cut: 0.4 });
  assert.equal(mid.notModelled.length, 1);
  const mparts = partsOf(mid, {});
  assert.deepEqual(mparts.map((p) => p.base).sort(), ["fees", "middle", "parking"]);
  const fee = ownResult(F, mparts.find((p) => p.base === "fees")!, STATE, "Pennsylvania");
  assert.equal(fee.kind, "exact"); // a stored full run at a 40% cut
  for (const n of [...m.notModelled, ...mid.notModelled]) screenClean("not modelled", n.why);
});

test("map a bill's text: definitions and code thresholds set no lever", () => {
  const m = mapBill("Section 1. \"Duplex housing.\" A residential building with two dwelling units. Section 2. An elevator shall be provided in any residential building of not more than four stories.");
  assert.deepEqual(m.proposals.filter((p) => p.lever), []);
  assert.ok(m.notModelled.some((n) => /story limit counts here only/.test(n.why)));
});

test("combine bills: encoded pairs from the combined-bills file, narrowed where stored; custom stacks say outside and give commands", () => {
  const two = stackView(COMBOS, F, ["hb2186", "hb2185"], null, [], STATE, "Pennsylvania");
  const combo = COMBOS.combos.find((c) => c.id === "hb2186+hb2185")!;
  assert.deepEqual(two.combined!.figure.q, combo.economies.typical!.combined.q);
  assert.deepEqual(two.combined!.interaction.q, combo.economies.typical!.interaction.q);
  assert.equal(two.outside, null);
  const cty = combo.counties[0]!;
  const inCounty = stackView(COMBOS, F, ["hb2186", "hb2185"], null, [], { kind: "county", id: cty.geoid }, cty.name);
  assert.deepEqual(inCounty.combined!.figure.q, cty.combined.q);
  assert.equal(inCounty.combined!.figure.level, "county");
  const inDistrict = stackView(COMBOS, F, ["hb2186", "hb2185"], null, [], { kind: "house", id: "021" }, "a district");
  assert.equal(inDistrict.combined!.figure.level, "state");
  assert.match(inDistrict.combined!.figure.note!, /not split by legislative district; shown: the whole state/);
  const own = stackView(COMBOS, F, ["hb2186"], { base: "fees", user: { fee_cut: 0.4 } }, [], STATE, "Pennsylvania");
  assert.equal(own.combined, null);
  assert.match(own.outside!.reason, /outside what is precomputed/);
  assert.ok(own.outside!.commands.some((c) => c.includes("--ledger-dump") && c.includes("fee_cut_share=0.4")));
  assert.equal(own.items.length, 2);
  for (const it of [...two.items, ...own.items]) { screenClean("stack", it.label); screenClean("stack", it.note); screenClean("stack", it.figure?.note); }
  screenClean("outside", own.outside!.reason);
});

test("district members: names for the district in scope, allowed fields only, plain on screen", () => {
  const pa = plainDeep(J(join(PUB, "members", "pa.json"))) as MembersFile;
  const h = membersFor(pa, "house", "021");
  assert.equal(h.length, 1);
  assert.equal(membersFor(pa, "senate", "001").length, 1);
  assert.deepEqual(membersFor(pa, "house", null), []);
  assert.equal(initials("Mary Jo Daley Jr."), "MD");
  screenClean("members source", MEMBERS_SOURCE);
  for (const m of pa.members) { screenClean(`member ${m.name}`, m.name ?? ""); assert.deepEqual(Object.keys(m).sort(), ["chamber", "district", "district_id", "name", "official_page"]); }
});
