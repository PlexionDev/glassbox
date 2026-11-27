/**
 * Combined pending bills (D-367; win plan W7, N2): each bill's effect alone, the bills combined with no lot counted
 * twice, and the interaction, all against the same current-law baseline and on paired draws.
 *
 * What: two parts.
 *   1. LedgerDump (written by `node cli/run.ts ... --economy typical --ledger-dump <dir>`): for each economy condition of
 *      a bill's own run, the per-county, per-draw lot inputs and increments its levers already computed. Reading only:
 *      the flag is not in the run ID, the reproduce command or the sensitivity key, and no figure in the run changes.
 *   2. combine(): reads the dumps of the bill runs and builds each combination per county and draw.
 *        - ADU types and missing middle on one lot ledger (model/src/siteInventory.ts runLedger; D-288 shared-lot rules,
 *          design J1 to J5 at their defaults, no payoff ranking): one project per lot (J2), each lever at its own yearly
 *          rate, rates added on shared lots and scaled down only above 1 (J3). Lot cells (J1): lots ordered by size, the
 *          ADU and missing-middle "room" bases each the larger lots up to their own size (each lever's base exactly as
 *          production sizes it), all eligible lots for the no-yard ADU types; independent of size: the single-family-only
 *          share (missing middle), each ADU type's own share of lots, and each lever's reach.
 *        - Reach, lever by lever: each lever keeps the reach of the bill or bills that carry it; where two bills carry the
 *          same lever (HB 2186 and SB 1346, ADUs), the union of their reach. Places a bill excludes are a share of a
 *          county (model/src/exclusions.ts) and the excluded places are one list, so reaches are nested.
 *        - Parking (HB 2155) acts on baseline homes, not on lots (D-288), so it adds draw by draw; HB 2185 already prices
 *          its homes with market parking (J5), so the parking repeal changes nothing more for them.
 *        - SB 1346's 14-day clock stays its own line on its own reach, beside the combined total, never added to it.
 *      Missing middle's yearly rate per lot is recovered exactly from its own run (first-year increment over the lot base,
 *      ramp, homes per project and substitution), so no model code is copied; the null-recovery checks below require each
 *      lever alone through this path to reproduce its own run.
 * Checks (recorded in each result and in validation/combos/checks.json): each lever alone through the ledger reproduces
 *      its bill's published figures; the runs are paired (same baseline and lot draws); combined <= sum of the alone
 *      effects in every county and draw; interaction = combined minus the sum of the alone effects, draw by draw.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { range, ramp, runLedger, summarize, get, type Draws, type LotAction, type LotCell, type ScenarioResult, type AduLedgerInputs, type CountyContext } from "../model/index.ts";

export const ECONOMIES = ["typical", "expansion", "downturn"] as const;
export type Econ = (typeof ECONOMIES)[number];

// ---------------------------------------------------------------- part 1: the dump written by cli/run.ts

type Arr = Float64Array;
interface DumpMeta { state: string; draws: number; years: number[]; mmMinUnits: number; mmMaxUnits: number; params: Draws; aduRoomShare?: number; mmRoomShare?: number; counties: CountyContext[];
  /** freeze-5: HB 2185's 602(d) tiers (cli/run.ts REACH_TIERS): per county, each tier's homes allowed and share of lots */
  mmTiers?: { maxUnits: number; lots: number }[][] }
interface EconInput {
  baseline: { stateTotalDraws: Float64Array };
  middle: ScenarioResult & { tierFirstYearDraws?: Float64Array[][] };
  parking: ScenarioResult;
  tod?: ScenarioResult;
  /** `attached` (D-440): the ADU homes on attached one-family lots, a second ledger missing middle does not share. */
  adu?: { parts: { name: string; r: ScenarioResult & { ledgerInputs?: AduLedgerInputs[] } }[]; all: ScenarioResult; attached?: ScenarioResult };
  clock?: ScenarioResult;
}

class BinWriter {
  private chunks: Buffer[] = []; private n = 0; readonly index: Record<string, [number, number]> = {};
  put(key: string, a: ArrayLike<number>) {
    if (key in this.index) throw new Error(`ledger dump: ${key} written twice`);
    const f = Float64Array.from(a as ArrayLike<number>);
    this.index[key] = [this.n, f.length];
    this.chunks.push(Buffer.from(f.buffer, f.byteOffset, f.byteLength));
    this.n += f.length;
  }
  write(dir: string, name: string, head: Record<string, unknown>) {
    writeFileSync(join(dir, `${name}.bin`), Buffer.concat(this.chunks));
    writeFileSync(join(dir, `${name}.json`), JSON.stringify({ ...head, index: this.index }) + "\n");
  }
}

const roomOf = (c: CountyContext, refRoom: number | undefined, d: number): number => {
  // model/src/benchmarks.ts lotsWithRoom, read from the same context fields
  const lots = c.eligibleLotsDraws?.[d] ?? c.sfDetached;
  const room = c.roomShareDraws?.[d];
  return room !== undefined && refRoom ? lots * (room / refRoom) : lots;
};

export class LedgerDump {
  private dir: string;
  private meta: DumpMeta;
  constructor(dir: string, meta: DumpMeta) {
    this.dir = dir; this.meta = meta;
    mkdirSync(dir, { recursive: true });
    const { counties, draws } = meta;
    const w = new BinWriter();
    counties.forEach((c, i) => {
      w.put(`lots/${i}`, Float64Array.from({ length: draws }, (_, d) => c.eligibleLotsDraws?.[d] ?? c.sfDetached));
      w.put(`room_adu/${i}`, Float64Array.from({ length: draws }, (_, d) => roomOf(c, meta.aduRoomShare, d)));
      w.put(`room_mm/${i}`, Float64Array.from({ length: draws }, (_, d) => roomOf(c, meta.mmRoomShare, d)));
      w.put(`sf_only/${i}`, Float64Array.from({ length: draws }, (_, d) => c.sfOnlyShareDraws?.[d] ?? 1));
    });
    w.write(dir, "geo", { state: meta.state, draws, years: meta.years, counties: counties.map((c) => c.geoid), names: counties.map((c) => c.name),
      reach_lots: counties.map((c) => c.reformReach?.lots ?? 1),
      // freeze-5: with the 602(d) tiers, missing middle's reach is each tier's share of lots (disjoint: 4, 3 only, 2 only)
      ...(meta.mmTiers ? { mm_tiers: meta.mmTiers[0]!.map((t) => t.maxUnits), mm_tier_lots: meta.mmTiers.map((ts) => ts.map((t) => t.lots)) } : {}) });
  }

  economy(c: Econ, x: EconInput) {
    const { counties, draws, params, years } = this.meta;
    const w = new BinWriter();
    w.put("baseline/state", x.baseline.stateTotalDraws);
    const cy = (key: string, r: ScenarioResult) => { if (!r.countyYearDraws) throw new Error(`ledger dump: ${r.scenario} has no county-year draws`); r.countyYearDraws.forEach((yd, i) => yd.forEach((v, h) => w.put(`${key}/${i}/${h}`, v))); };
    cy("parking", x.parking);
    cy("middle", x.middle);
    // freeze-5 (docs/f5-wiring/UF.md): the TOD benchmark's county-year draws, so municipal TOD Likely built is shared draw by draw
    if (x.tod) cy("tod", x.tod);
    // missing middle's per-lot inputs (runMissingMiddleBenchmark): homes per project, ramp and substitution from the draws;
    // the yearly rate per lot (P_pencil x absorption x uptake) from the first year's increment over its lot base.
    const units = get(params, "mm_units_per_project"), rampY = get(params, "mm_ramp_years"), subst = get(params, "mm_substitution_share");
    const uOf = (d: number) => Math.min(this.meta.mmMaxUnits, Math.max(this.meta.mmMinUnits, Math.round(units[d]!)));
    w.put("middle_param/ramp", rampY); w.put("middle_param/net_new", Float64Array.from({ length: draws }, (_, d) => uOf(d) - 1)); w.put("middle_param/subst", subst);
    const tiers = this.meta.mmTiers;
    if (tiers && !x.middle.tierFirstYearDraws) throw new Error("ledger dump: missing middle ran with the 602(d) tiers but carries no tier increments");
    if (tiers) tiers[0]!.forEach((t, k) => {
      if (tiers.some((ts) => ts[k]!.maxUnits !== t.maxUnits)) throw new Error("ledger dump: 602(d) tiers differ between counties");
      const uK = (d: number) => Math.min(t.maxUnits, Math.max(this.meta.mmMinUnits, Math.round(units[d]!)));
      w.put(`middle_tier/${k}/net_new`, Float64Array.from({ length: draws }, (_, d) => uK(d) - 1));
      counties.forEach((ctx, i) => {
        const lotsK = tiers[i]![k]!.lots, first = x.middle.tierFirstYearDraws![i]![k]!;
        w.put(`middle_tier/${k}/rate/${i}`, Float64Array.from({ length: draws }, (_, d) => {
          const den = roomOf(ctx, this.meta.mmRoomShare, d) * (ctx.sfOnlyShareDraws?.[d] ?? 1) * lotsK * ramp(1, rampY[d]!) * (uK(d) - 1) * (1 - subst[d]!);
          return den > 0 ? first[d]! / den : 0;
        }));
      });
    });
    else counties.forEach((ctx, i) => {
      const base = Float64Array.from({ length: draws }, (_, d) => roomOf(ctx, this.meta.mmRoomShare, d) * (ctx.sfOnlyShareDraws?.[d] ?? 1) * (ctx.reformReach?.lots ?? 1));
      const first = x.middle.countyYearDraws![i]![0]!;
      w.put(`middle_rate/${i}`, Float64Array.from({ length: draws }, (_, d) => {
        const den = base[d]! * ramp(1, rampY[d]!) * (uOf(d) - 1) * (1 - subst[d]!);
        return den > 0 ? first[d]! / den : 0;
      }));
    });
    if (x.adu) {
      cy("adu_all", x.adu.all);
      if (x.adu.attached) cy("adu_attached", x.adu.attached);
      for (const p of x.adu.parts) {
        const L = p.r.ledgerInputs;
        if (!L) throw new Error(`ledger dump: ADU part ${p.name} has no ledger inputs`);
        L.forEach((li, i) => {
          for (const k of ["core", "lotShare", "rampYears", "substitution", "netNewUnits", "lawShare"] as const) w.put(`adu/${p.name}/${k}/${i}`, li[k]);
          w.put(`adu/${p.name}/rate/${i}`, Float64Array.from({ length: draws }, (_, d) => li.perLot[d]! * li.uptake[d]!));
        });
      }
    }
    if (x.clock) cy("clock", x.clock);
    w.write(this.dir, c, { condition: c, years, draws, adu_parts: x.adu ? x.adu.parts.map((p) => ({ name: p.name, needs_yard_room: p.r.ledgerInputs![0]!.needsYardRoom })) : null, clock: !!x.clock, tod: !!x.tod });
  }
}

// ---------------------------------------------------------------- part 2: reading dumps and combining

export class Dump {
  readonly geo: { state: string; draws: number; years: number[]; counties: string[]; names: string[]; reach_lots: number[]; index: Record<string, [number, number]>; run_id?: string; run_sha256?: string;
    mm_tiers?: number[]; mm_tier_lots?: number[][] };
  private geoBin: Float64Array;
  private econCache = new Map<Econ, { head: { adu_parts: { name: string; needs_yard_room: boolean }[] | null; clock: boolean; index: Record<string, [number, number]> }; bin: Float64Array }>();
  readonly dir: string;
  constructor(dir: string) {
    this.dir = dir;
    this.geo = JSON.parse(readFileSync(join(dir, "geo.json"), "utf8"));
    this.geoBin = readBin(join(dir, "geo.bin"));
  }
  g(key: string): Arr { return slice(this.geoBin, this.geo.index, key); }
  private econ(c: Econ) {
    let e = this.econCache.get(c);
    if (!e) { e = { head: JSON.parse(readFileSync(join(this.dir, `${c}.json`), "utf8")), bin: readBin(join(this.dir, `${c}.bin`)) }; this.econCache.set(c, e); }
    return e;
  }
  has(c: Econ, key: string): boolean { return key in this.econ(c).head.index; }
  e(c: Econ, key: string): Arr { const x = this.econ(c); return slice(x.bin, x.head.index, key); }
  aduParts(c: Econ) { return this.econ(c).head.adu_parts; }
  /** [county][year] draws of a dumped scenario. */
  countyYear(c: Econ, key: string): Arr[][] { return this.geo.counties.map((_, i) => this.geo.years.map((_, h) => this.e(c, `${key}/${i}/${h}`))); }
}
function readBin(path: string): Float64Array {
  const b = readFileSync(path);
  const out = new Float64Array(b.byteLength / 8);
  new Uint8Array(out.buffer).set(b);
  return out;
}
function slice(bin: Float64Array, index: Record<string, [number, number]>, key: string): Arr {
  const at = index[key];
  if (!at) throw new Error(`ledger dump: no ${key}`);
  return bin.subarray(at[0], at[0] + at[1]);
}

/** Lot cells of one county and draw (see the header): sizes ordered, then reach, single-family-only and ADU-type shares. */
export function packageCells(x: { lots: number; roomAdu?: number; roomMm?: number; reachAdu?: number; reachMm?: number; sfOnly?: number; typeShares?: Record<string, number>; mmTierShares?: number[] }): LotCell[] {
  const pts = [0, x.lots, ...(x.roomAdu !== undefined ? [x.roomAdu] : []), ...(x.roomMm !== undefined ? [x.roomMm] : [])].sort((a, b) => a - b);
  let cells: LotCell[] = [];
  for (let k = 1; k < pts.length; k++) {
    const lo = pts[k - 1]!, hi = pts[k]!;
    if (!(hi > lo)) continue;
    const attrs = [...(hi <= x.lots ? ["lot"] : []), ...(x.roomAdu !== undefined && hi <= x.roomAdu ? ["room_adu"] : []), ...(x.roomMm !== undefined && hi <= x.roomMm ? ["room_mm"] : [])];
    cells.push({ id: `size${k}`, lots: hi - lo, attrs });
  }
  const split = (share: number, attr: string) => {
    if (share >= 1) { cells = cells.map((c) => ({ ...c, attrs: [...c.attrs, attr] })); return; }
    cells = cells.flatMap((c) => [{ id: `${c.id}|${attr}`, lots: c.lots * share, attrs: [...c.attrs, attr] }, { id: `${c.id}|no_${attr}`, lots: c.lots * (1 - share), attrs: c.attrs }]);
  };
  // reaches are nested (one list of excluded places): the smaller reach's lots carry both attributes
  const ra = x.reachAdu, rm = x.reachMm;
  if (ra !== undefined && rm !== undefined) {
    const lo = Math.min(ra, rm), hi = Math.max(ra, rm), big = ra >= rm ? "reach_adu" : "reach_mm", small = big === "reach_adu" ? "reach_mm" : "reach_adu";
    cells = cells.flatMap((c) => [
      { id: `${c.id}|both`, lots: c.lots * lo, attrs: [...c.attrs, "reach_adu", "reach_mm"] },
      { id: `${c.id}|${big}`, lots: c.lots * (hi - lo), attrs: [...c.attrs, big] },
      { id: `${c.id}|neither`, lots: c.lots * (1 - hi), attrs: c.attrs },
    ]);
    void small;
  } else if (ra !== undefined) split(ra, "reach_adu");
  else if (rm !== undefined) split(rm, "reach_mm");
  // freeze-5: HB 2185's 602(d) tiers split the missing-middle reach into disjoint parts (shares of the reach, adding to 1)
  if (x.mmTierShares) {
    const tot = x.mmTierShares.reduce((t, v) => t + v, 0);
    if (Math.abs(tot - 1) > 1e-9 && tot > 0) throw new Error(`lot cells: 602(d) tier shares add to ${tot}, not 1`);
    cells = cells.flatMap((c) => (c.attrs.includes("reach_mm") ? x.mmTierShares!.map((sh, k) => ({ id: `${c.id}|tier${k}`, lots: c.lots * sh, attrs: [...c.attrs, `mm_tier:${k}`] })) : [c]));
  }
  if (x.sfOnly !== undefined) split(x.sfOnly, "sf_only");
  for (const [name, sh] of Object.entries(x.typeShares ?? {})) split(sh, `has:${name}`);
  return cells.filter((c) => c.lots > 0);
}

export interface AduLever { dump: Dump; bill: string }
export interface MmLever { dump: Dump; bill: string }

/** Per lever, [county][year][draw] homes of the package on one ledger; undefined lever = not in the package. */
export function ledgerPackage(c: Econ, adu: Dump | undefined, mm: Dump | undefined): { adu?: Arr[][]; mm?: Arr[][]; overlapLots: Arr[] } {
  const ref = (adu ?? mm)!;
  const nC = ref.geo.counties.length, Y = ref.geo.years.length, D = ref.geo.draws;
  const mk = () => Array.from({ length: nC }, () => Array.from({ length: Y }, () => new Float64Array(D)));
  const outA = adu ? mk() : undefined, outM = mm ? mk() : undefined;
  const overlapLots = Array.from({ length: nC }, () => new Float64Array(D));
  const parts = adu ? adu.aduParts(c) ?? [] : [];
  const mR = mm ? mm.e(c, "middle_param/ramp") : undefined, mN = mm ? mm.e(c, "middle_param/net_new") : undefined, mS = mm ? mm.e(c, "middle_param/subst") : undefined;
  for (let i = 0; i < nC; i++) {
    const lots = ref.g(`lots/${i}`);
    const tierLots = mm?.geo.mm_tier_lots?.[i];
    const rA = adu?.geo.reach_lots[i], rM = tierLots ? Math.min(1, tierLots.reduce((t, x) => t + x, 0)) : mm?.geo.reach_lots[i];
    const roomA = adu?.g(`room_adu/${i}`), roomM = mm?.g(`room_mm/${i}`), sf = mm?.g(`sf_only/${i}`);
    const P = parts.map((p) => ({ ...p, f: Object.fromEntries((["core", "lotShare", "rampYears", "substitution", "netNewUnits", "lawShare", "rate"] as const).map((k) => [k, adu!.e(c, `adu/${p.name}/${k}/${i}`)])) as Record<string, Arr> }));
    const mRate = mm && !tierLots ? mm.e(c, `middle_rate/${i}`) : undefined;
    const tierIn = tierLots ? tierLots.map((_, k) => ({ k, share: rM! > 0 ? tierLots[k]! / rM! : 0, rate: mm!.e(c, `middle_tier/${k}/rate/${i}`), net: mm!.e(c, `middle_tier/${k}/net_new`) })) : undefined;
    for (let d = 0; d < D; d++) {
      const typeShares: Record<string, number> = {};
      for (const p of P) if (p.f.lotShare![d]! < 1) typeShares[p.name] = p.f.lotShare![d]!;
      const cells = packageCells({ lots: lots[d]!, ...(adu ? { roomAdu: roomA![d]!, reachAdu: rA! } : {}), ...(mm ? { roomMm: roomM![d]!, reachMm: rM!, sfOnly: sf![d]! } : {}), typeShares, ...(tierIn ? { mmTierShares: tierIn.map((t) => t.share) } : {}) });
      const actions: LotAction[] = [];
      for (const p of P) actions.push({ lever: `adu:${p.name}`, transitions: { U: "A" }, requires: [p.needs_yard_room ? "room_adu" : "lot", "reach_adu", ...(p.f.lotShare![d]! < 1 ? [`has:${p.name}`] : [])],
        perLot: p.f.rate![d]!, matureAnnualUptake: 1, rampYears: p.f.rampYears![d]!, netNewUnits: p.f.netNewUnits![d]!, substitutionShare: p.f.substitution![d]! });
      if (mm && !tierIn) actions.push({ lever: "mm", transitions: { U: "M" }, requires: ["room_mm", "sf_only", "reach_mm"], perLot: mRate![d]!, matureAnnualUptake: 1, rampYears: mR![d]!, netNewUnits: mN![d]!, substitutionShare: mS![d]! });
      // freeze-5: HB 2185's 602(d) tiers, each its own missing-middle action on its own (disjoint) share of the reach
      if (tierIn) for (const t of tierIn) actions.push({ lever: `mm:${t.k}`, transitions: { U: "M" }, requires: ["room_mm", "sf_only", "reach_mm", `mm_tier:${t.k}`], perLot: t.rate[d]!, matureAnnualUptake: 1, rampYears: mR![d]!, netNewUnits: t.net[d]!, substitutionShare: mS![d]! });
      const r = runLedger(cells, actions, Y);
      for (const p of P) { const h = r.homes.get(`adu:${p.name}`)!, keep = 1 - p.f.lawShare![d]!; for (let t = 0; t < Y; t++) outA![i]![t]![d]! += h[t]! * keep; }
      if (mm && !tierIn) { const h = r.homes.get("mm")!; for (let t = 0; t < Y; t++) outM![i]![t]![d] = h[t]!; }
      if (tierIn) for (const tt of tierIn) { const h = r.homes.get(`mm:${tt.k}`)!; for (let t = 0; t < Y; t++) outM![i]![t]![d] = (tt.k === 0 ? 0 : outM![i]![t]![d]!) + h[t]!; }
      // the lots both levers may use (overlapping lots): every cell whose attributes satisfy an ADU type and missing middle
      if (adu && mm) overlapLots[i]![d] = cells.filter((cl) => actions.some((a) => !a.lever.startsWith("mm") && a.requires.every((q) => cl.attrs.includes(q))) && ["room_mm", "sf_only", "reach_mm"].every((q) => cl.attrs.includes(q))).reduce((t, cl) => t + cl.lots, 0);
    }
    // D-440: ADUs on attached one-family lots (their own ledger; missing middle builds on detached lots only) add as they are.
    if (adu && adu.has(c, `adu_attached/${i}/0`)) for (let t = 0; t < Y; t++) { const a = adu.e(c, `adu_attached/${i}/${t}`); for (let d = 0; d < D; d++) outA![i]![t]![d]! += a[d]!; }
  }
  return { ...(outA ? { adu: outA } : {}), ...(outM ? { mm: outM } : {}), overlapLots };
}

// ---------------------------------------------------------------- the combinations

export const BILLS = ["hb2186", "sb1346", "hb2185", "hb2155"] as const;
export type Bill = (typeof BILLS)[number];
export const BILL_LABEL: Record<Bill, string> = { hb2186: "HB 2186", sb1346: "SB 1346", hb2185: "HB 2185", hb2155: "HB 2155" };
/** The run (and dump) behind each bill: HB 2155 is the current-law run's parking scenario (bills/README.md). */
export const BILL_RUN: Record<Bill, string> = { hb2186: "hb2186", sb1346: "sb1346", hb2185: "hb2185", hb2155: "current" };
/** Every combination of two or more bills, in a fixed order. */
export function combinations(): Bill[][] {
  const out: Bill[][] = [];
  for (let m = 1; m < 1 << BILLS.length; m++) { const s = BILLS.filter((_, k) => m & (1 << k)); if (s.length >= 2) out.push(s); }
  return out;
}
export const comboId = (s: readonly Bill[]) => s.join("+");

export interface ComboEcon { alone: Record<string, Arr>; combined: Arr; interaction: Arr; levers: Record<string, Arr>; clock?: Arr;
  county?: { alone: Record<string, Arr[]>; combined: Arr[]; interaction: Arr[]; overlap_lots_median?: number[] } ; checks: Record<string, unknown> }

const sumCY = (cy: Arr[][], D: number): Arr[] => cy.map((years) => { const t = new Float64Array(D); for (const y of years) for (let d = 0; d < D; d++) t[d]! += y[d]!; return t; });
const stateOf = (counties: Arr[], D: number): Arr => { const t = new Float64Array(D); for (const c of counties) for (let d = 0; d < D; d++) t[d]! += c[d]!; return t; };

/**
 * One combination under one economy. `dumps` holds each run's dump by run key (current, hb2186, sb1346, hb2185).
 * Alone effects are each bill's own run; the combined effect is the package; interaction = combined - sum of alone.
 */
export function combine(bills: readonly Bill[], c: Econ, dumps: Record<string, Dump>, ledgerCache = new Map<string, ReturnType<typeof ledgerPackage>>()): ComboEcon {
  const D = dumps.current!.geo.draws, years = dumps.current!.geo.years;
  const has = (b: Bill) => bills.includes(b);
  // alone, from each bill's own run (summarize's order, as published)
  const aloneCY: Record<string, Arr[][]> = {};
  for (const b of bills) {
    const dp = dumps[BILL_RUN[b]]!;
    aloneCY[b] = dp.countyYear(c, b === "hb2185" ? "middle" : b === "hb2155" ? "parking" : "adu_all");
  }
  const geo = dumps.current!.geo;
  const sum = (cy: Arr[][], name: string) => summarize(name, years, geo.counties.map((g, i) => ({ geoid: g, name: geo.names[i]! })), cy, D);
  const alone = Object.fromEntries(bills.map((b) => [b, sum(aloneCY[b]!, b)]));
  // the ADU lever: union reach = HB 2186's run when HB 2186 is in the package (its reach holds SB 1346's), else SB 1346's
  const aduBill: Bill | undefined = has("hb2186") ? "hb2186" : has("sb1346") ? "sb1346" : undefined;
  const levers: Record<string, Arr[][]> = {};
  let overlap: Arr[] | undefined;
  if (aduBill && has("hb2185")) {
    const key = `${c}|${aduBill}`;
    let pk = ledgerCache.get(key);
    if (!pk) { pk = ledgerPackage(c, dumps[aduBill], dumps.hb2185); ledgerCache.set(key, pk); }
    levers.adu = pk.adu!; levers.missing_middle = pk.mm!; overlap = pk.overlapLots;
  } else {
    if (aduBill) levers.adu = aloneCY[aduBill]!;
    if (has("hb2185")) levers.missing_middle = aloneCY.hb2185!;
  }
  if (has("hb2155")) levers.parking = aloneCY.hb2155!;
  const nC = geo.counties.length;
  const combinedCY = Array.from({ length: nC }, (_, i) => years.map((_, h) => Float64Array.from({ length: D }, (_, d) => Object.values(levers).reduce((t, L) => t + L[i]![h]![d]!, 0))));
  const combined = sum(combinedCY, comboId(bills));
  const aloneSum = Float64Array.from({ length: D }, (_, d) => bills.reduce((t, b) => t + alone[b]!.stateTotalDraws[d]!, 0));
  const interaction = Float64Array.from({ length: D }, (_, d) => combined.stateTotalDraws[d]! - aloneSum[d]!);
  // county figures and checks
  const aloneCounty = Object.fromEntries(bills.map((b) => [b, alone[b]!.countyTotalDraws!]));
  const combCounty = combined.countyTotalDraws!;
  const interCounty = combCounty.map((cd, i) => Float64Array.from(cd, (x, d) => x - bills.reduce((t, b) => t + aloneCounty[b]![i]![d]!, 0)));
  let worstAbove = 0, binding = 0;
  for (let i = 0; i < nC; i++) for (let d = 0; d < D; d++) {
    const s = bills.reduce((t, b) => t + aloneCounty[b]![i]![d]!, 0);
    worstAbove = Math.max(worstAbove, combCounty[i]![d]! - s);
    if (combCounty[i]![d]! < s - 1e-9) binding++;
  }
  // per-draw identity, recomputed from the parts
  let idErr = 0;
  const combFromCounties = stateOf(combCounty, D), aloneFromCounties = stateOf(bills.map((b) => stateOf(aloneCounty[b]!, D)), D);
  for (let d = 0; d < D; d++) idErr = Math.max(idErr, Math.abs(interaction[d]! - (combFromCounties[d]! - aloneFromCounties[d]!)));
  const leverState = Object.fromEntries(Object.entries(levers).map(([k, L]) => [k, stateOf(sumCY(L, D), D)]));
  const clock = has("sb1346") && dumps.sb1346!.has("typical", "clock/0/0") ? sum(dumps.sb1346!.countyYear("typical", "clock"), "clock").stateTotalDraws : undefined;
  return {
    alone: Object.fromEntries(bills.map((b) => [b, alone[b]!.stateTotalDraws])), combined: combined.stateTotalDraws, interaction, levers: leverState, ...(clock ? { clock } : {}),
    county: { alone: aloneCounty, combined: combCounty, interaction: interCounty, ...(overlap ? { overlap_lots_median: overlap.map((o) => range(o).p50) } : {}) },
    checks: {
      combined_not_above_sum_max: worstAbove, county_draws_combined_below_sum: binding, county_draws: nC * D,
      interaction_identity_max_abs: idErr, ledger: !!overlap,
      ...(overlap ? { overlap_lots_state_median: range(stateOf(overlap, D)).p50 } : {}),
    },
  };
}

/** Null recovery: each lever alone through the ledger path against its own run's draws (largest relative difference). */
export function nullRecovery(c: Econ, dumps: Record<string, Dump>): Record<string, number> {
  const out: Record<string, number> = {};
  const rel = (got: Arr[][] | undefined, want: Arr[][]) => {
    let m = 0;
    for (let i = 0; i < want.length; i++) for (let h = 0; h < want[i]!.length; h++) for (let d = 0; d < want[i]![h]!.length; d++) {
      const a = got![i]![h]![d]!, b = want[i]![h]![d]!;
      m = Math.max(m, Math.abs(a - b) / Math.max(1e-6, Math.abs(b)));
    }
    return m;
  };
  for (const b of ["hb2186", "sb1346"] as const) out[`${b}_adu_alone`] = rel(ledgerPackage(c, dumps[b], undefined).adu, dumps[b]!.countyYear(c, "adu_all"));
  out.hb2185_middle_alone = rel(ledgerPackage(c, undefined, dumps.hb2185).mm, dumps.hb2185!.countyYear(c, "middle"));
  return out;
}

/**
 * The union rule for ADUs takes HB 2186's run whenever HB 2186 is in a package, which is right only if HB 2186's modelled
 * reach holds SB 1346's: in every county SB 1346's reach share is at most HB 2186's, and SB 1346's ADUs are at most
 * HB 2186's in every county and draw under every economy. Returns the largest excess of each (0 = holds).
 */
export function aduNesting(dumps: Record<string, Dump>): { reach_max_excess: number; adu_max_excess: number } {
  const hb = dumps.hb2186!, sb = dumps.sb1346!;
  let reach = 0, adu = 0;
  hb.geo.counties.forEach((g, i) => { if (sb.geo.counties[i] !== g) throw new Error("ADU dumps list counties in different orders"); reach = Math.max(reach, sb.geo.reach_lots[i]! - hb.geo.reach_lots[i]!); });
  for (const c of ECONOMIES) {
    const a = sumCY(hb.countyYear(c, "adu_all"), hb.geo.draws), b = sumCY(sb.countyYear(c, "adu_all"), sb.geo.draws);
    for (let i = 0; i < a.length; i++) for (let d = 0; d < a[i]!.length; d++) adu = Math.max(adu, b[i]![d]! - a[i]![d]!);
  }
  return { reach_max_excess: Math.max(0, reach), adu_max_excess: Math.max(0, adu) };
}

/** Paired draws: the same baseline and lot draws in every run's dump (largest absolute difference; 0 = identical). */
export function pairing(dumps: Record<string, Dump>): Record<string, number> {
  const ref = dumps.current!;
  const out: Record<string, number> = {};
  for (const [k, dp] of Object.entries(dumps)) {
    if (k === "current") continue;
    let m = 0;
    for (const c of ECONOMIES) { const a = ref.e(c, "baseline/state"), b = dp.e(c, "baseline/state"); for (let d = 0; d < a.length; d++) m = Math.max(m, Math.abs(a[d]! - b[d]!)); }
    for (let i = 0; i < ref.geo.counties.length; i++) for (const key of [`lots/${i}`, `room_adu/${i}`, `room_mm/${i}`, `sf_only/${i}`]) {
      const a = ref.g(key), b = dp.g(key); for (let d = 0; d < a.length; d++) m = Math.max(m, Math.abs(a[d]! - b[d]!));
    }
    out[k] = m;
  }
  return out;
}

export const roundQ = (x: ArrayLike<number>) => { const r = range(x); return [Math.round(r.p10), Math.round(r.p50), Math.round(r.p90)] as [number, number, number]; };
