/**
 * D-367 combined bills (cli/bill-package.ts) on synthetic counties written through the same ledger dump cli/run.ts
 * writes: a combination of one bill is that bill's run; each lever alone through the ledger reproduces its own run;
 * the overlapping lots are named and combined <= sum where they bind (= sum where there are none); reach is taken
 * lever by lever (union for ADUs); interaction = combined minus the sum of the alone effects, draw by draw; paired draws.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { adoptionIncrement, aduTypesOnOneLedger, runLedger, summarize, type AduLedgerInputs, type CountyContext, type Draws } from "../../model/index.ts";
import { BILLS, Dump, LedgerDump, aduNesting, combinations, combine, comboId, ledgerPackage, nullRecovery, packageCells, pairing, type Econ } from "../../cli/bill-package.ts";
import { sb1346FlagsAreHb2186Plus } from "../../app/scripts/build-combos.ts";
import { flagsOf } from "../../app/scripts/combo-runs.ts";

const D = 40, years = [2027, 2028, 2029, 2030, 2031], Y = years.length;
const draw = (f: (d: number) => number) => Float64Array.from({ length: D }, (_, d) => f(d));
const counties = (reach: [number, number]): CountyContext[] => [
  { geoid: "99001", name: "Hill County", sfDetached: 50000, eligibleLotsDraws: draw((d) => 50000 + 100 * d), roomShareDraws: draw((d) => 0.7 + 0.002 * d), sfOnlyShareDraws: draw(() => 0.6), ...(reach[0] < 1 ? { reformReach: { lots: reach[0], units: reach[0] } } : {}) },
  { geoid: "99003", name: "River County", sfDetached: 20000, eligibleLotsDraws: draw((d) => 20000 + 50 * d), roomShareDraws: draw(() => 0.5), sfOnlyShareDraws: draw(() => 0.9), ...(reach[1] < 1 ? { reformReach: { lots: reach[1], units: reach[1] } } : {}) },
] as unknown as CountyContext[];
const ADU_REF = 0.8, MM_REF = 0.6;
const room = (c: CountyContext, ref: number, d: number) => c.eligibleLotsDraws![d]! * (c.roomShareDraws![d]! / ref);
const params: Draws = new Map([["mm_units_per_project", draw(() => 3.2)], ["mm_ramp_years", draw((d) => 2 + (d % 3))], ["mm_substitution_share", draw(() => 0.1)]]);
const scen = (name: string, cs: CountyContext[], cy: Float64Array[][]) => summarize(name, years, cs, cy, D);

function aduParts(cs: CountyContext[]) {
  const mk = (yard: boolean, share: number, rate: number): AduLedgerInputs[] => cs.map((c) => {
    const reach = c.reformReach?.lots ?? 1;
    const core = draw((d) => (yard ? room(c, ADU_REF, d) : c.eligibleLotsDraws![d]!) * reach);
    return { core, base: draw((d) => core[d]! * share), lotShare: draw(() => share), perLot: draw((d) => rate * (1 + 0.01 * d)), uptake: draw(() => 0.05), rampYears: draw(() => 3),
      substitution: draw(() => 0.2), netNewUnits: draw(() => 1), lawShare: draw(() => 0.1), needsYardRoom: yard };
  });
  const parts = [{ name: "detached", inputs: mk(true, 1, 0.3) }, { name: "adu_types_garage_conversion", inputs: mk(false, 0.4, 0.2) }];
  const shared = aduTypesOnOneLedger(parts, Y, D);
  const all = cs.map((_, i) => years.map((_, h) => draw((d) => parts.reduce((t, p) => t + shared.get(p.name)![i]![h]![d]!, 0))));
  return { parts: parts.map((p) => ({ name: p.name, r: { ...scen(p.name, cs, shared.get(p.name)!), ledgerInputs: p.inputs } })), all: scen("adu_all_types", cs, all) };
}
function middle(cs: CountyContext[]) {
  const cy = cs.map((c) => {
    const yd = years.map(() => new Float64Array(D));
    for (let d = 0; d < D; d++) {
      const inc = adoptionIncrement({ eligibleLots: room(c, MM_REF, d) * c.sfOnlyShareDraws![d]! * (c.reformReach?.lots ?? 1), pPencil: 0.3, matureAnnualUptake: 0.02 + 0.0005 * d, rampYears: params.get("mm_ramp_years")![d]!,
        demandAbsorption: 0.9, capacityLimiter: 1, substitutionShare: 0.1, netNewUnits: 2 }, Y);
      inc.forEach((x, h) => (yd[h]![d] = x));
    }
    return yd;
  });
  return scen("missing_middle_benchmark", cs, cy);
}
const baseline = { stateTotalDraws: draw((d) => 1000 + d) };
const parking = (cs: CountyContext[]) => scen("parking_benchmark", cs, cs.map((_, i) => years.map((_, h) => draw((d) => 5 + i + h + 0.1 * d))));

function writeDumps(root: string) {
  const write = (run: string, reach: [number, number], what: { adu?: boolean; clock?: boolean }) => {
    const cs = counties(reach);
    const dump = new LedgerDump(join(root, run), { state: "99", draws: D, years, mmMinUnits: 2, mmMaxUnits: run === "hb2185" ? 4 : 6, params, aduRoomShare: ADU_REF, mmRoomShare: MM_REF, counties: cs });
    for (const c of ["typical", "expansion", "downturn"] as Econ[]) dump.economy(c, { baseline, middle: middle(cs), parking: parking(cs), ...(what.adu ? { adu: aduParts(cs) } : {}),
      ...(what.clock && c === "typical" ? { clock: scen("approval_clock_scenario", cs, cs.map(() => years.map(() => draw(() => 1)))) } : {}) });
  };
  write("current", [1, 1], {});
  write("hb2186", [1, 1], { adu: true });
  write("sb1346", [0, 0.8], { adu: true, clock: true }); // Hill County wholly excluded, River County 80% reached
  write("hb2185", [1, 1], {});
  return Object.fromEntries(["current", "hb2186", "sb1346", "hb2185"].map((r) => [r, new Dump(join(root, r))]));
}

const root = mkdtempSync(join(tmpdir(), "bill-package-"));
test.after(() => rmSync(root, { recursive: true, force: true }));
const dumps = writeDumps(root);

test("eleven combinations of two or more of the four bills, each once", () => {
  const all = combinations();
  assert.equal(all.length, 11);
  assert.equal(new Set(all.map(comboId)).size, 11);
  assert.ok(all.every((s) => s.length >= 2 && s.every((b) => (BILLS as readonly string[]).includes(b))));
});

test("paired draws: the same baseline and lot draws in every dump", () => {
  for (const v of Object.values(pairing(dumps))) assert.equal(v, 0);
});

test("null recovery: each lever alone through the ledger reproduces its own run (incl. missing middle's recovered rate)", () => {
  for (const c of ["typical", "downturn"] as Econ[]) for (const [k, v] of Object.entries(nullRecovery(c, dumps))) assert.ok(v <= 1e-12, `${c} ${k}: ${v}`);
});

// Wiring check, true by construction (combine() reads a lone bill's own run as both alone and combined): it guards the plumbing only.
test("wiring: a combination of one bill equals that bill's run, with no interaction", () => {
  for (const b of BILLS) {
    const r = combine([b], "typical", dumps);
    assert.deepEqual(Array.from(r.combined), Array.from(r.alone[b]!), b);
    assert.ok(r.interaction.every((x) => x === 0), b);
  }
});

test("overlapping lots: lots with room for both, single-family-only and reached by both; combined <= sum where they bind", () => {
  // Hill County, draw 0: lots 50,000; ADU room 50,000 x 0.7 / 0.8 = 43,750; middle room 50,000 x 0.7 / 0.6 = 58,333 (capped
  // at the size order: the ADU room lots are inside it); single-family-only 0.6. The overlap is the ADU room lots in
  // single-family-only zones: 43,750 x 0.6 = 26,250 lots.
  const cells = packageCells({ lots: 50000, roomAdu: 43750, roomMm: 50000 * 0.7 / 0.6, reachAdu: 1, reachMm: 1, sfOnly: 0.6 });
  const overlap = cells.filter((c) => ["room_adu", "room_mm", "sf_only", "reach_adu", "reach_mm"].every((a) => c.attrs.includes(a))).reduce((t, c) => t + c.lots, 0);
  assert.ok(Math.abs(overlap - 26250) < 1e-6, `overlap ${overlap}`);
  const pk = ledgerPackage("typical", dumps.hb2186, dumps.hb2185);
  // In the dumps the garage-conversion type (no yard room needed, possible on 40% of lots) also reaches the lots between
  // the ADU room size and all lots: 6,250 x 0.6 x 0.4 = 1,500 more overlapping lots, 27,750 in all.
  assert.ok(Math.abs(pk.overlapLots[0]![0]! - 27750) < 1e-6, `named overlap ${pk.overlapLots[0]![0]}`);
  const r = combine(["hb2186", "hb2185"], "typical", dumps);
  assert.equal(r.checks.ledger, true);
  assert.ok((r.checks.combined_not_above_sum_max as number) <= 1e-9);
  assert.ok((r.checks.county_draws_combined_below_sum as number) > 0, "the shared lots bind somewhere");
  assert.ok(r.interaction.every((x) => x < 0), "every draw loses homes to the shared lots");
  // no single-family-only lots in the middle base -> no overlapping lots -> combined = sum exactly
  const cellsNone = packageCells({ lots: 1000, roomAdu: 800, roomMm: 900, reachAdu: 1, reachMm: 1, sfOnly: 0 });
  const adu = { lever: "adu", transitions: { U: "A" as const }, requires: ["room_adu", "reach_adu"], perLot: 0.3, matureAnnualUptake: 0.1, rampYears: 2, netNewUnits: 1, substitutionShare: 0 };
  const mm = { lever: "mm", transitions: { U: "M" as const }, requires: ["room_mm", "sf_only", "reach_mm"], perLot: 0.3, matureAnnualUptake: 0.1, rampYears: 2, netNewUnits: 2, substitutionShare: 0 };
  const both = runLedger(cellsNone, [adu, mm], Y), a = runLedger(cellsNone, [adu], Y), m = runLedger(cellsNone, [mm], Y);
  for (let t = 0; t < Y; t++) assert.ok(Math.abs(both.homes.get("adu")![t]! + both.homes.get("mm")![t]! - a.homes.get("adu")![t]! - m.homes.get("mm")![t]!) < 1e-9);
});

// The first half is a wiring check, true by construction (the ADU lever is read from HB 2186's run); the union rule itself is
// checked by the nesting tests below and by build-combos on the real runs. The second half (SB 1346 with HB 2185) is not.
test("reach lever by lever: ADUs take the union of HB 2186 and SB 1346; SB 1346 with HB 2185 keeps ADUs out of excluded places", () => {
  const u = combine(["hb2186", "sb1346"], "typical", dumps);
  assert.deepEqual(Array.from(u.combined), Array.from(u.alone.hb2186!), "union reach = HB 2186's ADUs");
  assert.ok(u.interaction.every((x, d) => Math.abs(x + u.alone.sb1346![d]!) < 1e-9), "interaction = minus SB 1346 (its lots counted twice)");
  assert.ok(u.clock && u.clock.every((x) => x === 10), "the clock stays its own line");
  const s = combine(["sb1346", "hb2185"], "typical", dumps);
  const pk = ledgerPackage("typical", dumps.sb1346, dumps.hb2185);
  assert.ok(pk.adu![0]!.every((y) => y.every((x) => x === 0)), "no ADUs in a wholly excluded county");
  assert.ok(pk.overlapLots[0]!.every((x) => x === 0), "no overlapping lots there");
  assert.ok(s.county!.interaction[0]!.every((x) => Math.abs(x) < 1e-9), "and no interaction there");
});

// Wiring check, true by construction (the interaction is defined as this difference); tests/python/test_combos_recompute.py
// recomputes the composable combinations independently from the runs' own draws.
test("wiring: interaction = combined minus the sum of the alone effects, draw by draw; parking adds in full", () => {
  for (const ids of combinations()) {
    const r = combine(ids, "typical", dumps);
    for (let d = 0; d < D; d++) assert.ok(Math.abs(r.interaction[d]! - (r.combined[d]! - ids.reduce((t, b) => t + r.alone[b]![d]!, 0))) < 1e-9);
    if (ids.length === 2 && ids.includes("hb2155")) assert.ok(r.interaction.every((x) => Math.abs(x) < 1e-9), comboId(ids));
  }
});

test("M3: SB 1346's run is HB 2186's flags plus its excluded places and its clock, nothing else", () => {
  assert.ok(sb1346FlagsAreHb2186Plus());
  assert.ok(flagsOf("sb1346").includes("--exclude-places") && flagsOf("sb1346").includes("--approval-clock"));
});

test("M3: HB 2186's modelled reach holds SB 1346's (reach share and ADUs in every county and draw); a violation is caught", () => {
  const ok = aduNesting(dumps);
  assert.equal(ok.reach_max_excess, 0);
  assert.equal(ok.adu_max_excess, 0);
  // swap the two bills: SB 1346 in the HB 2186 slot must fail both checks
  const bad = aduNesting({ ...dumps, hb2186: dumps.sb1346!, sb1346: dumps.hb2186! });
  assert.ok(bad.reach_max_excess > 0 && bad.adu_max_excess > 0, JSON.stringify(bad));
});

test("freeze-5: HB 2185's 602(d) tiers on the ledger; alone it reproduces its own tiered run, and with HB 2186 combined <= sum", () => {
  const troot = mkdtempSync(join(tmpdir(), "bill-package-tiers-"));
  try {
    const cs = counties([1, 1]);
    const tiers = [[{ maxUnits: 4, lots: 0.5 }, { maxUnits: 3, lots: 0.2 }, { maxUnits: 2, lots: 0.1 }], [{ maxUnits: 4, lots: 0 }, { maxUnits: 3, lots: 0.3 }, { maxUnits: 2, lots: 0.4 }]];
    const tierMiddle = () => {
      const first: Float64Array[][] = cs.map(() => []);
      const cy = cs.map((c, i) => {
        const yd = years.map(() => new Float64Array(D));
        tiers[i]!.forEach((t, k) => {
          first[i]![k] = new Float64Array(D);
          for (let d = 0; d < D; d++) {
            const u = Math.min(t.maxUnits, Math.max(2, Math.round(3.2)));
            const inc = adoptionIncrement({ eligibleLots: room(c, MM_REF, d) * c.sfOnlyShareDraws![d]! * t.lots, pPencil: 0.3 + 0.05 * k, matureAnnualUptake: 0.02 + 0.0005 * d, rampYears: params.get("mm_ramp_years")![d]!,
              demandAbsorption: 0.9, capacityLimiter: 1, substitutionShare: 0.1, netNewUnits: u - 1 }, Y);
            inc.forEach((x, h) => (yd[h]![d]! += x));
            first[i]![k]![d] = inc[0]!;
          }
        });
        return yd;
      });
      return { ...scen("missing_middle_benchmark", cs, cy), tierFirstYearDraws: first };
    };
    const dump = new LedgerDump(join(troot, "hb2185"), { state: "99", draws: D, years, mmMinUnits: 2, mmMaxUnits: 4, params, aduRoomShare: ADU_REF, mmRoomShare: MM_REF, counties: cs, mmTiers: tiers });
    for (const c of ["typical", "expansion", "downturn"] as Econ[]) dump.economy(c, { baseline, middle: tierMiddle(), parking: parking(cs) });
    const tiered = { ...dumps, hb2185: new Dump(join(troot, "hb2185")) };
    for (const c of ["typical", "downturn"] as Econ[]) assert.ok(nullRecovery(c, tiered).hb2185_middle_alone! <= 1e-12, c);
    const r = combine(["hb2186", "hb2185"], "typical", tiered);
    for (let d = 0; d < D; d++) assert.ok(r.combined[d]! <= r.alone.hb2186![d]! + r.alone.hb2185![d]! + 1e-9);
    assert.throws(() => packageCells({ lots: 10, roomMm: 10, reachMm: 1, sfOnly: 1, mmTierShares: [0.5, 0.2] }), /tier shares add to/);
  } finally { rmSync(troot, { recursive: true, force: true }); }
});

test("D-440: ADUs on attached one-family lots (their own ledger) add to the package's ADU homes as they are, draw by draw", () => {
  const aroot = mkdtempSync(join(tmpdir(), "bill-package-attached-"));
  try {
    const cs = counties([1, 1]);
    const attachedCY = cs.map((_, i) => years.map((_, h) => draw((d) => 3 + 2 * i + h + 0.05 * d)));
    const attached = scen("adu_all_types_on_attached_lots", cs, attachedCY);
    const dump = new LedgerDump(join(aroot, "hb2186"), { state: "99", draws: D, years, mmMinUnits: 2, mmMaxUnits: 6, params, aduRoomShare: ADU_REF, mmRoomShare: MM_REF, counties: cs });
    for (const c of ["typical", "expansion", "downturn"] as Econ[]) dump.economy(c, { baseline, middle: middle(cs), parking: parking(cs), adu: { ...aduParts(cs), attached } });
    const withAtt = new Dump(join(aroot, "hb2186"));
    assert.ok(withAtt.has("typical", "adu_attached/0/0") && !dumps.hb2186!.has("typical", "adu_attached/0/0"), "written only when the run has attached lots");
    const pk = ledgerPackage("typical", withAtt, dumps.hb2185), pk0 = ledgerPackage("typical", dumps.hb2186, dumps.hb2185);
    for (let i = 0; i < cs.length; i++) for (let h = 0; h < Y; h++) for (let d = 0; d < D; d++)
      assert.ok(Math.abs(pk.adu![i]![h]![d]! - pk0.adu![i]![h]![d]! - attachedCY[i]![h]![d]!) < 1e-9, `county ${i} year ${h} draw ${d}`);
    // missing middle builds on detached lots only: its homes and the overlapping lots do not move
    for (let i = 0; i < cs.length; i++) for (let d = 0; d < D; d++) {
      assert.equal(pk.overlapLots[i]![d], pk0.overlapLots[i]![d]);
      for (let h = 0; h < Y; h++) assert.equal(pk.mm![i]![h]![d], pk0.mm![i]![h]![d]);
    }
  } finally { rmSync(aroot, { recursive: true, force: true }); }
});
