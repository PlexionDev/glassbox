/** Read-only retrospective comparison using matched county panels and unrounded values. */
import type current from "../public/bundles/current_checks.json";

export type LabChecks = typeof current;
type Area = LabChecks["national"]["states"][number];
type History = NonNullable<Area["history"]>;
type Window = History["rows"][number];
export const cutoffs = [2014, 2015, 2016, 2017, 2018, 2019] as const;
export const methods = [
  ["p50", "Glassbox trend"],
  ["lastYear", "Repeat last year"],
  ["mean3", "Three-year average"],
  ["mean5", "Five-year average"],
] as const;

export function studyAreas(checks: LabChecks) {
  const { intact, partial } = checks.study.counts;
  const eligible = new Set([...intact, ...partial]);
  if (checks.version !== 2 || eligible.size !== 47 || intact.length !== 24 || partial.length !== 23 ||
      ["MT", "MI", "NC", "WA"].some(code => eligible.has(code))) return null;

  const areas = [];
  for (const { abbr, name, history: h } of checks.national.states) {
    if (!h) continue;
    // Some records exclude residual identifiers even if every current county is present.
    const complete = intact.includes(abbr);
    if (!eligible.delete(abbr) || !name || !Number.isSafeInteger(h.retained) ||
        !Number.isSafeInteger(h.reference) || h.retained < 1 || h.reference < h.retained ||
        (complete && h.reference !== h.retained) || h.rows.length !== cutoffs.length ||
        h.rows.some((r, i) => r.state !== abbr || r.cutoff !== cutoffs[i] ||
          !Number.isSafeInteger(r.actual) || r.actual <= 0 ||
          ![r.p10, r.p90, ...methods.map(([key]) => r[key])].every(n => Number.isFinite(n) && n >= 0) ||
          r.p10 > r.p50 || r.p50 > r.p90)) return null;
    areas.push({ abbr, name, complete, retained: h.retained, reference: h.reference, rows: h.rows });
  }
  if (eligible.size) return null;
  return areas;
}

type StudyArea = NonNullable<ReturnType<typeof studyAreas>>[number];

export function compareHistory(areas: StudyArea[], region: string, period: string) {
  const selected = areas.filter(a => region === "all" || region === a.abbr ||
    region === (a.complete ? "intact" : "partial"));
  const rows = selected.flatMap(a => a.rows.filter(r => period === "all" ||
    (period === "endpoints" ? r.cutoff === 2014 || r.cutoff === 2019 : period === String(r.cutoff))));
  if (!rows.length) return null;

  const sum = (value: (r: Window) => number) => rows.reduce((total, row) => total + value(row), 0);
  const actual = sum(r => r.actual);
  const scores = methods.map(([key, label]) => {
    // Take the absolute value before pooling so over- and underestimates cannot cancel.
    const misses = sum(r => Math.abs(r[key] - r.actual));
    return { key, label, error: 100 * misses / actual, meanMiss: misses / rows.length };
  });
  const low = sum(r => Number(r.p50 < r.actual));
  const inside = sum(r => Number(r.p10 <= r.actual && r.actual <= r.p90));
  const scale = Math.max(10, 10 * Math.ceil(Math.max(...scores.map(s => s.error)) / 10));
  const best = Math.min(...scores.map(s => s.error)).toFixed(2);
  const leaders = scores.filter(s => s.error.toFixed(2) === best);
  return {
    scores, scale, leaders, low, inside, total: rows.length,
    areas: selected.length, partial: selected.filter(a => !a.complete).length,
    single: rows.length === 1 ? rows[0] : undefined,
    local: selected.length === 1 ? selected[0] : undefined,
  };
}
