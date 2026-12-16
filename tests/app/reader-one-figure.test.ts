// D-550 follow-up (coordinator): one figure everywhere. When the settings read from a pasted text equal a reviewed stored
// bill's exactly, the bill reader shows that bill's own published figure (workspace.json, the extract the answer card
// and the workspace headline read) with its own run ID, so the note "the figure shown is that bill's own published
// figure" is true. A text whose settings differ (HB 2186's printed text reads the 4-foot setback cap, which the bill as
// encoded does not set) keeps its own stored run and no such note: a stored bill's figure never stands in for another.
// And no message the reader, your own scenario or the answer line builds ends in two full stops.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { LEVER_GROUPS, POLICY_LEVERS, joinLevers, ledger, overlayWorkspace, resolveLevers, type LeversFile, type Settings } from "../../app/lib/levers.ts";
import { figureGate, mapBill, partsOf, sameNote, sameStored, sameStoredBill } from "../../app/lib/billMapper.ts";
import { OWN_BASES, ownResult, publishedResult, type OwnState } from "../../app/lib/ownScenario.ts";
import { answerLine } from "../../app/lib/results.ts";
import { forecastFor, type Geo, type WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const head = J(join(PA, "levers.json"));
const F: LeversFile = joinLevers(head, head.block_files.map((p: string) => J(join(PA, p))));
const W = J(join(PA, "workspace.json")) as WorkspaceFile;
const A = J(join(PA, "answers.json")) as { runs: Record<string, { run_id: string }>; choices: { id: string; conditions: { typical: { five_year: { p10: number; p50: number; p90: number } } } }[] };
const STATE: Geo = { kind: "state", id: null };
const card = (id: string) => { const f = A.choices.find((c) => c.id === id)!.conditions.typical.five_year; return [f.p10, f.p50, f.p90]; };

test("HB 2186's settings read from a text: the reader's figure is the headline card's P10, P50 and P90, with the bill's own run ID", () => {
  const m = mapBill(readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "judge_adu_hb2186_levers.txt"), "utf8"));
  const part = partsOf(m, {}).find((p) => p.base === "adu")!;
  assert.deepEqual(sameStoredBill(part), { policy: "hb2186", name: "HB 2186" });
  const r = publishedResult(W, "hb2186", "HB 2186", STATE, "Pennsylvania")!;
  assert.deepEqual(r.figure!.q, card("hb2186"));
  assert.equal(r.run, A.runs.hb2186!.run_id);
  assert.match(r.how, new RegExp(A.runs.hb2186!.run_id));
  assert.match(sameNote("HB 2186"), /the figure shown is HB 2186's own published figure/);
});

test("SB 1346's settings: the same, and a county reads the county figure from the bill's own published run", () => {
  const part: OwnState = { base: "adu", user: { adu_reach: "excluded", adu_clock: "on" } as Settings };
  assert.deepEqual(sameStoredBill(part), { policy: "sb1346", name: "SB 1346" });
  const r = publishedResult(W, "sb1346", "SB 1346", STATE, "Pennsylvania")!;
  assert.deepEqual(r.figure!.q, card("sb1346"));
  assert.equal(r.run, A.runs.sb1346!.run_id);
  const c = publishedResult(W, "sb1346", "SB 1346", { kind: "county", id: "42003" }, "Allegheny County")!;
  assert.deepEqual(c.figure!.q, forecastFor(W, { kind: "county", id: "42003" }, "sb1346", "typical")!.addedFive!.q);
  assert.equal(c.figure!.level, "county");
});

test("HB 2186's printed text reads as the bill is encoded: the setback cap is read and kept at local rules, so its settings are HB 2186's", () => {
  // reader lane 2: the encoding reads the 4-foot cap and does not model it (bills/definitions/hb2186.json, clause
  // setbacks); the written rules now read the same text the same way, so the reading's settings are the encoded bill's
  const m = mapBill(readFileSync(join(ROOT, "bills", "sources", "HB2186_PN3373.txt"), "utf8"));
  const part = partsOf(m, {}).find((p) => p.base === "adu")!;
  assert.equal(part.user.setbacks, undefined);
  assert.equal(sameStored(part), "HB 2186");
  // a text whose settings differ from every stored bill keeps its own stored run and says nothing about being the same
  const two = partsOf(mapBill(readFileSync(join(ROOT, "bills", "sources", "HB2186_PN3373.txt"), "utf8").replace("ONE ACCESSORY DWELLING UNIT PER", "TWO ACCESSORY DWELLING UNITS PER")), {}).find((p) => p.base === "adu")!;
  assert.equal(two.user.adu_per_lot, "2");
  assert.equal(sameStored(two), null);
  assert.notEqual(ownResult(F, two, STATE, "Pennsylvania").run, null);
});

const strs = (x: unknown): string[] => typeof x === "string" ? [x] : Array.isArray(x) ? x.flatMap(strs) : x && typeof x === "object" ? Object.values(x).flatMap(strs) : [];
const DOUBLE = /[^.]\.\s*\.$|[^.]\.\.(?!\.)/;

test("no message from the reader or your own scenario ends in two full stops, for every pair of lever changes", () => {
  let n = 0;
  for (const b of OWN_BASES) {
    const ks = (POLICY_LEVERS[b.policy]?.levers ?? []) as string[];
    const ctl = LEVER_GROUPS.filter((d) => d.control && ks.includes(d.control.lever)).map((d) => {
      const c = d.control!;
      return [c.lever, c.kind === "choice" ? c.options.filter((o) => !("only" in o && o.only)).map((o) => o.value) : [c.min, c.max]] as const;
    });
    for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) for (const a of ctl[i]![1]) for (const c of ctl[j]![1]) {
      const s: OwnState = { base: b.id, user: { [ctl[i]![0]]: a, [ctl[j]![0]]: c } as Settings };
      for (const t of [...strs(ownResult(F, s, STATE, "Pennsylvania")), ...strs(ledger(b.policy, s.user))]) { assert.doesNotMatch(t, DOUBLE, `${b.id} ${JSON.stringify(s.user)}: ${t}`); n++; }
      // the answer sentence the workspace builds from the same settings (where the two full stops showed)
      if (b.policy !== "current") {
        const r = resolveLevers(F, b.policy, s.user);
        const f = forecastFor(overlayWorkspace(W, F, b.policy, r), STATE, b.policy, "typical");
        const line = answerLine({ policy: "The bill", q: null, current: null, area: "Pennsylvania", period: "2027 to 2031", kind: r.kind, economy: "typical", notAvailable: f?.notAvailable ?? null });
        assert.doesNotMatch(line, DOUBLE, `${b.id} ${JSON.stringify(s.user)}: ${line}`);
      }
    }
  }
  for (const name of ["HB 2186", "SB 1346", "HB 2155", "the contest's fee benchmark"]) assert.doesNotMatch(sameNote(name), DOUBLE);
  for (const f of ["judge_adu.txt", "judge_mixed.txt", "judge_plexes.txt", "judge_contradict.txt", "judge_four_sections.txt", "middle_test_bill.txt"]) {
    const m = mapBill(readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", f), "utf8"));
    for (const t of strs(figureGate(m, {}, F))) assert.doesNotMatch(t, DOUBLE, `${f}: ${t}`);
    for (const nm of m.notModelled) assert.doesNotMatch(`${nm.why}.`, DOUBLE, `${f}: ${nm.why}`);
  }
  assert.ok(n > 1000, `messages checked: ${n}`);
});

test("a text that names HB 2186 but is not its stored text, with other settings: a plain line names each lever that differs", async () => {
  const { namedBillDiff, namedDiffLine } = await import("../../app/lib/billMapper.ts");
  const { matchStoredBill } = await import("../../app/lib/billText.ts");
  const printed = readFileSync(join(ROOT, "bills", "sources", "HB2186_PN3373.txt"), "utf8");
  // the printed text with its number line, lightly edited (two ADUs per lot) so the full-text hash does not match
  const text = `HOUSE BILL No. 2186\n${printed.replace("hereby enacts as follows", "enacts as follows").replace("ONE ACCESSORY DWELLING UNIT PER", "TWO ACCESSORY DWELLING UNITS PER")}`;
  assert.equal(await matchStoredBill(text, J(join(PA, "bill_texts.json"))), null);
  const part = partsOf(mapBill(text), {}).find((p) => p.base === "adu")!;
  const d = namedBillDiff(text, part)!;
  assert.equal(d.name, "HB 2186");
  assert.deepEqual(d.rows.map((r) => r.label), ["ADUs per lot (0, 1 or 2)"]);
  assert.equal(namedDiffLine(d), `This text names HB 2186. Its settings differ from HB 2186 as reviewed by Glassbox in one place: ADUs per lot (this text: ${d.rows[0]!.text}; as reviewed: ${d.rows[0]!.reviewed}). The figure below is this text's own.`);
  assert.equal(sameStored(part), null, "never the reviewed bill's figure");
  // reworded only (no setting changed): the same settings as HB 2186, so no line, and the figure is HB 2186's own
  const reworded = `HOUSE BILL No. 2186\n${printed.replace("hereby enacts as follows", "enacts as follows")}`;
  const rp = partsOf(mapBill(reworded), {}).find((p) => p.base === "adu")!;
  assert.equal(namedBillDiff(reworded, rp), null);
  assert.equal(sameStored(rp), "HB 2186");
  // HB 2186's own settings named as HB 2186: nothing differs, so no line (the same-settings note says so instead)
  const same = partsOf(mapBill(`HB 2186\n${readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "judge_adu_hb2186_levers.txt"), "utf8")}`), {}).find((p) => p.base === "adu")!;
  assert.equal(namedBillDiff("HB 2186", same), null);
  // a text that names no reviewed bill gets no line
  assert.equal(namedBillDiff(printed, part), null);
});
