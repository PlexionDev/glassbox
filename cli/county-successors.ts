/**
 * County successor mapping for the back-test (D-324): the production rule of cli/run.ts (D-239), line for line.
 *
 * What:   Maps permit rows of retired county codes (validation/county_successors.json, built by
 *         pipeline/county_successors.py) to their current counties by the recorded shares, for years in which the current
 *         county has no row of its own; the current county's own row always wins, so a series is never double counted.
 * Why:    A county with a missing year is dropped from the baseline (model/src/baseline.ts alignCounties). Production maps
 *         retired codes first (D-239); the back-test now does the same, so both count the same counties (D-324). cli/run.ts
 *         keeps its own copy (it is pinned by the law package, D-201); tests/model/county-successors.test.ts checks that
 *         the two agree.
 * Inputs: rows { geoid, name, year, units } and the successor map { old code: { current code: share } }.
 * Output: the rows with every old-code row replaced by its mapped current-county rows (own rows first, in their order,
 *         then the mapped rows in first-seen order), the mapped county-years and the county-years skipped because the
 *         current county had its own row.
 */

export type SuccessorMap = Record<string, Record<string, number>>;
export interface SuccessorRecord { geoid: string; name: string; year: number; units?: number | null }

export function applyCountySuccessors<T extends SuccessorRecord>(
  rows: T[], successors: SuccessorMap, extend: (base: SuccessorRecord, from: T) => T = (b) => b as T,
): { records: T[]; successorRows: { old: string; new: string; year: number; share: number }[]; overlapSkipped: { old: string; new: string; year: number }[] } {
  const successorRows: { old: string; new: string; year: number; share: number }[] = [];
  const overlapSkipped: { old: string; new: string; year: number }[] = [];
  const own = rows.filter((r) => !successors[r.geoid]);
  const has = new Set(own.map((r) => `${r.geoid}:${r.year}`));
  const names = new Map(own.map((r) => [r.geoid, r.name]));
  const mapped = new Map<string, T>();
  for (const r of rows.filter((x) => successors[x.geoid])) {
    for (const [g, w] of Object.entries(successors[r.geoid]!)) {
      const y = r.year, k = `${g}:${y}`;
      if (has.has(k)) { overlapSkipped.push({ old: r.geoid, new: g, year: y }); continue; } // the current county's own row wins
      const u = r.units;
      const prev = mapped.get(k);
      mapped.set(k, extend({ geoid: g, name: names.get(g) ?? g, year: y, units: u == null ? (prev?.units ?? null) : (prev?.units ?? 0) + u * w }, r));
      successorRows.push({ old: r.geoid, new: g, year: y, share: w });
    }
  }
  return { records: [...own, ...mapped.values()], successorRows, overlapSkipped };
}
