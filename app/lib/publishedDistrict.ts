/** The full Pennsylvania district series lives in the same published extract
 * used by Workspace. A district may have a statewide counterpart even when
 * no local result was published for the requested economic conditions. */
import type { AnswersFile, Choice, Economy } from "./answers.ts";
import { triple, type WorkspaceFile } from "./workspace.ts";
import { reachOf } from "./scope.ts";

export function publishedDistrict(
  w: WorkspaceFile | null | undefined, a: AnswersFile, c: Choice, e: Economy,
  chamber: "house" | "senate", id: string,
) {
  if (!w || a.state_abbr !== "PA" || c.not_available || !c.conditions[e] ||
      w.forecast_years?.join() !== a.forecast_years.join()) return null;
  const policy = w.districts?.[chamber]?.[id]?.policy?.[c.id];
  const cite = policy?.added_five_year?.[e];
  if (!cite || policy?.not_available || cite.run !== c.run || !cite.ptr) return null;
  const run = w.runs?.[cite.run], expected = a.runs[c.run];
  if (!run?.run_id || run.run_id !== expected?.run_id || !run.sha256 ||
      run.sha256 !== expected.run_json_sha256) return null;
  const q = triple(cite);
  if (!q || q.length !== 3 || !q.every(Number.isFinite) || q[0] > q[1] || q[1] > q[2]) return null;
  return {
    q: { p10: q[0], p50: q[1], p90: q[2] },
    reach: reachOf(c.id, { reached: policy?.reached, q }),
    pointer: cite.ptr,
  };
}
