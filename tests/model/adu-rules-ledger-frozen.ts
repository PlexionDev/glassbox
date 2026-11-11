/**
 * Group H (D-384): the frozen lot-ledger cases that tests/model/adu-rules.test.ts checks bit for bit. The digests were
 * taken on origin/f5/build (a6e01dda) before any group H change, so a change to runLedger, aduLedgerCase or
 * aduTypesOnOneLedger that moves a combined-bills or all-ADU-types figure at official settings fails the test.
 * The cases mirror the D-367 combinations (cli/bill-package.ts packageCells and its actions) and the D-288 headline.
 */
import { createHash } from "node:crypto";
import { aduTypesOnOneLedger, runLedger, type AduLedgerInputs, type LotAction } from "../../model/index.ts";
import { packageCells } from "../../cli/bill-package.ts";

const D = 24, Y = 5;
const draw = (f: (d: number) => number) => Float64Array.from({ length: D }, (_, d) => f(d));
export function digest(arrs: ArrayLike<number>[]): string {
  const h = createHash("sha256");
  for (const a of arrs) h.update(Buffer.from(Float64Array.from(a).buffer));
  return h.digest("hex");
}

/** D-367 shape: ADU types and missing middle on one ledger, reach nested, single-family-only and type shares. */
export function comboLedgerCase(withMm: boolean, withAdu: boolean): string {
  const out: number[][] = [];
  for (let d = 0; d < D; d++) {
    const lots = 40000 + 137 * d, shareG = 0.35 + 0.01 * (d % 5);
    const cells = packageCells({ lots, ...(withAdu ? { roomAdu: lots * (0.8 + 0.004 * d), reachAdu: 0.92 } : {}), ...(withMm ? { roomMm: lots * (0.6 + 0.003 * d), reachMm: 0.97, sfOnly: 0.7 } : {}), typeShares: withAdu ? { garage: shareG } : {} });
    const actions: LotAction[] = [];
    if (withAdu) {
      actions.push({ lever: "adu:detached", transitions: { U: "A" }, requires: ["room_adu", "reach_adu"], perLot: 0.004 + 0.0001 * d, matureAnnualUptake: 1, rampYears: 2 + (d % 3), netNewUnits: 1, substitutionShare: 0.2 });
      actions.push({ lever: "adu:garage", transitions: { U: "A" }, requires: ["lot", "reach_adu", "has:garage"], perLot: 0.003 + 0.00005 * d, matureAnnualUptake: 1, rampYears: 3, netNewUnits: 1, substitutionShare: 0.15 });
    }
    if (withMm) actions.push({ lever: "mm", transitions: { U: "M" }, requires: ["room_mm", "sf_only", "reach_mm"], perLot: 0.002 + 0.0002 * d, matureAnnualUptake: 1, rampYears: 3, netNewUnits: 2.4, substitutionShare: 0.1 });
    const r = runLedger(cells, actions, Y);
    for (const k of [...r.homes.keys()].sort()) out.push(r.homes.get(k)!, r.projects.get(k)!);
  }
  return digest(out);
}

/** D-288 shape: the all-ADU-types headline on one ledger (aduTypesOnOneLedger), two counties. */
export function aduTypesParts(): { name: string; inputs: AduLedgerInputs[] }[] {
  const mk = (yard: boolean, share: number, rate: number, k: number): AduLedgerInputs[] => [0, 1].map((i) => {
    const core = draw((d) => (yard ? 30000 + 500 * i + 40 * d : 36000 + 700 * i + 30 * d));
    return { core, base: draw((d) => core[d]! * share), lotShare: draw(() => share), perLot: draw((d) => rate * (1 + 0.01 * d) * (1 + 0.1 * i)), uptake: draw((d) => 0.04 + 0.001 * ((d + k) % 7)),
      rampYears: draw((d) => 2 + ((d + k) % 3)), substitution: draw(() => 0.2), netNewUnits: draw(() => 1), lawShare: draw((d) => 0.1 + 0.002 * d), needsYardRoom: yard };
  });
  return [{ name: "detached", inputs: mk(true, 1, 0.3, 0) }, { name: "adu_types_attached", inputs: mk(true, 1, 0.2, 1) }, { name: "adu_types_garage_conversion", inputs: mk(false, 0.4, 0.25, 2) }];
}
export function aduTypesCase(): string {
  const parts = aduTypesParts();
  const shared = aduTypesOnOneLedger(parts, Y, D);
  const out: Float64Array[] = [];
  for (const p of parts) for (const c of shared.get(p.name)!) for (const y of c) out.push(y);
  return digest(out);
}
export const FROZEN_D = D, FROZEN_Y = Y;

if (import.meta.url === `file://${process.argv[1]}`) {
  console.log(JSON.stringify({ combo_adu_mm: comboLedgerCase(true, true), combo_adu: comboLedgerCase(false, true), combo_mm: comboLedgerCase(true, false), adu_types: aduTypesCase() }, null, 1));
}
