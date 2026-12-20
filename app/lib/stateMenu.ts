import type { Coverage, DataGrade } from "./coverage.ts";

export interface MenuState {
  abbr: string;
  name: string;
  grade?: DataGrade | null;
  coverage?: Coverage | null;
}

// Three contrasting examples, chosen for their records and not for the size of any estimate.
const examples = ["PA", "KS", "WA"];
export function stateGroups(rows: readonly MenuState[]) {
  const byId = new Map(rows.map(s => [s.abbr, s]));
  const featured = examples.flatMap(id => byId.has(id) ? [byId.get(id)!] : []);
  const other = [...byId.values()].filter(s => !examples.includes(s.abbr))
    .sort((a, b) => a.name.localeCompare(b.name, "en"));
  return { featured, other };
}

export function localTypes(grade: DataGrade): string {
  const applicable = grade.layers.filter(l => l.counted && l.status !== "n/a");
  return applicable.filter(l => l.status === "yes").length + "/" + applicable.length;
}

export function stateOption(s: MenuState): string {
  const counts = s.coverage?.scenarios;
  const n = counts?.with_figures.length ?? 0;
  return [s.abbr === "DC" ? "District of Columbia" : s.name,
    s.grade && ("Local data " + localTypes(s.grade)),
    counts && ("Reforms " + n + "/" + (n + counts.missing.length))].filter(Boolean).join(" · ");
}
