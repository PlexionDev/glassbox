/**
 * D-556 (lane f7/adulaw, judging round 5, urban economist defect 1): no state's ADU result claims credit for a reform
 * its own law already made, and no state with a statewide ADU statute shows its ADU figure without saying so.
 *   1. every state the register lists with a statewide ADU law (state_law or partial_state_law) is in the statewide ADU
 *      statute audit (bills/ledger/adu_statutes.json), either with a note or left with its reason;
 *   2. every audited by_right or partial state's ADU card carries a note: the "figure is small" reason only where the
 *      run takes the law off the result (current_law_alone_five_year, today New Hampshire alone), otherwise the plain
 *      "does not take that law into account" note;
 *   3. no card in any state says a figure is small because of state law unless its run credits that law;
 *   4. each audited statute is confirmed from a recorded source (a ledger, the precedent record, or a guarded read
 *      whose excerpt holds the quoted words).
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";

type Audit = { status: string; allows?: string; citation?: string | null; credited?: boolean; reason?: string;
  source: { kind: string; path?: string; id?: string; url?: string; sha256?: string; excerpt?: string; quote?: string } };
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const audit = J("bills/ledger/adu_statutes.json").states as Record<string, Audit>;
const reg = J("bills/ledger/benchmark_register.json");
const cfg = J("app/bundles.config.json");
const SMALL = /which is why the figure is small/;
const NOTE = /^Read this first: .+ This figure does not take (that law|those laws) into account, so it (likely overstates|may overstate) the homes this reform would add in /;
const answersOf = (abbr: string) => {
  const f = `app/public/bundles/${abbr.toLowerCase()}/answers.json`;
  return existsSync(f) ? J(f) : null;
};
const aduCard = (a: { choices: { mechanism: string; kind: string; scenario: string; already_law?: string | null }[] }) =>
  a.choices.find((c) => c.mechanism === "adu" && c.kind === "reform" && c.scenario === "adu_benchmark");
/** whether the state's published current run takes its ADU law off the benchmark (null when the run file is absent) */
const runCredits = (abbr: string): boolean | null => {
  const s = cfg.states.find((x: { abbr: string }) => x.abbr === abbr);
  const f = s && `${cfg.runs_dir}/${abbr.toLowerCase()}-current/run_${s.fips}.json`;
  if (!f || !existsSync(f)) return null;
  const b = (J(f).scenarios as { scenario: string; current_law_alone_five_year?: unknown }[]).find((x) => x.scenario === "adu_benchmark");
  return !!b && b.current_law_alone_five_year != null;
};

test("1. every state the register lists with a statewide ADU law is in the ADU statute audit", () => {
  let n = 0;
  for (const [abbr, s] of Object.entries(reg.states as Record<string, { levers: { adu: { status: string } } }>)) {
    if (!["state_law", "partial_state_law"].includes(s.levers.adu.status)) continue;
    n++;
    assert.ok(audit[abbr], `${abbr}: the register lists a statewide ADU law (${s.levers.adu.status}) but the audit does not`);
    if (s.levers.adu.status === "state_law") assert.equal(audit[abbr]!.status, "by_right", `${abbr}: register state_law, audit ${audit[abbr]!.status}`);
  }
  assert.ok(n >= 6, String(n));
  for (const [abbr, a] of Object.entries(audit)) {
    assert.ok(["by_right", "partial", "left", "none_found"].includes(a.status), `${abbr}: status ${a.status}`);
    if (a.status === "left") assert.ok(a.reason && a.reason.length > 20, `${abbr}: left without a reason`);
  }
  assert.equal(audit.CA?.status, "by_right", "California's ADU laws must be in the audit");
});

test("2. every audited state's ADU card says whether its figure takes the law into account", () => {
  let n = 0;
  for (const [abbr, a] of Object.entries(audit)) {
    const ans = answersOf(abbr);
    if (!ans) continue;
    const card = aduCard(ans);
    if (!card) continue;
    const t = card.already_law ?? "";
    if (a.status !== "by_right" && a.status !== "partial") { assert.ok(!t, `${abbr}: left in the audit, but its ADU card carries a note: ${t}`); continue; }
    n++;
    const ran = runCredits(abbr);
    if (ran !== null) assert.equal(ran, !!a.credited, `${abbr}: the audit says credited ${!!a.credited}, the run says ${ran}`);
    if (a.credited) assert.match(t, SMALL, `${abbr}: credited, but its card does not say why the figure is small`);
    else {
      assert.match(t, NOTE, `${abbr}: has a statewide ADU statute and no current-law credit, but its card has no note saying so: ${t}`);
      assert.doesNotMatch(t, SMALL, abbr);
      assert.ok(t.includes(a.citation!), `${abbr}: the note does not cite ${a.citation}`);
      assert.ok(t.endsWith(`${ans.state}.`), `${abbr}: the note does not name its own state`);
      if (a.status === "by_right") assert.match(t, /likely overstates/, abbr);
    }
  }
  assert.ok(n >= 10, String(n));
  // California, the urban economist's case, carries the note on its ADU card
  assert.match(aduCard(answersOf("CA"))!.already_law ?? "", /^Read this first: California already has state ADU laws, in force since 2017 \(SB 1069 and AB 2299/);
  assert.equal(audit.NH?.credited, true);
});

test("3. no card says a figure is small because of state law unless its run credits that law", () => {
  for (const s of cfg.states as { abbr: string }[]) {
    const ans = answersOf(s.abbr);
    if (!ans) continue;
    for (const c of ans.choices as { id: string; mechanism: string; already_law?: string | null }[]) {
      if (!c.already_law || !SMALL.test(c.already_law)) continue;
      assert.ok(c.mechanism === "adu" && audit[s.abbr]?.credited === true, `${s.abbr} ${c.id}: says the figure is small because of state law, but its run does not take that law off`);
    }
  }
});

test("4. each audited statute is confirmed from a recorded source", () => {
  for (const [abbr, a] of Object.entries(audit)) {
    if (a.status !== "by_right" && a.status !== "partial") continue;
    assert.ok(a.allows && a.citation, abbr);
    const src = a.source;
    if (src.kind === "law ledger") {
      const l = J(src.path!);
      assert.ok((l.laws as { id: string }[]).some((x) => x.id === src.id) || reg.states[abbr].levers.adu.ledger_id === src.id, `${abbr}: ${src.id} not in ${src.path}`);
    } else if (src.kind === "precedent record") {
      const p = JSON.stringify(J(src.path!));
      assert.ok(p.includes(`"id":"${src.id}"`), `${abbr}: precedent ${src.id} not found`);
      for (const bill of ["SB 1069", "AB 2299", "AB 494"]) assert.ok(p.includes(bill) && a.citation!.includes(bill), `${abbr}: ${bill}`);
    } else if (src.kind === "test record") {
      // r6fix (D-557): a held-out case in the project's own test record; the record holds the case and the quoted words
      const rec = readFileSync(src.path!, "utf8");
      assert.ok(rec.includes(`"${src.id}"`), `${abbr}: ${src.id} not in ${src.path}`);
      assert.ok(rec.includes((src as { record_text?: string }).record_text ?? "\u0000"), `${abbr}: the record does not hold the quoted words`);
    } else {
      assert.match(src.kind, /read through pipeline\/source_access\.py/, abbr);
      assert.match(src.sha256 ?? "", /^[0-9a-f]{64}$/, abbr);
      const ex = readFileSync(src.excerpt!, "utf8").replace(/\s+/g, " ");
      assert.ok(ex.includes(src.quote!), `${abbr}: the excerpt does not hold the quoted words`);
    }
  }
});

test("5. r6fix (D-557): every ADU case in the test record has a status that agrees with it (Utah and DC)", () => {
  const ev = J("app/public/bundles/evidence.json") as { calibration: { rows: { case: string; family: string; name: string }[] } };
  const aduCases = ev.calibration.rows.filter((r) => r.family === "ADU").map((r) => r.case);
  assert.ok(aduCases.includes("ut_hb82_2021") && aduCases.includes("dc_zr16_adu_2016"));
  assert.equal(audit.UT?.status, "partial");
  assert.equal(audit.DC?.status, "by_right");
  for (const abbr of ["UT", "DC"]) assert.equal(audit[abbr]!.credited, false, abbr);
  // the cards carry the note, citing the law the record names
  assert.match(aduCard(answersOf("UT"))!.already_law ?? "", /Utah HB 82, 2021\)\. This figure does not take that law into account, so it may overstate/);
  assert.match(aduCard(answersOf("DC"))!.already_law ?? "", /Zoning Commission Order 08-06A.*likely overstates/);
});
