/** The "what's already in the baseline" bundle (D-439; app/scripts/build-baseline-laws.ts), parsed for the app. */
export type Q = [number, number, number];
export interface LawCite { run: string; ptr: string; q: Q }
export interface BaselineLaw { id: string; law: string; citation: string; effective: string; effective_basis: string; reach: string; mandate: string; placement: string;
  treatment: "applied" | "in_history" | "not_modelled"; reading: string; reason: string | null; source_url: string | null; part: LawCite | null }
export interface BenchmarkRow { status: string; label: string; differs: string[]; note: string | null; citation: string | null; effective: string | null; fetched: boolean }
export interface BaselineLawsFile {
  schema_version: number; state: string; rule: string; not_validated: string;
  runs: Record<string, { path: string; run_id: string; run_json_sha256: string }>;
  path: { label: string; five_year: LawCite }; trend: { label: string; five_year: LawCite };
  laws: BaselineLaw[]; benchmarks: Record<string, BenchmarkRow>;
  already_state_law: { id: string; lever: string; label: string; effective: string }[];
}

export function parseBaselineLaws(x: unknown): BaselineLawsFile {
  const b = x as BaselineLawsFile;
  if (!b || b.schema_version !== 1 || !Array.isArray(b.laws) || !b.path?.five_year || !b.benchmarks) throw new Error("baseline_laws.json: unexpected shape");
  for (const [k, r] of Object.entries(b.benchmarks)) if (!Array.isArray(r.differs)) throw new Error(`baseline_laws.json: benchmark ${k} differs is not a list`);
  return b;
}
